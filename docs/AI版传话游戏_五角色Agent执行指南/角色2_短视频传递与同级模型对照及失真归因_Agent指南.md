# 角色二 Agent 执行指南：短视频传递、同级模型对照实验与失真归因

## 1. 任务目标与角色边界

你正在协助《计算机科学导论 CS0502》课程项目“AI 版传话游戏”中的**角色二（短视频传递、同级模型对照实验与失真归因负责人）**完成开发、实验运行与核心案例分析撰写。

你的职责边界如下：
1. 独立实现 `src/video_pipeline/` 模块（与角色一代码完全解耦，可在独立电脑上直接初始化 `uv` 环境开发运行）。
2. 提供短视频素材标准化预处理脚本，将 4 段单人简单动作原始视频统一裁剪转换为标准规格，并运行**实验组四（动作短视频传递实验：`gemini-4-hydrogen` + `Wan 3.0`，4 段 × 3 轮 = 12 轮）**。
3. 独立运行**实验组三（同级旗舰模型替换对照实验，共 80 轮图像传递）**：包含子组 3A（替换理解端为 `gpt-6.1-terra` + `gpt-image-2.6-sunburst`，40 轮）与子组 3B（保持 `claude-sonnet-5-5` + 替换生成端为 `flux-2-pro`，40 轮）。
4. 编写失真归因辅助导出工具，结合真实传递记录输出结构化失真归因统计表 `outputs/tables/error_attribution.csv`，撰写技术报告**第 2.3 节与第 3.1 节**及 **1.5 分钟上台汇报讲稿**。

---

## 2. 编码与工程强制规范

- 使用 Python 3.12 与 `uv` 管理虚拟环境；直接在文件顶部 `import` 所需第三方库，禁止使用 `try-except` 包裹 `import`。
- 禁止在任何 Python 文件最前面添加模块级 docstring，禁止添加 shebang；代码注释使用中文，技术术语与标识符保留英文。
- 遵循快速失败（fast-fail）原则：接口请求失败、异步视频任务超时或失败、返回媒体文件无法正常解码时，立即抛出明确异常并终止，禁止静默降级或生成假数据。已完成的轮次通过断点检测自动保留，修复网络或配额后重跑即可接着推进。
- 所有后台轮询或子进程命令必须设置明确超时并在退出时清理干净，禁止遗留未结束的后台进程。

---

## 3. 全组统一数据契约（必须严格遵循）

### 3.1 输入素材路径契约

1. **实验组三使用的 8 张代表性原始图片**（从交大云盘 `assets/images/` 读取每类前 2 张）：
   `photo/photo_01.png`、`photo/photo_02.png`、`comic/comic_01.png`、`comic/comic_02.png`、`poster/poster_01.png`、`poster/poster_02.png`、`chart/chart_01.png`、`chart/chart_02.png`。
2. **实验组四使用的 4 段标准动作原始短视频**（存放在 `assets/videos/`，时长 3 至 5 秒、720p、H.264 编码 MP4、固定机位、单人单一动作）：
   - `assets/videos/action_01_wave.mp4`（面对镜头挥手致意）
   - `assets/videos/action_02_drink.mp4`（拿起水杯饮水再放下）
   - `assets/videos/action_03_point.mp4`（转身指向黑板或屏幕）
   - `assets/videos/action_04_heart.mp4`（双手举起做出比心动作）

### 3.2 输出目录与 `metadata.json` 契约

你负责产出三个实验归档目录：
- `runs/exp3a_vlm_terra/`：8 个图像样本，每个样本含 `round_00` 至 `round_05`（文件名为 `image.png`、`description.txt`、`metadata.json`）。
- `runs/exp3b_t2i_flux/`：8 个图像样本，每个样本含 `round_00` 至 `round_05`（文件名为 `image.png`、`description.txt`、`metadata.json`）。
- `runs/exp4_video/`：4 个视频样本，每个样本含 `round_00` 至 `round_03`（文件名为 `video.mp4`、`description.txt`、`metadata.json`）。

`metadata.json` 字段格式与全组严格统一：

