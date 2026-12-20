# Agent 07 — 统一关联/子表实验设计

计划：UNIFIED-RELATION-EXPERIMENT-2026-12-18（cplab_exp_01，designed_not_authorized，未执行）

交付物：
- unified-relation-experiment.json — 统一计划（模型/字段、27 实验组、20 需求、15 缺口、去重、计数、门禁）
- relation-request-bodies.json — 51 个操作完整候选请求体（5 模型 + 29 属性 + 16 保存 + 1 只读导出）+ 7 组只读确认 + 6 组回读计划
- relation-acceptance-matrix.json — 20 需求 → 131 断言 + 四类 eteams 明细证据
- readonly-api-gaps.md — GAP-01..15 与最小确认查询 RQ-01..07
- report.md — 总结报告
- _manifest.json — 文件大小/SHA-256/摘要

核心结论：
- 5 虚构模型：lab_rel_contract / lab_rel_pay / lab_rel_bpay / lab_rel_invoice / lab_rel_refund
- 主表反向关联 C1/C3 用 90 fieldCode=来源主表 80 字段；子表字段反向 C2 用 90 fieldCode 候选 lab_rel_bpl_contract（needs_api_discovery）
- 泛微四类 SubTableControl 不映射普通 201；用 90 跨表候选；C4 退款记录 needs_dependency
- conditions 等无非空样本 → 不写猜测值；运行时全部 not_verified
