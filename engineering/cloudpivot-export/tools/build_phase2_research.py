#!/usr/bin/env python3
"""Build phase-2 read-only research deliverables for CloudPivot app 地址池.

Inputs : cloudpivot-export/collected/raw/phase2/*.json  (response bodies captured via Chrome DevTools MCP)
Outputs: cloudpivot-export/research/phase2/{application-detail.json, resource-inventory.json,
         api-catalog.json, dependency-map.json, completeness-report.md}
No Cookie / Token / password / personal contact info is written to deliverables.
"""
import json
import os
from collections import OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "collected", "raw", "phase2")
OUT = os.path.join(ROOT, "research", "phase2")
os.makedirs(OUT, exist_ok=True)

APP_CODE = "wef_3155597513032468371"
APP_NAME = "地址池"
APP_ID = "d7636dc36e894d0daeebb674e8096b0d"
GROUP_ID = "a208b6d2c9ef4a83b003d88e6920abf0"
GROUP_CODE = "zhongchuang"
GROUP_NAME = "众创"
GENERATED_AT = "2026-12-18T12:10:00+08:00"
ORIGIN = "https://cloudpivot.example.invalid"
PATH_PREFIX = "/api"


def load(name):
    with open(os.path.join(RAW, name), encoding="utf-8") as f:
        return json.load(f)


def dump(name, obj):
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    print("written:", p)


app_raw = load("apppackage-get.json")
app = app_raw["data"]
app_pkg = load("apppackage-appPackage.json")["data"]
deps = load("apppackage-dependencies.json")["data"]
trees = load("apppackage-trees.json")["data"]
model_list = load("bizmodels-list.json")
model_all_raw = load("bizmodels-get_all.json")
model_all = model_all_raw["data"]
summary_raw = load("bizmodels-get_summary.json")
props_list = load("bizproperty-list.json")["data"]
sheets = load("bizsheet-list.json")["data"]
views = load("query-list.json")["data"]
view_detail = load("query-get.json")["data"]
workflows = load("workflow-list.json")["data"]
br_design = load("rule-probe-0.json")["data"]
br_runtime = load("rule-probe-1.json")["data"]
data_rules = load("rule-probe-2.json")["data"]
all_apps = load("apppackage-list-all.json")["data"]

# ---------------- shared metadata ----------------
META = OrderedDict([
    ("phase", "phase2"),
    ("studyTarget", OrderedDict([("appName", APP_NAME), ("appCode", APP_CODE)])),
    ("generatedAt", GENERATED_AT),
    ("targetOrigin", ORIGIN),
    ("readOnly", True),
    ("mutationsPerformed", "none"),
    ("writeApisCalled", []),
    ("secretsPolicy", "未记录/未导出 Token、Cookie、密码；Authorization 值不在任何产出文件/原始响应体中"),
    ("businessDataRead", "未调用业务数据查询/导入/导出接口；仅调用配置元数据与规则定义接口"),
    ("tooling", "Chrome DevTools MCP (evaluate_script fetch 只读 GET + DevTools Network 观察)"),
])

# ---------------- 1. application-detail.json ----------------
app_detail = OrderedDict(app)
app_detail["parentAppParsed"] = json.loads(app.get("parentApp") or "{}")
app_detail["optionsParsed"] = json.loads(app.get("options") or "{}")
app_detail["name_i18nParsed"] = json.loads(app.get("name_i18n") or "{}")

application_detail = OrderedDict([
    ("meta", META),
    ("identity", OrderedDict([
        ("id", app.get("id")),
        ("code", app.get("code")),
        ("name", app.get("name")),
        ("version", app.get("version")),
        ("versionObservation", "apppackage/get、apppackage/appPackage、apppackage/list_all 均返回 version=null；API 未提供应用版本号/应用 schemaVersion"),
        ("status", OrderedDict([
            ("enabled", app.get("enabled")),
            ("deleted", app.get("deleted")),
            ("builtInApp", app.get("builtInApp")),
            ("fromAppMarket", app.get("fromAppMarket")),
            ("agentApp", app.get("agentApp")),
            ("createdTime", app.get("createdTime")),
            ("modifiedTime", app.get("modifiedTime")),
        ])),
        ("parentApp", app.get("parentApp")),
        ("parentAppObserved", "parentApp 指向自身 appCode（迁移应用自引用），不是独立父应用"),
        ("appKey", app.get("appKey")),
        ("appSecret", app.get("appSecret")),
    ])),
    ("applicationDetailFromApi", app_detail),
    ("associations", OrderedDict([
        ("groupId", app.get("groupId")),
        ("groupCode", GROUP_CODE),
        ("groupName", GROUP_NAME),
        ("appNameSpace", app.get("appNameSpace")),
        ("schemaCode", app.get("code")),
        ("schemaCodeNote", "本迁移应用中 appCode 与所有资源使用的 schemaCode 相同，均为 wef_3155597513032468371"),
        ("bizModelSnapshotId", model_all.get("id")),
        ("appTreeBizModelNodeId", [t.get("id") for t in trees if t.get("type") == "BizModel"][0]),
    ])),
    ("apiUsed", OrderedDict([
        ("primary", "GET /api/api/app/apppackage/get?appCode=" + APP_CODE),
        ("crossCheck", [
            "GET /api/api/app/apppackage/appPackage?code=" + APP_CODE,
            "GET /api/api/app/apppackage/list_all（从 16 个应用中筛选本应用，字段一致）",
            "GET /api/api/app/apppackage/trees?appCode=" + APP_CODE,
        ]),
        ("httpStatus", 200),
        ("errcode", app_raw.get("errcode")),
        ("errmsg", app_raw.get("errmsg")),
        ("traceId", app_raw.get("traceId")),
    ])),
    ("fieldNotes", [
        "version=null；source=null；appKey/appSecret/agentId/agentCode 均为 null（未返回密钥）",
        "visibleType=2（可见性枚举原值），mobileVisibleType=5（原值，未在本次研究中推导枚举含义）",
        "groupId=a208b6d2c9ef4a83b003d88e6920abf0 对应分组 code=zhongchuang / name=众创（来自 phase1 appgroup/list/v2）",
        "createdTime=2026-12-15 17:33:51；modifiedTime=null；createdBy/modifiedBy=null",
    ]),
])

dump("application-detail.json", application_detail)

# ---------------- 2. resource-inventory.json ----------------
tree_items = []
for t in trees:
    tree_items.append(OrderedDict([
        ("id", t.get("id")), ("type", t.get("type")), ("code", t.get("code")),
        ("name", t.get("name")), ("parentId", t.get("parentId")), ("appCode", t.get("appCode")),
        ("modelType", t.get("modelType")), ("sortKey", t.get("sortKey")),
        ("bindWorkflow", t.get("bindWorkflow")), ("published", t.get("published")),
        ("childrenCount", len(t.get("children") or [])),
    ]))

# model options / summary
model_summary = json.loads(model_all.get("summary") or "[]")
props_codes = [p["code"] for p in model_all.get("properties") or []]
bizprops_codes = [p["code"] for p in props_list]
extra_prop_codes = [c for c in props_codes if c not in bizprops_codes]

