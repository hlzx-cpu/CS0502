# 角色四 Agent 执行指南：计算机视觉像素量化与交互式可视化面板

## 1. 任务目标与角色边界

你正在协助《计算机科学导论 CS0502》课程项目“AI 版传话游戏”中的**角色四（计算机视觉像素量化与交互式可视化面板负责人）**完成像素级视觉评估脚本开发、四组高冲击力视觉量化图像批量渲染以及 `Streamlit` 交互演示系统搭建。

你的职责边界如下：
1. 独立实现 `src/quant_vision/` 模块（纯本地计算机视觉与机器学习计算，不需要调用任何付费云端接口，普通笔记本电脑 CPU 即可高速运行）。
2. 读取交大云盘同步回来的 `runs/` 目录，批量产出像素级量化指标表 `outputs/tables/vision_metrics.csv` 以及四组强视觉表现力分析图：**SSIM 逐像素局部失真伪彩色热力图**、**首末轮 Canny 双色边缘轮廓叠合图**、**K-Means 五色比例调色盘逐轮演变条形码**、**短视频关键帧胶片条与 Farneback 稠密光流运动热力图**。
3. 基于 `Streamlit` 与 `Plotly` 搭建 `src/app/dashboard.py` 交互式可视化浏览与课堂现场竞猜演示面板。
4. 编写自包含端到端测试（动态生成合成图像与合成运动短视频验证全套算法），并撰写技术报告**第 3.3 节**及 **1.5 分钟上台汇报与现场演示讲稿**。

---

## 2. 编码与文档写作强制规范

- 使用 Python 3.12 与 `uv` 管理独立虚拟环境；直接在文件顶部 `import` 所需库，禁止使用 `try-except` 包裹 `import`。
- 禁止在任何 Python 文件最前面添加模块级 docstring，禁止添加 shebang；代码注释使用中文，技术术语与标识符保留英文。
- 遵循快速失败（fast-fail）原则：输入图像或视频路径不存在、图像解码失败或视频帧数为零时立即抛出明确异常终止，禁止使用伪造数值或空白占位图掩盖错误。
- 撰写报告章节与讲稿时使用自然平实的现代汉语双字及以上完整词汇（写“原始图片”“文本生成图像”，不写“原图”“文生图”），禁止使用否定对比句式，禁止使用空洞套话、字符画（ASCII Art）与结尾重复总结。

---

## 3. 全组统一数据契约

### 3.1 读取的输入目录（来自交大云盘同步的 `runs/` 及角色三导出的文件）

- 图像实验组：`runs/exp1_baseline/`（16 样本）、`runs/exp2_short_prompt/`（8 样本）、`runs/exp3a_vlm_terra/`（8 样本）、`runs/exp3b_t2i_flux/`（8 样本）；每样本含 `round_00` 至 `round_05`，内含 `image.png`、`description.txt`、`metadata.json`。
- 短视频实验组：`runs/exp4_video/`（4 样本）；每样本含 `round_00` 至 `round_03`，内含 `video.mp4`、`description.txt`、`metadata.json`。
- 角色三导出的向量数据（供交互面板联动展示；面板需支持当该文件尚未同步时先独立展示计算机视觉与图文视频对比标签页）：`outputs/tables/vector_metrics.csv` 与 `outputs/figures/umap_trajectories_plotly.json`。

### 3.2 必须导出的指标表格与图像目录契约

1. `outputs/tables/vision_metrics.csv`（精确列名如下）：
   `exp_id,sample_id,category,modality,round,ssim_to_r0,ssim_to_prev,edge_iou_to_r0,hsv_corr_to_r0,hsv_bhattacharyya_to_r0,mean_saturation,palette_hex_json,optical_flow_energy`
2. 四组视觉量化输出图像目录：
   - `outputs/vision/ssim_heatmap/<exp_id>/<sample_id>_round_<rr>.png`
   - `outputs/vision/edge_overlay/<exp_id>/<sample_id>_round_<rr>.png`
   - `outputs/vision/palette_strip/<exp_id>/<sample_id>_palette_barcode.png`
   - `outputs/vision/video_flow/<sample_id>_strip_and_flow.png`

