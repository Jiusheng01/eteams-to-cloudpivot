# -*- coding: utf-8 -*-
"""Source IR（泛微源端标准化中间模型）构造器。

设计原则（见 ../../source-ir-schema.json 与 report.md）：
  - 只描述“源端有什么”，统一新版(pageLayouts)/老版(layoutDetail)两种设计器的表达，
    不做任何奥哲云枢字段类型/配置结构的假定与映射；
  - 保留原始配置片段（extensions.eteams.rawConfig / raw / expression raw）与 rawRefs（文件 + JSON 指针）；
  - 保留版本差异（designerVersion、versions、每个控件/公式/事件的 designerVersion）；
  - 个人信息脱敏：只保留 ID / 计数 / 配置标签，不输出真实姓名。
"""
from __future__ import annotations

import copy
import datetime
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

IR_VERSION = "1.0"
GENERATOR = "eteams-research/agents/06-automation/collector/ir.py"

_MODULE_LABEL = {"workflow": "workflow", "biaoge": "biaoge", "workflow-process": "workflow-process"}


def now_iso() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def json_pointer_escape(token: str) -> str:
    return str(token).replace("~", "~0").replace("/", "~1")


# ============================================================================ 表单 IR
def _field_ir(f: dict, designer: str, form_raw_dir: str) -> dict:
    formula = f.get("formula")
    if formula:
        formula = {
            "name": formula.get("name"), "formulaId": formula.get("id"),
            "designerVersion": designer, "declaredIn": formula.get("declaredIn"),
            "expressionText": formula.get("expressionText"),
            "bodyAvailable": bool(formula.get("bodyAvailable")),
            "refOnly": bool(formula.get("refOnly")),
            "parameters": formula.get("parameters") or [],
            "parameterCount": formula.get("parameterCount", len(formula.get("parameters") or [])),
            "extensions": {"eteams": {"raw": formula.get("raw")}},
        }
    tid = f.get("templateId")
    option_source = {"kind": "inline", "templateId": None}
    if tid:
        option_source = {"kind": "data_template", "templateId": tid, "templateName": f.get("templateName"),
                         "templateOptionCount": f.get("templateOptionCount")}
    rc = f.get("rawConfig") or {}
    return {
        "id": f.get("fieldId"),
        "names": {"title": f.get("name"), "code": f.get("code"), "codeSource": f.get("codeSource")},
        "source": {"componentId": f.get("componentId"), "designerNodeType": f.get("typeRaw"), "designerVersion": designer,
                   "widgetType": f.get("widgetType")},
        "control": {"componentKey": f.get("controlType"), "rawType": f.get("typeRaw"), "designerVersion": designer},
        "dataTypeHint": f.get("dataTypeHint") or None,
        "behavior": {
            "required": bool(f.get("required")), "readOnly": bool(f.get("readOnly")),
            "hidden": bool(f.get("hidden")), "display": f.get("display"),
            "maxLen": f.get("maxLen"), "format": f.get("format"), "placeholder": f.get("placeholder"),
            "description": f.get("describe"),
            "defaultValue": f.get("defaultValue"),
        },
        "options": f.get("options") or [],
        "optionSource": option_source,
        "validation": f.get("validation") or {},
        "conditions": f.get("conditions") or {},
        "formula": formula,
        "relation": f.get("relation") or None,
        "subformRef": f.get("subTableId"),
        "layout": {"order": f.get("order"), "columnRatio": rc.get("columnRatio"),
                   "titleLayout": rc.get("titleLayout") or rc.get("titleLayout"), "groupId": rc.get("groupId"),
                   "flowNodeId": (rc.get("flow") or {}).get("nodeId") if isinstance(rc.get("flow"), dict) else None},
        "rawRefs": [f"{form_raw_dir}/layout.json" if designer == "new" else f"{form_raw_dir}/preview.json"],
        "extensions": {"eteams": {"rawConfig": rc}},
    }


