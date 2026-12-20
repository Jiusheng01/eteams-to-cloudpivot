# migration-framework AGENTS（维护者规范）

状态：v3.0.0-alpha，2026-12-19。用户 2026-12-18 v3.0.0-alpha 长期授权已覆盖旧 pending_authorization；只对 cplab_exp_01/lab0 实验应用可写，正式业务只读。

恢复顺序：reports/FINAL_REPORT.md → reports/LIVE_EXPERIMENT_VERIFICATION.json → experiments/PLAN_VALIDATION.json → reports/SECURITY_REPLAY.json → reports/CAPABILITY_MATRIX.json → VALIDATION_MATRIX.json → EXPERIMENT_LEDGER.json。

硬规则：
1. 不得将 L3 草稿保存冒充 L4 导出、L5 导入、L6 发布、L7 运行时或 L8 业务等价。未知/不支持/阻塞不算成功。
2. 写平台必须写 cplab_exp_01；先读回真实资源目录/归属，再 hash 绑定授权，再 payload guard，再写，再回读，失败即停、不盲重试。正式应用与全局配置永不写。
3. 不保存 Token/Cookie/密码或认证请求头。使用当前 Chrome 会话的 CDP 同源 fetch，token 只在内存。
4. 原始资料只读。新实验证据放 artifacts/runs/<runId>；历史 NEXT_EXECUTION_PLAN.json 不得改。
5. SecurityGate 重放已 53/53，但它是 post-run replay；任何新的平台写前必须把 SecurityGate 前置接入 PlanExecutor。wf0 设计态通知字段作为 dormant config 有专门测试，外部回调仍拒绝。
6. 关键转换规则改变后必须跑 tools/run_tests_and_report.py；不得用 README 宣称未实现命令可用。
7. 本框架可独立运行，不调用 LLM 作为确定性转换/执行必需依赖。
