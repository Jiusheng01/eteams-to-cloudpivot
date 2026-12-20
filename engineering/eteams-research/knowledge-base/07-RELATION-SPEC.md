# 07 — 关联字段配置规范

机器可读：`registries/relation-type-registry.json`、`relation-property-registry.json`、`external-detail-schema.json`、`datasource-template-registry.json`、`dependency-graph.json`、`unresolved-dependencies.json`。

## 1. 类型与行为判定（按真实 JSON 结构，不按名称）

| 类型 | 控件/编码 | 行为 | 存储数据 | 数量（启用） | 验证等级 |
| --- | --- | --- | --- | --- | --- |
| external_related_detail | FormComponent | 引用数据 + 动态过滤 + 字段映射 | 否（保存被引用记录 ID/展示值） | 235 字段（211 去重对，跨应用 76） | cross_sample_verified |
| relation_subtable_display | SubTable(新)/SubTableControl(老) | 动态查询展示多条记录列表 | 否 | 19 控件（新 12 / 老 7；11 表单） | api_verified |
| embedded_subtable | DetailTable(新)/DataTable(老) | 主表内嵌多行明细 | 是 | 30（新 17 / 老 13） | cross_sample_verified |
| other_relation | CustomerComponent/ContactComponent/Task/Document/Clue/Chance/... | 外部业务对象引用（CRM/协同） | 否 | 174 字段 | cross_sample_verified |
| related_workflow | Workflow | 引用审批流程/流程绑定表单 | 否 | 14 字段（4 目标为空） | sample_verified |
| datasource_template | DataSource / templateId | 动态查询选项模板 | 否 | 13 DataSource 字段；8 模板 | sample_verified |

## 2. 外部关联明细（FormComponent）

- `relation` 对象：`kind=external_related_detail`、`targetFormId/targetFormName`、`filterParams`、`filterQueryParams`、`conditionOperate(and/or)`、`isAllFormData`、`fieldIds`、`selectColumn`、`columnFields`、`relateField`、`dataTitle`、`isAddForRelation`。
- 过滤结构：`filterParams = {"filterFormDatas":[{"sourceType":"variable","term":"eq","sourceFile":"<本表字段>","fieldId":"<目标字段>","com_key":"Text"}]}`；常量过滤 `sourceType=constant, ids[]`。
- 语义：单条引用 + 动态过滤查询目标记录（不复制业务数据）；`dataTitle` 指定展示字段（如 name）。
- 目标 Top：地址池 3155597513032468371（88 引用）、合同台账 7962678682880711187（84）、代理商价格库 4742640425541872793（15）。
- 14 个字段目标为空 → 空配置占位（见 15）。

## 3. 合同台账（7962678682880711187）外部关联明细案例

- **4 个 SubTableControl**（关联子表展示，非内嵌子表、不存储数据）：
  - 收款记录 → 收款登记单 1622678715168511432
  - 批量收款记录 → 批量收款登记 5215406004536154952
  - 开票记录 → 发票申请 7412562138404652952
  - 退款记录 → 退款与业务支出申请表 798762169432637464
- 结构：`title, sformId, formName, smodule=workflow, workflowId, fieldIds[]("fieldId_标题" 显示列), filterParams, filterQueryParams, conditionOperate, filterIsNull, orderContent, showNumCount, isShow, isFilterSub`。
- 另 7 个 FormComponent 外部关联字段（地址编号新池/原池→地址池、关联原合同台账→自引用、待转让公司→转让公司 1476375813087611457、关联标准/中介/终端定价→代理商价格库）与 2 个 other_relation（关联客户/关联中介）。样本：`samples/contract-ledger-subtable-controls.json`、`samples/external-related-detail-sample.json`。

## 4. 数据源模板

- 8 个模板（如 地址池状态 11 选项），72 选项、72 字段引用边；三接口：`queryDataSourcesByTemplateId/{id}`、`queryDataTemplateById`、`queryDateDetailsByDetails`；模板可被字段 rawConfig `templateId/dataTemplateId` 引用。

## 5. 依赖图与循环

- 扩展图：795 边 = 基础 776 + 新增 SubTableControl 展示边 19（解析目标 18）；自环 2 个（合同台账自引用）；检测到业务互引环路组 12 组。
- 既有依赖图未含 SubTableControl（AUD-02），本知识库已修订口径：内嵌存储子表 30 + 关联子表展示 19。
