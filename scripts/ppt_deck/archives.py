import csv
import hashlib
import json
import re
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
BASE, SHORT, TERRA, FLUX, VIDEO = (
    "exp1_baseline",
    "exp2_short_prompt",
    "exp3a_vlm_terra",
    "exp3b_t2i_flux",
    "exp4_video",
)
FIELDS = set(
    "exp_id sample_id category modality round describer generator prompt_mode system_prompt description "
    "media_file elapsed_describer_sec elapsed_generator_sec created_at".split()
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def label_path(path):
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)


def image_size(path):
    with Image.open(path) as im:
        im.load()
        if path.suffix.lower() == ".png" and im.format != "PNG":
            raise ValueError("文件内容不是 PNG")
        return im.size


def valid_series(directory, exp, modality):
    name = directory.name
    if modality == "image" and not re.fullmatch("(photo|comic|poster|chart)_0[1-4]", name):
        raise ValueError("样本编号不符")
    if modality == "video" and not re.fullmatch("action_0[1-4]_[a-z]+", name):
        raise ValueError("视频编号不符")
    snapshot = None
    if exp in (BASE, SHORT):
        snapshot = read_json(directory.parent / "experiment_config.json")
        if not isinstance(snapshot, dict) or not snapshot.get("prompt_mode"):
            raise ValueError("缺少实验配置快照中的提示词模式")
    paths = []
    filename = "image.png" if modality == "image" else "video.mp4"
    for rnd in range(6 if modality == "image" else 4):
        folder = directory / f"round_{rnd:02d}"
        meta = read_json(folder / "metadata.json")
        if not isinstance(meta, dict) or not FIELDS.issubset(meta):
            raise ValueError(f"{folder.name} 元数据字段不完整")
        expected = {
            "exp_id": exp,
            "sample_id": name,
            "round": rnd,
            "modality": modality,
            "media_file": filename,
            "category": name.split("_")[0] if modality == "image" else "action_video",
        }
        if snapshot:
            expected.update({k: snapshot[k] for k in ("prompt_mode", "system_prompt")})
            if rnd:
                expected.update({k: snapshot[k] for k in ("describer", "generator")})
        if any(meta[k] != v for k, v in expected.items()):
            raise ValueError(f"{folder.name} 归档标识与来源不符")
        if rnd:
            description = (folder / "description.txt").read_text(encoding="utf-8-sig").strip()
            if not description or description != str(meta["description"]).strip():
                raise ValueError(f"{folder.name} 描述与元数据不符")
        media = folder / filename
        if modality == "image":
            image_size(media)
        elif not media.is_file() or media.stat().st_size == 0:
            raise ValueError(f"{folder.name} 视频缺失")
        paths.append(media)
    return paths


def load_series(runs):
    series = {}
    invalid = []
    for exp in (BASE, SHORT, TERRA, FLUX, VIDEO):
        for folder in sorted((runs / exp).glob("*")):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            try:
                series[exp, folder.name] = valid_series(
                    folder, exp, "video" if exp == VIDEO else "image"
                )
            except (OSError, ValueError, KeyError, TypeError) as exc:
                invalid.append(f"{label_path(folder)} — {exc}")
    return series, invalid


def matching_baseline_sample(series):
    mismatches = []
    common = sorted(
        {n for e, n in series if e == BASE}
        & {n for e, n in series if e == TERRA}
        & {n for e, n in series if e == FLUX}
    )
    sample = None
    for candidate in common:
        originals = (series[exp, candidate][0] for exp in (BASE, TERRA, FLUX))
        if len({hashlib.sha256(path.read_bytes()).digest() for path in originals}) == 1:
            sample = candidate
            break
        mismatches.append(f"{candidate} — 组 1、3A、3B 的第 0 轮图片不一致，未用于 P07 模型对照。")
    return sample, mismatches
