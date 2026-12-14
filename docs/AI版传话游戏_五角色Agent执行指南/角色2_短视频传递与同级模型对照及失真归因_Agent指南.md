# 角色二 Agent 执行指南：短视频传递、同级模型对照实验与失真归因

## 1. 任务目标与角色边界

你正在协助《计算机科学导论 CS0502》课程项目“AI 版传话游戏”中的**角色二（短视频传递、同级模型对照实验与失真归因负责人）**完成开发、实验运行与核心案例分析撰写。

你的职责边界如下：
1. 独立实现 `src/video_pipeline/` 模块（与角色一代码完全解耦，可在独立电脑上直接初始化 `uv` 环境开发运行）。
2. 提供短视频素材标准化预处理脚本，将 4 段单人简单动作原始视频统一裁剪转换为标准规格，并运行**实验组四（动作短视频传递实验：`gemini-4-hydrogen` + `Wan 3.0`，4 段 × 3 轮 = 12 轮）**。
3. 独立运行**实验组三（同级旗舰模型替换对照实验）**：包含子组 3A（替换理解端为 `gpt-6.1-terra`，生成端为 `gpt-image-2.6-sunburst`，80 轮）与子组 3B（理解端为 `claude-sonnet-5-5`，替换生成端为 `flux-2-pro`，80 轮）。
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

1. **实验组三的原始图片**从交大云盘 `assets/images/` 同步。四个类别为 `photo`、`comic`、`poster`、`chart`，文件名为 `<类别>_<编号>.png` 并放在对应类别目录中。3A、3B 均使用每类的 01 至 04 号。
2. **实验组四使用的 4 段标准动作原始短视频**（存放在 `assets/videos/`，时长 3 至 5 秒、720p、H.264 编码 MP4、固定机位、单人单一动作）：
   - `assets/videos/action_01_wave.mp4`（面对镜头挥手致意）
   - `assets/videos/action_02_drink.mp4`（拿起水杯饮水再放下）
   - `assets/videos/action_03_point.mp4`（转身指向黑板或屏幕）
   - `assets/videos/action_04_heart.mp4`（双手举起做出比心动作）

### 3.2 输出目录与 `metadata.json` 契约

你负责产出三个实验归档目录：
- `runs/exp3a_vlm_terra/`：16 个图像样本，每个样本含 `round_00` 至 `round_05`（文件名为 `image.png`、`description.txt`、`metadata.json`）。
- `runs/exp3b_t2i_flux/`：16 个图像样本，每个样本含 `round_00` 至 `round_05`（文件名为 `image.png`、`description.txt`、`metadata.json`）。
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
| `src/video_pipeline/video_runner.py`、`src/video_pipeline/frame_workflow.py` | 正式批次用带时标的 JPEG 拼图向 `gemini-4-hydrogen` 请求描述，审核后交给 `Wan 3.0`。原生 MP4 入口与抽帧入口共用任务提交、轮询、恢复和视频归档。 |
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
2. 完成 `runs/exp3a_vlm_terra/`（80 轮）、`runs/exp3b_t2i_flux/`（80 轮）与 `runs/exp4_video/`（12 轮）的完整性核验并同步至交大云盘 `runs/`。
3. 导出不少于 40 条具体失真记录的 `outputs/tables/error_attribution.csv`，确认列名与枚举值无拼写偏差，提交至代码仓库供角色三绘图使用。

## 7. 角色 2 入口与断点恢复

通用图片 CLI 读取 3A、3B 配置时将运行和校验交给角色 2 的图像入口。先准备组 1 的 `runs/exp1_baseline/experiment_config.json` 和每个配对样本的 `runs/exp1_baseline/<sample_id>/round_00/image.png`，例如 `runs/exp1_baseline/poster_01/round_00/image.png`。原图放在 `assets/images/<category>/<sample_id>.png`。如果基准归档在其他位置，`--baseline-runs` 指向包含 `exp1_baseline/` 的父目录。

