# 06 — 公式、联动及表单业务逻辑规范

机器可读：`registries/formula-registry.json`（50 公式，全部正文 api_verified）、`formula-function-registry.json`（200 函数）、`formula-field-mapping.json`、`field-linkage-registry.json`、`validation-rule-registry.json`、`form-event-registry.json`。

## 1. 公式正文获取（关键结论）

- 新版布局只给引用：`comp.config.ffExpress = {name, id}`（部分字段用 `express` 同构）；老版 `node.express = {excute, name, id, formula?, parameters[]}`（4/6 内联正文）。
- **正文只读接口**：`POST /api/excel/formula/detail`，请求 `{"formulaId":"<id>"}`，响应 `resultJson.data`：
  - `expressSql`（新版规范化公式）、`expressSqlOld`（旧版兼容公式）
  - `parameters[]`：`fieldId, formId, properKey, title, name, module, parent, formulaParentVarList, ...`
  - `returnType`、`dataSources[]`、`module`、`name`、`id`
- 全部 **50** 个公式字段（去重公式 ID 50 个；新版 44 / 老版 6）**50/50 获取到正文**；证据 `evidence/api-calls/a02-formula/details/fd-<id>.json`。
- 示例：`{【华】业务台账（测试）.累计已收款}/{【华】业务台账（测试）.实际应收金额}*100`（returnType=Number）。

## 2. 公式函数注册表

- `POST /api/excel/formula/funcList {}` → **200** 个函数 / **11** 组：字符函数(44)、聚合函数(20)、日期函数(40)、逻辑函数(14)、数学函数(32)、财务函数(1)、自定义拓展函数(1)、查找函数(7)、数据库函数(37)、特殊函数(4)、自定义JS脚本函数(0)。
- 字段：name、chineseName、description、example、result、formatString、paramDescs、paramCount、paramStatuses、returnType、type、validForm。
- 采集公式中实际使用：DATEDIFF×8、IF×7、SUM×5、CONCAT×4、DATEFORMAT×3、LEFT×2、YEAR×1、DATEADD×1、DAYS×1（全部命中注册表）。

## 3. 字段引用与映射

- 正文引用语法 `{表单名.字段标题}`（新版 expressSql）与 `{当前数据.字段标题}`/`{流程表单名.字段标题}`（旧版 expressSqlOld）；同时 parameters[] 提供精确 fieldId/formId/properKey。
- 参数引用 116 条：normalized 中可解析 98、目标字段不在目录/已删除 8、无 formId（当前数据）10。支持子表/跨表/跨模块（workflow↔biaoge）引用。

## 4. 条件联动、校验、事件、按钮

- **老版字段条件规则**：`conditions.condition = {ruleValue, operate(and/or), fields[{fieldId, operate(in/eq/...), values[]/select}]}`，73 个字段（sample_verified）；操作符与样本见 `field-linkage-registry.json`。
- **关联筛选条件**：两版均大量存在 `conditions.filterParams / filterQueryParams`（JSON 字符串：`filterFormDatas[{sourceType:variable|constant, term:eq|in..., sourceFile, fieldId, com_key, ids[]}]`，新版 160 字段、老版 35 字段）。
- **新版字段级显隐/必填/只读条件**：117 个新版布局响应中未发现非空 `condition` / `displayFormula` / `displayFormulaHiddenEmpty` 配置；是否存在独立接口保存：**not_verified**。
- **校验**：`validation` 活跃规则计数见 `validation-rule-registry.json`（required/isMust、typeLen/maxLen/maxlen、regular/regx、customcheck（老版自定义校验串）、isUnique/unique、maxNum/minNum）。布尔在旧版为字符串。
- **按钮**：normalized `buttons` 全 0；新版布局 `config.comButton` 键存在 11 处但均为空数组；老版 `layoutDetail.jsCode` 非空 0 → 未发现真实自定义按钮配置样本（not_verified）。
- **事件**：新版组件 `config.eventGroup` 11 处（4 表单），结构 `[[{type:"CLICKDATA", name:"单击每一条数据", events:[{type:"NewPage", linkInfo:{page:{pageId:"ApprovalDetail",pageName:"流程详情",pageType:"SYSTEMPAGE",openMode:"5"}, params:[...]}}]}]]`；**未见表单级事件/业务规则对象**；前端 `form_button_config.js/form_config.js/form_builder.js` 仅为 UI 静态证据。
- 表单级业务规则接口：未发现（not_verified / needs_dependency）。