def _subform_ir(st: dict, fields: List[dict], norm: dict, designer: str, raw_dir: str) -> dict:
    kind = st.get("subtableKind") or ("embedded" if st.get("subtableKind") != "related_panel" else "related_panel")
    if kind == "embedded":
        children = [f for f in fields if f.get("subTableId") and f.get("subTableId") == st.get("subTableId")]
        child_ir = [_field_ir(f, designer, raw_dir) for f in children]
        target = None
        cols = st.get("columns") or []
        filt = None
        events = []
    else:
        child_ir = []
        target = {"formId": st.get("targetFormId"), "formName": st.get("targetFormName")} if (st.get("targetFormId") or st.get("targetFormName")) else None
        cols = st.get("columns") or st.get("tableField") or []
        filt = st.get("filter") or st.get("filterParams") or st.get("filterQueryParams") or None
        events = []
    return {
        "id": st.get("subTableId"),
        "name": st.get("name"),
        "kind": kind,  # embedded=内嵌子表(有自身上下文/字段)；related_panel=关联明细面板(数据来自目标表单/数据集)
        "control": {"componentKey": st.get("controlType"), "rawType": st.get("typeRaw"), "designerVersion": designer},
        "source": {"componentId": st.get("componentId")},
        "code": st.get("code"),
        "target": target,
        "fieldIds": st.get("fieldIds") or [c["id"] for c in child_ir],
        "fields": child_ir,
        "columns": cols,
        "filter": filt,
        "events": events,
        "rawRefs": [f"{raw_dir}/layout.json" if designer == "new" else f"{raw_dir}/preview.json"],
        "extensions": {"eteams": {"rawConfig": st.get("rawConfig")}},
    }


def _relation_ir(r: dict, designer: str) -> dict:
    return {
        "id": f"{r.get('sourceFormId')}:{r.get('sourceFieldId')}:{r.get('kind')}",
        "kind": r.get("kind"),
        "designerVersion": designer,
        "sourceField": {"id": r.get("sourceFieldId"), "name": r.get("sourceFieldName"), "code": r.get("sourceFieldCode")},
        "target": {"formId": r.get("targetFormId"), "formName": r.get("targetFormName")},
        "matching": {"filterParams": r.get("filterParams"), "filterQueryParams": r.get("filterQueryParams"),
                     "conditionOperate": r.get("conditionOperate"), "isAllFormData": r.get("isAllFormData")},
        "projection": {"fieldIds": r.get("fieldIds"), "selectColumn": r.get("selectColumn"),
                       "columnFields": r.get("columnFields"), "relateField": r.get("relateField"),
                       "dataTitle": r.get("dataTitle"), "isAddForRelation": r.get("isAddForRelation")},
        "collectionName": r.get("collectionName"),
        "smodule": r.get("smodule"),
        "note": "关系语义（一对多/多对一/跨表带入等）由 agent 03 relation-type-registry 定义；Source IR 仅保留源端配置事实。",
    }


def _event_ir(e: dict, designer: str) -> dict:
    return {
        "trigger": {"type": e.get("triggerType"), "name": e.get("triggerName"), "id": e.get("triggerId")},
        "sourcePath": e.get("sourcePath") or e.get("source"),
        "owner": {"componentId": e.get("componentId"), "title": e.get("ownerTitle"), "controlType": e.get("controlType")},
        "designerVersion": designer,
        "actions": [{"actionType": a.get("actionType"), "actionId": a.get("actionId"), "targetPage": a.get("targetPage"),
                     "openMode": a.get("openMode"), "params": a.get("params")} for a in (e.get("actions") or [])],
        "extensions": {"eteams": {"raw": e.get("raw")}},
    }


def form_raw_dir_for(form_id: str, module: str) -> str:
    return f"raw/forms/{module}/{form_id}"