3A、3B 的两条命令共用同一把实验锁和同一份待确认状态。生图超时或下载失败时，先查 `.role2/<exp_id>/failures.jsonl` 的 `generation_request_id` 和 `download_request_id`，在中转站核对生图结果。只有确认该轮生成请求未受理后，才对单一样本指定 `--confirmed-unsent-round` 和轮次。

3A、3B 和组 4 的新快照保存理解端、生成端接口地址的 SHA-256 标识。同站更新密钥可继续运行；换任一站点须使用新的归档目录。已有生成轮次或待确认请求的旧快照仍可用 `--verify` 离线验收，正式批次请从新目录开始。

```sh
uv run --locked --group video python -m src.video_pipeline.image_contrast_runner --config configs/exp3a_vlm_terra.yaml --sample poster_01 --max-rounds 1 --baseline-runs runs --runs-dir outputs/pilot/runs
uv run --locked --group video python -m src.video_pipeline.image_contrast_runner --config configs/exp3a_vlm_terra.yaml --sample poster_01 --max-rounds 1 --baseline-runs runs --runs-dir outputs/pilot/runs --verify
```

### 3A、3B 扩样和离线验收

将云盘的 16 张原图、`assets/image_manifest.csv` 和组 1 归档按原目录同步。续跑时将对应组的已有归档解包到本地 `runs/`，保留完整样本和 `experiment_config.json`。沿用原中转站后，在仓库根目录续跑。程序校验配置里的详细提示词、归档的请求参数与中转站标识，并校对原图。已有有效轮次会跳过。

```sh
uv run --locked --no-sync --group video python -m src.video_pipeline.image_contrast_runner --config configs/exp3a_vlm_terra.yaml
uv run --offline --locked --no-sync --group video python -m src.video_pipeline.image_contrast_runner --config configs/exp3a_vlm_terra.yaml --verify
uv run --locked --no-sync --group video python -m src.video_pipeline.image_contrast_runner --config configs/exp3b_t2i_flux.yaml
uv run --offline --locked --no-sync --group video python -m src.video_pipeline.image_contrast_runner --config configs/exp3b_t2i_flux.yaml --verify
```

每组的验收预期为 16 张原图、80 个传递轮次和 96 条归档记录。离线校验会将每张样本第 0 轮的 PNG SHA-256 与组 1 对照。将完成的归档与参数快照同步到云盘 `CS0502大作业/runs/<exp_id>/` 下对应目录。

### 视频入口与归因导出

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

### 组 4 正式抽帧流程

正式入口为 `src.video_pipeline.frame_workflow`，接口模板为 `configs/exp4_video_frames_relay.yaml`，沿用 `configs/exp4_video.yaml` 的系统提示词、用户提示词、`gemini-4-hydrogen` 和 `high`。Wan 的正式接口模型是 `wan3.0-video`，使用 4 秒、720P、16:9 和 `prompt_extend: false`。逐轮元数据的生成模型仍记为 `wan-3.0`。

先执行 `uv sync --locked --group video`。原片放在 `assets/videos/`，Arial Regular 默认取 Windows 的 `C:/Windows/Fonts/arial.ttf`，其他系统可用 `--font` 指定字体文件。复用本机 `.env` 的 `VIDEO_RELAY_DESCRIBER_BASE_URL`、`VIDEO_RELAY_GENERATOR_BASE_URL` 和对应的 `_API_KEY`。CodeRelay 的地址按正式批次填写到站点根路径，`/v1/chat/completions` 已在接口模板中。Wan 使用同一批次的接口根地址。准备阶段写入中转站标识供续跑核对，密钥保留在本机。

以下 PowerShell 命令从仓库根目录运行，使用新目录复跑挥手样本第 1 轮。之后对各样本依次改为第 2、3 轮。