model_item = OrderedDict([
    ("kind", "BizModel (业务/数据模型, 应用树中 type=BizModel)"),
    ("idInAppTree", next((t.get("id") for t in trees if t.get("type") == "BizModel"), None)),
    ("idInGetAllSnapshot", model_all.get("id")),
    ("code", model_all.get("code")),
    ("schemaCode", model_all.get("code")),
    ("name", model_all.get("name")),
    ("i18nMessage", model_all.get("i18nMessage")),
    ("published", model_all.get("published")),
    ("modelType", model_all.get("modelType")),
    ("parentSchema", model_all.get("parentSchema")),
    ("subSchema", model_all.get("subSchema")),
    ("inheritedSchemaCode", model_all.get("inheritedSchemaCode")),
    ("businessRuleEnable", model_all.get("businessRuleEnable")),
    ("summaryFieldCount", len(model_summary)),
    ("summaryFields", model_summary),
    ("propertiesCountInGetAll", len(props_codes)),
    ("dataItemsCountInBizpropertyList", len(bizprops_codes)),
    ("extraKeyPropertiesInGetAll", extra_prop_codes),
    ("bizDataRuleModels", model_all.get("bizDataRuleModels")),
    ("api", [
        "GET /api/api/app/apppackage/trees?appCode=" + APP_CODE + "（应用树，含 Folder + 1 个 BizModel 节点）",
        "GET /api/api/app/bizmodels/get_all?schemaCode=" + APP_CODE + "（模型快照，27 properties）",
        "GET /api/api/app/bizmodels/get_summary?schemaCode=" + APP_CODE + "（摘要字段 2 个）",
        "GET /api/api/app/bizproperty/list?schemaCode=" + APP_CODE + "（数据项 24 条）",
    ]),
    ("uncertainties", [
        "apppackage/trees 中 BizModel 节点 id=aa700ae1afc34ef08a7184acfff7f1a5，而 bizmodels/get_all 返回 id=0eabf3174cc44d678c4a1316df7ac4ef 且 createdTime 为本次请求时刻 2026-12-18 11:58:53，疑似请求时组装的模型快照，两 ID 的持久化归属未确认；关联以 code/schemaCode 为准。",
        "bizmodels/get_all 的 properties 27 条 = bizproperty/list 的 24 条数据项 + 3 个选项字段辅助属性（*_key）：f_4745725919086724270_key、f_1475597544833619637_key、f_1475846922244230589_key。",
    ]),
])

model_group = OrderedDict([
    ("kind", "Folder（模型分组/菜单分组）"),
    ("id", next((t.get("id") for t in trees if t.get("type") == "Folder"), None)),
    ("code", next((t.get("code") for t in trees if t.get("type") == "Folder"), None)),
    ("name", next((t.get("name") for t in trees if t.get("type") == "Folder"), None)),
    ("parentId", next((t.get("parentId") for t in trees if t.get("type") == "Folder"), None)),
    ("sortKey", next((t.get("sortKey") for t in trees if t.get("type") == "Folder"), None)),
])

forms_items = []
for s in sheets:
    forms_items.append(OrderedDict([
        ("id", s.get("id")), ("code", s.get("code")), ("schemaCode", s.get("schemaCode")),
        ("name", s.get("name")), ("sheetType", s.get("sheetType")), ("sheetTypeName", s.get("sheetTypeName")),
        ("published", s.get("published")), ("deleted", s.get("deleted")), ("sortKey", s.get("sortKey")),
        ("createdTime", s.get("createdTime")), ("modifiedTime", s.get("modifiedTime")),
    ]))

workflow_items = []
for w in workflows:
    workflow_items.append(OrderedDict([
        ("id", w.get("id")), ("workflowCode", w.get("workflowCode")), ("workflowName", w.get("workflowName")),
        ("schemaCode", w.get("schemaCode")), ("published", w.get("published")),
        ("pcOriginate", w.get("pcOriginate")), ("mobileOriginate", w.get("mobileOriginate")),
        ("visibleType", w.get("visibleType")), ("sortKey", w.get("sortKey")),
        ("createdTime", w.get("createdTime")), ("modifiedTime", w.get("modifiedTime")),
        ("folderName", w.get("folderName")), ("shortCode", w.get("shortCode")),
    ]))

view_items = []
for v in views:
    item = OrderedDict([
        ("id", v.get("id")), ("code", v.get("code")), ("schemaCode", v.get("schemaCode")),
        ("appCode", v.get("appCode")), ("name", v.get("name")),
        ("queryPresentationType", v.get("queryPresentationType")),
        ("publish", v.get("publish")), ("showOnPc", v.get("showOnPc")), ("showOnMobile", v.get("showOnMobile")),
        ("sortKey", v.get("sortKey")), ("createdTime", v.get("createdTime")), ("modifiedTime", v.get("modifiedTime")),
    ])
    if v.get("id") == view_detail.get("id"):
        q = view_detail
        item["detailSummary"] = OrderedDict([
            ("detailApi", "GET /api/api/app/query/get?schemaCode=" + APP_CODE),
            ("queryColumnsCount", len(q.get("queryColumns") or [])),
            ("queryColumnFieldCodes", [(c.get("propertyCode") or c.get("code")) for c in (q.get("queryColumns") or [])]),
            ("queryActionsCount", len(q.get("queryActions") or [])),
            ("queryActionNames", [a.get("name") for a in (q.get("queryActions") or [])]),
            ("customButtonsCount", len(q.get("customButtons") or [])),
            ("queryConditionsCount", len(q.get("queryConditions") or [])),
            ("queryLayerCount", len(q.get("queryLayer") or [])),
            ("querySortsPresent", q.get("querySorts") is not None),
            ("optionsPresent", bool(q.get("options"))),
        ])
    view_items.append(item)

# business rules merged design/runtime by code
br_design_by_code = {r.get("code"): r for r in br_design}
br_runtime_by_code = {r.get("code"): r for r in br_runtime}
br_codes = list(br_design_by_code.keys()) + [c for c in br_runtime_by_code if c not in br_design_by_code]


def node_count(r):
    try:
        return len(json.loads(r.get("node") or "[]"))
    except Exception:
        return None


def route_count(r):
    try:
        return len(json.loads(r.get("route") or "[]"))
    except Exception:
        return None


br_items = []
for c in br_codes:
    d = br_design_by_code.get(c) or {}
    p = br_runtime_by_code.get(c) or {}
    src = d or p
    br_items.append(OrderedDict([
        ("code", c), ("name", src.get("name")), ("schemaCode", src.get("schemaCode")),
        ("bizRuleType", src.get("bizRuleType")),
        ("bizRuleTypeObserved", "0=常规业务规则（流程生效/流程作废/数据新增/数据删除/加载表单详情/数据更新）；1=GetList（加载列表数据）"),
        ("defaultRule", src.get("defaultRule")), ("enabled", src.get("enabled")), ("status", src.get("status")),
        ("designRecord", OrderedDict([
            ("id", d.get("id")), ("templateType", d.get("templateType")), ("draft", d.get("draft")),
            ("ruleVersion", d.get("ruleVersion")), ("latestPublished", d.get("latestPublished")),
            ("nodeCount", node_count(d)), ("routeCount", route_count(d)),
        ])),
        ("runtimeRecord", OrderedDict([
            ("id", p.get("id")), ("templateType", p.get("templateType")), ("draft", p.get("draft")),
            ("ruleVersion", p.get("ruleVersion")), ("latestPublished", p.get("latestPublished")),
            ("nodeCount", node_count(p)), ("routeCount", route_count(p)),
        ])),
    ]))

prop_name_by_code = {p["code"]: p.get("name") for p in props_list}
for p in model_all.get("properties") or []:
    prop_name_by_code.setdefault(p["code"], p.get("name"))