def build_form_ir(norm: dict, bindings: Optional[List[dict]] = None, include_raw_config: bool = True) -> dict:
    """由标准化表单（normalize.normalize_form 输出）构造 Source IR 文档。"""
    designer = norm.get("designer") or "old"
    fid, module = norm["formId"], norm["module"]
    raw_dir = form_raw_dir_for(fid, module)
    fields = norm.get("fields") or []
    field_ir = [_field_ir(f, designer, raw_dir) for f in fields]

    subforms: List[dict] = []
    for st in norm.get("subtables") or []:
        if st.get("subtableKind") == "related_panel":
            panel = next((p for p in (norm.get("relatedPanels") or []) if p.get("panelId") == st.get("subTableId")), None)
            merged = dict(st)
            if panel:
                merged.update({k: v for k, v in panel.items() if k in ("targetFormId", "targetFormName", "filter", "filterParams",
                                                                       "filterQueryParams", "columns", "tableField", "datasetFields") and v is not None})
            sf = _subform_ir(merged, fields, norm, designer, raw_dir)
            if panel:
                sf["dataset"] = panel.get("dataset")
                sf["datasetFields"] = panel.get("datasetFields") or []
                sf["mode"] = panel.get("mode")
                sf["pageMode"] = panel.get("pageMode")
                sf["pageSize"] = panel.get("pageSize")
                sf["events"] = [_event_ir(e, designer) for e in (norm.get("events", {}).get("items") or [])
                                if e.get("componentId") and e.get("componentId") == panel.get("componentId")]
                sf["extensions"]["eteams"]["rawConfig"] = panel.get("rawConfig")
            subforms.append(sf)
        else:
            subforms.append(_subform_ir(st, fields, norm, designer, raw_dir))

    relations = [_relation_ir(r, designer) for r in (norm.get("relations") or [])]
    formulas = []
    for fo in norm.get("formulas") or []:
        formulas.append({
            "ownerFieldId": fo.get("ownerFieldId"), "ownerFieldName": fo.get("ownerFieldName"),
            "ownerControlType": fo.get("controlType"), "designerVersion": designer,
            "name": fo.get("name"), "formulaId": fo.get("id"), "declaredIn": fo.get("declaredIn"),
            "expressionText": fo.get("expressionText"), "bodyAvailable": bool(fo.get("bodyAvailable")),
            "refOnly": bool(fo.get("refOnly")), "parameters": fo.get("parameters") or [],
            "parameterCount": fo.get("parameterCount", len(fo.get("parameters") or [])),
            "extensions": {"eteams": {"raw": fo.get("raw")}},
        })
    validations = [{"fieldId": v.get("fieldId"), "fieldName": v.get("fieldName"), "controlType": v.get("controlType"),
                    "designerVersion": designer, "rules": v.get("rules")} for v in (norm.get("validations") or [])]
    linkages = [{"fieldId": l.get("fieldId"), "fieldName": l.get("fieldName"), "controlType": l.get("controlType"),
                 "designerVersion": designer, "conditions": l.get("conditions")} for l in (norm.get("linkages") or [])]
    events = [_event_ir(e, designer) for e in (norm.get("events", {}).get("items") or [])]
    buttons = [{"id": b.get("id"), "title": b.get("title"), "control": {"componentKey": b.get("componentKey"), "rawType": b.get("type")},
                "designerVersion": designer, "extensions": {"eteams": {"rawConfig": b.get("rawConfig")}}} for b in (norm.get("buttons") or [])]
    option_sets = []
    for t in norm.get("templates") or []:
        option_sets.append({
            "id": t.get("templateId"), "name": t.get("name"), "kind": "data_source_template",
            "multiLevel": bool(t.get("multiLevel")), "dropDownLevel": t.get("dropDownLevel"), "hasRelate": t.get("hasRelate"),
            "optionCount": t.get("optionCount"), "options": t.get("options") or [],
            "rawRefs": [f"{raw_dir}/templates/{t.get('templateId')}.<api>.json"],
            "extensions": {"eteams": {"raw": t.get("raw")}},
        })

    raw_refs = []
    for ref in norm.get("rawRefs") or []:
        raw_refs.append({"kind": "raw-file", "ref": ref})
    if not raw_refs:
        for fn in ("detail.json", "checkNewForm.json", "baseInfo.json", "layout.json", "preview.json", "fields.json", "_meta.json"):
            raw_refs.append({"kind": "raw-file", "ref": f"{raw_dir}/{fn}", "exists": "unknown"})

    basic = norm.get("basic") or {}
    caps = norm.get("configSummary") or {}
    doc = {
        "irVersion": IR_VERSION,
        "documentType": "form",
        "generatedAt": now_iso(),
        "generator": GENERATOR,
        "identity": {
            "id": fid, "name": norm.get("name"), "module": module, "moduleName": norm.get("moduleName"),
            "description": basic.get("description"), "tableName": basic.get("tableName"), "formType": basic.get("formType"),
            "status": norm.get("status"), "deleted": bool(norm.get("deleted")),
            "businessGroup": {"id": norm.get("categoryId"), "name": norm.get("categoryName")},
            "creatorId": basic.get("creatorId"),
        },
        "source": {"platform": "eteams", "designerVersion": designer, "designerLabel": norm.get("designerLabel"),
                   "idKind": "formId", "moduleApi": "workflow/core" if module == "workflow" else "formdatareport",
                   "designerDetection": norm.get("designerEvidence")},
        "versions": {"layoutMultiId": basic.get("layoutMultiId"), "layoutId": basic.get("layoutId"),
                     "pageVersion": basic.get("pageVersion"), "updateTimeStamp": basic.get("updateTimeStamp"),
                     "createTime": basic.get("createTime")},
        "designerVersion": designer,
        "form": {
            "pageLayouts": norm.get("pages") or [],
            "fields": field_ir,
            "subforms": subforms,
            "relations": relations,
            "formulas": formulas,
            "validations": validations,
            "linkages": linkages,
            "events": events,
            "buttons": buttons,
            "optionSets": option_sets,
            "views": [],
            "viewsNote": "视图/列表列配置属于平台视图配置（agent 05 研究范围），Source IR 仅保留占位，未采集。",
            "workflowBindings": bindings or [],
            "rules": norm.get("rules") or {"found": False},
        },
        "capabilities": {
            "fieldCount": len(field_ir), "subformCount": len(subforms),
            "embeddedSubformCount": sum(1 for s in subforms if s["kind"] == "embedded"),
            "relatedPanelCount": sum(1 for s in subforms if s["kind"] == "related_panel"),
            "relationCount": len(relations), "formulaCount": len(formulas),
            "formulaBodyAvailableCount": sum(1 for f in formulas if f.get("bodyAvailable")),
            "validationCount": len(validations), "linkageCount": len(linkages),
            "eventCount": len(events), "buttonCount": len(buttons), "optionSetCount": len(option_sets),
            "componentCount": caps.get("componentCount"),
            "rawConfigRetained": True,
        },
        "rawRefs": raw_refs,
        "extensions": {
            "eteams": {
                "normalizedSchemaVersion": norm.get("schemaVersion"),
                "configSummary": caps,
                "designerEvidence": norm.get("designerEvidence"),
                "designerUrl": basic.get("designerUrl"),
                "rawFileLocator": "eteams-form-export/raw/forms/<module>/<formId>/ 或 <workDir>/raw/forms/<module>/<formId>/（在线采集）",
            }
        },
        "verification": {"level": "sample_verified",
                         "basis": "由真实 eteams 原始响应（getForm/getFormLayout 或 findPreviewFrom+findFieldLayoutList）解析；结构字段逐一来自源响应。"},
    }
    if not include_raw_config:
        _strip_raw_config(doc)
    return doc


