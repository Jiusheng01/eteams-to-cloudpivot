# -*- coding: utf-8 -*-
"""标准化 JSON 生成：把采集到的原始响应解析为统一的 eteams 标准化模型（normalized v1.1）。

继承并改进自 eteams-form-export/tools/build_form_export.py 的 parse_new_form / parse_old_form /
normalize_form：
  - 输入改为“原始响应字典（raw bundle）”，离线（已有 raw 目录）与在线（网关采集）共用同一解析器；
  - 新版：保留 ffExpress/express 公式引用（含字符串化字典的容错解析）、SubTableControl 关联明细面板
    （dataset/filter/tableField/eventGroup）、DataTable 内嵌子表、eventGroup 与 topOperatBtns 事件；
  - 老版：保留 express 正文（formula/parameters）、SubTableControl 关联明细面板（此前被丢弃）、
    DataTable 内嵌子表、condition 等字段级条件；
  - 输出字段与旧 normalized 向后兼容，并新增 relatedPanels / formulas / validations / linkages /
    events(items) / designerVersion / evidence 等。
"""
from __future__ import annotations

import ast
import datetime
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from . import config as C

SCHEMA_VERSION = "1.1"


# ----------------------------------------------------------------------------- 基础工具
def now_iso() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def truthy(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    return str(v).strip().lower() in ("true", "1", "yes", "y")


def to_str(v: Any) -> str:
    return "" if v is None else str(v)


def load_json(path, default=None):
    p = Path(path)
    if not p.exists():
        return default
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, obj, indent=2):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)


def _maybe_literal(v: Any):
    """某些新版字段的 express 是 Python 字典的字符串形式（"{'name': ..., 'id': ...}"），尽量还原为 dict。"""
    if isinstance(v, str):
        s = v.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                out = ast.literal_eval(s)
                if isinstance(out, dict):
                    return out
            except Exception:
                pass
    return v


def _title_of(cfg: dict, fallback=None):
    t = cfg.get("title") if isinstance(cfg, dict) else None
    if isinstance(t, dict):
        return t.get("nameAlias") or t.get("value") or t.get("name") or fallback
    if t:
        return t
    n = cfg.get("name") if isinstance(cfg, dict) else None
    return n or fallback


# ----------------------------------------------------------------------------- 选项 / 模板
def norm_options(options: Any) -> List[dict]:
    out: List[dict] = []
    if not isinstance(options, list):
        return out
    for o in options:
        if not isinstance(o, dict):
            continue
        vk = o.get("valueKey") if o.get("valueKey") is not None else o.get("selectionId")
        if vk is None:
            vk = o.get("id")
        children = o.get("children") if isinstance(o.get("children"), list) else []
        rec = {
            "name": o.get("name"),
            "valueKey": to_str(vk),
            "order": o.get("order"),
            "defOption": truthy(o.get("defOption")),
            "other": truthy(o.get("other")),
            "children": norm_options(children) if children else [],
        }
        out.append(rec)
    return out


def scan_template_ids(obj: Any, out: Optional[dict] = None) -> dict:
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


def _pick_tpl(*objs):
    """从若干候选响应里找到 formDataTemplate 对象。"""
    for o in objs:
        if not isinstance(o, dict):
            continue
        tpl = o.get("formDataTemplate")
        if not tpl and isinstance(o.get("data"), dict):
            tpl = o["data"].get("formDataTemplate")
        if isinstance(tpl, dict):
            return tpl
    return None


def parse_template(responds: Optional[dict], template_id: str) -> dict:
    """responds: {'queryDataSourcesByTemplateId': json, 'queryDataTemplateById': json, 'queryDateDetailsByDetails': json}"""
    responds = responds or {}
    new = responds.get("queryDataSourcesByTemplateId")
    old = responds.get("queryDataTemplateById")
    det = responds.get("queryDateDetailsByDetails")
    info = {
        "templateId": template_id, "name": None, "dropDownLevel": None, "hasRelate": None,
        "optionCount": 0, "options": [], "rawFiles": sorted(responds.keys()), "multiLevel": False,
        "source": "data_source_template", "raw": {k: v for k, v in responds.items() if v is not None},
    }
    tpl = _pick_tpl(new, old)
    if isinstance(tpl, dict):
        info["name"] = tpl.get("name")
        info["dropDownLevel"] = to_str(tpl.get("dropDownLevel"))
        info["hasRelate"] = tpl.get("hasRelate")
        info["multiLevel"] = to_str(tpl.get("dropDownLevel")) not in ("", "1") or truthy(tpl.get("hasRelate"))
    details = None
    if isinstance(det, dict):
        details = det.get("templateDetailsList")
        if not details and isinstance(det.get("data"), dict):
            details = det["data"].get("templateDetailsList")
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


