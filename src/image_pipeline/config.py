import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from dotenv import dotenv_values

CATEGORIES = ("photo", "comic", "poster", "chart")
ASSET_PREFIX = Path("assets/images")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")


@dataclass(frozen=True)
class Sample:
    sample_id: str
    category: str
    relative_path: Path

    def input_path(self, assets_dir: Path) -> Path:
        path = assets_dir / self.relative_path
        if path.exists() or path.suffix != ".png":
            return path
        alternatives = [
            path.with_suffix(suffix)
            for suffix in IMAGE_SUFFIXES[1:]
            if path.with_suffix(suffix).is_file()
        ]
        if len(alternatives) > 1:
            raise ValueError(f"{self.sample_id} 有多个候选原图，请在 YAML 指定文件")
        return alternatives[0] if alternatives else path


@dataclass(frozen=True)
class ExperimentConfig:
    exp_id: str
    rounds: int
    describer: str
    generator: str
    prompt_mode: str
    system_prompt: str
    user_prompt: str
    samples: tuple[Sample, ...]


@dataclass(frozen=True)
class RelaySettings:
    base_url: str
    describer_api_key: str = field(repr=False)
    generator_api_key: str = field(repr=False)


def load_config(path: Path) -> ExperimentConfig:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"{path}: YAML 格式错误") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path}: 配置必须是 YAML 映射")

    text_fields = {}
    for key in ("exp_id", "describer", "generator", "prompt_mode", "system_prompt", "user_prompt"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{path}: {key} 必须是非空文本")
        text_fields[key] = value
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", text_fields["exp_id"]):
        raise ValueError(f"{path}: exp_id 含非法字符")
    if text_fields["prompt_mode"] not in ("detailed", "short"):
        raise ValueError(f"{path}: prompt_mode 必须为 detailed 或 short")

    rounds = data.get("rounds")
    if type(rounds) is not int or not 1 <= rounds <= 5:
        raise ValueError(f"{path}: rounds 必须是 1–5 的整数")
    entries = data.get("samples")
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{path}: samples 必须是非空路径列表")

    samples = []
    ids = set()
    for entry in entries:
        if not isinstance(entry, str):
            raise ValueError(f"{path}: 样本路径必须是文本")
        asset = Path(entry)
        category = asset.parent.name
        sample_id = asset.stem
        if (
            asset.parent != ASSET_PREFIX / category
            or category not in CATEGORIES
            or not re.fullmatch(rf"{category}_[0-9]{{2}}", sample_id)
            or asset.suffix not in IMAGE_SUFFIXES
        ):
            raise ValueError(f"{path}: 非法样本路径 {entry}")
        if sample_id in ids:
            raise ValueError(f"{path}: 重复样本 {sample_id}")
        ids.add(sample_id)
        samples.append(Sample(sample_id, category, asset.relative_to(ASSET_PREFIX)))
    return ExperimentConfig(rounds=rounds, samples=tuple(samples), **text_fields)


def load_relay_settings(path: Path) -> RelaySettings:
    values = dotenv_values(path, interpolate=False)
    base_url = (values.get("RELAY_BASE_URL") or "").strip()
    if not base_url:
        raise ValueError(f"{path}: 请填写 RELAY_BASE_URL")
    try:
        url = urlsplit(base_url)
        valid = (
            url.scheme in ("https", "http")
            and url.hostname
            and url.username is None
            and not url.query
            and not url.fragment
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(f"{path}: RELAY_BASE_URL 必须是有效的 HTTP(S) 接口根地址")
    shared_key = (values.get("RELAY_API_KEY") or "").strip()
    keys = []
    for name in ("RELAY_DESCRIBER_API_KEY", "RELAY_GENERATOR_API_KEY"):
        key = (values.get(name) or "").strip() or shared_key
        if not key:
            raise ValueError(f"{path}: 请填写 {name} 或共用的 RELAY_API_KEY")
        keys.append(key)
    return RelaySettings(base_url, *keys)
