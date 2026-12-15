import argparse
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
REPORT_SOURCE = ROOT / "docs" / "report" / "main.typ"
DEFAULT_OUTPUT = ROOT / "outputs" / "report" / "AI版传话游戏_项目报告.pdf"
REQUIRED_FIGURES = (
    "outputs/report/diagrams/architecture-1.pdf",
    "outputs/figures/fig1_umap_trajectories.pdf",
    "outputs/figures/fig2_dual_step_loss_waterfall.pdf",
    "outputs/figures/fig3_decay_curves_shaded.pdf",
    "outputs/figures/fig4_five_axis_radar.pdf",
    "outputs/vision/ssim_heatmap/exp1_baseline/poster_01_round_05.png",
    "outputs/vision/edge_overlay/exp1_baseline/poster_01_round_05.png",
    "outputs/figures/role4_ppt/static_paired_ssim.png",
    "outputs/vision/palette_strip/exp2_short_prompt/poster_01_palette_barcode.png",
    "outputs/vision/video_flow/action_01_wave_strip_and_flow.png",
)


def main() -> None:
    parser = argparse.ArgumentParser(description="使用 Typst 编译 CS0502 课程项目报告 PDF")
    parser.add_argument("--typst", default="typst", help="Typst 可执行文件名称或完整路径")
    parser.add_argument("--source", type=Path, default=REPORT_SOURCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()

    executable = shutil.which(arguments.typst) or str(Path(arguments.typst))
    if not Path(executable).is_file():
        raise FileNotFoundError(f"未找到 Typst 可执行文件：{arguments.typst}")

    source = arguments.source.resolve(strict=True)
    for relative in REQUIRED_FIGURES:
        target = ROOT / relative
        if not target.is_file():
            raise FileNotFoundError(f"编译报告缺少所需配图：{target}")

    output = arguments.out.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as staging:
        rendered = Path(staging) / output.name
        subprocess.run(
            [executable, "compile", "--root", str(ROOT), str(source), str(rendered)],
            cwd=ROOT,
            check=True,
        )
        rendered.replace(output)
    print(output)


if __name__ == "__main__":
    main()
