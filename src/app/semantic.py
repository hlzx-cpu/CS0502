import csv
import json
from math import isclose, isfinite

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
        if sample in samples or not all(len(trace[key]) == 6 for key in ("x", "y", "customdata")):
            raise ValueError(f"{exp}/{sample} 的语义轨迹应为单条六轮记录")
        for number, (x, y, point) in enumerate(zip(trace["x"], trace["y"], trace["customdata"])):
            key = (exp, sample, number)
            row = rows[key]
            if point[0] != number or not all(
                isfinite(float(row[column])) and isclose(value, float(row[column]), abs_tol=1e-7)
                for value, column in ((x, "umap_x"), (y, "umap_y"), (point[1], "clip_sim_to_r0"))
            ):
                raise ValueError(f"{exp}/{sample} 第 {number} 轮的轨迹与向量表不一致")
            matched.add(key)
        samples[sample] = {**trace, "visible": True, "hovertemplate": SEMANTIC_HOVER}
    if not groups or matched != set(rows):
        raise ValueError("语义轨迹与向量表的轮次覆盖不同")
    return {"groups": groups, "layout": source["layout"]}
