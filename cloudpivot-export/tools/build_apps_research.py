#!/usr/bin/env python3
"""Build phase-1 read-only probe deliverables for the CloudPivot apps page.

Inputs : cloudpivot-export/collected/raw/*.json (captured via Chrome DevTools MCP)
Outputs: cloudpivot-export/research/apps-list-research.json
         cloudpivot-export/research/api-catalog.json
No secrets (Cookie / Token / password) are read or written by this script.
"""
import json
import os
from collections import OrderedDict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "collected", "raw")
RESEARCH = os.path.join(ROOT, "research")
os.makedirs(RESEARCH, exist_ok=True)


def load(name):
    with open(os.path.join(RAW, name), encoding="utf-8") as f:
        return json.load(f)


page_raw = load("appgroup-list-page-v2.json")
groups_raw = load("appgroup-list-v2.json")
all_group_raw = load("apppackage-list-all-group.json")
login_raw = load("user-info-login.json")

TARGET = "https://cloudpivot.example.invalid/admin#/apps"
GENERATED_AT = "2026-12-18T11:52:00+08:00"


def pick_app(a):
    return OrderedDict([
        ("code", a.get("code")),
        ("name", a.get("name")),
        ("id", a.get("id")),
        ("groupId", a.get("groupId")),
        ("appNameSpace", a.get("appNameSpace")),
        ("enabled", a.get("enabled")),
        ("sortKey", a.get("sortKey")),
        ("builtInApp", a.get("builtInApp")),
        ("fromAppMarket", a.get("fromAppMarket")),
        ("createdTime", a.get("createdTime")),
        ("modifiedTime", a.get("modifiedTime")),
        ("appDescription", a.get("appDescription")),
        ("parentApp", a.get("parentApp")),
    ])


group_list = []
app_list = []
for g in page_raw["data"]["content"]:
    children = g.get("children") or []
    group_list.append(OrderedDict([
        ("id", g.get("id")),
        ("code", g.get("code")),
        ("name", g.get("name")),
        ("i18nMessage", g.get("i18nMessage")),
        ("appCountInResponse", len(children)),
        ("total", g.get("total")),
        ("totalPages", g.get("totalPages")),
    ]))
    for i, a in enumerate(children):
        item = pick_app(a)
        item["groupName"] = g.get("name")
        item["orderInGroup"] = i + 1
        app_list.append(item)

# ---------- JS resources observed ----------
ENTRY_SCRIPTS = [
    "https://cloudpivot.example.invalid/admin/js/chunk-vendors.8024dac4.js",
    "https://cloudpivot.example.invalid/admin/js/main.af392519.js",
    "https://cloudpivot.example.invalid/admin/config.js?v=1.7",
    "https://static.cloudflareinsights.com/beacon.min.js/vce701823e78c4301a35b7e07294d87301792088814092",
]
ASYNC_CHUNKS = [
    "61944.baad1231.js", "37579.0eb1c68e.js", "90110.285ae788.js", "91533.ec9af046.js",
    "15420.ee4e2643.js", "37892.d5d48d45.js", "97443.aaae2c2e.js", "58977.cb7eecda.js",
    "53167.9d49df99.js", "59206.38f15868.js", "72111.acab0928.js", "91361.a90bed1a.js",
    "17116.a7ac83c6.js", "2397.1aa709f8.js", "10236.d038fbf8.js", "50642.b908ff5e.js",
    "system-lang-zh.12b99ecd.js", "10735.a4bd8c9f.js", "96663.fc39a607.js",
    "88312.8393671d.js", "64761.b1803984.js", "99847.68511906.js", "40275.8bc52c1d.js",
    "57560.e7c1f616.js", "77983.39fa7e52.js", "32660.ab5d8dad.js", "40630.0b00631d.js",
    "99618.621702d1.js", "2326.21e9899b.js", "70675.cdde889e.js", "98738.6e33907f.js",
    "25625.cf5eb60a.js", "91092.a2fc2dea.js", "12017.f7ad9bd9.js", "23398.6b2f3b4f.js",
    "13108.0c7b7344.js", "45270.8e1ea21e.js", "pc-form-common.60df4d5f.js",
]
ASYNC_CHUNK_URLS = ["https://cloudpivot.example.invalid/admin/js/" + c for c in ASYNC_CHUNKS]

