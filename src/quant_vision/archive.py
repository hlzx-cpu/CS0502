import json
from dataclasses import dataclass
from pathlib import Path

from .rendering import read_rgb

METADATA_FIELDS = {
    "exp_id",
    "sample_id",
    "category",
    "modality",
    "round",
    "describer",
    "generator",
    "prompt_mode",
    "system_prompt",
    "description",
    "media_file",
    "elapsed_describer_sec",
    "elapsed_generator_sec",
    "created_at",
}
IMAGE_EXPERIMENTS = ("exp1_baseline", "exp2_short_prompt", "exp3a_vlm_terra", "exp3b_t2i_flux")
IMAGE_LABELS = dict(
    zip(
        IMAGE_EXPERIMENTS,
        ("组 1　详细描述", "组 2　简短描述", "组 3A　更换理解模型", "组 3B　更换生成模型"),
    )
)
IMAGE_ROUNDS = tuple(f"round_{i:02d}" for i in range(6))
PARTIAL_IMAGE_SAMPLE = ("exp2_short_prompt", "chart_04")


@dataclass
class RoundRecord:
    path: Path
    metadata: dict
    description: str | None

    @property
    def image_path(self):
        return self.path / "image.png"


def read_sample(runs_dir, exp_id, sample_id, *, allow_incomplete=False):
    root = Path(runs_dir) / exp_id
    snapshot_path = root / "experiment_config.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    required = {"describer", "generator", "prompt_mode", "system_prompt"}
    if not required <= snapshot.keys():
        raise ValueError(f"{snapshot_path}: 缺少实验参数字段")
    sample_dir = root / sample_id
    actual = {path.name for path in sample_dir.glob("round_*") if path.is_dir()}
    is_prefix = 2 <= len(actual) < len(IMAGE_ROUNDS) and actual == set(IMAGE_ROUNDS[: len(actual)])
    if actual != set(IMAGE_ROUNDS) and not (
        allow_incomplete and (exp_id, sample_id) == PARTIAL_IMAGE_SAMPLE and is_prefix
    ):
        raise ValueError(f"{sample_dir}: 需要完整的 round_00 至 round_05，实际为 {sorted(actual)}")
    records = []
    category = None
    for number in range(len(actual)):
        path = sample_dir / f"round_{number:02d}"
        metadata = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
        if not isinstance(metadata, dict) or metadata.keys() != METADATA_FIELDS:
            raise ValueError(f"{path}: metadata.json 不符合 14 字段约定")
        expected = {
            "exp_id": exp_id,
            "sample_id": sample_id,
            "round": number,
            "modality": "image",
            "media_file": "image.png",
        }
        expected.update({key: snapshot[key] for key in ("prompt_mode", "system_prompt")})
        expected.update(
            {key: snapshot[key] if number else None for key in ("describer", "generator")}
        )
        for key, value in expected.items():
            if metadata[key] != value or (key == "round" and type(metadata[key]) is not int):
                raise ValueError(f"{path}: {key} 与目录或实验配置不一致")
        if metadata["category"] not in ("photo", "comic", "poster", "chart"):
            raise ValueError(f"{path}: 图片类别无效")
        category = category or metadata["category"]
        if category != metadata["category"]:
            raise ValueError(f"{path}: 样本类别跨轮次变化")
        description = None
        if number:
            description = (path / "description.txt").read_text(encoding="utf-8")
            if not description.strip() or description != metadata["description"]:
                raise ValueError(f"{path}: 描述为空或与元数据不一致")
        elif metadata["description"] is not None:
            raise ValueError(f"{path}: 第 0 轮描述应为 null")
        read_rgb(path / "image.png")
        records.append(RoundRecord(path, metadata, description))
    return records


def available_samples(runs_dir, exp_id):
    root = Path(runs_dir) / exp_id
    if not root.is_dir():
        raise FileNotFoundError(f"实验目录不存在：{root}")
    return sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))


def incomplete_sample_note(runs_dir, exp_id, sample_id):
    if (exp_id, sample_id) != PARTIAL_IMAGE_SAMPLE:
        return None
    folder = Path(runs_dir) / exp_id / sample_id
    actual = {path.name for path in folder.glob("round_*") if path.is_dir()}
    expected = set(IMAGE_ROUNDS)
    if actual and actual < expected:
        missing = "、".join(str(i) for i, name in enumerate(IMAGE_ROUNDS) if name not in actual)
        return f"组 2 的 chart_04 缺少第 {missing} 轮，暂不纳入完整传递链分析。"
    return None
