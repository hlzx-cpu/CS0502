import argparse
import csv
import hashlib
import json
from pathlib import Path

from .archive import IMAGE_EXPERIMENTS, available_samples, read_sample
from .color_palette import color_metrics, extract_palette, render_barcode
from .rendering import read_rgb, setup_font
from .spatial_diff import render_edges, render_heatmap, spatial_metrics

FIELDS = [
    "exp_id",
    "sample_id",
    "category",
    "modality",
    "round",
    "ssim_to_r0",
    "ssim_to_prev",
    "edge_iou_to_r0",
    "hsv_corr_to_r0",
    "hsv_bhattacharyya_to_r0",
    "mean_saturation",
    "palette_hex_json",
    "optical_flow_energy",
]


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def update_table(path, rows, selected):
    previous = []
    if path.exists():
        with path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != FIELDS:
                raise ValueError(f"{path}: 已有指标表列名不符合约定")
            previous = [row for row in reader if (row["exp_id"], row["sample_id"]) not in selected]
    combined = previous + rows
    keys = [(r["exp_id"], r["sample_id"], int(r["round"])) for r in combined]
    if len(keys) != len(set(keys)):
        raise ValueError(f"{path}: 已有指标表包含重复索引")
    combined.sort(key=lambda row: (row["exp_id"], row["sample_id"], int(row["round"])))
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_suffix(".csv.tmp")
    with staged.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(combined)
    staged.replace(path)


def run_analysis(runs_dir, output_dir, experiments, samples=None):
    runs_dir, output_dir = Path(runs_dir), Path(output_dir)
    selected = []
    archives = {}
    # 先校验所选归档，避免缺失轮次被误当成完整实验。
    for exp_id in experiments:
        if exp_id not in IMAGE_EXPERIMENTS:
            raise ValueError(f"当前阶段仅支持静态图像实验：{exp_id}")
        available = available_samples(runs_dir, exp_id)
        targets = list(samples) if samples else available
        if not targets:
            raise ValueError(f"{exp_id}: 没有可分析的样本")
        if len(targets) != len(set(targets)):
            raise ValueError("样本参数重复")
        for sample_id in targets:
            if sample_id not in available:
                raise ValueError(f"{exp_id}: 找不到样本 {sample_id}")
            key = (exp_id, sample_id)
            selected.append(key)
            archives[key] = read_sample(runs_dir, *key)
    if len(selected) != len(set(selected)):
        raise ValueError("实验参数重复")
    setup_font()
    rows = []
    for (exp_id, sample_id), records in archives.items():
        images, sizes = zip(*(read_rgb(record.image_path) for record in records))
        palettes, saturations, audit = [], [], []
        for number, (image, record) in enumerate(zip(images, records)):
            spatial, distortion, edges = spatial_metrics(
                images[0], image, images[max(0, number - 1)]
            )
            palette = extract_palette(image)
            color = color_metrics(images[0], image)
            palettes.append(palette)
            saturations.append(color["mean_saturation"])
            row = {
                key: record.metadata[key]
                for key in ("exp_id", "sample_id", "category", "modality", "round")
            }
            row.update(spatial, **color)
            row["palette_hex_json"] = json.dumps([p["hex"] for p in palette])
            # 静态图像没有光流值，CSV 留空供下游识别缺测。
            row["optical_flow_energy"] = ""
            rows.append(row)
            filename = f"{sample_id}_round_{number:02d}.png"
            title = f"{exp_id} / {sample_id} / 第 {number} 轮"
            render_heatmap(
                images[0],
                image,
                distortion,
                output_dir / "vision/ssim_heatmap" / exp_id / filename,
                title,
                spatial["ssim_to_r0"],
            )
            render_edges(
                edges,
                output_dir / "vision/edge_overlay" / exp_id / filename,
                title,
                spatial["edge_iou_to_r0"],
            )
            audit.append(
                {
                    "round": number,
                    "original_size": sizes[number],
                    "sha256": file_hash(record.image_path),
                    "metadata_sha256": file_hash(record.path / "metadata.json"),
                    "description_sha256": file_hash(record.path / "description.txt")
                    if number
                    else None,
                    "palette": palette,
                }
            )
        render_barcode(
            images,
            palettes,
            saturations,
            output_dir / "vision/palette_strip" / exp_id / f"{sample_id}_palette_barcode.png",
            f"{exp_id} / {sample_id}",
        )
        audit_path = output_dir / "vision/analysis_manifest" / exp_id / f"{sample_id}.json"
        audit_path.parent.mkdir(parents=True, exist_ok=True)
        audit_path.write_text(
            json.dumps(
                {
                    "exp_id": exp_id,
                    "sample_id": sample_id,
                    "config_sha256": file_hash(runs_dir / exp_id / "experiment_config.json"),
                    "spatial_size": [512, 512],
                    "palette_size": [256, 256],
                    "rounds": audit,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"完成 {exp_id} / {sample_id}：6 轮", flush=True)
    update_table(output_dir / "tables/vision_metrics.csv", rows, set(selected))
    return rows


def main():
    parser = argparse.ArgumentParser(description="离线计算静态图像视觉指标与分析图")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--experiments", nargs="+", default=["exp1_baseline", "exp2_short_prompt"])
    parser.add_argument("--samples", nargs="+", help="先验收 poster_01，再移除此参数处理已下载样本")
    args = parser.parse_args()
    rows = run_analysis(args.runs_dir, args.output_dir, args.experiments, args.samples)
    print(f"本次写入 {len(rows)} 行：{args.output_dir / 'tables/vision_metrics.csv'}")


if __name__ == "__main__":
    main()
