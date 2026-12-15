# 角色三复现与报告编译说明

## 计算指标与导出统计图

将五组正式归档解包到 `runs/`，保留各实验的 `experiment_config.json`、样本目录与轮次目录。在仓库根目录运行：

```sh
uv sync --locked --group vector
uv run --locked --group vector python -m src.quant_vector.cli --runs-dir runs --output-dir outputs
```

分析在本地 CPU 上运行，调用 `OFA-Sys/chinese-clip-vit-base-patch16`、`BAAI/bge-small-zh-v1.5` 与 `RapidOCR` ONNXRuntime。已缓存公开模型权重的环境可设置 `HF_HUB_OFFLINE=1` 离线运行。动作视频按片长均匀抽取 8 帧。

全量运行产出 380 条图像指标（`outputs/tables/vector_metrics.csv`，其中组 2 `chart_04` 仅含第 0 至 1 轮）、16 条视频指标（`outputs/tables/video_vector_metrics.csv`）、四组 300 DPI PNG 与矢量 PDF 统计图，以及 64 条交互式轨迹数据（`outputs/figures/umap_trajectories_plotly.json`）。仅重绘统计图时附加 `--plots-only`；使用 `--image-sample poster_01 --video-sample action_01_wave --output-dir outputs/role3-pilot` 可执行单样本试跑。

## 编译项目报告 PDF

报告使用 Typst（0.15 及以上版本）排版，工程位于 `docs/report/`，包含模板 `template.typ`、入口 `main.typ` 与 `chapters/` 下全部六章及附录。正文采用 `Noto Serif SC` 搭配 `Noto Sans SC` 标题与矢量 PDF 插图。

如需重新生成第 2 章系统架构图、第 3.3 节角色四视觉配图并编译完整报告，在仓库根目录运行：

```powershell
New-Item -ItemType Directory -Path 'outputs/report/diagrams' -Force | Out-Null
mmdc -i docs/report_sec2_1_and_2_2.md -o outputs/report/diagrams/architecture.md -e pdf -t neutral
uv run --locked --group vision python -m src.quant_vision.cli --experiments exp1_baseline exp2_short_prompt exp3a_vlm_terra exp3b_t2i_flux --include-video
uv run --locked --group vision python -m src.quant_vision.ppt_assets
uv run --locked --group vector python docs/report/build.py --out outputs/report/AI版传话游戏_项目报告.pdf
```
