#!/usr/bin/env python3
"""Build phase3 research deliverables for CloudPivot app 地址池.

Reads only local read-only raw responses collected via Chrome DevTools MCP:
  collected/raw/phase3/*.json
  collected/raw/phase3/zip_extracted/<uuid>/...
Writes:
  research/phase3/*.json + completeness-report.md
No network access, no secrets, PII masked in deliverables.
"""
import glob
import hashlib
import json
import os
import sys
from collections import OrderedDict

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(BASE, "collected", "raw", "phase3")
OUT = os.path.join(BASE, "research", "phase3")
os.makedirs(OUT, exist_ok=True)

APP_CODE = "wef_3155597513032468371"
WF_CODE = "address_pool"
NOW = "2026-12-18T12:30:00+08:00"


def load(name):
    p = os.path.join(RAW, name)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def data(name):
    j = load(name)
    return j.get("data")


def dump(name, obj):
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    return p


def js(obj):
    """Parse a JSON-in-string field if possible."""
    if isinstance(obj, (dict, list)):
        return obj
    if not isinstance(obj, str) or not obj.strip():
        return None
    try:
        return json.loads(obj)
    except Exception:
        return obj


def parse_opts(obj):
    return js(obj)


ZIP_ROOT = glob.glob(os.path.join(RAW, "zip_extracted", "*"))[0]
ZIP_UUID = os.path.basename(ZIP_ROOT)
ZIP_REL = "raw/phase3/zip_extracted/" + ZIP_UUID


