import errno
import json
import math
import os
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

if os.name == "nt":
    import msvcrt
else:
    import fcntl

from .config import ExperimentConfig, Sample
from .relay_client import IMAGE_SIZE, MAX_TOKENS, TEMPERATURE, RelayClient, png_bytes

SHORT_DESCRIPTION_LIMIT = 30
EXPERIMENT_CONFIG_FILE = "experiment_config.json"
METADATA_FIELDS = frozenset(
    {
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
)


def _round_path(sample_dir: Path, round_number: int) -> Path:
    return sample_dir / f"round_{round_number:02d}"


def _write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _valid_description(text: str, prompt_mode: str) -> bool:
    if not text.strip():
        return False
    if prompt_mode == "short":
        count = sum(
            not char.isspace() and not unicodedata.category(char).startswith("P") for char in text
        )
        return count <= SHORT_DESCRIPTION_LIMIT and any(
            char == "〇"
            or unicodedata.name(char, "").startswith(
                ("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH")
            )
            for char in text
        )
    return True


def _read_round(round_dir: Path) -> dict:
    metadata = json.loads((round_dir / "metadata.json").read_text(encoding="utf-8"))
    if not isinstance(metadata, dict) or metadata.keys() != METADATA_FIELDS:
        raise ValueError("metadata.json 字段与 14 字段契约不符")
    number = metadata["round"]
    if type(number) is not int or not 0 <= number <= 5 or round_dir.name != f"round_{number:02d}":
        raise ValueError("轮次编号与目录不符")
    for key in ("exp_id", "sample_id", "category", "system_prompt"):
        if not isinstance(metadata[key], str) or not metadata[key].strip():
            raise ValueError(f"{key} 必须是非空文本")
    if metadata["modality"] != "image" or metadata["media_file"] != "image.png":
        raise ValueError("图像归档的媒体字段不符")
    if metadata["prompt_mode"] not in ("detailed", "short"):
        raise ValueError("prompt_mode 无效")

    for key in ("elapsed_describer_sec", "elapsed_generator_sec"):
        elapsed = metadata[key]
        if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
            raise ValueError(f"{key} 必须是非负有限秒数")
    timestamp = metadata["created_at"]
    if not isinstance(timestamp, str) or datetime.fromisoformat(timestamp).utcoffset() is None:
        raise ValueError("created_at 缺少有效的带时区时间戳")

    raw = (round_dir / "image.png").read_bytes()
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("image.png 必须是 PNG")
    png_bytes(raw)
    if number == 0:
        if any(metadata[key] is not None for key in ("describer", "generator", "description")):
            raise ValueError("第 0 轮的模型与描述字段必须为 null")
    else:
        for key in ("describer", "generator"):
            if not isinstance(metadata[key], str) or not metadata[key].strip():
                raise ValueError(f"{key} 必须是非空文本")
        description = (round_dir / "description.txt").read_text(encoding="utf-8")
        if description != metadata["description"] or not _valid_description(
            description, metadata["prompt_mode"]
        ):
            raise ValueError("description.txt 为空、不符合提示词限制或与元数据不一致")
    return metadata


def is_round_complete(round_dir: Path) -> bool:
    try:
        _read_round(round_dir)
    except (OSError, ValueError, OverflowError):
        return False
    return True


def _expected_metadata(config: ExperimentConfig, sample: Sample, number: int) -> dict:
    return {
        "exp_id": config.exp_id,
        "sample_id": sample.sample_id,
        "category": sample.category,
        "modality": "image",
        "round": number,
        "describer": config.describer if number else None,
        "generator": config.generator if number else None,
        "prompt_mode": config.prompt_mode,
        "system_prompt": config.system_prompt,
        "media_file": "image.png",
    }


def _check_metadata(path: Path, metadata: dict, config: ExperimentConfig, sample: Sample) -> None:
    expected = _expected_metadata(config, sample, metadata["round"])
    for key, value in expected.items():
        if metadata[key] != value:
            raise ValueError(f"{path}: {key} 与当前配置不一致，请核对归档来源和配置")


def _experiment_parameters(config: ExperimentConfig) -> dict:
    return {
        "describer": config.describer,
        "generator": config.generator,
        "prompt_mode": config.prompt_mode,
        "system_prompt": config.system_prompt,
        "user_prompt": config.user_prompt,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "image_size": IMAGE_SIZE,
    }


def _check_experiment_parameters(config: ExperimentConfig, runs_dir: Path) -> None:
    exp_dir = runs_dir / config.exp_id
    snapshots = (
        exp_dir / EXPERIMENT_CONFIG_FILE,
        runs_dir / ".image_pipeline" / config.exp_id / "config.json",
    )
    for path in snapshots:
        if path.exists():
            if json.loads(path.read_text(encoding="utf-8")) != _experiment_parameters(config):
                raise ValueError(f"{path}: 实验参数已变化，请使用另一归档位置")
            return

    if any(path.name != "round_00" for path in exp_dir.glob("*/round_[0-9][0-9]")):
        raise ValueError(f"{exp_dir}: 已有生成轮次，请从原归档恢复 {EXPERIMENT_CONFIG_FILE}")


@contextmanager
def _experiment_lock(config: ExperimentConfig, runs_dir: Path):
    state_dir = runs_dir / ".image_pipeline" / config.exp_id
    state_dir.mkdir(parents=True, exist_ok=True)
    with (state_dir / "run.lock").open("a") as lock:
        try:
            if os.name == "nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            raise ValueError(f"{config.exp_id}: 此归档位置已有进程在运行") from None

        _check_experiment_parameters(config, runs_dir)
        snapshot = runs_dir / config.exp_id / EXPERIMENT_CONFIG_FILE
        if not snapshot.exists():
            snapshot.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=snapshot.parent) as temporary:
                staged = Path(temporary) / snapshot.name
                _write_json(staged, _experiment_parameters(config))
                staged.replace(snapshot)
        yield state_dir


