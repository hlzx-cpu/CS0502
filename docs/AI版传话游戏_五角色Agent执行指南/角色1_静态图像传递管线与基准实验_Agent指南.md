# 角色一 Agent 执行指南：静态图像传递管线与基准/详略实验

## 1. 任务目标与角色边界

你正在协助《计算机科学导论 CS0502》课程项目“AI 版传话游戏”中的**角色一（静态图像传递管线与基准/提示词实验负责人）**完成开发、实验运行与报告章节撰写。

你的职责边界如下：
1. 使用 `uv` 初始化 Python 3.12 项目环境与 Git 仓库基础配置。
2. 独立实现静态图像多轮传递管线 `src/image_pipeline/`，通过聚合中转站标准接口调用 `claude-sonnet-5-5`（图像理解转写）与 `gpt-image-2.6-sunburst`（文本生成图像），支持严格的数据归档与断点续跑。
3. 执行**实验组一（四类图像基准传递实验，16 张原始图片 × 5 轮 = 80 轮）**与**实验组二（描述详略对照实验，8 张代表图片 × 5 轮 = 40 轮）**，生成符合全组统一契约的 `runs/` 目录供上传至交大云盘（jBox）。
4. 编写自动化验证测试，并撰写项目技术报告**第 2.1 节与第 2.2 节**初稿及 **1.5 分钟上台汇报讲稿**。

你与角色二（负责短视频与同级模型对照实验）在代码上完全物理隔离，互不调用对方的 Python 模块，仅通过下方规定的目录结构与 `metadata.json` 字段格式保持数据兼容。

---

## 2. 编码与工程强制规范

编写全部代码与文档时必须严格遵守以下要求：
- 使用 Python 3.12 与 `uv` 管理虚拟环境；直接在文件顶部 `import` 所需第三方库，禁止使用 `try-except` 包裹 `import`。
- 禁止在任何 Python 文件最前面添加模块级 docstring，禁止添加 `#!/usr/bin/env python` 等 shebang；代码注释使用中文，技术术语与标识符保留英文，注释简明扼要。
- 遵循快速失败（fast-fail）原则：接口返回非 200 状态码、返回空文本、图像字节流损坏或环境变量缺失时，在出错位置直接抛出带有明确上下文的异常并终止进程，禁止静默跳过、禁止写入空文件、禁止使用伪造或 mock 数据冒充真实实验输出。
- 接口密钥与中转站地址必须从 `.env` 文件读取（`RELAY_BASE_URL` 与 `RELAY_API_KEY`），严禁硬编码到源码或配置文件中。

---

## 3. 全组统一数据契约（严禁擅自改动字段或路径）

### 3.1 输入测试图集路径（来自交大云盘同步到本地的 `assets/images/`）

共 4 个类别、每类 4 张原始图片，合计 16 张：
- `assets/images/photo/photo_01.png` 至 `photo_04.png`（实拍自然风景与人物照片）
- `assets/images/comic/comic_01.png` 至 `comic_04.png`（漫画与插画作品）
- `assets/images/poster/poster_01.png` 至 `poster_04.png`（包含清晰中英文主副标题的宣传海报）
- `assets/images/chart/chart_01.png` 至 `chart_04.png`（柱状图、折线图、饼图等数据统计图表）

实验组一遍历全部 16 张图片（`01` 至 `04`）；实验组二固定选取每个类别的前 2 张图片（`photo_01`、`photo_02`、`comic_01`、`comic_02`、`poster_01`、`poster_02`、`chart_01`、`chart_02`，合计 8 张）。如果原始素材为 `.jpg` 或 `.webp`，复制到 `round_00` 时统一使用 `Pillow` 无损转存为 `image.png`。

### 3.2 输出归档目录与 `metadata.json` 契约

你负责产出 `runs/exp1_baseline/` 与 `runs/exp2_short_prompt/` 两个实验目录。每个样本按 `runs/<exp_id>/<sample_id>/round_00` 至 `round_05` 组织：

- `round_00/`（初始原始图片存档）：
  - `image.png`：原始图片的 PNG 副本。
  - `metadata.json`：记录第 0 轮初始元数据（`round` 为 `0`，`describer`、`generator`、`description` 均为 `null`）。