dr_items = []
for r in data_rules:
    opts = r.get("options")
    try:
        opts_parsed = json.loads(opts) if opts else None
    except Exception:
        opts_parsed = opts
    dr_items.append(OrderedDict([
        ("id", r.get("id")), ("schemaCode", r.get("schemaCode")), ("schemaName", r.get("schemaName")),
        ("propertyCode", r.get("propertyCode")), ("propertyNameInModel", prop_name_by_code.get(r.get("propertyCode"))),
        ("dataRuleType", r.get("dataRuleType")), ("checkType", r.get("checkType")),
        ("name", r.get("name")), ("optionsRaw", r.get("options")), ("optionsParsed", opts_parsed),
        ("childRule", r.get("childRule")), ("calculateRule", r.get("calculateRule")),
        ("aggregationFormula", r.get("aggregationFormula")), ("sortKey", r.get("sortKey")),
        ("createdTime", r.get("createdTime")),
    ]))

resource_inventory = OrderedDict([
    ("meta", META),
    ("summary", OrderedDict([
        ("dataModels", 1),
        ("modelGroups", 1),
        ("forms", len(sheets)),
        ("workflows", len(workflows)),
        ("views", len(views)),
        ("businessRules", len(br_items) if br_items else len(br_design)),
        ("dataRules", len(data_rules)),
        ("dataItems", len(props_list)),
        ("modelPropertiesSnapshot", len(props_codes)),
        ("actionFlows", "not-found"),
        ("actionFlowsNote", "在已加载 JS 的 801 条 /api 路径中未找到独立“动作流/Action Flow”接口；应用树、依赖接口也未返回动作流资源。是否存在未加载的功能模块无法确认。"),
        ("countsStatus", OrderedDict([
            ("dataModels", "verified-by-api"),
            ("forms", "verified-by-api"),
            ("workflows", "verified-by-api"),
            ("views", "verified-by-api"),
            ("businessRules", "verified-by-api (design 7 / runtime 7)"),
            ("dataRules", "verified-by-api"),
            ("actionFlows", "unresolved (not found)"),
        ])),
    ])),
    ("relationKey", OrderedDict([
        ("field", "schemaCode"),
        ("value", APP_CODE),
        ("note", "地址池应用中 appCode=code=schemaCode=wef_3155597513032468371；表单/流程/视图/业务规则/数据规则均通过 schemaCode 关联到同一个 BizModel；视图额外带 appCode。"),
    ])),
    ("appTree", OrderedDict([
        ("api", "GET /api/api/app/apppackage/trees?appCode=" + APP_CODE),
        ("totalNodes", len(trees)),
        ("items", tree_items),
        ("treeNote", "顶层仅返回 2 个节点：1 个 Folder（默认分组）+ 1 个 BizModel（地址池，children=null）；未包含表单/流程/视图等子节点。"),
    ])),
    ("dataModels", OrderedDict([
        ("total", 1),
        ("modelGroup", model_group),
        ("items", [model_item]),
        ("queryNotes", [
            "GET /api/api/app/bizmodels/list 不带或带 appCode 均返回 24 条，全部 type=Folder（各应用默认/业务分组），appCode 参数被忽略；不是单应用数据模型清单，已排除。",
            "单应用数据模型应使用 apppackage/trees?appCode（1 个 BizModel）+ bizmodels/get_all?schemaCode 获取详情。",
        ]),
    ])),
    ("forms", OrderedDict([
        ("api", "GET /api/api/app/bizsheet/list?schemaCode=" + APP_CODE),
        ("total", len(forms_items)),
        ("items", forms_items),
        ("note", "必需参数 schemaCode；返回数组（该模型全部表单），本次 1 条；sheetType=0 默认表单，published=true。"),
    ])),
    ("workflows", OrderedDict([
        ("api", "GET /api/api/workflow/list?schemaCode=" + APP_CODE),
        ("total", len(workflow_items)),
        ("items", workflow_items),
        ("note", "返回流程模板头数组，本次 1 条；流程业务编码 workflowCode=address_pool，与 schemaCode 关联。"),
    ])),
    ("views", OrderedDict([
        ("api", "GET /api/api/app/query/list?schemaCode=" + APP_CODE),
        ("detailApi", "GET /api/api/app/query/get?schemaCode=" + APP_CODE),
        ("total", len(view_items)),
        ("items", view_items),
        ("note", "query/list 返回列表视图元数据，本次 1 条（code=schemaCode=appCode=wef_3155597513032468371，queryPresentationType=LIST）；query/get 同 schemaCode 返回 1 个视图详情（含 10 列、11 个操作 queryActions、0 个 customButtons）。"),
    ])),
    ("businessRules", OrderedDict([
        ("designApi", "GET /api/api/app/businessrule/list_by_schemacode?schemaCode=" + APP_CODE),
        ("runtimeApi", "GET /api/api/runtime/business_rule/list_by_schemacode?schemaCode=" + APP_CODE),
        ("total", len(br_items)),
        ("designCount", len(br_design)),
        ("runtimeCount", len(br_runtime)),
        ("items", br_items),
        ("notes", [
            "两个接口均返回 7 条业务规则，code 集合一致：Available/Cancel/Create/Delete/GetList/Load/Update；均为 defaultRule=true、enabled=true、status=ENABLED、draft=false。",
            "/api/api/app/businessrule/list_by_schemacode 返回设计态记录（templateType=DRAFT，latestPublished=false，ruleVersion=null，id 集与 runtime 不同）。",
            "/api/api/runtime/business_rule/list_by_schemacode 返回已发布运行时记录（templateType=PUBLISH，ruleVersion=1，latestPublished=true）。",
            "设计态与运行时 ID 不同，需通过 schemaCode + code 关联同一业务规则。",
        ]),
    ])),
    ("dataRules", OrderedDict([
        ("api", "GET /api/api/app/bizdatarule/list?schemaCode=" + APP_CODE),
        ("total", len(dr_items)),
        ("items", dr_items),
        ("notes", [
            "必需参数 schemaCode（仅传 appCode 会报 errcode=10005 缺少必传参数：schemaCode）。",
            "返回 8 条数据规则，每条绑定 schemaCode + propertyCode（字段）; 8 个 propertyCode 均存在于模型 24 个数据项中。",
            "规则类型 dataRuleType=1、checkType=4、options={\"maxLength\":200}、childRule/calculateRule/aggregationFormula=false、name=null；枚举含义未在 API 中给出，未作猜测。",
            "bizmodels/get_all 的 bizDataRuleModels 为空数组（模型绑定模型层面为空），但 bizdatarule/list 独立规则表返回 8 条，二者为不同存储视图。",
        ]),
    ])),
    ("otherResources", OrderedDict([
        ("viewQueryActions", OrderedDict([
            ("count", len(view_detail.get("queryActions") or [])),
            ("names", [a.get("name") for a in (view_detail.get("queryActions") or [])]),
            ("source", "query/get data.queryActions（视图操作按钮，非独立动作流资源）"),
        ])),
        ("customButtons", OrderedDict([("count", len(view_detail.get("customButtons") or [])), ("source", "query/get data.customButtons")])),
        ("reportsCustomPagesDataPermissions", "本阶段未调用相关接口，未确认是否存在；标记为未验证。"),
        ("actionFlows", OrderedDict([
            ("status", "not-found"),
            ("evidence", "对主包 main.af392519.js + 设计器已加载 chunk 提取 801 条 /api 路径，无 action flow/自动化流类端点；未在依赖与树接口中发现动作流资源。"),
        ])),
    ])),
    ("dataItems", OrderedDict([
        ("api", "GET /api/api/app/bizproperty/list?schemaCode=" + APP_CODE),
        ("count", len(props_list)),
        ("codes", bizprops_codes),
        ("apiErrmsgObserved", "查询数据规则列表成功（errmsg 文案与 bizproperty 不符，已记录）"),
        ("modelSnapshotExtraProperties", extra_prop_codes),
    ])),
])

