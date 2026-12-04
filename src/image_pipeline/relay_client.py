from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from io import BytesIO
from pathlib import Path

import httpx
from openai import APIError, APIStatusError, APITimeoutError, OpenAI
from openai.types import ImagesResponse
from PIL import Image, UnidentifiedImageError

from .config import RelaySettings
from src.image_request import generation_request

TIMEOUT = 120.0
TEMPERATURE = 0.2
MAX_TOKENS = 600
IMAGE_SIZE = "1024x1024"


class RelayError(RuntimeError):
    pass


def png_bytes(raw: bytes) -> bytes:
    try:
        with Image.open(BytesIO(raw)) as image:
            source_format = image.format
            image.verify()
        with Image.open(BytesIO(raw)) as image:
            image.load()
            if image.width <= 0 or image.height <= 0 or getattr(image, "n_frames", 1) != 1:
                raise ValueError("需要可完整解码的单帧图像")
            if source_format == "PNG":
                return raw
            output = BytesIO()
            if image.mode not in ("1", "L", "LA", "P", "RGB", "RGBA", "I", "I;16"):
                image = image.convert("RGB")
            image.save(output, format="PNG")
            return output.getvalue()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError("图像字节无法完整解码") from error


def image_data_url(path: Path) -> str:
    raw = path.read_bytes()
    return f"data:image/png;base64,{b64encode(raw).decode('ascii')}"


class RelayClient:
    def __init__(self, settings: RelaySettings):
        self.describer = OpenAI(
            base_url=settings.base_url,
            api_key=settings.describer_api_key,
            timeout=TIMEOUT,
            max_retries=0,
        )
        self.generator = self.describer
        generator_url = settings.generator_base_url or settings.base_url
        if (generator_url, settings.generator_api_key) != (
            settings.base_url,
            settings.describer_api_key,
        ):
            self.generator = self.describer.with_options(
                base_url=generator_url, api_key=settings.generator_api_key
            )

    def close(self) -> None:
        # 两个 SDK 客户端复用同一 HTTP 连接池。
        self.describer.close()

    def describe_image(
        self, image_path: Path, model: str, system_prompt: str, user_prompt: str
    ) -> str:
        try:
            response = self.describer.chat.completions.with_raw_response.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_prompt},
                            {"type": "image_url", "image_url": {"url": image_data_url(image_path)}},
                        ],
                    },
                ],
                temperature=TEMPERATURE,
                max_tokens=MAX_TOKENS,
            )
            if response.status_code != 200:
                raise RelayError(f"图像理解 {model} 返回 HTTP {response.status_code}")
            content = response.parse().choices[0].message.content
        except (APIError, AttributeError, IndexError, TypeError, ValueError) as error:
            raise _request_error("图像理解", model, error) from None
        if not isinstance(content, str) or not content.strip():
            raise RelayError(f"图像理解 {model} 返回空描述")
        return content.strip()

    def generate_image(self, prompt: str, model: str, size: str, output_path: Path) -> None:
        try:
            path, body = generation_request(str(self.generator.base_url), model, prompt, size)
            if path == "/images":
                payload = self.generator.post(path, body=body, cast_to=ImagesResponse).data[0]
            else:
                response = self.generator.images.with_raw_response.generate(**body)
                if response.status_code != 200:
                    raise RelayError(f"图像生成 {model} 返回 HTTP {response.status_code}")
                payload = response.parse().data[0]
            if payload.b64_json:
                raw = b64decode(payload.b64_json, validate=True)
            elif payload.url:
                download = httpx.get(payload.url, timeout=TIMEOUT, follow_redirects=True)
                if download.status_code != 200:
                    raise RelayError(f"图像下载 {model} 返回 HTTP {download.status_code}")
                raw = download.content
            else:
                raise RelayError(f"图像生成 {model} 缺少 b64_json 或 url")
            image = png_bytes(raw)
        except Base64Error:
            raise RelayError(f"图像生成 {model} 返回无效 Base64") from None
        except (
            APIError,
            httpx.HTTPError,
            httpx.InvalidURL,
            AttributeError,
            IndexError,
            TypeError,
            ValueError,
        ) as error:
            raise _request_error("图像生成或下载", model, error) from None
        output_path.write_bytes(image)


def _request_error(stage: str, model: str, error: Exception) -> RelayError:
    if isinstance(error, APIStatusError):
        return RelayError(f"{stage} {model} 返回 HTTP {error.status_code}")
    if isinstance(error, (APITimeoutError, httpx.TimeoutException)):
        return RelayError(f"{stage} {model} 超时，请在续跑前核对中转站的请求状态")
    if isinstance(error, (APIError, httpx.HTTPError)):
        return RelayError(f"{stage} {model} 请求失败（{type(error).__name__}）")
    return RelayError(f"{stage} {model} 返回格式无效或图像无法解码")
