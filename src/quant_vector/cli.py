import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from .metrics import load_inputs, measure_images, measure_videos
from .models import Encoders


def write_csv(data: pd.DataFrame, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as directory:
        staged = Path(directory) / destination.name
        data.to_csv(staged, index=False, float_format="%.8f", encoding="utf-8")
        staged.replace(destination)


def main() -> None:
    parser = argparse.ArgumentParser(description="从已验收的归档计算角色三量化指标")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument(
        "--attribution", type=Path, default=Path("outputs/tables/error_attribution.csv")
    )
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--image-sample", help="限定为四组共有的一个正式图像样本")
    parser.add_argument("--video-sample", help="限定为一个正式动作视频样本")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--metrics-only", action="store_true")
    mode.add_argument("--plots-only", action="store_true")
    options = parser.parse_args()
    if options.threads < 1:
        parser.error("--threads 必须为正整数")

    tables = options.output_dir / "tables"
    if options.plots_only:
        images = pd.read_csv(tables / "vector_metrics.csv")
    else:
        image_inputs, video_inputs = load_inputs(
            options.runs_dir, options.image_sample, options.video_sample
        )
        models = Encoders(options.device, options.threads)
        images = measure_images(image_inputs, models)
        videos = measure_videos(video_inputs, models)
        write_csv(images, tables / "vector_metrics.csv")
        write_csv(videos, tables / "video_vector_metrics.csv")
        print(f"导出 {len(images)} 条图像记录与 {len(videos)} 条视频记录", flush=True)

    if not options.metrics_only:
        from .plotter import write_figures

        write_figures(images, options.attribution, options.output_dir / "figures")


if __name__ == "__main__":
    main()