---

## 4. 需要创建的文件与算法实现细节

| 文件路径 | 具体实现职责 |
| --- | --- |
| `src/quant_vision/__init__.py` | 包初始化文件。 |
| `src/quant_vision/spatial_diff.py` | 实现局部结构相似度矩阵热力叠合图与 Canny 双色边缘轮廓叠合图及指标计算。 |
| `src/quant_vision/color_palette.py` | 实现像素 `K-Means` 五大主题色提取、HSV 直方图相关性/巴氏距离计算及逐轮调色盘条形码长图渲染。 |
| `src/quant_vision/video_optical_flow.py` | 实现短视频均匀关键帧胶片条抽取与 Farneback 稠密光流累积运动能量热力图渲染。 |
| `src/quant_vision/cli.py` | 批量执行入口：`uv run python -m src.quant_vision.cli --runs-dir runs --output-dir outputs`。 |
| `src/app/dashboard.py` | `Streamlit` + `Plotly` 四标签页交互式可视化演示面板：`uv run streamlit run src/app/dashboard.py`。 |
| `tests/test_quant_vision.py` | 动态生成包含图形移动与色彩变化的测试图像序列及一段 2 秒运动圆球 MP4 视频，真实运行全部四个视觉模块验证输出图像尺寸与 CSV 指标合法。 |

### 4.1 四类视觉量化图像的精确算法与渲染规范

1. **逐像素空间失真伪彩色热力图（`spatial_diff.py`）**：
   - 将 `round_00/image.png` 与第 $t$ 轮 `image.png` 统一双线性缩放到 `512x512` 并转为灰度图 `gray0`、`gray_t`。
   - 调用 `skimage.metrics.structural_similarity(gray0, gray_t, full=True, data_range=255)` 得到全局标量 `ssim_to_r0` 与逐像素矩阵 $S(x,y)$。
   - 计算局部失真度 $D(x,y) = \text{clip}(1.0 - S(x,y), 0.0, 1.0)$，经 `cv2.GaussianBlur(D, (15, 15), 3.0)` 平滑后映射至 `cv2.COLORMAP_INFERNO`，以 `0.55` 透明度叠加在明度调暗的 `gray_t` 三通道底图上。
   - 输出横向三联对比图 `[Round 0 原始图片 | Round t 生成图像 | 局部结构失真热力叠合图 + 右侧数值色标尺]`（300 DPI，中文标题注明样本编号、轮次与 `SSIM` 得分）。
2. **首末轮双色边缘轮廓叠合图（`spatial_diff.py`）**：
   - 基于 `gray0` 与 `gray_t` 的像素中位数自适应计算阈值提取 `cv2.Canny` 边缘二值图，并使用 `3x3` 椭圆核膨胀 1 次以增强视觉可读性。
   - 计算膨胀边缘的交集像素数除以并集像素数得到 `edge_iou_to_r0`。
   - 在深炭灰背景（`#181A1F`）上将仅属于 `round_00` 的轮廓染为亮青色（`#00E5FF`）、仅属于第 $t$ 轮的轮廓染为品红色（`#FF2A85`）、两者重合轮廓染为纯白色（`#FFFFFF`），直观呈现构图轮廓的平移、缩放与形变。
3. **逐轮五色比例调色盘条形码（`color_palette.py`）**：
   - 将图片缩放到 `256x256` 展平为 RGB 像素矩阵，运行 `sklearn.cluster.KMeans(n_clusters=5, n_init=5, random_state=42)`，统计各聚类簇像素占比并按占比降序排列（为使跨轮色带视觉连贯，也可在降序基础上附注主色十六进制编码 `palette_hex_json`）。
   - 计算转换到 HSV 空间后的三维直方图（Bins 为 `18x8x8`）归一化相关系数 `hsv_corr_to_r0`、巴氏距离 `hsv_bhattacharyya_to_r0` 以及 S 通道均值 `mean_saturation`（范围 `[0, 1]`）。
   - 为每个样本生成一张 6 列横向演进图：第 $0$ 至第 $5$ 列上方展示对应轮次方形缩略图，正下方紧贴绘制高度为缩略图 22% 的**五色比例色卡条（按各簇真实面积占比横向切分无边框色块）**，最底部横跨全图绘制一条平均饱和度随轮次变化的紧凑折线。
