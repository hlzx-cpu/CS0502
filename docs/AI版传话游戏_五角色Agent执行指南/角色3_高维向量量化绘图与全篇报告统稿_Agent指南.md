# 角色三 Agent 执行指南：高维向量与字符量化绘图及全篇报告统稿

## 1. 任务目标与角色边界

你正在协助《计算机科学导论 CS0502》课程项目“AI 版传话游戏”中的**角色三（高维向量与字符量化绘图及全篇报告统稿负责人）**完成本地自动化评估、高表现力统计大图绘制与最终版 PDF 报告统稿。

你的职责边界如下：
1. 独立编写 `src/quant_vector/` 本地评估与科研绘图模块（不需要调用付费云端接口，全部基于开源模型在本地 CPU 或 GPU 上运行）。
2. 在交大云盘 `runs/` 真实实验数据到位前，先使用真实合成图像与文本编写端到端测试验证全流程可运行；真实数据同步后一键批量产出 `outputs/tables/vector_metrics.csv`、`outputs/tables/video_vector_metrics.csv` 以及**四组核心高表现力统计可视化大图**。
3. 独立撰写技术报告**第 3.2 节（高维向量与字符定量分析）、第 4 章（结论、局限性与课程知识联系）、第 6 章（规范参考文献）**，并在汇总全组五人章节后统一润色行文、消除生硬套话、编译导出最终提交版 **PDF 项目报告**。
4. 编写角色三的 **2.0 分钟上台汇报讲稿**与答辩问答要点。

---

## 2. 编码与文档写作强制规范

- **工程规范**：使用 Python 3.12 与 `uv` 管理独立虚拟环境；直接在顶部 `import` 所需库，禁止使用 `try-except` 包裹 `import`；禁止在 Python 文件顶部写 docstring 或 shebang；注释使用中文，标识符保留英文；遇到损坏文件或缺失字段直接抛出异常（fast-fail），禁止使用伪造随机数冒充评估结果。
- **文档与报告统稿规范（重点把关）**：
  1. 用直接、平实、自然的中文陈述实验事实、数据变化幅度与判断依据，消灭空洞口号、排比堆砌、机械分段与营销腔。
  2. 全篇禁止出现否定对比句式，直接正面说明实验方法与结论；禁止出现开篇总起句与结尾重复总结段。
  3. 用词全部采用两个字及以上的完整现代汉语词汇（例如统一写“文本生成图像”“原始图片”“调用接口”），禁止使用自造缩略简称与互联网行业黑话。
  4. 任何示意图使用 Mermaid 绘制，数据呈现使用表格或高清统计图，严禁在报告或文档中使用字符画（ASCII Art）。

---

## 3. 输入输出数据契约

### 3.1 读取的输入目录（来自交大云盘同步的 `runs/` 及角色二提交的归因表）

- 图像实验组（每样本含 `round_00` 至 `round_05`，内含 `image.png`、`description.txt`、`metadata.json`）：
  - `runs/exp1_baseline/`（16 个样本，四类各 4 张）
  - `runs/exp2_short_prompt/`（8 个样本，简短提示词对照）
  - `runs/exp3a_vlm_terra/`（8 个样本，理解模型替换为 `gpt-6.1-terra`）
  - `runs/exp3b_t2i_flux/`（8 个样本，生成模型替换为 `flux-2-pro`）
- 短视频实验组（每样本含 `round_00` 至 `round_03`，内含 `video.mp4`、`description.txt`、`metadata.json`）：
  - `runs/exp4_video/`（4 个动作视频样本）
- 失真归因统计表（角色二生成）：`outputs/tables/error_attribution.csv`
- 视觉指标表（角色四生成，可选关联；本模块内置轻量全局 SSIM 与 HSV 相关度计算，确保单人独立运行也不受阻塞）：`outputs/tables/vision_metrics.csv`

### 3.2 必须导出的指标表格契约

