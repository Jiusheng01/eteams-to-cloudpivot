# 泛微 e-teams 源端配置研究 — 共享研究简报（只读）

本文件由主智能体维护，子智能体只读。最后更新：2026-12-18T18:25+08:00

## 1. 任务边界（硬约束）

- 只研究**泛微 e-teams 源端**；不碰奥哲云枢（`cloudpivot.example.invalid`、`cloudpivot-export/`、`lab-automation/`），不修改任何平台配置。
- 只读：禁止调用 save/update/delete/create/publish/import/copy/remove/submit/approve/send/notify 等写接口；禁止触发审批、通知、导出业务数据；禁止读取/保存 Cookie、Token、密码、请求头。
- 禁止采集历史业务数据与完整组织/人员/权限明细；只记录配置引用结构（字段、类型、引用ID），对真实姓名等个人信息在交付物中脱敏（可用 ID 或占位符）。
- 每个子智能体**只写自己的目录** `eteams-research/agents/<NN-name>/`（可创建子目录）。不要修改根目录文件、其他 agent 目录、`knowledge-base/`、`source-ir/`、`tools/`、`evidence/`、`logs/`。
- 已有采集成果 `eteams-form-export/`、`eteams-workflow-export/`、桌面 `泛微/` 均为**只读**资料，禁止修改、移动、覆盖。
- 真实只读 API 调用必须经过共享网关 `eteams-research/tools/eteams_api.mjs`（内置文件锁+串行+限速+写接口白名单拦截），**禁止**绕过网关直接用 CDP/MCP/curl 操作 eteams 页面。浏览器同一时刻只允许一个进程使用（网关已加锁）。
- 控制调用量：优先复用已有 raw 响应与前端 JS；确有必要再调真实接口。默认每批 ≤30 请求，网关默认间隔 350ms，不要批量抓取全量业务数据。
- 所有结论必须落盘到文件，不能只留在回复里。完成后在各自目录写 `report.md`，并给出输出文件清单与统计。

## 2. 已有成果位置（只读）

| 资料 | 路径 | 说明 |
| --- | --- | --- |
| 表单目录 | `D:/奥哲迁移/自动化/eteams-form-export/catalog/form-catalog.json` | 180 表单（启用157+已删除23） |
| 标准化表单 | `.../eteams-form-export/normalized/forms/<module>/<formId>.json` | 180 个；字段/子表/关联/模板/事件占位 |
| 表单字段索引 | `.../normalized/form-field-index.json` | 全量字段 |
| 控件类型注册表（旧） | `.../normalized/control-type-registry.json` | 46 类（含 3 类仅见于已删除表单） |
| 数据源模板 | `.../normalized/data-source-templates.json` | 8 个模板/72 选项 |
| 依赖图 | `.../dependencies/form-dependency-graph.json` | 235 外部关联明细边、386 字段级依赖、19 未解决 |
| 流程映射 | `.../workflow-mapping/form-workflow-mapping.json` | 66 流程→表单，63 解析，3 上报卡片缺失 |
| 原始响应 | `.../raw/forms/<module>/<formId>/` | detail/checkNewForm/baseInfo/layout 或 preview+fields/templates/_meta；共1215文件 |
| 原始目录/字典 | `.../raw/catalog/`、`.../raw/dictionaries/` | getFormPage 分页、表单组件、全字段、业务系统字段、设计器组件列表等 |
| 前端JS证据 | `.../evidence/frontend/` | `form_manage.js`、`workflow_cus_form_manager.js`、`newdesigner/*.js`（含 lib_formbuilder/config/related_config 等） |
| 网络抓包 | `.../evidence/*.json`、`api-catalog.json` | 表单管理页/新版设计器请求样本 |
| 采集工具 | `.../tools/form_exporter.js`、`build_form_export.py`、`build_mapping_reports.py` | 可复用的接口调用与规范化逻辑 |
| 66 流程导出 | `C:/Users/imac/Desktop/泛微/eteams-workflow-export/` | `workflow-list.json`、`workflows/<id>.json`（含 nodes/links/basic/rawFiles 原始响应）、api-catalog、dependency-map、completeness-report |
| 合同台账专项 | `C:/Users/imac/Desktop/泛微/eteams-7962678682880711187/`、`eteams-dependency-7962678682880711187/` | 老版合同台账字段/子表/依赖/数据源模板原始响应 |
| 流程采集工具 | `D:/奥哲迁移/自动化/eteams-workflow-export/` | exporter.js / collector.py / build_export.py / README |