# ---------- Network requests observed on reload (#/apps) ----------
RELEVANT_REQUESTS = [
    OrderedDict([("reqid", 1), ("method", "GET"), ("url", "https://cloudpivot.example.invalid/admin#/apps"), ("status", 200), ("purpose", "文档入口（SPA 外壳）")]),
    OrderedDict([("reqid", 2), ("method", "GET"), ("url", "https://cloudpivot.example.invalid/admin/js/chunk-vendors.8024dac4.js"), ("status", 200), ("purpose", "第三方依赖包，vendor chunk")]),
    OrderedDict([("reqid", 3), ("method", "GET"), ("url", "https://cloudpivot.example.invalid/admin/js/main.af392519.js"), ("status", 200), ("purpose", "主入口 JS（含 API 定义：list_page_v2 等）")]),
    OrderedDict([("reqid", 4), ("method", "GET"), ("url", "https://cloudpivot.example.invalid/admin/config.js?v=1.7"), ("status", 200), ("purpose", "运行时配置")]),
    OrderedDict([("reqid", 24), ("method", "GET"), ("url", "https://cloudpivot.example.invalid/api/api/organization/user/info_login"), ("status", 200), ("purpose", "登录用户信息（用于判定登录态）")]),
    OrderedDict([("reqid", 62), ("method", "GET"), ("url", "https://cloudpivot.example.invalid/api/api/app/appgroup/list/v2"), ("status", 200), ("purpose", "应用分组列表（扁平，不含应用）")]),
    OrderedDict([("reqid", 63), ("method", "GET"), ("url", "https://cloudpivot.example.invalid/api/api/system/checkUserCreateAppPerm"), ("status", 200), ("purpose", "当前用户是否有新建应用权限")]),
    OrderedDict([("reqid", 80), ("method", "GET"), ("url", "https://cloudpivot.example.invalid/api/api/app/appgroup/list_page_v2?page=0&size=70&maxGroupSize=12"), ("status", 200), ("purpose", "★ 应用管理页主数据接口：分组 + 应用列表")]),
    OrderedDict([("reqid", 83), ("method", "GET"), ("url", "https://cloudpivot.example.invalid/api/api/system/count_config"), ("status", 200), ("purpose", "系统配置计数")]),
]

OTHER_OBSERVED_API = [
    "/api/public/theme/findAll",
    "/api/public/getSystemLangPack?langPackLocationType=ADMIN",
    "/api/api/system/getSettingByType?settingType=MAP_CONF",
    "/api/api/system/get_upload_setting",
    "/api/api/system/custom/component/list?category=portalPage&status=ENABLE&extendComponentType=FRONT",
    "/api/api/system/custom/component/list?category=form&status=ENABLE&extendComponentType=FRONT",
    "/api/public/system/config",
    "/api/api/system/plugin/checkPluginPermission?pluginType=DEV_COPILOT",
    "/api/api/license/notifyExpired",
]

