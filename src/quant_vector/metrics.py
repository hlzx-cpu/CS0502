from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from PIL import Image
from skimage.metrics import structural_similarity
from umap import UMAP

from src.video_pipeline.archive import hash_media, load_yaml, read_json, read_round, round_path

IMAGE_GROUPS = (
    "exp1_baseline",
    "exp2_short_prompt",
    "exp3a_vlm_terra",
    "exp3b_t2i_flux",
)
VIDEO_GROUP = "exp4_video"
IMAGE_CATEGORIES = ("photo", "comic", "poster", "chart")
CONFIG_FILES = {
    "exp1_baseline": "exp1_baseline.yaml",
    "exp2_short_prompt": "exp2_short_prompt_16.yaml",
    "exp3a_vlm_terra": "exp3a_vlm_terra.yaml",
    "exp3b_t2i_flux": "exp3b_t2i_flux.yaml",
    "exp4_video": "exp4_video.yaml",
}
# 组 2 的 chart_04 第 2 轮理解端连续超长被 30 字符规则拒绝，正式归档仅保留第 0 至 1 轮。
PARTIAL_MAX_ROUNDS = {("exp2_short_prompt", "chart_04"): 1}
FORMAL_IMAGE_SAMPLES = tuple(f"{kind}_{i:02d}" for kind in IMAGE_CATEGORIES for i in range(1, 5))
VIDEO_SAMPLES = ("action_01_wave", "action_02_drink", "action_03_point", "action_04_heart")
IDENTITY = ("exp_id", "sample_id", "category", "round", "describer", "generator", "prompt_mode")
IMAGE_COLUMNS = IDENTITY + (
    "clip_sim_to_r0",
    "clip_sim_to_prev",
    "step_describe_sim",
    "step_generate_sim",
    "bge_text_sim_to_r1",
    "ocr_char_recall_to_r0",
    "ssim_global_to_r0",
    "hsv_corr_to_r0",
    "umap_x",
    "umap_y",
)
VIDEO_COLUMNS = IDENTITY + (
    "clip_video_sim_to_r0",
    "temporal_frame_consistency",
    "bge_text_sim_to_r1",
)
VIDEO_FRAME_COUNT = 8


@dataclass(frozen=True)
class Round:
    path: Path
    metadata: dict


def check_media_size(path: Path) -> None:
    if path.stat().st_size == 0:
        raise ValueError(f"{path}: 媒体文件为空")


def config_samples(configs_dir: Path | None, exp_id: str) -> tuple[str, ...]:
    if configs_dir is not None:
        config_path = configs_dir / CONFIG_FILES[exp_id]
        if config_path.is_file():
            entries = load_yaml(config_path)["samples"]
            return tuple(Path(entry).stem for entry in entries)
    return VIDEO_SAMPLES if exp_id == VIDEO_GROUP else FORMAL_IMAGE_SAMPLES


def load_experiment(root: Path, exp_id: str, samples: tuple[str, ...], rounds: int):
    snapshot = read_json(root / exp_id / "experiment_config.json")
    modality = "video" if exp_id == VIDEO_GROUP else "image"
    for sample in samples:
        sample_dir = root / exp_id / sample
        max_round = PARTIAL_MAX_ROUNDS.get((exp_id, sample), rounds)
        existing_rounds = sorted(
            path.name
            for path in sample_dir.iterdir()
            if path.is_dir() and path.name.startswith("round_")
        )
        expected_rounds = [f"round_{number:02d}" for number in range(max_round + 1)]
        if existing_rounds != expected_rounds:
            raise ValueError(
                f"{sample_dir}: 归档轮次为 {existing_rounds}，预期为 {expected_rounds}"
            )
        sequence = []
        for number in range(max_round + 1):
            directory = round_path(root, exp_id, sample, number)
            expected = {
                "exp_id": exp_id,
                "sample_id": sample,
                "category": "action_video" if modality == "video" else sample.split("_")[0],
                "modality": modality,
                "round": number,
                "prompt_mode": snapshot["prompt_mode"],
                "describer": snapshot["describer"] if number else None,
                "generator": snapshot["generator"] if number else None,
            }
            metadata = read_round(directory, check_media_size, expected)
            sequence.append(Round(directory / metadata["media_file"], metadata))
        yield sequence


def load_inputs(
    root: Path,
    image_sample: str | None = None,
    video_sample: str | None = None,
    configs_dir: Path | None = Path("configs"),
):
    images = []
    originals = {}
    for exp_id in IMAGE_GROUPS:
        samples = config_samples(configs_dir, exp_id)
        if image_sample is not None:
            if image_sample not in samples:
                raise ValueError(f"{image_sample}: 试跑需要四组共同拥有的图像样本")
            samples = (image_sample,)
        for sequence in load_experiment(root, exp_id, samples, 5):
            original = sequence[0]
            sample = original.metadata["sample_id"]
            digest = hash_media(original.path)
            if originals.setdefault(sample, digest) != digest:
                raise ValueError(f"{original.path}: 配对样本的原图与基准组不一致")
            images.append(sequence)
    video_list = config_samples(configs_dir, VIDEO_GROUP)
    if video_sample is not None and video_sample not in video_list:
        raise ValueError(f"{video_sample}: 不在正式视频样本清单中")
    videos = list(
        load_experiment(root, VIDEO_GROUP, (video_sample,) if video_sample else video_list, 3)
    )
    return images, videos


def open_image(path: Path) -> Image.Image:
    with Image.open(path) as image:
        if image.format != "PNG":
            raise ValueError(f"{path}: 正式图像归档要求 PNG")
        return image.convert("RGB")


