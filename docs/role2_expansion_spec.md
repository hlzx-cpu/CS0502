# 角色二实验扩量需求规格说明

本文档定义角色二（同级图像模型对照实验与动作短视频传递管线）在现有归档基础上的扩量目标、代码与配置改造点、执行方式与验收标准。

## 1. 扩量目标与新增规模

为使同级理解模型对照与同级生成模型对照覆盖全部 32 张静态配对原图，并将动作短视频的样本规模扩大至 8 段、传递深度统一延长至 5 轮（与静态图像同轴比较），角色二需在保留全部已有归档的前提下完成以下扩量：

| 实验组 | 原规模（样本 × 传递轮数） | 扩量后总规模 | 本次新增传递轮数 | 归档路径 |
| --- | --- | --- | ---: | --- |
| `exp3a_vlm_terra` | 8 × 5（40 轮） | 32 × 5（160 轮） | 120 轮（四类 `03–08`） | `runs/exp3a_vlm_terra/` |
| `exp3b_t2i_flux` | 8 × 5（40 轮） | 32 × 5（160 轮） | 120 轮（四类 `03–08`） | `runs/exp3b_t2i_flux/` |
| `exp4_video` | 4 × 3（12 轮） | 8 × 5（40 轮） | 28 轮（原 4 段补第 4–5 轮 + 新 4 段跑第 1–5 轮） | `runs/exp4_video/` |
| 合计 | 80 轮图像 + 12 轮视频 | 320 轮图像 + 40 轮视频 | 240 轮图像 + 28 轮视频 | — |

人工失真归因表 `outputs/tables/error_attribution.csv` 保留现有 81 条完整记录即可，无需对全部新增样本逐条标注；若在新增样本中出现代表性失真或幻觉放大事件，可按既有表头规范补充追加。

## 2. 前置条件与新增原始短视频规格

1. **静态图像对照前置依赖**：运行 `exp3a_vlm_terra` 与 `exp3b_t2i_flux` 的新增样本（四类 `03` 至 `08`）前，需先从交大云盘同步全部 32 张正式原图至 `assets/images/`、拉取角色一已更新的 `configs/exp1_baseline.yaml` 并同步 `runs/exp1_baseline/`（确保全部 32 个样本的第 0 轮 `image.png` 与 `experiment_config.json` 就位）。
2. **新增 4 段动作短视频规格**：采集或选取 4 段固定机位、背景简洁、单人清晰动作的原始短视频，经 `src/video_pipeline/prepare_videos.py` 统一标准化为 4 秒、1280 × 720、24 帧每秒、96 帧且体积不超过 10 MB 的 H.264 编码 MP4 文件，放入 `assets/videos/` 并同步至交大云盘。优先采用横屏 16:9 拍摄，避免裁切补边。建议编号与动作类型如下：
   - `assets/videos/action_05_clap.mp4`：双手在胸前鼓掌后放下。
   - `assets/videos/action_06_raise_hands.mp4`：双手由身侧高举过头顶后回落。
   - `assets/videos/action_07_open_book.mp4`：拿起桌上的书本翻开查看后合上。
   - `assets/videos/action_08_turn_head.mp4`：面向镜头先向左转头、再向右转头并回正。

## 3. 代码改造与配置变更清单

当前 `src/video_pipeline/` 中存在针对前期小规模样本的硬编码限制，扩量运行前须先完成以下四处代码调整与三份配置文件更新，并补充对应单元测试：

### 3.1 代码修改点

1. `src/video_pipeline/archive.py` 第 121 行：将静态图像样本正则 `rf"{category}_0[12]\.png"` 放宽为 `rf"{category}_[0-9]{{2}}\.png"`，允许读取 `01` 至 `08` 编号样本。
2. `src/video_pipeline/archive.py` 第 91 行与第 193 行：将视频实验最大允许传递轮数由 `3` 调整为 `5`（`1 <= rounds <= 5` 与 `number > 5`）。
3. `src/video_pipeline/archive.py` 第 18 行与第 114 行：将 `VIDEO_SAMPLES` 扩展为包含全部 8 段视频编号，或改为按 `re.fullmatch(r"action_[0-9]{2}_[a-z0-9_]+", asset.stem)` 校验视频样本名。
4. `src/video_pipeline/frame_input.py` 第 14 行：若新增视频中有竖屏录制且经过左右黑边补齐的素材，将其样本名加入 `PORTRAIT_SAMPLES`；横屏原片保持不裁切。