dump("resource-inventory.json", resource_inventory)

# ---------------- 3. api-catalog.json ----------------
def api(entry_id, name, method, path, purpose, params, response_shape, resource_ids, relation, batch, evidence, observed,
        required_notes=None, extra=None):
    e = OrderedDict([
        ("id", entry_id), ("name", name), ("method", method),
        ("effectivePath", path), ("fullUrlExample", ORIGIN + path),
        ("purpose", purpose),
        ("requiredParams", required_notes.get("required", []) if required_notes else []),
        ("observedQuery", params),
        ("responseEnvelope", OrderedDict([("httpStatus", 200), ("errcode", observed.get("errcode")), ("errmsg", observed.get("errmsg")), ("data", response_shape), ("traceId", "present")])),
        ("resourceIdsReturned", resource_ids),
        ("relationToApp", relation),
        ("readOnly", True),
        ("batchSupport", batch),
        ("sourceEvidence", evidence),
        ("observed", observed),
    ])
    if extra:
        e.update(extra)
    return e


apis = []

apis.append(api(
    "app-detail", "获取应用详情", "GET", "/api/api/app/apppackage/get",
    "按 appCode 获取单个应用完整元数据（基础字段 33 个）",
    {"appCode": APP_CODE},
    {"type": "object", "keys": list(app.keys())},
    {"appId": APP_ID, "code": APP_CODE},
    "appCode 精确匹配；返回 data.code=wef_3155597513032468371、data.id=d7636dc36e894d0daeebb674e8096b0d",
    False,
    "main.af392519.js: appPackageGetSingleInfo: \"/api/app/apppackage/get; getAppDetail: n.Z.get('/api/app/apppackage/get',{params:e})；axios baseURL=/api → 实际 /api/api/...",
    {"errcode": app_raw.get("errcode"), "errmsg": app_raw.get("errmsg"), "count": 1},
    {"required": [{"name": "appCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "传 code 时报 errcode=10005 缺少必传参数：appCode"}]},
))

apis.append(api(
    "app-package-item", "按 code 取应用条目（列表条目结构）", "GET", "/api/api/app/apppackage/appPackage",
    "按 code 返回应用列表条目结构（34 键，与列表条目一致）",
    {"code": APP_CODE},
    {"type": "object", "keys": list(app_pkg.keys())},
    {"appId": app_pkg.get("id"), "code": app_pkg.get("code")},
    "code=appCode；与 apppackage/get 数据一致，仅字段集合略不同",
    False,
    "main.af392519.js: getAppPackage:\"/api/app/apppackage/appPackage\"",
    {"errcode": 0, "errmsg": "查询成功", "count": 1},
    {"required": [{"name": "code", "in": "query", "required": True, "observed": APP_CODE, "evidence": "传 appCode 时报 errcode=10005 缺少必传参数：code"}]},
))

apis.append(api(
    "app-dependencies", "获取应用依赖关系", "GET", "/api/api/app/apppackage/dependencies",
    "返回应用被引用的外部对象集合（部门/用户/角色/字典/应用/页面/数据源等 16 类）",
    {"appCode": APP_CODE},
    {"type": "object", "keys": list(deps.keys()), "nonEmpty": {k: len(v) for k, v in deps.items() if isinstance(v, list) and v}},
    {"appId": APP_ID, "code": APP_CODE},
    "appCode=目标应用；依赖条目内部通过 useSchema/useLocation/moduleName 指向本应用配置位置",
    False,
    "main.af392519.js: queryAppDependencies:function(e){return n.Z.get('/api/app/apppackage/dependencies',{params:e})}",
    {"errcode": 0, "errmsg": "success", "count": 16},
    {"required": [{"name": "appCode", "in": "query", "required": True, "observed": APP_CODE}]},
))

apis.append(api(
    "app-trees", "获取应用树结构", "GET", "/api/api/app/apppackage/trees",
    "返回应用下的目录/模型树节点（本应用仅 Folder + BizModel 2 个节点）",
    {"appCode": APP_CODE},
    {"type": "array<Node>", "nodeKeys": list(trees[0].keys()), "observedCount": len(trees), "observedTypes": [t.get("type") for t in trees]},
    {"folderId": tree_items[0]["id"], "bizModelNodeId": tree_items[1]["id"], "code": APP_CODE},
    "请求 appCode；节点 appCode 字段=wef_3155597513032468371；BizModel 节点 code=schemaCode",
    False,
    "main.af392519.js: appPackageTree:\"/api/app/apppackage/trees\"; getAppItem: n.Z.get('/api/app/apppackage/trees',{params:e})",
    {"errcode": 0, "errmsg": "成功获取应用的树结构列表", "count": len(trees)},
    {"required": [{"name": "appCode", "in": "query", "required": True, "observed": APP_CODE}]},
))

apis.append(api(
    "app-list-all", "获取全部应用列表", "GET", "/api/api/app/apppackage/list_all",
    "返回全平台 16 个应用（包含目标应用的同一结构），用于批量获取/交叉核对",
    {},
    {"type": "array<AppItem>", "observedCount": len(all_apps)},
    {"targetAppId": APP_ID, "count": len(all_apps)},
    "无需参数；返回数组按 code 筛选 wef_3155597513032468371",
    "yes（一次返回全部 16 个应用）",
    "main.af392519.js: getAllApps: L.Z.get('/api/app/apppackage/list_all',{params:e})",
    {"errcode": 0, "errmsg": "获取所有应用列表接口成功", "count": len(all_apps)},
))

apis.append(api(
    "bizmodels-list", "模型分组/文件夹列表（注意：非单应用数据模型清单）", "GET", "/api/api/app/bizmodels/list",
    "无参数时返回跨应用 24 条 type=Folder 记录（各应用模型分组）；带 appCode 返回结果完全相同（参数被忽略）",
    {},
    {"type": "array<FolderLike>", "itemKeys": list(model_list["data"][0].keys()), "observedCount": len(model_list["data"]), "observedTypes": sorted(set(m.get("type") for m in model_list["data"]))},
    {"targetFolderId": tree_items[0]["id"], "note": "仅含 Folder 节点，不含 BizModel"},
    "返回项含 appCode，但服务端未按 appCode 过滤；不可作为单应用数据模型列表",
    "yes（全平台所有 Folder 一次返回，24 条）",
    "main.af392519.js: getBussinessType:function(e){return n.Z.get('/api/app/bizmodels/list',{params:e})}",
    {"errcode": 0, "errmsg": "查询数据模型成功", "count": len(model_list["data"])},
    extra={"caveats": ["带 appCode 与不带 appCode 响应字节数相同（28968），证明 appCode 未被用作过滤参数", "所有条目 type=Folder（默认分组），未返回 BizModel 节点"]},
))

apis.append(api(
    "bizmodels-get-all", "获取业务模型快照（含属性/摘要/数据规则模型）", "GET", "/api/api/app/bizmodels/get_all",
    "按 schemaCode 返回模型快照：id、code、name、published、businessRuleEnable、summary、properties[27]、bizDataRuleModels[0]、parentSchema/subSchema 等",
    {"schemaCode": APP_CODE},
    {"type": "object", "keys": list(model_all.keys()), "propertiesCount": len(props_codes), "bizDataRuleModelsCount": len(model_all.get("bizDataRuleModels") or [])},
    {"snapshotId": model_all.get("id"), "schemaCode": APP_CODE, "bizModelTreeId": tree_items[1]["id"]},
    "schemaCode=appCode；模型 code=wef_3155597513032468371",
    False,
    "main.af392519.js: getBizModelInfo: n.Z.get('/api/app/bizmodels/get_all',{params:e})",
    {"errcode": model_all_raw.get("errcode"), "errmsg": model_all_raw.get("errmsg"), "count": 1},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "不传时报 errcode=10005 缺少必传参数：schemaCode"}]},
    {"caveats": ["返回 id=0eabf3174cc44d678c4a1316df7ac4ef 与树节点 id=aa700ae1afc34ef08a7184acfff7f1a5 不同；且 createdTime 等于请求时刻，疑似动态组装的模型快照，持久化主键以树节点/其它接口为准（未确认）"]},
))