# ----------------------------------------------------------------------------- 条件 / 校验 / 公式
CONDITION_KEYS = (
    "condition", "conditionControl", "conditionOperate", "displayRule", "hideRule", "showRule",
    "requiredRule", "readOnlyRule", "linkage", "fdLinkage", "dataLinkage", "filterIsNull",
)
VALIDATION_KEYS = ("required", "isMust", "unique", "isUnique", "maxLen", "maxlen", "maxlength", "typeLen",
                   "regular", "regx", "regex", "customcheck", "maxNum", "minNum", "min", "max", "format")
FORMULA_KEYS = ("ffExpress", "express")


def extract_conditions(cfg: dict) -> dict:
    """字段级显隐/联动/过滤条件（不含普通校验属性；校验单独进入 validation）。"""
    cond = {}
    for k in CONDITION_KEYS + ("filterParams", "filterQueryParams"):
        if k in cfg and cfg.get(k) not in (None, "", [], {}, "false", False):
            cond[k] = cfg.get(k)
    return cond


def _meaningful(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, (dict, list)):
        return len(v) > 0
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    return s not in ("", "false", "0", "none")


def extract_validation(cfg: dict) -> dict:
    out = {}
    for k in VALIDATION_KEYS:
        if k in cfg and _meaningful(cfg.get(k)):
            out[k] = cfg.get(k)
    return out


def classify_formula(express: Any, designer: str) -> Optional[dict]:
    """把新旧设计器的公式表达归一为 {name,id,expressionText,bodyAvailable,parameters,...}。"""
    if express in (None, "", {}, []):
        return None
    express = _maybe_literal(express)
    if isinstance(express, str):
        if not express.strip():
            return None
        return {"name": None, "id": None, "expressionText": express, "bodyAvailable": True,
                "parameters": [], "raw": express, "refOnly": False}
    if not isinstance(express, dict):
        return None
    formula_text = express.get("formula") if isinstance(express.get("formula"), str) else None
    params = express.get("parameters") if isinstance(express.get("parameters"), list) else []
    return {
        "name": express.get("name"),
        "id": to_str(express.get("id")) if express.get("id") not in (None, "") else None,
        "expressionText": formula_text,
        "bodyAvailable": formula_text is not None,
        "excute": express.get("excute"),
        "parameters": params,
        "parameterCount": len(params),
        "raw": express,
        "refOnly": formula_text is None and not params,
    }


def _formula_from_cfg(cfg: dict, designer: str) -> Optional[dict]:
    # 新版优先 ffExpress；老版只有 express；新版部分老组件用 express（可能是字符串化字典）
    for k in FORMULA_KEYS:
        v = cfg.get(k)
        if v not in (None, "", {}, []):
            f = classify_formula(v, designer)
            if f:
                f["declaredIn"] = k
                return f
    return None


# ----------------------------------------------------------------------------- 关系
def relation_from_cfg(ck: str, cfg: dict) -> Optional[dict]:
    sform = cfg.get("sformId")
    if not (sform or ck in C.RELATION_TYPES):
        return None
    kind = C.RELATION_KIND.get(ck, "other_relation")
    target = to_str(sform) if sform not in (None, "", 0, "0") else None
    return {
        "kind": kind,
        "targetFormId": target,
        "targetFormName": cfg.get("formName"),
        "filterParams": cfg.get("filterParams"),
        "filterQueryParams": cfg.get("filterQueryParams"),
        "conditionOperate": cfg.get("conditionOperate"),
        "isAllFormData": cfg.get("isAllFormData"),
        "fieldIds": cfg.get("fieldIds"),
        "selectColumn": cfg.get("selectColumn"),
        "columnFields": cfg.get("columnFields"),
        "relateField": cfg.get("relateField"),
        "dataTitle": cfg.get("dataTitle"),
        "isAddForRelation": cfg.get("isAddForRelation"),
        "widgetType": cfg.get("widgetType"),
        "relateMultiple": cfg.get("relateMultiple"),
    }


# ----------------------------------------------------------------------------- 事件采集
EVENT_KEYS = ("eventGroup", "event", "events")


def harvest_events(cfg: dict, comp_id: str, owner_title: str, control_type: str) -> List[dict]:
    """从组件配置中提取事件触发器（如 SubTableControl 的 单击每一条数据 → 打开流程详情）。仅记录结构，保留原始配置。"""
    out: List[dict] = []
    eg = cfg.get("eventGroup")
    if isinstance(eg, list) and eg:
        for g in eg:
            if isinstance(g, list):
                for trig in g:
                    if isinstance(trig, dict):
                        out.append(_event_record(trig, comp_id, owner_title, control_type, "config.eventGroup"))
            elif isinstance(g, dict):
                out.append(_event_record(g, comp_id, owner_title, control_type, "config.eventGroup"))
    # 其它路径（如 topOperatBtns.btns[].event.value）里的事件：保留路径与原始值
    for path, val in _find_nested_events(cfg, "", skip_top=("eventGroup",)):
        out.append({"triggerType": None, "triggerName": None, "sourcePath": path, "componentId": comp_id,
                    "ownerTitle": owner_title, "controlType": control_type, "actions": [], "raw": val})
    return out


