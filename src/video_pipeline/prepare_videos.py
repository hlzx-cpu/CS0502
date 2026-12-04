import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2

from .archive import VIDEO_SAMPLES

FRAME_RATE = 24
CLIP_SECONDS = 4
UPLOAD_LIMIT = 10_000_000
TOOL_TIMEOUT = 60
RAW_SUFFIXES = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm"}


def validate_video(path: Path) -> None:
    with path.open("rb") as source:
        header = source.read(12)
    if len(header) < 12 or header[4:8] != b"ftyp":
        raise ValueError(f"{path}: 媒体缺少 MP4 文件标识")
    capture = cv2.VideoCapture(str(path))
    try:
        declared = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if not capture.isOpened() or declared <= 10:
            raise ValueError(f"{path}: 视频无法打开或总帧数不超过 10")
        count = 0
        while True:
            readable, frame = capture.read()
            if not readable:
                break
            if frame is None or not frame.size:
                raise ValueError(f"{path}: 第 {count + 1} 帧无法解码")
            count += 1
        if count <= 10 or count < declared:
            raise ValueError(f"{path}: 完整解码的帧数不足")
    finally:
        capture.release()


def run_tool(executable: str, arguments: list[str]) -> str:
    try:
        result = subprocess.run(
            [executable, *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TOOL_TIMEOUT,
            check=False,
        )
    except FileNotFoundError:
        raise ValueError(f"找不到工具 {executable}，请安装 FFmpeg 或指定可执行文件") from None
    except subprocess.TimeoutExpired:
        raise ValueError(f"{executable} 超过 {TOOL_TIMEOUT} 秒") from None
    if result.returncode:
        raise ValueError(f"{executable} 失败：{result.stderr.strip()}")
    return result.stdout


def prepare_video(source: Path, target: Path, ffmpeg: str, ffprobe: str, start: float = 0) -> None:
    if target.exists():
        raise ValueError(f"{target}: 已有标准素材，请先确认来源，避免更换实验原片")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as working:
        staging = Path(working) / target.name
        run_tool(
            ffmpeg,
            [
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-xerror",
                "-ss",
                str(start),
                "-i",
                str(source),
                "-map",
                "0:v:0",
                "-an",
                "-vf",
                "fps=24,scale=1280:720:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                "pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1",
                "-t",
                str(CLIP_SECONDS),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                "20",
                "-maxrate",
                "14M",
                "-bufsize",
                "14M",
                "-movflags",
                "+faststart",
                str(staging),
            ],
        )
        validate_video(staging)
        result = json.loads(
            run_tool(
                ffprobe,
                [
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=codec_name,width,height,avg_frame_rate,nb_frames:format=duration",
                    "-of",
                    "json",
                    str(staging),
                ],
            )
        )
        stream = result["streams"][0]
        if (
            stream.get("codec_name") != "h264"
            or (stream.get("width"), stream.get("height")) != (1280, 720)
            or stream.get("avg_frame_rate") != f"{FRAME_RATE}/1"
            or int(stream.get("nb_frames", 0)) != CLIP_SECONDS * FRAME_RATE
            or abs(float(result["format"]["duration"]) - CLIP_SECONDS) > 1 / FRAME_RATE
            or staging.stat().st_size > UPLOAD_LIMIT
        ):
            raise ValueError(f"{source}: 输出须为 4 秒、24fps、720p、H.264，大小不超过 10 MB")
        staging.rename(target)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="制作组 4 标准动作视频")
    parser.add_argument("--raw-dir", type=Path, default=Path("raw_assets/videos"))
    parser.add_argument("--assets-dir", type=Path, default=Path("assets/videos"))
    parser.add_argument("--sample", choices=VIDEO_SAMPLES)
    parser.add_argument("--start", type=float, default=0, help="所选动作片段从原片第几秒开始")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    args = parser.parse_args(argv)
    if not 0 <= args.start < float("inf") or (args.start and args.sample is None):
        parser.error("--start 须为有限非负秒数，非零偏移时请指定 --sample")
    try:
        inputs = list(args.raw_dir.iterdir())
        for sample in (args.sample,) if args.sample else VIDEO_SAMPLES:
            sources = [
                path
                for path in inputs
                if path.is_file() and path.stem == sample and path.suffix.lower() in RAW_SUFFIXES
            ]
            if len(sources) != 1:
                raise ValueError(f"{args.raw_dir}: {sample} 需要恰好一个原始文件")
            target = args.assets_dir / f"{sample}.mp4"
            prepare_video(sources[0], target, args.ffmpeg, args.ffprobe, args.start)
            print(f"{target}: 4 秒 H.264 MP4，1280×720，24fps")
    except (KeyError, IndexError, OSError, ValueError) as error:
        parser.exit(1, f"错误：{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