1. `outputs/tables/vector_metrics.csv`（涵盖全部图像实验组的全部轮次 `round=0..5`）：
   精确列名为：
   `exp_id,sample_id,category,round,describer,generator,prompt_mode,clip_sim_to_r0,clip_sim_to_prev,step_describe_sim,step_generate_sim,bge_text_sim_to_r1,ocr_char_recall_to_r0,ssim_global_to_r0,hsv_corr_to_r0,umap_x,umap_y`
   - `clip_sim_to_r0`：使用 `OFA-Sys/chinese-clip-vit-base-patch16` 提取 L2 归一化图像特征向量 $v(I_t)$，计算 $v(I_0) \cdot v(I_t)$（第 0 轮记为 `1.0`）。
   - `clip_sim_to_prev`：计算相邻轮次 $v(I_{t-1}) \cdot v(I_t)$（第 0 轮记为 `NaN`）。
   - `step_describe_sim`：利用 `Chinese-CLIP` 跨模态共享空间，计算上一轮图像向量与当轮描述文本向量余弦内积 $v(I_{t-1}) \cdot v_{\text{text}}(T_t)$，衡量“图像转文字”单步跨模态匹配度。
   - `step_generate_sim`：计算当轮描述文本向量与当轮生成图像向量余弦内积 $v_{\text{text}}(T_t) \cdot v(I_t)$，衡量“文字生图像”单步跨模态匹配度。
   - `bge_text_sim_to_r1`：使用 `BAAI/bge-small-zh-v1.5` 提取描述文本特征 $e(T_t)$，计算相对第 1 轮描述 $e(T_1) \cdot e(T_t)$（第 0 轮无文本记为 `NaN`，第 1 轮记为 `1.0`）。
   - `ocr_char_recall_to_r0`：使用 `rapidocr-onnxruntime` 识别 $I_0$ 与 $I_t$ 中的可见字符（去除空白符后按字符多重集统计交集大小除以 $I_0$ 字符总数）；如果 $I_0$ 未检出任何字符则记为 `NaN`。
   - `ssim_global_to_r0` 与 `hsv_corr_to_r0`：将图片统一缩放到 `512x512` 计算灰度全局 SSIM 与归一化 HSV 直方图相关系数（裁剪到 `[0, 1]` 区间），供五维雷达图直接使用。
   - `umap_x, umap_y`：在 `exp1_baseline`（或全量图像集）全部 `round_00..05` 的 512 维 `Chinese-CLIP` 图像向量上运行 `umap.UMAP(n_neighbors=15, min_dist=0.15, metric="cosine", random_state=42)` 得到的二维投影坐标。
2. `outputs/tables/video_vector_metrics.csv`：
   对 `exp4_video` 每段 `video.mp4` 均匀抽取 8 帧图像，计算 8 帧的 `Chinese-CLIP` 特征均值向量代表该视频，输出跨轮视觉保真度 `clip_video_sim_to_r0`、帧间相邻一致性 `temporal_frame_consistency` 与文本相似度 `bge_text_sim_to_r1`。
3. `outputs/figures/umap_trajectories_plotly.json`：导出 Plotly 交互式二维漂移轨迹数据供角色四的 `Streamlit` 面板直接加载展示。

---

## 4. 四组高表现力可视化大图设计规范（300 DPI PNG + 矢量 PDF）

编写 `src/quant_vector/plotter.py`，统一配置中文字体（Windows 自动绑定 `Microsoft YaHei` 或 `SimHei`，设置 `axes.unicode_minus = False`）与高对比学术配色（推荐 `photo` 深海蓝 `#0072B2`、`comic` 珊瑚橙 `#E69F00`、`poster` 祖母绿 `#009E73`、`chart` 胭脂红 `#D55E00`），输出以下四组核心图表至 `outputs/figures/`：

1. **`fig1_umap_trajectories.png`（二维语义流形漂移有向轨迹图）**：
   - 主画布绘制 `exp1_baseline` 全部 16 条样本从第 0 轮至第 5 轮的二维投影轨迹：第 0 轮起点用带黑边的大号五角星标注，第 5 轮终点用实心圆点标注，中间各轮用颜色由浅入深的有向平滑箭头（`FancyArrowPatch`）依次连接，并在外围叠加第 5 轮终点的核密度等高线（KDE Contour），直观呈现四类图像的跳跃步幅差异以及生成模型的风格收敛区域。
2. **`fig2_dual_step_loss_waterfall.png`（理解与生成双环节跨模态匹配及三类失真归因组合图）**：
   - 左子图：按四个图像类别并列绘制“单步理解匹配度 `step_describe_sim`”与“单步生成匹配度 `step_generate_sim`”的箱线加散点分布（Raincloud / Box-Strip Plot），直观对比两个转换环节各自的匹配损耗。
   - 右子图：读取 `error_attribution.csv`（若未就位则支持跳过或单独运行），绘制四个类别下“理解端遗漏 / 生成端偏离 / 幻觉放大”三类失真机制的百分比堆叠柱状图。