def _event_record(trig: dict, comp_id: str, owner_title: str, control_type: str, source: str) -> dict:
    actions = []
    for ev in trig.get("events") or []:
        if not isinstance(ev, dict):
            continue
        li = ev.get("linkInfo") if isinstance(ev.get("linkInfo"), dict) else {}
        page = li.get("page") if isinstance(li.get("page"), dict) else {}
        actions.append({
            "actionType": ev.get("type"), "actionId": ev.get("id"),
            "targetPage": {k: page.get(k) for k in ("pageId", "pageName", "pageType", "openMode")} if page else None,
            "openMode": li.get("openMode"),
            "params": li.get("params"),
            "raw": ev,
        })
    return {
        "triggerType": trig.get("type"), "triggerName": trig.get("name"), "triggerId": trig.get("id"),
        "componentId": comp_id, "ownerTitle": owner_title, "controlType": control_type,
        "source": source, "actions": actions, "raw": trig,
    }


def _find_nested_events(obj: Any, path: str, skip_top: Iterable[str] = ()) -> List[tuple]:
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if path == "" and k in skip_top:
                continue
            p = f"{path}.{k}" if path else k
            if k in ("event", "events") and isinstance(v, (dict, list)) and v:
                out.append((p, v))
            elif isinstance(v, (dict, list)):
                out.extend(_find_nested_events(v, p))
    elif isinstance(obj, list):
        for i, x in enumerate(obj):
            if isinstance(x, (dict, list)):
                out.extend(_find_nested_events(x, f"{path}[{i}]"))
    return out[:20]