research = OrderedDict([
    ("meta", OrderedDict([
        ("phase", "phase-1-readonly-probe"),
        ("name", "奥哲云枢应用管理页 - 应用列表只读探测"),
        ("generatedAt", GENERATED_AT),
        ("targetUrl", TARGET),
        ("origin", "https://cloudpivot.example.invalid"),
        ("tool", "Chrome DevTools MCP (list_pages / select_page / navigate_page(reload) / evaluate_script / list_network_requests / get_network_request)"),
        ("readOnly", True),
        ("mutationPerformed", "none"),
        ("actions", [
            "列出并选择已打开的 #/apps 页面",
            "reload 一次以捕获完整网络请求（仅 GET 静态资源与只读接口）",
            "读取 title/URL/DOM/performance resource",
            "通过 DevTools Network 读取 list_page_v2 与 list/v2 的响应",
            "在页面内以 GET 复测 list_page_v2 分页参数、list_all_group、list_app_by_group",
            "未点击任何按钮，未进入其他页面，未调用任何 POST/PUT/DELETE 接口",
        ]),
        ("secretsPolicy", "Cookie / Authorization Token / 密码均未写入本文件；所有请求头已剔除，仅保留方法、URL、状态码、响应体结构。"),
        ("rawEvidence", "../collected/raw/appgroup-list-page-v2.json 等（原始响应体，无请求头）"),
    ])),
    ("loginCheck", OrderedDict([
        ("loggedIn", True),
        ("isAdmin", True),
        ("user", OrderedDict([
            ("username", login_raw.get("username")),
            ("displayName", login_raw.get("name")),
            ("userId", login_raw.get("id")),
        ])),
        ("evidence", [
            "localStorage 存在 token 键（值为 661 字符字符串，未导出）",
            "localStorage._isAdmin === 'true'",
            "sessionStorage 存在 user / IS_WECHAT 键",
            "GET /api/api/organization/user/info_login -> errcode 0, errmsg 获取当前登录用户信息成功, data.username=admin",
            "GET /api/api/app/appgroup/list_page_v2 -> HTTP 200, errcode 0, 返回 16 个应用",
        ]),
        ("note", "登录态由 localStorage.token（请求时作为 Authorization: Bearer <token>）与同源 Cookie SESSION 共同维持；具体值未记录。"),
    ])),
    ("pageInfo", OrderedDict([
        ("title", "云枢-应用管理"),
        ("url", "https://cloudpivot.example.invalid/admin#/apps"),
        ("origin", "https://cloudpivot.example.invalid"),
        ("hashRoute", "#/apps"),
        ("readyState", "complete"),
        ("navTiming", OrderedDict([("domContentLoadedMs", 2647), ("loadMs", 2650)])),
        ("frontendStack", OrderedDict([
            ("framework", "Vue 2.7.16"),
            ("appType", "SPA（hash 路由 /admin#/apps）"),
            ("build", "Webpack 异步 chunk 拆分，资源根路径 /admin/js/、/admin/css/"),
            ("uiHints", ["vuex（localStorage.vuex）", "本页面组件使用 scoped CSS，data-v-fb707076 / data-v-43cae351 等"]),
        ])),
    ])),
    ("domAnalysis", OrderedDict([
        ("appContainerSelector", ".group-wrap .group"),
        ("groupTitleSelector", ".group-wrap .group .group-title .name"),
        ("appCardSelector", ".group-wrap .group .list-wrap .app-item-view"),
        ("appIdAttribute", "app-item-view 元素的 id 属性 = 应用 code"),
        ("domAppCount", len(app_list)),
        ("domGroupCount", len(group_list)),
        ("matchesApiResponse", True),
        ("domGroups", [OrderedDict([("name", g["name"]), ("count", g["appCountInResponse"])]) for g in group_list]),
        ("bodyTextPreview", "应用管理 / 门户管理 / 组织机构 / 业务集成 / AI平台 / 系统管理 | admin | 应用列表 | 导入应用 | 新建应用 | 默认(4) | 众创(9) | 华菁(3)"),
    ])),
    ("appList", OrderedDict([
        ("source", "GET /api/api/app/appgroup/list_page_v2?page=0&size=70&maxGroupSize=12"),
        ("totalApps", len(app_list)),
        ("totalGroups", len(group_list)),
        ("groups", group_list),
        ("apps", app_list),
        ("integrity", OrderedDict([
            ("uniqueCodes", len({a["code"] for a in app_list})),
            ("uniqueIds", len({a["id"] for a in app_list})),
            ("allEnabled", all(a["enabled"] for a in app_list)),
            ("verifiedAgainstDom", True),
        ])),
    ])),
    ("javascriptResources", OrderedDict([
        ("summary", OrderedDict([
            ("documentScriptTags", 4),
            ("uniqueJsUrlsLoaded", 42),
            ("asyncChunkCount", len(ASYNC_CHUNK_URLS)),
            ("cssFilesLoaded", 26),
            ("observedApiDefinitionFile", "https://cloudpivot.example.invalid/admin/js/main.af392519.js"),
            ("apiPrefixNote", "main.js 内 axios 的 baseURL 为 /api，接口字符串写作 /api/app/...，实际请求路径为 /api/api/app/..."),
        ])),
        ("entryScripts", ENTRY_SCRIPTS),
        ("vendorBundle", "https://cloudpivot.example.invalid/admin/js/chunk-vendors.8024dac4.js"),
        ("mainBundle", "https://cloudpivot.example.invalid/admin/js/main.af392519.js"),
        ("asyncChunks", ASYNC_CHUNK_URLS),
        ("keyFindings", [
            "main.af392519.js（约 1.72MB）包含应用列表相关 API 封装：getAppgroup -> /api/app/appgroup/list/v2；getAppgroupV1 -> /api/app/appgroup/list；getAppgroupV1Page -> /api/app/appgroup/list_page；getAppgroupV2Page -> /api/app/appgroup/list_page_v2；getPagedAppsInGroup -> /api/app/appgroup/list_app_by_group。",
            "同文件还存在 apppackage 系列接口清单：/api/app/apppackage/list_all、list_all_group、list_relatives、/api/app/apppackage/check（POST）、import（POST）、publish、recycle/*、physically_delete 等；本阶段仅调用只读 GET 的 list_all_group。",
            "页面加载时按路由异步加载 38 个业务 chunk（含 system-lang-zh、pc-form-common），均为 GET 静态资源。",
            "外部脚本仅 Cloudflare Insights beacon（static.cloudflareinsights.com），另有 Cloudflare RUM 上报（/cdn-cgi/rum）。",
        ]),
    ])),
    ("networkRequests", OrderedDict([
        ("captureMethod", "reload 后通过 Chrome DevTools Network 列表读取，共 83 条请求"),
        ("totalRequests", 83),
        ("relevantRequests", RELEVANT_REQUESTS),
        ("otherObservedApiPaths", OTHER_OBSERVED_API),
        ("appListRelatedRequests", [
            "reqid=62 GET /api/api/app/appgroup/list/v2（分组）",
            "reqid=80 GET /api/api/app/appgroup/list_page_v2?page=0&size=70&maxGroupSize=12（应用列表，★核心）",
            "reqid=63 GET /api/api/system/checkUserCreateAppPerm（新建应用权限，非列表数据）",
        ]),
    ])),
    ("apiDiscovery", OrderedDict([
        ("found", True),
        ("primaryApi", "GET https://cloudpivot.example.invalid/api/api/app/appgroup/list_page_v2"),
        ("observedQuery", OrderedDict([("page", "0"), ("size", "70"), ("maxGroupSize", "12")])),
        ("auxiliaryApis", [
            "GET /api/api/app/appgroup/list/v2（仅分组元数据，4 个分组：全部/默认/众创/华菁）",
            "GET /api/api/app/apppackage/list_all_group（完整分组树，含全部应用，4 组 16 应用）",
            "GET /api/api/app/appgroup/list_app_by_group?groupCode=<code>&page=0&size=100（按分组分页获取应用，groupCode 必传）",
        ]),
        ("canFetchFullAppListViaApi", True),
        ("fullFetchEvidence", OrderedDict([
            ("actualRequest", "page=0&size=70&maxGroupSize=12 -> totalElements=16, totalPages=1, 3 分组 4/9/3，共 16 个应用"),
            ("domMatch", "DOM .app-item-view 数量 16，code 集合与 API 完全一致"),
            ("largerPageProbe", "page=0&size=100&maxGroupSize=100 -> 仍为 16 个应用，3 分组 4/9/3"),
            ("paginationProbe", "page=0&size=5&maxGroupSize=3 -> totalPages=2，默认组返回 3/4、众创组返回 2/9，说明 size 为单页分组条目预算、maxGroupSize 为单组单页上限，需翻页直到 totalPages"),
        ])),
        ("caveat", "若未来分组/应用数超过 size 或 maxGroupSize，需按 totalPages 翻页汇总；当前 16 个应用 1 页即可取全。分页探测中 page=0&size=5&maxGroupSize=3 时 totalElements 返回 9（与 16 不一致），因此批量采集应以各分组 children 长度 + 分组 total 累积去重校验，而非仅信 totalElements。"),
    ])),
])

