import csv
import os
import sys
from html import escape
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

# Streamlit 直接执行文件时，先补充仓库根目录，再加载项目模块。
from src.quant_vision.archive import (  # noqa: E402
    IMAGE_EXPERIMENTS,
    IMAGE_LABELS,
    available_samples,
    incomplete_sample_note,
    read_sample,
)
from src.quant_vision.metrics import read_analysis_manifest  # noqa: E402
from src.app.video_page import render_video_page  # noqa: E402
from src.app.semantic import read_semantic_data  # noqa: E402


def analysis_status(outputs, runs, exp_id, sample_id):
    path = outputs / "vision/analysis_manifest" / exp_id / f"{sample_id}.json"
    if not path.exists():
        return "该样本尚未导出视觉分析，请运行角色 4 分析命令。"
    try:
        read_analysis_manifest(runs, outputs, exp_id, sample_id)
    except (OSError, ValueError) as error:
        return str(error)
    return None


def show_image(path, caption):
    if not path.is_file():
        st.error(f"文件缺失：{path}")
        return
    st.image(str(path), caption=caption, width="stretch")


def main():
    st.set_page_config(page_title="AI 版传话游戏 · 视觉观察", page_icon="🖼️", layout="wide")
    st.markdown(
        "<style>"
        + Path(__file__).with_name("dashboard.css").read_text(encoding="utf-8")
        + "</style>",
        unsafe_allow_html=True,
    )
    runs = Path(os.environ.get("CS0502_RUNS_DIR", str(PROJECT / "runs"))).resolve()
    outputs = Path(os.environ.get("CS0502_OUTPUT_DIR", str(PROJECT / "outputs"))).resolve()
    st.title("AI 版传话游戏")
    st.caption("沿着每一轮，观察画面的结构、颜色与动作变化")
    tabs = st.tabs(["图文演变", "视觉指标", "视频与光流", "语义轨迹", "课堂竞猜"])
    with tabs[2]:
        render_video_page(runs, outputs)
    with tabs[3]:
        render_semantic_page(runs, outputs)
    render_static_tabs(runs, outputs, tabs)


