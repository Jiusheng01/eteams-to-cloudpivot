# 泛微 eteams 全量表单配置采集报告

生成时间：2026-12-18T17:54:19

## 1. 采集范围与入口

- 表单管理入口：https://weapp.eteams.cn/workflow/workflow_setting/formmanager
- 实际网络请求发现：表单列表 `POST /api/workflow/core/form/formmanage/getFormPage`；分组 `POST /api/workflow/core/form/formmanage/getFormCategories`。
- 同时发现业务台账表单管理入口：`POST /api/formdatareport/form/formmanage/getFormPage`，本次一并全量采集，形成 workflow(工作流) 与 biaoge(业务台账) 两个应用的完整表单目录。
- 全部通过已登录页面内同源只读 fetch 批量采集，原始响应原样落盘 `raw/`；未调用任何保存/发布/删除/修改接口，未读取历史业务数据，未保存 Cookie/Token。

## 2. 验收指标

| 指标 | 数值 |
| --- | --- |
| 表单管理目录实际启用表单总数 | **157**（workflow 64 + biaoge 93） |
| 目录中已删除表单数 | 23（workflow 23） |
| 目录全部表单（含已删除） | 180 |
| 成功采集数量（启用） | **157 / 157（100%）** |
| 成功采集数量（含已删除可读） | 180 / 180 |
| 失败采集数量（启用） | **0** |
| 失败采集数量（含已删除） | 5（全部为已删除表单：3 个空布局 + 2 个接口 form=null） |
| 新版设计器表单数（启用 / 含已删除） | **115 / 117** |
| 老版设计器表单数（启用 / 含已删除） | **42 / 63** |
| 字段总数（启用 / 含已删除） | **2655 / 2813** |
| 子表数量（启用 / 含已删除） | **42 / 43** |
| 子表内字段数（启用） | 216 |
| 关联依赖数量（外部关联明细引用边 / 去重表单对 / 跨应用边） | **235 / 211 / 76** |
| 字段级依赖数量 | 386 |
| 数据源模板数 / 模板引用边 | 8 / 72 |
| 流程关联覆盖率（流程主表单可解析） | **95.45%**（63 / 66 个流程） |
| 表单被流程绑定覆盖率（启用表单） | 40.13%（63 / 157） |
| 独立表单（未被流程绑定，启用） | 94 |
| 一个表单对应多个流程 | 0 |
| 未解决依赖数量 | 19（流程引用表单缺失 3 + 表单关联目标未解析 16） |

## 3. 分模块 / 设计器分布

| 模块 | 启用 | 已删除 | 启用字段 | 启用子表 | 新版(启用) | 老版(启用) |
| --- | --- | --- | --- | --- | --- | --- |
| 工作流（流程表单） (workflow) | 64 | 23 | 1211 | 28 | 29 | 35 |
| 业务台账（表单报表） (biaoge) | 93 | 0 | 1444 | 14 | 86 | 7 |

## 4. 表单分组

### 工作流（流程表单）

| 分组ID | 分组名称 | 表单数 |
| --- | --- | --- |
| 1622504540165181589 | 【业务申请】 | 3 |
| 7413063353624676516 | 【财务相关】 | 4 |
| 1623063354268580148 | 【行政办公】 | 1 |
| (未分组) | — | 56 |

### 业务台账（表单报表）

| 分组ID | 分组名称 | 表单数 |
| --- | --- | --- |
| 864128097055203392 | 业务通知协作 | 68 |
| 864128281747185664 | 统计表 | 10 |
| 864128131325894657 | 数据库 | 9 |
| (未分组) | — | 6 |

## 5. 分页机制与总数

- workflow：`getFormPage` 每页 20 条，共 4 页（20/20/20/4），`totalCount=64`；`pageSize=200` 一次返回 64 条；`formSearchEntity={}` 返回含已删除共 87 条，`isDelete=1` 返回已删除 23 条。
- biaoge：`getFormPage` 每页 20 条，共 5 页（20/20/20/20/13），`totalCount=93`；`pageSize=200` 一次返回 93 条，无已删除记录。
- 分页原始响应：`raw/catalog/workflow_page_p1..p4_size20.json`、`raw/catalog/biaoge_page_p1..p5_size20.json`；全量：`raw/catalog/workflow_forms_all.json`、`raw/catalog/biaoge_forms_all.json`。

## 6. 新版/老版设计器兼容