def video_frames(path: Path) -> list[Image.Image]:
    capture = cv2.VideoCapture(str(path))
    try:
        count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if not capture.isOpened() or count < VIDEO_FRAME_COUNT:
            raise ValueError(f"{path}: 视频无法打开或帧数不足")
        indices = np.linspace(0, count - 1, VIDEO_FRAME_COUNT).round().astype(int)
        frames = []
        for index in indices:
            if not capture.set(cv2.CAP_PROP_POS_FRAMES, int(index)):
                raise ValueError(f"{path}: 无法定位第 {index} 帧")
            valid, frame = capture.read()
            if not valid:
                raise ValueError(f"{path}: 无法解码第 {index} 帧")
            frames.append(Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)))
        return frames
    finally:
        capture.release()


def visual_features(image: Image.Image) -> tuple[np.ndarray, np.ndarray]:
    resized = np.asarray(image.resize((512, 512), Image.Resampling.BILINEAR))
    gray = cv2.cvtColor(resized, cv2.COLOR_RGB2GRAY)
    hsv = cv2.cvtColor(resized, cv2.COLOR_RGB2HSV)
    hist = cv2.calcHist([hsv], [0, 1, 2], None, [18, 8, 8], [0, 180, 0, 256, 0, 256])
    # 展平为一维直方图，确保 OpenCV 按全部 1152 个区间计算相关系数。
    return gray, (hist / hist.sum()).reshape(-1, 1)


def characters(text: str) -> Counter:
    return Counter(character for character in text if not character.isspace())


def character_recall(original: Counter, current: Counter) -> float:
    return (original & current).total() / original.total() if original else np.nan


def similarity(left: np.ndarray, right: np.ndarray) -> float:
    return float(np.clip(left @ right, -1.0, 1.0))


def measure_images(sequences, models) -> pd.DataFrame:
    rows = []
    all_vectors = []
    originals = {}
    for sequence in sequences:
        first = sequence[0]
        print(f"图像 {first.metadata['exp_id']}/{first.metadata['sample_id']}", flush=True)
        images = [open_image(item.path) for item in sequence]
        sample = first.metadata["sample_id"]
        if sample not in originals:
            originals[sample] = (models.image_vectors(images[:1])[0], models.ocr_tokens(images[0]))
        first_vector, first_ocr = originals[sample]
        vectors = np.vstack((first_vector, models.image_vectors(images[1:])))
        captions = [item.metadata["description"] for item in sequence[1:]]
        text = models.clip_text_vectors(captions)
        bge = models.bge_vectors(captions)
        reference_gray, reference_hist = visual_features(images[0])
        for index, item in enumerate(sequence):
            gray, hist = (
                visual_features(images[index]) if index else (reference_gray, reference_hist)
            )
            ocr = models.ocr_tokens(images[index]) if index else first_ocr
            rows.append(
                {
                    **{field: item.metadata[field] for field in IDENTITY},
                    "clip_sim_to_r0": similarity(vectors[index], vectors[0]) if index else 1.0,
                    "clip_sim_to_prev": similarity(vectors[index], vectors[index - 1])
                    if index
                    else np.nan,
                    "step_describe_sim": similarity(vectors[index - 1], text[index - 1])
                    if index
                    else np.nan,
                    "step_generate_sim": similarity(vectors[index], text[index - 1])
                    if index
                    else np.nan,
                    "bge_text_sim_to_r1": similarity(bge[index - 1], bge[0])
                    if index > 1
                    else (1.0 if index else np.nan),
                    "ocr_char_recall_to_r0": character_recall(first_ocr, ocr),
                    "ssim_global_to_r0": float(
                        np.clip(structural_similarity(reference_gray, gray, data_range=255), 0, 1)
                    ),
                    "hsv_corr_to_r0": float(
                        np.clip(cv2.compareHist(reference_hist, hist, cv2.HISTCMP_CORREL), 0, 1)
                    ),
                }
            )
        all_vectors.extend(vectors)
    print(f"UMAP 共同投影：{len(rows)} 张图像", flush=True)
    data = np.stack(all_vectors)
    num_unique = len(np.unique(data, axis=0))
    embedding = UMAP(
        n_neighbors=min(15, num_unique - 1),
        min_dist=0.15,
        metric="cosine",
        random_state=42,
        n_jobs=1,
        unique=True,
        compatibility_layout=True,
    ).fit_transform(data)
    if not np.isfinite(embedding).all():
        raise ValueError("UMAP 输出包含非有限坐标")
    for row, point in zip(rows, embedding, strict=True):
        row["umap_x"], row["umap_y"] = point
    return pd.DataFrame(rows, columns=IMAGE_COLUMNS)


def measure_videos(sequences, models) -> pd.DataFrame:
    rows = []
    for sequence in sequences:
        print(f"视频 {sequence[0].metadata['sample_id']}", flush=True)
        bge = models.bge_vectors([item.metadata["description"] for item in sequence[1:]])
        reference = None
        for index, item in enumerate(sequence):
            vectors = models.image_vectors(video_frames(item.path))
            mean = vectors.mean(axis=0)
            mean /= np.linalg.norm(mean)
            if index == 0:
                reference = mean
            rows.append(
                {
                    **{field: item.metadata[field] for field in IDENTITY},
                    "clip_video_sim_to_r0": similarity(reference, mean) if index else 1.0,
                    "temporal_frame_consistency": float(
                        np.clip(np.sum(vectors[1:] * vectors[:-1], axis=1).mean(), -1, 1)
                    ),
                    "bge_text_sim_to_r1": similarity(bge[index - 1], bge[0])
                    if index > 1
                    else (1.0 if index else np.nan),
                }
            )
    return pd.DataFrame(rows, columns=VIDEO_COLUMNS)
