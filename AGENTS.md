> **当前状态（2026-12-19，v3.0.0-alpha）**：用户最新 v3 总指令已在 cplab_exp_01/lab0 给予长期自主实验授权，明确覆盖本文件 §1–10 中旧 pending_authorization/逐项审批口径。当前工程位于 migration-framework/，恢复入口 migration-framework/AGENTS.md 与 reports/FINAL_REPORT.md。以下 §1–10 仅作历史证据保留；不得据其旧授权状态阻止实验。

# 奥哲云枢 8.6.51 全功能研究与自动化迁移工程 — 接管规范

最后更新：2026-12-18T09:40:50.707Z（UTC；本地 Asia/Shanghai）

## 1. 项目与当前轮
- 工作区根：D:\奥哲迁移\自动化；核心目录：cloudpivot-export；知识库/实验目录：cloudpivot-export\lab-automation。
- 当前轮：只读接管研究、知识库与后续批量实验设计。禁止修改平台、调用配置写接口、发布、删除、真实审批或通知。
- 后续平台写入只能用于 cplab_exp_01（云枢全功能实验室，namespace lab0）且须由 Leader 汇总精确清单并取得一次用户批量授权。单属性无需逐一确认。
- 不把 static_verified/sample_verified 冒充 save_verified/export_verified/import_verified/runtime_verified。

## 2. 恢复顺序（新会话先读）
1. 本文件；2. TASKS.json；3. PROGRESS.json；4. EVIDENCE_INDEX.json；5. VALIDATION_MATRIX.json；6. CHANGELOG.md。
7. cloudpivot-export\lab-automation\shared\RESEARCH_BRIEF.md；8. integration\BATCH_EXPERIMENT_MASTER_PLAN.md（若已生成）及六个 agents 目录的 report.md。
9. 关键原始证据：cloudpivot-export\batch1-result\README.md、verification-report.md、batch2-plan.md；research\phase3\completeness-report.md。

## 3. 写域与并发
- Leader 唯一写入：根持久化文件与 cloudpivot-export\lab-automation\{shared,evidence,integration,tools,reports,knowledge-base}。
- 子智能体：agent-01-controls、agent-02-relations、agent-03-forms、agent-04-workflows、agent-05-rules-views、agent-06-automation，各自只能写 agents/<编号>/，共享原始资料只读。
- 不并发操作同一浏览器页或同一云枢模型。本轮 Chrome DevTools MCP list_pages 超时；本轮不要用浏览器或网络 API 采集。
- 2026-12-18 17:35 左右发现 eteams-form-export/raw 被外部采集器持续写入；六个子智能体均确认非自己启动。该目录本轮视为可变外部证据，不修改、不中断、不把中途数量当最终完整度。

## 4. 原始证据不可变与脱敏
- 禁止覆盖、移动、删除已有原始证据；新增研究只写 lab-automation。
- 不将登录凭据、Token、Cookie、认证请求头写入报告、索引或知识库。引用原始响应时避免整段复制认证信息。
- 外部原始泛微成果位于 C:\Users\imac\Desktop\泛微\（合同台账、13表单依赖、66流程）；只读引用，不复制整个目录。

## 5. 统一验证状态
仅使用：static_verified、sample_verified、save_verified、export_verified、import_verified、runtime_verified、needs_dependency、not_verified。
每个配置记录应含：配置名称、配置类型、JSON路径、数据类型、默认值、可选值、依赖资源、API接口、原生ZIP存储位置、证据文件、当前验证状态、尚未验证的内容。

## 6. 证据链优先级
前端 JS / Schema / 默认值（静态） → 真实 API 请求响应（样本） → 原生 ZIP（样本/导出） → 配置差分 → 后续草稿保存回读 → 后续导出/重导入/运行时。
当前只有 Batch1 特定草稿保存回读与导出已通过 39/39 自动检查；表单 published=false，运行时未验证，没有 import_verified 或 runtime_verified 结论。

## 7. 当前已确认基线（需以文件复核）
- 51 个 schema 共 1163 项属性实例、188 个不同属性名；目录 47 + 注册表补充 3 = 50 控件（以 Agent 01 产物为准）。
- Batch1 实际只写入 2 次：创建 lab_f_sheet（含 2 子列）与保存默认表单草稿 1 次；after-batch1.zip 为草稿态，SHA-256 7eb1cf0a…。
- 地址池应用 wef_3155597513032468371 的 phase3 采集：45 只读 GET + 1 只读 ZIP；动作流未发现不等于平台不存在。
- 泛微：66 个 workflow JSON；合同台账主表 + 13 表单依赖；实际原始路径见 EVIDENCE_INDEX.json。

