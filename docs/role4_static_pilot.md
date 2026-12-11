# 角色 4：静态图像样例验收与面板启动

> 本文保留为早期 12 行样例阶段的记录。2026-12-10 已扩展为组 1、2 全量静态分析与组 4 视频分析；最新范围、启动、输出及录屏状态见 [本机审阅说明](role4_local_review.md)。旧表的 HSV 相关系数已修正，以本次新表为准。

## 本阶段完成范围

本机使用 Python 3.12，依照 `uv.lock` 执行 `uv sync --locked --group vision`。在 `role4/static-vision-dashboard` 分支开发。此次从云盘下载的两组各包含 `photo_01`、`comic_01`、`poster_01`、`chart_01`，保留各组 `experiment_config.json`。当前先分析两组 `poster_01`，每组第 0–5 轮，共 12 行指标。其余样本等待样例验收后处理。

## 启动和演示路线

在仓库根目录执行：

```powershell
uv sync --locked --group vision
uv run --locked --group vision streamlit run src/app/dashboard.py --server.address 127.0.0.1
```

浏览器打开 `http://127.0.0.1:8501`。这台电脑也可以双击仓库外“大作业”文件夹中的“启动角色4面板.cmd”。窗口关闭后服务会停止，再次双击即可启动。

建议用 30 秒演示：选择 `exp1_baseline`、`poster_01`，把轮次滑块从 0 移至 5，查看图片与描述；查看热力图，指出副标题和地球位置变化；切换 `exp2_short_prompt` 并保留第 5 轮，观察海报如何演变成地月探测画面；进入“视觉指标”查看 SSIM 与饱和度曲线。

面板支持完整序列和课堂揭晓。竞猜候选包含当前样本和同组至多三个其他样本。语义轨迹与视频页面展示待交接文件说明，后续接入角色 3、角色 2 的实际数据。已下载且尚未分析的样本仍可浏览图片和描述，并显示分析尚未生成的提示。

## 输出位置

- 指标表：`outputs/tables/vision_metrics.csv`。
- SSIM：`outputs/vision/ssim_heatmap/<exp_id>/poster_01_round_00.png` 至 `poster_01_round_05.png`。
- 双色轮廓：`outputs/vision/edge_overlay/<exp_id>/poster_01_round_00.png` 至 `poster_01_round_05.png`。
- 六轮五色色卡：`outputs/vision/palette_strip/<exp_id>/poster_01_palette_barcode.png`。
- 来源校验与色块占比：`outputs/vision/analysis_manifest/<exp_id>/poster_01.json`。

`<exp_id>` 分别为 `exp1_baseline`、`exp2_short_prompt`。图像通过交大云盘交接，指标 CSV 可随代码提交 GitHub。

## 重跑与扩展

出图时自动选用可用的中文字体，包括 macOS 的苹方、黑体或宋体，以及微软雅黑和 Noto Sans CJK SC。系统缺少可识别的中文字体时，可安装 Noto Sans CJK SC。

重新分析这两个样例：

```powershell
uv run --locked --group vision python -m src.quant_vision.cli --samples poster_01
```

样例验收后处理当前下载的全部样本：

```powershell
uv run --locked --group vision python -m src.quant_vision.cli
```

CSV 以 `(exp_id, sample_id, round)` 为唯一索引，重跑替换所选样本的行并保留其他样本。脚本遇到缺少轮次、损坏图片、描述与元数据不一致时会报错。面板校验输入图片、描述、元数据和配置的 SHA-256，来源变化后提示重新导出。

## 指标解释与交接约定

结构与边缘比较统一把图片双线性缩放到 512×512；调色盘聚类把该分析图再缩放到 256×256。原始归档保持不变，面板中的原始图片与生成图片保留各自宽高比。SSIM 热力图使用固定 0–1 色标，取 `clip(1-局部SSIM,0,1)` 后平滑。

`ssim_to_r0` 比较当前轮与第 0 轮，`ssim_to_prev` 比较当前轮与上一轮。第 0 轮按自身比较。Canny 边缘膨胀后计算交并比；两个集合均为空时按完全一致记为 1。HSV 三维直方图使用 18×8×8 个区间，饱和度缩放至 0–1。`palette_hex_json` 保存按占比降序排列的五个十六进制颜色，具体占比另存来源校验 JSON。静态图像的 `optical_flow_energy` 留空。

SSIM 和轮廓交并比会受到版式位置、缩放和栅格对齐影响。HSV 直方图描述总体颜色分布；这些指标需要结合可见图片和描述解释。当前统计限于一个海报样本，后续全量结果再形成跨样本结论。

## 验证命令

```powershell
uv run --locked --group vision pytest tests/test_quant_vision.py
uvx pre-commit run
```

基础环境运行全仓 pytest 时会跳过角色 4 的测试。安装 `vision` 依赖组后使用上面的命令运行。

测试覆盖合成图像的实际出图、CSV 列名和唯一索引、结构与颜色指标、缺失和错配归档，以及 Streamlit 切换实验组和轮次、源图片变更后的过期提示。视频光流和语义轨迹待后续阶段验证。
