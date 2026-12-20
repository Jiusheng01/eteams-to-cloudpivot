# DELIVERY — 入职/转正/转岗迁移 ROUND3 最终报告

**版本：v3.0.0-alpha（ROUND3 构建，2026-12-20）**  
**验收：未通过完整迁移闭环；布局与非数据控件 P0 通过独立回读，其余高风险项见正文。**  
**未生成 beta.1 / GA Skill ZIP；不得将本交付视为 L5/L7/L8 通过。**

---

# 泛微 e-teams → 云枢 8.6.51 迁移：ROUND3 全量审计与修复最终对比报告

生成日期：2026-12-20（Asia/Shanghai）  
版本：**v3.0.0-alpha**（不升级 beta/GA；关键门禁未通过）  
最终状态：**布局与非数据控件 P0 修复通过独立回读；全量配置/运行时/导入闭环未通过**。

## 1. 一句话结论

用户指出的《员工离职交接清单》布局/提示/分组/固定业务标签缺失已被通用转换器修复，并扩展到全部五张表单：**220/220 源布局节点映射、18/18 Paragraph 展示控件、61 行（30 个多列行）、91/91 字段实例按唯一 code 绑定、296/296 独立回读检查通过**。  
但全量逐项审计同时发现并如实保留了多个**高风险未通过项**：24 个流程审批节点的 `propertyPermissions` 全为 false、审批人/上级链/退回等语义未等价、Money 语义 unsupported、规则引擎未承载、列表/视图源配置缺失、目标权限基线未知、运行时业务与 L5 原生导入未完成。**不能把本轮称为完整迁移闭环或 L7/L8 验收通过。**

## 2. 范围、基线与证据边界

- 源：泛微 e-teams 应用“入职/转正/转岗”（sourceApplicationId 3027567793048849510），5 表单、91 字段（83 顶层 + 8 子表列）、3 子表、18 Paragraph、108 ColumnPanel、5 审批流程、128 条字段级 dataRule 条目。
- 目标：已存在独立迁移应用 `入职转正转岗迁移验证` / `hr_flow_mig_01` / `hrv1` / appId `35c475854fac4559a39f899fe05347a2`；未重复创建。
- 修复前快照：`closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json`（sha256 `09af20ef…`，32 GET/0 写）。
- 最终回读：`closure/runs/RUN-20261220-HR-R3-AFTER-WF-REPAIR/readback_snapshot.json`（sha256 `682e5e12…`，32 GET/0 写）。
- 源原始证据：`eteams-form-export/raw/forms/workflow/<formId>/{preview.json,fields.json}` 等；只读，未改源。真实审批人姓名保持伪名化；本报告不含凭据或真实人员名。
- 所有结论按静态/回读/发布/运行分级；不将 API 200、发布成功、设计器截图等同于运行时或业务等价。

## 3. 本轮已修复并验证

| 修复 | 结果 | 证据 |
|---|---|---|
| 五表完整布局树 → 24 栅格原生行 | 104 控件 / 61 行 / 30 多列行（修复前 86 单列行）；span 每行和 24 | `FORM_LAYOUT_TARGET_VERIFICATION.json` 296/296 |
| 18 Paragraph → 8×200 分组标题 + 10×202 描述说明 | 18/18 可见文本完整；无展示控件绑定业务字段；onboard 通用标题“描述文字”未误显示 | 同上；`FORM_LAYOUT_DIFF_AFTER.json` |
| 同名控件按源 fieldId 绑定 | 描述×4、交接人×6、办理人×2、扣款金额×3 等全部对应各自唯一 code，无按名称匹配 | `FORM_LAYOUT_MAPPING.json` |
| 长描述防裁剪 | handover ds06 DOM 修复前 88/144 clip=true；修复后 200/200 clip=false；全部 202 无裁剪 | `FORM_LAYOUT_VERIFICATION.md` §3；最终截图 scroll2 |
| 8 个 TextArea widget `maxLength` 2000→200 | live `draftAttributesJson.options.maxLength` 37/37 与源 raw maxlen 一致 | `FORM_LAYOUT_TARGET_VERIFICATION.json` |
| 3 个 describe → target tips | 3/3 一致（综合部负责人填写） | 同上 |
| 移除无源依据的 Mobile 手机正则 | handover_04 目标 regexp 清空；无新校验约束 | 同上 |
| 子表配置 | 3 子表 rows=3/3/2；showTotal=false（源 totalLine=[]）；importable=false；列宽 235/235/235、351/351 | 同上 |
| 工作流模板残留 containerCode | 5 流程 29 处 `lab_wf0_model`→各真实模型；审批图/参与者/规则/字段权限/表单语义未变 177/177 检查 | `WORKFLOW_CONTAINER_REPAIR_VERIFICATION.json` |

