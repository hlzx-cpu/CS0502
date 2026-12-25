# 角色 4 → 角色 5：P11–P12 配图、讲稿与演示

本轮视觉指标包含四组静态实验和四个动作。配图、指标与展示页的路径见 [启动与交接](role4_release.md)。

## 按现有排练表安排的 90 秒

| 页码 | 时间 | 材料和操作 |
| --- | --- | --- |
| P11 | 45 秒 | 展示海报静态对照，用第 5 轮热力图说明一处结构变化，再用色卡复核颜色变化。 |
| P12 | 45 秒 | 10 秒说明挥手关键帧和光流；25 秒打开面板切静态与视频；10 秒回到放映并交棒。 |

## 可直接排入 PPT 的图

路径均从仓库根目录开始；图片为 300 DPI PNG。

- `outputs/figures/role4_ppt/P11_static_overview.png`：同一海报原图、详细描述第 5 轮、简短描述第 5 轮，及两组六轮色卡。
- `outputs/vision/ssim_heatmap/exp1_baseline/poster_01_round_05.png`：详细描述海报热力图；另一组路径将 `exp1_baseline` 换为 `exp2_short_prompt`。
- `outputs/vision/edge_overlay/exp1_baseline/poster_01_round_05.png`：海报双色轮廓。
- `outputs/vision/palette_strip/<exp_id>/poster_01_palette_barcode.png`：六轮色卡和饱和度曲线。
- `outputs/figures/role4_ppt/P12_video_overview.png`：挥手四轮关键帧和累积光流图。
- `outputs/vision/video_flow/action_02_drink_strip_and_flow.png`、`action_03_point_strip_and_flow.png`、`action_04_heart_strip_and_flow.png`：其余三段动作备用图。

另附 `outputs/figures/role4_ppt/static_paired_ssim.png`，展示共同 15 个样本的逐轮平均 SSIM 与第 5 轮分布。P12 可选第 0、3 轮放大，完整四轮图用于问答。

## 启动命令

```powershell
uv sync --locked --group vision
uv run --locked --group vision streamlit run src/app/dashboard.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

浏览器：<http://127.0.0.1:8501>。本机已安装依赖时可双击 `大作业/启动角色4面板.cmd`。演示只读取本地归档，不需要在线模型调用。

## P12 现场入口与 25 秒路线

在准备好 `runs/` 和 `outputs/` 的教室电脑上打开 `outputs/role4_exhibition/P12_现场演示.html`，默认进入「动作视频」中的挥手样本，对照第 0、3 轮。若现场先讲静态对照，可从「图像实验」开始。

| 时间 | 屏幕内容 |
| --- | --- |
| 0–8 秒 | 组 1 海报 01 从第 0 轮切到第 5 轮，观察副标题位置。 |
| 8–12 秒 | 保持第 5 轮，切到组 2 的同一海报。 |
| 12–18 秒 | 打开动作视频，从头并排播放挥手的第 0、3 轮。 |
| 18–25 秒 | 展示四轮关键帧和累积光流，指出手臂附近的运动区域。 |

## 讲稿草案

P11：

“我负责观察画面的结构和颜色。以这张海报为例，详细描述组第五轮还保留标题、时间和地点，但副标题换了位置，地球的形状也变了。热力图亮的地方表示对应位置差别较大；色带的宽度表示主要颜色的占比。简短描述组则已经变成地月探测画面。此外我们用同一批十五张图比较四个实验组。图上的点对应样本，横线表示均值。每组都有不同程度的波动，解释分数时可以回到对应画面。”

P12：

“视频里，我们抽出关键帧，并用光流标出运动集中的区域。挥手仍主要发生在手臂附近，人物和背景却发生了变化。光流也受镜头、帧率和人物大小影响，不能直接当作动作保留率。现在在面板里切换轮次，回看当时的图片、视频和描述。”〔按路线演示〕“结构和颜色的观察就是这些，下面请下一位总结。”

讲稿不必逐字念，排练时按实际用时删减。

## 指标与口径

- 全量表 `outputs/tables/vision_metrics.csv`：394 行，组 1、2、3A、3B 分别为 96、90、96、96 行，组 4 为 16 行。
- 配对表 `outputs/tables/role4_paired_summary.csv`：四组共有 15 个样本，按第 0 轮图片哈希配对。组 2 的 `chart_04` 缺第 2–5 轮。
- 海报第 5 轮 SSIM 为 0.4394 / 0.0518，平均饱和度为 0.2500 / 0.4367。
- 热力图固定 0–1 色标；青/品红/白分别表示原轮廓/当前轮廓/重合。
- 四轮视频光流同一样本共用色标，跨样本分别定标；表中光流是累积位移模长的全图均值。
- 三维 HSV 直方图相关系数已修正 OpenCV 的异常计算，使用本次最新 CSV。
- 视频描述正式输入为带时间标记的帧网格，不能讲成模型直接读取完整 MP4。

## 备用演示

备用视频位于 `outputs/recordings/role4_dashboard_demo.mp4`，时长 25 秒，采用 1920×1080 的 H.264 MP4，现场可配合讲解播放。角色 5 在原有生成命令中加上 `--demo-video outputs/recordings/role4_dashboard_demo.mp4`。FFmpeg 需在 PATH 中，生成器会取首帧作封面并把视频嵌入 P12。

完整离线入口为 `outputs/role4_exhibition/开始审阅.html`。语义页可查看 64 条轨迹，其中组 2 的统计图 04 显示第 0、1 轮及缺轮提示。