apis.append(api(
    "bizmodels-get-summary", "获取模型摘要配置", "GET", "/api/api/app/bizmodels/get_summary",
    "返回模型摘要字段配置（data 为 JSON 字符串数组）",
    {"schemaCode": APP_CODE},
    {"type": "string(JSON array)", "parsed": model_summary},
    {"schemaCode": APP_CODE, "summaryFieldCodes": [x.get("code") for x in model_summary]},
    "schemaCode=appCode",
    False,
    "main.af392519.js: getSummary: n.Z.get('/api/app/bizmodels/get_summary',{params:e})",
    {"errcode": summary_raw.get("errcode"), "errmsg": summary_raw.get("errmsg"), "count": len(model_summary)},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "不传时报 缺少必传参数：schemaCode"}]},
))

apis.append(api(
    "bizproperty-list", "获取数据项（字段）列表", "GET", "/api/api/app/bizproperty/list",
    "按 schemaCode 返回 24 个数据项（字段 code/name/propertyType/propertyLength/...）",
    {"schemaCode": APP_CODE},
    {"type": "array<Property>", "itemKeys": list(props_list[0].keys()), "observedCount": len(props_list)},
    {"schemaCode": APP_CODE, "count": len(props_list)},
    "schemaCode=appCode；每条含 schemaCode=wef_3155597513032468371；数据规则 propertyCode 引用此列表字段 code",
    "yes（一次返回该 schema 全部 24 条）",
    "main.af392519.js: getBizpropertyList:\"/api/app/bizproperty/list\"",
    {"errcode": 0, "errmsg": "查询数据规则列表成功（errmsg 文案原样，疑似后端文案错配）", "count": len(props_list)},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "不传时报 业务模型编码不能为空，并且必须以字母开头..."}]},
))

apis.append(api(
    "bizsheet-list", "获取表单列表", "GET", "/api/api/app/bizsheet/list",
    "按 schemaCode 返回表单元数据数组（本次 1 条默认表单）",
    {"schemaCode": APP_CODE},
    {"type": "array<Form>", "itemKeys": list(sheets[0].keys()), "observedCount": len(sheets)},
    {"formId": sheets[0].get("id"), "code": sheets[0].get("code"), "schemaCode": sheets[0].get("schemaCode")},
    "schemaCode=appCode；返回项 code=schemaCode=wef_3155597513032468371",
    "yes（返回该 schema 的全部表单，本次 1 条）",
    "main.af392519.js: bizsheet list -> L.Z.get('/api/app/bizsheet/list',{params:e})",
    {"errcode": 0, "errmsg": "查询表单成功", "count": len(sheets)},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "不传时报 缺少必传参数：schemaCode；传 appCode 同样报缺少 schemaCode"}]},
))

apis.append(api(
    "query-list", "获取视图（列表）列表", "GET", "/api/api/app/query/list",
    "按 schemaCode 返回列表视图元数据数组（本次 1 条 LIST 视图）",
    {"schemaCode": APP_CODE},
    {"type": "array<View>", "itemKeys": list(views[0].keys()), "observedCount": len(views)},
    {"viewId": views[0].get("id"), "code": views[0].get("code"), "schemaCode": views[0].get("schemaCode"), "appCode": views[0].get("appCode")},
    "schemaCode=appCode；返回项同时带 appCode=wef_3155597513032468371",
    "yes（返回该 schema 的全部视图，本次 1 条）",
    "main.af392519.js: appQueryList:\"/api/app/query/list\"",
    {"errcode": 0, "errmsg": "获取列表成功", "count": len(views)},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "不传时报 缺少必传参数：schemaCode"}]},
))

apis.append(api(
    "query-get", "获取视图详情", "GET", "/api/api/app/query/get",
    "按 schemaCode 返回视图详情（列、操作、条件、展示方式等）",
    {"schemaCode": APP_CODE},
    {"type": "object", "keys": list(view_detail.keys())},
    {"viewId": view_detail.get("id"), "schemaCode": APP_CODE, "appCode": view_detail.get("appCode")},
    "schemaCode=appCode",
    False,
    "main.af392519.js: appQueryGet:\"/api/app/query/get\"",
    {"errcode": 0, "errmsg": "获取列表详情成功", "count": 1},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "不传时报 缺少必传参数：schemaCode"}]},
    {"caveats": ["本阶段仅读取详情元数据统计（10 列/11 操作/0 自定义按钮），未展开研究视图设计器配置"]},
))

apis.append(api(
    "workflow-list", "获取流程模板头列表", "GET", "/api/api/workflow/list",
    "按 schemaCode 返回绑定到该业务模型的流程模板头（本次 1 条，workflowCode=address_pool）",
    {"schemaCode": APP_CODE},
    {"type": "array<WorkflowHeader>", "itemKeys": list(workflows[0].keys()), "observedCount": len(workflows)},
    {"workflowId": workflows[0].get("id"), "workflowCode": workflows[0].get("workflowCode"), "schemaCode": workflows[0].get("schemaCode")},
    "schemaCode=wef_3155597513032468371；流程业务编码 workflowCode=address_pool",
    "yes（返回该 schema 的全部流程头，本次 1 条）",
    "main.af392519.js 含 /api/workflow/list；本次在页面内直接 GET 验证（/api/api/workflow/list）",
    {"errcode": 0, "errmsg": "成功获取流程模板头", "count": len(workflows)},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "不传时报 缺少必传参数：schemaCode"}]},
    {"caveats": ["仅流程模板头；流程节点/连线等设计配置接口本阶段未调用"]},
))

apis.append(api(
    "businessrule-list-design", "获取业务规则列表（设计态）", "GET", "/api/api/app/businessrule/list_by_schemacode",
    "按 schemaCode 返回业务规则设计态列表（7 条：Available/Cancel/Create/Delete/GetList/Load/Update）",
    {"schemaCode": APP_CODE},
    {"type": "array<BusinessRule>", "itemKeys": list(br_design[0].keys()), "observedCount": len(br_design)},
    {"schemaCode": APP_CODE, "ruleCodes": [r.get("code") for r in br_design], "designIds": [r.get("id") for r in br_design]},
    "schemaCode=appCode；规则 code 与 runtime 记录对应；执行时按 schemaCode+code 关联",
    "yes（一次返回该 schema 全部 7 条规则）",
    "main.af392519.js: bizRule.listBySchemacode = S + 'list_by_schemacode', S='/api/app/businessrule/'；axios baseURL=/api",
    {"errcode": 0, "errmsg": "查询业务规则列表成功", "count": len(br_design)},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "不传时报 缺少必传参数：schemaCode"}]},
    {"caveats": ["设计态记录 templateType=DRAFT、latestPublished=false、ruleVersion=null、id 与运行时发布记录不同"]},
))