# ---------- API catalog ----------
APP_FIELDS = OrderedDict([
    ("id", {"type": "string", "nullable": False, "desc": "应用记录主键 UUID（32 位 hex，非应用 code）", "example": "42d9d87b05474090980838e19ae1e0fc"}),
    ("code", {"type": "string", "nullable": False, "desc": "应用编码（页面路由/接口中使用的应用标识，如 wef_/crm_/all_001）", "example": "wef_3155597513032468371"}),
    ("name", {"type": "string", "nullable": False, "desc": "应用显示名称", "example": "地址池"}),
    ("name_i18n", {"type": "string(JSON)", "nullable": False, "desc": "多语言名称 JSON 字符串", "example": "{\"zh\":\"地址池\"}"}),
    ("i18nMessage", {"type": "string", "nullable": False, "desc": "已解析显示名（同 name）", "example": "地址池"}),
    ("groupId", {"type": "string", "nullable": False, "desc": "所属分组 id，对应分组对象 id", "example": "a208b6d2c9ef4a83b003d88e6920abf0"}),
    ("appNameSpace", {"type": "string", "nullable": False, "desc": "应用命名空间短码（4 位）", "example": "p5lb"}),
    ("enabled", {"type": "boolean", "nullable": False, "desc": "是否启用", "example": True}),
    ("deleted", {"type": "boolean", "nullable": False, "desc": "是否已删除", "example": False}),
    ("favorites", {"type": "boolean", "nullable": False, "desc": "是否当前用户收藏", "example": False}),
    ("sortKey", {"type": "integer", "nullable": False, "desc": "排序键", "example": 138}),
    ("builtInApp", {"type": "boolean", "nullable": False, "desc": "是否内置应用", "example": False}),
    ("fromAppMarket", {"type": "boolean", "nullable": False, "desc": "是否来自应用市场", "example": False}),
    ("agentApp", {"type": "boolean", "nullable": False, "desc": "是否智能体应用", "example": False}),
    ("logoUrl", {"type": "string|null", "nullable": True, "desc": "图标样式串（图标类名;渐变色）", "example": "h-icon-all-education;linear-gradient( 45deg, #7765EC 0%, #9E8DFE 100%)"}),
    ("options", {"type": "string(JSON)|null", "nullable": True, "desc": "主题等扩展配置 JSON 字符串", "example": "{\"themeType\":\"system\",\"color\":\"\"}"}),
    ("appDescription", {"type": "string|null", "nullable": True, "desc": "应用描述（迁移应用有值）", "example": "来自泛微表单配置的迁移表单，待管理员验收。"}),
    ("parentApp", {"type": "string(JSON)|null", "nullable": True, "desc": "父应用引用 JSON 字符串，通常 {\"appCode\":\"...\"}", "example": "{\"appCode\":\"wef_3155597513032468371\"}"}),
    ("createdTime", {"type": "string(datetime)|null", "nullable": False, "desc": "创建时间（yyyy-MM-dd HH:mm:ss）", "example": "2026-12-15 17:33:51"}),
    ("modifiedTime", {"type": "string(datetime)|null", "nullable": True, "desc": "修改时间", "example": None}),
    ("createdBy", {"type": "string|null", "nullable": True, "desc": "创建人 id（部分应用为空）", "example": "2c9280a26706a73a016706a93ccf002b"}),
    ("modifiedBy", {"type": "string|null", "nullable": True, "desc": "修改人 id", "example": None}),
    ("remarks", {"type": "string|null", "nullable": True, "desc": "备注（当前全为 null）", "example": None}),
    ("type", {"type": "null", "nullable": True, "desc": "保留字段（当前恒为 null）", "example": None}),
    ("packagePermissionModel", {"type": "null", "nullable": True, "desc": "权限模型（当前恒为 null）", "example": None}),
    ("content", {"type": "null", "nullable": True, "desc": "保留字段", "example": None}),
    ("children", {"type": "null", "nullable": True, "desc": "子节点（应用条目恒为 null）", "example": None}),
    ("appFunctionList", {"type": "null", "nullable": True, "desc": "应用功能列表（当前恒为 null）", "example": None}),
    ("version", {"type": "null", "nullable": True, "desc": "版本（当前恒为 null）", "example": None}),
    ("agentCode", {"type": "null", "nullable": True, "desc": "智能体编码（当前恒为 null）", "example": None}),
    ("agentId", {"type": "null", "nullable": True, "desc": "智能体 id（当前恒为 null）", "example": None}),
    ("appKey", {"type": "null", "nullable": True, "desc": "应用 Key（当前恒为 null）", "example": None}),
    ("appSecret", {"type": "null", "nullable": True, "desc": "应用 Secret（当前恒为 null，未返回密钥）", "example": None}),
    ("appGroupName", {"type": "null", "nullable": True, "desc": "分组名（当前恒为 null，分组名在分组对象上）", "example": None}),
    ("logoUrlId", {"type": "null", "nullable": True, "desc": "图标文件 id（当前恒为 null）", "example": None}),
])

