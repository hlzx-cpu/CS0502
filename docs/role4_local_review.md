# 角色 4 首版交接说明

本版交接组 1、2 全量静态分析、组 4 视频分析及本地展示页。代码通过任务分支 PR 审阅，实际图表与展示成品通过交大云盘交接。语义轨迹和真实备用录屏待补齐。

推荐先阅读 [首版启动与交接](role4_release.md)。云盘压缩包解压到仓库根目录，形成 `outputs/role4_exhibition/` 后，可直接打开其中的 `开始审阅.html`。

## 打开面板

本机可双击仓库外 `大作业/启动角色4面板.cmd`。服务已经运行时，直接打开 <http://127.0.0.1:8501>。

从仓库根目录重新安装和启动：

```powershell
uv sync --locked --group vision
uv run --locked --group vision streamlit run src/app/dashboard.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

这台电脑的 `uv.exe` 位于 `../.tools/bin/uv.exe`；双击启动脚本使用已经安装好的 `.venv`。面板只监听本机，不需要云端服务或模型 API。

另有仓库外的 `大作业/角色4-本机审阅_20261210/开始审阅.html`，提供离线图表、视频与路径索引，可在面板无法启动时查看。

## 已完成的范围

| 实验 | 样本数 | 轮次 | 指标行数 |
| --- | ---: | --- | ---: |
| 组 1 `exp1_baseline` | 16 | 0–5 | 96 |
| 组 2 `exp2_short_prompt` | 8 | 0–5 | 48 |
| 组 4 `exp4_video` | 4 | 0–3 | 16 |
| 合计 | 28 条传递链 | — | 160 |

数据来自交大云盘外层 `runs/` 的正式归档。实验配置快照保持原样；四段视频为挥手、饮水、指物、比心。旧的部分下载另存于仓库外 `大作业/旧数据备份_20261210/`，原 ZIP 与解压目录也保留。

本地任务分支为 `role4/full-local-review-dec10`，基于组长已经合并的 `main` 提交 `9dea64e`。

组 3A、3B 不在本次静态扩展范围；语义轨迹页继续等待角色 3 的正式文件。

## 图表与数据路径

以下路径以仓库根目录为起点：

| 内容 | 路径 |
| --- | --- |
| 全量正式指标表 | `outputs/tables/vision_metrics.csv` |
| 两组共同 8 个样本的第 5 轮汇总 | `outputs/tables/role4_paired_summary.csv` |
| 所有静态热力图 | `outputs/vision/ssim_heatmap/<exp_id>/<sample_id>_round_<00–05>.png` |
| 所有双色轮廓 | `outputs/vision/edge_overlay/<exp_id>/<sample_id>_round_<00–05>.png` |
| 每条静态链的六轮色卡 | `outputs/vision/palette_strip/<exp_id>/<sample_id>_palette_barcode.png` |
| 四段视频的四轮关键帧与光流图 | `outputs/vision/video_flow/<action_id>_strip_and_flow.png` |
| P11 静态对照与色卡总览 | `outputs/figures/role4_ppt/P11_static_overview.png` |
| P12 挥手四轮关键帧与光流 | `outputs/figures/role4_ppt/P12_video_overview.png` |
| 来源哈希、调色盘占比、视频帧率与时长 | `outputs/vision/analysis_manifest/<exp_id>/<sample_id>.json` |
| 本机数据核对结果 | `outputs/vision/local_validation.json` |

P11 的局部结构证据建议另用两组 `poster_01_round_05.png` 热力图及轮廓图；审阅文件夹也放有副本。所有 PNG 都由代码以 300 DPI 导出。

图片、视频和大型输出依照仓库约定在本机和云盘交接。当前尚未向角色 5 发送文件，交接说明在 `docs/role4_p11_p12_handoff.md`。

## 建议审阅路线

1. 图文演变：组 1 → `poster_01` → 第 0 轮，再切到第 5 轮。检查右侧图片和描述、热力图、轮廓、色卡是否对应同一轮。
2. 保持第 5 轮，切组 2；观察讲座海报如何转向地月探测画面。再换 `photo_01`、`comic_01` 或 `chart_01` 检查其他类别。
3. 视觉指标：查看曲线和原始行，下载全量 CSV。
4. 视频与光流：挥手 → 第 0 轮，再切到第 3 轮；播放左右视频，检查下方描述。展开四轮视频，查看关键帧和光流。
5. 切换饮水、指物、比心。逐个检查人物、动作、描述与选中编号相符。
6. 语义轨迹应明确显示等待交接；课堂竞猜可显示第 5 轮并揭晓传递链。

采用 C 版：宋体、标题加粗、整页浅色斜向扎染背景、圆角按钮与图片细边框。`开始审阅.html` 默认进入本版；页面已移除设计版本对比入口。早期 A/B 设计保留作审阅记录。设计过程见 `docs/role4_design_review.md`。

## 指标的准确含义

- 静态结构指标：原图和当前图双线性缩放为 512×512；SSIM 比较对应位置的结构。构图移位、宽高比变化、文字移动也会降低分数。
- 热力图：`clip(1 - 局部SSIM, 0, 1)`，各图固定 0–1 色标；亮色代表该位置差异较大。
- Canny：青色为第 0 轮，品红为当前轮，白色为重合；交并比按膨胀后的边缘计算。
- 色卡：固定种子的五类 K-Means，色块宽度表示颜色像素占比。HSV 直方图为 18×8×8 个区间；饱和度缩放至 0–1。
- 全量复查修正了 OpenCV 部分版本对三维直方图相关系数计算出 `NaN` 的问题：将全部 1152 个 bin 展为单列后计算，结果与 NumPy Pearson 相关系数一致。SSIM、轮廓和饱和度算法保持原口径；不要继续引用旧表的 HSV 相关系数。
- 光流：视频等比缩放到宽 480 像素；对相邻灰度帧计算 Farneback 光流，将每对帧的位移模长按画面位置相加，再取全图均值作为 `optical_flow_energy`。每轮另抽 6 个等间隔关键帧。
- 光流图同一样本四轮共用第 99 百分位色标上限，超过上限的部分仅在图中截断，原始能量值保留。不同样本分别定标，不能直接按颜色深浅横向排名。
- 第 0 轮和生成轮次可能有不同帧率，部分原视频有黑边。光流还受镜头、时长、人物大小影响；它用于观察运动区域，不能当作动作语义保留率。

视频正式实验使用角色 2 归档的“帧网格输入”方案：从上一轮视频抽取带时间标记的画面，再交给描述模型。早期原始 MP4 输入失败的尝试不混入本次指标。

跨组比较只使用共同的 8 个样本，避免把组 1 的 16 个样本与组 2 的 8 个样本直接当作相同总体。当前结果属于小样本描述性观察，不作显著性或因果结论。

## 重跑与检查

```powershell
# 全部组 1、2 静态结果，并处理组 4
uv run --locked --group vision python -m src.quant_vision.cli --include-video
# 仅重跑视频
uv run --locked --group vision python -m src.quant_vision.cli --video-only
# 重导出 PPT 图
uv run --locked --group vision python -m src.quant_vision.ppt_assets
# 模块验证
uv run --locked --group vision pytest tests/test_quant_vision.py
uvx pre-commit run
```

CSV 按 `(exp_id, sample_id, round)` 去重、覆盖选中样本并保留其他结果。静态记录的光流列留空，视频记录的静态指标留空。来源校验覆盖图片/视频、描述、元数据和配置，变更后面板提示重新导出。

本机已完成的验证：全仓 `pytest -q` 为 **63 项通过**；`pre-commit` 的 Ruff 检查与格式检查均通过。对真实归档另核对了 12 个选择状态（静态海报和其他样本、四个动作的第 0/3 轮），轮次、描述和展示路径一致。全部静态/视频来源哈希与清单一致，160 行索引无重复、已填写数值均有限；原海报 12 行的 SSIM、边缘、巴氏距离和饱和度与入库表逐值相同。面板健康接口返回 HTTP 200。实际页面外观、浏览器视频播放和录屏仍需前台审阅。

## 备用录屏状态

本次尚未生成真实的面板录屏。Windows 录屏工具调用失败，随后电脑工具返回 `no monitor found for window`；不能把图表拼接文件称作面板录屏。

建议本人回到电脑前，打开面板，按 `Win + Shift + R` 用 Windows 截图工具选择浏览器内容区域，录制上述静态与挥手的切换约 30–45 秒。保存到 `outputs/recordings/role4_dashboard_demo.mp4`，播放检查后再交给角色 5。需要更短的课堂片段时只录第 1、2、4 步约 25 秒。

录屏补齐前，可使用审阅 HTML、P11/P12 图片和真实原始视频作为离线备用；目前交接状态应写“录屏待补”，不能写成全部验收完成。
