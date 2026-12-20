# CHANGELOG — migration-framework v3

## 2026-12-20 — ROUND3：五表布局/非数据控件修复 + 全量配置审计（alpha，完整闭环未通过）
- 根因：raw source layout tree (`preview.json/formLayout.layoutDetail`) 从未进入 Source IR；Target IR/转换器将 5 表平铺为每控件一行，遗漏 18 Paragraph、行/列容器和业务标签。
- 新增 `src/eteams_to_cloudpivot/layouts/`（`extract_source_layout` / `compile_target_layout`，24 栅格 row+span、200 分组标题/202 描述说明、安全 HTML、按源 fieldId 唯一 code 绑定、描述高度防裁剪）；新增 `builders/field_normalizations.py`、`builders/workflow_normalizations.py`。新增 52 个单测；全量 **261/261**（unit 184/security 60/regression 17）。
- 真实修复：`HR-R3-LAYOUT-REPAIR-01`（handover 2/2）、`HR-R3-LAYOUT-REPAIR-02`（5 表+发布 6/6）、`HR-R3-WORKFLOW-CONTAINER-REPAIR-01`（handover 写成功但回读 pointer bug 停止；未盲重试）、`...-02`（其余四流程+发布 5/5）。仅已有 `hr_flow_mig_01/hrv1`；无模型/字段/权限新建。
- 独立回读：布局/属性 296/296 checks：220/220 布局节点映射、18/18 Paragraph、61 行/30 多列、91/91 字段实例绑定渲染；8 TextArea widget maxLength 2000→200、3 tips、1 无依据手机正则移除、3 子表 rows/showTotal/importable/列宽修复。工作流 29 处 `buttonPermission.containerCode="lab_wf0_model"` 改绑真实模型，177/177 checks（审批图/参与者/规则/字段权限语义未变）。
- 仍开放的高风险：24 审批节点 450 条 propertyPermissions 全 false；审批人/上级链/sign/发起/退回语义缺口；Money 7 字段 unsupported；8 TextArea schema propertyLength 仍 2000；转岗说明/styleConfig/relateField 等未映射；128 dataRules 仅 required/maxLength bundle（37 duplicate + 38 no-op），目标 bizDataRuleModels 空；源 views 未采集；目标权限基线 UNKNOWN、221 用例 0 执行；L5 未导入/无法导入（无原生编译器/执行器/干净目的地）；Skill 未封装。**版本保持 3.0.0-alpha，不能宣称 beta/GA/L7/L8/L5。**
- 证据：`closure/round3/ROUND3_FINAL_STATUS.json`、`FINAL_COMPARISON_REPORT.md`、`FORM_LAYOUT_VERIFICATION.md`、`SOURCE_TARGET_APPLICATION_DIFF.*`、`agents/a1..a6/`；`reports/TEST_REPORT.json` 已刷新为 261/261。旧台账备份在 `closure/round3/archive/ledgers_pre_round3/`。

## 2026-12-20 — LAB全功能实测_控件01 运行时业务提交 RT2（剩余可渲染控件非默认值，16/22 verified）
- RUN-20261220-COV-CTRL-RT2 / EXP-COV-CTRL-001：reload + 新增 全新运行时表单 → 逐控件真实交互 → 提交第3条记录 recordId fa370fa1b6e84f7185b7bd3b2c9e0450（POST /api/api/runtime/form/submit 200，sequenceStatus=COMPLETED，hasPermission=true，list 共3条；回读 runtime/form/load 200 errcode=0）。
- 新增 9 个控件非默认值提交/回读验证：Date(c003=2026-12-20 00:00:00)、Checkbox(c005=选项二,key option2)、Dropdown(c007=选项二,key option2)、DropdownMulti(c019=选项一;选项二,key option1;option2)、Attachment(c009=attachment_fictional.txt 156B)、Image(c010=image_fictional.png 453B)、Location(c011=JSON 上海市/浦东新区/经纬度)、Address(c014=JSON 北京市/东城区/虚拟测试路100号/经纬度)、Signature(c015=signature.png 1003B)。
- lab_cov_ctrl_01 可渲染 16 个控件全部具备非默认值 runtime 提交+回读证据（record1..3）；剩余 6 控件 c028 Time、c050/c051 Staff、c060/c061/c062 Dept 在运行时新增表单未渲染（payload 空值，回读 null），仍未验证；publishedViewJson/publishedAttributesJson 均含这6个且 visible=true，渲染原因未定位。
- 发现：同一运行时表单 submit 成功后 submit 按钮 disabled，需 reload+新增 才能再次提交；记录 enableEdit=false，未做记录修改验证。
- 更新：FULL_FUNCTION_RUNTIME_MATRIX.json（16 verified + 6 partial，runtimeRuns 2 个）、FULL_COVERAGE_GAPS.json（16 runtime gap resolved、6 partial_runtime_not_rendered、import/property-variant 保留）、FULL_COVERAGE_GATE.json（counts.runtimeVerified=16；overall 保持 not_passed）、TASKS.json（新增 v3-cov-ctrl-01-runtime-rt2）、PROGRESS.json、EVIDENCE_INDEX.json（登记 RT2 证据）、FINAL_REPORT.md §8。证据：artifacts/runs/RUN-20261220-COV-CTRL-RT2/。