### 3.2 配置文件修改点

1. 更新 `configs/exp3a_vlm_terra.yaml`：保持 `rounds: 5`、模型标识与详细提示词逐字不变，在 `samples` 中追加四类 `03` 至 `08` 共 24 条路径，总计 32 个样本。
2. 更新 `configs/exp3b_t2i_flux.yaml`：保持 `rounds: 5`、模型标识与详细提示词逐字不变，在 `samples` 中追加四类 `03` 至 `08` 共 24 条路径，总计 32 个样本。
3. 更新 `configs/exp4_video.yaml`：将 `rounds` 由 `3` 修改为 `5`，保持 `describer`、`generator`、`thinking_level: "high"` 与提示词不变，在 `samples` 中追加 `action_05` 至 `action_08` 四条路径，总计 8 个视频样本。

## 4. 执行方式与校验命令

已有 `runs/exp3a_vlm_terra/`、`runs/exp3b_t2i_flux/` 与 `runs/exp4_video/` 归档目录保留原样，续跑时保持与原批次一致的中转站地址配置（若更换中转站，按既有快照规范核对或使用新归档目录后合并验证）。视频实验继续使用每秒 4 帧并保留末帧的 17 帧带时标抽帧拼图方案输入 `gemini-4-hydrogen`，再将原样中文描述交由 `wan-3.0` 生成下一轮视频。

```sh
# 1. 运行代码与归档规则单元测试
uv run --locked --group dev --group video pytest tests/test_video_pipeline.py tests/test_video_frame_input.py

# 2. 同级图像模型对照续跑与离线验收
uv run --locked --group video python -m src.image_pipeline.cli --config configs/exp3a_vlm_terra.yaml --baseline-runs runs
uv run --locked --group video python -m src.image_pipeline.cli --config configs/exp3a_vlm_terra.yaml --baseline-runs runs --verify

uv run --locked --group video python -m src.image_pipeline.cli --config configs/exp3b_t2i_flux.yaml --baseline-runs runs
uv run --locked --group video python -m src.image_pipeline.cli --config configs/exp3b_t2i_flux.yaml --baseline-runs runs --verify

# 3. 动作短视频 8 样本 × 5 轮抽帧版执行与离线验收（按当前角色二正式抽帧流程执行后校验）
uv run --locked --group video python -m src.video_pipeline.video_runner --config configs/exp4_video.yaml --runs-dir runs --verify
```

## 5. 验收标准与交接约定

1. 全部单元测试与离线 `--verify` 验收返回退出码 `0`：预期归档记录数分别为 `exp3a_vlm_terra` 192 条（32 × 6）、`exp3b_t2i_flux` 192 条（32 × 6）、`exp4_video` 48 条（8 × 6），均含第 0 轮。
2. `exp3a_vlm_terra` 与 `exp3b_t2i_flux` 全部 32 个样本的第 0 轮 `image.png` 与 `runs/exp1_baseline/` 对应第 0 轮逐字节一致；每轮 `metadata.json` 满足 14 字段契约且各实验根目录保留 `experiment_config.json`。
3. `exp4_video` 每轮均保存可完整解码的 `video.mp4`、`description.txt` 与 `metadata.json`，同时留存对应的抽帧拼图与采样时间记录供抽查核对。
4. **GitHub 交接**：将 `src/video_pipeline/` 改造代码、新增单元测试及更新后的三份 YAML 配置通过任务分支提交 PR 并合入 `main`（通过 `Ruff (changed Python files)` 检查）。
5. **交大云盘交接**：将新增 4 段标准化原片同步至 `assets/videos/`，将完整的 `runs/exp3a_vlm_terra/`、`runs/exp3b_t2i_flux/`、`runs/exp4_video/` 同步至团队协作空间同名目录，通知角色三和角色四拉取重算。