# ----------------------------------------------------------------------------- 新版设计器解析
def parse_new_form(raw: dict, meta: dict) -> dict:
    layout = (raw.get("layout") or {})
    data = layout.get("data") or {}
    fl = data.get("formLayout") or {}
    flm = data.get("formLayoutMultiple") or {}
    form = data.get("form") or {}
    pages_raw = fl.get("pageLayouts") or []
    fields: List[dict] = []
    subtables: List[dict] = []
    related_panels: List[dict] = []
    relations: List[dict] = []
    buttons: List[dict] = []
    events: List[dict] = []
    comps_all: List[dict] = []
    page_infos: List[dict] = []

    for pg in pages_raw:
        comps = pg.get("comps") or []
        page_infos.append({
            "pageId": pg.get("id"), "pageVersion": pg.get("pageVersion"), "module": pg.get("module"),
            "terminalType": pg.get("terminalType"), "layoutType": pg.get("layoutType"),
            "componentCount": len(comps), "ecodeId": pg.get("ecodeId"), "sourceCode": pg.get("sourceCode"),
        })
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
            title = _title_of(cfg, typ)
            comps_all.append({"id": c.get("id"), "type": typ, "componentKey": ck, "title": title,
                              "fieldId": to_str(cfg.get("fieldId") or ""), "dataKey": cfg.get("dataKey")})
            if typ in C.BUTTON_TYPES or ck in C.BUTTON_TYPES:
                buttons.append({"id": c.get("id"), "type": typ, "componentKey": ck, "title": title, "rawConfig": cfg})
                continue

            # 1) 内嵌子表 DataTable / DetailTable
            if typ in ("DetailTable", "DataTable") or ck in C.NEW_EMBEDDED_SUBTABLE_COMPONENT_KEYS:
                sid = to_str(cfg.get("subFormId") or cfg.get("fieldId") or c.get("id"))
                subtables.append({
                    "subTableId": sid, "name": title, "code": cfg.get("dataKey") or cfg.get("tableName"),
                    "controlType": ck, "typeRaw": typ, "subtableKind": "embedded",
                    "componentId": c.get("id"), "fieldIds": [], "fieldCount": 0,
                    "properties": {k: v for k, v in cfg.items() if k not in ("flow", "layout", "layoutDetail", "thArray")},
                    "columns": cfg.get("thArray") or [], "rawConfig": cfg,
                })
                continue

            # 2) 关联明细面板 SubTableControl（dataset 指向外部表单/数据集）
            if ck in C.NEW_RELATED_PANEL_COMPONENT_KEYS or typ == "SubTable":
                ds = cfg.get("dataset") if isinstance(cfg.get("dataset"), dict) else {}
                target_id = to_str(ds.get("id") or cfg.get("sformId") or cfg.get("formId") or "") or None
                target_name = ds.get("text") or cfg.get("formName")
                ds_fields = []
                for fld in cfg.get("field") or []:
                    if isinstance(fld, dict):
                        ds_fields.append({"id": fld.get("id"), "name": fld.get("name") or fld.get("text"),
                                          "text": fld.get("text") or fld.get("name"), "type": fld.get("type") or fld.get("compType"),
                                          "mainField": fld.get("mainField")})
                panel = {
                    "panelId": to_str(cfg.get("fieldId") or c.get("id")), "componentId": c.get("id"),
                    "name": title, "controlType": ck, "typeRaw": typ, "subtableKind": "related_panel",
                    "targetFormId": target_id, "targetFormName": target_name,
                    "dataset": {"id": target_id, "text": target_name, "type": ds.get("type"), "module": ds.get("module"),
                                "groupId": ds.get("groupId"), "usage": ds.get("usage")} if ds else None,
                    "filter": cfg.get("filter"), "searchConditions": cfg.get("searchConditions"),
                    "mode": cfg.get("mode"), "pageMode": cfg.get("pageMode"), "pageSize": cfg.get("pageSize"),
                    "tableField": cfg.get("tableField") or [], "datasetFields": ds_fields,
                    "eventGroup": cfg.get("eventGroup"), "rawConfig": cfg,
                }
                related_panels.append(panel)
                # 兼容旧 normalized：subtable 计数包含关联明细面板
                subtables.append({
                    "subTableId": panel["panelId"], "name": title, "code": None, "controlType": ck, "typeRaw": typ,
                    "subtableKind": "related_panel", "componentId": c.get("id"), "fieldIds": [], "fieldCount": 0,
                    "targetFormId": target_id, "targetFormName": target_name, "rawConfig": cfg,
                })
                relations.append({
                    "sourceFormId": meta.get("formId"), "sourceFieldId": panel["panelId"], "sourceFieldName": title,
                    "sourceFieldCode": None, "kind": "external_related_detail_panel",
                    "targetFormId": target_id, "targetFormName": target_name,
                    "filterParams": cfg.get("filter"), "filterQueryParams": None, "conditionOperate": None,
                    "isAllFormData": None, "fieldIds": [x.get("id") for x in ds_fields if x.get("id")],
                    "selectColumn": None, "columnFields": cfg.get("tableField"), "relateField": None,
                    "dataTitle": None, "isAddForRelation": None, "collectionName": ds.get("text"),
                })
                events.extend(harvest_events(cfg, to_str(c.get("id")), title, ck))
                continue

            if typ in C.CONTAINER_TYPES or ck in C.CONTAINER_TYPES:
                continue
            if typ in C.DECOR_TYPES or ck in C.DECOR_TYPES:
                continue
            if not (cfg.get("fieldId") or cfg.get("dataKey")):
                continue

            anc = ancestors(c)
            sub_anc = next((a for a in anc if a.get("type") in ("DetailTable", "DataTable")
                            or (a.get("config") or {}).get("componentKey") in C.NEW_EMBEDDED_SUBTABLE_COMPONENT_KEYS), None)
            sub_id = None
            if sub_anc:
                sc = sub_anc.get("config") or {}
                sub_id = to_str(sc.get("subFormId") or sc.get("fieldId") or sub_anc.get("id"))
            anc_titles = [_title_of(a.get("config") or {}, a.get("type")) for a in anc]
            anc_titles = [t for t in anc_titles if t]
            fld = _field_from_new(c, cfg, typ, ck, sub_id, anc_titles)
            fields.append(fld)
            if fld.get("relation"):
                relations.append({"sourceFormId": meta.get("formId"), "sourceFieldId": fld["fieldId"],
                                  "sourceFieldName": fld["name"], "sourceFieldCode": fld["code"], **fld["relation"]})
            ev = harvest_events(cfg, to_str(c.get("id")), fld["name"], ck)
            if ev:
                events.extend(ev)

    for st in subtables:
        if st.get("subtableKind") == "embedded":
            st["fieldIds"] = [f["fieldId"] for f in fields if f.get("subTableId") == st["subTableId"]]
            st["fieldCount"] = len(st["fieldIds"])

    return {
        "form": form, "layoutMultiple": flm, "layout": fl, "pages": page_infos,
        "fields": fields, "subtables": subtables, "relatedPanels": related_panels,
        "relations": relations, "buttons": buttons, "comps": comps_all, "events": events,
    }