3. **`fig3_decay_curves_shaded.png`（2×2 四维对照衰减曲线面板，带均值实线与 $\pm 1\text{ SD}$ 半透明阴影带）**：
   - 子图 A：实验组一四类图像（照片、漫画、海报、图表）从第 0 轮至第 5 轮的 `clip_sim_to_r0` 衰减曲线对比。
   - 子图 B：同一批 8 张代表图片在“详细结构化描述（实验组一）”与“30 字简短描述（实验组二）”下的 `clip_sim_to_r0` 与 `bge_text_sim_to_r1` 衰减对比。
   - 子图 C：理解端同级对照——`Claude Sonnet 5.5`（实验组一对应 8 图）对比 `GPT-6.1 Terra`（实验组 3A）的视觉保真度与字符保留率曲线。
   - 子图 D：生成端同级对照——`GPT-Image-2.6 Sunburst`（实验组一对应 8 图）对比 `FLUX.2 Pro`（实验组 3B）的视觉保真度与字符保留率曲线。
4. **`fig4_five_axis_radar.png`（1×4 四类图像多层半透明五维特征保留雷达图）**：
   - 四个极坐标雷达子图分别对应照片、漫画、宣传海报、统计图表（照片与漫画若无文字则展示四维或将无文字维标注说明，海报与图表完整展示五维：高层语义 CLIP、文本一致度 BGE、空间结构 SSIM、色彩相关度 HSV、文字保留率 OCR）。
   - 每个雷达图内叠加第 1 轮（深色实线填充透明度 0.25）、第 3 轮（虚线填充透明度 0.15）、第 5 轮（点划线填充透明度 0.10）三层多边形，一眼呈现哪些维度坚挺、哪些维度在前两轮迅速向圆心塌陷。

---

## 5. 全篇 PDF 技术报告结构与统稿方案

在 `docs/report/` 下建立完整报告工程，严格对照课程指南 Section 2.1 的章节要求组装并编写编译脚本（推荐使用 `Typst` 或 `Pandoc + WeasyPrint / XeLaTeX` 一键输出排版精美的中文学术风格 `AI版传话游戏_项目报告.pdf`）：

| 报告章节 | 稿件来源 | 统稿主笔要求 |
| --- | --- | --- |
| 第 1 章 项目背景与目标 | 角色五提交初稿 | 核对问题定义与四项研究目标表述清晰精炼。 |
| 第 2 章 设计与实现 | 角色一（2.1–2.2）+ 角色二（2.3） | 统一术语与模型标识，插入整体系统架构图与实验控制变量总表。 |
| 第 3 章 成果展示与分析（核心，占分 40%） | 角色二（3.1 案例归因）+ **角色三自撰（3.2 向量与字符量化分析）** + 角色四（3.3 空间色彩光流与交互系统） | 图文紧密咬合，每张可视化大图配具体数值解读与原因剖析，突出小组实际完成的量化验证工作。 |
| 第 4 章 总结与课程联系 | **角色三自撰** | 总结核心实验规律、方法局限性（如 `Chinese-CLIP` 对微小数值错位的敏感度边界），明确阐述与 CS0502 生成式人工智能、多模态表征、向量空间余弦相似度及有损信道编码知识的对应关系。 |
| 第 5 章 团队分工与个人收获 | 角色五汇总初稿 | 核查五人贡献表与各自收获完整具体。 |
| 第 6 章 参考资料 | **角色三自撰** | 不少于 5 条规范格式参考文献（涵盖 CLIP 原始论文、UMAP 论文、SSIM 论文及多模态大模型技术报告，网络资料注明链接与访问日期）。 |
| 附录（可选证据附件） | 自动脚本摘录 | 附上典型样本第 0 至第 5 轮完整提示词与中间描述文本对照表、关键配置片段。 |

同步编写 `docs/slides_role3_notes.md`，包含角色三负责的 3 页核心量化结果幻灯片排版草图及 **2.0 分钟逐字汇报讲稿**。

---

## 6. 完成标准与自检清单

1. 安装依赖（`torch` CPU 版、`transformers` 或 `cn_clip`、`sentence-transformers`、`rapidocr-onnxruntime`、`umap-learn`、`scikit-image`、`opencv-python`、`matplotlib`、`seaborn`、`plotly`、`pandas`）。
2. 编写并运行 `tests/test_quant_vector.py`：用 `Pillow` 动态绘制包含几何图形与中英文标题的小型测试图像集并构建真实目录结构，真实调用 `Chinese-CLIP`、`BGE`、`RapidOCR`、`UMAP` 生成测试版 CSV 与全部 4 张 PNG 图表，验证无乱码方块字、无坐标轴遮挡、无 NaN 崩溃。
3. 交大云盘全量 `runs/` 数据就位后，一键运行 `uv run python -m src.quant_vector.cli --runs-dir runs --output-dir outputs` 产出正式图表与表格，并完成最终版 PDF 报告编译检查。
