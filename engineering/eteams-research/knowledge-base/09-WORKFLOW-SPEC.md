# 09 — 审批流程配置规范

机器可读：`registries/workflow-schema.json`、`workflow-node-registry.json`、`workflow-edge-schema.json`、`workflow-condition-schema.json`、`workflow-participant-registry.json`、`workflow-permission-schema.json`、`workflow-action-registry.json`、`workflow-form-mapping.json`。证据根：`C:/Users/imac/Desktop/泛微/eteams-workflow-export/`（66 workflow JSON，内嵌原始接口响应；27 个已验证只读接口）。

## 1. 规模（独立复核）

- 66 流程（启用 60 / 停用 6；6 分类；自由流程 7；wfSymbol 全空）；complete 66；单版本（getAllVersionInfo 仅 1 版本）。
- 节点 **339**：发起 65 / 审批 183 / 确认 25 / 结束 66；仅这 4 类节点类型（`nodeItems` 节点类型选项同）。
- 连线 **301**：条件连线 **34**（`hasCondition=true`，AUD-03 与旧报告“35”差 1，以 links 明细为准）、默认出口 39、退回出口 0。
- 操作组 347 / 操作者规则 507；字段权限节点 241、无独立权限节点 98；节点菜单 topmenu 5 + moremenu 20（每节点模板，含 hidden 菜单共 56 类 menutype）；流程 4742760985896824065（日营业报告）`getXml` 缺失（0 节点 0 连线）。
- 流程↔表单：63/66 解析（95.45%）；biaoge 7 / workflow 56；一表多流程 0；3 个未解析表单均存在但停用（见 15）。

## 2. 流程 JSON 结构与基础配置

`workflowId, workflowName, listInfo{workflowId,name,categoryId,categoryName,belongType,status(1启用/5停用),statusText,isFree,orderId,desc}, collection, basic{baseSet,versions,judgeHasHistory,refInfo,orgControl,relateForm}, structure{nodes,links}, nodes[], links[], rawFiles[]`

- `basic.baseSet.response.data.data`：`workflowName, workflowDesc, workflowType, isFree, isLock, status, wfSymbol, formId:[{id,name,state,module,formType}], relateForm, relateFormMode, createPcShow/createMobileShow, stopFlowData, ...`。
- 表单绑定：`baseSet.data.formId[0].id`（主绑定表单），`relateForm.data.formId` 兼容；未绑定时为 '0'。

## 3. 节点

- 结构：`nodeId,nodeName,nodeType,nodeTypeName,nodeAttribute(0),operatorNameStr,hasAddAction,position,xmlAttrs,config{nodeSet,nodeMenu,nodeLayout,nodeItems,nodeLinks,nodeFlowFields},operatorGroups[],fieldPermission,fieldPermissionSummary`。
- 节点类型：0 发起（65）、1 审批（183）、2 确认（25）、3 结束（66）。**无独立抄送/自动执行/条件网关/并行网关节点**：条件分支由连线条件表达；并行由节点多出口/多入口表达；抄送/传阅/征询由节点菜单操作表达。
- 每节点固定六类配置响应；nodeSet.data 键集合（节点名称/审批人/超时/表单等）、nodeLayout（布局与权限绑定）见 `workflow-schema.json`。

## 4. 连线与条件

- `links[]`：`linkId, linkName, source, target, hasCondition, isDefault, isReject, orderId, conditionKey, raw, config, conditions[]`。
- `conditions[]`：`{conditionId, conditionCn（中文表达式，如 "(印鉴需求 等于 '均不需要')" ), conditionName, sqlwhere, source}`；`config.conditionSet/conditionList` 为原始响应（conditionList 表格 pageUid=condition）。
- 运算符统计：{'等于': 20, '属于': 10, '包含': 4, '小于': 1, '小于等于': 1}；34 条条件明细见 `workflow-condition-schema.json.items`。

## 5. 参与者（操作者规则）

- 操作组 `{groupId, groupName, ruleCount, detail(原始 getOperatorGroupList 响应)}`；规则字段：`groupType, orSignType, orSignNum, executeOrders, isLastCycle, conditionId, objLevelType, excludeSet, ...`。
- groupType 分布：{'指定人': 261, '指定部门(属于)': 85, '流程发起人': 67, '所有人': 30, '指定群组(属于)': 29, '上级逐级审批': 23, '表单字段(人员)': 4, '指定岗位': 4, '指定职级': 2, '指定兼职岗位(属于)': 1, '指定岗位(属于)': 1}。
- 动态：上级逐级审批 23、表单字段(人员) 4、指定部门(属于) 85、指定群组(属于) 29、指定岗位/职级/兼职岗位 8、流程发起人 67；静态：指定人 261、所有人 30。人员姓名/ID 已脱敏，仅保留类型与计数。

## 6. 字段权限与操作

- 字段权限：`formId, permissionId, allFieldIds[], writeFieldIds[], readFieldIds[], disabledWriteFieldIds[], defaultPropFieldIds[], readonlyFieldCount, fieldList[], initPermissionDetails`；98 节点 permissionid 为空（无独立配置）。
- 操作：`nodeMenu` 返回 topmenu/moremenu/hidemenu 菜单项（menutype/defaultName/useable/disable/...）；驳回由 `links[].isReject=true` 的退回出口表达；撤回/转办/加签/委托/抄送/传阅/征询/督办/催办/批示由菜单类型（FORWARD/FORWARD_BACK/AGENT_BACK/CC/CIRCULATE/CIRCULATE_BACK/REPLY/REMIND/SUPERVISE/INSTRUCTION 等）表达。菜单完整清单见 `workflow-action-registry.json.menuRegistry`。
