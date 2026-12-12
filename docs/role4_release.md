# 角色 4 首版启动与交接

## 范围

组 1 的 16 个静态样本、组 2 的 8 个静态样本各有第 0–5 轮；组 4 的四个动作视频各有第 0–3 轮。`outputs/tables/vision_metrics.csv` 共 160 行。组 3A、3B 本次未扩展视觉指标；角色 3 语义轨迹与真实备用录屏待交接。

## 获取文件

GitHub PR 包含 `src/quant_vision/`、`src/app/`、测试、报告及 `vision_metrics.csv`。背景 PNG 是界面素材，随代码提交；实验媒体、批量图表、生成的 HTML 成品通过交大云盘同步。

从云盘下载正式 `runs/exp1_baseline/`、`runs/exp2_short_prompt/`、`runs/exp4_video/`，保留各自 `experiment_config.json`。将角色 4 成果 ZIP 解压到仓库根目录，得到：

```text
outputs/
  vision/                 热力图、轮廓、色卡、光流及来源清单
  figures/role4_ppt/      P11/P12 配图
  tables/                正式指标和八个配对样本汇总
  role4_exhibition/       展示页、背景及资料副本
```

直接打开 `outputs/role4_exhibition/开始审阅.html`，采用已选定的 C 版：宋体、浅色扎染背景、圆角按钮和图片细边框。页面依赖同一仓库的 `runs/` 与 `outputs/vision/`，不能只复制一个 HTML 文件。

## 从代码重建

使用 Python 3.12，在仓库根目录执行：

```powershell
uv sync --locked --group vision
uv run --locked --group vision python -m src.quant_vision.cli --include-video
uv run --locked --group vision python -m src.quant_vision.ppt_assets
uv run --locked --group vision python -m src.app.export_exhibition --target outputs/role4_exhibition
```

导出前会核对逐轮素材、配置、描述和元数据的 SHA-256，并检查页面所需分析图。若提示素材缺失或内容已变化，补齐归档后重新运行分析和导出。

可选 Streamlit 面板：

```powershell
uv run --locked --group vision streamlit run src/app/dashboard.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

浏览器访问 `http://127.0.0.1:8501`。图像和视频对照不需要调用模型接口。

## 配图与演示

P11 使用 `outputs/figures/role4_ppt/P11_static_overview.png` 与 `outputs/vision/ssim_heatmap/exp1_baseline/poster_01_round_05.png`；P12 使用 `outputs/figures/role4_ppt/P12_video_overview.png`。其余动作图在 `outputs/vision/video_flow/`。

演示先选组 1、海报 01，从第 0 轮切到第 5 轮；再切组 2；进入动作视频页，选择挥手、第 3 轮，对照播放视频并查看光流。完整讲稿见 `role4_p11_p12_handoff.md`。

## 指标口径与限制

SSIM 与轮廓比较统一缩放到 512×512，构图变化也会影响结果。HSV 相关系数已修正部分 OpenCV 版本对三维直方图返回 NaN 的问题，以本次 CSV 为准。视频累积光流受帧率、镜头和人物占比影响，不解释为动作保留率；不同动作的图分别定标。正式视频描述输入为带时标的帧网格。

当前 8 个共同样本第 5 轮 SSIM 均值为 0.3061 / 0.2150，详细描述组较高的样本为 6/8，属于小样本描述性统计。

本版验证：全仓 pytest 63 项通过，Ruff 检查与格式检查通过；160 行数值与来源校验通过。真实面板录屏尚未生成，`outputs/recordings/role4_dashboard_demo.mp4` 是待补路径。