GROUP_FIELDS = OrderedDict([
    ("id", {"type": "string", "desc": "分组 id", "example": "a208b6d2c9ef4a83b003d88e6920abf0"}),
    ("code", {"type": "string", "desc": "分组编码", "example": "zhongchuang"}),
    ("name", {"type": "string", "desc": "分组名称", "example": "众创"}),
    ("name_i18n", {"type": "string(JSON)", "desc": "多语言名称", "example": "{\"zh\":\"众创\"}"}),
    ("i18nMessage", {"type": "string", "desc": "已解析显示名", "example": "众创"}),
    ("total", {"type": "integer", "desc": "该分组应用总数", "example": 9}),
    ("totalPages", {"type": "integer", "desc": "该分组分页总数（当前均为 1）", "example": 1}),
    ("children", {"type": "array<AppItem>", "desc": "该分组应用列表", "example": "[...]"}),
])

DATA_ENVELOPE = OrderedDict([
    ("view", {"type": "null", "desc": "视图配置，当前为 null"}),
    ("parentData", {"type": "null", "desc": "父级数据，当前为 null"}),
    ("totalPages", {"type": "integer", "desc": "分组级总页数（当前 1）"}),
    ("sumLine", {"type": "null", "desc": "汇总行，当前为 null"}),
    ("sumMap", {"type": "null", "desc": "汇总映射，当前为 null"}),
    ("totalElements", {"type": "integer", "desc": "应用条目总数（标准请求下为 16）"}),
    ("content", {"type": "array<Group>", "desc": "分组数组，每组携带 children 应用列表"}),
])