- 设计器类型判定采用权威接口 `POST /api/{apiModule}/form/core/checkNewForm`（data.newForm），并与 workflow 的 `getBaseInfoForFormDesigner.data.newDesigner` 交叉校验。
- 新版：`getBaseInfoForFormDesigner`（workflow）→ `getFormLayout`（pageLayouts/comps 扁平组件树，含 flow 关系、字段完整属性、子表、选项、模板引用、关联字段、校验等）；模板通过 `queryDataSourcesByTemplateId` + `queryDateDetailsByDetails` 采集。
- 老版：`findPreviewFrom`（form-urlencoded，`layoutDetail` 嵌套布局树，含 express 公式正文、options、condition、relateField 等）+ `findFieldLayoutList`（JSON body）+ `queryDataTemplateById`/`queryDateDetailsByDetails`。
- 去重：按 `module/formId` 去重；断点续跑：已 complete 的表单跳过；重试：单请求最多 3 次；并发：2；每表单写入 `_meta.json` 记录请求清单、错误与警告。

## 7. 表单与流程关联

- 复用早上采集的 66 个流程配置（C:\Users\imac\Desktop\泛微\eteams-workflow-export），解析每个流程 `baseSet.data.formId` 主表单绑定。
- 66 个流程主表单可解析 63 个（覆盖率 95.45%），其中 7 个流程绑定 biaoge 业务台账表单，56 个绑定 workflow 流程表单，3 个绑定『上报卡片』表单不在当前表单管理目录。
- 66 个流程主表单 ID 互不相同：当前配置中一个表单被多个流程绑定的情况为 0；表单内『关联流程』/关联表单字段产生的关系记录在依赖图中。
- 启用表单中 63 个被流程绑定，94 个为独立表单（workflow 8、biaoge 86）。
- 未解决流程引用表单：【上报卡片】日营业报告(4742760985896824065)、【上报卡片】周营收报表(4742762768484394776)、【上报卡片】外勤协助申请表(4745114955914066589)。

### 跨应用表单引用（workflow ↔ biaoge）

- 跨应用引用边共 76 条，以下为目标表单被引用次数 Top 15：

| 目标表单 | 目标模块 | 目标设计器 | 被引用字段数 |
| --- | --- | --- | --- |
| 地址池 (3155597513032468371) | biaoge | old | 88 |
| 合同台账 (7962678682880711187) | biaoge | old | 84 |
| 代理商价格库 (4742640425541872793) | biaoge | old | 15 |
| 【华】业务台账 (1257851786304274433) | biaoge | new | 10 |
| 【华】会所业务科目 (1255609040196460545) | biaoge | new | 5 |
| 【华】文号管理 (1341717199058509863) | biaoge | new | 4 |
| 合同台账（翻新） (1326513272365154304) | biaoge | new | 3 |
| 转让公司 (1476375813087611457) | biaoge | old | 3 |
| 【培】学生人员表 (1320935458563080192) | biaoge | new | 2 |
| 【华】业务台账（测试） (1343952501802696705) | biaoge | new | 2 |
| None (1262952712939282433) | None | None | 2 |
| 签约公司 (7585777790869337232) | biaoge | old | 2 |
| 税率表 (788479193142255617) | biaoge | old | 2 |
| 学生成绩总表 (1320179385340723219) | biaoge | new | 1 |
| D.工商场勘协助表 (865702571818156033) | biaoge | new | 1 |

## 8. 未解决依赖

### 流程引用但不在表单目录的表单

| 表单ID | 表单名称 | 所属流程 | 原因 |
| --- | --- | --- | --- |
| 4742760985896824065 | 【上报卡片】日营业报告 | 日营业报告 (4742760985896824065) | 上报卡片/非表单管理目录 |
| 4742762768484394776 | 【上报卡片】周营收报表 | 周营收报表 (4742762768484394776) | 上报卡片/非表单管理目录 |
| 4745114955914066589 | 【上报卡片】外勤协助申请表 | 外勤协助申请表 (721697060238852096) | 上报卡片/非表单管理目录 |

### 表单关联目标未解析

