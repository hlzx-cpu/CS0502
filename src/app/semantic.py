import csv
import json
from math import isclose, isfinite

from src.quant_vision.archive import IMAGE_ROUNDS, PARTIAL_IMAGE_SAMPLE

SEMANTIC_HOVER = (
    "第 %{customdata[0]:.0f} 轮<br>与原始图片的 CLIP 相似度 %{customdata[1]:.3f}"
    "<br>%{hovertext}<extra></extra>"
)


def read_semantic_data(outputs):
    table = outputs / "tables/vector_metrics.csv"
    chart = outputs / "figures/umap_trajectories_plotly.json"
    if not (table.is_file() and chart.is_file()):
        return None

    with table.open(encoding="utf-8-sig", newline="") as stream:
        rows = {}
        for row in csv.DictReader(stream):
            key = (row["exp_id"], row["sample_id"], int(row["round"]))
            if key in rows:
                raise ValueError(f"向量指标有重复轮次 {key}")
            rows[key] = row

    source = json.loads(chart.read_text(encoding="utf-8-sig"))
    groups = {}
    matched = set()
    for trace in source["data"]:
        exp, sample = trace["meta"]["exp_id"], trace["meta"]["sample_id"]
        samples = groups.setdefault(exp, {})
        count = len(trace["x"])
        allowed = count == len(IMAGE_ROUNDS) or (
            (exp, sample) == PARTIAL_IMAGE_SAMPLE and 2 <= count < len(IMAGE_ROUNDS)
        )
        if (
            sample in samples
            or not allowed
            or len(trace["y"]) != count
            or len(trace["customdata"]) != count
        ):
            raise ValueError(f"{exp}/{sample} 的语义轨迹轮次数不符合归档")
        for number, (x, y, point) in enumerate(zip(trace["x"], trace["y"], trace["customdata"])):
            key = (exp, sample, number)
            row = rows[key]
            if point[0] != number or not all(
                isfinite(float(row[column])) and isclose(value, float(row[column]), abs_tol=1e-7)
                for value, column in ((x, "umap_x"), (y, "umap_y"), (point[1], "clip_sim_to_r0"))
            ):
                raise ValueError(f"{exp}/{sample} 第 {number} 轮的轨迹与向量表不一致")
            matched.add(key)
        samples[sample] = {
            **trace,
            "visible": True,
            "hovertemplate": SEMANTIC_HOVER,
            "mode": "lines+markers+text",
            "text": [str(number) for number in range(count)],
            "textposition": "top center",
            "textfont": {"color": "#213d36", "size": 13},
            "line": {"color": "#347367", "width": 3},
            "marker": {
                "color": ["#b87839", *(["#347367"] * (count - 1))],
                "size": 11,
                "line": {"color": "#fffaf0", "width": 1.5},
            },
        }
    if not groups or matched != set(rows):
        raise ValueError("语义轨迹与向量表的轮次覆盖不同")
    traces = [trace for samples in groups.values() for trace in samples.values()]
    layout = source["layout"] | {
        "title": None,
        "height": 350,
        "margin": {"l": 54, "r": 26, "t": 26, "b": 48},
        "paper_bgcolor": "#fffcf4",
        "plot_bgcolor": "#fffcf4",
        "font": {"family": "Microsoft YaHei, sans-serif", "size": 13, "color": "#314941"},
    }
    for axis in ("xaxis", "yaxis"):
        layout[axis] = layout.get(axis, {}) | {"gridcolor": "#e6e8dc", "zerolinecolor": "#d6dbcf"}
    return {
        "groups": groups,
        "layout": layout,
        "complete": sum(len(trace["x"]) == len(IMAGE_ROUNDS) for trace in traces),
        "total": len(traces),
    }


def read_video_vectors(outputs):
    path = outputs / "tables/video_vector_metrics.csv"
    groups = {}
    if not path.is_file():
        return groups
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            number = int(row["round"])
            rounds = groups.setdefault(row["sample_id"], {})
            if row["exp_id"] != "exp4_video" or number in rounds:
                raise ValueError("视频向量表包含实验组错误或重复轮次")
            similarity = float(row["clip_video_sim_to_r0"])
            consistency = float(row["temporal_frame_consistency"])
            if not all(isfinite(value) and -1 <= value <= 1 for value in (similarity, consistency)):
                raise ValueError("视频向量表包含无效的相似度")
            rounds[number] = {"similarity": similarity, "consistency": consistency}
    if any(set(rounds) != set(range(4)) for rounds in groups.values()):
        raise ValueError("视频向量表中的动作应有第 0–3 轮")
    return groups
