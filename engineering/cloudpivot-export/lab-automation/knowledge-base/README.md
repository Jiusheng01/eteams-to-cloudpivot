# 云枢 8.6.51 迁移配置知识库入口

先读 `INDEX.json`。它是六个模块与根级验证/证据/实验清单的入口，不重复存储原始证据。

## 使用顺序
1. 根 `AGENTS.md` 的边界与恢复顺序；2. `PROGRESS.json`/`TASKS.json`；3. 本目录 `INDEX.json`；4. 按问题查 agents 模块 JSON；5. 未验证项看 `VALIDATION_MATRIX.json`；6. 后续写入看 `integration/BATCH_EXPERIMENT_MASTER_PLAN.md`（未授权，未执行）。

## 重要边界
- 没有 `runtime_verified` 或 `import_verified` 结论。
- Batch1 仅证明特定草稿控件保存/回读和 ZIP 导出；表单 published=false。
- 所有实验写入需用户一次批量授权且只限 cplab_exp_01。