def _strip_raw_config(obj):
    """可选：去掉逐字段 rawConfig 以减小体积（默认不启用，IR 必须保留原始片段）。"""
    def walk(x):
        if isinstance(x, dict):
            ext = x.get("extensions")
            if isinstance(ext, dict) and isinstance(ext.get("eteams"), dict) and "rawConfig" in ext["eteams"]:
                ext["eteams"]["rawConfig"] = "__stripped__"
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(obj)


# ============================================================================ 流程 IR
NODE_TYPE_NAMES = {"0": "发起", "1": "审批", "2": "确认", "3": "结束"}


def _node_type_name(node: dict) -> str:
    return node.get("nodeTypeName") or NODE_TYPE_NAMES.get(str(node.get("nodeType")), str(node.get("nodeType")))


def _extract_participants(node: dict) -> List[dict]:
    """操作者规则：只保留 ID / 类型 / 计数 / 配置标签，不输出真实姓名。"""
    out = []
    for g in node.get("operatorGroups") or []:
        rules = []
        resp = (g.get("detail") or {}).get("response") or {}
        data = resp.get("data") if isinstance(resp, dict) else None
        for it in data if isinstance(data, list) else []:
            refs = []
            for op in it.get("hrmBrowserDataDtos") or []:
                if isinstance(op, dict):
                    refs.append({"id": op.get("id") or op.get("userId"), "entityType": op.get("_entityType") or "unknown"})
            # hrmOperators 可能是逗号分隔的 id 串
            hrm_ids = [x for x in str(it.get("hrmOperators") or "").split(",") if x.strip()]
            rules.append({
                "ruleId": it.get("id"), "groupId": it.get("groupId"),
                "operatorRefs": refs or [{"id": x.strip(), "entityType": "unknown"} for x in hrm_ids],
                "operatorCount": len(refs) or len(hrm_ids),
                "itemNameMasked": True,
                "conditionId": it.get("conditionId"), "condition": it.get("condition") or None,
                "orSignType": it.get("orSignType"), "orSignNum": it.get("orSignNum"),
                "orders": it.get("orders"), "objLevelType": it.get("objLevelType"),
                "virtualIdCN": it.get("virtualIdCN"), "includeTypeCN": it.get("includeTypeCN"),
                "isOpen": it.get("isOpen"), "extendType": it.get("isExtendType"),
                "note": "itemName/hrmBrowserDataDtos.name 等个人信息字段已脱敏，仅保留 ID 与规则结构；原始响应见 rawRefs。",
            })
        out.append({"groupId": g.get("groupId"), "groupName": g.get("groupName"), "ruleCount": len(rules) or g.get("ruleCount"), "rules": rules})
    return out


