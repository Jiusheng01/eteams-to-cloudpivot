# 02 — 泛微只读 API 注册表

机器可读：`registries/api-registry.json`（根目录 `API_REGISTRY.json` 同内容，52 个端点：{"form": 22, "workflow": 27, "formula": 3}）。

## 调用与安全

- 所有真实只读调用统一经 `tools/eteams_api.mjs` 网关：文件锁（同一时刻仅一个进程使用浏览器页）、串行、默认 350ms 间隔、只允许 GET/POST + `/api/` 只读端点前缀、写动词黑名单、每次调用记录 `logs/api-calls.jsonl`、响应原样落盘 `evidence/api-calls/`；不保存 Cookie/Token/请求头。
- 禁止/规避的写接口（历史记录）：`saveForm`、`saveFormAndLayout`、`deleteForm`、`updateFormStatus`、`copyForm`、`xmlImport`、`publish`、`saveConditionSet`、`saveTemplate/editTemplate/deleteTemplate/importDataTemplate`、`chart/checkin` 等；`saveConditionSet` 曾在人工打开出口条件设计器时由前端自动触发过一次（未确认保存任何修改），批量采集器从未调用。
- 失败探测（历史记录）：6 项（GET 方法 405、缺 paramGroupId 500 等），详见 `agents/06-automation/api-registry.json.failedProbes`。

## 核心接口分组（全部 api_verified）

| 分组 | 接口 |
| --- | --- |
| 表单目录/分组 | `POST /api/workflow/core/form/formmanage/getFormPage`、`POST /api/formdatareport/form/formmanage/getFormPage`、`.../getFormCategories`、`POST /api/{module}/form/formmanage/getForm` |
| 新旧识别 | `POST /api/{module}/form/core/checkNewForm` → `data.newForm` |
| 新版设计器 | `POST /api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner`、`GET /api/{workflow|formdatareport}/form/builder/getFormLayout?formId=` |
| 老版设计器 | `POST /api/{module}/form/old/findPreviewFrom`（form-urlencoded）、`POST /api/{module}/form/old/findFieldLayoutList` |
| 模板 | `POST /api/form/datasources/queryDataSourcesByTemplateId/{id}`、`POST /api/form/datasources/queryDataTemplateById`、`POST /api/formdatareport/biaoge/queryDateDetailsByDetails` |
| 字典 | `POST /api/form/local/formComponent`、`POST /api/{module}/form/field/manage/list/all/fields`、`POST /api/{module}/business/listBusinessField`、`GET /api/ebuilder/coms/component/list?pageId=&module=WORKFLOW|FORMDATAREPORT&returnCompTmpl=1` |
| 公式（本轮新增） | `POST /api/excel/formula/detail {formulaId}`、`POST /api/excel/formula/funcList {}`、`POST /api/excel/formula/search/category/list {}` |
| 流程 | 27 个只读接口（列表/基础/XML/节点/菜单/布局/字段/权限/操作组/连线/条件），详见 `agents/04-workflows/workflow-schema.json.apiRegistryRef` 与 `eteams-workflow-export/api-catalog.json` |

## 本轮真实只读调用记录

- 网关调用日志：`logs/api-calls.jsonl`（含 `getFormPage` 连通性测试、50 个公式详情、公式函数列表与分类、4 个未解析目标 `getForm` 核查、2 次只读页面 JS 探测）。调用总数见 `EVIDENCE_INDEX.json.gatewayCalls`。
- 其他网络与前端静态证据：`eteams-form-export/evidence/*.json`（表单管理页/新版设计器抓包）与 `evidence/frontend/`（14 个前端 JS）。