def _field_from_new(comp: dict, cfg: dict, typ: str, ck: str, subtable_id, ancestor_titles) -> dict:
    formula = _formula_from_cfg(cfg, "new")
    options = norm_options(cfg.get("options"))
    relation = relation_from_cfg(ck, cfg)
    tid = cfg.get("templateId")
    fld = {
        "fieldId": to_str(cfg.get("fieldId") or comp.get("id")),
        "componentId": comp.get("id"),
        "name": _title_of(cfg, cfg.get("name")),
        "code": cfg.get("dataKey") or cfg.get("columnName"),
        "codeSource": "config.dataKey" if cfg.get("dataKey") else ("config.columnName" if cfg.get("columnName") else None),
        "controlType": ck, "typeRaw": typ,
        "required": truthy(cfg.get("required")), "readOnly": truthy(cfg.get("readOnly")),
        "hidden": (not truthy(cfg.get("display"))) if "display" in cfg else bool((cfg.get("layout") or {}).get("hidden")),
        "display": cfg.get("display"),
        "defaultValue": {"isDefault": truthy(cfg.get("isDefault")), "defaultExtend": cfg.get("defaultExtend"),
                         "content": cfg.get("content") if cfg.get("content") not in ("", None, []) else None},
        "options": options, "optionCount": len(options),
        "templateId": to_str(tid) if tid not in (None, "", "0", 0) else None,
        "maxLen": cfg.get("maxLen") if cfg.get("maxLen") is not None else cfg.get("typeLen"),
        "format": cfg.get("format"), "placeholder": cfg.get("placeholder"), "describe": cfg.get("describe"),
        "subTableId": subtable_id, "groupTitle": ancestor_titles[-1] if ancestor_titles else None,
        "order": cfg.get("showOrder") if cfg.get("showOrder") is not None else cfg.get("order"),
        "formula": formula,
        "conditions": extract_conditions(cfg),
        "validation": extract_validation(cfg),
        "relation": relation,
        "dataTypeHint": {k: cfg.get(k) for k in ("columnType", "typeLen", "dbFieldType", "dataCount") if cfg.get(k) is not None},
        "rawConfig": cfg,
    }
    return fld