def _node_ir(node: dict, idx: int, wf_id: str) -> dict:
    cfg = node.get("config") or {}
    ns_data = ((cfg.get("nodeSet") or {}).get("response") or {}).get("data")
    if isinstance(ns_data, dict) and isinstance(ns_data.get("data"), dict):
        ns_data = ns_data["data"]
    ns_keep = {}
    if isinstance(ns_data, dict):
        for k in ("nodeName", "nodeType", "nodeAttr", "addAction", "overTimeSet", "emptyHandleSet", "voteSet", "nodeSignSet",
                  "agreementSet", "dataSecuritySet", "afterAddSet", "subWfSet", "selectNextFlowSet", "fieldCheckSet",
                  "aiCheckSet", "logSet", "nodeTitle", "nodeSymbol", "rnsOperatorName"):
            if k in ns_data:
                v = ns_data[k]
                ns_keep[k] = v if not isinstance(v, str) or len(v) <= 400 else v[:400]
        ns_keep["operatorGroupsDeclared"] = ns_data.get("operator")
        ns_keep["fieldPermissionRef"] = ns_data.get("fieldPermission")
    menu = ((cfg.get("nodeMenu") or {}).get("response") or {}).get("data") or {}
    menus = {}
    if isinstance(menu, dict):
        for mk in ("topmenu", "moremenu", "hidemenu"):
            arr = menu.get(mk)
            if isinstance(arr, list):
                menus[mk] = [{"id": x.get("id"), "menuType": x.get("menutype"), "orderId": x.get("orderid"),
                              "useable": x.get("useable"), "istop": x.get("istop"), "title": x.get("title") or None}
                             for x in arr if isinstance(x, dict)]
    layout = ((cfg.get("nodeLayout") or {}).get("response") or {}).get("data") or {}
    layout_keep = {k: layout.get(k) for k in ("formId", "permissionId", "defaultLayoutId", "layoutId", "mLayoutIdValue",
                                              "mDefaultLayoutId", "isSync", "isAdvance", "designerType", "nodeType",
                                              "relateFormId", "nodeFormRelateId", "hasNodePermissionSet", "hasSysFieldPermissionSetting",
                                              "onlyPermissionOrViewRelate", "isUpgrade") if isinstance(layout, dict) and k in layout}
    fp = node.get("fieldPermission") or {}
    fp_data = (fp.get("response") or {}).get("data") if isinstance(fp.get("response"), dict) else None
    fp_ir = None
    if isinstance(fp_data, dict):
        fp_ir = {k: fp_data.get(k) for k in ("formId", "permissionId", "allFieldIds", "readFieldIds", "writeFieldIds",
                                              "disabledWriteFieldIds", "defaultPropFieldIds", "readonlyFieldCount", "initPermissionDetails")}
        fp_ir["fieldPermissionSummary"] = node.get("fieldPermissionSummary")
    return {
        "id": node.get("nodeId"), "name": node.get("nodeName"), "type": str(node.get("nodeType")),
        "typeName": _node_type_name(node), "attribute": str(node.get("nodeAttribute")),
        "position": node.get("position") or {},
        "operatorSummary": node.get("operatorNameStr"),
        "flags": {"hasAddAction": bool(node.get("hasAddAction")), "isHaveSubWorkflow": (node.get("xmlAttrs") or {}).get("isHaveSubWorkflow")},
        "participants": _extract_participants(node),
        "fieldPermission": fp_ir,
        "nodeSettings": ns_keep,
        "menus": menus,
        "layoutSettings": layout_keep,
        "flowFieldsCount": len((((cfg.get("nodeFlowFields") or {}).get("response") or {}).get("data") or []) if isinstance(((cfg.get("nodeFlowFields") or {}).get("response") or {}).get("data"), list) else []),
        "rawRefs": [f"workflows/{wf_id}.json#nodes/{idx}"],
        "extensions": {"eteams": {"xmlAttrs": node.get("xmlAttrs"), "configKeys": sorted(cfg.keys())}},
    }


