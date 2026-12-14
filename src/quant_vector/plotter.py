from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch
from scipy.stats import gaussian_kde

from .metrics import IMAGE_GROUPS

CATEGORIES = {
    "photo": ("照片", "#0072B2"),
    "comic": ("漫画", "#D38900"),
    "poster": ("海报", "#008D69"),
    "chart": ("图表", "#CC5135"),
}
BASE, SHORT, TERRA, FLUX = IMAGE_GROUPS
GROUPS = {
    BASE: ("基准", "#315C90"),
    SHORT: ("简短描述", "#AD681B"),
    TERRA: ("替换理解模型", "#007C6E"),
    FLUX: ("替换生成模型", "#7B4A85"),
}
STAGES = {
    "describer_omission": ("理解端遗漏或误写", "#315C90"),
    "generator_deviation": ("生成端偏离", "#AB661C"),
    "hallucination_amplification": ("幻觉放大", "#884A77"),
}
LABELS = {
    "clip_sim_to_r0": "图像语义",
    "bge_text_sim_to_r1": "描述语义",
    "ocr_char_recall_to_r0": "字符保留",
    "ssim_global_to_r0": "局部结构",
    "hsv_corr_to_r0": "配色分布",
}
INK = "#223247"
GRID = "#DFE5EA"
CJK_FONTS = (
    "Microsoft YaHei",
    "SimHei",
    "PingFang SC",
    "Hiragino Sans GB",
    "Songti SC",
    "STHeiti",
    "Heiti SC",
    "Heiti TC",
    "Noto Sans CJK SC",
    "Source Han Sans SC",
    "Arial Unicode MS",
)


def configure_fonts() -> None:
    plt.switch_backend("Agg")
    installed = {entry.name for entry in font_manager.fontManager.ttflist}
    fonts = [name for name in CJK_FONTS if name in installed]
    if not fonts:
        raise RuntimeError(
            "请安装微软雅黑、黑体、苹方（PingFang SC）、冬青黑体、宋体或 Noto Sans CJK SC 以绘制中文统计图"
        )
    mpl.rcParams.update(
        {
            "font.family": fonts,
            "font.size": 10,
            "axes.unicode_minus": False,
            "pdf.fonttype": 42,
            "axes.labelcolor": INK,
            "axes.titlecolor": INK,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": GRID,
            "xtick.color": INK,
            "ytick.color": INK,
            "text.color": INK,
            "legend.frameon": False,
            "grid.color": GRID,
        }
    )


def save(figure, destination: Path) -> None:
    for extension in ("png", "pdf"):
        figure.savefig(
            destination.with_suffix(f".{extension}"), dpi=300, bbox_inches="tight", pad_inches=0.18
        )
    plt.close(figure)


def plotly_trajectories(data: pd.DataFrame, destination: Path) -> None:
    plot = go.Figure()
    for (experiment, sample), points in data.groupby(["exp_id", "sample_id"], sort=False):
        name, color = CATEGORIES[points.iloc[0]["category"]]
        points = points.sort_values("round")
        plot.add_trace(
            go.Scatter(
                x=points["umap_x"].tolist(),
                y=points["umap_y"].tolist(),
                name=f"{GROUPS[experiment][0]} · {sample}",
                mode="lines+markers",
                legendgroup=experiment,
                line={"color": color},
                marker={
                    "symbol": ["star"] + ["circle"] * (len(points) - 1),
                    "size": [11] + [7] * (len(points) - 1),
                },
                customdata=points[["round", "clip_sim_to_r0"]].to_numpy().tolist(),
                meta={
                    "exp_id": experiment,
                    "sample_id": sample,
                    "category": points.iloc[0]["category"],
                },
                hovertemplate=f"{name} · {sample}<br>第 %{{customdata[0]:.0f}} 轮<br>与原图相似 %{{customdata[1]:.3f}}<extra></extra>",
                visible=True if experiment == BASE else "legendonly",
            )
        )
    plot.update_layout(
        template="plotly_white", title="逐轮语义轨迹", xaxis_title="UMAP 1", yaxis_title="UMAP 2"
    )
    plot.update_yaxes(scaleanchor="x", scaleratio=1)
    plot.write_json(str(destination))


