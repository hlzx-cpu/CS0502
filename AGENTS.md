# CS0502 仓库协作约定

- 开工前阅读 `README.md`、`docs/architecture.md` 和当前角色的 Agent 指南。
- 组员及各自的 Agent 从最新 `main` 新建任务分支，按角色范围开发和验证。在任务分支提交、推送，再向 `main` 提交 PR。
- `main` 通过 PR 合并更新。组员及其 Agent 禁止直接向 `main` 提交、推送或合并 PR。组长负责统筹，组长授权的主 Agent 负责集中审阅与执行合并。
- 所有开发者及其 Agent 首次在本机仓库运行 `uvx pre-commit install --install-hooks`。Python 改动暂存后用 `uvx pre-commit run` 检查。Ruff 写回文件后，核对差异并重新暂存再提交。
- 发往 `main` 的 PR 必须通过 `Ruff (changed Python files)` 检查。检查失败时由提交者修复并推送更新，合并人核对检查结果后再合并。
- 按职责划分模块。修改内部结构时验证调用入口、文件格式和下游依赖的行为。每个 PR 围绕一个明确目标，格式化改动限于当前任务涉及的文件。
- PR 写明负责角色、改动范围、已完成的验证和待交接事项。共享配置、依赖或数据契约的改动请受影响的上下游角色审阅。