## 2026-12-20 — LAB全功能实测_控件01 运行时业务提交实测（partial）
- EXP-COV-CTRL-001 / lab_cov_ctrl_01（LAB全功能实测_控件01）：真实运行时表单提交 1 条业务记录成功（POST /api/api/runtime/form/submit，recordId c0d4e03940304e67aa41c2b6acf1fb84，sequenceStatus=COMPLETED，hasPermission=true）。请求序列含 checkrule/list、getReplayToken、submit、query/list 四条。证据：artifacts/runs/RUN-20261220-COV-CTRL-RUNTIME/。
- 7 个控件字段以非默认值提交并回读一致：Text(c001)、Textarea(c002)、Number(c004=1234)、Radio(c006=选项一,key=option1)、Logic(c008=true)、Url(c017={url,text})、Phone(c024)。Phone 客户端校验正则 /^1[3|4|5|6|7|8|9][0-9]{9}$/ 生效（非法被拒、合法通过）。
- 其余 15 个控件（Date/Dropdown/Checkbox/Attachment/Image/Location/Address/Signature/DropdownMulti/Staff 6类）以空值/默认值提交成功（payload 中出现），但未逐字段验证运行时非默认值/复杂交互（上传/选人/定位/签名/绘图）。未做 ZIP 导入往返。
- 更新：FULL_FUNCTION_RUNTIME_MATRIX.json（7 verified + 15 partial）、FULL_COVERAGE_GAPS.json（7 runtime gap resolved、15 partial、import/property-variant 保留）、FULL_COVERAGE_GATE.json（overall 保持 not_passed；reason 反映 runtime 部分完成）、TASKS.json/PROGRESS.json/EVIDENCE_INDEX.json 登记本次 run。

## 2026-12-19 — multi-account workflow runtime (partial)
- lab_wf0_min v4: added Activity3 主管审批 participant ceshi02 after Activity2 {Originator}; app publish success. Enabled 所有人可发起 via workflow designer UI, published version 4.
- ceshi01 start (formType=1) -> PROCESSING; ceshi02 workitem count 1 at Activity3; ceshi02 agree -> COMPLETED; workitemCount 0/finish1.
- 转办: second instance ceshi01 start -> ceshi02 forward_workItem to ceshi03 -> ceshi03 workitem count 1 -> ceshi03 agree -> COMPLETED.
- 会签/或签/加签/驳回/退回/撤回/节点权限/条件分支 remain unverified. Evidence: reports/WORKFLOW_RUNTIME_VERIFICATION.json, artifacts/runs/RUN-20261219-WF-RUNTIME/.

## 2026-12-19 — permission reverse-engineering + L7/L8 contract-ledger runtime continuation
- Reverse-engineered CloudPivot app permission API/UI: get_apppackage/get_group/get-function-permission-detail/update_function; dataScope enum, buttons, fields, subtable buttons, sumType.
- Added permissions module: IR, builder, diff/incremental repair, guarded API executor, ZIP permission sidecar, mapping file, 15 unit tests. update_function array DTO save+readback verified (single-object gave 10009).
- Baseline FULL for all 3 accounts: 380 gaps -> 0 across 21 model readbacks. wq=ceshi01, lab_normal=ceshi02, lab_limited=ceshi03.
- Differential: ceshi02 DEPT/restricted buttons/readonly fields; ceshi03 hidden menus/SELF+NONE scopes/no subtable buttons/hidden+readonly fields. Verified menus/summary flags/query totals; then restored FULL gap 0. Same-department and single-group limitations recorded.
- Four isolated CDP browser contexts for ceshi01-03 (no secrets stored); admin default context retained.
- L7/L8 contract-ledger four related panels: 11 cases passed on ceshi01 (single/multi/no-match/orphan, filter, columns, SUM, update, delete, refresh). Real defect fixed by admin: bpay 90 fieldCode lab_rel_bpl_contract -> lab_rel_bp_lines.lab_rel_bpl_contract (bizsheet/update + app publish; C2 bpay wrong match 1 -> 0). Query sumType=1 gave runtime sumMap SUM 1500->1700->1200. UI sum row not observed (API only).
- Workflow runtime, multi-group overlay, new-model/new-field defaults, L5 import remain NOT done. See reports/CONTINUATION_REPORT_20261219.md, PERMISSION_*.json, L7_RUNTIME_EQUIVALENCE.json.