apis.append(api(
    "businessrule-list-runtime", "获取业务规则列表（运行时/已发布）", "GET", "/api/api/runtime/business_rule/list_by_schemacode",
    "按 schemaCode 返回已发布业务规则（7 条，templateType=PUBLISH，ruleVersion=1）",
    {"schemaCode": APP_CODE},
    {"type": "array<BusinessRule>", "itemKeys": list(br_runtime[0].keys()), "observedCount": len(br_runtime)},
    {"schemaCode": APP_CODE, "ruleCodes": [r.get("code") for r in br_runtime], "runtimeIds": [r.get("id") for r in br_runtime]},
    "schemaCode=appCode；运行时记录 id 与设计态 id 不同，按 code 对齐",
    "yes（一次返回该 schema 全部 7 条规则）",
    "main.af392519.js: bizRule.getListBySchemacode:'/api/runtime/business_rule/list_by_schemacode'；axios baseURL=/api",
    {"errcode": 0, "errmsg": "查询业务规则列表成功", "count": len(br_runtime)},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE}]},
    {"caveats": ["返回项 latestPublished=true, ruleVersion=1, templateType=PUBLISH"]},
))

apis.append(api(
    "bizdatarule-list", "获取数据规则列表", "GET", "/api/api/app/bizdatarule/list",
    "按 schemaCode 返回数据规则定义（8 条，绑定到模型字段 propertyCode）",
    {"schemaCode": APP_CODE},
    {"type": "array<DataRule>", "itemKeys": list(data_rules[0].keys()), "observedCount": len(data_rules)},
    {"schemaCode": APP_CODE, "ruleIds": [r.get("id") for r in data_rules], "propertyCodes": [r.get("propertyCode") for r in data_rules]},
    "schemaCode=appCode；每条 propertyCode 指向 BizModel 字段 code（8 个均能在 bizproperty/list 中找到）",
    "yes（一次返回该 schema 全部 8 条数据规则）",
    "main.af392519.js: getDataRules: L.Z.get(Oe+'/list'), Oe='/api/app/bizdatarule'；axios baseURL=/api",
    {"errcode": 0, "errmsg": "查询数据规则列表成功", "count": len(data_rules)},
    {"required": [{"name": "schemaCode", "in": "query", "required": True, "observed": APP_CODE, "evidence": "不传或仅传 appCode 时报 缺少必传参数：schemaCode"}]},
))

api_catalog = OrderedDict([
    ("meta", META),
    ("authNote", "所有请求需登录态：Authorization: Bearer <localStorage.token> + 同源 SESSION Cookie；本目录不记录值。"),
    ("pathDiscoveryNote", "接口路径全部取自页面已加载的 main.af392519.js / 设计器 chunk 中的常量与函数定义，并在页面内用只读 GET 实测；非猜测。main.js 中 axios baseURL=/api，故代码中的 /api/app/... 实际请求为 /api/api/app/...。"),
    ("summary", OrderedDict([
        ("apisCataloged", len(apis)),
        ("allReadOnly", True),
        ("allCalledWithGet", True),
        ("appDetailApi", "GET /api/api/app/apppackage/get?appCode=" + APP_CODE),
        ("resourceListApis", [
            "GET /api/api/app/apppackage/trees?appCode=" + APP_CODE,
            "GET /api/api/app/bizmodels/get_all?schemaCode=" + APP_CODE,
            "GET /api/api/app/bizsheet/list?schemaCode=" + APP_CODE,
            "GET /api/api/workflow/list?schemaCode=" + APP_CODE,
            "GET /api/api/app/query/list?schemaCode=" + APP_CODE,
            "GET /api/api/app/businessrule/list_by_schemacode?schemaCode=" + APP_CODE,
            "GET /api/api/runtime/business_rule/list_by_schemacode?schemaCode=" + APP_CODE,
            "GET /api/api/app/bizdatarule/list?schemaCode=" + APP_CODE,
        ]),
        ("gatewayNote", "业务错误仍返回 HTTP 200，需检查 JSON errcode（0=成功，10005=缺少必传参数）。"),
    ])),
    ("apis", apis),
    ("writeApisNotCalled", [
        "POST /api/api/app/businessrule/publish",
        "POST /api/api/app/bizdatarule/calculate / calculate_all / execute_mapping（计算/测试类 POST，未调用）",
        "POST /api/api/app/apppackage/publish / update / create / delete / import / physically_delete",
        "POST /api/api/app/bizmodels/create / update / logical_delete",
        "POST /api/api/app/bizsheet/history 等写接口",
    ]),
    ("discoveredButNotCalled", [
        "GET /api/api/app/businessrule/get（规则详情）",
        "GET /api/api/app/businessrule/list_history_exclude_content?schemaCode=&ruleCode=（需 ruleCode，未调用）",
        "GET /api/api/app/bizproperty/quote/list",
        "GET /api/api/app/query/dependencies（未确认路径）",
        "GET /api/api/custom/page/get（自定义页面，本阶段未验证）",
    ]),
])

dump("api-catalog.json", api_catalog)

# ---------------- 4. dependency-map.json ----------------
nodes = []


def node(nid, ntype, label, **props):
    n = OrderedDict([("id", nid), ("type", ntype), ("label", label)])
    n.update(props)
    nodes.append(n)


node("group:" + GROUP_ID, "AppGroup", GROUP_NAME, code=GROUP_CODE, api="GET /api/api/app/appgroup/list/v2")
node("app:" + APP_ID, "App", APP_NAME, code=APP_CODE, version=None, enabled=app.get("enabled"))
node("folder:" + tree_items[0]["id"], "ModelFolder", tree_items[0]["name"], code=tree_items[0]["code"], parentId=tree_items[0]["parentId"])
node("bizmodel:" + str(model_all.get("code")), "BizModel", model_all.get("name"), schemaCode=APP_CODE,
     appTreeId=tree_items[1]["id"], snapshotId=model_all.get("id"), modelType=model_all.get("modelType"),
     published=model_all.get("published"), businessRuleEnable=model_all.get("businessRuleEnable"))
node("form:" + str(forms_items[0]["id"]), "Form", forms_items[0]["name"], code=forms_items[0]["code"], schemaCode=forms_items[0]["schemaCode"], sheetType=forms_items[0]["sheetType"])
node("workflow:" + str(workflow_items[0]["id"]), "Workflow", workflow_items[0]["workflowName"], workflowCode=workflow_items[0]["workflowCode"], schemaCode=workflow_items[0]["schemaCode"])
node("view:" + str(view_items[0]["id"]), "View", view_items[0]["name"], code=view_items[0]["code"], schemaCode=view_items[0]["schemaCode"], appCode=view_items[0]["appCode"])
for i, br in enumerate(br_items):
    node("businessrule:" + br["code"], "BusinessRule", br["name"], code=br["code"], schemaCode=br["schemaCode"],
         designId=br["designRecord"]["id"], runtimeId=br["runtimeRecord"]["id"], ruleVersion=br["runtimeRecord"]["ruleVersion"])
for i, dr in enumerate(dr_items):
    node("datarule:" + dr["id"], "DataRule", dr["id"], schemaCode=dr["schemaCode"], propertyCode=dr["propertyCode"],
         dataRuleType=dr["dataRuleType"], checkType=dr["checkType"], options=dr["optionsParsed"])
for i, p in enumerate(props_list):
    node("property:" + p["code"], "DataItem", p.get("name"), code=p["code"], schemaCode=p.get("schemaCode"), propertyType=p.get("propertyType"))

