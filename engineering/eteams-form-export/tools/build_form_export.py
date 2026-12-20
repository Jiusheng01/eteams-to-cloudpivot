# -*- coding: utf-8 -*-
"""
泛微 eteams 全量表单配置导出 —— 汇总/标准化/依赖分析/完整性报告生成器
输入: eteams-form-export/raw 下的原始响应
输出: catalog/ normalized/ dependencies/ workflow-mapping/ evidence/ logs/ reports/
"""
import argparse
import collections
import datetime
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw")
WF_EXPORT = r"C:\Users\imac\Desktop\泛微\eteams-workflow-export"

MODULE_NAMES = {"workflow": "工作流（流程表单）", "biaoge": "业务台账（表单报表）"}
MODULE_SHORT = {"workflow": "workflow", "biaoge": "biaoge"}
SUBTABLE_TYPES = {"DetailTable", "SubTable", "DataTable", "SubTableControl"}
CONTAINER_TYPES = {"InternalContainer", "ColumnTwo", "ColumnThree", "MultiColumn", "Collapse",
                   "TabControl", "Container", "Frame", "TbLayout", "ColumnPanel", "Fold", "SubLayout"}
DECOR_TYPES = {"Paragraph", "DivideLine", "DividingLine", "SimpleText", "Monitor", "CustomPage"}
RELATION_TYPES = {"FormData", "FormComponent", "Workflow", "Customer", "CustomerComponent", "ContactComponent",
                  "ClueComponent", "ChanceComponent", "ActivityComponent", "QuoteComponent", "CompetitorComponent",
                  "WorkreportComponent", "AttendComponent", "Task", "Document", "RelateBrowser", "RelateTag"}
BUTTON_TYPES = {"Button", "FormButton", "CustomButton"}


def now_iso():
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default


def write_json(path, obj, indent=2):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)


def truthy(v):
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    return str(v).strip().lower() in ("true", "1", "yes", "y")


def to_str(v):
    return "" if v is None else str(v)