## 8. 批量实验原则
- 同类控件批量创建；基准配置 vs 单变量差异配置；一次保存多个实验字段；一次导出完整实验应用；自动 JSON 差分与验收。
- 不在已授权前执行任何写入；统一清单（integration/BATCH_EXPERIMENT_MASTER_PLAN.*）须列目标应用、资源、预计写入/导出次数、单变量断言、依赖、回滚/停止条件。
- 实验只能 cplab_exp_01，不得动现有业务应用，不得发布/删除/通知/真实审批。


## 9. 2026-12-18 接管轮最终状态
- 六个子智能体已实际同时启动（并发6/6），但全部在最终回复前遇 QUOTA HTTP 429；未交付最终消息。Leader 将六个任务接回并完成正式交付，共享任务板 task-1…task-6 均已 completed、owner=lead。
- 六模块必需交付 41 文件已通过验收（34 JSON 可解析）；验收见 cloudpivot-export\lab-automation\integration\MODULE_ACCEPTANCE.json。
- 统一批量实验清单：cloudpivot-export\lab-automation\integration\BATCH_EXPERIMENT_MASTER_PLAN.json/.md；27 来源批次，status=designed_not_authorized，executed=false；尚未获得用户批量授权。
- 下一步：用户审阅统一清单并一次批量授权后，先本地 dry-run，再仅对 cplab_exp_01 执行；未授权前不得写入。
- 本轮没有 import_verified / runtime_verified 结论；Batch1 仍只证明特定草稿保存与导出。


## 10. 2026-12-18 第二轮 — 目标端实验准备（待授权）
- 本轮最多2并发：agent-07-relations-exp（task-7，统一关联/子表实验设计）与 agent-08-api-discovery（task-8，WF-0/FORM-5/RV-3 只读研究）均已完成。
- 统一关联设计：agents/07-relation-experiment/；51来源操作=50配置写+1只读导出（5模型+29属性+16表单保存）。
- 最终授权清单：integration/NEXT_EXECUTION_PLAN.json/.md。归一化后52个配置写操作（含 WF0-CREATE/WF0-UPDATE 最小流程基线）+1只读导出；planSha256=a765d2cf75fef0da978b415de9f488c58b2126149e71f3be14bf09f71f34fe83。状态 designed_not_authorized；未授权，未执行。
- 授权前必须读 integration/NEXT_EXECUTION_PLAN_VALIDATION.json 与 planSha256；执行器在 agents/06-automation/experiment-runner.py + tools/authorized_executor.py（授权门禁/拓扑/冲突/hydration/readback/ledger/续跑）+ tools/snapshot_zip.py（快照/ZIP导出差分）。
- 本轮实际仅只读：15次GET（5次初始401、10成功）；0写。
- 被排除：FORM-5、RV-3、非空 conditions/searchFormula/queryDataRange/sheetFiters、B2-5非关联属性、publish/delete/通知/真实审批、运行时业务数据测试。
- 读取到 workflowDesign chunk 95383（只读），补强 WF0-UPDATE 的 setWorkflowDataForAjax 证据；仍未 save_verified。


## 11. v3.0.0-alpha 执行结果（2026-12-19）
- 已建 migration-framework：21 类 Source IR、157 表单/66 流程全量、15 映射库、公式 AST、60 安全测试、19关联明细（含合同台账4）、Durable PlanExecutor、CDP Transport、CLI、ZIP export 验证。
- 已将原 52 项计划审计并改为 53 项 v2（sha f405c1c8…4c4b）；cplab_exp_01 实测 53/53 完成，32/32 post-run checks；另4条默认查询已配置为源端六列并回读一致。app publish 最终成功：7/7 模型、7/7 表单、1/1 流程 published（需先 bizproperty/publish lab_rel_pay 20/20 字段解决 ownerDeptQueryCode 列错误）。
- 证据：migration-framework/reports/LIVE_EXPERIMENT_VERIFICATION.json、experiments/NEXT_EXECUTION_PLAN_v2.json、artifacts/runs/RUN-20261219-0004-V2-REL/。
- 仍未做 L5 import / L7 runtime / L8 business equivalence；安全重放修复后 53/53，新增设计态 workflow 与子表 schema 证据回归。SecurityGate 尚未前置到 PlanExecutor（实测由 PlanExecutor preflight 保护）。版本保持 v3.0.0-alpha。