## 3. 独立复核基线（2026-12-18T18:21，见 `reports/baseline-verification.json`）

- 目录：总180 = 启用157（workflow 64 + biaoge 93）+ 已删除23（全部 workflow）。
- 设计器（启用）：新版 115 / 老版 42；已删除：新版 2 / 老版 21。
- 标准化：157/157 存在；字段 2655；子表 42；子表字段 216；**启用表单字段 controlType 去重 43 类**（旧注册表 46 类含仅存在于已删除表单的 Switch / EinvoiceComponent / PositionComponent 各 1 字段）。
- 原始响应 1215 文件 / 11.64MB。
- 依赖图：nodes 272、edges 776、外部关联明细 235 边（去重 211 对、跨应用 76）、字段级依赖 386、未解决 19。
- 流程：66 个（启用60/停用6），complete 66；节点 339（发起65/审批183/确认25/结束66）；连线 301（条件连线 34）；流程主表单解析 63/66（95.45%）；被流程绑定表单 63；一表多流程 0。
- 流程引用但目录缺失的 3 个上报卡片表单：`4742760985896824065`（日营业报告）、`4742762768484394776`（周营收报表）、`4745114955914066589`（外勤协助申请表，流程 721697060238852096）。
- 19 条未解决依赖 = 流程缺失 3 + 表单关联目标未解析 16（其中 1 条目标 `1262952712939282433`【华】差旅制度不在目录；其余 15 条目标表单 ID 为空）。

## 4. 验证等级（统一枚举）

`static_verified`（前端代码/静态配置验证）、`api_verified`（真实API响应验证）、`sample_verified`（真实业务配置样本验证）、`cross_sample_verified`（多个独立样本交叉验证）、`inferred`（推断）、`needs_dependency`（缺依赖）、`not_verified`（未验证）。
禁止把推测标为已验证。每条配置记录建议含：`name`、`internalCode`、`module`、`dataType`、`defaultValue`、`enumValues`、`jsonPath`、`designerVersions`、`sampleRef`、`evidenceFile`、`apiSource`、`verificationLevel`、`knownLimits`。

## 5. 真实只读 API 网关用法

```bash
# 1) 写请求清单（放到自己 agent 目录下，如 agents/01-controls/_api/req.json）
{
  "tag": "a01-probe",
  "outDir": "evidence/api-calls/a01",
  "requests": [
    { "id": "formpage", "method": "POST", "path": "/api/workflow/core/form/formmanage/getFormPage",
      "body": {"pageNo":1,"pageSize":1,"formSearchEntity":{},"module":"workflow"} },
    { "id": "layout", "method": "GET", "path": "/api/workflow/core/form/builder/getFormLayout?formId=1343495096316158014" }
  ]
}
# 2) 执行（在 D:/奥哲迁移/自动化/eteams-research 下）
node tools/eteams_api.mjs agents/01-controls/_api/req.json
# 可选：--out evidence/api-calls/a01 --gap 500 --page weapp.eteams.cn
# 返回 JSON 摘要（httpStatus/code/msg/bytes/file），响应正文落盘到 outDir/<id>.json
# 每次调用自动追加 logs/api-calls.jsonl
```

