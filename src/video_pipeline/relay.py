import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from src.relay_settings import read_endpoints

from .archive import SHANGHAI

TIMEOUT = 120
REQUEST_ID = re.compile(r"[A-Za-z0-9_.:-]{1,160}")


@dataclass(frozen=True)
class RelaySettings:
    base_url: str
    describer_key: str = field(repr=False)
    generator_key: str = field(repr=False)
    generator_base_url: str | None = None

    def site_ids(self) -> dict[str, str]:
        urls = {"describer": self.base_url, "generator": self.generator_base_url or self.base_url}
        return {
            role: sha256(str(httpx.URL(url)).rstrip("/").encode("utf-8")).hexdigest()
            for role, url in urls.items()
        }


def load_settings(path: Path, video: bool = False, exp_id: str = "") -> RelaySettings:
    describer, generator = read_endpoints(path, video=video, exp_id=exp_id, allow_remote_http=False)
    return RelaySettings(
        describer.base_url, describer.api_key, generator.api_key, generator.base_url
    )


class RelayError(RuntimeError):
    def __init__(
        self, stage: str, reason: str, response: httpx.Response | None = None, *, terminal=False
    ):
        self.stage = stage
        self.status = response.status_code if response is not None else None
        self.request_id = request_id(response)
        self.generation_request_id = self.request_id if stage == "image_generate" else None
        self.terminal = terminal
        super().__init__(reason)


def request_id(response: httpx.Response | None) -> str | None:
    if response is not None:
        for key in ("x-request-id", "request-id", "x-oneapi-request-id", "x-dashscope-request-id"):
            value = response.headers.get(key, "").strip()
            if REQUEST_ID.fullmatch(value):
                return value
    return None


class RelayHTTP:
    def __init__(self, settings: RelaySettings, transport=None):
        self.settings = settings
        self.client = httpx.Client(timeout=TIMEOUT, transport=transport, follow_redirects=False)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.client.close()

    def request(
        self,
        stage,
        method,
        path,
        role,
        body=None,
        timeout=TIMEOUT,
        *,
        auth_header="Authorization",
        auth_prefix="Bearer ",
        extra_headers=None,
    ):
        if (
            not path.startswith("/")
            or path.startswith("//")
            or "?" in path
            or "#" in path
            or "\\" in path
        ):
            raise RelayError(stage, "接口路径必须是同一中转站下的相对路径")
        if role == "describer":
            base_url, key = self.settings.base_url, self.settings.describer_key
        elif role == "generator":
            base_url = self.settings.generator_base_url or self.settings.base_url
            key = self.settings.generator_key
        else:
            raise ValueError("未知中转站角色")
        return self._send(
            stage,
            method,
            base_url + path,
            timeout,
            headers={**(extra_headers or {}), auth_header: auth_prefix + key},
            json=body,
        )

    def _send(self, stage, method, url, timeout, **kwargs):
        try:
            response = self.client.request(method, url, timeout=timeout, **kwargs)
        except httpx.TimeoutException:
            raise RelayError(stage, "请求超时，请核对中转记录") from None
        except (httpx.HTTPError, httpx.InvalidURL):
            raise RelayError(stage, "请求失败，请核对中转记录") from None
        if not response.is_success:
            raise RelayError(stage, f"HTTP {response.status_code}", response)
        return response

    def download(self, url, stage, timeout=TIMEOUT):
        try:
            parsed = urlsplit(url)
            valid = (
                parsed.scheme in ("http", "https") and parsed.hostname and parsed.username is None
            )
        except (TypeError, ValueError):
            valid = False
        if not valid:
            raise RelayError(stage, "媒体下载地址无效")
        return self._send(stage, "GET", url, timeout, follow_redirects=True)


def json_payload(response: httpx.Response, stage: str):
    try:
        return response.json()
    except (ValueError, UnicodeError):
        raise RelayError(stage, "响应不是有效 JSON", response) from None


def record_failure(
    path: Path,
    exp_id: str,
    sample_id: str,
    number: int,
    error: RelayError,
    state: dict | None = None,
) -> None:
    row = {
        "exp_id": exp_id,
        "sample_id": sample_id,
        "round": number,
        "stage": error.stage,
        "http_status": error.status,
        "request_id": error.request_id,
        "local_request_id": (state or {}).get("local_request_id"),
        "task_id": (state or {}).get("task_id"),
        "reason": str(error),
        "created_at": datetime.now(SHANGHAI).isoformat(timespec="seconds"),
    }
    if error.stage in {"image_generate", "image_download", "image_decode"}:
        row["generation_request_id"] = error.generation_request_id
        row["download_request_id"] = (
            error.request_id if error.stage in {"image_download", "image_decode"} else None
        )
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