def _edge_ir(link: dict, idx: int, wf_id: str, node_names: Dict[str, str]) -> dict:
    cfg = link.get("config") or {}
    ls_data = ((cfg.get("linkSet") or {}).get("response") or {}).get("data")
    if isinstance(ls_data, dict) and isinstance(ls_data.get("data"), dict):
        ls_data = ls_data["data"]
    lm_data = ((cfg.get("linkMore") or {}).get("response") or {}).get("data")
    if isinstance(lm_data, dict) and isinstance(lm_data.get("data"), dict):
        lm_data = lm_data["data"]
    cond_items = []
    for c in (link.get("conditions") or []):
        if isinstance(c, dict):
            cond_items.append({"conditionId": c.get("conditionId"), "expression": c.get("conditionCn"),
                               "conditionName": c.get("conditionName"), "source": c.get("source"), "sqlwhere": c.get("sqlwhere")})
    ck = ""
    if isinstance(ls_data, dict) and isinstance(ls_data.get("conditionKey"), dict):
        ck = str(ls_data["conditionKey"].get("conditionKey") or "")
    cond_set = ((cfg.get("conditionSet") or {}).get("response") or {}).get("data") if isinstance((cfg.get("conditionSet") or {}).get("response"), dict) else None
    cset = None
    if isinstance(cond_set, dict):
        cset = {k: cond_set.get(k) for k in ("mapBaseId", "conditionKey", "relation", "haveData", "hasQuote") if k in cond_set}
    return {
        "id": link.get("linkId"), "name": link.get("linkName"),
        "source": link.get("source"), "target": link.get("target"),
        "sourceName": node_names.get(str(link.get("source"))), "targetName": node_names.get(str(link.get("target"))),
        "orderId": link.get("orderId"),
        "flags": {"hasCondition": bool(link.get("hasCondition")), "isDefault": bool(link.get("isDefault")),
                  "isReject": bool(link.get("isReject")),
                  "addAction": ls_data.get("addAction") if isinstance(ls_data, dict) else None},
        "conditionKey": ck or (link.get("conditionKey") or ""),
        "condition": {"conditionSet": cset, "items": cond_items} if (link.get("hasCondition") or cond_items or ck) else None,
        "tipsInfo": (ls_data or {}).get("tipsInfo") if isinstance(ls_data, dict) else None,
        "linkMore": {k: lm_data.get(k) for k in ("isBuildCode", "tipsInfo") if isinstance(lm_data, dict) and k in lm_data} or None,
        "rawRefs": [f"workflows/{wf_id}.json#links/{idx}"],
        "extensions": {"eteams": {"xmlAttrs": link.get("raw")}},
    }