# ----------------------------------------------------------------------------- 老版设计器解析
def parse_old_form(raw: dict, meta: dict) -> dict:
    preview = raw.get("preview") or {}
    pd = preview.get("data") if isinstance(preview.get("data"), dict) else preview
    if not isinstance(pd, dict):
        pd = {}
    form = pd.get("form") or {}
    fl = pd.get("formLayout") or {}
    ld_text = fl.get("layoutDetail")
    root = None
    if isinstance(ld_text, str) and ld_text.strip():
        try:
            root = json.loads(ld_text)
        except Exception:
            root = None
    elif isinstance(ld_text, dict):
        root = ld_text

    fields: List[dict] = []
    subtables: List[dict] = []
    related_panels: List[dict] = []
    relations: List[dict] = []
    buttons: List[dict] = []
    events: List[dict] = []
    comps_all: List[dict] = []

    if isinstance(root, dict):
        def walk(n, anc, sub_anc):
            if not isinstance(n, dict):
                return
            ck = n.get("componentKey")
            children = n.get("layoutDetail")
            title = _title_of(n, n.get("widgetType"))
            comps_all.append({"componentKey": ck, "title": title,
                              "fieldId": to_str(n.get("fieldId") or n.get("subFormId") or "")})

            # 关联明细面板 SubTableControl（旧版 normalized 曾丢失，此处补回）
            if ck in C.OLD_RELATED_PANEL_TYPES:
                fq = n.get("filterQueryParams") if isinstance(n.get("filterQueryParams"), dict) else {}
                target_id = to_str(n.get("sformId") or fq.get("formId") or "") or None
                panel = {
                    "panelId": to_str(n.get("fieldId") or n.get("tempId")), "name": title,
                    "title": title, "controlType": ck, "subtableKind": "related_panel",
                    "targetFormId": target_id, "targetFormName": n.get("formName"),
                    "smodule": n.get("smodule"), "workflowId": n.get("workflowId") or None,
                    "filterParams": n.get("filterParams"), "filterQueryParams": n.get("filterQueryParams"),
                    "conditionOperate": n.get("conditionOperate"), "fieldIds": n.get("fieldIds") or [],
                    "showNumCount": n.get("showNumCount"), "isShow": n.get("isShow"),
                    "rawConfig": {k: v for k, v in n.items() if k != "layoutDetail"},
                }
                related_panels.append(panel)
                subtables.append({
                    "subTableId": panel["panelId"], "name": title, "code": None, "controlType": ck, "typeRaw": ck,
                    "subtableKind": "related_panel", "fieldIds": [], "fieldCount": 0,
                    "targetFormId": target_id, "targetFormName": n.get("formName"),
                    "rawConfig": {k: v for k, v in n.items() if k != "layoutDetail"},
                })
                relations.append({
                    "sourceFormId": meta.get("formId"), "sourceFieldId": panel["panelId"], "sourceFieldName": title,
                    "sourceFieldCode": None, "kind": "external_related_detail_panel", "targetFormId": target_id,
                    "targetFormName": n.get("formName"), "filterParams": n.get("filterParams"),
                    "filterQueryParams": n.get("filterQueryParams"), "conditionOperate": n.get("conditionOperate"),
                    "isAllFormData": None, "fieldIds": n.get("fieldIds") or [], "selectColumn": None,
                    "columnFields": None, "relateField": None, "dataTitle": None, "isAddForRelation": None,
                    "collectionName": n.get("formName"), "smodule": n.get("smodule"),
                })
                if isinstance(children, list):
                    for x in children:
                        walk(x, anc + [n], sub_anc)
                return

            if ck in C.BUTTON_TYPES:
                buttons.append({"type": ck, "componentKey": ck, "title": title, "rawConfig": n})

            new_sub = sub_anc
            if isinstance(children, list):
                is_sub = ck in C.OLD_EMBEDDED_SUBTABLE_TYPES or (ck and "DataTable" in str(ck)) or n.get("widgetType") == "subtable"
                if is_sub and ck not in C.OLD_EMBEDDED_SUBTABLE_TYPES and False:
                    pass
                if is_sub:
                    sid = to_str(n.get("subFormId") or n.get("fieldId") or n.get("tempId"))
                    new_sub = {"id": sid, "node": n}
                    subtables.append({
                        "subTableId": sid, "name": title, "code": n.get("dataKey") or n.get("tableName"),
                        "controlType": ck, "typeRaw": ck, "subtableKind": "embedded",
                        "fieldIds": [], "fieldCount": 0,
                        "properties": {k: v for k, v in n.items() if k != "layoutDetail"},
                        "columns": n.get("thArray") or [], "rawConfig": n,
                    })
                for x in children:
                    walk(x, anc + [n], new_sub)
                return

            if not ck or ck in C.CONTAINER_TYPES or ck in C.DECOR_TYPES:
                return
            if ck in C.OLD_EMBEDDED_SUBTABLE_TYPES:
                return
            if not n.get("fieldId"):
                return

            sid = sub_anc["id"] if sub_anc else None
            formula = classify_formula(n.get("express"), "old")
            options = norm_options(n.get("options"))
            relation = relation_from_cfg(ck, n)
            anc_titles = [_title_of(a, a.get("widgetType")) for a in anc if isinstance(a, dict)]
            anc_titles = [t for t in anc_titles if t]
            fld = {
                "fieldId": to_str(n.get("fieldId")), "name": title, "code": None, "codeSource": None,
                "controlType": ck, "typeRaw": ck,
                "required": truthy(n.get("required")) or truthy(n.get("isMust")),
                "readOnly": truthy(n.get("isReadOnly")) or truthy(n.get("isReadonly")),
                "hidden": truthy(n.get("isHide")),
                "display": not truthy(n.get("isHide")),
                "defaultValue": {"isDefault": truthy(n.get("isDefault")),
                                 "content": n.get("content") if n.get("content") not in ("", None, []) else None,
                                 "defaultExtend": None},
                "options": options, "optionCount": len(options),
                "templateId": to_str(n.get("templateId")) if n.get("templateId") not in (None, "", "0", 0) else None,
                "maxLen": n.get("maxlen") if n.get("maxlen") is not None else n.get("maxLen"),
                "format": n.get("format"), "placeholder": n.get("placeholder"), "describe": n.get("describe"),
                "subTableId": sid, "groupTitle": anc_titles[-1] if anc_titles else None,
                "order": n.get("order"), "formula": formula, "conditions": extract_conditions(n),
                "validation": extract_validation(n),
                "relation": relation,
                "widgetType": n.get("widgetType"),
                "rawConfig": n,
            }
            fields.append(fld)
            if relation:
                relations.append({"sourceFormId": meta.get("formId"), "sourceFieldId": fld["fieldId"],
                                  "sourceFieldName": fld["name"], "sourceFieldCode": None, **relation})
            ev = harvest_events(n, fld["fieldId"], fld["name"], ck)
            if ev:
                events.extend(ev)

        walk(root, [], None)

    for st in subtables:
        if st.get("subtableKind") == "embedded":
            st["fieldIds"] = [f["fieldId"] for f in fields if f.get("subTableId") == st["subTableId"]]
            st["fieldCount"] = len(st["fieldIds"])

    flm = fl.get("formLayoutMultiple") if isinstance(fl.get("formLayoutMultiple"), dict) else {}
    return {
        "form": form, "layoutMultiple": flm, "layout": fl, "root": root,
        "pages": [{"pageId": fl.get("id"), "pageVersion": None,
                   "module": "WORKFLOW" if meta.get("module") == "workflow" else "FORMDATAREPORT",
                   "terminalType": flm.get("terminalType"), "layoutType": fl.get("layoutType"),
                   "componentCount": len(comps_all)}],
        "fields": fields, "subtables": subtables, "relatedPanels": related_panels, "relations": relations,
        "buttons": buttons, "comps": comps_all, "events": events,
    }


