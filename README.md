# CS0502 · AI 版传话游戏

用多轮「媒体 → 文字描述 → 媒体」传递实验，比较提示词详略、同级模型与媒体类型对信息保留的影响。静态图像管线支持基准组、简短描述组和逐轮归档校验。

## 开发准备

在仓库根目录执行。基础环境适用于角色 1，其余角色可按需附加依赖组。

```sh
uv sync --locked
uv sync --locked --group video   # 角色 2
uv sync --locked --group vector  # 角色 3
uv sync --locked --group vision  # 角色 4
uv sync --locked --group slides  # 角色 5
```

角色 1 和角色 2 联调时，将 .env.example 复制为 .env，填写团队实际使用的中转站地址和密钥。原始图像、视频及逐轮结果从交大云盘同步到仓库根目录下的对应路径。

## 角色 1 · 静态图像实验

在仓库根目录运行模拟接口测试。测试使用临时图像与临时归档，覆盖两组完整轮数。

```sh
uv run --locked pytest tests/test_image_pipeline.py
```

真实联调前，在本机 `.env` 填写 `RELAY_BASE_URL`。地址使用中转站提供的 OpenAI 兼容接口根地址，通常以
`/v1` 结尾。看图令牌填 `RELAY_DESCRIBER_API_KEY`，生图令牌填 `RELAY_GENERATOR_API_KEY`。
两步使用同一令牌时，可以只填 `RELAY_API_KEY`。将同一张临时原图存为
`outputs/pilot/assets/images/poster/poster_01.png`，分别验证两个配置。

```sh
uv run --locked python -m src.image_pipeline.cli --config configs/exp1_baseline.yaml --sample poster_01 --max-rounds 1 --assets-dir outputs/pilot/assets/images --runs-dir outputs/pilot/runs
uv run --locked python -m src.image_pipeline.cli --config configs/exp2_short_prompt.yaml --sample poster_01 --max-rounds 1 --assets-dir outputs/pilot/assets/images --runs-dir outputs/pilot/runs
```

试跑时分别打开第 0、1 轮的 PNG，核对第 1 轮的描述与元数据。联调通过且正式素材确认后，
将正式图集同步到 `assets/images/`。先对同一张正式图用 `--sample` 在两组各跑满 5 轮，
再执行全量。全量执行时省略 `--sample`，已验证的正式轮次会自动跳过。

```sh
uv run --locked python -m src.image_pipeline.cli --config configs/exp1_baseline.yaml
uv run --locked python -m src.image_pipeline.cli --config configs/exp2_short_prompt.yaml
uv run --locked python -m src.image_pipeline.cli --config configs/exp1_baseline.yaml --verify
uv run --locked python -m src.image_pipeline.cli --config configs/exp2_short_prompt.yaml --verify
```

离线校验检查配置要求的样本、PNG、描述和元数据，预期分别为 16 × 6 和 8 × 6 轮，均含第 0 轮。
组 2 最多接受 30 个字符，汉字、英文字母和数字均计入，标点和空白除外。
每个实验目录包含 `experiment_config.json`，用于核对两种模型、提示词和请求参数。上传或转交时保留该文件。
发现损坏轮次时，程序把它与已有后继轮备份到
`<runs-dir>/.image_pipeline/`，再从断点恢复。若请求超时，先在中转站核对该请求状态再续跑。
正式归档验收后，将两个实验目录同步到[交大云盘 Pan](https://pan.sjtu.edu.cn/)团队共享目录下的 `runs/`。
交接用的试跑数据放在云盘单独目录。

### 汇报展示图

两组同一正式样本均验收后，可在仓库根目录离线导出第 0–5 轮对照图和第 1 轮流程图。

```sh
uv run --locked python -m src.image_pipeline.preview --sample poster_01 --label 校园科学讲座海报
```

输出为 `outputs/figures/role1_transmission/<sample_id>-rounds.png` 和 `<sample_id>-first-round.png`。
两张图都保留图像宽高比，标注接口实际返回的像素尺寸。将这份目录上传到交大云盘的同名路径。
流程图中放不下的描述会标注为节选，完整文本可在对应轮次的 `description.txt` 查到。
如自动检测不到中文字体，可用 `--font` 指定本机中文字体文件。

- [角色 1 报告初稿](docs/report_sec2_1_and_2_2.md)
- [角色 1 汇报讲稿](docs/slides_role1_notes.md)

## 协作入口

| 角色 | 开发范围 | 主要交付 |
| --- | --- | --- |
| 1 | `src/image_pipeline/`、`configs/exp1_*.yaml`、`configs/exp2_*.yaml` | 静态图像基准和提示词详略对照 |
| 2 · 仓库所有者 | `src/video_pipeline/`、`configs/exp3*.yaml`、`configs/exp4_*.yaml` | 同级图像模型对照、短视频管线、失真归因表 |
| 3 | `src/quant_vector/`、`docs/report/` | 向量与 OCR 指标、统计图、报告统稿 |
| 4 | `src/quant_vision/`、`src/app/` | 视觉量化、光流图和交互面板 |
| 5 | `scripts/` | 测试图集准备、PPT 脚本与课堂互动 |

各角色从 `main` 拉分支，按功能提交 PR。涉及共享配置、依赖或数据格式的改动，在 PR 中请上下游角色一起审阅。

- [系统架构与数据契约](docs/architecture.md)
- [项目设计与分工方案](docs/AI版传话游戏_项目设计与分工方案.md)
- [五角色同学简明指南](docs/AI版传话游戏_五角色同学简明指南/)
- [五角色 Agent 执行指南](docs/AI版传话游戏_五角色Agent执行指南/)