| 源表单 | 源字段 | 目标表单ID | 目标名称 | 原因 |
| --- | --- | --- | --- | --- |
| BL00碑林2023和2024年0申报的公司清单 | 地址编号（新） | - | - | 目标表单 ID 为空 |
| BL00碑林2023和2024年0申报的公司清单 | 地址编号（原） | - | - | 目标表单 ID 为空 |
| 全量控件测试 | 关联流程 | - | - | 目标表单 ID 为空 |
| 全量控件测试 | 关联流程 | - | - | 目标表单 ID 为空 |
| 全量控件测试 | 关联上报 | - | - | 目标表单 ID 为空 |
| 全量控件测试 | 关联上报 | - | - | 目标表单 ID 为空 |
| E.申请工商异常处理 | 地址池 | - | - | 目标表单 ID 为空 |
| 【华】工资审批表 | 关联合同 | - | - | 目标表单 ID 为空 |
| 立项申请单 | 标准费率表查询 | - | - | 目标表单 ID 为空 |
| 【华】执业通知书 | 业务科目 | - | - | 目标表单 ID 为空 |
| 【华】报告审签表 | 业务科目 | - | - | 目标表单 ID 为空 |
| 【华】出差审批单 | 费用查询 | 1262952712939282433 | 【华】差旅制度 | 目标表单不在当前表单管理目录中 |
| 【华】出差报销单 | 差旅补贴标准 | 1262952712939282433 | 【华】差旅制度 | 目标表单不在当前表单管理目录中 |
| 报告审签表修改测试 | 业务科目 | - | - | 目标表单 ID 为空 |
| 报销 | 关联审批流程 | - | - | 目标表单 ID 为空 |
| 外勤协助申请表 | 关联合同审批单 | - | - | 目标表单 ID 为空 |

## 9. 尚未采集的配置项

- 新版设计器函数公式正文（getFormLayout 仅返回 ffExpress={name,id} 引用；公式详情由 @weapp/excel ExcelFormulaSelect 组件独立加载，未在本次只读接口响应中暴露）
- 新版设计器表单级事件/业务规则独立定义（若存在独立配置接口，当前设计器布局响应未返回，未发现可验证的只读列表接口）
- 已删除且无布局的 3 个表单（layoutDetail 为空）与 2 个接口返回 form=null 的已删除表单（均非启用表单）
- 流程绑定但不在表单管理目录的 3 个上报卡片表单（4742760985896824065、4742762768484394776、4745114955914066589）
- 表单历史业务数据、组织权限明细（按安全边界不采集）

## 10. 核心交付文件

- **catalog**: `catalog/form-catalog.json`, `catalog/form-groups.json`
- **normalized**: `normalized/forms/<module>/<formId>.json`, `normalized/form-field-index.json`, `normalized/control-type-registry.json`, `normalized/data-source-templates.json`
- **dependencies**: `dependencies/form-dependency-graph.json`
- **workflowMapping**: `workflow-mapping/form-workflow-mapping.json`
- **evidence**: `evidence/api-catalog.json`, `evidence/formmanager-reload-network.json`, `evidence/formmanager-reload-network2.json`, `evidence/new-designer-network.json`
- **logs**: `logs/export-progress.json`, `logs/failed-forms.json`
- **reports**: `reports/completeness-report.json`, `reports/report.md`
- **原始响应**: `raw/forms/<module>/<formId>/`（detail/checkNewForm/baseInfo/layout 或 preview+fields/templates/_meta）
- **规范化单表单**: `normalized/forms/<module>/<formId>.json`（180 个）

## 11. 原始证据与安全边界

- 原始响应文件 1215 个，合计 11.10 MB，位于 `raw/`；网络请求证据位于 `evidence/`。
- 仅调用只读查询接口；未调用 saveForm/saveFormAndLayout/deleteForm/updateFormStatus/copyForm/xmlImport/publish 等写接口；未读取历史业务数据；导出物不含 Cookie/Token/登录凭据。

## 12. 失败表单清单

| 表单ID | 表单名称 | 模块 | 设计器 | 分类 | 说明 |
| --- | --- | --- | --- | --- | --- |
| 5215769846611194893 | 退款申请 | workflow | old | deleted_form_empty_layout | 该表单在表单管理目录中标记为已删除(delete=true)，仅保留原始接口响应作为证据，不纳入启用表单统计 |
| 5215044317981383996 | 地址逾期通知 | workflow | old | deleted_form_empty_layout | 该表单在表单管理目录中标记为已删除(delete=true)，仅保留原始接口响应作为证据，不纳入启用表单统计 |
| 5215044142500266763 | 税务关网报解异常 | workflow | old | deleted_form_empty_layout | 该表单在表单管理目录中标记为已删除(delete=true)，仅保留原始接口响应作为证据，不纳入启用表单统计 |
| 1622484353993912923 | 员工健康日报 | workflow | old | deleted_form_unavailable | 该表单在表单管理目录中标记为已删除(delete=true)，仅保留原始接口响应作为证据，不纳入启用表单统计 |
| 1622484353999012932 | 还款 | workflow | old | deleted_form_unavailable | 该表单在表单管理目录中标记为已删除(delete=true)，仅保留原始接口响应作为证据，不纳入启用表单统计 |