**修复执行（均 PlanExecutor + 哈希绑定授权 + 写前 SecurityGate + 写后回读，仅 hr_flow_mig_01/hrv1）：**

1. `HR-R3-LAYOUT-REPAIR-01`（sha `5689a398…`，2 ops）→ `RUN-20261220-HR-R3-LAYOUT-REPAIR-01`：handover 首轮 2/2。
2. `HR-R3-LAYOUT-REPAIR-02`（sha `d6cbeb16…`，6 ops）→ `RUN-20261220-HR-R3-LAYOUT-REPAIR-02`：五表 + 发布 6/6。
3. `HR-R3-WORKFLOW-CONTAINER-REPAIR-01`（sha `85a6c74d…`）：handover 服务端写入成功，但回读 JSON Pointer 生成错误（`activities[1]`）导致执行器停止；未盲重试；独立回读确认已生效后改用续跑计划。
4. `HR-R3-WORKFLOW-CONTAINER-REPAIR-02`（sha `03aefdcc…`，5 ops）→ `RUN-20261220-HR-R3-WF-CONTAINER-REPAIR-02`：其余四流程 + 发布 5/5；之后 177/177 检查通过。

## 4. 分域全量审计结果（真实分母）

### 4.1 控件、属性与表单级设置（R3-A1）

- 源控件实例 112：83 顶层字段 + 8 子表列 + 3 子表 + 18 Paragraph；preview 节点 220；容器 108。raw `fields.json` 另有 5 条 onboard 旧布局残留（非当前 layoutId），已列警告、不计入活跃字段。
- 修复前基线分类（`CONTROL_INSTANCE_PROPERTY_DIFF.json`）：exact 29 / equivalent 44 / missing 20 / mismatch 12 / unsupported 7。修复后当前字段 CSV 为 equivalent 67 / transformed 16 / unsupported 7 / missing 1（91 字段）。
- **仍存在/未解决**：
  - **Money 7 字段**（人民币、isMinus、pointSize、大写等）→ 整数 Number；货币/负数/舍入语义 unsupported。
  - **handover 部门 relateField→姓名** 未映射为 dataLinkage（missing 1）。
  - **8 个 TextArea schema `propertyLength` 仍为 2000**；本轮只修了表单 widget `maxLength=200`，未改 bizproperty/update。
  - **转岗申请单说明“每人仅有一次机会”** 未迁移（目标无相应回读）；handover `formStyle.styleConfig` 未迁移。
  - 源 `titleLayout/size` 等纯视觉 hint 仅以行列 span 近似；子表名由转换器生成（源 title 为空），`maxRows/showSreial/requiredRows/isDran/frozenColumn` 无已观测目标载体；记录为 unsupported/unknown。
- 表单级设置 105 项：基线 exact 43 / equivalent 15 / unknown 25 / missing 7 / mismatch 6；其中 layout component count、paragraph count 等已由本轮布局修复，但上列残留及源视图/权限 unknown 仍使全量表单设置不能判通过。
- 详细：`closure/round3/agents/a1/{RAW_PROPERTY_INVENTORY.json, CONTROL_INSTANCE_PROPERTY_DIFF.json, FORM_SETTINGS_DIFF.json, DEFECTS_AND_TESTS.md}`。

### 4.2 列表、视图、报表、子表、关联（R3-A3）

