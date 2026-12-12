import json
import math
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import yaml

IMAGE_GROUPS = {"exp3a_vlm_terra", "exp3b_t2i_flux"}
VIDEO_GROUP = "exp4_video"
CATEGORIES = {"photo", "comic", "poster", "chart"}
VIDEO_SAMPLES = ("action_01_wave", "action_02_drink", "action_03_point", "action_04_heart")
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
SNAPSHOT = "experiment_config.json"
SHANGHAI = timezone(timedelta(hours=8))


@dataclass(frozen=True)
class Sample:
    path: Path
    category: str

    @property
    def sample_id(self) -> str:
        return self.path.stem


@dataclass(frozen=True)
class Experiment:
    exp_id: str
    rounds: int
    describer: str
    generator: str
    prompt_mode: str
    system_prompt: str
    user_prompt: str
    samples: tuple[Sample, ...]
    thinking_level: str | None = None

    @property
    def modality(self) -> str:
        return "video" if self.exp_id == VIDEO_GROUP else "image"

    @property
    def media_file(self) -> str:
        return "video.mp4" if self.modality == "video" else "image.png"


def load_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        raise ValueError(f"{path}: YAML 格式错误") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path}: 需要 YAML 映射")
    return data


def load_experiment(path: Path, modality: str) -> Experiment:
    data = load_yaml(path)
    fields = ("exp_id", "describer", "generator", "prompt_mode", "system_prompt", "user_prompt")
    if any(not isinstance(data.get(key), str) or not data[key].strip() for key in fields):
        raise ValueError(f"{path}: 实验标识、模型及提示词必须为非空文本")
    is_video = modality == "video"
    groups = {VIDEO_GROUP} if is_video else IMAGE_GROUPS
    rounds = data.get("rounds")
    if (
        data["exp_id"] not in groups
        or type(rounds) is not int
        or not 1 <= rounds <= (3 if is_video else 5)
    ):
        raise ValueError(f"{path}: 实验组或轮数无效")
    if data["prompt_mode"] != ("video_temporal" if is_video else "detailed"):
        raise ValueError(f"{path}: 提示词模式无效")
    thinking = data.get("thinking_level")
    if is_video and thinking != "high":
        raise ValueError(f"{path}: 视频实验的 thinking_level 必须为 high")
    entries = data.get("samples")
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{path}: 缺少样本清单")

    samples = []
    ids = set()
    for entry in entries:
        if not isinstance(entry, str):
            raise ValueError(f"{path}: 样本路径必须是文本")
        asset = Path(entry)
        category = "action_video" if is_video else asset.parent.name
        if is_video:
            valid = (
                asset.parent == Path("assets/videos")
                and asset.suffix == ".mp4"
                and asset.stem in VIDEO_SAMPLES
            )
            relative = Path(asset.name)
        else:
            valid = (
                category in CATEGORIES
                and asset.parent == Path("assets/images") / category
                and re.fullmatch(rf"{category}_0[1-4]\.png", asset.name) is not None
            )
            relative = Path(category) / asset.name
        if not valid or asset.stem in ids:
            raise ValueError(f"{path}: 样本路径无效或重复 {entry}")
        ids.add(asset.stem)
        samples.append(Sample(relative, category))
    return Experiment(
        rounds=rounds,
        samples=tuple(samples),
        thinking_level=thinking,
        **{key: data[key] for key in fields},
    )


def read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: 需要 JSON 对象")
    return data


def write_json(path: Path, data: dict) -> None:
    with TemporaryDirectory(dir=path.parent) as temporary:
        staging = Path(temporary) / path.name
        staging.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        staging.replace(path)


def round_path(root: Path, exp_id: str, sample_id: str, number: int) -> Path:
    return root / exp_id / sample_id / f"round_{number:02d}"


def hash_media(path: Path) -> str:
    with path.open("rb") as source:
        return file_digest(source, sha256).hexdigest()


