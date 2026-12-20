# 08 — 子表配置规范

机器可读：`registries/subtable-schema.json`（内嵌存储子表 30 个：新 17 / 老 13，子表字段 216）与 `registries/external-detail-schema.json`（关联子表展示 19 个）。

## 1. 两种“子表”必须区分

| 维度 | 内嵌存储子表（DataTable / DetailTable） | 关联子表展示（SubTableControl / SubTable） |
| --- | --- | --- |
| 数据存储 | 是，主表 1:N 子表字段随主记录存储 | 否，仅保存显示列/筛选条件，运行时动态查询其它流程表单提交记录 |
| 新版编码 | `type=DetailTable`, `componentKey=DataTable` | `type=SubTable`, `config.dataset={id,text,type:LOGIC,module,groupId}, componentKey=SubTableControl` |
| 老版编码 | `componentKey=DataTable` | `componentKey=SubTableControl`（仅存在于 preview.layoutDetail；老版 normalized 漏收 7 个） |
| 数量 | 30（新 17 / 老 13；涉及启用表单 28 个含两类子表） | 19（新 12 / 老 7；11 表单，其中合同台账 4 个） |
| 关键配置 | subFormId/subTableId、dataKey、thArray、defaultRows/maxRows、allowAdd/allowDelete、defaultPageSize/enablePaging、totalLine、frozenColumn、fieldWrites/fieldReads | sformId/dataset、fieldIds 显示列、filterParams/filterQueryParams、conditionOperate、orderContent 排序、showNumCount、isShow、eventGroup（行事件） |

## 2. 内嵌子表结构

- 主表 `formId` 与子表 `subFormId/subTableId` 关联；子表字段是独立字段定义（formId=子表 subFormId 或父表 fields[] 中 subTableId 指向），启用子表字段 216。
- 新版 DetailTable config 关键键：`showSerial, type, thArray, subFormId, layoutDetail, componentKey, flow, layout, name, dataKey, formId, showOrder, describe, placeholder, title, dataCount, order, tableName, isImport, allowDelete, defaultPageSize, duplicatedField, enableCardEdit, defaultRows, allowAdd, frozenColumn, totalLine, mergedFields, enablePaging, isNewVersion`。
- 老版 DataTable 节点属性：`showSreial/NOShow, defaultRows, totalLine, title, required, subFormId, thArray, maxRows, fieldWrites, componentKey, order, formId, fieldReads, relateMultiple, isImport, isDran, frozenColumn, isNewVersion, requiredRows, tempId`。

## 3. 关联子表展示（SubTableControl）

- 新版 SubTable 通过 `dataset` 指向 workflow 报告数据集（如 `{id:"1258206572074639378", text:"【华】收款登记单", module:"workflow", type:"LOGIC"}`），支持 `bindLinkToDataSet`、`customPage/customPageSize`、`hideDatasetTopBtns`、`hideForNoData`、`eventGroup`（如 CLICKDATA→NewPage 流程详情）。
- 老版 SubTableControl 详见 07 合同台账案例与 `samples/contract-ledger-subtable-controls.json`。
- 子表中“收款记录/批量收款记录/开票记录/退款记录”等属于关联子表展示，不是内嵌子表——迁移时必须按“关联列表/引用查询”语义处理，不能当明细表建子表模型。