```powershell
$roundArgs = @('--sample', 'action_01_wave', '--round', '1', '--runs-dir', 'outputs/group4_repro/runs', '--evidence-dir', 'outputs/group4_repro/evidence')
uv run --locked --group video python -m src.video_pipeline.frame_workflow prepare @roundArgs
uv run --locked --group video python -m src.video_pipeline.frame_workflow describe @roundArgs
# 查看 evidence/action_01_wave/round_01 中的拼图及描述，确认描述来自画面。
uv run --locked --group video python -m src.video_pipeline.frame_workflow approve @roundArgs
uv run --locked --group video python -m src.video_pipeline.frame_workflow generate @roundArgs
```

`prepare` 保存 JPEG 和采样清单，`describe` 保存原始描述、请求 ID 和用量回执，`approve` 将审核绑定到拼图与描述的 SHA-256。`generate` 核对审核结果后提交 Wan，保存任务 ID，再轮询、下载和校验 MP4。已完成的轮次和已有的 Gemini 成功回执会直接复用。旧的原生 MP4 入口仍可用。

失败记录位于所选 `--runs-dir` 下的 `.role2/exp4_video/failures.jsonl`，包含样本、轮次、阶段及可用的请求或任务 ID。对已保存 ID 的轮次，原样重跑 `generate` 会恢复轮询。在中转站查到已受理的任务 ID 时加 `--recover-task TASK_ID`。确认未受理后加 `--confirmed-unsent`，已记录终止的任务经确认后加 `--confirmed-failed`。Gemini 明确返回 503 时按正式批次间隔至多尝试三次。429 需等待中转站恢复，再重新调用 `describe`。证据目录逐次保存 Gemini 尝试状态，成功后保留描述和回执。

### 组 4 正式批次的离线验收

正式批次的本机脚本为 `../.codex-runtime/group4_frames_20261209.py`。`prepare()` 生成拼图与 `input.json`，`describe()` 将拼图放入描述请求。本入口按这两个函数、归档中的 `runs/exp4_video/input_protocol.json` 和 `outputs/group4_frame_evidence_20261209/` 的逐轮记录复现输入规格。先从项目云盘取回组 4 正式批次和抽帧证据包，将内容解包到上述两个目录。复验入口读取本地文件，把新生成的 `input_frames_4fps.jpg` 和 `input.json` 写到指定的新目录。

在已安装依赖的环境中，按下列命令核对全部既有正式结果。验收读取正式归档和证据，在临时目录重建拼图，逐轮核对原片、采样时间、JPEG、描述、视频和元数据。

```powershell
uv run --offline --locked --no-sync --group video python -X utf8 -m src.video_pipeline.frame_workflow verify --assets-dir assets/videos --runs-dir runs --evidence-dir outputs/group4_frame_evidence_20261209
```

Windows 实测通过 4 段原片、12 个传递轮次和 16 条视频归档记录，12 张拼图均为 17 帧。逐轮重建 JPEG 的 SHA-256、采样时间、描述文本及用时与正式证据和归档一致。

- OpenCV 按视频帧率 `fps` 和总帧数 `N` 计算帧号。对 `i = 0, …, int(4 * N / fps)` 取 `min(N - 1, round(i * fps / 4))`，追加 `N - 1` 后去重排序。每张图的时标来自解码帧号除以 `fps`。清单保留三位小数，画面使用两位小数与秒单位（例如 `3.96 s`）。
- `action_03_point` 和 `action_04_heart` 的第 1 轮从补边后的 `round_00/video.mp4` 读取 1280 × 720 画面，保留横坐标 `[438, 842)` 和全部纵坐标，得到 404 × 720 画面。它们使用 214 × 380 的图格。其余轮次保留全画幅，使用 376 × 212 的图格。
- 拼图每行四格，按时间从左到右、从上到下排。每格上方有 23 像素时标区，Arial Regular 16 px，文字原点相对格顶左偏移 `(6, 3)`，文字色 `#111111`，底色 `#f3f3f3`。画面用 Lanczos 等比例缩放至图格宽高各减 4 像素所限定的范围，然后水平居中并贴齐时标区下缘。
- Pillow 将 RGB 画布以 `quality=91, optimize=True` 保存为 JPEG，色度抽样和渐进编码采用默认值。本次环境的正式参考图为 4:2:0、非渐进。清单 `input.json` 保存 `video_path`、`video_sha256`、`image_sha256` 和 `frame_times_seconds`。

