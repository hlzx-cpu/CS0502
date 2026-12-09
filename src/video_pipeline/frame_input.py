import argparse
import math
import platform
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps, features
from PIL import __version__ as pillow_version

from .archive import VIDEO_SAMPLES, hash_media, read_json, write_json

SAMPLE_FPS = 4
PORTRAIT_SAMPLES = {"action_03_point", "action_04_heart"}
PORTRAIT_LEFT = 438
PORTRAIT_RIGHT = 842
DEFAULT_FONT = Path("C:/Windows/Fonts/arial.ttf")
SHEET_NAME = "input_frames_4fps.jpg"


def render_sheet(source: Path, font: ImageFont.FreeTypeFont, *, crop_portrait: bool):
    capture = cv2.VideoCapture(str(source))
    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if not capture.isOpened() or not math.isfinite(fps) or fps <= 0 or frame_count <= 1:
            raise ValueError(f"无法读取 {source} 的帧数或帧率")

        # 正式批次以最接近采样时刻的帧为准，并将末帧纳入去重后的序列。
        last_frame = frame_count - 1
        indices = {
            min(last_frame, round(index * fps / SAMPLE_FPS))
            for index in range(1 + int(SAMPLE_FPS * frame_count / fps))
        }
        indices.add(last_frame)
        tile_width, tile_height = (214, 380) if crop_portrait else (376, 212)
        columns, label_height = 4, 23
        row_height = tile_height + label_height
        rows = (len(indices) + columns - 1) // columns
        canvas = Image.new("RGB", (columns * tile_width, rows * row_height), "#f3f3f3")
        draw = ImageDraw.Draw(canvas)
        times = []
        for tile, frame_number in enumerate(sorted(indices)):
            capture.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
            readable, pixels = capture.read()
            if not readable:
                raise ValueError(f"{source} 的第 {frame_number} 帧无法解码")
            if crop_portrait:
                if pixels.shape[:2] != (720, 1280):
                    raise ValueError("正式竖屏裁边需要补边后的 1280 × 720 原片")
                pixels = pixels[:, PORTRAIT_LEFT:PORTRAIT_RIGHT]

            frame = Image.fromarray(cv2.cvtColor(pixels, cv2.COLOR_BGR2RGB))
            thumbnail = ImageOps.contain(
                frame, (tile_width - 4, tile_height - 4), Image.Resampling.LANCZOS
            )
            x = tile % columns * tile_width
            y = tile // columns * row_height
            time = round(frame_number / fps, 3)
            times.append(time)
            draw.text((x + 6, y + 3), f"{time:.2f} s", font=font, fill="#111111")
            canvas.paste(thumbnail, (x + (tile_width - thumbnail.width) // 2, y + label_height))
        return canvas, times, capture.getBackendName()
    finally:
        capture.release()


def export_input(source: Path, output: Path, font_path: Path, *, crop_portrait: bool):
    if output.exists():
        raise ValueError(f"请为复验指定新的输出目录，已有目录为 {output}")
    if not font_path.is_file():
        raise ValueError(f"找不到 {font_path}，请用 --font 指定本机的 Arial 字体文件")

    video_sha256 = hash_media(source)
    font = ImageFont.truetype(str(font_path), 16)
    canvas, times, backend = render_sheet(source, font, crop_portrait=crop_portrait)
    if hash_media(source) != video_sha256:
        raise ValueError(f"抽帧期间来源视频发生变化 {source}")

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".frame-input-", dir=output.parent) as temporary:
        staged = Path(temporary) / "input"
        staged.mkdir()
        sheet = staged / SHEET_NAME
        canvas.save(sheet, quality=91, optimize=True)
        record = {
            "video_path": source.as_posix(),
            "video_sha256": video_sha256,
            "image_sha256": hash_media(sheet),
            "frame_times_seconds": times,
        }
        write_json(staged / "input.json", record)
        if output.exists():
            raise ValueError(f"输出目录已被占用 {output}")
        staged.rename(output)
    return record, canvas.size, backend


def jpeg_difference(rebuilt: Path, reference: Path) -> str:
    with Image.open(rebuilt) as actual, Image.open(reference) as expected:
        if actual.size != expected.size:
            return f"拼图尺寸为 {actual.size}，证据为 {expected.size}"
        bounds = ImageChops.difference(actual.convert("RGB"), expected.convert("RGB")).getbbox()
    return f"解码后 RGB 差异范围为 {bounds}" if bounds else "解码后 RGB 像素一致"


def verify_evidence(output: Path, record: dict, reference: Path, description: Path) -> str:
    expected = read_json(reference / "input.json")
    reviewed = read_json(reference / "reviewed.json")
    receipt = read_json(reference / "receipt.json")
    if record["video_sha256"] != expected.get("video_sha256"):
        raise ValueError("来源视频 SHA-256 与证据不一致")
    if record["frame_times_seconds"] != expected.get("frame_times_seconds"):
        raise ValueError("采样时间（含末帧）与证据不一致")

    reference_jpeg = reference / SHEET_NAME
    image_sha256 = hash_media(reference_jpeg)
    if not (
        image_sha256
        == expected.get("image_sha256")
        == reviewed.get("image_sha256")
        == receipt.get("input_sha256")
    ):
        raise ValueError("证据拼图 SHA-256 与输入清单、回执或核对记录不一致")
    description_sha256 = hash_media(description)
    if not (
        description_sha256
        == hash_media(reference / "description.txt")
        == reviewed.get("description_sha256")
    ):
        raise ValueError("归档描述、证据描述和核对记录的 SHA-256 不一致")

    rebuilt_jpeg = output / SHEET_NAME
    rebuilt_sha256 = hash_media(rebuilt_jpeg)
    if rebuilt_sha256 != record["image_sha256"]:
        raise ValueError("重建 JPEG SHA-256 与输出清单不一致")
    if rebuilt_sha256 != image_sha256:
        difference = jpeg_difference(rebuilt_jpeg, reference_jpeg)
        raise ValueError(f"重建 JPEG SHA-256 与证据不一致（证据 {image_sha256}，{difference}）")
    return description_sha256


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="离线重建组 4 的带时标抽帧图及采样时间清单")
    parser.add_argument("source", type=Path, help="上一轮的 MP4")
    parser.add_argument("--sample", choices=VIDEO_SAMPLES, required=True)
    parser.add_argument("--round", type=int, choices=(1, 2, 3), required=True, help="本轮轮次")
    parser.add_argument("--output-dir", type=Path, required=True, help="新建的复验输出目录")
    parser.add_argument("--font", type=Path, default=DEFAULT_FONT, help="Arial Regular 字体文件")
    parser.add_argument("--reference-dir", type=Path, help="正式证据包中的对应轮次目录")
    parser.add_argument("--archived-description", type=Path, help="正式归档的当轮 description.txt")
    args = parser.parse_args(argv)
    if bool(args.reference_dir) != bool(args.archived_description):
        parser.error("对照证据时请同时提供 --reference-dir 和 --archived-description")

    crop_portrait = args.round == 1 and args.sample in PORTRAIT_SAMPLES
    try:
        record, (width, height), backend = export_input(
            args.source, args.output_dir, args.font, crop_portrait=crop_portrait
        )
        crop = f"x=[{PORTRAIT_LEFT}, {PORTRAIT_RIGHT})" if crop_portrait else "全画幅"
        times = record["frame_times_seconds"]
        print(f"{args.output_dir} · {len(times)} 帧 · {width} × {height} · 裁边 {crop}")
        print(f"采样时间（秒） {times}")
        print(f"来源视频 SHA-256 {record['video_sha256']}")
        print(f"重建 JPEG SHA-256 {record['image_sha256']}")
        print(f"Python {platform.python_version()} · OpenCV {cv2.__version__} ({backend})")
        print(
            f"Pillow {pillow_version} · JPEG {features.version('jpg')} · "
            f"libjpeg-turbo {features.version('libjpeg_turbo')} · FreeType {features.version('freetype2')}"
        )
        print(f"字体 {args.font} · SHA-256 {hash_media(args.font)}")
        if args.reference_dir:
            description_hash = verify_evidence(
                args.output_dir, record, args.reference_dir, args.archived_description
            )
            print(f"归档描述 SHA-256 {description_hash}")
            print("来源视频、采样时间、JPEG 与描述均与正式证据一致")
    except (OSError, ValueError, cv2.error) as error:
        parser.exit(1, f"错误：{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