def draw_trajectory(axis, coordinates, color: str, detail: bool = False) -> None:
    for index, (start, end) in enumerate(zip(coordinates[:-1], coordinates[1:], strict=True)):
        axis.add_patch(
            FancyArrowPatch(
                start,
                end,
                arrowstyle="-|>",
                mutation_scale=10 if detail else 7,
                connectionstyle="arc3,rad=0.055",
                color=color,
                lw=1.7 if detail else 1.1,
                alpha=0.36 + 0.14 * index,
                shrinkA=3 if detail else 1,
                shrinkB=3 if detail else 1,
                zorder=2,
            )
        )
    axis.scatter(
        *coordinates[0],
        marker="*",
        s=84 if detail else 56,
        color=color,
        edgecolors=INK,
        linewidths=0.7,
        zorder=4,
    )
    axis.scatter(
        *coordinates[-1],
        s=36 if detail else 21,
        color=color,
        edgecolors="white",
        linewidths=0.75,
        zorder=4,
    )


def umap_figure(baseline: pd.DataFrame):
    figure = plt.figure(figsize=(11.4, 6.8), layout="constrained")
    grid = figure.add_gridspec(nrows=2, ncols=2, width_ratios=(2.35, 1))
    axis = figure.add_subplot(grid[:, 0])
    final = baseline.loc[baseline["round"] == 5, ["umap_x", "umap_y"]].to_numpy()
    if len(final) >= 4 and np.linalg.matrix_rank(final - final.mean(axis=0)) == 2:
        margin = np.maximum(np.ptp(final, axis=0) * 0.25, 0.3)
        x, y = np.meshgrid(
            np.linspace(final[:, 0].min() - margin[0], final[:, 0].max() + margin[0], 90),
            np.linspace(final[:, 1].min() - margin[1], final[:, 1].max() + margin[1], 90),
        )
        density = gaussian_kde(final.T)(np.vstack((x.ravel(), y.ravel()))).reshape(x.shape)
        levels = density.max() * np.array([0.22, 0.42, 0.65])
        axis.contour(x, y, density, levels=levels, colors=["#BAC9D7"], linewidths=0.8, zorder=1)
    tracks = {}
    for sample, points in baseline.groupby("sample_id", sort=True):
        _, color = CATEGORIES[points.iloc[0]["category"]]
        coordinates = points.sort_values("round")[["umap_x", "umap_y"]].to_numpy()
        draw_trajectory(axis, coordinates, color)
        tracks[sample] = (coordinates, color)
    insets = [sample for sample in ("poster_01", "chart_01") if sample in tracks]
    offsets = ((6, -10), (5, 5), (-13, 5), (5, 5), (5, 5), (6, -12))
    for index, sample in enumerate(insets):
        detail = figure.add_subplot(grid[index, 1])
        coordinates, color = tracks[sample]
        draw_trajectory(detail, coordinates, color, detail=True)
        for number, point in enumerate(coordinates):
            detail.annotate(
                str(number),
                point,
                xytext=offsets[number],
                textcoords="offset points",
                fontsize=8,
            )
        detail.set(title=f"{sample} · 局部放大", aspect="equal")
        detail.tick_params(axis="both", labelsize=8)
        detail.grid(alpha=0.46)
        detail.margins(0.25)
    legend = [
        Line2D([0], [0], color=color, lw=2, label=name) for name, color in CATEGORIES.values()
    ]
    legend.extend(
        [
            Line2D([0], [0], color=INK, marker=marker, lw=0, label=name)
            for marker, name in (("*", "原始图像"), ("o", "第 5 轮"))
        ]
    )
    axis.legend(handles=legend, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    sample_count = baseline["sample_id"].nunique()
    axis.set(
        title=f"基准组 {sample_count} 张图像的逐轮语义轨迹",
        xlabel="UMAP 1",
        ylabel="UMAP 2",
        aspect="equal",
    )
    axis.grid(alpha=0.55)
    axis.autoscale_view()
    axis.margins(0.12)
    return figure


def attribution_figure(baseline: pd.DataFrame, attribution: Path):
    figure, (left, right) = plt.subplots(1, 2, figsize=(12.2, 5), layout="constrained")
    steps = (
        ("step_describe_sim", "理解匹配", "#315C90"),
        ("step_generate_sim", "生成匹配", "#B47324"),
    )
    for index, (category, _) in enumerate(CATEGORIES.items()):
        selected = baseline[baseline["category"] == category]
        for offset, (column, _, color) in zip((-0.16, 0.16), steps, strict=True):
            values = selected[column].dropna().to_numpy()
            if len(values) == 0:
                continue
            box = left.boxplot(
                [values],
                positions=[index + offset],
                widths=0.25,
                patch_artist=True,
                showfliers=False,
                manage_ticks=False,
                medianprops={"color": color, "lw": 2},
            )
            box["boxes"][0].set(facecolor=mpl.colors.to_rgba(color, 0.13), edgecolor=color)
            jitter = np.linspace(-0.075, 0.075, len(values))
            left.scatter(index + offset + jitter, values, color=color, s=10, alpha=0.54, zorder=3)
    left.set_xticks(range(4), [name for name, _ in CATEGORIES.values()])
    left.set(
        title="基准组两阶段匹配度", ylabel="Chinese-CLIP 余弦相似度", xlabel="每点代表一个生成轮次"
    )
    left.legend(
        handles=[Line2D([0], [0], color=color, lw=2, label=name) for _, name, color in steps]
    )
    left.grid(axis="y", alpha=0.65)

    right.set_title("人工选入的典型失真事件")
    if not attribution.is_file():
        right.text(0.5, 0.5, "归因记录尚未提供", ha="center", transform=right.transAxes)
        right.set_axis_off()
        return figure
    events = pd.read_csv(attribution)
    categories = [*CATEGORIES, "action_video"]
    if set(events["category"]) - set(categories) or set(events["loss_stage"]) - set(STAGES):
        raise ValueError(f"{attribution}: 存在未知媒体类别或失真归因")
    counts = pd.crosstab(events["category"], events["loss_stage"]).reindex(
        index=categories, columns=list(STAGES), fill_value=0
    )
    totals = counts.sum(axis=1)
    ratios = counts.div(totals.replace(0, np.nan), axis=0).fillna(0) * 100
    level = np.zeros(len(categories))
    for stage, (name, color) in STAGES.items():
        values = ratios[stage].to_numpy()
        right.bar(range(len(categories)), values, bottom=level, width=0.62, label=name, color=color)
        for index, value in enumerate(values):
            if value >= 4:
                right.text(
                    index,
                    level[index] + value / 2,
                    f"{counts.iloc[index][stage]}",
                    color="white",
                    ha="center",
                    va="center",
                    fontsize=8 if value < 13 else 10,
                )
        level += values
    names = [*(name for name, _ in CATEGORIES.values()), "视频"]
    right.set_xticks(
        range(len(names)),
        [f"{name}\n（{total} 条）" for name, total in zip(names, totals, strict=True)],
    )
    right.set(
        ylim=(0, 105),
        ylabel="类别内事件占比（%）",
        xlabel=f"合计 {len(events)} 条，柱内数字为事件数",
    )
    right.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=3, fontsize=8)
    return figure


