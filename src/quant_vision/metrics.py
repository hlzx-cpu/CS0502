import csv
import hashlib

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
