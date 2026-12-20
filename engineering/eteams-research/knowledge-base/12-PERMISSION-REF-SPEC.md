# 12 — 权限引用规范

机器可读：`registries/permission-reference-schema.json`。

## 原则

仅研究**配置引用结构**，不采集组织/人员/权限明细；交付物中人员姓名/ID 已脱敏（仅类型与计数）。

## 已 api_verified 的引用结构

- **流程节点字段权限**（`bridgeform/getFieldPermissionViewDataById`）：`formId, permissionId, allFieldIds[], writeFieldIds[], readFieldIds[], disabledWriteFieldIds[], defaultPropFieldIds[], readonlyFieldCount, fieldList[], initPermissionDetails`；241 节点有返回，98 节点无独立 permissionId。
- **流程参与者引用**（`getGroupList` / `getOperatorGroupList(paramGroupId)`）：`groupType` 枚举 11 类（指定人/指定部门(属于)/流程发起人/所有人/指定群组(属于)/上级逐级审批/指定岗位/表单字段(人员)/指定职级/指定兼职岗位(属于)/指定岗位(属于)）；部门/群组/岗位/职级以 ID 引用；或签/会签 `orSignType/orSignNum`、执行顺序 `executeOrders`、条件参与者 `conditionId`、排除 `excludeSet`。
- **系统字段引用**：workflow 15 个系统字段/ biaoge 1 个用于查询与数据联动（仅字段定义，不含人员明细）。

## 仅静态发现（static_verified，未调用，不采集明细）

- `/api/formdatareport/biaoge/queryFormAllAuth`、`/api/form/menu/check-permission`、`/api/workflow/pathdef/frame/getUserPathPermission`、`/api/bs/workflow/pathdef/authResp`、`/api/cusapp/permissionForm/table/{info,add,update,sort,deletePermission}`（权限表单配置）。
- 应用使用范围/数据权限规则配置结构：not_verified。

## 不采集清单

组织架构树明细、人员姓名/手机号/邮箱、角色成员清单、权限分配明细、应用使用范围用户清单。
