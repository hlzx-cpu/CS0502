import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from matplotlib import colors, pyplot as plt

from src.video_pipeline.archive import VIDEO_SAMPLES, read_round

from .metrics import FIELDS, file_hash, update_table
from .rendering import save_figure, setup_font


@dataclass
class VideoAnalysis:
    frames: list
    timestamps: list
    motion: np.ndarray
    frame_count: int
    fps: float
    original_size: tuple

    @property
    def energy(self):
        return float(self.motion.mean())


def analyze_video(path):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"{path}: 无法打开视频")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    expected_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    if not np.isfinite(fps) or fps <= 0:
        capture.release()
        raise ValueError(f"{path}: 无效帧率")
    previous = motion = None
    count = 0
    original_size = None
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            height, width = frame.shape[:2]
            if original_size is None:
                original_size = (width, height)
            if original_size != (width, height):
                raise ValueError(f"{path}: 视频中途改变帧尺寸")
            target = (480, max(8, round(height * 480 / width)))
            current = cv2.cvtColor(cv2.resize(frame, target), cv2.COLOR_BGR2GRAY)
            if motion is None:
                motion = np.zeros(current.shape, dtype=np.float32)
            if previous is not None:
                flow = cv2.calcOpticalFlowFarneback(
                    previous, current, None, 0.5, 3, 15, 3, 5, 1.2, 0
                )
                motion += np.linalg.norm(flow, axis=2)
            previous = current
            count += 1
    finally:
        capture.release()
    if count < 2 or (expected_count > 0 and count != expected_count):
        raise ValueError(f"{path}: 实际解码 {count} 帧，容器记录 {expected_count} 帧")
    indices = np.linspace(0, count - 1, 6).round().astype(int).tolist()
    captured = {}
    capture = cv2.VideoCapture(str(path))
    try:
        for index in range(count):
            ok, frame = capture.read()
            if not ok:
                raise ValueError(f"{path}: 第二次解码在第 {index} 帧失败")
            if index in indices:
                captured[index] = cv2.cvtColor(cv2.resize(frame, target), cv2.COLOR_BGR2RGB)
    finally:
        capture.release()
    return VideoAnalysis(
        [captured[index] for index in indices],
        [index / fps for index in indices],
        motion,
        count,
        fps,
        original_size,
    )


def read_video_sample(runs, sample):
    if sample not in VIDEO_SAMPLES:
        raise ValueError(f"视频样本编号无效：{sample}")
    root = Path(runs) / "exp4_video"
    snapshot = json.loads((root / "experiment_config.json").read_text(encoding="utf-8"))
    paths = root / sample
    if {p.name for p in paths.glob("round_*")} != {f"round_{i:02d}" for i in range(4)}:
        raise ValueError(f"{paths}: 需要完整的第 0–3 轮")
    results, records = [], []
    for number in range(4):
        expected = {
            "exp_id": "exp4_video",
            "sample_id": sample,
            "round": number,
            "modality": "video",
            "category": "action_video",
            "media_file": "video.mp4",
            "prompt_mode": snapshot["prompt_mode"],
            "system_prompt": snapshot["system_prompt"],
            "describer": snapshot["describer"] if number else None,
            "generator": snapshot["generator"] if number else None,
        }
        decoded = []

        def validate(path):
            decoded.append(analyze_video(path))

        record = read_round(paths / f"round_{number:02d}", validate, expected)
        records.append(record)
        results.append(decoded[0])
    return records, results


def render_video_flow(results, path, sample):
    setup_font()
    upper = float(np.percentile(np.concatenate([r.motion.ravel() for r in results]), 99))
    # 静止视频使用正上限绘图，原始能量仍保留真实的零值。
    upper = upper if upper > 0 else 1.0
    fig, axes = plt.subplots(len(results), 7, figsize=(18, 2.0 * len(results) + 0.9), squeeze=False)
    for number, result in enumerate(results):
        for axis, frame, timestamp in zip(axes[number, :6], result.frames, result.timestamps):
            axis.imshow(frame)
            axis.set_title(f"{timestamp:.2f} 秒", fontsize=10)
            axis.set_xticks([])
            axis.set_yticks([])
        axes[number, 0].set_ylabel(f"第 {number} 轮", fontsize=12)
        gray = cv2.cvtColor(result.frames[0], cv2.COLOR_RGB2GRAY)
        heat = cv2.cvtColor(
            cv2.applyColorMap(
                np.uint8(np.clip(result.motion / upper, 0, 1) * 255), cv2.COLORMAP_TURBO
            ),
            cv2.COLOR_BGR2RGB,
        )
        overlay = np.uint8(0.55 * heat + 0.45 * gray[..., None])
        axes[number, 6].imshow(overlay)
        axes[number, 6].set_title(f"累积运动\n均值 {result.energy:.2f}", fontsize=10)
        axes[number, 6].axis("off")
    fig.subplots_adjust(wspace=0.04, hspace=0.25, right=0.94, top=0.93, bottom=0.08)
    bar = fig.add_axes((0.95, 0.18, 0.009, 0.6))
    fig.colorbar(
        plt.cm.ScalarMappable(norm=colors.Normalize(0, upper), cmap="turbo"),
        cax=bar,
        label="累积像素位移（统一色标）",
    )
    fig.suptitle(f"{sample} · 四轮关键帧与累积运动", fontsize=17)
    fig.text(
        0.5,
        0.025,
        "每轮等间隔抽取 6 帧；同一样本四轮共用色标。能量受帧率、时长和镜头运动影响。",
        ha="center",
        fontsize=11,
    )
    save_figure(fig, path)
    return upper


def run_video_analysis(runs, outputs, samples=None):
    runs, outputs = Path(runs), Path(outputs)
    targets = list(samples or VIDEO_SAMPLES)
    if not targets or len(targets) != len(set(targets)):
        raise ValueError("视频样本清单为空或重复")
    rows = []
    for sample in targets:
        records, results = read_video_sample(runs, sample)
        upper = render_video_flow(
            results, outputs / "vision/video_flow" / f"{sample}_strip_and_flow.png", sample
        )
        audit = []
        for number, (record, result) in enumerate(zip(records, results)):
            row = dict.fromkeys(FIELDS, "")
            row.update(
                {
                    key: record[key]
                    for key in ("exp_id", "sample_id", "category", "modality", "round")
                }
            )
            row["optical_flow_energy"] = result.energy
            rows.append(row)
            folder = runs / "exp4_video" / sample / f"round_{number:02d}"
            audit.append(
                {
                    "round": number,
                    "video_sha256": file_hash(folder / "video.mp4"),
                    "metadata_sha256": file_hash(folder / "metadata.json"),
                    "description_sha256": file_hash(folder / "description.txt") if number else None,
                    "frame_count": result.frame_count,
                    "fps": result.fps,
                    "duration_sec": result.frame_count / result.fps,
                    "original_size": result.original_size,
                    "energy": result.energy,
                }
            )
        path = outputs / "vision/analysis_manifest/exp4_video" / f"{sample}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "sample_id": sample,
                    "exp_id": "exp4_video",
                    "config_sha256": file_hash(runs / "exp4_video/experiment_config.json"),
                    "normalization_p99": upper,
                    "rounds": audit,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"完成视频 {sample}：4 轮", flush=True)
    update_table(outputs / "tables/vision_metrics.csv", rows, {("exp4_video", s) for s in targets})
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="计算视频关键帧与累积光流")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs"))
    parser.add_argument("--samples", nargs="+")
    args = parser.parse_args()
    run_video_analysis(args.runs_dir, args.output_dir, args.samples)