4. **短视频关键帧胶片条与 Farneback 稠密光流运动热力图（`video_optical_flow.py`）**：
   - 对 `round_00` 至 `round_03` 的每段 `video.mp4`：读取全部帧（统一缩放宽边至 `480px`），按等间隔索引抽取 6 帧横向拼接成带时间戳边框的时序胶片条。
   - 对相邻灰度帧依次调用 `cv2.calcOpticalFlowFarneback(prev, curr, None, 0.5, 3, 15, 3, 5, 1.2, 0)`，计算每帧像素位移模长 $\sqrt{u_x^2 + u_y^2}$ 并对全视频帧求和得到累积运动能量矩阵 $M(x,y)$（其全图均值记入 `optical_flow_energy`）。
   - 将每段视频的 $M(x,y)$ 按 `Round 0..3` 统一 99% 分位数上限归一化后映射为 `cv2.COLORMAP_TURBO`，叠加在首帧灰度图上，拼接在 6 帧胶片条最右侧；将 `Round 0` 至 `Round 3` 四行纵向拼合为一张完整大图 `outputs/vision/video_flow/<sample_id>_strip_and_flow.png`。

### 4.2 `Streamlit` + `Plotly` 交互式可视化面板规范（`src/app/dashboard.py`）

设计四个清晰的顶部标签页，页面设置为宽屏模式 `st.set_page_config(layout="wide")`：
- **标签页一（图文逐轮演变与像素透视）**：侧边栏选择实验组与样本编号，主区横向展示 `Round 0..5` 图像与下方调色盘条形码，提供轮次滑块实时切换查看对应的 `SSIM 失真热力图`、`Canny 双色轮廓叠合图` 以及相邻轮次描述文本对照。
- **标签页二（高维语义漂移交互轨迹）**：如果检测到 `outputs/tables/vector_metrics.csv`，使用 `Plotly` 绘制可缩放、可悬停显示轮次与描述摘要的 UMAP 二维漂移轨迹图，点击或选择样本即可查看该轨迹对应的 6 轮图像。
- **标签页三（动作短视频与稠密光流对比）**：选择四个动作样本之一，并排播放 `Round 0` 原始视频与 `Round 1..3` 生成视频，下方直接展示高清关键帧胶片条与稠密光流运动能量对比图。
- **标签页四（课堂现场“推测原始图片”互动模式）**：选择预设竞猜样本后，初始状态仅大图展示 `Round 5` 末端生成图与四个备选原始图片编号；点击“揭晓完整传递链条”按钮后展开 `Round 0 → Round 5` 全部中间图片与描述文本，供课堂现场互动使用。

---

## 5. 技术报告与汇报文稿交付要求

生成以下两份平实具体的 Markdown 文档：
1. `docs/report_sec3_3.md`（对应报告第 3.3 节）：
   - 详细介绍局部结构失真矩阵、双色边缘叠合、五色聚类调色盘条形码与短视频 Farneback 稠密光流能量场的计算原理，结合实验产出的典型热力图与色卡图解读空间构图畸变规律、饱和度漂移规律及视频动作空间扩散现象，并简要介绍 `Streamlit` 交互演示系统的功能结构。
2. `docs/slides_role4_notes.md`：
   - 规划角色四负责的 2 页高视觉冲击力 PPT 排版要点、现场 30 秒交互面板演示操作步骤以及合计 **1.5 分钟逐字汇报讲稿**与答辩问答备询。

---

## 6. 完成标准与自检清单

1. 运行 `uv run pytest tests/test_quant_vision.py`，确认合成图像与合成运动视频完整跑通全部四类视觉图渲染及 `vision_metrics.csv` 导出。
2. 启动 `uv run streamlit run src/app/dashboard.py --server.headless true` 验证无语法或导入报错。
3. 交大云盘 `runs/` 数据同步后一键批量生成全套 `outputs/vision/` 高清图与 `vision_metrics.csv`，并录制一段 60 秒左右的面板操作备用演示视频存入交大云盘。