def render_semantic_page(runs, outputs):
    try:
        semantic = read_semantic_data(outputs)
        if semantic is None:
            st.info("语义轨迹等待角色 3 的指标表与轨迹文件，交接后继续接入。")
            return
        groups = semantic["groups"]
        options = [exp for exp in IMAGE_EXPERIMENTS if exp in groups and (runs / exp).is_dir()]
        if not options:
            st.info("已读取语义轨迹，请同步对应的图像归档。")
            return
        st.subheader("每一轮的语义位置")
        st.caption(
            f"{semantic['total']} 条轨迹，含 {semantic['complete']} 条完整传递链。每个点对应一轮。"
        )
        left, right = st.columns(2)
        exp = left.selectbox(
            "语义实验组", options, format_func=IMAGE_LABELS.get, key="semantic_exp"
        )
        samples = sorted(groups[exp])
        sample = right.selectbox(
            "语义样本",
            samples,
            index=samples.index("poster_01") if "poster_01" in samples else 0,
            key="semantic_sample",
        )
        records = read_sample(runs, exp, sample, allow_incomplete=True)
        trace = groups[exp][sample].copy()
        if len(trace["x"]) != len(records):
            raise ValueError(f"{sample} 的语义轨迹与图片归档轮次不一致。")
        trace["hovertext"] = [escape((record.description or "原始图片")[:72]) for record in records]
        figure = go.Figure(data=[trace], layout=semantic["layout"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        st.warning(f"语义轨迹暂时无法读取。{error}")
        return
    note = incomplete_sample_note(runs, exp, sample)
    if note:
        st.warning(note)
    plot, detail = st.columns([3, 2])
    with plot:
        st.markdown("**UMAP 语义轨迹**")
        st.plotly_chart(figure, width="stretch", config={"displaylogo": False})
        st.caption("连线按传递顺序连接各轮，悬停查看轮次和描述。")
    with detail:
        number = st.radio(
            "查看轮次",
            list(range(len(records))),
            index=len(records) - 1,
            format_func=lambda value: f"第 {value} 轮",
            horizontal=True,
            key=f"semantic_round_{exp}_{sample}",
        )
        st.metric("与原始图片的 CLIP 相似度", f"{trace['customdata'][number][1]:.3f}")
        show_image(records[number].image_path, f"第 {number} 轮")
        if records[number].description:
            with st.expander("本轮模型描述"):
                st.write(records[number].description)


def render_static_tabs(runs, outputs, tabs):
    try:
        experiments = [exp for exp in IMAGE_EXPERIMENTS if (runs / exp).is_dir()]
        if not experiments:
            raise ValueError(f"尚未找到静态图像归档，请把实验放入：{runs}")
        with st.sidebar:
            st.header("选择实验")
            exp_id = st.selectbox(
                "实验组", experiments, format_func=IMAGE_LABELS.get, key="experiment"
            )
            samples = available_samples(runs, exp_id)
            if not samples:
                raise ValueError("当前实验目录没有样本。")
            sample_id = st.selectbox(
                "样本",
                samples,
                index=samples.index("poster_01") if "poster_01" in samples else 0,
                key="sample",
            )
            records = read_sample(runs, exp_id, sample_id, allow_incomplete=True)
            rounds = list(range(len(records)))
            if "round" in st.session_state and st.session_state["round"] not in rounds:
                st.session_state["round"] = rounds[-1]
            number = st.select_slider("传递轮次", options=rounds, value=rounds[-1], key="round")
            st.caption(f"本组可查看 {len(samples)} 条传递链。")
            st.caption("先选择图像实验与样本；视频页可以独立选择动作。")
    except (OSError, ValueError, KeyError) as error:
        for position in (0, 1, 4):
            with tabs[position]:
                st.error(f"归档校验失败：{error}")
        return
    current = records[number]
    status = incomplete_sample_note(runs, exp_id, sample_id) or analysis_status(
        outputs, runs, exp_id, sample_id
    )
    with tabs[0]:
        st.subheader(f"{exp_id} / {sample_id} / 第 {number} 轮")
        st.caption(f"当前图片：{exp_id}/{sample_id}/round_{number:02d}/image.png")
        left, right = st.columns(2)
        with left:
            show_image(records[0].image_path, "第 0 轮 · 原始图片")
        with right:
            show_image(current.image_path, f"第 {number} 轮 · 当前图片")
        left, right = st.columns(2)
        with left:
            st.markdown("**上一轮描述**")
            st.write(
                records[number - 1].description
                if number > 1
                else "第 0 轮仅保存原始图片，没有模型描述。"
            )
        with right:
            st.markdown("**当前轮次描述**")
            st.write(current.description if number else "第 0 轮仅保存原始图片，没有模型描述。")
        with st.expander(f"查看第 0–{len(records) - 1} 轮图片"):
            for column, record in zip(st.columns(len(records)), records):
                with column:
                    show_image(record.image_path, f"第 {record.metadata['round']} 轮")
        if status:
            st.info(status)
        else:
            filename = f"{sample_id}_round_{number:02d}.png"
            show_image(
                outputs / "vision/ssim_heatmap" / exp_id / filename,
                "SSIM 局部结构差异 · 固定 0–1 色标",
            )
            with st.expander("查看双色轮廓叠合", expanded=True):
                show_image(
                    outputs / "vision/edge_overlay" / exp_id / filename,
                    "青色：第 0 轮；品红：当前轮次；白色：重合",
                )
            show_image(
                outputs / "vision/palette_strip" / exp_id / f"{sample_id}_palette_barcode.png",
                "逐轮五色比例与平均饱和度",
            )
        st.caption(
            "结构比较统一缩放到 512×512。构图移动和缩放也会影响像素指标，需结合实际画面判断。"
        )
    with tabs[1]:
        st.subheader(f"{exp_id} / {sample_id} / 第 {number} 轮")
        table = outputs / "tables/vision_metrics.csv"
        if status or not table.exists():
            st.info(status or "视觉指标表尚未生成。")
        else:
            with table.open(encoding="utf-8", newline="") as stream:
                all_rows = list(csv.DictReader(stream))
            rows = sorted(
                (
                    row
                    for row in all_rows
                    if row["exp_id"] == exp_id and row["sample_id"] == sample_id
                ),
                key=lambda row: int(row["round"]),
            )
            if [int(row["round"]) for row in rows] != list(range(6)):
                st.error("指标表缺少该样本的完整轮次，请重新导出。")
            else:
                row = rows[number]
                columns = st.columns(3)
                for column, label, key in zip(
                    columns,
                    ("SSIM", "轮廓重合率", "平均饱和度"),
                    ("ssim_to_r0", "edge_iou_to_r0", "mean_saturation"),
                ):
                    column.metric(label, f"{float(row[key]):.4f}")
                figure = go.Figure()
                for key, name in [
                    ("ssim_to_r0", "与第 0 轮的 SSIM"),
                    ("edge_iou_to_r0", "轮廓重合率"),
                    ("mean_saturation", "平均饱和度"),
                ]:
                    figure.add_scatter(
                        x=list(range(6)),
                        y=[float(row[key]) for row in rows],
                        mode="lines+markers",
                        name=name,
                    )
                figure.update_layout(
                    xaxis_title="传递轮次",
                    yaxis_title="指标数值",
                    height=380,
                    yaxis_range=[-1, 1.05],
                    xaxis_dtick=1,
                    legend_orientation="h",
                )
                st.plotly_chart(figure, width="stretch")
                st.caption("每条曲线分别反映结构重合、边缘重合或颜色变化，指标含义各自独立。")
                st.dataframe(rows, hide_index=True, width="stretch")
                st.download_button(
                    "下载视觉指标表",
                    table.read_bytes(),
                    file_name="vision_metrics.csv",
                    mime="text/csv",
                )
    with tabs[4]:
        if len(records) < 6:
            st.info("请选择已完成第 5 轮的样本参与竞猜。")
            return
        st.write("根据第 5 轮图片，猜一猜原始图片保留了哪些线索。")
        show_image(records[5].image_path, f"{exp_id} · 第 5 轮")
        alternatives = [
            candidate
            for candidate in samples
            if candidate != sample_id and not incomplete_sample_note(runs, exp_id, candidate)
        ][:3]
        candidates = sorted([sample_id, *alternatives])
        st.caption("候选样本编号：" + "、".join(candidates))
        reveal_key = f"quiz_revealed_{exp_id}_{sample_id}"
        if st.toggle("揭晓完整传递链条", key=reveal_key):
            for record in records:
                with st.expander(f"第 {record.metadata['round']} 轮", expanded=True):
                    show_image(record.image_path, f"第 {record.metadata['round']} 轮")
                    if record.description:
                        st.write(record.description)


if __name__ == "__main__":
    main()
