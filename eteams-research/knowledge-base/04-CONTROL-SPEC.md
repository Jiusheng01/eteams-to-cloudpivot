# 04 — 控件与属性注册表

机器可读：`registries/control-registry.json`（445 条，含平台注册 414 组件）、`control-property-registry.json`（字段控件 46 类 rawConfig 属性 + 新版 55 类 / 老版 41 类组件属性）、`control-defaults.json`、`control-evidence-index.json`。

## 1. 口径

- **启用业务字段控件 43 类**（157 表单 2655 字段 `controlType` 去重）；**含已删除共 46 类**：仅已删除表单出现的 3 类为 `Switch`、`EinvoiceComponent`、`PositionComponent`（各 1 字段）。
- **设计器组件**：新版 `comps[].type` 55 类（含布局容器/装饰）、老版 `componentKey` 41 类。
- **平台注册**：`allFields.json` 414 个（prop=EB 244 / FORM 100 / 未标 70；含企业浏览器 EB 插件组件与容器）；`formComponent.json` 设计器组件池 12 组；`designerComponentList.json` 175 个 ebuilder 组件。已注册但未在业务表单字段出现的条目全部保留在 `control-registry.json`（`usedInDesignerOnlyNotInForms=true`）。
- **系统字段**：workflow 15 个（`REQUEST_ID` 流程ID 等，`formField=false` 仅查询/数据联动场景）、biaoge 1 个（`reportId` 上报id）。

## 2. 启用字段控件 Top 50（按字段数）

| 控件 controlType | 名称 | 行为类别 | 启用字段 | 启用表单 | 设计器 | 验证等级 |
| --- | --- | --- | ---: | ---: | --- | --- |
| Text | 单行文本 | data_input | 566 | 148 | new,old | cross_sample_verified |
| Select | 下拉单选框 | data_input | 311 | 113 | new,old | cross_sample_verified |
| DateComponent | - | data_input | 265 | 123 | new,old | cross_sample_verified |
| NumberComponent | - | data_input | 259 | 56 | new,old | cross_sample_verified |
| FormComponent | - | relation_reference_or_datasource | 235 | 112 | new,old | cross_sample_verified |
| RadioBox | 单选框 | data_input | 194 | 109 | new,old | cross_sample_verified |
| Employee | 人员选择 | org_or_system_reference | 188 | 119 | new,old | cross_sample_verified |
| TextArea | 多行文本 | data_input | 165 | 125 | new,old | cross_sample_verified |
| CustomerComponent | - | relation_reference_or_datasource | 138 | 103 | new,old | cross_sample_verified |
| FileComponent | - | data_input | 72 | 49 | new,old | cross_sample_verified |
| Money | 金额 | data_input | 48 | 21 | new,old | cross_sample_verified |
| CheckBox | 复选框 | data_input | 41 | 29 | new,old | cross_sample_verified |
| Phone | 电话 | data_input | 25 | 12 | new,old | cross_sample_verified |
| Department | 部门选择 | org_or_system_reference | 20 | 18 | new,old | cross_sample_verified |
| Workflow | - | relation_reference_or_datasource | 14 | 11 | new,old | cross_sample_verified |
| ContactComponent | - | data_input | 14 | 8 | new,old | cross_sample_verified |
| DataSource | 数据源 | relation_reference_or_datasource | 13 | 7 | old | cross_sample_verified |
| ODocReceiveComponent | - | data_input | 12 | 6 | old | cross_sample_verified |
| DateInterval | - | data_input | 12 | 10 | new,old | cross_sample_verified |
| Mobile | 手机 | data_input | 7 | 7 | new,old | cross_sample_verified |
| ImageComponent | - | data_input | 7 | 5 | new,old | cross_sample_verified |
| SignatureComponent | - | data_input | 5 | 5 | new,old | cross_sample_verified |
| SerialNumber | - | data_input | 4 | 4 | new,old | cross_sample_verified |
| TimeComponent | - | data_input | 4 | 2 | new | cross_sample_verified |
| Task | 关联任务 | data_input | 3 | 2 | new | cross_sample_verified |
| City | 城市 | org_or_system_reference | 3 | 2 | new | cross_sample_verified |
| Email | 邮箱 | data_input | 3 | 2 | old | cross_sample_verified |
| AttendComponent | - | data_input | 3 | 2 | new,old | cross_sample_verified |
| Document | 关联文档 | data_input | 2 | 1 | new,old | cross_sample_verified |
| IDCard | 身份证 | data_input | 2 | 2 | new,old | cross_sample_verified |
| QrAndBarCode | 二维/条形码 | data_input | 2 | 1 | new | cross_sample_verified |
| ActivityComponent | - | data_input | 2 | 1 | new | cross_sample_verified |
| ChanceComponent | - | data_input | 2 | 1 | new | cross_sample_verified |
| ClueComponent | - | data_input | 2 | 1 | new | cross_sample_verified |
| CompetitorComponent | - | data_input | 2 | 1 | new | cross_sample_verified |
| QuoteComponent | - | data_input | 2 | 1 | new | cross_sample_verified |
| WorkreportComponent | - | data_input | 2 | 1 | new | cross_sample_verified |
| ComboSelect | - | data_input | 1 | 1 | old | cross_sample_verified |
| ProgressBar | 进度条 | data_input | 1 | 1 | new,old | cross_sample_verified |
| EmployeeOrganization | 人员组织多选 | org_or_system_reference | 1 | 1 | new | sample_verified |
| EmployeeScope | 人员范围选择 | org_or_system_reference | 1 | 1 | new | sample_verified |
| RelateBrowser | 关联浏览 | relation_reference_or_datasource | 1 | 1 | new | sample_verified |
| RelateTag | 关联标签 | relation_reference_or_datasource | 1 | 1 | new | sample_verified |

## 3. 属性定义

- 语义属性（跨控件通用）：`required/isMust`、`readOnly/isReadOnly/disableEdit`、`hidden/display/isShow/isHide`、`defaultValue{isDefault,content,defaultExtend}`、`options[]{name,valueKey,order,defOption,other,children}`、`validation`（见 06）、`condition`（见 06）、`formula`（ffExpress/express，见 06）、`layout/titleLayout/columnRatio/columnName/labelObj/styles`、`templateId/dataTemplateId`、`relation`（见 07）。
- 逐控件属性出现频次/类型/样本值：`control-property-registry.json.items[]`（每个属性含 presentCount/presentRatio/dataTypes/examples/jsonPath/verificationLevel）。
- 新版布局组件属性：`newLayoutComponentProperties[]`（topLevelKeys / configKeys / sampleConfigValues / packages / categories / props）；老版 `oldLayoutComponentProperties[]`。
- 默认值：`control-defaults.json`（字段级 required/readOnly/hidden/hasDefault/option 统计 + rawConfig 标量属性占比≥60% 的主导默认值，标 sample_verified；**不是**平台 schema 出厂默认——出厂默认未获取，列 needs_experiment）。
- 验证等级分布（registry items）：{"api_verified": 41, "cross_sample_verified": 39, "sample_verified": 7, "static_verified": 358}。

## 4. 已知限制

- 414 注册组件与 55/41 设计器组件仅按 type 精确匹配，EB 业务插件组件的表单字段语义未逐一验证（static_verified 仅注册存在）。
- 属性枚举值（category 码、applyStyle、displayType 等）未完整解析；前端默认 props 未逐组件抽取（后续可用 `evidence/frontend/newdesigner/*.js` 增强）。
- old 字符串布尔 `"true"/"false"` 在标准化时已归一化为布尔，但 rawConfig 保留原始字符串。