- `round_01/` 至 `round_05/`（第 $t$ 轮传递结果，其中 $t \in \{1,2,3,4,5\}$）：
  - `description.txt`：理解模型读取上一轮 `round_{t-1}/image.png` 后输出的 UTF-8 纯文本描述 $T_t$。
  - `image.png`：生成模型根据 `description.txt` 生成的第 $t$ 轮图片（统一校验并保存为 PNG 格式）。
  - `metadata.json`：UTF-8 编码 JSON 文件，`ensure_ascii=False, indent=2`，必须包含以下精确字段：

```json
{
  "exp_id": "exp1_baseline",
  "sample_id": "poster_01",
  "category": "poster",
  "modality": "image",
  "round": 1,
  "describer": "claude-sonnet-5-5",
  "generator": "gpt-image-2.6-sunburst",
  "prompt_mode": "detailed",
  "system_prompt": "系统提示词全文",
  "description": "当轮生成的中文描述全文",
  "media_file": "image.png",
  "elapsed_describer_sec": 3.45,
  "elapsed_generator_sec": 12.10,
  "created_at": "2026-11-25T15:30:00+08:00"
}
```

---

## 4. 需要创建的项目文件与实现细节

请按以下列表创建并完整实现所有文件：

| 文件路径 | 具体实现职责 |
| --- | --- |
| `pyproject.toml` | 声明 Python `>=3.12` 及依赖：`openai>=1.55.0`、`python-dotenv>=1.0.1`、`pyyaml>=6.0.2`、`pillow>=11.0.0`、`httpx>=0.28.0`、`pytest>=8.3.0`。 |
| `.env.example` | 提供 `RELAY_BASE_URL=https://你的中转站域名/v1` 与 `RELAY_API_KEY=sk-xxxx` 模板说明。 |
| `.gitignore` | 忽略 `.venv/`、`.env`、`__pycache__/`、`runs/`、`assets/images/*/*.png`、`assets/videos/*.mp4`、`outputs/`。 |
| `configs/exp1_baseline.yaml` | 实验组一配置：`exp_id: exp1_baseline`、`rounds: 5`、`describer: claude-sonnet-5-5`、`generator: gpt-image-2.6-sunburst`、`prompt_mode: detailed`、16 个样本路径列表及详细提示词全文。 |
| `configs/exp2_short_prompt.yaml` | 实验组二配置：`exp_id: exp2_short_prompt`、`rounds: 5`、`describer: claude-sonnet-5-5`、`generator: gpt-image-2.6-sunburst`、`prompt_mode: short`、8 个代表样本路径列表及 30 字限制简短提示词全文。 |
| `src/image_pipeline/__init__.py` | 空包标记文件。 |
| `src/image_pipeline/config.py` | 使用 `dataclasses` 定义实验配置结构并校验 YAML 必填项与 `.env` 密钥存在性。 |
| `src/image_pipeline/relay_client.py` | 封装 `describe_image(image_path, model, system_prompt, user_prompt)` 与 `generate_image(prompt, model, size, output_path)`。 |
| `src/image_pipeline/runner.py` | 实现 5 轮传递主循环、断点检测函数 `is_round_complete(round_dir)`、计时统计与原子文件写入（先写临时文件校验通过再重命名，防止半截损坏文件污染断点状态）。 |
| `src/image_pipeline/cli.py` | 命令行入口：`uv run python -m src.image_pipeline.cli --config configs/exp1_baseline.yaml [--sample poster_01] [--max-rounds 5]`。 |
| `tests/test_image_pipeline.py` | 验证配置解析、图像 Base64 编码、断点检测判定逻辑（缺失 `image.png` 或损坏图片必须判定为未完成）、`metadata.json` 字段完整性；当存在真实 `.env` 时支持运行单张 1 轮真实联调验证。 |

### 4.1 固定提示词标准文本（写入 YAML 配置）