edges = [
    OrderedDict([("from", "group:" + GROUP_ID), ("to", "app:" + APP_ID), ("type", "containsApp"), ("via", "app.groupId")]),
    OrderedDict([("from", "app:" + APP_ID), ("to", "folder:" + tree_items[0]["id"]), ("type", "containsFolder"), ("via", "folder.parentId=app.id")]),
    OrderedDict([("from", "app:" + APP_ID), ("to", "bizmodel:" + APP_CODE), ("type", "containsBizModel"), ("via", "trees[].appCode=app.code；child.parentId=app.id")]),
    OrderedDict([("from", "folder:" + tree_items[0]["id"]), ("to", "bizmodel:" + APP_CODE), ("type", "groups"), ("via", "trees 同级 Folder/BizModel；BizModel.parentId=app.id")]),
    OrderedDict([("from", "bizmodel:" + APP_CODE), ("to", "form:" + forms_items[0]["id"]), ("type", "hasForm"), ("via", "form.schemaCode=bizModel.code=wef_3155597513032468371")]),
    OrderedDict([("from", "bizmodel:" + APP_CODE), ("to", "workflow:" + workflow_items[0]["id"]), ("type", "hasWorkflow"), ("via", "workflow.schemaCode=bizModel.code=wef_3155597513032468371；workflow.workflowCode=address_pool")]),
    OrderedDict([("from", "bizmodel:" + APP_CODE), ("to", "view:" + view_items[0]["id"]), ("type", "hasView"), ("via", "view.schemaCode=bizModel.code；view.appCode=app.code=wef_3155597513032468371")]),
]
for br in br_items:
    edges.append(OrderedDict([("from", "bizmodel:" + APP_CODE), ("to", "businessrule:" + br["code"]), ("type", "hasBusinessRule"), ("via", "rule.schemaCode=wef_3155597513032468371；rule.code=" + br["code"]), ("designId", br["designRecord"]["id"]), ("runtimeId", br["runtimeRecord"]["id"])]))
    edges.append(OrderedDict([("from", "businessrule:" + br["code"]), ("to", "businessrule:" + br["code"]), ("type", "designVsRuntimeSameCode"), ("via", "code 相同、id 不同；DRAFT vs PUBLISH")]))
for dr in dr_items:
    edges.append(OrderedDict([("from", "datarule:" + dr["id"]), ("to", "bizmodel:" + APP_CODE), ("type", "belongsToSchema"), ("via", "datarule.schemaCode=wef_3155597513032468371")]))
    edges.append(OrderedDict([("from", "datarule:" + dr["id"]), ("to", "property:" + str(dr["propertyCode"])), ("type", "appliesToProperty"), ("via", "datarule.propertyCode=property.code"), ("propertyName", dr["propertyNameInModel"])]))
for p in props_list:
    edges.append(OrderedDict([("from", "property:" + p["code"]), ("to", "bizmodel:" + APP_CODE), ("type", "fieldOfSchema"), ("via", "property.schemaCode=wef_3155597513032468371")]))

dep_map = OrderedDict([
    ("meta", META),
    ("keyRelation", OrderedDict([
        ("primaryJoin", "schemaCode"),
        ("appCode", APP_CODE),
        ("schemaCode", APP_CODE),
        ("note", "本应用 appCode=code=schemaCode；所有模型子资源（表单/流程/视图/规则/字段）以 schemaCode 关联到 BizModel；业务规则另有 code 作为设计态/运行时记录的业务键。"),
    ])),
    ("nodes", nodes),
    ("edges", edges),
    ("externalDependenciesFromApi", OrderedDict([
        ("api", "GET /api/api/app/apppackage/dependencies?appCode=" + APP_CODE),
        ("summary", {
            "relativeDepartment": len(deps.get("relativeDepartment") or []),
            "relativeUser": len(deps.get("relativeUser") or []),
            "relativeRole": len(deps.get("relativeRole") or []),
            "relativeDictionary": len(deps.get("relativeDictionary") or []),
            "relativeApps": len(deps.get("relativeApps") or []),
            "relativeSchemas": len(deps.get("relativeSchemas") or []),
            "relativeBizService": len(deps.get("relativeBizService") or []),
            "relativeEnvironment": len(deps.get("relativeEnvironment") or []),
            "relativeAppPage": len(deps.get("relativeAppPage") or []),
            "relativeDashboard": len(deps.get("relativeDashboard") or []),
            "inheritSchemas": len(deps.get("inheritSchemas") or []),
            "templateSchema": deps.get("templateSchema"),
        }),
        ("referencesRedacted", OrderedDict([
            ("departmentRefs", [{"type": r.get("type"), "moduleName": r.get("moduleName"), "useLocation": r.get("useLocation"), "existence": r.get("existence")} for r in (deps.get("relativeDepartment") or [])]),
            ("userRefs", [{"type": r.get("type"), "moduleName": r.get("moduleName"), "useLocation": r.get("useLocation"), "existence": r.get("existence")} for r in (deps.get("relativeUser") or [])]),
            ("note", "仅保留引用位置/类型；个人姓名、手机号等未写入。原始响应中的个人字段不进入交付物。"),
        ])),
    ])),
    ("idDiscrepancies", OrderedDict([
        ("bizModel", {
            "appTreeBizModelNodeId": tree_items[1]["id"],
            "getAllSnapshotId": model_all.get("id"),
            "getAllCreatedTime": model_all.get("createdTime"),
            "status": "unresolved",
            "advice": "以 code/schemaCode=wef_3155597513032468371 作为稳定键关联；不要依赖 get_all 的 id/createdTime 作为持久主键。",
        }),
        ("businessRule", {
            "designIds": {r.get("code"): r.get("id") for r in br_design},
            "runtimeIds": {r.get("code"): r.get("id") for r in br_runtime},
            "status": "explained: 设计态与运行时双版本，code 对齐",
        }),
        ("propertyCount", {
            "bizpropertyList": len(props_list),
            "bizmodelsGetAll": len(props_codes),
            "difference": extra_prop_codes,
            "status": "explained: 多出 3 个选项字段 *_key 辅助属性",
        }),
    ])),
    ("unresolved", [
        "BizModel 持久化 id 存在两值（树节点 aa700ae1... vs get_all 快照 0eabf317...），后者疑似动态组装；未找到仅凭接口判定真实持久化主键的依据。",
        "业务规则 bizRuleType 0/1、数据规则 dataRuleType/checkType 枚举语义未在响应中声明，仅记录原值，未做语义推断。",
        "动作流资源未找到接口与数据，是否存在无法确认。",
    ]),
])

dump("dependency-map.json", dep_map)