def round_fields(experiment: Experiment, sample: Sample, number: int) -> dict:
    return {
        "exp_id": experiment.exp_id,
        "sample_id": sample.sample_id,
        "category": sample.category,
        "modality": experiment.modality,
        "round": number,
        "describer": experiment.describer if number else None,
        "generator": experiment.generator if number else None,
        "prompt_mode": experiment.prompt_mode,
        "system_prompt": experiment.system_prompt,
        "media_file": experiment.media_file,
    }


def read_round(path: Path, validate_media, expected: dict | None = None) -> dict:
    record = read_json(path / "metadata.json")
    if record.keys() != METADATA_FIELDS:
        raise ValueError(f"{path}: 元数据须包含约定的 14 个字段")
    number = record["round"]
    if type(number) is not int or not 0 <= number <= 5 or path.name != f"round_{number:02d}":
        raise ValueError(f"{path}: 元数据轮次与目录不一致")
    if any(
        not isinstance(record[key], str) or not record[key].strip()
        for key in ("exp_id", "sample_id", "category", "system_prompt", "prompt_mode")
    ):
        raise ValueError(f"{path}: 必填文本字段为空")
    modality = record["modality"]
    if (
        (
            modality == "video"
            and (
                record["media_file"] != "video.mp4"
                or record["category"] != "action_video"
                or number > 3
            )
        )
        or (
            modality == "image"
            and (record["media_file"] != "image.png" or record["category"] not in CATEGORIES)
        )
        or modality not in ("image", "video")
    ):
        raise ValueError(f"{path}: 媒体名称、类别或轮次无效")
    if expected and any(record[key] != value for key, value in expected.items()):
        raise ValueError(f"{path}: 元数据与实验配置或路径不一致")
    for key in ("elapsed_describer_sec", "elapsed_generator_sec"):
        value = record[key]
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or value < 0
            or (number == 0 and value != 0)
        ):
            raise ValueError(f"{path}: {key} 必须是有效的非负秒数")
    timestamp = record["created_at"]
    if not isinstance(timestamp, str) or datetime.fromisoformat(timestamp).utcoffset() is None:
        raise ValueError(f"{path}: created_at 缺少有效时区")
    if number == 0:
        if any(record[key] is not None for key in ("describer", "generator", "description")):
            raise ValueError(f"{path}: 第 0 轮的模型和描述须为 null")
    else:
        if any(
            not isinstance(record[key], str) or not record[key].strip()
            for key in ("describer", "generator")
        ):
            raise ValueError(f"{path}: 模型标识缺失")
        text = (path / "description.txt").read_text(encoding="utf-8")
        if not text.strip() or text != record["description"]:
            raise ValueError(f"{path}: 描述文本为空或与元数据不一致")
    validate_media(path / record["media_file"])
    return record


def publish_round(
    path: Path,
    fields: dict,
    media: bytes,
    validate_media,
    description: str | None = None,
    elapsed: tuple[float, float] = (0, 0),
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".round-", dir=path.parent) as temporary:
        staging = Path(temporary) / path.name
        staging.mkdir()
        (staging / fields["media_file"]).write_bytes(media)
        if description is not None:
            (staging / "description.txt").write_text(description, encoding="utf-8", newline="\n")
        record = {
            **fields,
            "description": description,
            "elapsed_describer_sec": round(elapsed[0], 3),
            "elapsed_generator_sec": round(elapsed[1], 3),
            "created_at": datetime.now(SHANGHAI).isoformat(timespec="seconds"),
        }
        write_json(staging / "metadata.json", record)
        read_round(staging, validate_media, fields)
        staging.rename(path)


def snapshot_for(experiment: Experiment, **parameters) -> dict:
    return {
        "describer": experiment.describer,
        "generator": experiment.generator,
        "prompt_mode": experiment.prompt_mode,
        "system_prompt": experiment.system_prompt,
        "user_prompt": experiment.user_prompt,
        **parameters,
    }