- **源列表/视图/报表配置未被冻结证据采集**：5 条 views 全为 placeholder（not_collected/not_modelled）；原始 JSON/API 日志中未发现列/筛选/排序/报表配置对象。真实列表配置在源侧 **not_collected**，不是“0 配置”。
- 目标自定义列表/查询配置未捕获（32 次基线读取未含 query/list）；5 个模型 LIST 节点 `statisticEnabled=false`。管理员运行列表可加载：默认列 创建时间/创建人/数据标题/单据号，0 条；**不能声称源→目标列表等价**。
- 子表 3 个 / 列 8 个：标签、顺序、选项、必填、只读等有匹配；Money 列 3 个仍为 unsupported 转换；子表名/部分平台 flags 见上。本轮已修 rows/showTotal/importable/列宽。
- 关联：5 源表单 `relations=[]`，目标 0 关联控件，均无外部应用/CRM 关联；唯一 relateField hint 见 A1-D05。
- 详细：`closure/round3/agents/a3/{LIST_VIEW_INVENTORY.json, LIST_VIEW_PROPERTY_DIFF.json, RELATION_AND_SUBTABLE_DIFF.json, EVIDENCE_AND_GAPS.md}`。19 条列表/子表运行用例未执行。

### 4.3 五个流程、节点/边/属性（R3-A4）

- 源：29 节点（发起 5/审批 19/结束 5）、24 边、0 条件、0 businessRules、0 workflow dataRules；33 operator rules；29 节点字段权限记录（8 有内容，21 空/未采集）；29 action 对象/1390 菜单项。
- 目标：34 activities = 5 START + 5 synthetic 发起/{Originator} + 19 审批 + 5 END；29 rules = 24 源边 1:1 + 5 scaffold START→发起；**审批顺序 5/5 保留，24/24 源边等价**；源 0 条件/线性链验证通过，无分支被线性化。
- **已修**：29 处 `buttonPermission.containerCode="lab_wf0_model"` → 真实模型；容器引用无残留。
- **未通过高风险（D-A4-01…07/13 等）**：
  - **24 个审批 activity 的 450 条 `propertyPermissions` 全部 visible/editable/required=false**；源 8 个有内容节点的字段权限未映射，21 个源节点空/unknown；`subPropertyPermissions` 子表列缺失/全 false。
  - 命名审批人 6 个伪名被轮换压缩到 3 个测试账号且跨流程不一致；3 个“上级逐级审批”节点静态映射 ceshi02；2 个逐级审批 sign 条件丢失；onboard 发起指定人条件丢失；5 个 END operator rules 未映射；连续审批同账号风险。
  - 模板默认 `permittedAction` 与 `btnConfigList` 的 reject 语义矛盾；源 1390 菜单动作未迁移；5 个 synthetic 发起按钮残留模板；`visibleType=2` 发起范围未验证（实验室先例可能 40009）。
  - 模板通知均为 dormant（233 个 enable 全 false、0 URL/callback、0 启用外部通道）；未发现真实通知/外部动作。
- 详细：`closure/round3/agents/a4/{WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json, WORKFLOW_GRAPH_COMPARISON.md, RULE_COVERAGE.json, DEFECTS_AND_TESTS.md}`。

### 4.4 128 条规则（R3-A4/A1/A5 一致结论）

- 128 = **91 field_validation + 37 field_condition**；37 条 field_condition 全部是同字段 `{"maxlen":"200"}` 的重复，不是条件显隐/联动逻辑；独立行为条件=0；公式=0。
- 38 条 validation 为全空/false 的无约束记录；有效约束：required=true 26 字段、maxlen=200 37 字段（10 重叠）。
- 目标：requiredFormula 26/26 一致；widget maxLength 本轮修后 37/37 一致；**schema propertyLength 8 个仍 2000**；**目标 `bizDataRuleModels` 为空**，128 条并未编译成目标规则对象。故规则只能判“字段属性承载部分等价”，不能判 128 条规则运行通过。
- 详细：`closure/round3/agents/a4/RULE_COVERAGE.json`、`SOURCE_TARGET_RULE_DIFF.json`。

### 4.5 权限与安全（R3-A5）

- 目标 hr_flow_mig_01 的权限组/测试账号访问基线在冻结证据中 **0 次读取、0 次写入，状态 UNKNOWN**；未配置 ceshi01/02/03 最小权限，未执行越权负例。不得把 cplab_exp_01 的 wq/lab_normal/lab_limited 当作本应用权限。
- 221 条运行/权限/规则/流程测试矩阵 **0 executed / 221 not_executed**。
- 当前 PlanExecutor 每 POST 前对 hydrated 最终 body 过 SecurityGate；缺 gate/未知 descriptor/异常 fail-closed；本轮所有执行 run 的审计链需以 run 目录为准；`bizsheet/update` 无 schema validator hook、无 expectedRevision 是已知门禁缺口；权限写入未纳入任何计划。
- 正式应用保护证据：仅 app 创建时的 app-list 元数据（17→18，共享 17 项 34 字段一致）；**无深度全量正式应用前后快照**，不能声称所有正式配置未变。
- 详细：`closure/round3/agents/a5/{PERMISSION_BASELINE_GAP.json, APPLICATION_RUNTIME_TEST_MATRIX.json, SECURITY_AUDIT.md}`。

