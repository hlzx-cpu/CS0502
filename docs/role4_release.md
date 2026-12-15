# 角色 4 本轮启动与交接

## 正式数据

| 实验 | 完整样本 | 轮次 | 指标行数 |
| --- | ---: | --- | ---: |
| 组 1 `exp1_baseline` | 16 | 0–5 | 96 |
| 组 2 `exp2_short_prompt` | 15 | 0–5 | 90 |
| 组 3A `exp3a_vlm_terra` | 16 | 0–5 | 96 |
| 组 3B `exp3b_t2i_flux` | 16 | 0–5 | 96 |
| 组 4 `exp4_video` | 4 | 0–3 | 16 |
| 合计 | 67 | | 394 |

组 2 的 `chart_04` 只完成第 0、1 轮。图文和语义页展示已有两轮，并标出缺少的第 2–5 轮。像素级批处理继续使用完整传递链。四组第 5 轮对照使用共同的 15 张原始图片，按编号和 SHA-256 核对。

数据来自交大云盘「CS0502大作业」的 `runs/`。组 3A、3B 分别解包 `exp3a_vlm_terra/exp3a_vlm_terra_16.zip` 和 `exp3b_t2i_flux/exp3b_t2i_flux_16.zip`，组 4 使用 `exp4_video.zip`。每组保留 `experiment_config.json`，组 4 同时保留 `input_protocol.json`。

## 重建图表与离线页面

在仓库根目录使用 Python 3.12：

```powershell
uv sync --locked --group vision
uv run --locked --group vision python -m src.quant_vision.cli --experiments exp1_baseline exp2_short_prompt exp3a_vlm_terra exp3b_t2i_flux --include-video
uv run --locked --group vision python -m src.quant_vision.ppt_assets
uv run --locked --group vision python -m src.app.export_exhibition --target outputs/role4_exhibition
uv run --locked --group vision pytest -q --basetemp tmp/role4-pytest
```

打开 `outputs/role4_exhibition/开始审阅.html`。离线页面沿用浅色扎染背景、宋体和细边框。共享包解压到有正式 `runs/` 的仓库根目录，浏览器按相对路径读取媒体与图表。导出前会核对配置、媒体、描述和元数据的 SHA-256。

## 启动 Streamlit

```powershell
uv run --locked --group vision streamlit run src/app/dashboard.py --server.address 127.0.0.1 --server.headless true --browser.gatherUsageStats false
```

打开 <http://127.0.0.1:8501>。语义页从角色 3 的 `outputs/tables/vector_metrics.csv`（380 行）和 `outputs/figures/umap_trajectories_plotly.json` 读取 64 条轨迹。缺少任一文件时，图文演变、视觉指标、动作视频和课堂竞猜仍可使用。`outputs/tables/video_vector_metrics.csv` 提供 16 行视频相似度与相邻抽样帧一致度。

## 交接路径

- 报告正文和引用图见 [报告第 3.3 节](report_sec3_3.md)。
- 指标总表为 `outputs/tables/vision_metrics.csv`。四组共同样本汇总为 `outputs/tables/role4_paired_summary.csv`。
- 热力图、双色轮廓、色带和光流分别在 `outputs/vision/ssim_heatmap/`、`edge_overlay/`、`palette_strip/`、`video_flow/`。
- PPT 配图和演示路线见 [P11–P12 交接](role4_p11_p12_handoff.md)。GitHub 同步代码、文档和指标总表，实验媒体及批量产出从小组交大云盘 `outputs/` 获取。
- 云盘先解压 `角色4_面板与视觉分析_20261214.zip` 和 `角色4_SSIM热力图全量_20261214.zip`，再解压 `角色4_离线展览_64条轨迹_20261214.zip` 到同一仓库根目录。打开 `outputs/role4_exhibition/开始审阅.html`。