primary_api = OrderedDict([
    ("id", "appgroup-list-page-v2"),
    ("name", "分页获取应用分组及应用列表 V2（应用管理页主数据接口）"),
    ("method", "GET"),
    ("path", "/api/api/app/appgroup/list_page_v2"),
    ("fullUrlExample", "https://cloudpivot.example.invalid/api/api/app/appgroup/list_page_v2?page=0&size=70&maxGroupSize=12"),
    ("sourceDefinition", "main.af392519.js -> getAppgroupV2Page: n.Z.get('/api/app/appgroup/list_page_v2', {params: e})，axios baseURL=/api"),
    ("trigger", "打开 /admin#/apps 应用管理页面时由前端自动发起（本次 reload 捕获为 reqid=80）"),
    ("auth", "需要登录态：请求头 Authorization: Bearer <localStorage.token> + 同源 Cookie SESSION；Token/Cookie 值不记录"),
    ("readOnly", True),
    ("queryParams", OrderedDict([
        ("page", {"type": "integer", "required": True, "observed": "0", "desc": "页码，从 0 开始"}),
        ("size", {"type": "integer", "required": True, "observed": "70", "desc": "单页分组条目预算（页内 children 合计上限）"}),
        ("maxGroupSize", {"type": "integer", "required": True, "observed": "12", "desc": "单个分组单页最多返回的应用数"}),
    ])),
    ("responseEnvelope", OrderedDict([
        ("errcode", {"type": "integer", "desc": "0 表示成功"}),
        ("errmsg", {"type": "string", "observed": "成功获取应用列表接口"}),
        ("data", DATA_ENVELOPE),
        ("traceId", {"type": "string", "desc": "链路追踪 id"}),
    ])),
    ("groupFields", GROUP_FIELDS),
    ("appItemFields", APP_FIELDS),
    ("observedResponse", OrderedDict([
        ("httpStatus", 200),
        ("errcode", 0),
        ("errmsg", "成功获取应用列表接口"),
        ("data.totalElements", 16),
        ("data.totalPages", 1),
        ("groups", [OrderedDict([("code", g["code"]), ("name", g["name"]), ("total", g["total"]), ("returned", g["appCountInResponse"])]) for g in group_list]),
        ("sampleAppItem", pick_app([a for g in page_raw["data"]["content"] for a in (g["children"] or [])][3])),
    ])),
    ("verification", OrderedDict([
        ("domApps", 16),
        ("apiApps", 16),
        ("exactCodeSetMatch", True),
        ("probes", [
            {"query": "page=0&size=70&maxGroupSize=12", "httpStatus": 200, "errcode": 0, "totalElements": 16, "totalPages": 1, "returned": 16},
            {"query": "page=0&size=100&maxGroupSize=100", "httpStatus": 200, "errcode": 0, "totalElements": 16, "totalPages": 1, "returned": 16},
            {"query": "page=0&size=5&maxGroupSize=3", "httpStatus": 200, "errcode": 0, "totalElements": 9, "totalPages": 2, "returned": 5, "note": "分组 totalPages=2(默认4/返回3)、3(众创9/返回2)；totalElements 与总数不一致，需按 totalPages 翻页并去重累计"},
        ]),
    ])),
    ("reproduction", OrderedDict([
        ("browserSnippet", "const token = localStorage.getItem('token'); const r = await fetch('/api/api/app/appgroup/list_page_v2?page=0&size=70&maxGroupSize=12', { headers: { Authorization: 'Bearer ' + token, 'x-client-lang': 'zh' } }); const json = await r.json();"),
        ("noSecretStored", True),
    ])),
])

