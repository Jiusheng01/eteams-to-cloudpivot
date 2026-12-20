# 05 — 表单配置规范

机器可读：`registries/control-registry.json`、`registries/control-property-registry.json`、`registries/formula-registry.json`、`registries/relation-type-registry.json`、`registries/subtable-schema.json`。

## 1. 表单身份与基础信息

- 目录条目：`formId`、`name`、`module(workflow|biaoge)`、`status(enable/...)`、`deleted(bool)`、`designer(new|old)`、`designerLabel`、`categoryId/categoryName`、`formType`、`tableName`、`createTime`、`creator`（ID）、`layoutId/layoutMultiId`、`pageVersion`。
- `getForm`（`{module, form:{id}}`）：`data.id/name/dataCount/systemTable/form.{name,status,describe,orgId,...}`；对停用/目录外表单也可查询（见 15）。
- 校验：`checkNewForm` → `newForm`。

## 2. 字段模型（标准化后统一表达）

`fields[]`：`fieldId`、`name`、`code`（新版 dataKey/columnName；老版字段无 code 时以 fieldId 兜底）、`controlType`、`typeRaw`、`required`、`readOnly`、`hidden`、`display`、`defaultValue{isDefault,content,defaultExtend}`、`options[]`、`optionCount`、`templateId`、`maxLen`、`format`、`placeholder`、`describe`、`subTableId`、`groupTitle`、`order`、`formula`、`conditions`、`validation`、`relation`、`rawConfig`（完整原始属性）。

- 启用表单字段 2655（workflow 1211 / biaoge 1444）；子表字段 216。
- 字段分组/布局：新版由 `comps[].flow` 容器树 + `Collapse/Fold` 标题节点表达；老版由 `layoutDetail` 嵌套与 `Fold/ColumnPanel` 表达；`normalized.pages[]` 与 `fields[].groupTitle` 是归一化后的分组表达。
- 字段级元数据（启用字段）：required 命中、readOnly、hidden、defaultValue、options 等统计见 `control-defaults.json.items[]`。

## 3. 系统字段与普通业务字段

| 维度 | 业务字段 | 系统字段（businessSystemFields） |
| --- | --- | --- |
| 来源 | 表单设计器字段（fields.json / layout comps） | `/api/{module}/business/listBusinessField` |
| 数量 | 2655（启用） | workflow 15 / biaoge 1 |
| 示例 | 合同类型/金额/客户等 | workflow：流程ID(REQUEST_ID)、流程名称、申请人、所属部门等；biaoge：上报id(reportId) |
| 可删除/可编辑 | 是（设计器） | 否（`delete=false`, `formField=false`，仅用于查询/数据联动场景） |
| 出现形态 | 字段控件 | 不在设计器字段列表中作为可编辑字段，仅作为查询/联动数据源 |

## 4. 表单↔流程绑定

- 绑定位于流程 `basic.baseSet.data.data.formId`（数组 `[{id,name,state,module,...}]`）与 `basic.relateForm.data.formId`；66 流程绑定 66 不同表单，63 在目录（56 workflow + 7 biaoge），3 个停用/上报卡片表单（见 15）。一表多流程 0；启用表单被绑定 63（40.13%）、独立 94。

## 5. 数据源模板（表单级选项集）

- 8 模板 / 72 选项 / 72 引用边，详见 07 与 `registries/datasource-template-registry.json`。
