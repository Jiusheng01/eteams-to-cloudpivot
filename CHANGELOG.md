# 研究变更记录

## 2026-12-18 — DeepSeek Harness 接管与六路并发启动

- 建立 `cloudpivot-export/lab-automation/` 的 agents/shared/evidence/integration/tools/reports/knowledge-base 目录与共享 `RESEARCH_BRIEF.md`。
- 读取并复核已有 Batch1 与 phase3 完整性报告；确认 51 schema=1163 属性实例、188 不同属性名；Batch1 `verification.json` 有 39 项 checks 且 allPassed=true。
- 同时实际启动六个子智能体（并发 6/6）：agent-01-controls、agent-02-relations、agent-03-forms、agent-04-workflows、agent-05-rules-views、agent-06-automation；对应共享任务 task-1…task-6，均 in_progress 且已领取。
- 定位真实泛微原始资料：`C:\Users\imac\Desktop\泛微\eteams-workflow-export`（66 workflows）、`eteams-7962678682880711187`、`eteams-dependency-7962678682880711187`（13 forms）；通知相关子智能体只读使用。
- 创建根目录持久化文件 `AGENTS.md`、`TASKS.json`、`PROGRESS.json`、`VALIDATION_MATRIX.json`、`EVIDENCE_INDEX.json`、`CHANGELOG.md`；生成 `integration/source-inventory.json`。
- 独立只读验收：终端 DSH_TERMINAL_OK 成功；根目录列举/文本读取成功；Chrome DevTools MCP list_pages 返回 REQUEST_TIMEOUT；子智能体 readonly-probe 返回 DSH_SUBAGENT_OK。
- 观察：17:35 左右 `eteams-form-export/raw` 有外部采集器持续写入（约90/180 progress 后继续增长）。六个子智能体均明确否认启动；未中断外部采集，也未把中途计数当最终完整性。
- 边界：本轮无平台写调用、无浏览器/网络 API 调用、无发布、无删除、无真实审批/通知；已有原始证据未修改。

## 2026-12-18 — 配额失败、Leader补全、验收与统一实验清单

- 六个子智能体（agent-01-controls…agent-06-automation）约17:58起先后因 QUOTA HTTP 429 中断，无最终回复；部分保留了探针/工具（尤其 Agent06 的本地工具包）。Leader 于配额失败后将 task-1…task-6 reassign 到 lead，并完成六模块正式交付，共享任务均标 completed。
- 生成 Agent01：50控件注册表、1163属性矩阵、6类创建配方、50节点/34边依赖、B2-0~B2-6计划；标注 1163 含未注册 Label0 的9项。
- 生成 Agent02：80/81/82/90配置、过滤/映射/子表库；确认泛微合同台账4类外部明细是 SubTableControl（跨表展示），非普通可编辑子表201。
- 生成 Agent03：表单行为矩阵、校验/公式/依赖；all_001只有1个公式ABS(8)与1个fillDataItems样本，运行时未验证。
- 生成 Agent04：复算泛微66流程/339节点/301连线/34条件/347操作组/507操作规则/237节点字段权限；云枢地址池5节点0条件样本；建立参与者/条件/字段权限/Workflow映射。
- 生成 Agent05：地址池PC10列/APP1列、7默认业务规则、8 CHECK_RULE数据规则；动作流/计算规则/自动化任务仅needs_dependency；无真实非空查询条件/自定义按钮。
- 完成 Agent06：api-registry（73只读API；写接口16单独排除）、45节点94边依赖图、validation-schema、experiment-runner.py、state_store.py；自测 batch1 27/27、ZIP 17/17、phase3引用30/30、diff断言通过。state_store文件持久化自测受沙箱限制挂起后已终止，不计通过。
- 六模块验收：41必需文件、34有效JSON、约2.17MB，accepted=true。更新 VALIDATION_MATRIX.json（新增合同台账明细与工具自测条目）、EVIDENCE_INDEX.json（新增46个研究产物哈希）、PROGRESS.json、TASKS.json。
- 生成统一批量实验清单（27来源批次，原始估算23–45写入/22–27导出，不可直接相加；FORM-1/2/3重叠可省3–5写入；REL-1与B2-5需字段级去重），validate-plan valid，dry-run writes=0/network=0；未授权、未执行。
- 外部 eteams-form-export 采集结束：total=180 done=175 failed=5；无 catalog/normalized/reports；未由六子智能体启动。

## 2026-12-18 — 第二轮目标端实验准备（最多2并发）

- 2个新子智能体实际同时启动并完成：agent-07-relations-exp（统一关联/子表实验设计）、agent-08-api-discovery（WF-0/FORM-5/RV-3 只读接口研究）；task-7/8 completed。
- 只读CDP：cplab_exp_01 实时快照（仅lab_b1_missing，18属性，无lab_rel_*，无workflow）；all_001关联字段API样本；工作区已验证cdp_eval可读，Chrome DevTools MCP未用于本轮。
- 关联设计：5模型/29属性/16表单保存；27实验组/20需求/131断言。确认90.fieldCode语义与主表/子表字段反向候选；C2/C4及过滤表达式仍needs_dependency；泛微四类SubTableControl不映射201。
- 获取 workflowDesign chunk 95383.5b0229ca.js（只读静态JS）并确认 setWorkflowDataForAjax / POST workflow/update 请求体构造；WF0-CREATE/UPDATE纳入最小流程基线候选；FORM-5、RV-3保持needs_dependency。
- 升级 experiment-runner.py：generate-requests、validate-plan operations、preflight、plan-hash、diff-zip、hydration支持（get_data_plus_overrides / template_with_get_data）、拓扑/冲突/授权门禁、ledger/续跑、失败停止；tools/snapshot_zip.py 增加快照/导出/差分；自测通过（授权门禁、冲突、循环、失败停止、sameZipDiff）。
- 生成 integration/NEXT_EXECUTION_PLAN.json/.md：52写操作（5模型+29属性+16表单保存+2流程基线）+1只读导出；计划 17 hydration GET +99 readback GET +1 export =169内部HTTP；另41只读确认GET。planSha256 a765d2cf…；结构预检通过，无冲突，无授权。
- 本轮实际：15次只读GET（5次401、10次成功），0次平台写。


## 2026-12-19 — v3.0.0-alpha：全量 Source IR、修正计划实测、ZIP导出
- 新增 migration-framework 独立工程；Source IR 157/66，63,733 对象校验 0 错误，50/50 公式正文回填。
- 修正 52 项历史计划为 53 项 v2 并在 cplab_exp_01 执行 53/53；32/32 独立检查通过；app publish 经历 301005 探针数据项、50000 ownerDeptQueryCode 两次失败修复后成功：7/7 模型、7/7 表单、1/1 流程 published；导出 43,009B ZIP。
- 143/143 新测试通过（unit 66/security 60/regression 17）；v2.2.5 归档 58 Python +18 Node 离线回放通过。
- 后续轮次：新增 workflow 设计态掩模与 2 条测试、补子表 schema 允许证据；安全重放 53/53；Source IR 恢复19个关联明细，4个默认查询精确写入源端六显示列并通过回读。SecurityGate 仍未前置接入 PlanExecutor。
- 重要限制：无 import、runtime、business-equivalence 验证；不得称为 v3.0.0 GA。
