# eteams-to-cloudpivot v3.0.0-alpha

泛微 e-teams → 奥哲云枢 8.6.51 的确定性迁移框架。当前是 **alpha**：源端 IR 与静态映射较完整；目标端仅在授权实验应用 cplab_exp_01 做了有限草稿保存/导出验证，**未做 import、runtime、业务等价性验证**。

## 安装与运行

需要 Python 3.11+，无第三方依赖（JSON Schema 子集验证器随包提供）。

~~~powershell
cd D:/奥哲迁移/自动化/migration-framework
python -m pip install -e .
eteams-migrate --help
eteams-migrate inventory --json
eteams-migrate validate --source-ir
eteams-migrate dependencies --form-id 7962678682880711187 --json
eteams-migrate inspect-target --snapshot artifacts/runs/RUN-20261219-0004-V2-REL/final.json
eteams-migrate plan --form-id 7962678682880711187 --with-dependencies --out artifacts/sample-plan.json
eteams-migrate convert --plan artifacts/sample-plan.json --out artifacts/sample-target-candidates.json
eteams-migrate diff --expected expected.json --actual actual.json
eteams-migrate repair --diff a-diff.json --dry-run
eteams-migrate experiment verify
~~~

已实现并有 smoke 证据的命令：inventory、validate --source-ir、dependencies、inspect-target、plan、convert、build（离线 cloudpivot-zip 结构包）、diff、repair --dry-run、apply --dry-run、experiment verify/report/discover/plan。正式 apply 默认 dry-run；真实写只通过 experiments/run_live_execution.py + 哈希绑定授权文件执行。未实现的 experiment run/cleanup 会 fail-closed，不在本文档虚构为已支持。

全量重建 Source IR（约半分钟）：

~~~powershell
$env:PYTHONPATH='src'
python -m eteams_to_cloudpivot.normalizers.build
python tools/run_tests_and_report.py
python tools/build_v3_reports.py
~~~

## 目录

- src/eteams_to_cloudpivot/{ir,normalizers,collectors}: Source IR v3（21 对象类型）
- src/eteams_to_cloudpivot/{mappings,converters}: 15 个映射 JSON 与确定性公式 AST/候选转换
- src/eteams_to_cloudpivot/{adapters,executors}: Chrome CDP 同源 Transport 与 durable PlanExecutor
- src/eteams_to_cloudpivot/security: 7 个安全模块 + SecurityGate（60 tests）
- src/eteams_to_cloudpivot/{builders,planners,reconciliation,validators}: ZIP、DAG、diff/repair、schema 验证
- artifacts/source-ir: 157 表单 + 66 流程全量 Source IR（manifest/index/deleted）
- experiments: 53-op 修正版 v2 计划、审计、授权、实测验证与补充发布计划
- reports: 覆盖率、安全、测试、最终报告；knowledge-base: machine-readable 功能目录
- research: ASSET_INVENTORY、能力审计、研究缺口
- legacy/v2.2.5: 保留并回放历史 Skill（57 文件，58 Python + 18 Node 离线测试）

## 安全边界

固定实验应用 cplab_exp_01（namespace lab0）。Scope 由真实资源目录回读证明，不靠 lab_ 前缀。正式应用只读。Token 仅存在当前 Chrome 页面 localStorage，由工具内存读取，不写日志/包。没有真实员工通知、真实审批或真实业务数据操作。

## 实测摘要

- 53/53 个 v2 修正版操作成功：6 模型、29 字段、5 表单草稿、11 个统计状态转换、最小 3 节点/2 边流程草稿；32/32 独立 post-run 检查通过。Source IR 已恢复 19 个关联明细面板（含合同台账 4 个）；4 个实验默认查询各精确配置 6 个源端显示列并回读一致。
- app publish 最终成功：7/7 数据模型、7/7 表单、1/1 流程（lab_wf0_min）已发布；另已通过 143 项测试。
- 43,009 字节原生导出 ZIP 与 API 回读一致；无导入。
- 测试 143/143（unit 66、security 60、regression 17）；v2.2.5 历史 58/58 + Node 18/18。
- 未通过/未测：L5、L7、L8；33/50 公式 unsupported；19 条 unresolved source dependency；安全重放 53/53（已补设计态豁免+子表schema证据）。
完整结论与限制必须阅读 reports/FINAL_REPORT.md 和 reports/UNSUPPORTED_FEATURES.md。