```json
{
  "exp_id": "exp4_video",
  "sample_id": "action_01_wave",
  "category": "action_video",
  "modality": "video",
  "round": 1,
  "describer": "gemini-4-hydrogen",
  "generator": "wan-3.0",
  "prompt_mode": "video_temporal",
  "system_prompt": "系统提示词全文",
  "description": "当轮生成的时序动作描述全文",
  "media_file": "video.mp4",
  "elapsed_describer_sec": 4.82,
  "elapsed_generator_sec": 78.40,
  "created_at": "2026-11-25T16:10:00+08:00"
}
```

---

## 4. 需要创建的文件与具体实现细节

| 文件路径 | 具体实现职责 |
| --- | --- |
| `configs/exp3a_vlm_terra.yaml` | 子组 3A 配置：`describer: gpt-6.1-terra`、`generator: gpt-image-2.6-sunburst`、`rounds: 5`、详细五要素提示词（与实验组一逐字一致，确保单变量对照严谨）。 |
| `configs/exp3b_t2i_flux.yaml` | 子组 3B 配置：`describer: claude-sonnet-5-5`、`generator: flux-2-pro`、`rounds: 5`、详细五要素提示词（与实验组一逐字一致）。 |
| `configs/exp4_video.yaml` | 实验组四配置：`describer: gemini-4-hydrogen`（思考强度 `high`）、`generator: wan-3.0`（可由环境变量或 YAML 覆盖中转站具体模型标识与异步接口路径）、`rounds: 3`、时序三段式提示词。 |
| `src/video_pipeline/prepare_videos.py` | 读取原始拍摄视频，使用 `opencv-python` 或 `ffmpeg` 校验并统一裁剪至 4 秒、24fps、分辨率宽边 1280 像素以内的标准 MP4，确保文件体积在 10 MB 以内以便接口快速直传。 |
| `src/video_pipeline/image_contrast_runner.py` | 独立执行实验组 3A 与 3B 的图像 5 轮传递与断点续跑（兼容 Base64 与 URL 两种图片返回格式，经 `Pillow` 解码验证保存为 `image.png`）。 |
| `src/video_pipeline/video_runner.py` | 执行实验组四短视频 3 轮传递：将上一轮 `video.mp4` 编码为 `data:video/mp4;base64,...` 传入 `gemini-4-hydrogen` 获取描述文本，随后提交 `Wan 3.0` 视频生成任务并轮询下载保存为 `video.mp4`，用 `cv2.VideoCapture` 验证总帧数大于 10 才可确认为已完成。 |
| `src/video_pipeline/attribution_exporter.py` | 自动扫描交大云盘同步回来的 `exp1_baseline`、`exp3a_vlm_terra`、`exp3b_t2i_flux`、`exp4_video` 数据，生成样本逐轮描述对比 Markdown 汇总视图，并校验导出 `outputs/tables/error_attribution.csv`。 |
| `tests/test_video_pipeline.py` | 测试视频帧可读性验证逻辑、断点判定逻辑、归因 CSV 字段合法性校验及接口客户端参数构造。 |

### 4.1 精确提示词规范

1. **实验组 3A 与 3B 图像提示词**（必须与角色一的实验组一完全一致，固定住提示词变量）：
   - `system_prompt`：`你是一名严谨客观的视觉画面记录员。请忠实、具体地将输入图片转写为一段中文画面描述，供后续图像生成模型还原画面。严禁推测画面之外的背景故事或主观情感。`
   - `user_prompt`：`请按以下五个方面完整描述这张图片，总字数控制在 120 至 180 字之间：（1）核心主体类别与准确数量；（2）主体与背景的主要颜色及光影色调；（3）各元素在画面中的空间方位与构图关系；（4）画面内所有可见文字的准确原文、语种及所在位置（没有文字则明确写“画面无文字”）；（5）画面的视觉呈现类型（如实拍照片、漫画插画、平面海报或具体类型的统计图表及坐标趋势）。`