- `outDir` 建议写 `evidence/api-calls/<agent>-<topic>`，保证原始响应进入统一证据库；**不要**写到别人的目录。
- `bodyType: "form"` 表示 `application/x-www-form-urlencoded`（老版 `findPreviewFrom` 需要）。
- 只读 JS 探测（如读取页面 `performance.getEntriesByType('resource')` 找前端 chunk 地址）：`node tools/eteams_api.mjs --eval <jsfile> --out evidence/api-calls/<agent>`；JS 中只做只读 fetch/读取，不点击页面、不写 DOM 配置、不触发保存。
- 已确认网关可用：`getFormPage` 返回 code=200。页面 `weapp.eteams.cn` 登录态有效（页面标题：流程 - 陕西众创空间商业运营有限公司）。
- 已知只读接口（来自已有采集器/记忆）：
  - 表单目录：`POST /api/{workflow|formdatareport}/form/formmanage/getFormPage`、`.../getFormCategories`、`POST /api/{module}/form/formmanage/getForm`、`POST /api/{module}/form/core/checkNewForm`
  - 新版：`POST /api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner`、`GET /api/{workflow|formdatareport}/form/builder/getFormLayout?formId=`
  - 老版：`POST /api/{module}/form/old/findPreviewFrom`（form-urlencoded）、`POST /api/{module}/form/old/findFieldLayoutList`
  - 模板：`POST /api/form/datasources/queryDataSourcesByTemplateId/{id}`、`POST /api/form/datasources/queryDataTemplateById`、`POST /api/formdatareport/biaoge/queryDateDetailsByDetails`
  - 字典/组件：`POST /api/form/local/formComponent`、`POST /api/{module}/form/field/manage/list/all/fields`、`POST /api/{module}/business/listBusinessField`、`GET /api/ebuilder/coms/component/list?pageId=&module=WORKFLOW|FORMDATAREPORT&returnCompTmpl=1`
  - 流程：`POST /api/bs/workflow/pathdef/baseSet/getBaseInfoListTree`、`getXml`、`getEditForm`、`getAllVersionInfo`、`getNodeSetForm`、`getWfpNodeMenuInfo`、`getDisplayLayoutForm`、`getNodeItems`、`getWfpNodeLinkTable`、`getFlowFields`、`bridgeform/getFieldPermissionViewDataById`、`getGroupList`、`getOperatorGroupList`（必须带 paramGroupId）、`getLinkSetForm`、`getLinkMoreSetForm`、`rule/condition/getConditionSet|getConditionList`、`getNodeSetForm` 等（详见流程 api-catalog.json）。
  - 前端 JS 资源也可用 Node 直接 `fetch('https://cdn-static-prod.eteams.cn/...')`（已验证网络可达）；先从页面 performance entries 或已有证据中找到真实 chunk URL。

## 6. 各子智能体输出（写入各自目录）

| Agent | 目录 | 必交文件 |
| --- | --- | --- |
| 01 控件与属性 | `agents/01-controls/` | control-registry.json、control-property-registry.json、control-defaults.json、designer-version-diff.json、control-evidence-index.json、report.md |
| 02 公式与业务逻辑 | `agents/02-form-logic/` | formula-registry.json、formula-function-registry.json、formula-field-mapping.json、form-event-registry.json、field-linkage-registry.json、validation-rule-registry.json、report.md |
| 03 关联/子表/跨表 | `agents/03-relations/` | relation-type-registry.json、relation-property-registry.json、subtable-schema.json、external-detail-schema.json、datasource-template-registry.json、dependency-graph.json、unresolved-dependencies.json、report.md |
| 04 审批流程 | `agents/04-workflows/` | workflow-schema.json、workflow-node-registry.json、workflow-edge-schema.json、workflow-condition-schema.json、workflow-participant-registry.json、workflow-permission-schema.json、workflow-action-registry.json、workflow-form-mapping.json、report.md |
| 05 其他平台配置 | `agents/05-platform/` | platform-feature-catalog.json、application-schema.json、view-schema.json、automation-schema.json、print-template-schema.json、permission-reference-schema.json、report.md |
| 06 自动化工具/IR | `agents/06-automation/` | api-registry.json、source-ir-schema.json、source-ir-examples/、collector/、validators/、tests/、usage.md、report.md |

JSON 顶层统一含 `schemaVersion`、`generatedAt`、`summary`/`stats`、`items`（或等价主数组）、`evidenceRefs`。报告 `report.md` 用中文，包含：范围与方法、关键结论与数字、证据来源（文件路径）、验证等级分布、已知限制/未验证清单、后续真实接口/实验建议。每个 agent 完成后把 `DONE` 标记写入自己目录 `_status.json`（含输出文件与统计）。

