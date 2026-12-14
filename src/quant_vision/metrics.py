import csv
import hashlib
import json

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
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def paired_image_samples(runs, rows, experiments):
    sample_sets = [
        {row["sample_id"] for row in rows if row["exp_id"] == exp and int(row["round"]) == 5}
        for exp in experiments
    ]
    samples = sorted(set.intersection(*sample_sets)) if sample_sets else []
    if not samples:
        raise ValueError("没有可用于对照的共同样本")
    for sample in samples:
        hashes = {file_hash(runs / exp / sample / "round_00/image.png") for exp in experiments}
        if len(hashes) != 1:
            raise ValueError(f"{sample}: 各组原始图片不一致，无法配对")
    return samples


def read_analysis_manifest(runs, outputs, exp_id, sample_id):
    root = runs / exp_id
    path = outputs / "vision/analysis_manifest" / exp_id / f"{sample_id}.json"
    audit = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(audit, dict) or (audit.get("exp_id"), audit.get("sample_id")) != (
        exp_id,
        sample_id,
    ):
        raise ValueError(f"{path}: 分析清单的实验组或样本不匹配")
    if audit.get("config_sha256") != file_hash(root / "experiment_config.json"):
        raise ValueError(f"{path}: 实验配置已变化，请重新导出视觉分析。")

    is_video = exp_id == "exp4_video"
    rounds = audit.get("rounds")
    if not isinstance(rounds, list) or len(rounds) != (4 if is_video else 6):
        raise ValueError(f"{path}: 分析清单的轮次数量不匹配")
    media, media_hash, label = (
        ("video.mp4", "video_sha256", "视频") if is_video else ("image.png", "sha256", "图片")
    )
    for number, saved in enumerate(rounds):
        folder = root / sample_id / f"round_{number:02d}"
        if not isinstance(saved, dict) or saved.get("round") != number:
            raise ValueError(f"{path}: 第 {number} 轮分析记录不匹配")
        sources = [(media, media_hash, label), ("metadata.json", "metadata_sha256", "元数据")]
        if number:
            sources.append(("description.txt", "description_sha256", "描述"))
        for filename, key, label_text in sources:
            if saved.get(key) != file_hash(folder / filename):
                raise ValueError(
                    f"{folder}: 第 {number} 轮{label_text}已变化，请重新导出视觉分析。"
                )
    return audit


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