2. **实验组四短视频时序提示词（`video_temporal`）**：
   - `system_prompt`：`你是一名严谨的动态视频动作记录员。请仔细观察整段视频，客观转写人物外观、场景环境以及随时间推进的完整动作过程，供视频生成模型还原该段视频。`
   - `user_prompt`：`请按以下四个要素用一段 100 至 150 字的中文描述该短视频：（1）画面机位角度、场景环境与人物衣着外观；（2）视频第 0 秒的起始身体姿态；（3）中间发生的完整动作轨迹、使用哪只手或身体部位、运动方向与幅度；（4）视频结束时的定格姿态。`

### 4.2 三类失真归因标准与 `outputs/tables/error_attribution.csv` 契约

在实验组一、实验组三（3A、3B）与实验组四全部运行完毕后，对典型失真事件按以下严格标准分类并写入 `outputs/tables/error_attribution.csv`（供角色三绘制三类失真归因堆叠柱状图）：

- 列名：`exp_id,sample_id,category,round,feature_type,loss_stage,evidence_summary`
- `feature_type` 取值范围：`object_category`（主体类别）、`object_count`（准确数量）、`color_tone`（色彩光影）、`spatial_layout`（空间构图）、`text_content`（画面文字）、`motion_trajectory`（动作轨迹）。
- `loss_stage` 取值范围（三选一）：
  1. `describer_omission`（理解端遗漏）：第 $t-1$ 轮画面明确存在某项关键信息，但第 $t$ 轮的 `description.txt` 未记录或写错。
  2. `generator_deviation`（生成端偏离）：第 $t$ 轮的 `description.txt` 已经准确写出该信息（例如准确抄录了副标题汉字或明确写了“4 根柱子”），但生成的第 $t$ 轮画面出现文字变形、数量错误或动作方向反转。
  3. `hallucination_amplification`（幻觉放大）：第 $t$ 轮的 `description.txt` 加入了上一轮画面并不存在的修饰细节，导致第 $t$ 轮生成画面新增无关元素并在后续轮次持续放大。

---

## 5. 技术报告与汇报文稿交付要求

生成以下两份平实、具体、没有套话的 Markdown 文档（严禁使用否定对比句式，严禁空洞拔高与结尾重复总结）：

1. `docs/report_sec2_3_and_3_1.md`：
   - **2.3 短视频跨模态传递管线实现**：说明 `Gemini 4 Hydrogen` 原生视频流时序三段式转写与 `Wan 3.0` 异步视频生成调度实现。
   - **3.1 典型演变序列展示、同级模型对比与三类失真归因剖析**：并排剖析（a）四类静态图像的典型失真过程；（b）`Claude Sonnet 5.5` 与 `GPT-6.1 Terra` 在图表结构及版面细节转写上的风格差异；（c）原生多模态 `GPT-Image-2.6 Sunburst` 与流匹配扩散 `FLUX.2 Pro` 在文字排版和摄影光影上的演化分化；（d）4 段动作短视频的姿态保留与背景漂移特征，并结合 `error_attribution.csv` 给出三类失真机制的定量归因结论。
2. `docs/slides_role2_notes.md`：
   - 规划角色二对应的 2 至 3 页 PPT 素材清单与 1.5 分钟逐字汇报讲稿，附 3 个答辩备询问题与回答要点。

---

## 6. 完成标准与自检清单

1. `uv run pytest tests/test_video_pipeline.py` 全部单元测试通过。
2. 完成 `runs/exp3a_vlm_terra/`（40 轮）、`runs/exp3b_t2i_flux/`（40 轮）与 `runs/exp4_video/`（12 轮）的完整性核验并同步至交大云盘 `runs/`。
3. 导出不少于 40 条具体失真记录的 `outputs/tables/error_attribution.csv`，确认列名与枚举值无拼写偏差，提交至代码仓库供角色三绘图使用。

## 7. 角色 2 入口与断点恢复

通用图片 CLI 读取 3A、3B 配置时将运行和校验交给角色 2 的图像入口。先准备组 1 的 `runs/exp1_baseline/experiment_config.json` 和每个配对样本的 `runs/exp1_baseline/<sample_id>/round_00/image.png`，例如 `runs/exp1_baseline/poster_01/round_00/image.png`。原图放在 `assets/images/<category>/<sample_id>.png`。如果基准归档在其他位置，`--baseline-runs` 指向包含 `exp1_baseline/` 的父目录。