- **`detailed` 模式（实验组一使用）**：
  - `system_prompt`：`你是一名严谨客观的视觉画面记录员。请忠实、具体地将输入图片转写为一段中文画面描述，供后续图像生成模型还原画面。严禁推测画面之外的背景故事或主观情感。`
  - `user_prompt`：`请按以下五个方面完整描述这张图片，总字数控制在 120 至 180 字之间：（1）核心主体类别与准确数量；（2）主体与背景的主要颜色及光影色调；（3）各元素在画面中的空间方位与构图关系；（4）画面内所有可见文字的准确原文、语种及所在位置（没有文字则明确写“画面无文字”）；（5）画面的视觉呈现类型（如实拍照片、漫画插画、平面海报或具体类型的统计图表及坐标趋势）。`
- **`short` 模式（实验组二使用）**：
  - `system_prompt`：`你是一名极简视觉摘要记录员。请用简短客观的一句话概括输入图片最核心的画面内容，严禁超过字数上限。`
  - `user_prompt`：`请用一句不超过 30 个汉字的中文描述这张图片最核心的主体、特征与场景，直接输出描述句子本身，不要附加字数说明。`

### 4.2 中转站接口调用实现要点

1. **图像理解（`claude-sonnet-5-5`）**：
   - 使用 `OpenAI(base_url=RELAY_BASE_URL, api_key=RELAY_API_KEY, timeout=120.0)`。
   - 读取上一轮 `image.png` 转为 `data:image/png;base64,{b64_str}`，调用 `client.chat.completions.create`，设置 `temperature=0.2`、`max_tokens=600`。提取 `response.choices[0].message.content.strip()`，若为空字符串立即抛出异常。
2. **文本生成图像（`gpt-image-2.6-sunburst`）**：
   - 调用 `client.images.generate(model=model, prompt=description, size="1024x1024", n=1)`。
   - 兼容两种中转站返回形态：优先检查 `response.data[0].b64_json`，若存在则 Base64 解码得到图像字节；否则读取 `response.data[0].url` 并用 `httpx.get(url, timeout=120.0)` 下载字节流。
   - 使用 `Pillow` 的 `Image.open(BytesIO(raw_bytes))` 加载并执行 `img.load()` 完整解码校验，确认图像尺寸合法后统一以 PNG 格式写入目标文件。

---

## 5. 技术报告与汇报文稿交付要求

除代码与实验数据外，请同步生成以下两份 Markdown 文稿（要求语言自然平实，直接陈述工程设计与依据，禁止使用否定对比句式，不写空洞套话与重复总结）：

1. `docs/report_sec2_1_and_2_2.md`（对应最终报告第 2.1–2.2 节）：
   - **2.1 系统整体架构与解耦归档机制**：结合 Mermaid 流程图说明视觉理解端与视觉生成端的循环传递链路、5 字段归档结构及原子写入断点恢复机制。
   - **2.2 静态图像传递管线与提示词控制设计**：说明中转站统一接口封装、温度参数设定依据，以及详细结构化提示词（120–180 字五要素）与简短提示词（30 字上限）两套信息瓶颈实验的设计逻辑。
2. `docs/slides_role1_notes.md`：
   - 规划角色一对应的 2 至 3 页 PPT 页面内容要点与 1.5 分钟（约 320–360 字）逐字口头汇报讲稿，并列出 3 个助教可能针对系统架构与提示词控制提出的问答备询要点。

---

## 6. 完成标准与自检清单

在向组员交付前，依次执行并确认以下事项全部通过：
1. 运行 `uv sync` 成功创建独立环境，`uv run pytest tests/test_image_pipeline.py` 全部单元测试通过。
2. 当 `.env` 与 `assets/images/` 就位后，先对单张样本执行 1 轮真实调用（`--sample poster_01 --max-rounds 1`），核查 `round_00` 与 `round_01` 下的 `image.png`、`description.txt`、`metadata.json` 完全符合第 3.2 节契约，随后跑满实验组一（80 轮）与实验组二（40 轮）。
3. 编写一段批量校验命令确认 `runs/exp1_baseline` 共包含 16 个样本目录 × 6 个轮次子目录（`round_00` 至 `round_05`），`runs/exp2_short_prompt` 共包含 8 个样本目录 × 6 个轮次子目录，无任何缺失图片或空文本，打包上传至交大云盘共享目录 `runs/`。
