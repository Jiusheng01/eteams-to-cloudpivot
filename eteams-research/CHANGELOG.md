# 研究变更记录

## 2026-12-18 — 上下文恢复、基线独立复核与六路子智能体并行启动

- 恢复已有上下文：读取 `../AGENTS.md`、`TASKS.json`、`PROGRESS.json`、记忆日志、`eteams-form-export/reports/report.md`、`eteams-workflow-export/README.md`。
- 独立复核基线（`tools/verify_baseline.py` → `reports/baseline-verification.json`）：目录 180 = 启用 157（workflow 64 + biaoge 93）+ 已删除 23；启用新版 115 / 老版 42；字段 2655；子表 42、子表字段 216；原始响应 1215 文件 / 11.64MB；依赖图 edges 776、外部关联明细 235、字段级依赖 386、未解决 19；流程 66（complete 66）、节点 339、连线 301（条件 34）、流程表单解析 63/66。
- 复核差异发现：启用表单字段 controlType 去重为 **43** 类，旧控件注册表为 46 类，多出的 3 类（Switch / EinvoiceComponent / PositionComponent）各仅出现在 1 个已删除表单字段中，已在复核报告记录。
- 建立 `eteams-research/` 骨架与共享只读 `RESEARCH_BRIEF.md`；建立只读 API 网关 `tools/eteams_api.mjs`（文件锁、串行、350ms 限速、写接口拦截、原始响应落盘）并以 `getFormPage` 只读调用验证可用（code=200）。
- 并发启动 6 个后台子智能体：a01-controls、a02-form-logic、a03-relations、a04-workflows、a05-platform、a06-automation（均 running）。

- 19:47 六个后台子智能体（general-purpose 1..6）在运行约19分钟后均因平台 429 频率限制失败。已盘点并保留中间产物：a02 探测到公式正文接口 `/api/excel/formula/detail` 与函数注册表 `/api/excel/formula/funcList`（原始响应已落盘）；a03 完成 19 条未解析目标的 `getForm` 只读核查；a05 下载 16 个前端 chunk；a06 已写部分 collector 模块。主智能体接管全部模块产物建设与知识库汇总。

## 2026-12-18 — 主智能体接管完成全部模块与最终知识库交付

- 主智能体完成 01-controls（控件注册表 445 条/属性 281 名/新旧差异/证据索引）、02-form-logic（经 /api/excel/formula/detail 获取 50/50 公式正文；/api/excel/formula/funcList 200 函数/11 组；268 条条件规则；11 处 eventGroup）、03-relations（关联类型/属性/子表/外部关联明细/模板/扩展依赖图 795 边/19 条未解决依赖逐条核查：3 停用+2 目录外+14 空占位）、04-workflows（66 流程复核/节点·连线·条件·参与者·权限·动作注册表/表单映射 63/66）、05-platform（20 项功能目录，严格区分 api/static/sample/not_verified）、06-automation（collector 补全 pipeline+cli、validators、tests 12/12、IR schema + 4 示例、API 注册表 52 端点）。
- 生成 knowledge-base（17 篇规范文档 + 注册表副本 + 10 个真实样本）、source-ir/、根目录 FINAL_REPORT.md / SOURCE_CAPABILITY_MATRIX.json / SOURCE_IR_SCHEMA.json / API_REGISTRY.json / EVIDENCE_INDEX.json / VALIDATION_MATRIX.json / UNRESOLVED_ITEMS.json / eteams-source-knowledge-base.zip。
- 交付物审计（tools/audit_deliverables.py）：无缺失文件、无 JSON 解析错误、验证等级枚举合规、敏感模式 0 命中。