### 4.6 运行时（L7/L8）

- 管理员运行列表页 `hr_flow_mig_01/application-list/mhr_handover` 可加载（菜单 5 个模型可见；0 条记录；默认列）。未提交任何虚构业务记录，未发起审批。
- 对“新增”按钮做 trusted click 后等待 10s 未打开表单/未产生新标签；未捕获具体错误原因。结合节点字段权限全 false / visibleType=2 风险，不能判运行时可用。
- 无测试账号独立会话运行、无业务提交/回读、无规则真/假分支、无审批路径、无移动端；**L7/L8 未验证**。截图仅证明列表壳加载。

### 4.7 原生 ZIP 导入往返（L5，R3-A6）

- **native_import_verified=false；native_roundtrip_verified=false；api_compensated_roundtrip_verified=false；realImportExecuted=false**。
- 代码不能从 Target IR 构建真实原生 ZIP：`build_bundle` 仅包装任意 docs；`validate_bundle` 仅 CRC/JSON/manifest 检查，空 bizSheets/bizQuery/workflow 也可通过；Target IR 缺 bizQuery/原生规则/entity ids/published 快照/原生 workflow export wrapper。
- 无 upload→check→import 执行器；端点仅静态推断且有 `/api/app` vs `/api/api` 前缀冲突；未做活体抓包确认。
- 当前授权范围内没有安全干净导入目的地：hr_flow_mig_01 同码 5 模型全 published（覆盖禁止）；cplab_exp_01/lab0 不在本轮写域且非干净目的地；新空应用需新授权。未尝试导入。
- 详细：`closure/round3/agents/a6/{ZIP_ROUNDTRIP_ASSESSMENT.json, CLI_AND_GENERALITY_AUDIT.md, INDEPENDENT_SKILL_CHECKLIST.json}`。

### 4.8 CLI、通用性、Skill

- CLI 实有 12 子命令；无 `migrate/import/export/roundtrip/skill`；`apply` 默认拒绝写、`repair` 永远 dry-run；但 `apply --dry-run` 对正式应用伪造零操作计划仍 rc=0（hash 自洽 ≠ 授权），`--approved-hash/--lab-only` 被忽略（真实 PlanExecutor 写入路径仍由 ScopeGuard/SecurityGate 保护）。
- 旧 closure `build_target_ir.py/build_execution_plan.py` 仍含 HR 专属硬编码；本轮新增通用 `layouts`/normalizations 模块并测试，但**未完成**统一 CLI/通用 profile 化/第二真实应用通用性回归。
- 新版 Skill 未封装：旧 `eteams-to-cloudpivot-v3.0.0-alpha.zip` 是 pre-round3 快照，无 SKILL.md、无 zipimport/closure 新代码，排除 research/artifacts 后 CLI inventory/plan 等无法独立运行；无 fresh-dir 安装或 WorkBuddy 调用证据。按指令未达标不得封 beta.1。

## 5. 测试与门禁

- 最新全量（本轮重跑，非沿用历史）：**unit 184 + security 60 + regression 17 = 261/261 OK**；`reports/TEST_REPORT.json` 已刷新（旧 13:47 failed 报告已替换）。
- CLI smoke：8/8 命令 rc=0（`closure/round3/CLI_SMOKE_ROUND3.json`）；旧 legacy Python 58/58、Node 18/18 为 A6 复核记录/既有证据，本轮未重写其原始记录。
- 独立回读：布局/属性 296/296；工作流容器修复 177/177。
- **总体门禁：not_passed**。不能因布局通过而将全量配置、权限、运行时、导入、Skill 标为通过。

## 6. 最终应用验收清单（对应指令 §11）

