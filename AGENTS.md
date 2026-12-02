# CS0502 仓库协作约定

- 开工前阅读 `README.md`、`docs/architecture.md` 和当前角色的 Agent 指南。
- 组员及各自的 Agent 从最新 `main` 新建任务分支，按角色范围开发和验证。在任务分支提交、推送，再向 `main` 提交 PR。
- `main` 通过 PR 合并更新。组员及其 Agent 禁止直接向 `main` 提交、推送或合并 PR。组长负责统筹，组长授权的主 Agent 负责集中审阅与执行合并。
- Python 改动暂存后用 `uvx pre-commit run` 检查。Ruff 写回文件后，核对差异并重新暂存再提交。
- PR 写明负责角色、改动范围、已完成的验证和待交接事项。共享配置、依赖或数据契约的改动请受影响的上下游角色审阅。