# ---------------- 5. completeness-report.md ----------------
md = f"""# 云枢「地址池」应用第二阶段只读研究完整度报告

- 研究对象：{APP_NAME}（appCode=`{APP_CODE}`），仅此一个应用
- 生成时间：{GENERATED_AT}
- 约束执行：全程只读 GET；未修改/保存/发布；未读取业务数据；未导出 Token/Cookie/密码；未调用写接口；未进入其他应用。
- 数据来源：Chrome DevTools MCP 在页面内执行只读 GET 获取接口响应；原始响应体保存在 `cloudpivot-export/collected/raw/phase2/`（无请求头，无 Token）。

## 1. 应用详情结论

| 项目 | 值 |
|---|---|
| 应用 ID | `{APP_ID}` |
| 应用编码 | `{APP_CODE}` |
| 应用名称 | {APP_NAME} |
| 版本 | `null`（API 未返回应用版本；apppackage/get、appPackage、list_all 一致） |
| 状态 | enabled=true, deleted=false, builtInApp=false, fromAppMarket=false, agentApp=false |
| 分组 | 众创（groupId={GROUP_ID}, code={GROUP_CODE}） |
| 命名空间 | appNameSpace=p5lb |
| parentApp | `{app.get("parentApp")}`（自引用 appCode，非独立父应用） |
| 描述 | {app.get("appDescription")} |
| 创建/修改 | createdTime={app.get("createdTime")}；modifiedTime=null |
| schemaCode | `{APP_CODE}`（= appCode = code，模型/表单/流程/视图/规则共用） |

详情接口：`GET /api/api/app/apppackage/get?appCode={APP_CODE}` → errcode=0，`成功获取应用`。

## 2. 资源目录结论

| 资源类型 | 数量 | 接口 | 状态 |
|---|---:|---|---|
| 数据模型 BizModel | 1 | `GET /api/api/app/apppackage/trees?appCode={APP_CODE}` + `GET /api/api/app/bizmodels/get_all?schemaCode={APP_CODE}` | 已验证 |
| 模型分组 Folder | 1 | 同上（trees） | 已验证（默认分组） |
| 表单 Form | 1 | `GET /api/api/app/bizsheet/list?schemaCode={APP_CODE}` | 已验证 |
| 流程 Workflow | 1 | `GET /api/api/workflow/list?schemaCode={APP_CODE}` | 已验证（workflowCode=address_pool） |
| 视图 View/List | 1 | `GET /api/api/app/query/list?schemaCode={APP_CODE}`；详情 `query/get` | 已验证（LIST，10 列/11 操作） |
| 业务规则 Business Rules | 7 | 设计态 `GET /api/api/app/businessrule/list_by_schemacode?schemaCode={APP_CODE}`；运行时 `GET /api/api/runtime/business_rule/list_by_schemacode?schemaCode={APP_CODE}` | 已验证（7 设计 + 7 发布） |
| 数据规则 Data Rules | 8 | `GET /api/api/app/bizdatarule/list?schemaCode={APP_CODE}` | 已验证 |
| 数据项（字段） | 24（模型快照 27） | `GET /api/api/app/bizproperty/list?schemaCode={APP_CODE}`；`bizmodels/get_all` | 已验证（差 3 个 `*_key` 辅助属性） |
| 动作流 Action Flow | 未发现 | — | **未确认/未找到**（已加载 JS 801 条 /api 路径无独立动作流端点） |

### 2.1 核心资源 ID

- 模型分组 Folder：id=`{tree_items[0]["id"]}`，code=`{tree_items[0]["code"]}`，name={tree_items[0]["name"]}
- BizModel：树节点 id=`{tree_items[1]["id"]}`；get_all 快照 id=`{model_all.get("id")}`（createdTime={model_all.get("createdTime")} 为请求时刻，疑似动态快照）；code/schemaCode=`{APP_CODE}`；modelType=LIST；published=true；businessRuleEnable=true；properties=27；summary 字段=2；bizDataRuleModels=[]
- 表单：id=`{forms_items[0]["id"]}`，code=`{forms_items[0]["code"]}`，schemaCode=`{forms_items[0]["schemaCode"]}`，sheetType=0 默认表单，published=true
- 流程：id=`{workflow_items[0]["id"]}`，workflowCode=`{workflow_items[0]["workflowCode"]}`，schemaCode=`{workflow_items[0]["schemaCode"]}`，published=true
- 视图：id=`{view_items[0]["id"]}`，code=`{view_items[0]["code"]}`，schemaCode=`{view_items[0]["schemaCode"]}`，appCode=`{view_items[0]["appCode"]}`，queryPresentationType=LIST，publish=true

### 2.2 业务规则（7，默认规则均启用）

| code | 名称 | bizRuleType | 设计态 ID | 运行时 ID |
|---|---|---:|---|---|
| Available | 流程生效 | 0 | {br_items[0]["designRecord"]["id"]} | {br_items[0]["runtimeRecord"]["id"]} |
| Cancel | 流程作废 | 0 | {br_items[1]["designRecord"]["id"]} | {br_items[1]["runtimeRecord"]["id"]} |
| Create | 数据新增 | 0 | {br_items[2]["designRecord"]["id"]} | {br_items[2]["runtimeRecord"]["id"]} |
| Delete | 数据删除 | 0 | {br_items[3]["designRecord"]["id"]} | {br_items[3]["runtimeRecord"]["id"]} |
| GetList | 加载列表数据 | 1 | {br_items[4]["designRecord"]["id"]} | {br_items[4]["runtimeRecord"]["id"]} |
| Load | 加载表单详情 | 0 | {br_items[5]["designRecord"]["id"]} | {br_items[5]["runtimeRecord"]["id"]} |
| Update | 数据更新 | 0 | {br_items[6]["designRecord"]["id"]} | {br_items[6]["runtimeRecord"]["id"]} |

- 设计态：templateType=DRAFT, latestPublished=false, ruleVersion=null
- 运行时：templateType=PUBLISH, latestPublished=true, ruleVersion=1

### 2.3 数据规则（8）

全部 dataRuleType=1、checkType=4、options=`{{"maxLength":200}}`，绑定字段：

{chr(10).join(f"- `{d['propertyCode']}`（{d['propertyNameInModel']}）→ 规则 id `{d['id']}`" for d in dr_items)}

## 3. 关联关系

- 统一关联键：`schemaCode = {APP_CODE}`（该迁移应用中 schemaCode 与 appCode/code 相同）。
- 应用 → 模型分组/BizModel：`apppackage/trees?appCode` 返回 1 Folder + 1 BizModel。
- BizModel → 表单/流程/视图/业务规则/数据规则：全部通过 `schemaCode`；视图额外带 `appCode`。
- 流程另有业务编码 `workflowCode=address_pool`。
- 业务规则设计态与运行时 ID 不同，按 `schemaCode + code` 对齐。
- 数据规则通过 `propertyCode` 指向 24 个数据项中的 8 个字段，全部可匹配。
- 外部依赖（apppackage/dependencies）：relativeDepartment=1（地址池/地址池/发起权限，流程模块）、relativeUser=2（地址池/地址池/复核、抄送，流程模块）；其余关系数组为 0。个人/部门明细已脱敏，不写入交付物。

## 4. 接口研究要点

- 所有有效路径均来自已加载 JS 常量定义并经 GET 实测，非猜测。
- `main.af392519.js` 中 axios `baseURL=/api`，所以代码字符串 `/api/app/...` 实际请求是 `/api/api/app/...`。
- 后端业务错误也返回 HTTP 200，需检查 `errcode`（0 成功，10005 缺少必传参数）。
- 排除的误区：`GET /api/api/app/bizmodels/list` 返回 24 条全部 `type=Folder`，且传/不传 appCode 响应完全相同；它是跨应用模型分组列表，不能当单应用数据模型清单。单应用模型应从 `apppackage/trees?appCode` + `bizmodels/get_all?schemaCode` 获取。

## 5. 未确认/未解决事项

1. BizModel 持久化 ID 两值不一致：树节点 `aa700ae1...` vs get_all 快照 `0eabf317...`（后者 createdTime 为请求时刻，疑似动态组装）；稳定关联用 code/schemaCode。
2. `bizRuleType`（0/1）、`dataRuleType`/`checkType` 枚举语义 API 未声明，仅记录原始值。
3. 动作流（Action Flow）未找到接口或资源，是否存在无法确认；视图 queryActions=11 仅为列表操作按钮，不等同独立动作流。
4. 报表/自定义页面/数据权限等其它模块未调用接口，未验证；本阶段未展开设计器内部配置。
5. 未读取任何业务数据；页面 UI 文本仅用于确认对象标识，不进入本报告。

## 6. 交付文件

- `application-detail.json`
- `resource-inventory.json`
- `api-catalog.json`
- `dependency-map.json`
- `completeness-report.md`
"""
with open(os.path.join(OUT, "completeness-report.md"), "w", encoding="utf-8") as f:
    f.write(md)
print("written:", os.path.join(OUT, "completeness-report.md"))
print("done: apps=1 resources:", len(br_items), len(dr_items), len(sheets), len(views), len(workflows))
