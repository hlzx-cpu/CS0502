# 系统架构与数据契约

图像基准和短视频管线独立开发。角色 2 的同级图像对照入口也放在 `src/video_pipeline/`，可独立运行。两个管线通过逐轮归档与下游衔接。

```mermaid
flowchart LR
    Images["角色 5 · 原始图集"] --> ImagePipeline["角色 1 · 图像基准与提示词对照"]
    Images --> Contrast["角色 2 · 同级图像模型对照"]
    Videos["角色 2 · 原始动作视频"] --> VideoPipeline["角色 2 · 短视频传递"]
    ImagePipeline --> Runs["交大云盘 Pan · runs/"]
    Contrast --> Runs
    VideoPipeline --> Runs
    Runs --> Attribution["角色 2 · 失真归因"]
    Runs --> Vector["角色 3 · 向量与 OCR"]
    Runs --> Vision["角色 4 · 视觉量化"]
    Attribution --> Vector
    Vector --> App["角色 4 · 交互面板"]
    Vision --> App
    Vector --> Deliverables["角色 3、5 · 报告与 PPT"]
    Vision --> Deliverables
```

## 实验矩阵

| 配置与归档 ID | 角色 | 样本 × 传递轮数 | 控制变量 |
| --- | --- | --- | --- |
| `exp1_baseline` | 1 | 16 × 5 | 详细描述基准 |
| `exp2_short_prompt` | 1 | 8 × 5 | 简短描述 |
| `exp3a_vlm_terra` | 2 | 16 × 5 | 替换图像理解模型 |
| `exp3b_t2i_flux` | 2 | 8 × 5 | 替换图像生成模型 |
| `exp4_video` | 2 | 4 × 3 | 动作短视频时序描述 |

组 3A 与组 1 使用每类图像的 01 至 04 号样本。组 2 和当前的组 3B 配置使用 01 和 02 号样本。组 3A 和 3B 都沿用组 1 的详细提示词，在同编号样本上分别与组 1 对比。配置里的模型标识来自项目方案，联调时用团队实际中转站确认可用标识及视频异步接口。

## 文件交接

- 原始测试图像放在 `assets/images/<category>/<sample_id>.png`，四个类别为 `photo`、`comic`、`poster`、`chart`。原始动作视频放在 `assets/videos/<sample_id>.mp4`，样本名见组 4 配置。
- 归档目录为 `runs/<exp_id>/<sample_id>/round_<两位轮次>/`。第 0 轮存原始媒体和 `metadata.json`，第 1 轮起还应写 UTF-8 的 `description.txt`。读取端应接受第 0 轮没有描述文本。
- 媒体文件名为 `image.png` 或 `video.mp4`。第 1 轮起，理解模型读取上一轮媒体，生成模型根据本轮描述输出新媒体。续跑按媒体可解码、文本与元数据完整判定已完成轮次。
- `metadata.json` 采用角色指南 §3.2 的 14 字段示例。总方案里提到的五字段仅作概览，分别实现与读取时使用以下完整字段。

| 字段 | 约定 |
| --- | --- |
| `exp_id`, `sample_id`, `category`, `modality`, `round` | 实验和样本标识、素材类别、`image` 或 `video`、从 0 起的整数轮次。视频类别为 `action_video` |
| `describer`, `generator`, `prompt_mode`, `system_prompt` | 理解模型、生成模型、配置中的提示词模式和系统提示词。第 0 轮两个模型字段为 JSON `null` |
| `description`, `media_file` | 当轮描述、媒体文件名。第 0 轮描述为 JSON `null` |
| `elapsed_describer_sec`, `elapsed_generator_sec`, `created_at` | 两阶段耗时（秒）和带时区的 ISO 8601 时间戳 |

## 角色 2 交接

在 `src/video_pipeline/` 实现 `prepare_videos.py`、`image_contrast_runner.py`、`video_runner.py`、`attribution_exporter.py`。组 3A、3B 和 4 的 `runs/` 归档通过交大云盘 Pan 交给角色 3 与角色 4。组 1、3A、3B 和 4 的典型失真事件写进 `outputs/tables/error_attribution.csv`，供角色 3 绘图。

CSV 表头为 `exp_id,sample_id,category,round,feature_type,loss_stage,evidence_summary`。`loss_stage` 使用 `describer_omission`、`generator_deviation`、`hallucination_amplification`。角色指南规定至少 40 条具体记录，并列出了 `feature_type` 的合法值和证据判定方法。

GitHub 同步源代码、配置、报告文稿及 Git 已放行的四份交接 CSV。交大云盘同步 `assets/`、`raw_assets/`、`runs/` 和其余生成产出，如图表、交互图数据和演示视频。

团队协作空间入口与目录分布见 [交大云盘与文件交接](../README.md#交大云盘与文件交接)。