def build_workflow_ir(wf: dict, binding: Optional[dict] = None) -> dict:
    """由 eteams-workflow-export/workflows/<id>.json（汇总器输出）构造流程 Source IR。"""
    wf = wf or {}
    wid = str(wf.get("workflowId") or "")
    li = wf.get("listInfo") or {}
    basic = wf.get("basic") or {}
    bs_data = ((basic.get("baseSet") or {}).get("response") or {}).get("data") or {}
    bs = bs_data.get("data") if isinstance(bs_data.get("data"), dict) else {}
    nodes_raw = wf.get("nodes") or []
    links_raw = wf.get("links") or []
    node_names = {str(n.get("nodeId")): n.get("nodeName") for n in nodes_raw}
    nodes = [_node_ir(n, i, wid) for i, n in enumerate(nodes_raw)]
    edges = [_edge_ir(l, i, wid, node_names) for i, l in enumerate(links_raw)]
    conditions = [{"edgeId": e["id"], "edgeName": e["name"], "conditionKey": e["conditionKey"], **e["condition"]}
                  for e in edges if e.get("condition")]
    versions = ((basic.get("versions") or {}).get("response") or {}).get("data")
    version_ir = []
    if isinstance(versions, list):
        version_ir = [{"versionId": v.get("versionId"), "isActive": v.get("isActive"), "workflowDesc": v.get("workflowDesc")} for v in versions if isinstance(v, dict)]
    relate = ((basic.get("relateForm") or {}).get("response") or {}).get("data") or {}
    org = ((basic.get("orgControl") or {}).get("response") or {}).get("data") or {}
    ref = ((basic.get("refInfo") or {}).get("response") or {}).get("data") or {}
    form_id = (relate or {}).get("formId") if isinstance(relate, dict) else None
    linked = li.get("linkedForms") or []
    if not form_id and linked and isinstance(linked[0], dict):
        form_id = linked[0].get("formId")
    raw_files = wf.get("rawFiles") or []
    node_type_counts: Dict[str, int] = {}
    for n in nodes:
        node_type_counts[n["typeName"]] = node_type_counts.get(n["typeName"], 0) + 1
    return {
        "irVersion": IR_VERSION,
        "documentType": "workflow",
        "generatedAt": now_iso(),
        "generator": GENERATOR,
        "identity": {
            "id": wid, "name": wf.get("workflowName") or li.get("name"),
            "categoryId": li.get("categoryId"), "categoryName": li.get("categoryName"),
            "status": li.get("status") or bs.get("status"), "statusText": li.get("statusText"),
            "isFree": li.get("isFree"), "description": li.get("desc") or bs.get("workflowDesc"),
        },
        "source": {"platform": "eteams", "module": "workflow-process", "designerVersion": "n/a",
                   "apiSet": "eteams workflow pathdef 只读接口集（见 api-registry.json）",
                   "evidenceRoot": "eteams-workflow-export/workflows/<workflowId>.json（聚合了逐接口原始响应）"},
        "versions": {"workflowVersions": version_ir, "activeVersionId": next((v["versionId"] for v in version_ir if v.get("isActive")), None)},
        "designerVersion": "n/a",
        "workflow": {
            "basic": {
                "workflowName": bs.get("workflowName") or wf.get("workflowName"), "workflowDesc": bs.get("workflowDesc"),
                "wfSymbol": bs.get("wfSymbol"), "relateFormMode": bs.get("relateFormMode"), "relateForm": bs.get("relateForm"),
                "isFree": bs.get("isFree"), "isLock": bs.get("isLock"), "status": bs.get("status"),
                "createClient": bs.get("createClient"), "createPcShow": bs.get("createPcShow"), "createMobileShow": bs.get("createMobileShow"),
                "workflowType": bs.get("workflowType") if not isinstance(bs.get("workflowType"), str) else bs.get("workflowType")[:400],
                "formIdField": bs.get("formId") if not isinstance(bs.get("formId"), str) else bs.get("formId")[:600],
            },
            "formBinding": {"mainFormId": str(form_id) if form_id else None, "linkedForms": linked,
                            "binding": binding, "relateFormMode": bs.get("relateFormMode")},
            "nodes": nodes,
            "edges": edges,
            "conditions": conditions,
            "orgControl": org if isinstance(org, dict) else None,
            "refInfo": ref if isinstance(ref, dict) else None,
            "judgeHasHistory": ((basic.get("judgeHasHistory") or {}).get("response") or {}).get("data"),
        },
        "capabilities": {
            "nodeCount": len(nodes), "edgeCount": len(edges), "conditionalEdgeCount": sum(1 for e in edges if e["flags"]["hasCondition"]),
            "nodeTypeCounts": node_type_counts,
            "participantGroupCount": sum(len(n["participants"]) for n in nodes),
            "participantRuleCount": sum(len(g["rules"]) for n in nodes for g in n["participants"]),
            "nodesWithFieldPermission": sum(1 for n in nodes if n.get("fieldPermission")),
        },
        "rawRefs": [{"kind": "workflow-export-aggregate", "ref": f"workflows/{wid}.json", "rawFiles": raw_files}],
        "extensions": {"eteams": {"collection": wf.get("collection"), "listInfo": li}},
        "verification": {"level": "sample_verified",
                         "basis": "由 66 个流程的只读接口原始响应聚合（getXml/getEditForm/getNodeSetForm/getOperatorGroupList/getLinkSetForm/getConditionList 等）解析。"},
    }


# ============================================================================ 文档自检（供 tests / validators 引用）
REQUIRED_FORM_IR_KEYS = ("irVersion", "documentType", "generatedAt", "generator", "identity", "source", "versions",
                         "designerVersion", "form", "capabilities", "rawRefs", "extensions", "verification")
REQUIRED_WORKFLOW_IR_KEYS = ("irVersion", "documentType", "generatedAt", "generator", "identity", "source", "versions",
                             "designerVersion", "workflow", "capabilities", "rawRefs", "extensions", "verification")
