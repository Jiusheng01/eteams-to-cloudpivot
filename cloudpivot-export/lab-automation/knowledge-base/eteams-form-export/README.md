# 泛微 eteams 全量表单配置采集（2026-12-18）

> 归属：泛微 → 奥哲云枢 8.6.51 迁移知识库 · 源配置采集层（表单域）
> 采集入口：`https://weapp.eteams.cn/workflow/workflow_setting/formmanager`
> 交付目录：`D:\奥哲迁移\自动化\eteams-form-export\`（打包件：`D:\奥哲迁移\自动化\eteams-form-export.zip`）
> 上游流程采集：`C:\Users\imac\Desktop\泛微\eteams-workflow-export\`（66 个流程）
> 性质：只读采集，未调用任何保存/发布/删除/改状态/导入写接口；未读取历史业务数据；导出物不含 Cookie/Token/登录凭据。

## 1. 一句话结论

表单管理目录实际启用表单 **157** 个（workflow 64 + biaoge 93，另有 23 个已删除），启用表单 **157/157 全部采集成功（0 失败）**，覆盖新版设计器 115、老版设计器 42，标准化字段 2655 个、子表 42 个、子表字段 216 个；外部关联明细依赖边 235 条（去重表单对 211、跨应用 76）、字段级依赖 386 条、数据源模板 8 个；66 个流程主表单可解析 63 个（流程关联覆盖率 95.45%），启用表单被流程绑定 63 个（40.13%），独立表单 94 个；未解决依赖 19 条。

## 2. 验收指标速查

| 指标 | 启用 | 含已删除 |
| --- | --- | --- |
| 目录表单总数 | **157**（workflow 64 / biaoge 93） | 180（+workflow 删除 23） |
| 采集成功 | **157（100%）** | 180 |
| 采集失败 | **0** | 5（均为已删除表单，3 空布局 + 2 接口返回 form=null） |
| 新版设计器 | **115**（workflow 29 / biaoge 86） | 117 |
| 老版设计器 | **42**（workflow 35 / biaoge 7） | 63 |
| 字段总数 | **2655**（workflow 1211 / biaoge 1444） | 2813 |
| 子表数量 | **42**（workflow 28 / biaoge 14） | 43 |
| 子表内字段数 | 216 | — |
| 控件类型种类 | 46（合并新旧版后，见 control-type-registry.json） | — |
| 数据源模板 | 8 个模板，72 条模板引用边 | — |
| 流程主表单覆盖率 | **95.45%**（63/66 流程） | — |
| 表单被流程绑定率 | 40.13%（63/157）；独立表单 94 | — |
| 关联依赖 | 外部关联明细边 **235**；formRef 边 252；唯一表单对 211；跨应用 76；字段级 386 | — |
| 未解决依赖 | **19**（流程引用表单缺失 3 + 关联目标未解析 16） | — |
| 一表多流程 | 0 | — |

分模块：workflow 启用 64 / 删除 23 / 字段 1211 / 子表 28 / 新 29 老 35；biaoge 启用 93 / 删除 0 / 字段 1444 / 子表 14 / 新 86 老 7。

分组：workflow 3 个分组（【业务申请】3、【财务相关】4、【行政办公】1）+ 未分组 56；biaoge 3 个分组（业务通知协作 68、统计表 10、数据库 9）+ 未分组 6。

## 3. 关键接口与坑位（复用时必读）

| 用途 | 接口 | 要点 |
| --- | --- | --- |
| 表单目录分页 | `POST /api/{apiModule}/form/formmanage/getFormPage` | apiModule=`workflow`（工作流表单）或 `formdatareport`（业务台账/表单报表）；`pageNo/pageSize` 默认 20；`formSearchEntity:{}` 会带出已删除（workflow 87=64 启用+23 删除），`isDelete=1` 单独取删除；`pageSize=200` 可一次全量 |
| 表单分组 | `POST /api/{apiModule}/form/formmanage/getFormCategories` | body `{"module": ...}` |
| 表单详情 | `POST /api/{apiModule}/form/formmanage/getForm` | body `{"module":...,"form":{"id":...}}` |
| 设计器类型判定（权威） | `POST /api/{apiModule}/form/core/checkNewForm` | body `{formId,module}` → `data.newForm` true=新版 / false=老版；与 workflow `getBaseInfoForFormDesigner.data.newDesigner` 交叉校验 |
| 新版基础信息 | `POST /api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner` | 取 `defaultLayoutId`（workflow 模块专用路径） |
| 新版布局 | `POST /api/{apiModule}/form/builder/getFormLayout?formId=` | 返回 `formLayout.pageLayouts[].comps[]`（扁平组件，`config.flow.parent/nodeId/linkedNodes` 成树）、`formLayoutMultiple`、`formBaseSetting`、`formTableList`、`form` |
| 老版布局 | `POST /api/{apiModule}/form/old/findPreviewFrom` | **必须 form-urlencoded**：`formId,module[,layoutMultiId]`；`formLayout.layoutDetail` 为嵌套 JSON 树；老版公式正文在 `express`，子表为 `DataTable/SubTableControl`，子字段在 layoutDetail 子节点 |
| 老版字段布局 | `POST /api/{apiModule}/form/old/findFieldLayoutList` | **必须 JSON body**（form-urlencoded 返回 500） |
| 数据源模板 | `POST /api/form/datasources/queryDataSourcesByTemplateId/<id>`、`queryDataTemplateById`、`/api/formdatareport/biaoge/queryDateDetailsByDetails`（`detailsLevel=1`） | 后两者必须 JSON body（form-urlencoded 返回 415）；模板 ID 从 layout 中 `templateId/dataTemplateId` 递归扫描 |

其他坑位：
- 新版 `getFormLayout` 的字段公式只有 `ffExpress={name,id}` 引用，没有公式正文；正文由 `@weapp/excel` 的 ExcelFormulaSelect 组件独立加载，不在只读布局响应里。
- 老版没有独立字段编码，`code` 以 `fieldId` 兜底并标 `codeSource=null`；新版优先 `dataKey/columnName`。
- 老版布局树中装饰组件（Paragraph/Title/Fold 等无 fieldId）不是字段，解析时须跳过，否则字段重复计数。
- 浏览器内批量采集时后台标签会被定时器节流导致 catalog 阶段卡住：必须把 formmanager 标签置前台、关闭其他研究标签，并发 2、gap 0、单请求超时 20s、重试 3 次。

## 4. 交付物地图（均在 `eteams-form-export/`）

- `catalog/form-catalog.json`：全量目录（ID/名称/编码/所属应用/分组/设计器类型/状态/访问地址/分页证据）
- `catalog/form-groups.json`：分组与计数
- `normalized/forms/<module>/<formId>.json`（180 个）：标准化单表单配置（basic/pages/fields/subtables/relations/buttons/templates/events/rules/configSummary/rawRefs）
- `normalized/form-field-index.json`：全量字段索引（按 formId/fieldId/name/code/controlType）
- `normalized/control-type-registry.json`：46 种控件类型及属性并集、样本字段
- `normalized/data-source-templates.json`：8 个模板及选项明细
- `dependencies/form-dependency-graph.json`：节点/边/跨应用/外部关联明细/字段级依赖/未解决依赖/missingFormCatalog
- `workflow-mapping/form-workflow-mapping.json`：workflowToForm / formToWorkflow / oneFormMultipleWorkflows / independentForms / unresolvedWorkflowFormReferences
- `evidence/api-catalog.json` + 抓包 JSON + `evidence/frontend/`：接口与前端证据
- `logs/export-progress.json`、`logs/failed-forms.json`：断点续跑进度与失败清单
- `reports/completeness-report.json`、`reports/report.md`：验收报告
- `raw/`：原始 API 响应原样落盘（`raw/forms/<module>/<formId>/{detail,checkNewForm,baseInfo,layout|preview+fields,templates/*,_meta}.json`、`raw/catalog/*`、`raw/dictionaries/*`、`raw/probe/*`、`raw/tools/form_exporter.js`）
- `tools/`：`form_exporter.js`（浏览器内同源批量采集器）、`sink_server.py`（127.0.0.1:8767 落盘）、`cdp_net_capture.mjs`、`cdp_nav.mjs`、`build_form_export.py`（raw→catalog/normalized）、`build_mapping_reports.py`（依赖/流程映射/报告）；`tools/probes/` 为研究阶段一次性探测脚本

复现顺序：启动 `sink_server.py 8767` → 已登录 Chrome 打开 formmanager → 通过 CDP 注入 `form_exporter.js` 执行 `__eteamsFormExporter.make({...}).start()` → `python tools/build_form_export.py` → `python tools/build_mapping_reports.py`。

## 5. 表单 ↔ 流程关联要点

- 66 个流程（来自 `eteams-workflow-export`）主表单取自 `basic.baseSet.response.data.data.formId[0]`（`basic.relateForm.response.data.formId` 同值）。
- 63 个可解析：56 个绑定 workflow 表单、7 个绑定 biaoge 表单；3 个绑定『上报卡片』表单不在表单管理目录：4742760985896824065（日营业报告）、4742762768484394776（周营收报表）、4745114955914066589（外勤协助申请表）。
- 66 个流程主表单 ID 互不相同 → 当前配置一表多流程为 0；表单内『关联流程/关联表单』字段产生的关系记录在依赖图。
- 跨应用引用 Top：地址池 3155597513032468371（biaoge/old，88 字段引用）、合同台账 7962678682880711187（biaoge/old，84）、代理商价格库 4742640425541872793（biaoge/old，15）、【华】业务台账 1257851786304274433（biaoge/new，10）。

## 6. 未解决依赖与缺口（迁移前需人工/补采确认）

- 流程引用但不在表单目录：3 个上报卡片表单（见上）。
- 关联目标未解析 16 条：13 条源字段目标 formId 为空（多为测试表单/未配置完成字段，如全量控件测试、BL00碑林…）；2 条指向 `1262952712939282433`【华】差旅制度（不在表单目录）；另有 1 条目标表单 ID 为空占位。
- 尚未采集：新版公式正文；新版表单级事件/业务规则独立定义（布局接口未返回、未发现可验证只读接口）；5 个已删除且不可读表单（非启用）；上报卡片 3 个表单；历史业务数据与组织权限（按安全边界不采集）。

## 7. 对云枢迁移的用法

- 用 `normalized/control-type-registry.json` 做泛微 46 类控件 → 云枢 50 控件映射；子表对应云枢 Sheet/子表；`relations` + `dependencies` 对应 RelevanceForm/RelevanceFormEx 及筛选条件、字段映射；`templates` 对应下拉/选项数据源（8 个模板）。
- 新版表单的 `ffExpress` 仅引用，迁移公式需回到源表单设计器或运行时另行补齐；老版表单 `formula` 正文可直接读取。
- 依赖图用于确定迁移批次：地址池、合同台账是跨应用被引用最多的核心台账，应优先迁移并保持表单编码/字段编码稳定。

## 8. 关联知识库条目

- 流程配置：`C:\Users\imac\Desktop\泛微\eteams-workflow-export\`（66 个 workflow JSON，53MB）
- 合同台账单表与 13 表单依赖：`C:\Users\imac\Desktop\泛微\eteams-dependency-7962678682880711187\`
- 云枢侧对照：`cloudpivot-export\lab-automation\agents\02-relations`（关联/子表）、`03-forms`（表单/公式/校验）、`06-automation`（API 注册表）
