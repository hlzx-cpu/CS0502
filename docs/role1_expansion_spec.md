# 角色一实验扩量需求规格说明

本文档定义角色一（静态图像传递管线与提示词详略对照）在现有归档基础上的扩量目标、配置变更、执行方式与验收标准。

## 1. 扩量目标与新增规模

为使四组静态图像实验在相同样本集上具备完整的配对统计检验能力，同时量化同一模型组合在独立重复运行下的随机方差，角色一需在保留全部已有归档的前提下完成三项扩量：

| 实验组 | 原规模（样本 × 传递轮数） | 扩量后总规模 | 本次新增传递轮数 | 归档路径 |
| --- | --- | --- | ---: | --- |
| `exp1_baseline` | 16 × 5（80 轮） | 32 × 5（160 轮） | 80 轮（四类 `05–08`） | `runs/exp1_baseline/` |
| `exp2_short_prompt` | 8 × 5（40 轮） | 32 × 5（160 轮） | 120 轮（四类 `03–08`） | `runs/exp2_short_prompt/` |
| `exp1_rep2` | 无 | 8 × 5（40 轮） | 40 轮（四类 `01–02`） | `runs/exp1_rep2/` |
| `exp1_rep3` | 无 | 8 × 5（40 轮） | 40 轮（四类 `01–02`） | `runs/exp1_rep3/` |
| 合计 | 120 轮 | 400 轮 | 280 轮 | — |

扩量完成后，角色一累计产出 400 个传递轮次（含第 0 轮共 480 条图像记录）。

## 2. 前置条件与新增原始图片规格

开工前需先从交大云盘 `assets/images/` 同步全部 32 张正式原图及更新后的 `assets/image_manifest.csv`。新增的 16 张原图（四类各 `05` 至 `08`）须满足以下命名与内容要求：

- `assets/images/photo/photo_05.png` 至 `photo_08.png`：实拍照片；其中至少 2 张包含清晰可读的中文招牌、路牌或书籍封面文字，用于补足照片类别的字符识别有效样本数。
- `assets/images/comic/comic_05.png` 至 `comic_08.png`：漫画插画；4 张均包含清晰简短的中文对白气泡，用于补足漫画类别的字符识别有效样本数。
- `assets/images/poster/poster_05.png` 至 `poster_08.png`：平面宣传海报；每张均包含具体日期、时间、地点或主题标题文字。
- `assets/images/chart/chart_05.png` 至 `chart_08.png`：数据统计图表（柱状图、折线图、饼图或散点图）；每张均包含清晰的坐标轴标签、刻度与数据标注。

## 3. 配置变更与代码兼容性

`src/image_pipeline/config.py` 已支持 `{category}_[0-9]{2}` 样本命名及符合 `[a-z0-9][a-z0-9_-]*` 规则的实验编号；`src/image_pipeline/runner.py` 的 `_experiment_parameters()` 校验仅核对模型、提示词与生成参数，不含样本列表。因此本次扩量无需修改 `src/image_pipeline/` 源代码，仅变更四份 YAML 配置文件：

1. 更新 `configs/exp1_baseline.yaml`：保持 `rounds`、模型标识及系统与用户提示词不变，在 `samples` 中追加四类 `05` 至 `08` 共 16 条路径，总计 32 个样本。
2. 更新 `configs/exp2_short_prompt.yaml`：保持 `rounds`、模型标识、30 字符上限提示词不变，在 `samples` 中追加四类 `03` 至 `08` 共 24 条路径，总计 32 个样本。
3. 新建 `configs/exp1_rep2.yaml`：复制 `configs/exp1_baseline.yaml` 的全部参数与提示词，仅将 `exp_id` 设为 `"exp1_rep2"`，并将 `samples` 限定为四类 `01`、`02` 共 8 张配对原图。
4. 新建 `configs/exp1_rep3.yaml`：与 `configs/exp1_rep2.yaml` 相同，仅将 `exp_id` 设为 `"exp1_rep3"`。

## 4. 执行顺序与校验命令

`exp3a_vlm_terra` 与 `exp3b_t2i_flux` 在运行时会校验 `configs/exp1_baseline.yaml` 的样本列表及 `runs/exp1_baseline/<sample_id>/round_00/image.png`。角色一须优先完成 `exp1_baseline` 扩量并将配置提交合并至 `main`、将 `runs/exp1_baseline/` 上传交大云盘，再由角色二运行同级模型对照。

已有 `runs/exp1_baseline/` 与 `runs/exp2_short_prompt/` 归档目录保留原样，程序自动跳过已验收的连续轮次。在仓库根目录执行：

```sh
uv run --locked python -m src.image_pipeline.cli --config configs/exp1_baseline.yaml
uv run --locked python -m src.image_pipeline.cli --config configs/exp1_baseline.yaml --verify

uv run --locked python -m src.image_pipeline.cli --config configs/exp2_short_prompt.yaml
uv run --locked python -m src.image_pipeline.cli --config configs/exp2_short_prompt.yaml --verify

uv run --locked python -m src.image_pipeline.cli --config configs/exp1_rep2.yaml
uv run --locked python -m src.image_pipeline.cli --config configs/exp1_rep2.yaml --verify

uv run --locked python -m src.image_pipeline.cli --config configs/exp1_rep3.yaml
uv run --locked python -m src.image_pipeline.cli --config configs/exp1_rep3.yaml --verify
```

## 5. 验收标准与交接约定

1. 四组实验的 `--verify` 命令全部返回退出码 `0`：预期归档记录数分别为 `exp1_baseline` 192 条（32 × 6）、`exp2_short_prompt` 192 条（32 × 6）、`exp1_rep2` 48 条（8 × 6）、`exp1_rep3` 48 条（8 × 6），均含第 0 轮。
2. 四组实验各共享样本的第 0 轮 `image.png` 与 `assets/images/` 对应正式原图逐字节一致；每轮 `metadata.json` 严格满足 14 字段契约；`exp2_short_prompt` 全部 160 个生成轮次的描述均符合 30 字符上限。
3. 每个实验目录根目录保留对应的 `experiment_config.json`。
4. **GitHub 交接**：将更新后的 `configs/exp1_baseline.yaml`、`configs/exp2_short_prompt.yaml` 与新增的 `configs/exp1_rep2.yaml`、`configs/exp1_rep3.yaml` 通过任务分支提交 PR 并合入 `main`。
5. **交大云盘交接**：将 `runs/exp1_baseline/`、`runs/exp2_short_prompt/`、`runs/exp1_rep2/`、`runs/exp1_rep3/` 同步至团队协作空间同名目录，通知角色二、角色三和角色四拉取。
