# tests

工具链离线测试位于 `agents/06-automation/tests/run_tests.py`，本目录保留其运行结果副本：

- `RESULTS.json` / `RESULTS.md`：12/12 通过（无任何平台写请求）。
- 运行方式：`cd agents/06-automation && python tests/run_tests.py`
- 覆盖：写接口硬拒绝、IF 网关请求只读校验、老版合同台账 Source IR（38 字段 + 4 关联子表展示面板）、新版表单 IR、批量样本 IR、66 流程 IR 结构校验、快照/差异、文档字段差异、断点续跑计划、引用完整性与敏感信息扫描、既有采集验收（180/180 原始与标准化覆盖 100%）、180 raw 全量标准化重放（old 63 / new 117，0 失败）。