正式配置 `runs/exp4_video/experiment_config.json` 的描述请求走 `POST /v1/chat/completions`。`describe()` 读取 JPEG 原始字节，做 Base64 编码并加前缀 `data:image/jpeg;base64,`，用完整的数据 URL 替换 `{{frame_image_url}}`。它位于 `body.messages[1].content[0]` 的 `{"type":"image_url","image_url":{"url":"{{frame_image_url}}"}}`，回执的 `input_sha256` 对应编码前的 JPEG 字节。复验入口只重建输入并核对证据。

已在本地安装项目 `video` 依赖组时，从仓库根目录用 PowerShell 运行下列命令。`uv` 可用本机可执行文件的完整路径替代。其他系统可用 `--font` 指定同一版本的 Arial Regular 文件，并给 `--output-dir` 传一个新目录。

```powershell
uv run --offline --locked --no-sync --cache-dir outputs/group4_frame_recheck/.uv-cache --group video python -X utf8 -m src.video_pipeline.frame_input runs/exp4_video/action_03_point/round_00/video.mp4 --sample action_03_point --round 1 --output-dir ('outputs/group4_frame_recheck/action_03_point/round_01-' + [guid]::NewGuid().ToString('N')) --reference-dir outputs/group4_frame_evidence_20261209/action_03_point/round_01 --archived-description runs/exp4_video/action_03_point/round_01/description.txt
```

实际运行得到 17 帧、856 × 2015 的拼图。源视频为 24 fps、96 帧，取第 0、6、12 至 90 帧，再取第 95 帧。清单是 `0.000` 到 `3.750` 秒，每隔 `0.250` 秒，最后追加 `3.958` 秒。图上的最后一个时标是 `3.96 s`。该轮裁边为 `x=[438, 842)`。同一环境下抽检扩展到 4 个样本的全部 12 轮，每轮采样时间和 JPEG 字节都与证据一致。

| 第 1 轮指向样本 | 核对来源 | 一致的 SHA-256 |
| --- | --- | --- |
| 来源视频 | `round_00/video.mp4` 与证据的 `input.json` | `54b4ed5b29f23eda582f5e75c3506d3477a0bdfbad56307626945c91a1372fe8` |
| 抽帧拼图 | 新拼图、证据拼图、`input.json`、`receipt.json`、`reviewed.json` | `186f8f075f6710703400a216093fdd6bf2f457893e61d2473e95ce4c4856e5d9` |
| 正式描述 | 归档与证据的 `description.txt`、`reviewed.json` | `e71c6520c525a4b2e896ada22b913df18963816ebcb32dec5df717c3dddc198e` |

实测版本为 Windows 11 10.0.26300、Python 3.12.16、`opencv-python` 5.1.0.95（运行时 OpenCV 5.1.0，FFmpeg 后端，avcodec 63.1.102、avformat 63.1.102、swscale 10.1.102）、Pillow 13.0.0、JPEG ABI 8.0、libjpeg-turbo 3.2.0、FreeType 2.14.3。所用 `C:/Windows/Fonts/arial.ttf` 的 SHA-256 为 `edfbd22a3d088fc2f5d7c79b8c9c732df6dc878a60f0a80be0f92a3c7a634404`。

在同一环境仅将字体换为 Segoe UI 做对照，帧数、时标和裁边一致，JPEG SHA-256 变为 `702cd795dde0b8fcb72cc78541d9f6ae717a4aa8e50d72b40e6282dd5a23ac90`。解码后的 RGB 差异包围框为 `(0, 0, 696, 1640)`，右下坐标为开区间。遇到不同字体或编码环境导致的字节差异，命令会保留重建输出，列出依赖版本、字体哈希、两份 JPEG 的哈希与解码像素对照结果，并返回退出码 1。
