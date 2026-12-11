import argparse
import csv
import hashlib
import json
import os
import shutil
from pathlib import Path
from urllib.parse import quote

PROJECT = Path(__file__).resolve().parents[2]


def export(target):
    target = Path(target).resolve()
    target.mkdir(parents=True, exist_ok=True)
    (target / "背景").mkdir(exist_ok=True)
    shutil.copyfile(
        Path(__file__).with_name("backgrounds") / "tie-dye.png",
        target / "背景/斜向扎染背景.png",
    )

    def url(path):
        return quote(os.path.relpath(PROJECT / path, target).replace("\\", "/"), safe="/")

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
        hashes = [
            hashlib.sha256(
                (PROJECT / "runs" / exp / sample / "round_00/image.png").read_bytes()
            ).hexdigest()
            for exp in groups
        ]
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
    with (PROJECT / "outputs/tables/role4_paired_summary.csv").open(
        "w", encoding="utf-8", newline=""
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=list(paired[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(paired)
    data = {}
    for exp in ("exp1_baseline", "exp2_short_prompt", "exp4_video"):
        data[exp] = {}
        for folder in sorted((PROJECT / "runs" / exp).iterdir()):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            sample = folder.name
            audit = json.loads(
                (PROJECT / "outputs/vision/analysis_manifest" / exp / f"{sample}.json").read_text(
                    encoding="utf-8"
                )
            )
            records = []
            for number in range(4 if exp == "exp4_video" else 6):
                media = "video.mp4" if exp == "exp4_video" else "image.png"
                records.append(
                    {
                        "media": url(f"runs/{exp}/{sample}/round_{number:02d}/{media}"),
                        "description": (folder / f"round_{number:02d}/description.txt").read_text(
                            encoding="utf-8"
                        )
                        if number
                        else "第 0 轮为原始素材。",
                        "metrics": metrics[exp, sample, number],
                        "heat": url(
                            f"outputs/vision/ssim_heatmap/{exp}/{sample}_round_{number:02d}.png"
                        ),
                        "edge": url(
                            f"outputs/vision/edge_overlay/{exp}/{sample}_round_{number:02d}.png"
                        ),
                    }
                )
            data[exp][sample] = {
                "rounds": records,
                "palette": url(f"outputs/vision/palette_strip/{exp}/{sample}_palette_barcode.png"),
                "flow": url(f"outputs/vision/video_flow/{sample}_strip_and_flow.png"),
                "audit": audit,
            }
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
    poster = data["exp1_baseline"]["poster_01"]["rounds"]
    hub = hub.replace("__R0__", poster[0]["media"]).replace("__R5__", poster[5]["media"])
    (target / "设计方案.html").write_text(hub, encoding="utf-8")
    for name in ("开始审阅.html", "C_米色修订版.html"):
        shutil.copyfile(target / "C_图像档案.html", target / name)
    for source, name in (
        ("outputs/tables/vision_metrics.csv", "vision_metrics.csv"),
        ("outputs/tables/role4_paired_summary.csv", "role4_paired_summary.csv"),
        ("docs/role4_local_review.md", "本机审阅说明.md"),
        ("docs/role4_p11_p12_handoff.md", "P11-P12讲稿和演示步骤.md"),
        ("docs/role4_release.md", "role4_release.md"),
        ("docs/role4_p11_p12_handoff.md", "role4_p11_p12_handoff.md"),
        ("docs/role4_design_review.md", "role4_design_review.md"),
    ):
        shutil.copyfile(PROJECT / source, target / name)
    (target / "PPT配图").mkdir(exist_ok=True)
    for name in ("P11_static_overview.png", "P12_video_overview.png"):
        shutil.copyfile(PROJECT / "outputs/figures/role4_ppt" / name, target / "PPT配图" / name)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="从正式归档导出本地展示页")
    parser.add_argument(
        "--target", type=Path, default=PROJECT.parent / "大作业/角色4-本机审阅_20261210"
    )
    print(export(parser.parse_args().target))
