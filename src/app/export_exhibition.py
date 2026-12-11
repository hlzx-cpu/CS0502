import argparse
import csv
import json
import os
import shutil
from pathlib import Path
from urllib.parse import quote

from src.quant_vision.metrics import file_hash, read_analysis_manifest

PROJECT = Path(__file__).resolve().parents[2]


def export(target):
    target = Path(target).resolve()
    runs = PROJECT / "runs"
    outputs = PROJECT / "outputs"

    def url(path):
        if not path.is_file():
            raise FileNotFoundError(path)
        return quote(os.path.relpath(path, target).replace("\\", "/"), safe="/")

    with (PROJECT / "outputs/tables/vision_metrics.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    metrics = {(r["exp_id"], r["sample_id"], int(r["round"])): r for r in rows}
    common = sorted(
        {r["sample_id"] for r in rows if r["exp_id"] == "exp1_baseline"}
        & {r["sample_id"] for r in rows if r["exp_id"] == "exp2_short_prompt"}
    )
    paired = []
    for sample in common:
        groups = ("exp1_baseline", "exp2_short_prompt")
        hashes = [file_hash(runs / exp / sample / "round_00/image.png") for exp in groups]
        if hashes[0] != hashes[1]:
            raise ValueError(f"{sample}: 两组原始图片不一致，无法配对")
        a, b = [metrics[exp, sample, 5] for exp in groups]
        paired.append(
            {
                "sample_id": sample,
                "category": a["category"],
                "baseline_ssim_r5": a["ssim_to_r0"],
                "short_ssim_r5": b["ssim_to_r0"],
                "baseline_saturation_r5": a["mean_saturation"],
                "short_saturation_r5": b["mean_saturation"],
            }
        )
    if not paired:
        raise ValueError("没有可用于展示的两组共同样本")
    data = {}
    for exp in ("exp1_baseline", "exp2_short_prompt", "exp4_video"):
        data[exp] = {}
        is_video = exp == "exp4_video"
        for folder in sorted((runs / exp).iterdir()):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            sample = folder.name
            audit = read_analysis_manifest(runs, outputs, exp, sample)
            records = []
            for number in range(4 if is_video else 6):
                media = "video.mp4" if is_video else "image.png"
                directory = folder / f"round_{number:02d}"
                record = {
                    "media": url(directory / media),
                    "description": (directory / "description.txt").read_text(encoding="utf-8")
                    if number
                    else "第 0 轮为原始素材。",
                    "metrics": metrics[exp, sample, number],
                }
                if not is_video:
                    filename = f"{sample}_round_{number:02d}.png"
                    record["heat"] = url(outputs / "vision/ssim_heatmap" / exp / filename)
                    record["edge"] = url(outputs / "vision/edge_overlay" / exp / filename)
                records.append(record)
            sample_data = {"rounds": records, "audit": audit}
            if is_video:
                sample_data["flow"] = url(
                    outputs / "vision/video_flow" / f"{sample}_strip_and_flow.png"
                )
            else:
                sample_data["palette"] = url(
                    outputs / "vision/palette_strip" / exp / f"{sample}_palette_barcode.png"
                )
            data[exp][sample] = sample_data

    poster = data["exp1_baseline"]["poster_01"]["rounds"]
    background = Path(__file__).with_name("backgrounds") / "tie-dye.png"
    copies = [
        (background, "背景/斜向扎染背景.png"),
        (outputs / "figures/role4_ppt/P11_static_overview.png", "PPT配图/P11_static_overview.png"),
        (outputs / "figures/role4_ppt/P12_video_overview.png", "PPT配图/P12_video_overview.png"),
        (outputs / "tables/vision_metrics.csv", "vision_metrics.csv"),
        (PROJECT / "docs/role4_local_review.md", "本机审阅说明.md"),
        (PROJECT / "docs/role4_p11_p12_handoff.md", "P11-P12讲稿和演示步骤.md"),
        (PROJECT / "docs/role4_release.md", "role4_release.md"),
        (PROJECT / "docs/role4_p11_p12_handoff.md", "role4_p11_p12_handoff.md"),
        (PROJECT / "docs/role4_design_review.md", "role4_design_review.md"),
    ]
    for source, _ in copies:
        if not source.is_file():
            raise FileNotFoundError(source)
    paired_table = outputs / "tables/role4_paired_summary.csv"
    with paired_table.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(paired[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(paired)
    copies.append((paired_table, "role4_paired_summary.csv"))
    for source, name in copies:
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    template = Path(__file__).with_name("exhibition.html").read_text(encoding="utf-8")
    for theme, name in (
        ("gallery", "A_白色画廊.html"),
        ("cinema", "B_深色放映室.html"),
        ("archive", "C_图像档案.html"),
    ):
        (target / name).write_text(
            template.replace("__THEME__", theme).replace(
                "__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
            ),
            encoding="utf-8",
        )
    hub = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>展示页设计方案</title><style>
    *{box-sizing:border-box}body{font:15px/1.8 'Microsoft YaHei','微软雅黑',sans-serif;color:#191919;background:#fff;margin:0;padding:60px 7vw}h1{font:40px/1.4 SimSun,'宋体',serif;margin:0 0 18px}p{color:#666;max-width:70ch}main{max-width:1150px;margin:auto}.options{display:grid;grid-template-columns:repeat(3,1fr);gap:28px;margin-top:48px}a{display:block;color:inherit;text-decoration:none;border-bottom:1px solid #ccc;padding-bottom:22px}a:focus-visible{outline:2px solid #5379af;outline-offset:5px}h2{font-size:22px;font-weight:400}.preview{height:240px;background:#f1f1f1;padding:28px;display:flex;align-items:center;justify-content:center;gap:14px}.preview img{height:160px;max-width:46%;object-fit:contain}.dark{background:#202328}.catalogue{background:#eeeee9;border-left:32px solid #dddcd5}.options p{font-size:13px}.meta{font-size:12px;color:#777;margin-top:50px}@media(max-width:800px){.options{grid-template-columns:1fr}body{padding:35px 6vw}h1{font-size:30px}}</style><main><h1>展示页，三个方向</h1><p>三版使用相同的真实实验数据，均可切换样本、轮次、图片分析与动作视频。请先比较整体布局与阅读感受，再确定最终采用的一版。</p><div class="options">
    <a href="A_白色画廊.html"><div class="preview"><img src="__R0__" alt="原图"><img src="__R5__" alt="第5轮"></div><h2>A　白色画廊</h2><p>居中导航与对称对照。宋体主标题、微软雅黑正文，图片优先，适合课堂展示。</p></a>
    <a href="B_深色放映室.html"><div class="preview dark"><img src="__R0__" alt="原图"><img src="__R5__" alt="第5轮"></div><h2>B　深色放映室</h2><p>左侧实验控制与宽幅画面。统一微软雅黑，减少投影时的背景亮度，方便切换演示。</p></a>
    <a href="C_图像档案.html"><div class="preview catalogue"><img src="__R0__" alt="原图"><img src="__R5__" alt="第5轮"></div><h2>C　图像档案</h2><p>固定左侧目录与不对称图版。宋体主标题、微软雅黑信息，适合逐项阅读与讲解。</p></a></div><p class="meta">本机设计审阅版，尚未上传。手机窗口可自动重排；各版页脚均可返回此处。</p></main></html>"""
    hub = hub.replace("__R0__", poster[0]["media"]).replace("__R5__", poster[5]["media"])
    (target / "设计方案.html").write_text(hub, encoding="utf-8")
    for name in ("开始审阅.html", "C_米色修订版.html"):
        shutil.copyfile(target / "C_图像档案.html", target / name)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="从正式归档导出本地展示页")
    parser.add_argument(
        "--target", type=Path, default=PROJECT.parent / "大作业/角色4-本机审阅_20261210"
    )
    print(export(parser.parse_args().target))