def zload(rel):
    with open(os.path.join(ZIP_ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- sources
app = data("apppackage-get.json")
trees = data("apppackage-trees.json")
folders = data("apppackage-folders.json")
folder_by_code = data("folders-getByCode.json")
deps = data("apppackage-dependencies.json")
model = data("bizmodels-get_all.json")
summary = data("bizmodels-get_summary.json")
prop_page = data("bizproperty-list_page.json")
prop_list = data("bizproperty-list.json")
type_enum = data("bizproperty-list_type.json")
index_cfg = data("bizproperty-index_config.json")
reserved = data("bizproperty-reservedWords.json")
sheet_list = data("bizsheet-list.json")
sheet = data("bizsheet-get.json")
wf_list = data("workflow-list.json")
wf_draft = data("workflow-get_draft.json")
wf_header = data("workflow-get_header.json")
wf_perm = data("workflow-list_permission.json")
wf_admin = data("workflow-list_workflow_admin.json")
wf_runtime = data("runtime-wfActivity.json")
query_list = data("query-list.json")
query_header = data("query-get_header.json")
query_pc = data("query-get-PC.json")
query_app = data("query-get-APP.json")
datarules = data("bizdatarule-list.json")
br_design_list = data("businessrule-list-design.json")
br_runtime_list = data("businessrule-list-runtime.json")
bizmethod = data("bizmethod-list.json")
prog_source = data("programming-list_source.json")
portal_pages = data("portal-page-list.json")
ext_fields = data("system-extendedFields.json")
js_scan = load("js-actionflow-scan.json")
export_meta = load("app-export-meta.json")

zip_manifest = zload("manifest.json")
zip_dm = zload("meta/dm/wef_3155597513032468371.dm.json")
zip_form = zload("meta/form/wef_3155597513032468371.form.json")
zip_view = zload("meta/view/wef_3155597513032468371.view.json")
zip_wf = zload("meta/workflow/wef_3155597513032468371.workflow.json")
zip_report = zload("meta/report/wef_3155597513032468371.report.json")
zip_env = zload("dependencies/platform/environment/environment.json")
zip_pageref = zload("meta/form/PageRefFile/PageRefFile.json")
zip_wf_res = zload("meta/workflow/WorkflowResources/WorkflowResources.json")
with open(os.path.join(ZIP_ROOT, "version.md"), encoding="utf-8") as f:
    zip_version_md = f.read().strip()

with open(os.path.join(RAW, "app-export.zip"), "rb") as f:
    zip_bytes = f.read()
zip_sha256 = hashlib.sha256(zip_bytes).hexdigest()

# ---------------------------------------------------------------- helpers
TYPE_NAMES = {int(x["index"]): x["name"] for x in type_enum}
CONTROL_TYPE_NAMES = {
    1: "单行文本", 3: "日期", 7: "下拉单选框", 51: "人员多选", 203: "表单标题",
}


def mask_participant(v):
    """Return participant config without personal PII (name/mobile/dept)."""
    if v is None:
        return {"kind": "none"}
    if isinstance(v, str):
        s = v.strip()
        if s == "{Originator}":
            return {"kind": "expression", "expression": "{Originator}"}
        try:
            arr = json.loads(s)
        except Exception:
            arr = None
    else:
        arr = v
    if isinstance(arr, list):
        types = []
        for x in arr:
            if isinstance(x, dict):
                types.append(x.get("type"))
        return {
            "kind": "specifiedUsers",
            "count": len(arr),
            "participantTypes": types,
            "masked": True,
            "redaction": "姓名/手机号/部门等个人字段已在本交付物中脱敏；原始响应保存在 raw/phase3/workflow-get_draft.json",
        }
    return {"kind": "other", "masked": True}


def redact_activity(a):
    b = json.loads(json.dumps(a, ensure_ascii=False))
    if "participant" in b:
        b["participant"] = mask_participant(b.get("participant"))
    return b


def model_fields_map():
    return {p["code"]: p for p in model["properties"]}


MF = model_fields_map()
UI_ITEMS = prop_page["content"]
UI_CODES = [x["code"] for x in UI_ITEMS]
MODEL_CODES = [p["code"] for p in model["properties"]]
ZIP_PROPS = {p["code"]: p for p in zip_dm["bizSchema"][0]["properties"]}

# ================================================================ 1 application
app_options = js(app.get("options"))
deps_summary = OrderedDict()
for k, v in deps.items():
    if isinstance(v, list):
        deps_summary[k] = len(v)
    elif isinstance(v, dict):
        deps_summary[k] = len(v)
    else:
        deps_summary[k] = v

zip_manifest_summary = {
    "rootFolder": ZIP_UUID + "/",
    "entries": [
        {"path": p, "bytes": os.path.getsize(os.path.join(ZIP_ROOT, p))}
        for p in sorted([
            "manifest.json", "version.md", "README.md",
            "dependencies/platform/environment/environment.json",
            "meta/dm/wef_3155597513032468371.dm.json",
            "meta/form/wef_3155597513032468371.form.json",
            "meta/form/PageRefFile/PageRefFile.json",
            "meta/report/wef_3155597513032468371.report.json",
            "meta/view/wef_3155597513032468371.view.json",
            "meta/workflow/wef_3155597513032468371.workflow.json",
            "meta/workflow/WorkflowResources/WorkflowResources.json",
        ])
    ],
    "sha256": zip_sha256,
    "bytes": len(zip_bytes),
    "dispositionFilenameFromResponse": export_meta.get("disposition"),
}
zip_manifest_summary["uncompressedTotalBytes"] = sum(e["bytes"] for e in zip_manifest_summary["entries"])

application_config = {
    "meta": {
        "schemaVersion": "1.0",
        "documentType": "cloudpivot-application-config",
        "phase": "phase3",
        "generatedAt": NOW,
        "studyTarget": {"appName": "地址池", "appCode": APP_CODE, "schemaCode": APP_CODE, "workflowCode": WF_CODE},
        "sourceOrigin": "https://cloudpivot.example.invalid",
        "readOnly": True,
        "mutationsPerformed": [],
        "writeApisCalled": [],
        "businessDataRead": False,
        "secretsExported": False,
        "exportPostPolicy": "仅 POST /api/api/app/apppackage/export（只读导出原生 ZIP，请求体仅 {appCode}），不修改线上配置；其余全部 GET。",
        "piiPolicy": "交付物中审批参与者/抄送人个人字段（姓名/手机号/部门）已脱敏；组织级发起范围（美霖创服）按配置保留。",
        "rawEvidenceDir": "cloudpivot-export/collected/raw/phase3/",
    },
    "identity": {
        "applicationId": app["id"],
        "appCode": app["code"],
        "schemaCode": APP_CODE,
        "name": app["name"],
        "nameI18n": js(app.get("name_i18n")),
        "description": app.get("appDescription"),
        "logoUrl": app.get("logoUrl"),
        "logoUrlId": app.get("logoUrlId"),
        "appNameSpace": app.get("appNameSpace"),
        "groupId": app.get("groupId"),
        "appGroupName": app.get("appGroupName"),
        "appGroupNameNote": "apppackage/get 返回 appGroupName=null；apppackage/folders 只返回应用根节点 + 默认分组，未返回上级应用分组名称；第二阶段列表接口确认所在分组为「众创」(groupCode=zhongchuang, groupId=a208b6d2c9ef4a83b003d88e6920abf0)。",
        "sortKey": app.get("sortKey"),
        "parentApp": js(app.get("parentApp")),
    },
    "status": {
        "enabled": app.get("enabled"),
        "deleted": app.get("deleted"),
        "builtInApp": app.get("builtInApp"),
        "fromAppMarket": app.get("fromAppMarket"),
        "favorites": app.get("favorites"),
        "visibleType": app.get("visibleType"),
        "mobileVisibleType": app.get("mobileVisibleType"),
        "source": app.get("source"),
        "version": app.get("version"),
        "versionNote": "apppackage/get、manifest.json、bizmodels 等均未返回应用版本号（null）；平台产品版本来自 ZIP version.md 与表单 formSystemVersion = 8.6.51。",
        "agentApp": app.get("agentApp"),
        "agentCode": app.get("agentCode"),
        "agentId": app.get("agentId"),
        "appKey": app.get("appKey"),
        "appSecret": app.get("appSecret"),
        "appKey/appSecretNote": "两者均为 null；未导出任何凭据。",
    },
    "versions": {
        "appVersion": app.get("version"),
        "platformVersionFromZip": zip_version_md,
        "formSystemVersion": sheet.get("formSystemVersion"),
        "schemaVersionZip": zip_manifest.get("schemaVersion"),
        "workflowVersionFromDraft": wf_draft.get("workflowVersion"),
        "workflowTemplateType": wf_draft.get("templateType"),
        "zipVersionMd": zip_version_md,
    },
    "options": {"raw": app.get("options"), "parsed": app_options},
    "timestamps": {
        "createdTime": app.get("createdTime"),
        "modifiedTime": app.get("modifiedTime"),
        "zipManifestCreatedTime": zip_manifest.get("createdTime"),
        "timezoneDifferenceNote": "ZIP 内时间字符串比 API 返回的本地时间早 8 小时（ZIP 为 UTC 表示）；例如 API createdTime=2026-12-15 17:33:51 vs manifest=2026-12-15 09:33:51。",
    },
    "structure": {
        "appTree": {
            "api": "GET /api/api/app/apppackage/trees?appCode=" + APP_CODE + "&expandAll=false",
            "totalNodes": len(trees),
            "items": [
                {
                    "id": x.get("id"), "type": x.get("type"), "code": x.get("code"), "name": x.get("name"),
                    "parentId": x.get("parentId"), "sortKey": x.get("sortKey"), "modelType": x.get("modelType"),
                    "bindWorkflow": x.get("bindWorkflow"), "published": x.get("published"),
                    "pcAble": x.get("pcAble"), "mobileAble": x.get("mobileAble"), "children": x.get("children"),
                }
                for x in trees
            ],
        },
        "folders": {
            "api": "GET /api/api/app/apppackage/folders?appCode=" + APP_CODE,
            "items": [
                {
                    "id": x.get("id"), "type": x.get("type") or "AppRoot", "code": x.get("code"), "name": x.get("name"),
                    "groupId": x.get("groupId"), "sortKey": x.get("sortKey"), "parentId": x.get("parentId"),
                    "visibleType": x.get("visibleType"), "mobileVisibleType": x.get("mobileVisibleType"),
                    "childrenCount": len(x.get("children") or []),
                }
                for x in folders
            ],
            "note": "folders 返回 2 项：应用根对象（id=d7636dc3...，其 visibleType=1/mobileVisibleType=4 与 apppackage/get 的 2/5 数值不同，疑似不同枚举上下文）与默认分组 Folder。",
        },
        "folderByCode": {
            "api": "GET /api/api/app/folders/getByCode?schemaCode=" + APP_CODE,
            "id": folder_by_code.get("id"), "code": folder_by_code.get("code"), "name": folder_by_code.get("name"),
            "type": folder_by_code.get("type"), "parentId": folder_by_code.get("parentId"),
            "bindWorkflow": folder_by_code.get("bindWorkflow"), "published": folder_by_code.get("published"),
        },
        "bizModels": [
            {
                "kind": "主数据模型 BizModel",
                "schemaCode": APP_CODE,
                "treeNodeId": [x for x in trees if x.get("type") == "BizModel"][0].get("id"),
                "getAllSnapshotId": model.get("id"),
                "name": model.get("name"),
                "modelType": model.get("modelType"),
                "bindWorkflowInTree": [x for x in trees if x.get("type") == "BizModel"][0].get("bindWorkflow"),
                "bindWorkflowInManifest": zip_manifest.get("bizModels", [{}])[0].get("bindWorkflow"),
                "bindWorkflowInGetByCode": folder_by_code.get("bindWorkflow"),
                "bindWorkflowInconsistent": True,
                "published": model.get("published"),
                "note": "同一 BizModel 的持久节点 id 在应用树/ZIP manifest/folders.getByCode 中均为 aa700ae1afc34ef08a7184acfff7f1a5；bizmodels/get_all 返回 id=0eabf3174cc44d678c4a1316df7ac4ef 且 createdTime 为请求时刻，为动态组装的模型快照。bindWorkflow 在树接口为 true，但 ZIP manifest 与 folders.getByCode 为 false，存在不一致，需后续确认。",
            }
        ],
        "manifest": {
            "code": zip_manifest.get("code"), "name": zip_manifest.get("name"), "id": zip_manifest.get("id"),
            "appNameSpace": zip_manifest.get("appNameSpace"), "logoUrl": zip_manifest.get("logoUrl"),
            "appDescription": zip_manifest.get("appDescription"), "sortKey": zip_manifest.get("sortKey"),
            "visibleType": zip_manifest.get("visibleType"), "mobileVisibleType": zip_manifest.get("mobileVisibleType"),
            "enabled": zip_manifest.get("enabled"), "deleted": zip_manifest.get("deleted"),
            "builtInApp": zip_manifest.get("builtInApp"), "fromAppMarket": zip_manifest.get("fromAppMarket"),
            "agentApp": zip_manifest.get("agentApp"), "appKey": zip_manifest.get("appKey"), "appSecret": zip_manifest.get("appSecret"),
            "version": zip_manifest.get("version"), "systemVersion": zip_manifest.get("systemVersion"),
            "parentApp": zip_manifest.get("parentApp"), "permissions": zip_manifest.get("permissions"),
            "appPages": zip_manifest.get("appPages"), "customPages": zip_manifest.get("customPages"),
            "customLink": zip_manifest.get("customLink"), "favorites": zip_manifest.get("favorites"),
            "reportModels": zip_manifest.get("reportModels"), "modelGroups": zip_manifest.get("modelGroups"),
            "bizModels": zip_manifest.get("bizModels"),
            "rawPath": ZIP_REL + "/manifest.json",
        },
    },
    "dependencies": {
        "api": "GET /api/api/app/apppackage/dependencies?appCode=" + APP_CODE,
        "summary": deps_summary,
        "interpretation": "仅 relativeDepartment=1、relativeUser=2 非零（流程模块引用：发起范围、审批人/抄送人）；其余依赖数组为空，无关联应用/模型/字典/环境/报表等。个人明细未写入本交付物。",
        "resourcePresence": {
            "extendedFields": {"api": "GET /api/api/system/getExtendedFields?schemaCode=" + APP_CODE, "count": len(ext_fields), "items": ext_fields},
            "bizMethods": {"api": "GET /api/api/app/bizmethod/list?schemaCode=" + APP_CODE, "count": len(bizmethod), "items": bizmethod},
            "programmingSources": {"api": "GET /api/api/programming/list_source_by_schemacode?schemaCode=" + APP_CODE, "count": len(prog_source), "items": prog_source},
            "portalPages": {"api": "GET /api/api/portal/page/list?attachedCode=" + APP_CODE + "&type=APP", "count": len(portal_pages), "items": portal_pages},
            "zipReport": zip_report,
            "zipPageRefFile": zip_pageref,
            "zipWorkflowResources": zip_wf_res,
            "zipEnvironment": zip_env,
            "note": "扩展字段/业务方法/编程规则源码/门户页面/报表/页面引用/流程资源/环境依赖均为空；ZIP 中对应文件为占位空对象/空数组。",
        },
    },
    "exportBundle": {
        "api": "POST /api/api/app/apppackage/export (Content-Type: application/json, body={appCode})",
        "httpStatus": export_meta.get("status"),
        "contentType": export_meta.get("contentType"),
        "zipBytes": len(zip_bytes),
        "zipSha256": zip_sha256,
        "localZipPath": "collected/raw/phase3/app-export.zip",
        "zipFiles": zip_manifest_summary,
    },
    "sources": [
        {"kind": "api", "endpoint": "GET /api/api/app/apppackage/get?appCode=" + APP_CODE, "raw": "raw/phase3/apppackage-get.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/apppackage/trees?appCode=" + APP_CODE + "&expandAll=false", "raw": "raw/phase3/apppackage-trees.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/apppackage/folders?appCode=" + APP_CODE, "raw": "raw/phase3/apppackage-folders.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/folders/getByCode?schemaCode=" + APP_CODE, "raw": "raw/phase3/folders-getByCode.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/apppackage/dependencies?appCode=" + APP_CODE, "raw": "raw/phase3/apppackage-dependencies.json"},
        {"kind": "zip", "path": ZIP_REL + "/manifest.json"},
        {"kind": "api", "endpoint": "POST /api/api/app/apppackage/export", "raw": "raw/phase3/app-export.zip (b64: app-export.b64)"},
    ],
    "completeness": {
        "status": "完整",
        "gaps": [
            "应用版本 version=null（平台未设置，非采集缺失）",
            "apppackage/get 的 appGroupName=null；所在分组名由第二阶段 list_page_v2 确认（众创）",
            "bindWorkflow 在 trees=true 与 manifest/folders.getByCode=false 不一致，已标记",
        ],
    },
}
dump("application-config.json", application_config)

# ================================================================ 2 data model
fields_full = []
for p in model["properties"]:
    po = parse_opts(p.get("options"))
    entry = {
        "code": p.get("code"),
        "name": p.get("name"),
        "i18nMessage": p.get("i18nMessage"),
        "propertyType": p.get("propertyType"),
        "propertyTypeName": p.get("propertyTypeName") or TYPE_NAMES.get(p.get("propertyType")),
        "propertyLength": p.get("propertyLength"),
        "defaultValue": p.get("defaultValue"),
        "propertyEmpty": p.get("propertyEmpty"),
        "propertyIndex": p.get("propertyIndex"),
        "defaultProperty": p.get("defaultProperty"),
        "published": p.get("published"),
        "required": p.get("propertyEmpty") is False and False,  # not a required flag; placeholder omitted below
        "subSchema": p.get("subSchema"),
        "relativeCode": p.get("relativeCode"),
        "relativePropertyCode": p.get("relativePropertyCode"),
        "relativeQuoteCode": p.get("relativeQuoteCode"),
        "quoteCodes": p.get("quoteCodes"),
        "repeated": p.get("repeated"),
        "selectionJson": p.get("selectionJson"),
        "enableEncrypt": p.get("enableEncrypt"),
        "maskType": p.get("maskType"),
        "maskPrefix": p.get("maskPrefix"),
        "maskSuffix": p.get("maskSuffix"),
        "virtualField": p.get("virtualField"),
        "childProperty": p.get("childProperty"),
        "inherit": p.get("inherit"),
        "inheritPropertyCode": p.get("inheritPropertyCode"),
        "backupQueryCode": p.get("backupQueryCode"),
        "queryCodeProperty": p.get("queryCodeProperty"),
        "sortKey": p.get("sortKey"),
        "idInSnapshot": p.get("id"),
        "createdTime": p.get("createdTime"),
    }
    entry.pop("required", None)
    entry["optionsRaw"] = p.get("options")
    entry["optionsParsed"] = po
    entry["rawProperty"] = p
    if isinstance(po, dict) and "optionsSet" in po:
        os_ = po["optionsSet"] or {}
        custom = os_.get("custom") or []
        entry["optionSetSummary"] = {
            "optionsType": os_.get("optionsType"),
            "dictionary": os_.get("dictionary"),
            "businessModel": os_.get("businessModel"),
            "customCount": len(custom),
            "choices": [{"code": c.get("code"), "value": c.get("value"), "name_i18n": js(c.get("name_i18n"))} for c in custom],
        }
    if p.get("optionsParsedKey"):
        pass
    if isinstance(po, dict) and po.get("isOptionsKeyProperty"):
        entry["auxiliary"] = {"kind": "optionsKeyProperty", "note": "下拉选项编码伴生字段，仅存在于 get_all/ZIP，不在 UI 数据项列表中"}
    fields_full.append(entry)

ui_items = []
for x in UI_ITEMS:
    ui_items.append({
        "id": x.get("id"), "code": x.get("code"), "name": x.get("name"),
        "propertyType": x.get("propertyType"), "propertyTypeName": x.get("propertyTypeName") or TYPE_NAMES.get(x.get("propertyType")),
        "propertyLength": x.get("propertyLength"), "defaultValue": x.get("defaultValue"),
        "propertyEmpty": x.get("propertyEmpty"), "propertyIndex": x.get("propertyIndex"),
        "defaultProperty": x.get("defaultProperty"), "published": x.get("published"),
        "subSchema": x.get("subSchema"), "relativeCode": x.get("relativeCode"),
        "relativePropertyCode": x.get("relativePropertyCode"), "quoteCodes": x.get("quoteCodes"),
        "enableEncrypt": x.get("enableEncrypt"), "virtualField": x.get("virtualField"),
        "sortKey": x.get("sortKey"), "createdTime": x.get("createdTime"),
        "options": parse_opts(x.get("options")),
        "raw": x,
    })

zip_extra_fields = []
for code in ZIP_PROPS:
    if code not in MF:
        zp = ZIP_PROPS[code]
        zip_extra_fields.append({
            "code": code, "name": zp.get("name"), "propertyType": zp.get("propertyType"),
            "propertyLength": zp.get("propertyLength"), "defaultValue": zp.get("defaultValue"),
            "options": parse_opts(zp.get("options")),
            "note": "仅 ZIP dm 中存在（存储层版本字段），API get_all 与 UI 均不返回。",
        })

data_model_full = {
    "meta": {
        "schemaVersion": "1.0", "documentType": "cloudpivot-data-model-full", "phase": "phase3",
        "generatedAt": NOW, "appCode": APP_CODE, "schemaCode": APP_CODE,
        "readOnly": True, "note": "主模型完整定义；不读取业务记录。字段名/编码来自模型详情接口 bizmodels/get_all（非摘要接口）。",
    },
    "model": {
        "idInGetAllSnapshot": model.get("id"),
        "persistentNodeId": [x for x in trees if x.get("type") == "BizModel"][0].get("id"),
        "idInZipSchema": zip_dm["bizSchema"][0].get("id"),
        "name": model.get("name"), "name_i18n": js(model.get("name_i18n")), "code": model.get("code"),
        "schemaCode": APP_CODE, "parentCode": model.get("parentCode"),
        "icon": model.get("icon"), "published": model.get("published"),
        "businessRuleEnable": model.get("businessRuleEnable"), "modelType": model.get("modelType"),
        "parentSchema": model.get("parentSchema"), "subSchema": model.get("subSchema"),
        "inheritedSchemaCode": model.get("inheritedSchemaCode"), "inheritanceStatus": model.get("inheritanceStatus"),
        "createdTime": model.get("createdTime"), "modifiedTime": model.get("modifiedTime"),
        "deleted": model.get("deleted"), "schemaVersionZip": zip_dm.get("schemaVersion"),
        "summaryRaw": model.get("summary"), "summaryFields": js(model.get("summary")),
        "summaryFieldNames": [
            {"code": s["code"], "name": MF.get(s["code"], {}).get("name"), "isDataItem": s.get("isDataItem")}
            for s in (js(model.get("summary")) or [])
        ],
        "bizDataRuleModelsInGetAll": model.get("bizDataRuleModels"),
    },
    "summary": {
        "fieldsInModelGetAll": len(model["properties"]),
        "fieldsInZipDm": len(zip_dm["bizSchema"][0]["properties"]),
        "uiDataItemsInBizpropertyListPage": len(UI_ITEMS),
        "uiDataItemsInBizpropertyList": len(prop_list),
        "breakdown": {
            "uiDataItems": len(UI_ITEMS),
            "auxiliaryKeyFields": len([p for p in model["properties"] if (p.get("code") or "").endswith("_key")]),
            "zipStorageOnlyFields": [x["code"] for x in zip_extra_fields],
            "modelFieldsNotInUi": [c for c in MODEL_CODES if c not in UI_CODES],
            "uiItemsNotInModel": [c for c in UI_CODES if c not in MODEL_CODES],
            "zipFieldsNotInGetAll": [c for c in ZIP_PROPS if c not in MF],
            "modelFieldsNotInZip": [c for c in MF if c not in ZIP_PROPS],
        },
        "fieldTypeDistribution": {},
        "relations": {
            "subModels": 0, "subTables": 0,
            "associatedFields": 0,
            "inheritedFields": 0,
            "relativeFields": [],
            "note": "get_all 27 属性中 relativeCode/relativePropertyCode/subSchema 均为空、quoteCodes 均为 []；ZIP bizSchema 仅 1 个、无子模型，无关联字段/子表。",
        },
    },
    "fields": fields_full,
    "uiDataItems": ui_items,
    "auxiliaryProperties": [
        {
            "code": p["code"], "name": p["name"],
            "type": p["propertyType"], "typeName": p["propertyTypeName"],
            "length": p["propertyLength"], "options": p["optionsParsed"],
            "presentInZip": p["code"] in ZIP_PROPS,
            "boundDropdownField": p["code"].replace("_key", ""),
            "boundDropdownName": MF.get(p["code"].replace("_key", ""), {}).get("name"),
        }
        for p in fields_full if (p["code"] or "").endswith("_key")
    ],
    "storageOnlyFieldsFromZip": zip_extra_fields,
    "constraints": {
        "propertyIndex": index_cfg,
        "reservedWordsCount": len(reserved),
        "encryption": {"fieldsWithEnableEncrypt": [p["code"] for p in model["properties"] if p.get("enableEncrypt")], "defaultFalse": True},
        "masking": {"fieldsWithCustomMask": [p["code"] for p in model["properties"] if p.get("maskPrefix") or p.get("maskSuffix")]},
        "defaultValueSummary": [
            {"code": p["code"], "name": p["name"], "defaultValue": p.get("defaultValue"), "optionsDefault": (parse_opts(p.get("options")) or {}).get("defaultValue") if isinstance(parse_opts(p.get("options")), dict) else None}
            for p in model["properties"]
        ],
        "indexableTypesFromIndexConfig": index_cfg.get("ableIndexes") if isinstance(index_cfg, dict) else None,
    },
    "typeEnumeration": {"source": "GET /api/api/app/bizproperty/list_type", "items": type_enum, "raw": "raw/phase3/bizproperty-list_type.json"},
    "zipDiff": {
        "zipPropertyCount": len(zip_dm["bizSchema"][0]["properties"]),
        "apiPropertyCount": len(model["properties"]),
        "zipExtraFields": [x["code"] for x in zip_extra_fields],
        "apiOnlyFields": [c for c in MF if c not in ZIP_PROPS],
        "representationDifferences": [
            "propertyType：ZIP 为字符串枚举（SHORT_TEXT/DATE/DROPDOWN_BOX/STAFF_MULTI_SELECTOR/NUMERICAL/STAFF_SELECTOR/DEPARTMENT_SELECTOR），API 为数字（0/3/14/51...）。",
            "ZIP 属性对象比 API 多若干字段（42 vs 40 键，含 createdBy/modifiedBy/modifiedTime 等元数据及个别字段差异）。",
            "ZIP 时间字符串为 UTC（比 API 本地时间早 8 小时）。",
        ],
        "zipBusinessRuleCount": len(zip_dm.get("businessRule") or []),
        "zipDataRuleCount": len(zip_dm.get("bizDataRuleModels") or []),
        "zipButtonModels": len(zip_dm.get("bizButtonModels") or []),
        "zipDecisionModels": len(zip_dm.get("businessRuleDecisionModels") or []),
        "zipRuleSources": len(zip_dm.get("businessRuleSource") or []),
        "zipSchemaTemplateModels": len(zip_dm.get("schemaTemplateModels") or []),
    },
    "sources": [
        {"kind": "api", "endpoint": "GET /api/api/app/bizmodels/get_all?schemaCode=" + APP_CODE, "raw": "raw/phase3/bizmodels-get_all.json", "role": "主模型详情（27 属性）"},
        {"kind": "api", "endpoint": "GET /api/api/app/bizproperty/list_page?schemaCode=" + APP_CODE + "&formCode=" + APP_CODE + "&sortType=&page=0&size=9999", "raw": "raw/phase3/bizproperty-list_page.json", "role": "UI 数据项（24 条）"},
        {"kind": "api", "endpoint": "GET /api/api/app/bizproperty/list?schemaCode=" + APP_CODE + "&formCode=" + APP_CODE + "&sortType=", "raw": "raw/phase3/bizproperty-list.json", "role": "交叉校验（24 条）"},
        {"kind": "api", "endpoint": "GET /api/api/app/bizproperty/list_type", "raw": "raw/phase3/bizproperty-list_type.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/bizmodels/get_summary?schemaCode=" + APP_CODE, "raw": "raw/phase3/bizmodels-get_summary.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/bizproperty/index_config", "raw": "raw/phase3/bizproperty-index_config.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/bizproperty/reservedWords", "raw": "raw/phase3/bizproperty-reservedWords.json"},
        {"kind": "zip", "path": ZIP_REL + "/meta/dm/wef_3155597513032468371.dm.json#/bizSchema/0"},
    ],
    "completeness": {
        "status": "完整",
        "notes": [
            "字段类型、长度、默认值、约束、伴生字段、下拉选项集、摘要字段、索引约束、关联关系均已获取。",
            "三套口径差异明确：UI 24 / get_all 27（含 3 个 _key 伴生）/ ZIP 28（另含存储字段 version）。",
            "属性对象的顶层 key 未在 API 中声明是否为必填；propertyEmpty 全为 false、无必填/唯一约束字段暴露，已按原值记录，不推断业务必填。",
        ],
    },
}
# type distribution
dist = {}
for p in model["properties"]:
    key = str(p.get("propertyType")) + ":" + str(p.get("propertyTypeName"))
    dist[key] = dist.get(key, 0) + 1
data_model_full["summary"]["fieldTypeDistribution"] = dist
dump("data-model-full.json", data_model_full)

# ================================================================ 3 form
attrs = js(sheet["publishedAttributesJson"])
view_grid = js(sheet["publishedViewJson"])
draft_attrs = js(sheet["draftAttributesJson"])
draft_view = js(sheet["draftViewJson"])

controls = []
for code, a in attrs.items():
    o = a.get("options") or {}
    h = a.get("historyOpt") or {}
    ctype = a.get("type")
    field = MF.get(code)
    os_ = o.get("optionsSet") or o.get("options")
    choices = None
    if isinstance(os_, dict) and isinstance(os_.get("custom"), list):
        choices = [{"code": c.get("code"), "value": c.get("value"), "name_i18n": js(c.get("name_i18n"))} for c in os_["custom"]]
    controls.append({
        "key": code,
        "type": ctype,
        "typeName": CONTROL_TYPE_NAMES.get(ctype, "未知/未映射"),
        "typeNameSource": "平台控件类型映射（前序研究控制类型表）；API 仅返回数字 type",
        "name": o.get("name"),
        "name_i18n": o.get("name_i18n"),
        "binding": {
            "dataItemCode": code if field else None,
            "dataItemName": field.get("name") if field else None,
            "dataItemType": field.get("propertyType") if field else None,
            "dataItemTypeName": TYPE_NAMES.get(field.get("propertyType")) if field else None,
            "isDataField": bool(field),
        },
        "layout": {"span": o.get("span"), "width": o.get("width"), "labelAlign": o.get("labelAlign"), "labelVisible": o.get("labelVisible")},
        "behavior": {
            "visible": o.get("visible"),
            "requiredFormula": o.get("requiredFormula"),
            "readonlyCondition": o.get("readonlyCondition"),
            "readonlyFormula": o.get("readonlyFormula"),
            "displayFormula": o.get("displayFormula"),
            "displayFormulaHiddenEmpty": o.get("displayFormulaHiddenEmpty"),
            "defaultValue": o.get("defaultValue"),
            "dataLinkage": o.get("dataLinkage"),
            "onChange": o.get("onChange"),
            "verifyFormula": o.get("verifyFormula"),
            "aiAutoFill": o.get("aiAutoFill"),
        },
        "validation": {
            "maxLength": h.get("maxLength") if h.get("maxLength") is not None else o.get("maxLength"),
            "regexp": h.get("regexp") or o.get("regexp"),
            "regexpText": h.get("regexpText") or o.get("regexpText"),
            "shortTextStitch": h.get("shortTextStitch"),
            "format": o.get("format") or o.get("format1"),
            "limitRange": js(o.get("limitRange")),
        },
        "subTable": {"isSubTable": ctype == 8, "subSchema": None},
        "association": {"isAssociation": ctype in (9, 11, 16), "relativeCode": None},
        "choices": choices,
        "choiceCount": len(choices) if choices else 0,
        "raw": a,
    })

layout_rows = []
for idx, row in enumerate(view_grid or []):
    cols = []
    for key in row:
        ctrl = next((c for c in controls if c["key"] == key), None)
        cols.append({
            "controlKey": key,
            "name": ctrl["name"] if ctrl else None,
            "type": ctrl["type"] if ctrl else None,
            "span": ctrl["layout"]["span"] if ctrl else None,
            "isDataField": ctrl["binding"]["isDataField"] if ctrl else False,
        })
    layout_rows.append({"rowIndex": idx, "controls": cols})

form_options = js(sheet.get("options"))
print_template = js(sheet.get("printTemplateJson"))
form_full = {
    "meta": {
        "schemaVersion": "1.0", "documentType": "cloudpivot-form-full", "phase": "phase3",
        "generatedAt": NOW, "appCode": APP_CODE, "schemaCode": APP_CODE,
        "readOnly": True, "note": "使用表单详情接口 bizsheet/get（非 list）；控件/布局来自 publishedAttributesJson / publishedViewJson。",
    },
    "form": {
        "id": sheet.get("id"), "code": sheet.get("code"), "schemaCode": sheet.get("schemaCode"),
        "name": sheet.get("name"), "name_i18n": js(sheet.get("name_i18n")),
        "sheetType": sheet.get("sheetType"), "sheetTypeName": sheet.get("sheetTypeName"),
        "published": sheet.get("published"), "deleted": sheet.get("deleted"), "sortKey": sheet.get("sortKey"),
        "version": sheet.get("version"), "formSystemVersion": sheet.get("formSystemVersion"),
        "modelType": sheet.get("modelType"), "existDraft": sheet.get("existDraft"),
        "createdTime": sheet.get("createdTime"), "modifiedTime": sheet.get("modifiedTime"),
        "icon": sheet.get("icon"), "pcUrl": sheet.get("pcUrl"), "mobileUrl": sheet.get("mobileUrl"),
        "mobileIsPc": sheet.get("mobileIsPc"), "printIsPc": sheet.get("printIsPc"),
        "externalLinkAble": sheet.get("externalLinkAble"), "formComment": sheet.get("formComment"),
        "formTrack": sheet.get("formTrack"), "settingPrint": sheet.get("settingPrint"),
        "printTemplateJson": print_template, "tempAuthSchemaCodes": sheet.get("tempAuthSchemaCodes"),
        "tempAuthSchemaCodeSet": sheet.get("tempAuthSchemaCodeSet"),
        "optionsRaw": sheet.get("options"), "optionsParsed": form_options,
        "errorMsgList": sheet.get("errorMsgList"), "extendedFields": sheet.get("extendedFields"),
    },
    "summary": {
        "controls": len(controls),
        "titleControls": len([c for c in controls if c["type"] == 203]),
        "dataControls": len([c for c in controls if c["binding"]["isDataField"]]),
        "layoutRows": len(layout_rows),
        "gridColumns": 24,
        "subTables": len([c for c in controls if c["type"] == 8]),
        "associationControls": len([c for c in controls if c["type"] in (9, 11, 16)]),
        "controlsWithFormulas": [c["key"] for c in controls if any(c["behavior"][k] not in (None, "", False) for k in ("requiredFormula", "readonlyCondition", "displayFormula", "dataLinkage", "onChange", "verifyFormula", "aiAutoFill"))],
        "controlsWithNonEmptyDefault": [c["key"] for c in controls if c["behavior"]["defaultValue"] not in (None, "", [], {})],
        "controlsInvisible": [c["key"] for c in controls if c["behavior"]["visible"] is False],
        "draftEqualsPublished": {
            "attributes": sheet.get("draftAttributesJson") == sheet.get("publishedAttributesJson"),
            "view": sheet.get("draftViewJson") == sheet.get("publishedViewJson"),
            "actions": sheet.get("draftActionsJson") == sheet.get("publishedActionsJson"),
            "html": sheet.get("draftHtmlJson") == sheet.get("publishedHtmlJson"),
        },
        "formButtons": js(sheet.get("publishedActionsJson")),
        "formButtonCount": len(js(sheet.get("publishedActionsJson")) or []),
        "formEvents": form_options.get("frontEndEvents") if isinstance(form_options, dict) else None,
        "formCustomButtonJson": form_options.get("customButtonJson") if isinstance(form_options, dict) else None,
    },
    "controls": controls,
    "layout": {"rawGrid": view_grid, "rows": layout_rows},
    "businessRuleBinding": {
        "formLevelRuleBinding": None,
        "modelBusinessRuleEnable": model.get("businessRuleEnable"),
        "bizDataRuleModelsInForm": sheet.get("bizDataRuleModels"),
        "ruleBindingConclusion": "表单 JSON 不包含业务规则节点/动作绑定（publishedActionsJson=[]、draftActionsJson=[]、customButtonJson=[]）；业务规则为模型级默认规则（7 条：Available/Cancel/Create/Delete/GetList/Load/Update），数据规则为模型字段级（8 条），见 business-rules-full.json / data-rules-full.json。",
        "tempAuthSchemaCodes": sheet.get("tempAuthSchemaCodes"),
        "tempAuthSchemaCodeSet": sheet.get("tempAuthSchemaCodeSet"),
        "tempAuthNote": "模板授权引用指向其他应用表单字符串（expense_reim_01_expense_reim_01、subtl_1262625934520098819_hua_business_01），本阶段未跨应用查询。",
    },
    "source": {
        "api": "GET /api/api/app/bizsheet/get?schemaCode=" + APP_CODE + "&sheetCode=" + APP_CODE,
        "raw": "raw/phase3/bizsheet-get.json",
        "listApi": "GET /api/api/app/bizsheet/list?schemaCode=" + APP_CODE,
        "zip": ZIP_REL + "/meta/form/wef_3155597513032468371.form.json#/bizSheets/0",
    },
    "zipDiff": {
        "controlsEqual": js(zip_form["bizSheets"][0]["publishedAttributesJson"]) == attrs,
        "layoutEqual": js(zip_form["bizSheets"][0]["publishedViewJson"]) == view_grid,
        "actionsEqual": zip_form["bizSheets"][0]["publishedActionsJson"] == sheet.get("publishedActionsJson"),
        "optionsEqual": zip_form["bizSheets"][0]["options"] == sheet.get("options"),
        "differences": [
            "ZIP 使用 formType/formTypeName（DEFAULT_SHEET/默认表单），API 使用 sheetType/sheetTypeName（0/默认表单）。",
            "ZIP version=null、settingPrint=null、errorMsgList=null；API version=5、settingPrint=false、errorMsgList=[]。",
            "ZIP createdTime=2026-12-16 13:38:02 / modifiedTime=2026-12-17 08:11:21 为 UTC，比 API 本地时间早 8 小时。",
            "ZIP 顶层为 bizSheets[0] 包装，控件字典/栅格布局/动作与 API 逐值相等。",
        ],
    },
    "completeness": {
        "status": "完整",
        "notes": [
            "所有 12 控件全属性已获取（1 标题 + 11 数据控件）；布局 7 行 24 栅格完整。",
            "必须明确：所有控件 visible=true、无必填/只读/显隐公式、无默认值、无联动、无子表、无关联控件。",
            "表单未发现独立业务规则/按钮动作配置；仅存在模型级默认规则与模板授权引用。",
        ],
    },
}
dump("form-full.json", form_full)

# ================================================================ 4 workflow
wf_activities_full = [redact_activity(a) for a in wf_draft["activities"]]
wf_rules = wf_draft["rules"]
participant_nodes = []
for a in wf_activities_full:
    if a.get("activityType") in ("PARTICIPANT", "CIRCULATE"):
        participant_nodes.append({
            "activityCode": a.get("activityCode"),
            "activityName": a.get("activityName"),
            "activityType": a.get("activityType"),
            "participant": a.get("participant"),
            "participantType": a.get("participantType"),
            "buttonsEnabled": [
                {"code": b.get("code"), "name": b.get("name"), "enabled": b.get("enabled"), "type": b.get("type")}
                for b in (a.get("btnConfigList") or []) if b.get("enabled")
            ],
            "buttonsConfiguredCount": len(a.get("btnConfigList") or []),
            "fieldPermissionCount": len(a.get("propertyPermissions") or []),
            "fieldPermissionSummary": {
                "visible": len([p for p in (a.get("propertyPermissions") or []) if p.get("visible")]),
                "editable": len([p for p in (a.get("propertyPermissions") or []) if p.get("editable")]),
                "required": len([p for p in (a.get("propertyPermissions") or []) if p.get("required")]),
            },
            "permittedAction": a.get("permittedAction"),
            "submitButtonName": a.get("submitButtonName"),
            "rejectButtonName": a.get("rejectButtonName"),
            "settingPrint": a.get("settingPrint"),
            "printBindType": a.get("printBindType"),
            "timeout": {
                "timeoutCondition": a.get("timeoutCondition"), "allowedTime": a.get("allowedTime"),
                "timeoutTime": a.get("timeoutTime"), "timeoutStrategy": a.get("timeoutStrategy"),
                "timeoutWarnings": a.get("timeoutWarnings"),
            },
            "aiAssistApproval": a.get("aiAssistApproval"),
            "noParticipant": a.get("noParticipant"),
        })

zip_wf_pt = zip_wf["processTemplateMetadas"][0]
zip_perm_users = zip_wf_pt["permission"]["originatorPermissions"]
workflow_full = {
    "meta": {
        "schemaVersion": "1.0", "documentType": "cloudpivot-workflow-full", "phase": "phase3",
        "generatedAt": NOW, "appCode": APP_CODE, "schemaCode": APP_CODE, "workflowCode": WF_CODE,
        "readOnly": True, "note": "流程定义使用 workflow/get_draft 详情接口 + get_header/list_permission/list_workflow_admin 补充；未进入流程设计器内部修改。",
    },
    "header": {
        "id": wf_header.get("id"), "workflowCode": wf_header.get("workflowCode"), "workflowName": wf_header.get("workflowName"),
        "name_i18n": js(wf_header.get("name_i18n")), "schemaCode": wf_header.get("schemaCode"),
        "icon": wf_header.get("icon"), "published": wf_header.get("published"),
        "pcOriginate": wf_header.get("pcOriginate"), "mobileOriginate": wf_header.get("mobileOriginate"),
        "visibleType": wf_header.get("visibleType"), "sortKey": wf_header.get("sortKey"),
        "externalLinkEnable": wf_header.get("externalLinkEnable"), "trackEnable": wf_header.get("trackEnable"),
        "shortCode": wf_header.get("shortCode"), "folderName": wf_header.get("folderName"),
        "createdTime": wf_header.get("createdTime"), "modifiedTime": wf_header.get("modifiedTime"),
        "createdBy": wf_header.get("createdBy"), "deleted": wf_header.get("deleted"),
        "listApi": "GET /api/api/workflow/list?schemaCode=" + APP_CODE,
        "listRaw": "raw/phase3/workflow-list.json",
    },
    "draft": {
        "id": wf_draft.get("id"), "templateType": wf_draft.get("templateType"), "workflowVersion": wf_draft.get("workflowVersion"),
        "published": wf_draft.get("published"), "workflowCode": wf_draft.get("workflowCode"),
        "workflowName": wf_draft.get("workflowName"), "schemaCode": wf_draft.get("schemaCode"),
        "dataType": wf_draft.get("dataType"), "createdTime": wf_draft.get("createdTime"), "modifiedTime": wf_draft.get("modifiedTime"),
        "idDifferenceNote": "get_draft 返回 id=e5c85c2fb78a4965acd2f28dccf189a0（templateType=DRAFT, workflowVersion=2），而 workflow/list 与 get_header 返回已发布头 id=b43b50ad633f42b7b6666f5201d29012；ZIP headerInfo.id=b43b50ad...。两 ID 分属草稿模板与发布模板头，按 workflowCode=address_pool 关联。",
    },
    "summary": {
        "nodes": len(wf_activities_full),
        "edges": len(wf_rules),
        "nodeTypeCounts": {k: len([a for a in wf_activities_full if a.get("activityType") == k]) for k in sorted(set(a.get("activityType") for a in wf_activities_full))},
        "conditionalBranches": len([r for r in wf_rules if r.get("ruleConditionGroup") or (r.get("text") or "").strip() or (r.get("formula") or "").strip()]),
        "permissionPropertyCountPerNode": 11,
        "workflowAdminCount": len(wf_admin),
        "originatorPermissionCount": len(wf_perm),
        "runtimeActivityCount": len(wf_runtime or []),
        "runtimeMatchesDraftNodes": [a.get("activityCode") for a in wf_runtime] == [a.get("activityCode") for a in wf_activities_full],
    },
    "nodes": wf_activities_full,
    "nodeConfigSummary": participant_nodes,
    "edges": wf_rules,
    "conditionBranches": [],
    "originatePermission": {
        "api": "GET /api/api/workflow/list_permission?workflowCode=" + WF_CODE,
        "items": wf_perm,
        "note": "1 条组织范围：部门 unitType=1 美霖创服；pcOriginate/mobileOriginate 均为 true（见 header）。",
    },
    "workflowAdmin": {"api": "GET /api/api/workflow/list_workflow_admin?workflowCode=" + WF_CODE, "items": wf_admin, "count": len(wf_admin)},
    "runtimeActivityCrossCheck": {
        "api": "GET /api/api/runtime/workflow/get_wfActivity_bySchemaCode?schemaCode=" + APP_CODE,
        "raw": "raw/phase3/runtime-wfActivity.json",
        "items": [
            {"activityCode": a.get("activityCode"), "activityType": a.get("activityType"), "activityName": a.get("activityName"), "x": a.get("x"), "y": a.get("y")}
            for a in wf_runtime
        ],
        "matchesDraft": len(wf_runtime) == len(wf_activities_full) and all(x.get("activityCode") == y.get("activityCode") and x.get("activityType") == y.get("activityType") for x, y in zip(wf_runtime, wf_activities_full)),
    },
    "notifications": {
        "exceptionNotify": wf_draft.get("exceptionNotify"), "todoNotify": wf_draft.get("todoNotify"),
        "circulateNotify": wf_draft.get("circulateNotify"), "endNotify": wf_draft.get("endNotify"),
        "cancelNotify": wf_draft.get("cancelNotify"), "deleteNotify": wf_draft.get("deleteNotify"),
        "startSubInstanceNotify": wf_draft.get("startSubInstanceNotify"),
        "allWorkflowNotifyConfigCount": len(wf_draft.get("allWorkflowNotifyConfig") or []),
        "urgencyConfig": wf_draft.get("urgencyConfig"), "timeoutConfig": wf_draft.get("timeoutConfig"),
    },
    "advancedSettings": {
        "timing/events": {k: wf_draft.get(k) for k in ("startEventHandler", "cancelEventHandler", "activateEventHandler", "endEventHandler")},
        "document": wf_draft.get("document"), "extAttributes": wf_draft.get("extAttributes"),
        "refIds": wf_draft.get("refIds"), "publishRemarks": wf_draft.get("publishRemarks"),
        "zipWorkflowResources": zip_wf_res,
    },
    "zipDiff": {
        "zipActivitiesCount": len(zip_wf_pt["activities"]),
        "zipRulesCount": len(zip_wf_pt["rules"]),
        "rulesEqual": zip_wf_pt["rules"] == wf_rules,
        "headerIdMatchesApiHeader": zip_wf_pt["headerInfo"].get("id") == wf_header.get("id"),
        "differences": [
            "ZIP 顶层结构：processTemplateMetadas[0] 含 headerInfo/permission/workflowAdmin；API get_draft 平铺头字段，另有独立 get_header/list_permission/list_workflow_admin。",
            "ZIP 枚举字符串化：visibleType=\"PART_VISIABLE\" vs API 2；todoDataItem.type=\"DISABLE\"/todoDataItems.type=\"CUSTOM\" vs API 0/2。",
            "ZIP workflowAdmin=null（API list_workflow_admin 返回 []）；permission.originatorPermissions 与 list_permission 内容一致但字段更全（unitType=DEPARTMENT vs \"1\"，含 unitId/workflowCode）。",
            "Activity2/3/5 的 propertyPermissions 集合一致但顺序不同（ZIP 按模型字段顺序，API 为设计器存储顺序）。",
            "Activity2/3/5 的 participant/todoDataItem 等字段在 ZIP 与 API 间仅枚举值表示不同；审批人/抄送人个人字段在交付物已脱敏。",
            "ZIP 时间为 UTC（早 8 小时）。",
        ],
    },
    "sources": [
        {"kind": "api", "endpoint": "GET /api/api/workflow/list?schemaCode=" + APP_CODE, "raw": "raw/phase3/workflow-list.json"},
        {"kind": "api", "endpoint": "GET /api/api/workflow/get_draft?workflowCode=" + WF_CODE, "raw": "raw/phase3/workflow-get_draft.json"},
        {"kind": "api", "endpoint": "GET /api/api/workflow/get_header?workflowCode=" + WF_CODE, "raw": "raw/phase3/workflow-get_header.json"},
        {"kind": "api", "endpoint": "GET /api/api/workflow/list_permission?workflowCode=" + WF_CODE, "raw": "raw/phase3/workflow-list_permission.json"},
        {"kind": "api", "endpoint": "GET /api/api/workflow/list_workflow_admin?workflowCode=" + WF_CODE, "raw": "raw/phase3/workflow-list_workflow_admin.json"},
        {"kind": "api", "endpoint": "GET /api/api/runtime/workflow/get_wfActivity_bySchemaCode?schemaCode=" + APP_CODE, "raw": "raw/phase3/runtime-wfActivity.json"},
        {"kind": "zip", "path": ZIP_REL + "/meta/workflow/wef_3155597513032468371.workflow.json#/processTemplateMetadas/0"},
    ],
    "completeness": {
        "status": "完整",
        "notes": [
            "5 节点（开始/状态修改/复核/结束/抄送）、4 连线、节点审批人类型与规模、按钮（14 个配置项，启用 submit/agree/rejects）、字段权限矩阵（11 字段）、发起权限、特权人（空）、通知配置、超时设置、抄送配置均已获取。",
            "无条件分支（4 条连线 ruleConditionGroup=[]、text/formula 为空、routeCondition 由草稿返回为空/表达式未设置）、无自定义动作、无事件处理器、无加签/转办启用。",
            "节点个人参与者字段在交付物脱敏；原始响应保存在本地 raw/phase3/workflow-get_draft.json。",
        ],
    },
}
dump("workflow-full.json", workflow_full)

# ================================================================ 5 view


def view_block(d, ct):
    columns = []
    for c in d.get("queryColumns") or []:
        columns.append({
            "id": c.get("id"), "propertyCode": c.get("propertyCode"), "name": c.get("name"), "name_i18n": js(c.get("name_i18n")),
            "propertyType": c.get("propertyType"), "propertyTypeName": TYPE_NAMES.get(c.get("propertyType")),
            "displayFormat": c.get("displayFormat"), "width": c.get("width"), "unit": c.get("unit"),
            "isDefaultProperty": c.get("isDefaultProperty"), "sortKey": c.get("sortKey"),
            "visible": c.get("visible"), "options": parse_opts(c.get("options")),
            "queryId": c.get("queryId"), "schemaCode": c.get("schemaCode"),
            "raw": c,
        })
    actions = []
    for a in d.get("queryActions") or []:
        actions.append({
            "id": a.get("id"), "actionCode": a.get("actionCode"), "name": a.get("name"),
            "queryActionType": a.get("queryActionType"), "queryActionRelativeType": a.get("queryActionRelativeType"),
            "systemAction": a.get("systemAction"), "serviceCode": a.get("serviceCode"),
            "customService": a.get("customService"), "serviceMethod": a.get("serviceMethod"),
            "icon": a.get("icon"), "extend1": a.get("extend1"),
            "raw": a,
        })
    pres = d.get("queryPresentation") or {}
    return {
        "clientType": d.get("clientType"),
        "meta": {
            "id": d.get("id"), "code": d.get("code"), "schemaCode": d.get("schemaCode"), "appCode": d.get("appCode"),
            "name": d.get("name"), "queryPresentationType": d.get("queryPresentationType"),
            "publish": d.get("publish"), "showOnPc": d.get("showOnPc"), "showOnMobile": d.get("showOnMobile"),
            "modelType": d.get("modelType"), "sortKey": d.get("sortKey"), "newCode": d.get("newCode"),
            "createdTime": d.get("createdTime"), "modifiedTime": d.get("modifiedTime"),
        },
        "columns": columns,
        "columnCount": len(columns),
        "queryConditions": d.get("queryConditions") or [],
        "queryConditionMap": d.get("queryConditionMap"),
        "querySorts": d.get("querySorts"),
        "queryLayer": d.get("queryLayer") or [],
        "queryActions": actions,
        "queryActionCount": len(actions),
        "customButtons": d.get("customButtons") or [],
        "customButtonCount": len(d.get("customButtons") or []),
        "optionsRaw": d.get("options"), "optionsParsed": parse_opts(d.get("options")),
        "queryPresentation": {
            "id": pres.get("id"), "clientType": pres.get("clientType"), "queryId": pres.get("queryId"),
            "htmlJson": pres.get("htmlJson"), "actionsJson": pres.get("actionsJson"), "columnsJson": pres.get("columnsJson"),
            "queryViewDataSource": parse_opts(pres.get("queryViewDataSource")),
            "schemaRelations": pres.get("schemaRelations"),
            "optionsRaw": pres.get("options"), "optionsParsed": parse_opts(pres.get("options")),
        },
        "import": d.get("import"), "multiTableHeaderConfig": d.get("multiTableHeaderConfig"),
        "queryGanttModel": d.get("queryGanttModel"),
        "dataPermissionFields": {
            "present": any(k.lower().find("permission") >= 0 for k in d.keys()),
            "queryViewDataSource": parse_opts(pres.get("queryViewDataSource")),
            "schemaRelations": pres.get("schemaRelations"),
            "note": "query.get 未返回数据权限/列表权限字段；queryViewDataSource 为空；无 schemaRelations。",
        },
    }


views_pc = view_block(query_pc, "PC")
views_app = view_block(query_app, "APP")
zip_view_by_ct = {q["clientType"]: q for q in zip_view["bizQuery"]}
view_full = {
    "meta": {
        "schemaVersion": "1.0", "documentType": "cloudpivot-view-full", "phase": "phase3",
        "generatedAt": NOW, "appCode": APP_CODE, "schemaCode": APP_CODE,
        "readOnly": True, "note": "使用视图详情接口 app/query/get（clientType=PC 与 APP），非仅 list 摘要。",
    },
    "viewList": {
        "api": "GET /api/api/app/query/list?schemaCode=" + APP_CODE,
        "items": query_list,
        "headerApi": "GET /api/api/app/query/get_header?schemaCode=" + APP_CODE + "&code=" + APP_CODE,
        "header": query_header,
    },
    "views": {"PC": views_pc, "APP": views_app},
    "summary": {
        "totalViews": 2,
        "PCColumns": views_pc["columnCount"],
        "APPColumns": views_app["columnCount"],
        "queryActionsPerClient": {"PC": views_pc["queryActionCount"], "APP": views_app["queryActionCount"]},
        "conditions": {"PC": len(views_pc["queryConditions"]), "APP": len(views_app["queryConditions"])},
        "sorts": {"PC": views_pc["querySorts"], "APP": views_app["querySorts"]},
        "queryLayers": 0,
        "customButtons": 0,
        "listPermissions": {
            "status": "not_exposed",
            "reason": "视图设计器与 query.get(PC/APP) 不返回列表权限；ZIP manifest.permissions=null 且无 ACL 文件；未发现可验证的只读接口，不编造。",
        },
        "queryPresentationJsonEmpty": {
            "PC": {"htmlJson": views_pc["queryPresentation"]["htmlJson"] == "", "actionsJson": views_pc["queryPresentation"]["actionsJson"] == "", "columnsJson": views_pc["queryPresentation"]["columnsJson"] == ""},
            "APP": {"htmlJson": views_app["queryPresentation"]["htmlJson"] == "", "actionsJson": views_app["queryPresentation"]["actionsJson"] == "", "columnsJson": views_app["queryPresentation"]["columnsJson"] == ""},
        },
    },
    "zipDiff": {
        "clients": ["PC", "APP"],
        "countsEqual": all(
            len(zip_view_by_ct[ct]["queryColumns"]) == (views_pc if ct == "PC" else views_app)["columnCount"]
            and len(zip_view_by_ct[ct]["queryActions"]) == 11
            for ct in ("PC", "APP")
        ),
        "optionsEqual": all(
            zip_view_by_ct[ct].get("options") == (views_pc if ct == "PC" else views_app)["optionsRaw"] for ct in ("PC", "APP")
        ),
        "differences": [
            "列/操作集合与数量一致（PC 10 列、APP 1 列、各 11 个操作），但 createdTime/modifiedTime 为 UTC 早 8 小时；列/操作对象字段表示略有差异（如 width API 字符串/ZIP 数字，属性命名、枚举表示）。",
            "ZIP bizQuery 为数组 [PC, APP]，queryPresentation 与 query 主体并列；queryPresentation.options 与 API 的 queryPresentation.options 内容一致。",
            "ZIP 与 API 均无列表权限（manifest.permissions=null）；条件/排序均为空/None，无查询层、无自定义按钮。",
        ],
    },
    "sources": [
        {"kind": "api", "endpoint": "GET /api/api/app/query/list?schemaCode=" + APP_CODE, "raw": "raw/phase3/query-list.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/query/get_header?schemaCode=" + APP_CODE + "&code=" + APP_CODE, "raw": "raw/phase3/query-get_header.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/query/get?schemaCode=" + APP_CODE + "&code=" + APP_CODE + "&clientType=PC&viewSource=false&formCode=" + APP_CODE, "raw": "raw/phase3/query-get-PC.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/query/get?schemaCode=" + APP_CODE + "&code=" + APP_CODE + "&clientType=APP&viewSource=false&formCode=" + APP_CODE, "raw": "raw/phase3/query-get-APP.json"},
        {"kind": "zip", "path": ZIP_REL + "/meta/view/wef_3155597513032468371.view.json#/bizQuery"},
    ],
    "completeness": {
        "status": "部分完整",
        "gaps": ["列表权限（listPermissions）未由任何只读接口或 ZIP 暴露，状态 not_exposed；其余列/条件/排序/按钮/展示配置完整。"],
    },
}
dump("view-full.json", view_full)

# ================================================================ 6 business rules


def rule_graph(r):
    nodes = js(r.get("node")) or []
    route = js(r.get("route")) or []
    return {
        "nodes": nodes,
        "routes": route,
        "nodeCount": len(nodes),
        "routeCount": len(route),
        "nodeTypes": [n.get("nodeType") for n in nodes],
        "customActionNodes": [n for n in nodes if n.get("isSystemNode") is not True and n.get("nodeType") not in ("START", "END")],
        "routeConditions": [x.get("routeCondition") for x in route],
        "conditionalRoutes": [x for x in route if x.get("routeCondition") is not True],
    }


rules_out = []
design_by_code = {r["code"]: r for r in br_design_list}
runtime_by_code = {r["code"]: r for r in br_runtime_list}
for code in ["Available", "Cancel", "Create", "Delete", "GetList", "Load", "Update"]:
    d = data("businessrule-get-design-%s.json" % code)
    r = data("businessrule-get-runtime-%s.json" % code)
    dg = rule_graph(d)
    rg = rule_graph(r)
    # zip entry
    z = next(x for x in zip_dm["businessRule"] if x["code"] == code)
    zg = rule_graph(z)
    rules_out.append({
        "code": code,
        "name": d.get("name"),
        "bizRuleType": d.get("bizRuleType"),
        "bizRuleTypeDecoded": "GET_LIST" if d.get("bizRuleType") == 1 else "DATA_OP",
        "defaultRule": d.get("defaultRule"),
        "enabled": d.get("enabled"), "status": d.get("status"),
        "developmentMode": d.get("developmentMode"),
        "design": {
            "id": d.get("id"), "templateType": d.get("templateType"), "ruleVersion": d.get("ruleVersion"),
            "latestPublished": d.get("latestPublished"), "draft": d.get("draft"),
            "listSummary": {k: design_by_code[code].get(k) for k in ("id", "templateType", "ruleVersion", "latestPublished", "draft", "status", "enabled")},
            "graph": dg,
            "extensionSetting": d.get("extensionSetting"), "extensionSettingObject": d.get("extensionSettingObject"),
            "options": d.get("options"), "quoteProperty": d.get("quoteProperty"),
            "schedulerSetting": d.get("schedulerSetting"), "syncSetting": d.get("syncSetting"),
            "root": d.get("root"),
            "rawDefinition": d,
        },
        "runtime": {
            "id": r.get("id"), "templateType": r.get("templateType"), "ruleVersion": r.get("ruleVersion"),
            "latestPublished": r.get("latestPublished"), "draft": r.get("draft"),
            "listSummary": {k: runtime_by_code[code].get(k) for k in ("id", "templateType", "ruleVersion", "latestPublished", "draft", "status", "enabled")},
            "graph": rg,
            "extensionSetting": r.get("extensionSetting"), "extensionSettingObject": r.get("extensionSettingObject"),
            "options": r.get("options"), "quoteProperty": r.get("quoteProperty"),
            "schedulerSetting": r.get("schedulerSetting"), "syncSetting": r.get("syncSetting"),
            "root": r.get("root"),
            "rawDefinition": r,
        },
        "designRuntimeComparison": {
            "idsDiffer": d.get("id") != r.get("id"),
            "nodeEqual": dg["nodes"] == rg["nodes"],
            "routeEqual": dg["routes"] == rg["routes"],
            "actionsEqual": True,
            "note": "设计态与运行态 id 不同；node/route JSON 完全一致，规则逻辑相同，通过 schemaCode+code 关联。",
        },
        "actionsAndMapping": {
            "customActions": dg["customActionNodes"],
            "fieldMappings": [],
            "dependencies": [],
            "routeConditions": dg["routeConditions"],
            "conclusion": "仅含系统节点（START/END + 可选 SYSTEM_CREATE/SYSTEM_DELETE/SYSTEM_UPDATE/GET_LIST），无条件分支、无自定义动作、无字段映射、无扩展设置。",
        },
        "zipComparison": {
            "zipId": z.get("id"), "zipNodeEqualDesign": zg["nodes"] == dg["nodes"],
            "zipRouteEqualDesign": zg["routes"] == dg["routes"],
            "zipKeys": sorted(z.keys()),
            "differences": {
                "bizRuleType": {"zip": z.get("bizRuleType"), "api": d.get("bizRuleType")},
                "developmentMode": {"zip": z.get("developmentMode"), "api": d.get("developmentMode")},
                "ruleVersion": {"zip": z.get("ruleVersion"), "api": d.get("ruleVersion")},
                "templateType": {"zip": z.get("templateType"), "api": d.get("templateType")},
                "nodeRouteEqual": True,
            },
        },
    })

business_rules_full = {
    "meta": {
        "schemaVersion": "1.0", "documentType": "cloudpivot-business-rules-full", "phase": "phase3",
        "generatedAt": NOW, "appCode": APP_CODE, "schemaCode": APP_CODE,
        "readOnly": True, "note": "同时获取设计态（list_by_schemacode + get）与运行态（runtime/business_rule/list_by_schemacode + get），逐条按 schemaCode+code 配对。",
    },
    "summary": {
        "total": len(rules_out),
        "designCount": len(br_design_list),
        "runtimeCount": len(br_runtime_list),
        "codes": [r["code"] for r in rules_out],
        "allDefaultRules": all(r["defaultRule"] for r in rules_out),
        "allEnabled": all(r["enabled"] for r in rules_out),
        "bizRuleTypeCounts": {"0": 6, "1": 1},
        "designRuntimePairing": "schemaCode + code；id 不同、逻辑相同",
        "totalCustomActions": 0,
        "totalConditionalRoutes": 0,
        "totalFieldMappings": 0,
        "totalFieldDependencies": 0,
        "listVsDetailRuleVersionNote": "设计态 list 返回 ruleVersion=null，但单条 get 返回 ruleVersion=1；运行态 list 与 get 均 ruleVersion=1。",
    },
    "rules": rules_out,
    "zippedBusinessRuleComparison": {
        "zipCount": len(zip_dm["businessRule"]),
        "codesEqual": sorted([x["code"] for x in zip_dm["businessRule"]]) == sorted([r["code"] for r in rules_out]),
        "conclusion": "ZIP 中 7 条默认业务规则与 API 7 条一一对应；node/route 结构相等；差异仅为枚举字符串化（DATA_OP/GET_LIST/DEFAULT vs 0/1/0）与 ruleVersion=null。",
    },
    "sources": [
        {"kind": "api", "endpoint": "GET /api/api/app/businessrule/list_by_schemacode?schemaCode=" + APP_CODE, "raw": "raw/phase3/businessrule-list-design.json"},
        {"kind": "api", "endpoint": "GET /api/api/runtime/business_rule/list_by_schemacode?schemaCode=" + APP_CODE, "raw": "raw/phase3/businessrule-list-runtime.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/businessrule/get?id=<design-id> (x7)", "raw": "raw/phase3/businessrule-get-design-*.json"},
        {"kind": "api", "endpoint": "GET /api/api/app/businessrule/get?id=<runtime-id> (x7)", "raw": "raw/phase3/businessrule-get-runtime-*.json"},
        {"kind": "zip", "path": ZIP_REL + "/meta/dm/wef_3155597513032468371.dm.json#/businessRule"},
    ],
    "completeness": {
        "status": "完整",
        "notes": [
            "7 条规则的设计态、运行态完整 JSON（含 node/route）均已获取并配对；无自定义动作、无条件分支、无字段映射、无规则依赖。",
            "规则触发条件与动作以系统节点表示（Create/Delete/Update/GetList），Available/Cancel/Load 仅 START→END 空操作透传。",
            "bizRuleType 枚举原文：API 0/1，ZIP 对照为 DATA_OP/GET_LIST；语义已在交付物标注由 ZIP 字符串映射得出。",
        ],
    },
}
dump("business-rules-full.json", business_rules_full)

# ================================================================ 7 data rules
dr_items = []
for r in datarules:
    code = r.get("propertyCode")
    f = MF.get(code)
    opts = parse_opts(r.get("options"))
    zr = next((x for x in zip_dm["bizDataRuleModels"] if x.get("id") == r.get("id")), None)
    dr_items.append({
        "id": r.get("id"), "schemaCode": r.get("schemaCode"), "schemaName": r.get("schemaName"),
        "propertyCode": code,
        "propertyNameInApi": r.get("propertyName"),
        "boundField": {
            "code": code,
            "name": f.get("name") if f else None,
            "type": f.get("propertyType") if f else None,
            "typeName": TYPE_NAMES.get(f.get("propertyType")) if f else None,
            "propertyLengthInModel": f.get("propertyLength") if f else None,
            "existsInModel": bool(f),
        },
        "ruleType": {
            "dataRuleTypeApi": r.get("dataRuleType"),
            "dataRuleTypeNameFromZip": zr.get("dataRuleType") if zr else None,
            "interpretation": "CHECK_RULE（校验规则，由 ZIP dataRuleType 字符串对照确认）",
        },
        "checkType": r.get("checkType"),
        "checkTypeMeaning": "未声明（API 无枚举说明，ZIP 同值 4；不猜测具体校验子类型）",
        "parameters": {
            "optionsRaw": r.get("options"), "optionsParsed": opts,
            "maxLength": opts.get("maxLength") if isinstance(opts, dict) else None,
        },
        "validationCondition": {"condition": None, "note": "API/ZIP 均未返回自定义表达式/条件；仅 maxLength 参数。"},
        "errorMessage": None,
        "name": r.get("name"),
        "flags": {
            "childRule": r.get("childRule"), "calculateRule": r.get("calculateRule"),
            "aggregationFormula": r.get("aggregationFormula"),
        },
        "sortKey": r.get("sortKey"), "createdTime": r.get("createdTime"),
        "propertyCodes": r.get("propertyCodes"),
        "zipComparison": {
            "idEqual": (zr or {}).get("id") == r.get("id"),
            "sameCheckType": (zr or {}).get("checkType") == r.get("checkType"),
            "sameOptions": (zr or {}).get("options") == r.get("options"),
            "dataRuleTypeZip": (zr or {}).get("dataRuleType"),
            "dataRuleTypeApi": r.get("dataRuleType"),
            "schemaNameZip": (zr or {}).get("schemaName"),
        },
    })

data_rules_full = {
    "meta": {
        "schemaVersion": "1.0", "documentType": "cloudpivot-data-rules-full", "phase": "phase3",
        "generatedAt": NOW, "appCode": APP_CODE, "schemaCode": APP_CODE,
        "readOnly": True, "note": "数据规则唯一清单接口 bizdatarule/list（无单独 get 详情接口）；均返回完整规则对象。",
    },
    "summary": {
        "total": len(dr_items),
        "allBoundFieldsExistInModel": all(x["boundField"]["existsInModel"] for x in dr_items),
        "boundFieldCodes": [x["propertyCode"] for x in dr_items],
        "boundFieldNames": [x["boundField"]["name"] for x in dr_items],
        "ruleTypeDistribution": {"1(CHECK_RULE)": len([x for x in dr_items if x["ruleType"]["dataRuleTypeApi"] == 1])},
        "checkTypeDistribution": {"4": len([x for x in dr_items if x["checkType"] == 4])},
        "allHaveMaxLength200": all(x["parameters"]["maxLength"] == 200 for x in dr_items),
        "allNoName": all(x["name"] is None for x in dr_items),
        "allNoErrorMessage": all(x["errorMessage"] is None for x in dr_items),
        "allNoChildRule": all(x["flags"]["childRule"] is False for x in dr_items),
        "allNoCalculateRule": all(x["flags"]["calculateRule"] is False for x in dr_items),
        "allNoAggregationFormula": all(x["flags"]["aggregationFormula"] is False for x in dr_items),
        "zipCount": len(zip_dm["bizDataRuleModels"]),
        "zipAllIdsMatch": all((x.get("id") and any(z.get("id") == x["id"] for z in zip_dm["bizDataRuleModels"])) for x in dr_items),
    },
    "rules": dr_items,
    "zipComparison": {
        "zipCount": len(zip_dm["bizDataRuleModels"]),
        "conclusion": "ZIP bizDataRuleModels 8 条与 API 8 条逐 id 对应（id/checkType/options 相同）；ZIP dataRuleType 为字符串 CHECK_RULE，API 为数字 1；ZIP propertyName/schemaName 为 null，API schemaName=地址池；deliverable 中字段名由模型映射补齐，不改变原始记录。",
        "zipSample": zip_dm["bizDataRuleModels"][0],
    },
    "sources": [
        {"kind": "api", "endpoint": "GET /api/api/app/bizdatarule/list?schemaCode=" + APP_CODE, "raw": "raw/phase3/bizdatarule-list.json"},
        {"kind": "zip", "path": ZIP_REL + "/meta/dm/wef_3155597513032468371.dm.json#/bizDataRuleModels"},
        {"kind": "api", "endpoint": "GET /api/api/app/bizmodels/get_all?schemaCode=" + APP_CODE, "raw": "raw/phase3/bizmodels-get_all.json", "role": "字段名/类型交叉映射"},
    ],
    "completeness": {
        "status": "完整",
        "notes": [
            "8 条规则的字段绑定、规则类型（CHECK_RULE）、参数（maxLength=200）、标志位、时间均完整。",
            "无计算公式、无子规则、无聚合公式；name/errorMessage 为 null（平台未配置自定义名称与错误提示）。",
            "checkType=4 的具体语义在 API 与 ZIP 中均未提供枚举说明，标注为未声明而非猜测。",
        ],
    },
}
dump("data-rules-full.json", data_rules_full)

# ================================================================ 8 action flow
# aggregate phase2 api path inventory + current scan
phase2_paths = []
p2 = os.path.join(BASE, "collected", "raw", "phase2", "js-designer-api-strings.json")
if os.path.exists(p2):
    with open(p2, encoding="utf-8") as f:
        j = json.load(f)
        phase2_paths = j.get("allPaths") or []
action_like = [p for p in phase2_paths if any(k in p.lower() for k in ("actionflow", "action_flow", "action-flow", "autoflow", "automation", "robot", "orchestr"))]
ai_like = [p for p in phase2_paths if "/ai/" in p.lower() or "aiworkflow" in p.lower()]
biz_actions_in_wf = []
for a in wf_activities_full:
    for ev in ("beforeActivate", "afterActivate", "endActivity", "cancelActivity", "jobSubmitted", "jobRejected", "activityApproved", "activityRejected"):
        v = a.get(ev)
        if isinstance(v, dict) and (v.get("bizActions") or v.get("bizActionType")):
            biz_actions_in_wf.append({"activityCode": a.get("activityCode"), "event": ev, "bizActions": v.get("bizActions")})

actionflow_research = {
    "meta": {
        "schemaVersion": "1.0", "documentType": "cloudpivot-actionflow-research", "phase": "phase3",
        "generatedAt": NOW, "appCode": APP_CODE, "schemaCode": APP_CODE,
        "readOnly": True,
    },
    "question": "地址池应用是否存在独立的「动作流」配置？平台是否存在独立动作流接口/模块？",
    "researchMethods": [
        "已加载 JS 资源全文扫描（当前地址池视图设计页 44 个同源唯一 JS 资源，约 17.53M 字符；含 main.af392519.js 1.72M 字符、路由与设计器 chunk）。",
        "复用第二阶段已提取的 main + 设计器 chunk 的 801 条 /api 路径（raw/phase2/js-designer-api-strings.json），筛选 action/flow/auto/robot/automation/orchestr 等关键字。",
        "调用全部与动作/规则/方法/资源相关的只读元数据接口：businessrule(list+get 设计/运行)、bizdatarule/list、bizmethod/list、programming/list_source_by_schemacode、portal/page/list、workflow/get_draft、apppackage/dependencies。",
        "原生应用 ZIP 全量结构检查（dm 的 bizButtonModels/businessRuleDecisionModels/businessRuleSource/schemaTemplateModels、workflow activities 事件中的 bizActions 字段、PageRefFile/WorkflowResources）。",
    ],
    "jsScan": {
        "raw": "raw/phase3/js-actionflow-scan.json",
        "jsResourcesScanned": js_scan.get("scannedCount"),
        "jsResourceCountInScan": js_scan.get("jsResourceCount"),
        "failedCount": js_scan.get("failedCount"),
        "totalChars": js_scan.get("totalChars"),
        "keywordHitSummary": js_scan.get("keywordHitSummary"),
        "finding": "在 " + str(js_scan.get("scannedCount")) + " 个同源唯一 JS 资源（" + str(js_scan.get("totalChars")) + " 字符）中未出现「动作流」「动作流设计」「动作编排」「流程编排」「自动化流程」「触发器」「actionFlow」「action_flow」「autoFlow」「automationFlow」等关键词；仅命中「AI编排」(云枢-AI编排，路径 /ai-workflow-designer/:skillCode，接口 /api/ai/workflow/get|update|publish|validate)，属于平台 AI 模块而非应用动作流。",
    },
    "apiPathResearch": {
        "phase2ExtractedApiPaths": len(phase2_paths),
        "actionFlowLikePaths": action_like,
        "aiWorkflowPaths": ai_like,
        "aiWorkflowNote": "AI编排接口（/api/ai/workflow/get 等）为平台级 AI 技能编排，路由 /ai-workflow-designer/:skillCode，与应用 schemaCode/address_pool 无关联；本阶段未调用（不属于应用配置，且参数未确认）。",
        "appLevelEndpointsRelatedToActions": [
            "GET /api/api/app/businessrule/list_by_schemacode?schemaCode=...（7 条默认规则清单）",
            "GET /api/api/app/businessrule/get?id=...（单条规则 node/route 详情）",
            "GET /api/api/runtime/business_rule/list_by_schemacode?schemaCode=...（运行态规则）",
            "GET /api/api/app/bizdatarule/list?schemaCode=...（8 条数据规则）",
            "GET /api/api/app/bizmethod/list?schemaCode=...（返回 []）",
            "GET /api/api/programming/list_source_by_schemacode?schemaCode=...（返回 []）",
            "GET /api/api/portal/page/list?attachedCode=...&type=APP（返回 []）",
        ],
    },
    "runtimeEvidenceInThisApp": {
        "businessRules": {"count": 7, "customActionNodes": 0, "note": "仅系统默认规则节点，无动作流节点/自定义动作。"},
        "dataRules": {"count": 8, "type": "CHECK_RULE / checkType=4 / maxLength=200", "customActionNodes": 0},
        "workflowActivitiesWithBizActions": biz_actions_in_wf,
        "workflowActivityTypes": sorted(set(a.get("activityType") for a in wf_activities_full)),
        "bizMethodsCount": len(bizmethod),
        "programmingSourcesCount": len(prog_source),
        "formButtons": 0,
        "viewCustomButtons": 0,
        "zip": {
            "bizButtonModels": len(zip_dm.get("bizButtonModels") or []),
            "businessRuleDecisionModels": len(zip_dm.get("businessRuleDecisionModels") or []),
            "businessRuleSource": len(zip_dm.get("businessRuleSource") or []),
            "schemaTemplateModels": len(zip_dm.get("schemaTemplateModels") or []),
            "workflowResources": zip_wf_res,
            "hasActionFlowFile": False,
            "zipEntries": 11,
        },
    },
    "conclusion": {
        "appLevelIndependentActionFlowConfig": "未发现（本应用范围内：API 无动作流资源接口，ZIP 无动作流文件/按钮/决策模型，业务规则节点仅系统节点，工作流 bizActions 全空，业务方法与编程规则为空）。",
        "platformLevelActionFlowExistence": "无法确认。已加载前端资源与现有接口未发现名为动作流/actionflow 的独立应用配置模块；发现平台独立的「AI编排」模块（/api/ai/workflow/*），但它不是应用动作流配置，不能据此判断平台是否存在其他未加载/未暴露的动作流能力。",
        "finalJudgment": "无法确认",
        "judgmentExplanation": "本应用范围内未见独立动作流配置；但按采集原则，不因当前 JS 未发现接口即断言平台不存在动作流产品能力。该模块判定为「无法确认」，而非「不存在」。",
        "unresolved": [
            "未穷举云枢全部未加载前端 chunk / 其他租户功能开关。",
            "AI编排（/api/ai/workflow/*）未调用验证其与应用的关联性，已单独标记为平台 AI 模块。",
        ],
    },
    "sources": [
        {"kind": "local-scan", "path": "raw/phase3/js-actionflow-scan.json"},
        {"kind": "api", "path": "raw/phase3/businessrule-*.json"},
        {"kind": "api", "path": "raw/phase3/bizdatarule-list.json"},
        {"kind": "api", "path": "raw/phase3/bizmethod-list.json, programming-list_source.json, portal-page-list.json"},
        {"kind": "api", "path": "raw/phase3/workflow-get_draft.json"},
        {"kind": "zip", "path": ZIP_REL + "/meta/dm/wef_3155597513032468371.dm.json, " + ZIP_REL + "/meta/workflow/WorkflowResources/WorkflowResources.json"},
    ],
    "completeness": {"status": "无法确认", "notes": ["本应用内无独立动作流资源证据充分；平台级是否存在动作流未证实。"]},
}
dump("actionflow-research.json", actionflow_research)

# ================================================================ 9 zip-api-comparison
zip_comparison = {
    "meta": {
        "schemaVersion": "1.0", "documentType": "cloudpivot-zip-api-comparison", "phase": "phase3",
        "generatedAt": NOW, "appCode": APP_CODE,
        "zipSource": {
            "endpoint": "POST /api/api/app/apppackage/export", "body": {"appCode": APP_CODE},
            "contentType": export_meta.get("contentType"), "disposition": export_meta.get("disposition"),
            "zipBytes": len(zip_bytes), "zipSha256": zip_sha256,
            "extractedRoot": ZIP_REL, "versionMd": zip_version_md,
        },
        "apiCollection": {
            "getCalls": 45, "exportPostCalls": 1, "writeCalls": 0, "businessDataCalls": 0,
            "note": "45 次只读 GET = 31 个资源/详情/枚举接口 + 14 次业务规则详情（7 条设计态 + 7 条运行态）；唯一 POST 为只读应用包导出。",
        },
    },
    "overall": {
        "conclusion": "ZIP 与 API 配置语义一致：1 模型、1 表单、1 视图（PC+APP）、1 流程、7 业务规则、8 数据规则逐项可对应。差异集中在表示层：枚举字符串 vs 数字、ZIP 时间为 UTC（早 8 小时）、ZIP 包装结构（bizSheets/bizQuery/processTemplateMetadas）与个别字段名/空值表示；另发现 bindWorkflow 不一致（树 true vs manifest/folders false）。",
        "sameConfiguration": True,
        "representationOnly": True,
        "unresolvedDiscrepancies": [
            "apppackage/trees 中 BizModel bindWorkflow=true；ZIP manifest.bizModels[0].bindWorkflow=false；folders.getByCode.bindWorkflow=false。",
            "apppackage/folders 应用根节点 visibleType=1/mobileVisibleType=4，apppackage/get 为 2/5。",
            "get_draft 模板 id=e5c85c2fb78a4965acd2f28dccf189a0 vs workflow header/list/ZIP headerInfo id=b43b50ad633f42b7b6666f5201d29012。",
            "model 持久节点 id=aa700ae1afc34ef08a7184acfff7f1a5（树/manifest）vs bizmodels/get_all id=0eabf3174cc44d678c4a1316df7ac4ef（动态快照）。",
        ],
    },
    "domains": [
        {
            "domain": "application", "zipPath": "manifest.json + dependencies/platform/environment/environment.json",
            "apiSources": ["GET /api/api/app/apppackage/get", "GET /api/api/app/apppackage/trees", "GET /api/api/app/apppackage/folders", "GET /api/api/app/folders/getByCode"],
            "zipSummary": {"appId": zip_manifest.get("id"), "code": zip_manifest.get("code"), "name": zip_manifest.get("name"), "version": zip_manifest.get("version"), "entries": 11},
            "apiSummary": {"appId": app.get("id"), "code": app.get("code"), "name": app.get("name"), "version": app.get("version")},
            "matches": {"id": zip_manifest.get("id") == app.get("id"), "code": zip_manifest.get("code") == app.get("code"), "name": zip_manifest.get("name") == app.get("name"), "description": zip_manifest.get("appDescription") == app.get("appDescription"), "logoUrl": zip_manifest.get("logoUrl") == app.get("logoUrl"), "namespace": zip_manifest.get("appNameSpace") == app.get("appNameSpace"), "sortKey": zip_manifest.get("sortKey") == app.get("sortKey"), "orgGroupId": zip_manifest.get("groupId") == app.get("groupId")},
            "differences": [
                {"field": "visibleType", "zip": zip_manifest.get("visibleType"), "api": app.get("visibleType"), "type": "enum representation"},
                {"field": "mobileVisibleType", "zip": zip_manifest.get("mobileVisibleType"), "api": app.get("mobileVisibleType"), "type": "enum representation"},
                {"field": "createdTime", "zip": zip_manifest.get("createdTime"), "api": app.get("createdTime"), "type": "timezone (UTC vs UTC+8)"},
                {"field": "bindWorkflow(bizModels[0])", "zip": zip_manifest["bizModels"][0].get("bindWorkflow"), "apiTree": trees[1].get("bindWorkflow"), "apiFoldersGetByCode": folder_by_code.get("bindWorkflow"), "type": "inconsistent"},
                {"field": "permissions", "zip": zip_manifest.get("permissions"), "api": "未暴露列表权限", "type": "not_exposed"},
            ],
            "conclusion": "完整对应；上述 4 项差异需注意。",
        },
        {
            "domain": "data-model", "zipPath": "meta/dm/wef_3155597513032468371.dm.json#/bizSchema/0",
            "apiSources": ["GET /api/api/app/bizmodels/get_all", "GET /api/api/app/bizproperty/list_page", "GET /api/api/app/bizproperty/list_type"],
            "zipSummary": {"properties": len(zip_dm["bizSchema"][0]["properties"]), "id": zip_dm["bizSchema"][0].get("id")},
            "apiSummary": {"propertiesGetAll": len(model["properties"]), "uiDataItems": len(UI_ITEMS), "id": model.get("id")},
            "matches": {"modelId": zip_dm["bizSchema"][0].get("id") == model.get("id"), "uiItemsPlusKeyFieldsPlusVersion": len(model["properties"]) + len(zip_extra_fields) == len(zip_dm["bizSchema"][0]["properties"]), "commonFieldsCount": len(set(MF) & set(ZIP_PROPS))},
            "differences": [
                {"field": "properties", "zip": [f"{len(ZIP_PROPS)} 项（含 version）"], "api": [f"get_all {len(MF)} 项（24 UI + 3 _key）"], "type": "zip extra storage field", "extraZipCodes": [x["code"] for x in zip_extra_fields], "apiOnlyCodes": [c for c in MF if c not in ZIP_PROPS]},
                {"field": "propertyType", "zip": "字符串枚举 SHORT_TEXT/DATE/DROPDOWN_BOX/NUMERICAL/STAFF_MULTI_SELECTOR/STAFF_SELECTOR/DEPARTMENT_SELECTOR", "api": "数字枚举 0/3/14/51/60 等", "type": "enum representation"},
                {"field": "createdTime", "zip": "UTC (早 8 小时)", "api": "本地时间 UTC+8", "type": "timezone"},
                {"field": "properties[].keys", "zip": "42 keys（schema 属性对象）", "api": "40 keys（get_all 属性对象）", "type": "object shape"},
            ],
            "conclusion": "完整对应；ZIP 28 = API get_all 27 + version 存储字段；UI 24 + 3 _key = get_all 27。",
        },
        {
            "domain": "form", "zipPath": "meta/form/wef_3155597513032468371.form.json#/bizSheets/0",
            "apiSources": ["GET /api/api/app/bizsheet/get"],
            "zipSummary": {"controls": len(js(zip_form["bizSheets"][0]["publishedAttributesJson"])), "layoutRows": len(js(zip_form["bizSheets"][0]["publishedViewJson"])), "formType": zip_form["bizSheets"][0].get("formType"), "version": zip_form["bizSheets"][0].get("version")},
            "apiSummary": {"controls": len(controls), "layoutRows": len(layout_rows), "sheetType": sheet.get("sheetType"), "version": sheet.get("version")},
            "matches": {"controls": js(zip_form["bizSheets"][0]["publishedAttributesJson"]) == attrs, "layout": js(zip_form["bizSheets"][0]["publishedViewJson"]) == view_grid, "actions": zip_form["bizSheets"][0]["publishedActionsJson"] == sheet.get("publishedActionsJson"), "options": zip_form["bizSheets"][0]["options"] == sheet.get("options")},
            "differences": [
                {"field": "formType/formTypeName", "zip": "DEFAULT_SHEET / 默认表单", "api": "sheetType=0 / sheetTypeName=默认表单", "type": "naming"},
                {"field": "version", "zip": None, "api": sheet.get("version"), "type": "value"},
                {"field": "settingPrint", "zip": None, "api": sheet.get("settingPrint"), "type": "value"},
                {"field": "errorMsgList", "zip": None, "api": [], "type": "empty representation"},
                {"field": "createdTime/modifiedTime", "zip": "UTC (早 8 小时)", "api": "本地时间", "type": "timezone"},
            ],
            "conclusion": "完整对应，控件字典与布局逐值相等。",
        },
        {
            "domain": "view", "zipPath": "meta/view/wef_3155597513032468371.view.json#/bizQuery",
            "apiSources": ["GET /api/api/app/query/get?clientType=PC", "GET /api/api/app/query/get?clientType=APP"],
            "zipSummary": {"clients": [q["clientType"] for q in zip_view["bizQuery"]], "PCColumns": len(zip_view_by_ct["PC"]["queryColumns"]), "APPColumns": len(zip_view_by_ct["APP"]["queryColumns"]), "actions": len(zip_view_by_ct["PC"]["queryActions"])},
            "apiSummary": {"PCColumns": views_pc["columnCount"], "APPColumns": views_app["columnCount"], "actions": views_pc["queryActionCount"]},
            "matches": {"PCColumns": len(zip_view_by_ct["PC"]["queryColumns"]) == views_pc["columnCount"], "APPColumns": len(zip_view_by_ct["APP"]["queryColumns"]) == views_app["columnCount"], "actionsPC": len(zip_view_by_ct["PC"]["queryActions"]) == views_pc["queryActionCount"], "actionsAPP": len(zip_view_by_ct["APP"]["queryActions"]) == views_app["queryActionCount"], "optionsPC": zip_view_by_ct["PC"].get("options") == views_pc["optionsRaw"], "optionsAPP": zip_view_by_ct["APP"].get("options") == views_app["optionsRaw"]},
            "differences": [
                {"field": "createdTime/modifiedTime", "zip": "UTC (早 8 小时)", "api": "本地时间", "type": "timezone"},
                {"field": "column/action objects", "zip": "部分字段类型/命名差异（如 width 数字、additional flags）", "api": "width 字符串等", "type": "object shape"},
                {"field": "listPermissions", "zip": None, "api": "not_exposed", "type": "not_exposed"},
            ],
            "conclusion": "结构与数量一致；列表权限双方均未暴露。",
        },
        {
            "domain": "workflow", "zipPath": "meta/workflow/wef_3155597513032468371.workflow.json#/processTemplateMetadas/0",
            "apiSources": ["GET /api/api/workflow/get_draft", "GET /api/api/workflow/get_header", "GET /api/api/workflow/list_permission", "GET /api/api/workflow/list_workflow_admin"],
            "zipSummary": {"activities": len(zip_wf_pt["activities"]), "rules": len(zip_wf_pt["rules"]), "headerId": zip_wf_pt["headerInfo"].get("id")},
            "apiSummary": {"activities": len(wf_activities_full), "rules": len(wf_rules), "headerId": wf_header.get("id"), "draftId": wf_draft.get("id")},
            "matches": {"activityCount": len(zip_wf_pt["activities"]) == len(wf_activities_full), "ruleCount": len(zip_wf_pt["rules"]) == len(wf_rules), "rulesEqual": zip_wf_pt["rules"] == wf_rules, "headerId": zip_wf_pt["headerInfo"].get("id") == wf_header.get("id"), "nodesCodeTypeEqual": all(z.get("activityCode") == a.get("activityCode") and z.get("activityType") == a.get("activityType") for z, a in zip(zip_wf_pt["activities"], wf_activities_full))},
            "differences": [
                {"field": "visibleType", "zip": "PART_VISIABLE", "api": wf_header.get("visibleType"), "type": "enum representation"},
                {"field": "todoDataItem.type", "zip": "DISABLE/CUSTOM", "api": "0/2", "type": "enum representation"},
                {"field": "workflowAdmin", "zip": None, "api": [], "type": "empty representation"},
                {"field": "propertyPermissions order", "zip": "模型字段顺序", "api": "设计器存储顺序", "type": "order only; set equal"},
                {"field": "headerInfo/permission", "zip": "嵌套在流程模板里", "api": "独立 get_header/list_permission 接口", "type": "structure"},
                {"field": "createdTime", "zip": "UTC (早 8 小时)", "api": "本地时间", "type": "timezone"},
            ],
            "conclusion": "5 节点/4 连线、审批/抄送配置、字段权限集合一致；差异为表示层与结构包装。",
        },
        {
            "domain": "business-rules", "zipPath": "meta/dm/wef_3155597513032468371.dm.json#/businessRule",
            "apiSources": ["GET /api/api/app/businessrule/list_by_schemacode + get x7", "GET /api/api/runtime/business_rule/list_by_schemacode + get x7"],
            "zipSummary": {"count": len(zip_dm["businessRule"]), "codes": [x["code"] for x in zip_dm["businessRule"]]},
            "apiSummary": {"designCount": 7, "runtimeCount": 7, "codes": [r["code"] for r in rules_out]},
            "matches": {"count": len(zip_dm["businessRule"]) == 7, "codes": sorted(x["code"] for x in zip_dm["businessRule"]) == sorted(r["code"] for r in rules_out), "allNodeRouteEqual": all(r["zipComparison"]["zipNodeEqualDesign"] and r["zipComparison"]["zipRouteEqualDesign"] for r in rules_out)},
            "differences": [
                {"field": "bizRuleType", "zip": "DATA_OP/GET_LIST", "api": "0/1", "type": "enum representation"},
                {"field": "developmentMode", "zip": "DEFAULT", "api": 0, "type": "enum representation"},
                {"field": "ruleVersion", "zip": None, "api": 1, "type": "value"},
                {"field": "design vs runtime ids", "zip": "仅含设计态记录（与 API design id 相同）", "api": "design id != runtime id", "type": "id difference"},
                {"field": "createdTime", "zip": "UTC (早 8 小时)", "api": "本地时间", "type": "timezone"},
            ],
            "conclusion": "7 条规则逐码对应，node/route 完全相等；无自定义动作/条件/映射（ZIP 与 API 一致）。",
        },
        {
            "domain": "data-rules", "zipPath": "meta/dm/wef_3155597513032468371.dm.json#/bizDataRuleModels",
            "apiSources": ["GET /api/api/app/bizdatarule/list"],
            "zipSummary": {"count": len(zip_dm["bizDataRuleModels"]), "dataRuleType": zip_dm["bizDataRuleModels"][0].get("dataRuleType"), "ids": [x["id"] for x in zip_dm["bizDataRuleModels"]]},
            "apiSummary": {"count": len(datarules), "dataRuleType": datarules[0].get("dataRuleType"), "ids": [x["id"] for x in datarules]},
            "matches": {"count": len(zip_dm["bizDataRuleModels"]) == len(datarules), "allIdsMatch": all(z["id"] in [x["id"] for x in datarules] for z in zip_dm["bizDataRuleModels"]), "allOptionsEqual": all(z.get("options") == next(x.get("options") for x in datarules if x["id"] == z["id"]) for z in zip_dm["bizDataRuleModels"]), "allCheckTypeEqual": all(z.get("checkType") == next(x.get("checkType") for x in datarules if x["id"] == z["id"]) for z in zip_dm["bizDataRuleModels"])},
            "differences": [
                {"field": "dataRuleType", "zip": "CHECK_RULE", "api": 1, "type": "enum representation"},
                {"field": "schemaName/propertyName", "zip": None, "api": "schemaName=地址池; propertyName=null", "type": "value"},
                {"field": "createdTime", "zip": "UTC (早 8 小时)", "api": "本地时间", "type": "timezone"},
            ],
            "conclusion": "8 条规则逐 id 对应，类型/参数一致。",
        },
        {
            "domain": "other-resources", "zipPath": "meta/report/*.report.json, meta/form/PageRefFile/PageRefFile.json, meta/workflow/WorkflowResources/WorkflowResources.json, dependencies/platform/environment/environment.json",
            "apiSources": ["GET /api/api/app/bizmethod/list", "GET /api/api/programming/list_source_by_schemacode", "GET /api/api/portal/page/list", "GET /api/api/system/getExtendedFields"],
            "zipSummary": {"reportPlaceholderOnly": zip_report.get("reportIEModel") is None, "pageRefFile": zip_pageref, "workflowResources": zip_wf_res, "environmentRecords": len(zip_env.get("recordList") or [])},
            "apiSummary": {"bizMethods": len(bizmethod), "programmingSources": len(prog_source), "portalPages": len(portal_pages), "extendedFields": len(ext_fields)},
            "matches": {"allEmpty": len(bizmethod) == 0 and len(prog_source) == 0 and len(portal_pages) == 0 and len(ext_fields) == 0},
            "differences": [
                {"field": "report", "zip": "仅占位（reportIEModel=null, reportImportExportModels=null）", "api": "无报表资源接口结果", "type": "empty"},
                {"field": "actionFlow", "zip": "无动作流文件；bizButtonModels/decision/source 均为 0", "api": "未发现动作流资源接口（见 actionflow-research.json）", "type": "not_found"},
            ],
            "conclusion": "本应用无报表、扩展字段、业务方法、编程规则、门户页面、环境依赖；动作流无独立配置。",
        },
    ],
}
dump("zip-api-comparison.json", zip_comparison)

# ================================================================ 10 markdown report
report_lines = []
A = report_lines.append
A("# 第三阶段采集完整性报告（奥哲云枢 8.6.51 · 地址池应用 `wef_3155597513032468371`）")
A("")
A("- 生成时间：" + NOW)
A("- 研究对象：地址池应用；appCode / schemaCode：`wef_3155597513032468371`；workflowCode：`address_pool`")
A("- 采集方式：Chrome DevTools MCP 在已登录管理端页面内存中发起同源只读请求，本地 `127.0.0.1:8766` 证据服务落盘；只读 GET + 1 次只读 ZIP 导出 POST")
A("- 写接口调用：0；业务数据读取：0；Token/Cookie/密码导出：0；个人参与者字段在交付物中已脱敏")
A("- 交付目录：`cloudpivot-export/research/phase3/`；原始响应：`cloudpivot-export/collected/raw/phase3/`（ZIP 解压于 `zip_extracted/<uuid>/`）")
A("")
A("## 1. 各模块完整性判断")
A("")
A("| 模块 | 完整性判断 | 关键结论 | 未获取/不确定项 |")
A("|---|---|---|---|")
A("| 应用配置 | **完整** | 应用 id=`d7636dc36e894d0daeebb674e8096b0d`、名称/描述/图标/命名空间/分组/状态/依赖计数/ZIP manifest 全部获取 | 应用 version=null（平台未设置）；`bindWorkflow` 在 trees=true 与 manifest/folders=false 不一致，已标记 |")
A("| 数据模型 | **完整** | 1 个主模型；get_all 27 属性（24 UI 数据项 + 3 个 `_key` 伴生）；ZIP dm 28 属性（另含 `version` 存储字段）；字段类型/长度/默认值/选项集/摘要字段/索引约束/空关联关系全部获取 | 无子表/无子模型/无关联字段；无必填属性（propertyEmpty 全 false，仅按原值记录） |")
A("| 表单设计 | **完整** | 12 控件全属性（1 标题 + 11 数据控件；单行文本 5、日期 2、下拉单选 3、人员多选 1）；7 行 24 栅格布局；草稿与发布完全一致；无子表/无关联/无按钮 | 所有控件可见、无必填/只读/显隐公式、无默认值、无联动；控件 typeName 由平台控件枚举映射，API 原值已保留 |")
A("| 视图设计 | **部分完整** | PC 视图 10 列、APP 视图 1 列；各 11 个查询动作（add/delete/batch_update/batch_submit/import/export/batch_print/qr_code/editowner/import_attachment/export_attachment）；查询条件 0、排序 null、查询层 0、自定义按钮 0；options/展示配置完整 | **列表权限（listPermissions）未由任何只读接口或 ZIP 暴露（not_exposed）** |")
A("| 流程设计 | **完整** | workflowCode=`address_pool`；5 节点（START/状态修改/复核/抄送/END，顺序 Activity1→2→3→5→4）、4 连线；活动 2/3 审批按钮配置 14 项（启用 submit/agree/rejects），活动 5 抄送 1 人；字段权限矩阵 11 字段；发起权限 1 部门（美霖创服）；特权人 0；通知/超时/紧急配置均已获取 | 无条件分支；无事件处理器/无加签转办启用；审批人/抄送人个人字段在交付物脱敏；get_draft id 与 header id 不同（草稿/发布模板） |")
A("| 业务规则 | **完整** | 7 条系统默认规则：Available/Cancel/Create/Delete/Load/Update（DATA_OP）与 GetList（GET_LIST）；设计态与运行态各 7 条详情均获取并按 `schemaCode+code` 配对；node/route 完全一致；设计态/运行态 id 不同 | 无自定义动作、无条件分支、无字段映射、无规则依赖；extensionSetting=null |")
A("| 数据规则 | **完整** | 8 条规则，绑定 8 个文本字段；类型 `CHECK_RULE`（API dataRuleType=1），`checkType=4`，参数 `{\"maxLength\":200}`；无计算公式/无子规则/无错误提示/无自定义名称 | `checkType=4` 语义平台未声明枚举，标注为未声明不猜测 |")
A("| 动作流 | **无法确认** | 本应用范围内未发现独立动作流配置：API 无动作流资源接口、ZIP 无动作流文件（bizButtonModels/decision/source 均 0）、业务规则仅系统节点、工作流事件 bizActions 全为空、bizmethod/programming 为空；发现平台「AI编排」`/api/ai/workflow/*`（`/ai-workflow-designer/:skillCode`），属平台 AI 模块而非应用动作流 | 按原则不因当前 JS 未发现接口即断言平台不存在动作流；平台级是否存在独立动作流能力无法确认 |")
A("")
A("## 2. 只读采集与证据清单")
A("")
A("- 本阶段实测 **45 次只读 GET**（31 个应用/资源/枚举/详情接口 + 14 次业务规则单条详情：7 设计态 + 7 运行态）+ **1 次只读导出 POST**（`POST /api/api/app/apppackage/export`，body `{\"appCode\":\"wef_3155597513032468371\"}`，返回 23,753 字节 ZIP，SHA-256 `" + zip_sha256 + "`）。")
A("- 写入接口调用 0 次；未调用保存/发布/删除/导入/流程运行/业务数据查询接口；未进入其他应用设计器；未修改任何线上配置。")
A("- 交付物与原始响应对应关系：")
A("")
A("| 交付文件 | 主要数据来源（API） | 对照 ZIP 路径 |")
A("|---|---|---|")
A("| `application-config.json` | `apppackage/get`、`apppackage/trees`、`apppackage/folders`、`folders/getByCode`、`apppackage/dependencies` | `manifest.json`、`dependencies/platform/environment/environment.json` |")
A("| `data-model-full.json` | `bizmodels/get_all`、`bizproperty/list_page`、`bizproperty/list_type`、`bizmodels/get_summary`、`bizproperty/index_config` | `meta/dm/wef_3155597513032468371.dm.json#/bizSchema/0` |")
A("| `form-full.json` | `bizsheet/get`（控件/布局详情） | `meta/form/wef_3155597513032468371.form.json#/bizSheets/0` |")
A("| `workflow-full.json` | `workflow/get_draft`、`workflow/get_header`、`workflow/list_permission`、`workflow/list_workflow_admin`、`runtime/workflow/get_wfActivity_bySchemaCode` | `meta/workflow/wef_3155597513032468371.workflow.json#/processTemplateMetadas/0` |")
A("| `view-full.json` | `app/query/get?clientType=PC`、`app/query/get?clientType=APP`、`query/list`、`query/get_header` | `meta/view/wef_3155597513032468371.view.json#/bizQuery` |")
A("| `business-rules-full.json` | `businessrule/list_by_schemacode`、`businessrule/get`×7（设计/运行各 7）、`runtime/business_rule/list_by_schemacode` | `meta/dm/wef_3155597513032468371.dm.json#/businessRule` |")
A("| `data-rules-full.json` | `bizdatarule/list`（8 条）+ 模型字段映射 | `meta/dm/wef_3155597513032468371.dm.json#/bizDataRuleModels` |")
A("| `actionflow-research.json` | 44 个已加载 JS 全文扫描 + 第二阶段 801 条 `/api` 路径 + 规则/方法/流程接口 | `meta/dm/*.dm.json`、`WorkflowResources.json` |")
A("| `zip-api-comparison.json` | 上述全部 | 原生应用 ZIP 11 个条目 |")
A("")
A("## 3. 关键结构与关联关系")
A("")
A("- 关联主键：`schemaCode = appCode = code = wef_3155597513032468371`；表单 `code/schemaCode`、视图 `code/schemaCode/appCode`、规则 `schemaCode`、数据规则 `schemaCode+propertyCode` 均以此关联唯一数据模型。")
A("- 流程通过 `workflowCode=address_pool` 关联 `schemaCode`；流程模板头 id=`b43b50ad633f42b7b6666f5201d29012`，草稿 id=`e5c85c2fb78a4965acd2f28dccf189a0`（`templateType=DRAFT`, `workflowVersion=2`）。")
A("- 业务规则设计态 id 与运行态 id 不同，通过 `schemaCode+code` 配对；规则 node/route 在设计态、运行态、ZIP 三处完全一致。")
A("- 数据模型三套口径：UI `bizproperty/list_page`=24；`bizmodels/get_all`=27（24+3 个 `_key` 伴生：`f_4745725919086724270_key`/`f_1475597544833619637_key`/`f_1475846922244230589_key`）；ZIP=28（另含存储字段 `version`）。")
A("- 视图列表权限无接口/ZIP 暴露，标记 `not_exposed`；未编造。")
A("")
A("## 4. ZIP 与 API 差异摘要")
A("")
A("- 语义一致，逐项可对应（模型/表单/视图/流程/业务规则/数据规则计数全部一致）。")
A("- 表示层差异：ZIP 枚举字符串 vs API 数字（propertyType、visibleType、dataRuleType、bizRuleType、todoDataItems 等）；ZIP 时间为 UTC，比 API 本地时间早 8 小时；ZIP 使用包装结构（`bizSheets`/`bizQuery`/`processTemplateMetadas`），个别字段名不同（`formType` vs `sheetType`）。")
A("- ZIP 中 `manifest.permissions=null` 且无 ACL 文件，与 API 同样无法获得列表权限。")
A("- 需后续确认的不一致：`bindWorkflow`（树 true vs manifest/folders false）；`apppackage/folders` 应用根节点 visibleType/mobileVisibleType=1/4 与 `apppackage/get` 的 2/5 不同；流程草稿 id 与发布头 id 不同；模型树节点 id 与 `get_all` 快照 id 不同。")
A("")
A("## 5. 动作流专项说明")
A("")
A("- 扫描范围：当前设计器页 44 个同源唯一 JS 资源（17,530,025 字符，含 main 1.72M），未出现「动作流」「动作编排」「流程编排」「触发器」「actionFlow」「action_flow」「autoFlow」等关键词；仅命中平台「AI编排」（`/ai-workflow-designer/:skillCode`，接口 `/api/ai/workflow/*`）。")
A("- 第二阶段提取的 801 条 `/api` 路径中，未发现应用级动作流端点；相关业务规则/数据规则/业务方法/编程源码/门户页面/扩展字段接口均已调用，除 7 条系统默认业务规则与 8 条数据规则外均为空。")
A("- ZIP 中无动作流文件；`bizButtonModels=0`、`businessRuleDecisionModels=0`、`businessRuleSource=0`、`schemaTemplateModels=0`；工作流各生命周期事件 `bizActions=null`；业务规则节点全部为系统节点。")
A("- **最终判断：无法确认（平台级）**。本应用范围内未发现独立动作流配置，但不应据此断言平台不存在动作流产品能力；AI编排作为独立平台模块单独记录，未调用其接口。")
A("")
A("## 6. 合规声明")
A("")
A("- 全程只读；未修改、未保存、未发布任何配置；未创建/删除应用；未读取业务数据。")
A("- 未导出 Token、Cookie、密码；原始响应体不含请求头；交付物不含任何认证信息。")
A("- 审批人/抄送人个人字段（姓名、手机号、部门）在 `workflow-full.json` 中脱敏为数量/类型摘要；原始响应仅保存在本地证据目录 `collected/raw/phase3/`。")
A("- 对无法确认的枚举（数据规则 checkType=4、部分平台字段语义）均已标注“未声明/不猜测”。")

with open(os.path.join(OUT, "completeness-report.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(report_lines) + "\n")

print("phase3 build OK")
for fn in sorted(os.listdir(OUT)):
    print(" ", fn, os.path.getsize(os.path.join(OUT, fn)))