def curve(axis, data: pd.DataFrame, metric: str, color: str, label: str, style: str = "-"):
    statistics = data.groupby("round")[metric].agg(["mean", "std"]).dropna(subset=["mean"])
    values = statistics["mean"].to_numpy()
    deviation = statistics["std"].fillna(0).to_numpy()
    axis.plot(
        statistics.index,
        values,
        linestyle=style,
        marker="o" if style == "-" else "s",
        lw=1.8,
        ms=4,
        color=color,
        label=label,
    )
    floor = 0.0 if metric == "ocr_char_recall_to_r0" else -1.0
    axis.fill_between(
        statistics.index,
        np.maximum(values - deviation, floor),
        np.minimum(values + deviation, 1.0),
        alpha=0.13,
        color=color,
    )


def complete_paired_samples(
    baseline: pd.DataFrame, comparing: pd.DataFrame, expected_rounds: int = 6
) -> tuple[list[str], list[str]]:
    base_complete = {
        sample for sample, group in baseline.groupby("sample_id") if len(group) == expected_rounds
    }
    comp_counts = comparing.groupby("sample_id").size()
    complete = sorted(
        sample
        for sample, count in comp_counts.items()
        if count == expected_rounds and sample in base_complete
    )
    incomplete = sorted(sample for sample, count in comp_counts.items() if count < expected_rounds)
    return complete, incomplete