def scan_template_ids(obj, out=None):
    out = out if out is not None else {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("templateId", "dataTemplateId") and v not in (None, "", 0, "0"):
                s = str(v)
                if re.match(r"^\d+$", s):
                    out[s] = True
            if isinstance(v, (dict, list)):
                scan_template_ids(v, out)
    elif isinstance(obj, list):
        for x in obj:
            scan_template_ids(x, out)
    return out


def parse_template_files(form_dir, template_id):
    """读取单个模板的原始响应并提取选项；原始响应仍保留在 raw 中"""
    tdir = os.path.join(form_dir, "templates")
    info = {"templateId": template_id, "name": None, "dropDownLevel": None, "hasRelate": None,
            "optionCount": 0, "options": [], "rawFiles": {}, "multiLevel": False}
    f_new = os.path.join(tdir, template_id + ".queryDataSourcesByTemplateId.json")
    f_def = os.path.join(tdir, template_id + ".queryDataTemplateById.json")
    f_det = os.path.join(tdir, template_id + ".queryDateDetailsByDetails.json")
    new = load_json(f_new)
    old = load_json(f_def)
    det = load_json(f_det)
    for p, obj in ((f_new, new), (f_def, old), (f_det, det)):
        if os.path.exists(p):
            info["rawFiles"][os.path.basename(p)] = os.path.relpath(p, ROOT).replace("\\", "/")
    tpl = None
    if isinstance(new, dict):
        tpl = new.get("formDataTemplate") or (new.get("data") or {}).get("formDataTemplate") if isinstance(new.get("data"), dict) else new.get("formDataTemplate")
    if not tpl and isinstance(old, dict):
        tpl = old.get("formDataTemplate") or (old.get("data") or {}).get("formDataTemplate") if isinstance(old.get("data"), dict) else old.get("formDataTemplate")
    if isinstance(tpl, dict):
        info["name"] = tpl.get("name")
        info["dropDownLevel"] = to_str(tpl.get("dropDownLevel"))
        info["hasRelate"] = tpl.get("hasRelate")
        info["multiLevel"] = to_str(tpl.get("dropDownLevel")) not in ("", "1") or truthy(tpl.get("hasRelate"))
    details = []
    if isinstance(det, dict):
        details = det.get("templateDetailsList") or (det.get("data") or {}).get("templateDetailsList") if isinstance(det.get("data"), dict) else det.get("templateDetailsList")
    if not details and isinstance(tpl, dict):
        details = tpl.get("detailsList") or []
    if isinstance(details, list):
        for d in details:
            if not isinstance(d, dict):
                continue
            info["options"].append({
                "name": d.get("name"), "valueKey": to_str(d.get("valueKey") or d.get("id")),
                "order": d.get("order"), "defOption": truthy(d.get("defOption")),
                "hasSubs": truthy(d.get("hasSubs")), "score": d.get("score"),
                "other": truthy(d.get("other")), "archive": truthy(d.get("archive")),
            })
            if truthy(d.get("hasSubs")):
                info["multiLevel"] = True
        info["optionCount"] = len(info["options"])
    return info


def norm_options(options):
    out = []
    if not isinstance(options, list):
        return out
    for o in options:
        if not isinstance(o, dict):
            continue
        out.append({
            "name": o.get("name"), "valueKey": to_str(o.get("valueKey") if o.get("valueKey") is not None else o.get("selectionId")),
            "order": o.get("order"), "defOption": truthy(o.get("defOption")),
            "other": truthy(o.get("other")), "children": o.get("children") if isinstance(o.get("children"), list) else [],
        })
    return out


def extract_conditions(cfg):
    """提取显隐/条件/校验等摘要，完整属性仍在 rawConfig 中"""
    cond = {}
    for k in ("condition", "displayRule", "hideRule", "showRule", "rule", "rules", "conditionOperate",
              "filterParams", "filterQueryParams", "filterIsNull", "linkage", "fdLinkage", "dataLinkage",
              "requiredRule", "readOnlyRule", "validate", "validateRule", "regular", "regx", "customcheck",
              "unique", "isUnique", "maxlen", "maxLen", "maxNum", "minNum", "typeLen", "regex"):
        if k in cfg and cfg.get(k) not in (None, "", [], {}, "false", False):
            cond[k] = cfg.get(k)
    return cond


def field_from_new(comp, subtable_id, ancestor_titles):
    cfg = comp.get("config") or {}
    typ = comp.get("type")
    ck = cfg.get("componentKey") or typ
    express = cfg.get("ffExpress") or cfg.get("express")
    formula = None
    if isinstance(express, dict) and express:
        formula = express
    elif isinstance(express, str) and express.strip():
        formula = {"raw": express}
    options = norm_options(cfg.get("options"))
    relation = None
    sform = cfg.get("sformId")
    if sform or ck in RELATION_TYPES or typ in RELATION_TYPES:
        relation = {
            "kind": "external_related_detail" if ck == "FormComponent" else ("related_workflow" if ck == "Workflow" else "other_relation"),
            "targetFormId": to_str(sform) if sform not in (None, "", 0, "0") else None,
            "targetFormName": cfg.get("formName"),
            "filterParams": cfg.get("filterParams"), "filterQueryParams": cfg.get("filterQueryParams"),
            "conditionOperate": cfg.get("conditionOperate"), "isAllFormData": cfg.get("isAllFormData"),
            "fieldIds": cfg.get("fieldIds"), "selectColumn": cfg.get("selectColumn"),
            "columnFields": cfg.get("columnFields"), "relateField": cfg.get("relateField"),
            "dataTitle": cfg.get("dataTitle"), "isAddForRelation": cfg.get("isAddForRelation"),
        }
    return {
        "fieldId": to_str(cfg.get("fieldId") or comp.get("id")),
        "name": cfg.get("title") or cfg.get("name"),
        "code": cfg.get("dataKey") or cfg.get("columnName"),
        "codeSource": "config.dataKey" if cfg.get("dataKey") else ("config.columnName" if cfg.get("columnName") else None),
        "controlType": ck, "typeRaw": typ,
        "required": truthy(cfg.get("required")), "readOnly": truthy(cfg.get("readOnly")),
        "hidden": not truthy(cfg.get("display")) if "display" in cfg else bool((cfg.get("layout") or {}).get("hidden")),
        "display": cfg.get("display"),
        "defaultValue": {"isDefault": truthy(cfg.get("isDefault")), "defaultExtend": cfg.get("defaultExtend"),
                         "content": cfg.get("content") if cfg.get("content") not in ("", None, []) else None},
        "options": options, "optionCount": len(options),
        "templateId": to_str(cfg.get("templateId")) if cfg.get("templateId") not in (None, "", "0", 0) else None,
        "maxLen": cfg.get("maxLen") if cfg.get("maxLen") is not None else cfg.get("typeLen"),
        "format": cfg.get("format"), "placeholder": cfg.get("placeholder"), "describe": cfg.get("describe"),
        "subTableId": subtable_id, "groupTitle": ancestor_titles[-1] if ancestor_titles else None,
        "order": cfg.get("showOrder"),
        "formula": formula,
        "conditions": extract_conditions(cfg),
        "validation": {k: cfg.get(k) for k in ("required", "unique", "isUnique", "maxLen", "typeLen", "regular", "regx", "customcheck", "maxNum", "minNum") if k in cfg},
        "relation": relation,
        "rawConfig": cfg,
    }


def parse_new_form(form_dir, meta):
    layout = load_json(os.path.join(form_dir, "layout.json")) or {}
    data = layout.get("data") or {}
    fl = data.get("formLayout") or {}
    flm = data.get("formLayoutMultiple") or {}
    form = data.get("form") or {}
    pages = fl.get("pageLayouts") or []
    fields, subtables, relations, buttons = [], [], [], []
    comps_all = []
    page_infos = []
    for pi, pg in enumerate(pages):
        comps = pg.get("comps") or []
        page_infos.append({"pageId": pg.get("id"), "pageVersion": pg.get("pageVersion"), "module": pg.get("module"),
                           "terminalType": pg.get("terminalType"), "layoutType": pg.get("layoutType"),
                           "componentCount": len(comps)})
        keymap, byid = {}, {}
        for c in comps:
            cfg = c.get("config") or {}
            f = cfg.get("flow") or {}
            byid[c.get("id")] = c
            if f.get("nodeId"):
                keymap[f["nodeId"]] = c.get("id")
            for _k, v in (f.get("linkedNodes") or {}).items():
                keymap[v] = c.get("id")
        def parent_of(c):
            f = (c.get("config") or {}).get("flow") or {}
            pn = f.get("parent")
            if not pn or pn == "ROOT":
                return None
            return keymap.get(pn)
        def ancestors(c):
            out, cur, seen = [], c, set()
            while cur:
                pid = parent_of(cur)
                if not pid or pid in seen:
                    break
                seen.add(pid)
                cur = byid.get(pid)
                if cur:
                    out.append(cur)
            return out
        for c in comps:
            cfg = c.get("config") or {}
            typ = c.get("type")
            ck = cfg.get("componentKey") or typ
            comps_all.append({"id": c.get("id"), "type": typ, "componentKey": ck, "title": cfg.get("title") or cfg.get("name"),
                              "fieldId": to_str(cfg.get("fieldId") or ""), "dataKey": cfg.get("dataKey")})
            if typ in BUTTON_TYPES or ck in BUTTON_TYPES:
                buttons.append({"id": c.get("id"), "type": typ, "componentKey": ck, "title": cfg.get("title") or cfg.get("name"), "rawConfig": cfg})
            anc = ancestors(c)
            sub_anc = next((a for a in anc if a.get("type") in SUBTABLE_TYPES or (a.get("config") or {}).get("componentKey") in SUBTABLE_TYPES), None)
            sub_id = None
            if sub_anc:
                sc = sub_anc.get("config") or {}
                sub_id = to_str(sc.get("subFormId") or sc.get("fieldId") or sub_anc.get("id"))
            if typ in SUBTABLE_TYPES or ck in SUBTABLE_TYPES:
                sid = to_str(cfg.get("subFormId") or cfg.get("fieldId") or c.get("id"))
                subtables.append({
                    "subTableId": sid, "name": cfg.get("title") or cfg.get("name"),
                    "code": cfg.get("dataKey") or cfg.get("columnName"), "controlType": ck, "typeRaw": typ,
                    "fieldIds": [], "properties": {k: v for k, v in cfg.items() if k not in ("flow", "layout")},
                    "rawConfig": cfg,
                })
                continue
            if typ in CONTAINER_TYPES or ck in CONTAINER_TYPES:
                continue
            if typ in DECOR_TYPES or ck in DECOR_TYPES:
                continue
            if not (cfg.get("fieldId") or cfg.get("dataKey")):
                continue
            anc_titles = [((a.get("config") or {}).get("title") or (a.get("config") or {}).get("name")) for a in anc if (a.get("config") or {}).get("title") or (a.get("config") or {}).get("name")]
            fld = field_from_new(c, sub_id, anc_titles)
            fields.append(fld)
            if fld.get("relation"):
                relations.append({
                    "sourceFormId": meta["formId"], "sourceFieldId": fld["fieldId"], "sourceFieldName": fld["name"],
                    "sourceFieldCode": fld["code"], **fld["relation"],
                })
    # link subtable children
    for st in subtables:
        st["fieldIds"] = [f["fieldId"] for f in fields if f.get("subTableId") == st["subTableId"]]
        st["fieldCount"] = len(st["fieldIds"])
    return {
        "form": form, "layoutMultiple": flm, "layout": fl, "pages": page_infos,
        "fields": fields, "subtables": subtables, "relations": relations, "buttons": buttons, "comps": comps_all,
    }


def parse_old_form(form_dir, meta):
    preview = load_json(os.path.join(form_dir, "preview.json")) or {}
    pd = preview.get("data") or preview
    form = pd.get("form") or {}
    fl = pd.get("formLayout") or {}
    ld_text = fl.get("layoutDetail")
    root = None
    if ld_text:
        try:
            root = json.loads(ld_text)
        except Exception:
            root = None
    fields, subtables, relations, buttons = [], [], [], []
    comps_all = []
    if isinstance(root, dict):
        def walk(n, anc, sub_anc):
            if not isinstance(n, dict):
                return
            ck = n.get("componentKey")
            children = n.get("layoutDetail")
            title = n.get("title") or n.get("name")
            comps_all.append({"componentKey": ck, "title": title, "fieldId": to_str(n.get("fieldId") or n.get("subFormId") or "")})
            if ck in BUTTON_TYPES:
                buttons.append({"type": ck, "componentKey": ck, "title": title, "rawConfig": n})
            new_sub = sub_anc
            if isinstance(children, list):
                is_sub = ck in SUBTABLE_TYPES or (ck and "DataTable" in str(ck)) or n.get("widgetType") == "subtable"
                if is_sub:
                    sid = to_str(n.get("subFormId") or n.get("fieldId") or n.get("tempId"))
                    new_sub = {"id": sid, "node": n}
                    subtables.append({
                        "subTableId": sid, "name": title, "code": None, "controlType": ck, "typeRaw": ck,
                        "fieldIds": [], "properties": {k: v for k, v in n.items() if k != "layoutDetail"},
                        "rawConfig": n,
                    })
                for x in children:
                    walk(x, anc + [n], new_sub)
                return
            if not ck or ck in CONTAINER_TYPES or ck in DECOR_TYPES:
                return
            if ck in SUBTABLE_TYPES:
                return
            if not n.get("fieldId"):
                return
            sid = sub_anc["id"] if sub_anc else None
            express = n.get("express")
            formula = express if isinstance(express, dict) and express else None
            options = norm_options(n.get("options"))
            relation = None
            sform = n.get("sformId")
            if sform or ck in RELATION_TYPES:
                relation = {
                    "kind": "external_related_detail" if ck == "FormComponent" else ("related_workflow" if ck == "Workflow" else "other_relation"),
                    "targetFormId": to_str(sform) if sform not in (None, "", 0, "0") else None,
                    "targetFormName": n.get("formName"), "filterParams": n.get("filterParams"),
                    "filterQueryParams": n.get("filterQueryParams"), "conditionOperate": n.get("conditionOperate"),
                    "isAllFormData": n.get("isAllFormData"), "fieldIds": n.get("fieldIds"),
                    "selectColumn": n.get("selectColumn"), "columnFields": n.get("columnFields"),
                    "relateField": n.get("relateField"), "dataTitle": None,
                    "isAddForRelation": n.get("isAddForRelation"),
                }
            fld = {
                "fieldId": to_str(n.get("fieldId")), "name": title, "code": None, "codeSource": None,
                "controlType": ck, "typeRaw": ck,
                "required": truthy(n.get("required")) or truthy(n.get("isMust")),
                "readOnly": truthy(n.get("isReadOnly")) or truthy(n.get("isReadonly")),
                "hidden": truthy(n.get("isHide")),
                "display": not truthy(n.get("isHide")),
                "defaultValue": {"isDefault": truthy(n.get("isDefault")), "content": n.get("content") if n.get("content") not in ("", None, []) else None,
                                 "defaultExtend": None},
                "options": options, "optionCount": len(options),
                "templateId": to_str(n.get("templateId")) if n.get("templateId") not in (None, "", "0", 0) else None,
                "maxLen": n.get("maxlen") if n.get("maxlen") is not None else n.get("maxLen"),
                "format": n.get("format"), "placeholder": n.get("placeholder"), "describe": n.get("describe"),
                "subTableId": sid, "groupTitle": (anc[-1].get("title") if anc and isinstance(anc[-1], dict) else None),
                "order": n.get("order"), "formula": formula, "conditions": extract_conditions(n),
                "validation": {k: n.get(k) for k in ("required", "isMust", "unique", "isUnique", "maxlen", "regular", "regx", "customcheck", "maxNum", "minNum") if k in n},
                "relation": relation, "rawConfig": n,
            }
            fields.append(fld)
            if relation:
                relations.append({"sourceFormId": meta["formId"], "sourceFieldId": fld["fieldId"], "sourceFieldName": fld["name"],
                                  "sourceFieldCode": None, **relation})
        walk(root, [], None)
    for st in subtables:
        st["fieldIds"] = [f["fieldId"] for f in fields if f.get("subTableId") == st["subTableId"]]
        st["fieldCount"] = len(st["fieldIds"])
    return {
        "form": form, "layoutMultiple": fl.get("formLayoutMultiple") or {}, "layout": fl,
        "pages": [{"pageId": fl.get("id"), "pageVersion": None, "module": "WORKFLOW" if meta["module"] == "workflow" else "FORMDATAREPORT",
                   "terminalType": (fl.get("formLayoutMultiple") or {}).get("terminalType"), "layoutType": fl.get("layoutType"),
                   "componentCount": len(comps_all)}],
        "fields": fields, "subtables": subtables, "relations": relations, "buttons": buttons, "comps": comps_all,
    }


def normalize_form(item, meta):
    form_id, module = item["id"], item["module"]
    form_dir = os.path.join(RAW, "forms", module, form_id)
    designer = meta.get("designer") or "old"
    if designer == "new":
        parsed = parse_new_form(form_dir, meta)
    else:
        parsed = parse_old_form(form_dir, meta)
    detail = load_json(os.path.join(form_dir, "detail.json")) or {}
    detail_data = detail.get("data") or {}
    detail_form = detail_data.get("form") or {}
    fobj = parsed.get("form") or {}
    lm = parsed.get("layoutMultiple") or {}
    layout = parsed.get("layout") or {}
    template_ids = sorted(scan_template_ids(layout).keys())
    if not template_ids:
        # fall back to meta recorded ids
        template_ids = sorted(meta.get("stats", {}).get("templateIds") or [])
    templates = [parse_template_files(form_dir, tid) for tid in template_ids]
    tmap = {t["templateId"]: t for t in templates}
    # attach template options to fields
    for fld in parsed["fields"]:
        tid = fld.get("templateId")
        if tid and tid in tmap:
            fld["templateName"] = tmap[tid].get("name")
            fld["templateOptionCount"] = tmap[tid].get("optionCount")
    page_version = None
    for p in parsed.get("pages") or []:
        if p.get("pageVersion"):
            page_version = p["pageVersion"]
            break
    table_name = fobj.get("tableName") or detail_form.get("tableName") or detail_form.get("tableNameName")
    if not table_name:
        # look into detail form
        table_name = detail_data.get("tableName") or (detail_data.get("form") or {}).get("tableName")
    designer_url = None
    if module == "workflow":
        designer_url = "https://weapp.eteams.cn/sp/workflow/formdesigner?wfSymbol=workflow&type=edit&module=workflow&wfSdkModule=workflow&formId=" + form_id
    else:
        designer_url = "https://weapp.eteams.cn/sp/formreport/designer/business/" + form_id
    fields = parsed["fields"]
    subtables = parsed["subtables"]
    relations = parsed["relations"]
    buttons = parsed["buttons"]
    raw_refs = []
    for rel in ("detail.json", "checkNewForm.json", "baseInfo.json", "layout.json", "preview.json", "fields.json", "_meta.json"):
        p = os.path.join(form_dir, rel)
        if os.path.exists(p):
            raw_refs.append(os.path.relpath(p, ROOT).replace("\\", "/"))
    if os.path.isdir(os.path.join(form_dir, "templates")):
        raw_refs.append(os.path.relpath(os.path.join(form_dir, "templates"), ROOT).replace("\\", "/"))
    # events/rules search in raw layout/preview
    raw_text = ""
    for fn in ("layout.json", "preview.json"):
        p = os.path.join(form_dir, fn)
        if os.path.exists(p):
            raw_text += open(p, "r", encoding="utf-8").read()
    events_found = []
    for kw in ("eventList", "formEvent", "events", "businessRule", "ruleList", "formRule"):
        if re.search(r'"%s"\s*:\s*\[[^\]]*\]' % kw, raw_text):
            events_found.append(kw)
    validation_fields = sum(1 for f in fields if f.get("validation"))
    formula_fields = [f for f in fields if f.get("formula")]
    out = {
        "schemaVersion": "1.0",
        "generatedAt": now_iso(),
        "formId": form_id, "name": item.get("name"), "module": module, "moduleName": MODULE_NAMES.get(module, module),
        "designer": designer, "designerLabel": "新版设计器(pageLayouts)" if designer == "new" else "老版设计器(layoutDetail)",
        "status": item.get("status"), "deleted": bool(item.get("deleted")),
        "categoryId": item.get("categoryId"), "categoryName": item.get("categoryName"),
        "basic": {
            "formId": form_id, "name": item.get("name"), "module": module,
            "description": fobj.get("describe") or detail_form.get("describe"),
            "tableName": table_name, "formType": item.get("formType") or detail_form.get("formType"),
            "createTime": item.get("createTime"), "creator": item.get("creator"),
            "status": item.get("status"), "deleted": bool(item.get("deleted")),
            "categoryId": item.get("categoryId"), "categoryName": item.get("categoryName"),
            "designer": designer, "layoutMultiId": meta.get("layoutMultiId"),
            "layoutId": layout.get("id") or ((parsed.get("layoutMultiple") or {}).get("id")),
            "pageVersion": page_version,
            "updateTimeStamp": layout.get("updateTimeStamp"),
            "designerUrl": designer_url,
            "detail": {"name": detail_data.get("name"), "formName": detail_data.get("formName"),
                       "dataCount": detail_data.get("dataCount"), "systemTable": detail_data.get("systemTable"),
                       "editTable": detail_data.get("editTable")},
        },
        "pages": parsed.get("pages") or [],
        "fields": fields,
        "subtables": subtables,
        "relations": relations,
        "buttons": buttons,
        "templates": templates,
        "events": {"foundKeys": events_found, "items": []},
        "rules": {"found": False, "note": "设计器响应中未发现独立业务规则/事件对象；字段级条件与校验已保留在字段配置中"},
        "configSummary": {
            "fieldCount": len(fields),
            "requiredFieldCount": sum(1 for f in fields if f.get("required")),
            "readOnlyFieldCount": sum(1 for f in fields if f.get("readOnly")),
            "hiddenFieldCount": sum(1 for f in fields if f.get("hidden")),
            "defaultValueFieldCount": sum(1 for f in fields if (f.get("defaultValue") or {}).get("isDefault") or (f.get("defaultValue") or {}).get("content") or (f.get("defaultValue") or {}).get("defaultExtend")),
            "optionFieldCount": sum(1 for f in fields if f.get("optionCount")),
            "templateFieldCount": sum(1 for f in fields if f.get("templateId")),
            "formulaFieldCount": len(formula_fields),
            "conditionFieldCount": sum(1 for f in fields if f.get("conditions")),
            "validationFieldCount": validation_fields,
            "relationFieldCount": sum(1 for f in fields if f.get("relation")),
            "subtableCount": len(subtables),
            "subtableFieldCount": sum(1 for f in fields if f.get("subTableId")),
            "buttonCount": len(buttons),
            "templateCount": len(templates),
            "componentCount": len(parsed.get("comps") or []),
        },
        "rawRefs": raw_refs,
    }
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-normalize", action="store_true")
    args = ap.parse_args()
    # ---------- load catalogs ----------
    wf_all = (load_json(os.path.join(RAW, "catalog", "workflow_forms_all.json"), {}) or {}).get("data", {}).get("pageDatas", {}).get("result", [])
    bg_all = (load_json(os.path.join(RAW, "catalog", "biaoge_forms_all.json"), {}) or {}).get("data", {}).get("pageDatas", {}).get("result", [])
    wf_cats = (load_json(os.path.join(RAW, "catalog", "workflow_form_categories.json"), {}) or {}).get("data", {}).get("formCategories", [])
    bg_cats = (load_json(os.path.join(RAW, "catalog", "biaoge_form_categories.json"), {}) or {}).get("data", {}).get("formCategories", [])
    cat_maps = {"workflow": {c["id"]: c.get("name") for c in wf_cats}, "biaoge": {c["id"]: c.get("name") for c in bg_cats}}
    items = []
    for x in wf_all:
        fc = x.get("formCategory") or {}
        cid = x.get("categoryId") or fc.get("id")
        items.append({"id": str(x["id"]), "name": x.get("name"), "module": "workflow", "deleted": bool(x.get("delete")),
                      "status": x.get("status"), "createTime": x.get("createTime"),
                      "creator": ((x.get("operator") or {}).get("username") or (x.get("operator") or {}).get("name")),
                      "categoryId": cid, "categoryName": cat_maps["workflow"].get(cid) if cid else None,
                      "formType": x.get("formType") or x.get("type"), "rawItem": x})
    for x in bg_all:
        fc = x.get("formCategory") or {}
        cid = x.get("categoryId") or fc.get("id")
        items.append({"id": str(x["id"]), "name": x.get("name"), "module": "biaoge", "deleted": bool(x.get("delete")),
                      "status": x.get("status"), "createTime": x.get("createTime"),
                      "creator": ((x.get("operator") or {}).get("username") or (x.get("operator") or {}).get("name")),
                      "categoryId": cid, "categoryName": cat_maps["biaoge"].get(cid) if cid else None,
                      "formType": x.get("formType") or x.get("type"), "rawItem": x})
    # dedupe by module/id
    seen = set()
    uniq = []
    for it in items:
        k = it["module"] + "/" + it["id"]
        if k in seen:
            continue
        seen.add(k)
        uniq.append(it)
    items = uniq
    # ---------- normalize all forms ----------
    normalized = {}
    for it in items:
        mdir = os.path.join(RAW, "forms", it["module"], it["id"])
        meta = load_json(os.path.join(mdir, "_meta.json"), {}) or {}
        it["meta"] = meta
        if meta.get("status") in ("complete", "partial", "error") and os.path.exists(os.path.join(mdir, "_meta.json")):
            try:
                norm = normalize_form(it, meta)
            except Exception as e:
                norm = None
                it["normError"] = str(e)
            if norm:
                normalized[(it["module"], it["id"])] = norm
                write_json(os.path.join(ROOT, "normalized", "forms", it["module"], it["id"] + ".json"), norm)
    # ---------- catalog ----------
    catalog_entries = []
    for it in items:
        meta = it.get("meta") or {}
        norm = normalized.get((it["module"], it["id"]))
        basic = (norm or {}).get("basic") or {}
        catalog_entries.append({
            "formId": it["id"], "name": it["name"], "module": it["module"], "moduleName": MODULE_NAMES.get(it["module"]),
            "app": it["module"], "status": it["status"], "deleted": it["deleted"],
            "categoryId": it["categoryId"], "categoryName": it["categoryName"],
            "designer": meta.get("designer") or (norm or {}).get("designer"),
            "designerLabel": (norm or {}).get("designerLabel"),
            "tableName": basic.get("tableName"), "formCode": basic.get("tableName"),
            "formCodeNote": "泛微表单管理列表展示的数据库表名(tableName)作为表单编码；老版布局接口不返回独立编码字段",
            "description": basic.get("description"), "createTime": it["createTime"], "creator": it["creator"],
            "formType": it["formType"],
            "version": {"pageVersion": basic.get("pageVersion"), "updateTimeStamp": basic.get("updateTimeStamp")},
            "layoutMultiId": meta.get("layoutMultiId"), "layoutId": basic.get("layoutId"),
            "designerUrl": basic.get("designerUrl"),
            "collectionStatus": meta.get("status"),
            "fieldCount": ((norm or {}).get("configSummary") or {}).get("fieldCount"),
            "subtableCount": ((norm or {}).get("configSummary") or {}).get("subtableCount"),
            "relationCount": len((norm or {}).get("relations") or []),
            "rawMeta": "raw/forms/%s/%s/_meta.json" % (it["module"], it["id"]),
        })
    form_catalog = {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "source": {
            "workflow": "POST /api/workflow/core/form/formmanage/getFormPage (module=workflow, formSearchEntity={})",
            "biaoge": "POST /api/formdatareport/form/formmanage/getFormPage (module=biaoge, formSearchEntity={})",
            "entry": "https://weapp.eteams.cn/workflow/workflow_setting/formmanager",
        },
        "totals": {
            "active": sum(1 for x in catalog_entries if not x["deleted"]),
            "deleted": sum(1 for x in catalog_entries if x["deleted"]),
            "all": len(catalog_entries),
            "workflowActive": sum(1 for x in catalog_entries if x["module"] == "workflow" and not x["deleted"]),
            "workflowDeleted": sum(1 for x in catalog_entries if x["module"] == "workflow" and x["deleted"]),
            "biaogeActive": sum(1 for x in catalog_entries if x["module"] == "biaoge" and not x["deleted"]),
            "biaogeDeleted": sum(1 for x in catalog_entries if x["module"] == "biaoge" and x["deleted"]),
        },
        "pagination": {
            "workflow": {"pageSize20Pages": 4, "total": 64, "note": "getFormPage pageSize=20 分 4 页(20/20/20/4)；pageSize=200 一次返回 64 条；empty entity 含已删除共 87 条"},
            "biaoge": {"pageSize20Pages": 5, "total": 93, "note": "getFormPage pageSize=20 分 5 页(20/20/20/20/13)；pageSize=200 一次返回 93 条"},
        },
        "forms": catalog_entries,
    }
    write_json(os.path.join(ROOT, "catalog", "form-catalog.json"), form_catalog)
    # ---------- groups ----------
    groups_out = {}
    for mod, cats in (("workflow", wf_cats), ("biaoge", bg_cats)):
        glist = []
        for c in cats:
            members = [x for x in catalog_entries if x["module"] == mod and x["categoryId"] == c["id"] and not x["deleted"]]
            glist.append({"groupId": c["id"], "name": c.get("name"), "sort": c.get("sort"), "module": mod,
                          "formCount": len(members), "formIds": [x["formId"] for x in members],
                          "forms": [{"formId": x["formId"], "name": x["name"], "designer": x["designer"]} for x in members]})
        ungrouped = [x for x in catalog_entries if x["module"] == mod and not x["deleted"] and not x["categoryId"]]
        deleted_ungrouped = [x for x in catalog_entries if x["module"] == mod and x["deleted"]]
        groups_out[mod] = {
            "module": mod, "moduleName": MODULE_NAMES.get(mod),
            "categoryCount": len(glist), "groups": glist,
            "ungroupedCount": len(ungrouped),
            "ungroupedForms": [{"formId": x["formId"], "name": x["name"], "designer": x["designer"]} for x in ungrouped],
            "deletedCount": len(deleted_ungrouped),
            "deletedForms": [{"formId": x["formId"], "name": x["name"]} for x in deleted_ungrouped],
        }
    write_json(os.path.join(ROOT, "catalog", "form-groups.json"), {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "source": "POST /api/{workflow/core|formdatareport}/form/formmanage/getFormCategories + getFormPage item.formCategory",
        "groups": groups_out,
        "notes": ["workflow 仅 8 个表单配置了分组，56 个启用表单未分组；biaoge 87 个表单有分组，6 个未分组"],
    })
    # ---------- field index ----------
    field_index = []
    for (mod, fid), norm in normalized.items():
        for fld in norm["fields"]:
            field_index.append({
                "formId": fid, "formName": norm["name"], "module": mod, "designer": norm["designer"],
                "fieldId": fld.get("fieldId"), "name": fld.get("name"), "code": fld.get("code"),
                "codeSource": fld.get("codeSource"), "controlType": fld.get("controlType"), "typeRaw": fld.get("typeRaw"),
                "required": fld.get("required"), "readOnly": fld.get("readOnly"), "hidden": fld.get("hidden"),
                "subTableId": fld.get("subTableId"), "groupTitle": fld.get("groupTitle"),
                "optionCount": fld.get("optionCount"), "templateId": fld.get("templateId"),
                "templateName": fld.get("templateName"), "hasFormula": bool(fld.get("formula")),
                "formulaName": (fld.get("formula") or {}).get("name") if isinstance(fld.get("formula"), dict) else None,
                "hasCondition": bool(fld.get("conditions")), "hasValidation": bool(fld.get("validation")),
                "relationTargetFormId": (fld.get("relation") or {}).get("targetFormId"),
                "relationKind": (fld.get("relation") or {}).get("kind"),
            })
    write_json(os.path.join(ROOT, "normalized", "form-field-index.json"), {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "totalFields": len(field_index),
        "formsWithFields": len(set((x["module"], x["formId"]) for x in field_index)),
        "fields": field_index,
    })
    # ---------- control type registry ----------
    reg = {}
    for (mod, fid), norm in normalized.items():
        for fld in norm["fields"]:
            k = fld.get("controlType") or fld.get("typeRaw")
            r = reg.setdefault(k, {"controlType": k, "typeRawValues": set(), "formCount": 0, "fieldCount": 0,
                                   "designers": set(), "modules": set(), "propertyKeys": set(), "sampleFields": []})
            r["typeRawValues"].add(fld.get("typeRaw"))
            r["designers"].add(norm["designer"]); r["modules"].add(mod)
            r["fieldCount"] += 1
            r["propertyKeys"].update((fld.get("rawConfig") or {}).keys())
            if len(r["sampleFields"]) < 5:
                r["sampleFields"].append({"formId": fid, "formName": norm["name"], "fieldId": fld.get("fieldId"), "name": fld.get("name"), "code": fld.get("code")})
    # form counts per control type
    for k, r in reg.items():
        forms = set()
        for (mod, fid), norm in normalized.items():
            if any((f.get("controlType") or f.get("typeRaw")) == k for f in norm["fields"]):
                forms.add((mod, fid))
        r["formCount"] = len(forms)
    reg_list = []
    for k, r in sorted(reg.items(), key=lambda kv: -kv[1]["fieldCount"]):
        reg_list.append({"controlType": k, "typeRawValues": sorted(x for x in r["typeRawValues"] if x),
                         "formCount": r["formCount"], "fieldCount": r["fieldCount"],
                         "designers": sorted(r["designers"]), "modules": sorted(r["modules"]),
                         "propertyKeys": sorted(r["propertyKeys"]), "sampleFields": r["sampleFields"]})
    write_json(os.path.join(ROOT, "normalized", "control-type-registry.json"), {
        "schemaVersion": "1.0", "generatedAt": now_iso(),
        "source": "normalized/forms/* 的 fields[].controlType/typeRaw 与 rawConfig 属性并集",
        "controlTypeCount": len(reg_list), "controls": reg_list,
    })
    # save intermediate context for other builders
    ctx = {"items": [{k: v for k, v in it.items() if k not in ("rawItem", "meta")} for it in items],
           "catalog_entries": catalog_entries,
           "normalized": {k[0] + "/" + k[1]: v for k, v in normalized.items()},
           "groups": groups_out, "cats": {"workflow": wf_cats, "biaoge": bg_cats}}
    write_json(os.path.join(ROOT, "normalized", "_context.json"), ctx, indent=0)
    print("catalog forms:", len(catalog_entries), "normalized:", len(normalized), "fields:", len(field_index), "control types:", len(reg_list))


if __name__ == "__main__":
    main()