# ----------------------------------------------------------------------------- 归一化主入口
DESIGNER_URL = {
    "workflow": "https://weapp.eteams.cn/sp/workflow/formdesigner?wfSymbol=workflow&type=edit&module=workflow&wfSdkModule=workflow&formId={id}",
    "biaoge": "https://weapp.eteams.cn/sp/formreport/designer/business/{id}",
}


def normalize_form(raw: dict, meta: dict) -> dict:
    """raw: 原始响应 bundle；meta: {formId, module, formName, designer, layoutMultiId, ...}"""
    form_id = to_str(meta.get("formId"))
    module = meta.get("module") or "workflow"
    designer = meta.get("designer") or "old"
    parsed = parse_new_form(raw, meta) if designer == "new" else parse_old_form(raw, meta)
    detail = raw.get("detail") or {}
    detail_data = detail.get("data") if isinstance(detail.get("data"), dict) else {}
    detail_form = detail_data.get("form") or {}
    fobj = parsed.get("form") or {}
    lm = parsed.get("layoutMultiple") or {}
    layout = parsed.get("layout") or {}

    template_ids = sorted(scan_template_ids(layout).keys())
    if not template_ids and parsed.get("root") is not None:
        # 老版：layoutDetail 是 JSON 字符串，需要扫描解析后的根对象
        template_ids = sorted(scan_template_ids(parsed.get("root")).keys())
    if not template_ids:
        template_ids = sorted((meta.get("stats") or {}).get("templateIds") or [])
    tpl_raw = raw.get("templates") or {}
    templates = [parse_template(tpl_raw.get(tid), tid) for tid in template_ids]
    tmap = {t["templateId"]: t for t in templates}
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
    table_name = fobj.get("tableName") or detail_form.get("tableName") or detail_data.get("tableName")
    creator_id = None
    op = detail_form.get("operator") or detail_form.get("creator") or {}
    if isinstance(op, dict):
        creator_id = to_str(op.get("id")) or None

    fields = parsed["fields"]
    formulas = []
    validations = []
    linkages = []
    for f in fields:
        if f.get("formula"):
            formulas.append({
                "ownerFieldId": f["fieldId"], "ownerFieldName": f.get("name"),
                "controlType": f.get("controlType"), "designerVersion": designer,
                **{k: v for k, v in f["formula"].items()},
            })
        if f.get("validation"):
            validations.append({"fieldId": f["fieldId"], "fieldName": f.get("name"),
                                "controlType": f.get("controlType"), "rules": f["validation"]})
        link = {k: f["conditions"][k] for k in f.get("conditions", {}) if k not in VALIDATION_KEYS}
        if link:
            linkages.append({"fieldId": f["fieldId"], "fieldName": f.get("name"),
                             "controlType": f.get("controlType"), "conditions": link})

    events_items = parsed.get("events") or []
    rules = {
        "found": False,
        "note": "设计器响应中未发现独立业务规则对象（formEvent/businessRule/ruleList）；字段级校验(validations)、"
                "字段级显隐/联动/过滤条件(linkages)与组件事件(events)已分别保留原始配置。",
        "fieldValidations": len(validations),
        "fieldLinkages": len(linkages),
        "events": len(events_items),
    }

    subtables = parsed["subtables"]
    embedded = [s for s in subtables if s.get("subtableKind") == "embedded"]
    panels = parsed.get("relatedPanels") or []

    norm = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": now_iso(),
        "formId": form_id,
        "name": meta.get("formName") or detail_form.get("name"),
        "module": module, "moduleName": C.MODULE_NAMES.get(module, module),
        "designer": designer,
        "designerLabel": "新版设计器(pageLayouts)" if designer == "new" else "老版设计器(layoutDetail)",
        "designerVersion": designer,
        "designerEvidence": {
            "api": "POST /api/{apiModule}/form/core/checkNewForm",
            "rawFile": "checkNewForm.json",
            "newForm": bool((raw.get("checkNewForm") or {}).get("data", {}).get("newForm")) if isinstance((raw.get("checkNewForm") or {}).get("data"), dict) else None,
        },
        "status": meta.get("status"), "deleted": bool(meta.get("deleted")),
        "categoryId": meta.get("categoryId"), "categoryName": meta.get("categoryName"),
        "basic": {
            "formId": form_id, "name": meta.get("formName") or detail_form.get("name"), "module": module,
            "description": fobj.get("describe") or detail_form.get("describe"),
            "tableName": table_name, "formType": meta.get("formType") or detail_form.get("formType"),
            "createTime": meta.get("createTime"), "creatorId": creator_id, "creator": creator_id,
            "status": meta.get("status"), "deleted": bool(meta.get("deleted")),
            "categoryId": meta.get("categoryId"), "categoryName": meta.get("categoryName"),
            "designer": designer, "layoutMultiId": meta.get("layoutMultiId"),
            "layoutId": layout.get("id") or lm.get("id"), "pageVersion": page_version,
            "updateTimeStamp": layout.get("updateTimeStamp"),
            "designerUrl": DESIGNER_URL.get(module, "").format(id=form_id),
            "detail": {"name": detail_data.get("name"), "formName": detail_data.get("formName"),
                       "dataCount": detail_data.get("dataCount"), "systemTable": detail_data.get("systemTable"),
                       "editTable": detail_data.get("editTable")},
        },
        "pages": parsed.get("pages") or [],
        "fields": fields,
        "subtables": subtables,
        "relatedPanels": panels,
        "relations": parsed["relations"],
        "formulas": formulas,
        "validations": validations,
        "linkages": linkages,
        "buttons": parsed["buttons"],
        "templates": templates,
        "events": {"foundKeys": sorted({e.get("source") for e in events_items if e.get("source")}),
                   "items": events_items, "count": len(events_items)},
        "rules": rules,
        "configSummary": {
            "fieldCount": len(fields),
            "requiredFieldCount": sum(1 for f in fields if f.get("required")),
            "readOnlyFieldCount": sum(1 for f in fields if f.get("readOnly")),
            "hiddenFieldCount": sum(1 for f in fields if f.get("hidden")),
            "defaultValueFieldCount": sum(1 for f in fields if (f.get("defaultValue") or {}).get("isDefault") or (f.get("defaultValue") or {}).get("content") or (f.get("defaultValue") or {}).get("defaultExtend")),
            "optionFieldCount": sum(1 for f in fields if f.get("optionCount")),
            "templateFieldCount": sum(1 for f in fields if f.get("templateId")),
            "formulaFieldCount": len(formulas),
            "conditionFieldCount": sum(1 for f in fields if f.get("conditions")),
            "validationFieldCount": sum(1 for f in fields if f.get("validation")),
            "relationFieldCount": sum(1 for f in fields if f.get("relation")),
            "subtableCount": len(subtables),
            "embeddedSubtableCount": len(embedded),
            "relatedPanelCount": len(panels),
            "subtableFieldCount": sum(1 for f in fields if f.get("subTableId")),
            "buttonCount": len(parsed["buttons"]),
            "templateCount": len(templates),
            "eventCount": len(events_items),
            "relationCount": len(parsed["relations"]),
            "componentCount": len(parsed.get("comps") or []),
        },
        "rawRefs": [],
        "evidence": {"derivedFrom": "raw bundle", "designerVersion": designer, "verificationLevel": "sample_verified"},
    }
    return norm


