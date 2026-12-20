# eteams-research —— 泛微 e-teams 源端配置研究与自动化采集

最后更新：2026-12-18（Asia/Shanghai）

## 角色与分工
- 本项目只负责**泛微 e-teams 源端**配置研究、全量采集与自动化工具链。不负责奥哲云枢配置修改、实验室建设或迁移包生成。
- 主智能体（Lead）：协调、证据审核、根目录索引（TASKS/PROGRESS/EVIDENCE_INDEX/VALIDATION_MATRIX/CHANGELOG）、`knowledge-base/`、`source-ir/`、`tools/`、`reports/` 与最终交付。
- 六个子智能体：仅写各自目录 `agents/<NN-name>/`（见 RESEARCH_BRIEF.md §6）。共享资料 `../eteams-form-export/`、`../eteams-workflow-export/`、桌面 `泛微/` 为只读证据，不得修改。

## 恢复顺序（新会话先读）
1. `RESEARCH_BRIEF.md` 2. `TASKS.json` 3. `PROGRESS.json` 4. `EVIDENCE_INDEX.json` 5. `VALIDATION_MATRIX.json` 6. `CHANGELOG.md` 7. 各 `agents/*/report.md` 与 `_status.json`。

## 安全边界（硬约束）
- 本轮只允许读取泛微平台配置并写本地研究成果。禁止：修改/保存/发布/删除表单与流程、修改业务数据、修改组织权限、触发真实审批、发送通知、采集历史业务数据、导出 Cookie/Token/密码/登录凭据、操作奥哲云枢平台。
- 真实只读 API 一律经 `tools/eteams_api.mjs`（文件锁 + 串行 + 限速 + 写接口白名单拦截 + 原始响应落盘 + 调用日志 `logs/api-calls.jsonl`）。
- 需要写配置才能验证的属性记为待实验项，不自行执行。
- 个人信息脱敏：仅保留 ID/类型/数量，不写姓名等直接标识（原始证据文件除外，且仅在本地 evidence）。

## 验证等级
`static_verified` / `api_verified` / `sample_verified` / `cross_sample_verified` / `inferred` / `needs_dependency` / `not_verified`。禁止将推断标为已验证。

## 目录
- `agents/01-controls…06-automation/`：子智能体工作区与交付物
- `knowledge-base/`：最终源端知识库（规范、注册表、样本、限制）
- `source-ir/`：源端标准化中间模型（schema 与示例）
- `tools/`：网关、复核与汇总脚本
- `evidence/`：基线复核与经网关采集的原始响应（`evidence/api-calls/`）
- `tests/` `logs/` `reports/`