def _archive_round(
    relay: RelayClient,
    config: ExperimentConfig,
    sample: Sample,
    sample_dir: Path,
    number: int,
    original: bytes,
) -> None:
    target = _round_path(sample_dir, number)
    with TemporaryDirectory(prefix=".round-", dir=sample_dir) as temporary:
        staged = Path(temporary) / target.name
        staged.mkdir()
        description = None
        describe_seconds = generate_seconds = 0.0
        if number == 0:
            (staged / "image.png").write_bytes(original)
        else:
            previous = _round_path(sample_dir, number - 1) / "image.png"
            started = perf_counter()
            description = relay.describe_image(
                previous, config.describer, config.system_prompt, config.user_prompt
            )
            describe_seconds = perf_counter() - started
            if not _valid_description(description, config.prompt_mode):
                raise ValueError(
                    f"简短描述须包含汉字且不超过 {SHORT_DESCRIPTION_LIMIT} 个字符（标点、空白除外）"
                )
            started = perf_counter()
            relay.generate_image(description, config.generator, IMAGE_SIZE, staged / "image.png")
            generate_seconds = perf_counter() - started
            (staged / "description.txt").write_text(description, encoding="utf-8")
        metadata = _expected_metadata(config, sample, number)
        metadata.update(
            description=description,
            elapsed_describer_sec=round(describe_seconds, 3),
            elapsed_generator_sec=round(generate_seconds, 3),
            created_at=datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
        )
        _write_json(staged / "metadata.json", metadata)
        _read_round(staged)
        staged.rename(target)


def _recover_from(sample_dir: Path, first: int, state_dir: Path) -> None:
    later_rounds = [
        path
        for number in range(5, first - 1, -1)
        if (path := _round_path(sample_dir, number)).exists()
    ]
    if not later_rounds:
        return
    backup_dir = state_dir / "recovery" / sample_dir.name / uuid4().hex
    backup_dir.mkdir(parents=True)
    # 先移走后继轮，重启时也不会把旧后继接到新生成的轮次。
    for path in later_rounds:
        path.rename(backup_dir / path.name)
    print(f"{sample_dir.name} 已备份待重跑轮次到 {backup_dir}", flush=True)


def run_experiment(
    config: ExperimentConfig,
    samples: tuple[Sample, ...],
    limit: int,
    assets_dir: Path,
    runs_dir: Path,
    relay: RelayClient,
) -> None:
    originals = {}
    for sample in samples:
        path = sample.input_path(assets_dir)
        try:
            originals[sample.sample_id] = png_bytes(path.read_bytes())
        except (OSError, ValueError) as error:
            raise ValueError(f"{path}: 原始图片无法读取或解码") from error

    with _experiment_lock(config, runs_dir) as state_dir:
        for sample in samples:
            sample_dir = runs_dir / config.exp_id / sample.sample_id
            sample_dir.mkdir(parents=True, exist_ok=True)
            original = originals[sample.sample_id]
            for number in range(limit + 1):
                path = _round_path(sample_dir, number)
                try:
                    metadata = _read_round(path)
                except (OSError, ValueError, OverflowError):
                    _recover_from(sample_dir, number, state_dir)
                    break
                _check_metadata(path, metadata, config, sample)
                if number == 0 and (path / "image.png").read_bytes() != original:
                    raise ValueError(f"{path}: 原始图片已变化，请使用另一归档位置")
                print(f"{sample.sample_id} {path.name} 已完成，跳过", flush=True)
            else:
                continue

            for missing in range(number, limit + 1):
                path = _round_path(sample_dir, missing)
                try:
                    _archive_round(relay, config, sample, sample_dir, missing, original)
                except (OSError, RuntimeError, ValueError) as error:
                    raise RuntimeError(f"{path}: {error}") from error
                print(f"{sample.sample_id} {path.name} 已归档", flush=True)


def verify_experiment(
    config: ExperimentConfig, samples: tuple[Sample, ...], limit: int, runs_dir: Path
) -> None:
    _check_experiment_parameters(config, runs_dir)
    exp_dir = runs_dir / config.exp_id
    for sample in samples:
        sample_dir = exp_dir / sample.sample_id
        for number in range(limit + 1):
            path = _round_path(sample_dir, number)
            try:
                metadata = _read_round(path)
            except (OSError, ValueError, OverflowError) as error:
                raise ValueError(f"{path}: 归档校验失败（{error}）") from error
            _check_metadata(path, metadata, config, sample)
        if limit == config.rounds:
            expected = {_round_path(sample_dir, i).name for i in range(limit + 1)}
            actual = {path.name for path in sample_dir.glob("round_*")}
            if unexpected := actual - expected:
                raise ValueError(f"{sample_dir}: 存在配置外的轮次 {sorted(unexpected)}")
    if samples == config.samples:
        expected = {sample.sample_id for sample in samples}
        actual = {
            path.name
            for path in exp_dir.iterdir()
            if path.is_dir() and not path.name.startswith(".")
        }
        if unexpected := actual - expected:
            raise ValueError(f"{exp_dir}: 存在配置外的样本 {sorted(unexpected)}")
    print(f"{config.exp_id} 通过归档校验，{len(samples)} 个样本，各 {limit + 1} 轮（含第 0 轮）")