# ----------------------------------------------------------------------------- raw bundle 装载
FORM_RAW_FILES = ("detail", "checkNewForm", "baseInfo", "layout", "preview", "fields")


def load_form_raw(form_dir, module: str = None) -> dict:
    """从磁盘 raw 目录（eteams-form-export/raw/forms/<module>/<id>/）装载原始响应 bundle。"""
    d = Path(form_dir)
    raw = {"meta": load_json(d / "_meta.json", {}) or {}, "templates": {}}
    for name in FORM_RAW_FILES:
        p = d / f"{name}.json"
        if p.exists():
            raw[name] = load_json(p)
    tdir = d / "templates"
    if tdir.is_dir():
        for f in sorted(tdir.glob("*.json")):
            # 文件名: <tid>.<api>.json
            parts = f.name.split(".")
            if len(parts) >= 3:
                tid, api = parts[0], ".".join(parts[1:-1])
                raw["templates"].setdefault(tid, {})[api] = load_json(f)
    return raw


def form_raw_from_responses(responses: Dict[str, Any], module: str, templates: Optional[Dict[str, Dict[str, Any]]] = None) -> dict:
    """在线采集结果 → raw bundle。responses 键为 detail/checkNewForm/baseInfo/layout/preview/fields。"""
    raw = {"meta": {}, "templates": templates or {}}
    for name in FORM_RAW_FILES:
        if name in responses and responses[name] is not None:
            raw[name] = responses[name]
    return raw


def write_normalized(out_dir, norm: dict) -> Path:
    p = Path(out_dir) / norm["module"] / f"{norm['formId']}.json"
    write_json(p, norm, indent=1)
    return p