def check_snapshot(directory: Path, expected: dict, create: bool = False) -> None:
    snapshot = directory / SNAPSHOT
    if snapshot.exists():
        if read_json(snapshot) != expected:
            raise ValueError(f"{snapshot}: 配置与归档快照不一致")
    elif not create or any(directory.glob("*/round_*")):
        raise ValueError(f"{snapshot}: 缺少实验配置快照，请从原归档恢复")
    else:
        directory.mkdir(parents=True, exist_ok=True)
        write_json(snapshot, expected)


def check_relay_snapshot(directory: Path, recipe: dict, sites: dict | None = None) -> None:
    """传入当前站点表示即将运行；离线校验仅检查存档自身。"""
    path = directory / SNAPSHOT
    exists = path.exists()
    stored = read_json(path) if exists else {}
    saved_sites_present = "relay_sites" in stored
    if saved_sites_present:
        saved = stored.pop("relay_sites")
        if (
            not isinstance(saved, dict)
            or saved.keys() != {"describer", "generator"}
            or not all(
                isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for v in saved.values()
            )
        ):
            raise ValueError(f"{path}: 中转站标识格式无效")
        if sites is not None and saved != sites:
            raise ValueError(f"{path}: 中转站已改变，请使用新的归档目录")
    if exists and stored != recipe:
        raise ValueError(f"{path}: 配置与归档快照不一致")
    if sites is None:
        if not exists:
            raise ValueError(f"{path}: 缺少实验配置快照")
        return
    if saved_sites_present:
        return
    state = directory.parent / ".role2" / directory.name
    if any(p.name != "round_00" for p in directory.glob("*/round_*")) or any(
        state.rglob("*pending.json")
    ):
        raise ValueError(f"{path}: 旧归档缺少中转站标识，请使用新的归档目录")
    if not exists and any(directory.glob("*/round_*")):
        raise ValueError(f"{path}: 缺少实验配置快照，请恢复快照或使用新的归档目录")
    directory.mkdir(parents=True, exist_ok=True)
    write_json(path, {**recipe, "relay_sites": sites})


@contextmanager
def experiment_lock(root: Path, exp_id: str):
    state = root / ".role2" / exp_id
    state.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(state / "run.lock.sqlite3", timeout=0)
    try:
        try:
            connection.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            raise ValueError(f"{exp_id}: 归档已锁定，请检查是否有运行中的进程") from None
        yield state
    finally:
        connection.close()


def ensure_original(root, experiment, sample, assets, validate_media):
    path = round_path(root, experiment.exp_id, sample.sample_id, 0)
    original = assets / sample.path
    validate_media(original)
    fields = round_fields(experiment, sample, 0)
    if not path.exists():
        publish_round(path, fields, original.read_bytes(), validate_media)
    read_round(path, validate_media, fields)
    if hash_media(original) != hash_media(path / experiment.media_file):
        raise ValueError(f"{path}: 第 0 轮 SHA-256 与原始素材不一致")


def verify(root, experiment, samples, limit, validate_media):
    for sample in samples:
        sample_dir = root / experiment.exp_id / sample.sample_id
        for number in range(limit + 1):
            path = round_path(root, experiment.exp_id, sample.sample_id, number)
            read_round(path, validate_media, round_fields(experiment, sample, number))
        if limit == experiment.rounds:
            names = {f"round_{number:02d}" for number in range(limit + 1)}
            if names != {path.name for path in sample_dir.glob("round_*")}:
                raise ValueError(f"{sample_dir}: 存在配置外的轮次")
    if samples == experiment.samples:
        exp_dir = root / experiment.exp_id
        found = {
            path.name
            for path in exp_dir.iterdir()
            if path.is_dir() and not path.name.startswith(".")
        }
        if found != {sample.sample_id for sample in samples}:
            raise ValueError(f"{exp_dir}: 样本目录与配置不一致")
    print(f"{experiment.exp_id}：{len(samples)} 个样本，各 {limit + 1} 轮通过校验（含第 0 轮）")


def new_round_state(path: Path, state: dict) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {**state, "local_request_id": uuid4().hex}
    write_json(path, data)
    return data