catalog = OrderedDict([
    ("meta", OrderedDict([
        ("catalogName", "奥哲云枢应用管理页 API 目录（第一阶段只读探测）"),
        ("generatedAt", GENERATED_AT),
        ("targetOrigin", "https://cloudpivot.example.invalid"),
        ("targetPage", TARGET),
        ("scope", "仅覆盖 #/apps 应用管理页加载过程观察到的接口及只读 GET 复测；未调用任何写接口"),
        ("secretsPolicy", "不包含 Cookie / Authorization Token / 密码；请求头未记录"),
    ])),
    ("primaryApi", primary_api),
    ("otherApisObserved", [
        OrderedDict([
            ("id", "appgroup-list-v2"), ("method", "GET"), ("path", "/api/api/app/appgroup/list/v2"),
            ("purpose", "获取应用分组列表（扁平分组，不含应用）"), ("observedStatus", 200), ("errcode", 0),
            ("errmsg", "成功获取应用分组列表"),
            ("responseShape", "{errcode, errmsg, data:[{id, remarks, createdTime, modifiedTime, deleted, createdBy, modifiedBy, code, name, name_i18n, sortKey, children:null, i18nMessage}], traceId}"),
            ("items", [{"code": g.get("code"), "name": g.get("name"), "id": g.get("id"), "sortKey": g.get("sortKey")} for g in groups_raw.get("data", [])]),
            ("trigger", "应用管理页加载（reqid=62）"),
        ]),
        OrderedDict([
            ("id", "apppackage-list-all-group"), ("method", "GET"), ("path", "/api/api/app/apppackage/list_all_group"),
            ("purpose", "获取完整应用分组树（含全部应用，可用于全量应用清单）"), ("observedStatus", 200), ("errcode", 0),
            ("errmsg", "获取应用分组接口成功"),
            ("responseShape", "{errcode, errmsg, data:[Group{id, code, name, name_i18n, sortKey, children:[AppItem...]}]}"),
            ("observedGroups", [{"code": g.get("code"), "name": g.get("name"), "children": len(g.get("children") or [])} for g in all_group_raw.get("data", [])]),
            ("note", "主页面未直接调用（本次探测主动 GET 验证），data 为分组数组，首组 code=all 聚合全部 16 个应用"),
        ]),
        OrderedDict([
            ("id", "appgroup-list-app-by-group"), ("method", "GET"), ("path", "/api/api/app/appgroup/list_app_by_group"),
            ("purpose", "按分组分页获取应用"), ("observedStatus", 200), ("errcode", 0),
            ("requiredParams", [{"name": "groupCode", "required": True, "note": "缺少时报 errcode=10005 缺少必传参数：groupCode"}]),
            ("optionalParamsObserved", [{"name": "page", "value": "0"}, {"name": "size", "value": "100"}]),
            ("responseShape", "同 list_page_v2 的 data 结构（view/parentData/totalPages/sumLine/sumMap/totalElements/content）"),
            ("verifiedCall", "groupCode=default&page=0&size=100 -> errcode 0, totalElements 4, content 返回默认组 4 个应用"),
        ]),
        OrderedDict([
            ("id", "check-user-create-app-perm"), ("method", "GET"), ("path", "/api/api/system/checkUserCreateAppPerm"),
            ("purpose", "查询当前用户是否有创建应用权限"), ("observedStatus", 200), ("errcode", 0), ("data", True),
            ("trigger", "应用管理页加载（reqid=63）"),
        ]),
        OrderedDict([
            ("id", "user-info-login"), ("method", "GET"), ("path", "/api/api/organization/user/info_login"),
            ("purpose", "获取当前登录用户信息（用于判定登录态）"), ("observedStatus", 200), ("errcode", 0),
            ("usedFor", "loginCheck；仅保留 username/name/id，其余个人字段未落盘"),
        ]),
    ]),
    ("relatedEndpointsDiscoveredInJs", OrderedDict([
        ("note", "从 main.af392519.js 字符串中提取的同模块接口，仅登记未调用；其中 POST/DELETE 为写接口，本阶段未触碰。"),
        ("appGroupReadEndpoints", [
            "GET /api/api/app/appgroup/list",
            "GET /api/api/app/appgroup/list/v2",
            "GET /api/api/app/appgroup/list_page",
            "GET /api/api/app/appgroup/list_page_v2",
            "GET /api/api/app/appgroup/list_app_by_group",
            "GET /api/api/app/appgroup/list_find",
            "GET /api/api/app/appgroup/exist_app",
            "GET /api/api/app/appgroup/get",
        ]),
        ("appPackageReadEndpoints", [
            "GET /api/api/app/apppackage/list_all",
            "GET /api/api/app/apppackage/list_all_group",
            "GET /api/api/app/apppackage/recycle/list",
            "GET /api/api/app/apppackage/dependencies",
            "GET /api/api/app/apppackage/list_relatives",
        ]),
        ("writeEndpointsNotCalled", [
            "POST /api/api/app/appgroup/create",
            "POST /api/api/app/appgroup/update",
            "POST /api/api/app/appgroup/delete",
            "POST /api/api/app/appgroup/batch_update",
            "POST /api/api/app/apppackage/import",
            "POST /api/api/app/apppackage/check",
            "POST /api/api/app/apppackage/publish",
            "POST /api/api/app/apppackage/physically_delete",
            "POST /api/api/app/apppackage/recycle/restore",
        ]),
    ])),
    ("summary", OrderedDict([
        ("foundAppListApi", True),
        ("totalApps", 16),
        ("totalGroups", 3),
        ("canFetchCompleteAppListViaApi", True),
        ("recommendedStrategy", "调用 GET /api/api/app/appgroup/list_page_v2?page=0&size=200&maxGroupSize=100，按 data.content[].children 汇总 code/name/groupId/id；当 data.totalPages>1 或任一分组 total > 实际 children 数时按 page 递增翻页，最后以 code 去重校验。"),
    ])),
])

with open(os.path.join(RESEARCH, "apps-list-research.json"), "w", encoding="utf-8") as f:
    json.dump(research, f, ensure_ascii=False, indent=2)
with open(os.path.join(RESEARCH, "api-catalog.json"), "w", encoding="utf-8") as f:
    json.dump(catalog, f, ensure_ascii=False, indent=2)

print("apps:", len(app_list), "groups:", len(group_list))
print("written:", os.path.join(RESEARCH, "apps-list-research.json"))
print("written:", os.path.join(RESEARCH, "api-catalog.json"))