## 7. 关键研究问题提示

- **01**：新版设计器组件/控件注册表来自 `GET /api/ebuilder/coms/component/list?module=WORKFLOW|FORMDATAREPORT`、`POST /api/form/local/formComponent`、`.../list/all/fields`、`listBusinessField` 及 `raw/forms/*/layout.json` 的 comps/type/componentKey；老版来自 `preview.json` 的 layoutDetail/字段定义与 `fields.json`。需给出 46+ 控件（含已注册未使用）的内部编码、属性、默认值、枚举、依赖关系、新旧结构差异。前端 `newdesigner/*.js` 含表单构建器组件默认配置与属性面板定义。
- **02**：新版 `ffExpress` 仅 `{name,id}`；研究 `ExcelFormulaSelect` 组件（前端 `config.js`/`lib_formbuilder.js` 含 `ExcelFormula`/`ffExpress` 引用）、公式正文获取接口（尝试只读接口如公式/字段公式查询，先在前端 JS 找 API 路径）、函数注册表、字段/子表/跨表引用；老版 `express` 正文在 `preview.json`。表单事件/按钮/校验：前端 `form_button_config.js`、`form_config.js`、`form_field_config.js`、`related_config.js` 中有线索；表单级事件接口若只在前端代码出现则标 static_verified，不臆造。
- **03**：关联类控件：普通内嵌子表（DataTable/DetailTable）、外部关联明细（FormComponent/FormData? 需以真实结构判定）、关联单选/多选、关联数据展示、跨表带入、数据源模板、筛选条件、字段映射；重点合同台账（7962678682880711187）的收款记录/批量收款记录/开票记录/退款记录等外部关联明细；19 条未解决依赖逐条判定（真实缺失/空配置占位/已删除引用/目录外引用），必要时用网关只读查询目标表单/流程或 `getForm`。
- **04**：继承 66 流程导出，不重复全量采集；补研 3 个上报卡片表单（4742760985896824065、4742762768484394776、4745114955914066589）与缺失流程 XML（流程 4742760985896824065 日营业报告 getXml 为空/停用自由流程）；梳理节点类型（发起/审批/确认/结束，是否还有抄送/自动执行等未出现类型）、条件分支/并行、操作者规则、字段权限、操作权限、驳回/撤回/转办/加签、触发条件、版本、事件自动化；从 `workflows/<id>.json` 的 rawFiles 原始响应中提取结构定义，不要只做单流程导出。
- **05**：只研究实际存在且可验证的模块：应用/分组、表单视图、列表字段、查询筛选、排序、统计分组、自定义按钮、打印模板、自动化规则、定时任务、消息通知、数据权限、应用使用范围、仪表盘报表、外部接口/数据源。先建功能目录再逐项判定接口是否存在（前端 JS + 网络抓包 + 已有 raw + 必要的只读探测，如 `/api/ebuilder/...`、`/api/formdatareport/...`、表单管理页资源）；不得凭其他低代码平台功能推测泛微有该功能。仅研究配置引用结构，不采集个人信息/完整权限明细。
- **06**：复用 `eteams-form-export/tools/form_exporter.js`、`build_form_export.py`、`build_mapping_reports.py` 与 `eteams-workflow-export/exporter.js`、`build_export.py`；建设 `collector/`（应用/表单目录发现、新旧识别、表单/流程采集、关联递归、公式规则采集、分页去重、并发控制、重试、断点续跑、增量、快照、差异比较、原始归档、标准化JSON、引用完整性检查、敏感信息检查、验收）、`validators/`、`tests/`（可离线跑，基于已有 raw 证据）、`source-ir-schema.json` + `source-ir-examples/`（统一新旧设计器的源端中间模型，不预设云枢字段类型，保留原始配置与版本差异）、`api-registry.json`、`usage.md`、`report.md`。collector 中所有写接口必须硬编码拒绝。