3A、3B 的两条命令共用同一把实验锁和同一份待确认状态。生图超时或下载失败时，先查 `.role2/<exp_id>/failures.jsonl` 的 `generation_request_id` 和 `download_request_id`，在中转站核对生图结果。只有确认该轮生成请求未受理后，才对单一样本指定 `--confirmed-unsent-round` 和轮次。

3A、3B 和组 4 的新快照保存理解端、生成端接口地址的 SHA-256 标识。同站更新密钥可继续运行；换任一站点须使用新的归档目录。已有生成轮次或待确认请求的旧快照仍可用 `--verify` 离线验收，正式批次请从新目录开始。

```sh
uv run --locked --group video python -m src.video_pipeline.image_contrast_runner --config configs/exp3a_vlm_terra.yaml --sample poster_01 --max-rounds 1 --baseline-runs runs --runs-dir outputs/pilot/runs
uv run --locked --group video python -m src.video_pipeline.image_contrast_runner --config configs/exp3a_vlm_terra.yaml --sample poster_01 --max-rounds 1 --baseline-runs runs --runs-dir outputs/pilot/runs --verify
```

将原始动作片放进 `raw_assets/videos/` 后，用 FFmpeg 和 FFprobe 预处理。`--start` 指原片中动作开始前的取段时间。把可执行文件加入 `PATH`，或分别用 `--ffmpeg` 和 `--ffprobe` 指定路径。

```sh
uv run --locked --group video python -m src.video_pipeline.prepare_videos --sample action_01_wave
uv run --locked --group video python -m src.video_pipeline.video_runner --relay-config .env.video-relay.yaml --sample action_01_wave --max-rounds 1 --runs-dir outputs/pilot/runs
uv run --locked --group video python -m src.video_pipeline.video_runner --sample action_01_wave --max-rounds 1 --runs-dir outputs/pilot/runs --verify
```

视频接口配置按项目中转站文档填写到本机 `.env.video-relay.yaml`。`describe`、`submit` 和 `poll` 都填写 `method`、`path`。描述和提交还要填写 `body`，并分别指定 `description_field` 和 `task_id_field`。轮询填写 `status_field`、`download_url_field` 以及 `pending`、`success`、`failure` 的状态列表。用点号访问响应字段和数组下标，例如 `data.0.id`。路径和请求体可用下表中的占位符。若认证格式不同，按文档填写对应接口的 `auth_header`、`auth_prefix`。

| 接口节 | 占位符 |
| --- | --- |
| `describe` | `{{model}}`、`{{system_prompt}}`、`{{user_prompt}}`、`{{thinking_level}}`、`{{video_base64}}`、`{{video_data_url}}` |
| `submit` | `{{model}}`、`{{description}}` |
| `poll` | `{{task_id}}` |

视频令牌在本机 `.env` 使用 `VIDEO_RELAY_DESCRIBER_API_KEY` 和 `VIDEO_RELAY_GENERATOR_API_KEY`。相同令牌可以填写 `VIDEO_RELAY_API_KEY`。视频接口根地址可通过 `VIDEO_RELAY_BASE_URL` 单独指定。接口配置会写入快照，请将所有密钥留在 `.env`。

失败记录写入归档根目录下的 `.role2/<exp_id>/failures.jsonl`。查到已受理的视频任务后，可对指定样本用 `--recover-task ROUND TASK_ID` 继续轮询。已保存任务 ID 的轮次恢复时会直接查状态。确认未受理时，可对指定样本使用 `--confirmed-unsent-round ROUND`。中转站确认已有视频任务终止后，可用 `--confirmed-failed-round ROUND` 重新提交该轮。

归因入口默认生成 `outputs/attribution/review.md` 和 `review.html`，同一行显示上一轮媒体、本轮描述和本轮媒体。把人工核对好的七字段标注 CSV 传给 `--annotations`，入口会核对轮次证据并导出正式归因表。

```sh
uv run --locked --group video python -m src.video_pipeline.attribution_exporter
uv run --locked --group video python -m src.video_pipeline.attribution_exporter --annotations outputs/attribution/annotations.csv
```
