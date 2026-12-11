import argparse
import csv
import json
import shutil
from pathlib import Path

from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
from PIL import Image, ImageOps

from .rendering import save_figure, setup_font


def export_static_slide(runs, outputs, sample="poster_01"):
    setup_font()
    experiments = ("exp1_baseline", "exp2_short_prompt")
    table = outputs / "tables/vision_metrics.csv"
    with table.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    metrics = {(r["exp_id"], r["sample_id"], int(r["round"])): r for r in rows}
    audits = [
        json.loads(
            (outputs / "vision/analysis_manifest" / e / f"{sample}.json").read_text(
                encoding="utf-8"
            )
        )
        for e in experiments
    ]
    fig = plt.figure(figsize=(16, 9), facecolor="#fafbf9")
    grid = fig.add_gridspec(
        2,
        3,
        height_ratios=[4.8, 1.5],
        hspace=0.13,
        wspace=0.16,
        left=0.06,
        right=0.96,
        top=0.83,
        bottom=0.09,
    )
    sources = [
        (experiments[0], 0, "原始图片"),
        (experiments[0], 5, "详细描述 · 第 5 轮"),
        (experiments[1], 5, "简短描述 · 第 5 轮"),
    ]
    for i, (experiment, number, title) in enumerate(sources):
        axis = fig.add_subplot(grid[0, i])
        with Image.open(runs / experiment / sample / f"round_{number:02d}" / "image.png") as image:
            axis.imshow(ImageOps.pad(image.convert("RGB"), (480, 640), color="#fafbf9"))
        axis.set_title(title, fontsize=16, color="#193c43", pad=12)
        axis.axis("off")
        if number:
            row = metrics[(experiment, sample, number)]
            axis.text(
                0.5,
                -0.06,
                f"SSIM {float(row['ssim_to_r0']):.3f} · 饱和度 {float(row['mean_saturation']):.3f}",
                transform=axis.transAxes,
                ha="center",
                fontsize=12,
                color="#455f62",
            )
    axis = fig.add_subplot(grid[1, :])
    axis.set(xlim=(-1.0, 6), ylim=(-0.2, 2.1))
    axis.axis("off")
    for group, audit in enumerate(audits):
        y = 1.0 - group * 0.8
        axis.text(
            -0.15,
            y + 0.18,
            ("详细描述", "简短描述")[group],
            ha="right",
            va="center",
            fontsize=13,
            color="#193c43",
        )
        for number, record in enumerate(audit["rounds"]):
            left = number
            for item in record["palette"]:
                width = item["weight"] * 0.88
                axis.add_patch(Rectangle((left, y), width, 0.35, color=item["hex"], linewidth=0))
                left += width
            if group == 0:
                axis.text(
                    number + 0.44,
                    y + 0.48,
                    f"第 {number} 轮",
                    ha="center",
                    fontsize=11,
                    color="#455f62",
                )
    fig.text(0.06, 0.93, "一张海报，两条演变路径", fontsize=27, weight="bold", color="#193c43")
    fig.text(
        0.06, 0.87, f"{sample}  /  第 0 → 5 轮  /  颜色比例与画面结构", fontsize=13, color="#527176"
    )
    fig.text(
        0.06,
        0.035,
        "本页为单一样本观察；SSIM 使用 512×512 栅格，版式移动和缩放也会改变数值。",
        fontsize=11,
        color="#527176",
    )
    target = outputs / "figures/role4_ppt/P11_static_overview.png"
    save_figure(fig, target)
    return target


def main():
    parser = argparse.ArgumentParser(description="导出供角色5排入P11的静态分析画面")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--sample", default="poster_01")
    args = parser.parse_args()
    print(export_static_slide(args.runs_dir, args.output_dir, args.sample))
    video = args.output_dir / "vision/video_flow/action_01_wave_strip_and_flow.png"
    if video.is_file():
        target = args.output_dir / "figures/role4_ppt/P12_video_overview.png"
        shutil.copyfile(video, target)
        print(target)


if __name__ == "__main__":
    main()
