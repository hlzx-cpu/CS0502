import json
from pathlib import Path

import cv2
import streamlit as st

from src.quant_vision.metrics import file_hash
from src.video_pipeline.archive import VIDEO_SAMPLES, read_round

LABELS = {
    "action_01_wave": "挥手",
    "action_02_drink": "饮水",
    "action_03_point": "指物",
    "action_04_heart": "比心",
}


def validate_preview(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    video = cv2.VideoCapture(str(path))
    try:
        ok, _ = video.read()
        if not ok or video.get(cv2.CAP_PROP_FPS) <= 0:
            raise ValueError(f"{path}: 无法解码视频或帧率无效")
    finally:
        video.release()


def render_video_page(runs, outputs):
    root = Path(runs) / "exp4_video"
    if not root.is_dir():
        st.info("动作视频等待同步。下载 exp4_video 的四个动作样本及实验配置后即可浏览。")
        st.code(str(root), language=None)
        return
    available = [sample for sample in VIDEO_SAMPLES if (root / sample).is_dir()]
    if not available:
        st.error("视频实验目录内没有约定的动作样本。")
        return
    st.subheader("动作如何沿着文字继续传递？")
    sample = st.selectbox(
        "动作样本",
        available,
        format_func=lambda value: f"{LABELS[value]} · {value}",
        key="video_sample",
    )
    number = st.select_slider("视频轮次", options=list(range(4)), value=3, key="video_round")
    try:
        snapshot = json.loads((root / "experiment_config.json").read_text(encoding="utf-8"))
        records = []
        for i in range(4):
            expected = {
                "exp_id": "exp4_video",
                "sample_id": sample,
                "round": i,
                "modality": "video",
                "media_file": "video.mp4",
                "category": "action_video",
                "system_prompt": snapshot["system_prompt"],
                "prompt_mode": snapshot["prompt_mode"],
                "describer": snapshot["describer"] if i else None,
                "generator": snapshot["generator"] if i else None,
            }
            records.append(read_round(root / sample / f"round_{i:02d}", validate_preview, expected))
    except (OSError, ValueError, KeyError) as error:
        st.error(f"视频归档校验失败：{error}")
        return
    left, right = st.columns(2)
    with left:
        st.markdown("**第 0 轮 · 原始视频**")
        st.video(str(root / sample / "round_00/video.mp4"))
    with right:
        st.markdown(f"**第 {number} 轮 · 当前视频**")
        st.video(str(root / sample / f"round_{number:02d}/video.mp4"))
    st.caption(f"当前归档：exp4_video/{sample}/round_{number:02d}/video.mp4")
    st.markdown("**当前轮次描述**")
    st.write(records[number]["description"] if number else "第 0 轮保存原始视频。")
    with st.expander("并排查看全部四轮视频"):
        for i, column in enumerate(st.columns(4)):
            with column:
                st.caption(f"第 {i} 轮")
                st.video(str(root / sample / f"round_{i:02d}/video.mp4"))
    audit_path = Path(outputs) / "vision/analysis_manifest/exp4_video" / f"{sample}.json"
    if not audit_path.is_file():
        st.info("视频可播放；关键帧与光流分析尚未导出。")
        return
    try:
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        if audit["config_sha256"] != file_hash(root / "experiment_config.json"):
            raise ValueError("配置已变化，请重新导出视频分析")
        if len(audit["rounds"]) != 4:
            raise ValueError("分析记录不包含完整四轮")
        for i, saved in enumerate(audit["rounds"]):
            folder = root / sample / f"round_{i:02d}"
            if (
                saved["round"] != i
                or saved["video_sha256"] != file_hash(folder / "video.mp4")
                or saved["metadata_sha256"] != file_hash(folder / "metadata.json")
                or (i and saved["description_sha256"] != file_hash(folder / "description.txt"))
            ):
                raise ValueError(f"第 {i} 轮来源已变化，请重新导出视频分析")
        figure = Path(outputs) / "vision/video_flow" / f"{sample}_strip_and_flow.png"
        if not figure.is_file():
            raise FileNotFoundError(figure)
    except (OSError, ValueError, KeyError) as error:
        st.error(f"视频分析校验失败：{error}")
        return
    selected = audit["rounds"][number]
    a, b, c = st.columns(3)
    a.metric("累积光流均值", f"{selected['energy']:.2f}")
    b.metric("视频时长", f"{selected['duration_sec']:.2f} 秒")
    c.metric("帧率", f"{selected['fps']:.2f} FPS")
    st.image(str(figure), caption="四轮关键帧与运动热力图 · 同一样本共用色标", width="stretch")
    st.caption(
        "光流反映画面中的像素运动，同时受动作、镜头、时长和帧率影响。不同样本的色标独立计算。"
    )