## 2026-12-19 — v3.0.0-alpha implementation checkpoint
- Built 21-type Source IR v3; 157 forms / 66 workflows / 63,754 objects validated, 0 schema/reference/evidence errors.
- Independently audited & corrected 52-op plan to 53-op v2 (hash f405c1c8...4c4b); ran to 53/53 completed in cplab_exp_01; 32/32 post-run checks passed.
- Recovered actual incidents: local evidence dir error after successful OP-M01 with live readback; WF0-UPDATE 300014 -> narrow model publish supplemental -> success; CDP binary fetch body bug -> export 43,009 B.
- Added 15 mapping files, formula AST converter (50 processed: 17 static candidates, 33 unsupported), 58-test SecurityGate, live snapshot/executor, CLI, report matrix.
- Fixed SecurityGate over-broad sibling candidate bug and added 3 regressions (55->58 tests).
- Enriched Source IR formula bodies from 4 to 50 using already captured eteams-research formula registry.
- No import, no runtime, no business equivalence; only lab_wf0_model published. v3.0.0 GA not reached.

## 2026-12-19 — app-publish probe / partial publication
- First app publish attempt: 301005 missing data item for 16 lab_rel_pay probe controls; cleaned them in authorized plan.
- Retry: 50000 服务异常 (lab_rel_pay form ownerDeptQueryCode column missing) but partial side effects persisted: 6/6 models and 4/5 relation forms + lab_wf0_model form published; lab_rel_pay remains unpublished.
- Recorded APP_PUBLISH_PROBE.json and new runs in ledger. No runtime record data created.

### App publish success
- After app publish failure 50000 ownerDeptQueryCode, found lab_rel_pay fields all unpublished (0/20) whereas other relation models were published. Ran bizproperty/publish for lab_rel_pay; readback 20/20 fields published.
- Retried app publish: errcode 0, errmsg 应用发布成功, success=true.
- Final state: 7/7 models, 7/7 forms (incl lab_b1_missing & lab_wf0_model), 1/1 workflow (lab_wf0_min) published=true. Runtime still not tested; admin list-preview still does not call runtime query/list.

### Workflow 撤回 (revoke) — round 5
- ceshi01 originator load returned Activity2 workitem; GET /api/api/runtime/workflow/revoke_workitem (POST returns 40007) with workflowInstanceId/activityCode/workItemId -> errcode0 活动撤回成功. ceshi02 pending tasks removed; ceshi01 got Activity2 pending task. Resubmit -> ceshi02/ceshi03 Activity3 tasks -> both approved -> COMPLETED. Evidence: reports/WORKFLOW_RUNTIME_VERIFICATION.json revokeChain.

### Permission defaults + node field permission retry — round 7
- Created new field lab_wf0_memo on lab_wf0_model via bizproperty/create, published via bizproperty/publish + app publish. get-function-permission-detail for all 3 groups stayed propertityPermissionGroups=0 → new field not auto-added to permission detail. Manual update_function grant visible+writeAble=true -> readback 1 each (FULL restored).
- With the new business field, Activity3 propertyPermissions persisted (v12) and ceshi02 Activity3 formPermission showed lab_wf0_memo v=true/e=false vs Activity2 start v=false. Editable effect not isolated. See reports/PERMISSION_DEFAULTS.json.

### New model default permission — round 9
- Created lab_perm_probe via bizmodels/create (+app publish success). get_group immediately shows new BizModel node in all 3 groups with visibleConfig false/false, dataPermissionType=6 NONE, view/form buttons all disabled, propertityPermissionGroups=[]; view template now has 11 codes incl BATCH_SUBMIT. get-function-permission-detail returns 601003 业务模型不存在 for this bare model. See reports/PERMISSION_NEWMODEL_DEFAULTS.json.

### Condition branch attempt — round 11 (not verified)
- Derived expression row schema from workflow designer JS. Tried workflow/update with ruleConditionGroup eq 通过 on Activity3→Activity4, then with alternate END Activity5. Both returned 401001 流程不存在; unchanged draft re-post also returned 401001. workflow/list still published=true; get_draft still v12/4 activities/3 rules. No state change. See reports/WORKFLOW_CONDITION_BRANCH_ATTEMPT.json.

### Condition branch runtime verified — round 15
- UI ConditionModal with actual ant selects saved condition row {currentDataItem:lab_wf0_memo,conditionType:EQ,value:{value:通过,valueType:custom}} on Activity3→Activity4 (v14), app publish success.
- True branch: instance 6e1d… after ceshi02/ceshi03 approve → COMPLETED direct to Activity4 END. False without else (instance a29f…) → PROCESSING no workitems; cleaned by finish_instance.
- Else branch: Activity5 不通过复核 (PARTICIPANT ceshi01) + rule Activity3→Activity5 utilizeElse=true + Activity5→Activity4; publish v15 success (after replacing duplicate END Activity5 which failed 401024). False instance 82f2… after ceshi02/ceshi03 approve → ceshi01 got Activity5 task → approve → COMPLETED. All 14 lab_wf0_model records COMPLETED.
- See reports/WORKFLOW_CONDITION_BRANCH_VERIFICATION.json.
