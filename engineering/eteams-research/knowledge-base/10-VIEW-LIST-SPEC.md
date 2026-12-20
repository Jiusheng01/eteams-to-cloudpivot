# 10 — 视图及列表配置规范

机器可读：`registries/view-schema.json`、`registries/application-schema.json`。

## 结论（诚实分级）

- **未发现全局“表单视图/业务列表字段/筛选/排序/统计分组”独立持久化配置对象或只读列表接口**（not_verified）。本轮采集的表单/流程 raw 响应、前端 JS 中均无表单视图配置结构。
- **已 api_verified 的仅有组件级展示配置**：
  - `SubTableControl`（新版 SubTable / 老版 SubTableControl）：`fieldIds[]` 显示列、`orderContent` 排序、`showNumCount` 计数、`filterParams/filterQueryParams` 筛选、`isShow` 显示、`eventGroup` 行事件、`comButton` 行按钮（键存在但全空）。
  - `FormComponent` 关联字段：`filterParams/filterQueryParams` 过滤目标数据。
- **仅前端静态线索（static_verified，未调用）**：报表/统计接口 `/api/formdatareport/formreportdatastat/{queryNumberFieldStats,findRowListStatForSubTableControl,queryScanFormDatas}`、`/api/workflow/flowdatastat/findRowListStatForSubTableControl`、`/api/workflow/report/appformstat/listWorkFlowStatData`；eBuilder 页面 `/api/ebuilder/app/view/info`、`/api/bs/ebuilder/page/list`；cusapp 应用页面/菜单。
- 应用/分组：表单模块 workflow/biaoge 与表单分组 8 组已验证（见 01）；应用包/菜单/使用范围 not_verified。

## Schema（组件级，api_verified）

| 属性 | 所属 | 类型 | 说明 |
| --- | --- | --- | --- |
| displayColumns(fieldIds) | SubTableControl | string[] | 显示列（老版为 "fieldId_标题" 字符串数组；含系统列 FRCREATOR/FRCREATETIME/FRSTATUS 等） |
| orderContent | SubTableControl(老) | string/object | 列表排序配置 |
| showNumCount | SubTableControl | boolean | 显示记录条数 |
| filterParams/filterQueryParams | SubTableControl / FormComponent | JSON 字符串 | 动态查询筛选条件（变量/常量） |
| conditionOperate | 关联/子表 | "and"/"or" | 多条件组合方式 |