| 验收项 | 状态 | 说明 |
|---|---|---|
| 恢复检查点，未重复创建已迁移资源 | PASS | 复用 hr_flow_mig_01；未建新应用；修复仅 form draft + workflow update + publish |
| 五表源布局、非数据控件、固定业务标签迁移 | PASS（PC 设计器/回读） | 296/296；手机端未验证 |
| 原始→SourceIR→TargetIR→草稿/发布/回读逐项对账 | PARTIAL | 布局/字段核心通过；105 表单设置、128 规则、视图等未全部通过 |
| 每个源属性有映射/差异/未支持/未验证结论，无静默遗漏 | PARTIAL | A1 全量盘点覆盖；仍有 unknown/unsupported 且未全量修复 |
| 128 规则与 5 流程业务语义 | FAIL | 128 仅字段约束 bundles；流程节点权限/审批人/退回等高风险未解决 |
| 全部列表/视图/报表与虚构运行一致 | BLOCKED / UNKNOWN | 源视图未采集；运行未验证 |
| 采集/映射/回读/差异/语义自动化门禁 | PARTIAL | layouts + normalizations + 验证脚本已落地并测试；尚未统一接入 CLI/migrate |
| 三测试账号最小权限与越权负例 | NOT DONE | 权限基线 unknown；0 写；221 矩阵未执行 |
| 虚构数据运行时与审批 | NOT DONE | 未提交/未审批；新增按钮未打开表单 |
| 原生 ZIP 隔离导入往返 | BLOCKED | 未执行；无原生编译器/导入器/干净目的地 |
| 第二真实表单/流程通用性 | NOT DONE | 仅 5 表真实布局/属性编译 + 历史样本静态回归 |
| 幂等、断点恢复、回归/安全测试 | PARTIAL | 261/261；PlanExecutor resume-safe；本轮一次回读 bug 已查实续跑；未做完整幂等重放 |
| 正式应用未受影响 | PARTIAL EVIDENCE | 仅创建时 app-list 元数据；无深度前后快照 |
| 新版 Skill 独立安装及调用 | NOT DONE | 未封包/未安装/未调用 |

## 7. 解除阻塞所需下一步（按优先级）

1. **流程节点字段权限**：把源 8 个有内容节点的权限映射到目标 propertyPermissions（含子表列），空/未采集节点单独标记 unknown；补测试并用受控计划更新、回读；同时复核 `visibleType`/发起范围、`permittedAction`/按钮与审批人映射；再跑运行时。
2. **规则语义**：明确 128 条的真实分母（仅 26 required + 37 maxlen + 1 customcheck? 当前源无实际 customcheck）；若目标规则引擎需要 bizDataRuleModels，则实现映射；否则以字段属性承载并逐条标注 `equivalent/not_applicable`。
3. **权限**：只读 `permission/get_apppackage` 等确认目标权限基线；在授权内创建/绑定最小权限；用三账号做正/负例；再跑 221 条矩阵。
4. **剩余属性**：8 个 TextArea schema `propertyLength` 更新（补 descriptor/计划）、Money 语义、部门 relateField、转岗说明、handover styleConfig、子表名称/flags；或明确记录为不支持/合理差异。
5. **列表/视图**：补采源实际列表配置；若不支持，标记 not_collected 而非通过。
6. **L5**：获得新空应用/干净目的地的明确授权，实现 Target IR→native ZIP 编译器与 upload/check/import 执行器，再执行导入→回读→发布→再导出语义 diff。
7. **Skill**：P0 全部通过后再封包、独立安装、WorkBuddy/DSH 调用测试；当前保持 alpha。

## 8. 真实交付/证据路径

- 主状态：`closure/round3/ROUND3_FINAL_STATUS.json`
- 布局验收：`closure/round3/FORM_LAYOUT_VERIFICATION.md`、`FORM_LAYOUT_TARGET_VERIFICATION.json`、`FORM_LAYOUT_DIFF_{BEFORE,AFTER}.json`
- 全量差异：`SOURCE_TARGET_APPLICATION_DIFF.json`、`SOURCE_TARGET_FIELD_DIFF.csv`、`SOURCE_TARGET_{FORM,RULE,RELATION,VIEW,WORKFLOW,PERMISSION}_DIFF.json`
- 执行：`REPAIR_PLAN.json`、`REPAIR_EXECUTION_REPORT.json`、`plans/*.json`、`closure/runs/RUN-20261220-HR-R3-*/`
- Agent 审计：`closure/round3/agents/a{1..6}/`
- 测试：`reports/TEST_REPORT.json`、`closure/round3/CLI_SMOKE_ROUND3.json`
- 截图：`closure/round3/evidence/screenshots/`