def curves_figure(data: pd.DataFrame, baseline: pd.DataFrame):
    figure, grid = plt.subplots(2, 2, figsize=(12.2, 8.7), layout="constrained", sharex=True)
    axes = grid.ravel()
    for category, (label, color) in CATEGORIES.items():
        subset = baseline[baseline["category"] == category]
        curve(
            axes[0],
            subset,
            "clip_sim_to_r0",
            color,
            f"{label}（{subset['sample_id'].nunique()} 张）",
        )
    axes[0].set_title(f"A  基准组的四类图像（共 {baseline['sample_id'].nunique()} 张）", loc="left")
    for axis, experiment, secondary, title in zip(
        axes[1:],
        (SHORT, TERRA, FLUX),
        ("bge_text_sim_to_r1", "ocr_char_recall_to_r0", "ocr_char_recall_to_r0"),
        ("B  描述详略", "C  替换理解模型", "D  替换生成模型"),
        strict=True,
    ):
        raw_comparing = data[data["exp_id"] == experiment]
        complete, incomplete = complete_paired_samples(baseline, raw_comparing)
        comparing = raw_comparing[raw_comparing["sample_id"].isin(complete)]
        paired = baseline[baseline["sample_id"].isin(complete)]
        for group, subset in ((BASE, paired), (experiment, comparing)):
            name, color = GROUPS[group]
            curve(axis, subset, "clip_sim_to_r0", color, f"{name} · 图像")
            curve(axis, subset, secondary, color, f"{name} · {LABELS[secondary]}", "--")
        note = f"{len(complete)} 对完整五轮"
        if secondary == "ocr_char_recall_to_r0":
            ocr_count = paired[paired["round"] == 0]["ocr_char_recall_to_r0"].notna().sum()
            note += f"，字符 {ocr_count} 对"
        if incomplete:
            note += f"；{'、'.join(incomplete)} 缺第 2–5 轮"
        axis.set_title(f"{title}（{note}）", loc="left", fontsize=10)
    for axis in axes:
        axis.set_xticks(range(6))
        axis.set_ylabel("相似度或保留率")
        axis.legend(loc="lower left", ncol=2, fontsize=8)
        axis.grid(axis="y", alpha=0.6)
    for axis in axes[2:]:
        axis.set_xlabel("传递轮次")
    figure.suptitle("逐轮保留程度 · 均值与样本间标准差")
    return figure


def radar_figure(baseline: pd.DataFrame):
    figure, axes = plt.subplots(
        1, 4, figsize=(15.6, 4.5), subplot_kw={"projection": "polar"}, layout="constrained"
    )
    figure.get_layout_engine().set(w_pad=0.38, wspace=0.14)
    styles = ((1, "-", 0.22), (3, "--", 0.14), (5, "-.", 0.09))
    for axis, (category, (label, color)) in zip(axes, CATEGORIES.items(), strict=True):
        data = baseline[baseline["category"] == category]
        sample_count = data["sample_id"].nunique()
        ocr_count = data[data["round"] == 0]["ocr_char_recall_to_r0"].notna().sum()
        axis.set_title(f"{label}（{sample_count} 张，字符 {ocr_count} 张）", pad=24)
        if data.empty:
            axis.set_axis_off()
            continue
        metrics = [name for name in LABELS if data[name].notna().any()]
        angles = np.linspace(0, 2 * np.pi, len(metrics), endpoint=False)
        closed = np.r_[angles, angles[0]]
        for number, style, alpha in styles:
            scores = (
                data.loc[data["round"] == number, metrics].mean().clip(lower=0, upper=1).to_numpy()
            )
            axis.plot(closed, np.r_[scores, scores[0]], color=color, linestyle=style, lw=1.8)
            axis.fill(closed, np.r_[scores, scores[0]], color=color, alpha=alpha)
        axis.set_xticks(angles, [LABELS[metric] for metric in metrics], fontsize=8.5)
        axis.tick_params(axis="x", pad=8)
        axis.set(ylim=(0, 1), yticks=[0.25, 0.5, 0.75, 1])
        axis.tick_params(axis="y", labelsize=7)
        axis.set_theta_offset(np.pi / 2)
        axis.set_theta_direction(-1)
    axes[-1].legend(
        handles=[
            Line2D([0], [0], color=INK, linestyle=style, label=f"第 {number} 轮")
            for number, style, _ in styles
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.19),
        ncol=3,
        fontsize=8,
    )
    return figure


def write_figures(images: pd.DataFrame, attribution: Path, destination: Path) -> None:
    configure_fonts()
    destination.mkdir(parents=True, exist_ok=True)
    baseline = images[images["exp_id"] == BASE]
    if baseline.empty:
        raise ValueError("绘图需要基准组数据")
    save(umap_figure(baseline), destination / "fig1_umap_trajectories")
    save(attribution_figure(baseline, attribution), destination / "fig2_dual_step_loss_waterfall")
    save(curves_figure(images, baseline), destination / "fig3_decay_curves_shaded")
    save(radar_figure(baseline), destination / "fig4_five_axis_radar")
    plotly_trajectories(images, destination / "umap_trajectories_plotly.json")
    print(f"已导出 4 组 PNG/PDF 图与 Plotly 轨迹到 {destination}", flush=True)
