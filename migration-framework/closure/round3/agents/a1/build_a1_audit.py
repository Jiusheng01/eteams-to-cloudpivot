#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R3-A1 controls audit generator (read-only on shared artifacts).

Builds:
  RAW_PROPERTY_INVENTORY.json
  CONTROL_INSTANCE_PROPERTY_DIFF.json
  FORM_SETTINGS_DIFF.json
  DEFECTS_AND_TESTS.md
  report.json

Only reads frozen source raw/normalized/Source IR/snapshot and the fresh read-only
target baseline snapshot. Writes only inside closure/round3/agents/a1/.
"""
import collections
import copy
import datetime
import hashlib
import json
import os
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = pathlib.Path(r"D:\奥哲迁移\自动化")
MF = ROOT / "migration-framework"
OUT = MF / "closure" / "round3" / "agents" / "a1"
RAW = ROOT / "eteams-form-export" / "raw" / "forms" / "workflow"
NORM = ROOT / "eteams-form-export" / "normalized" / "forms" / "workflow"
SNAP_PATH = MF / "closure" / "SOURCE_APPLICATION_SNAPSHOT.json"
IR_PATH = MF / "closure" / "TARGET_APPLICATION_IR.json"
RB_PATH = MF / "closure" / "runs" / "RUN-20261220-HR-R3-BASELINE" / "readback_snapshot.json"
NOW = datetime.datetime.now().astimezone().isoformat()


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(p):
    return pathlib.Path(p).resolve().relative_to(ROOT.resolve()).as_posix()


def dump(name, obj, compact=False):
    p = OUT / name
    if compact:
        txt = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    else:
        txt = json.dumps(obj, ensure_ascii=False, indent=2)
    p.write_text(txt + "\n", encoding="utf-8")
    return {"path": rel(p), "bytes": p.stat().st_size, "sha256": sha(p)}


def jtype(v):
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    if isinstance(v, dict):
        return "object"
    if v is None:
        return "null"
    return type(v).__name__


def is_empty(v):
    return v is None or v == "" or v == [] or v == {}


def ptr_escape(token):
    return str(token).replace("~", "~0").replace("/", "~1")


def flatten(value, pointer="", dotted="", out=None):
    """Flatten nested JSON to leaf rows. Empty containers stay as leaf values."""
    if out is None:
        out = []
    if isinstance(value, dict):
        if not value:
            out.append((pointer, dotted, value))
            return out
        for k, v in value.items():
            flatten(v, pointer + "/" + ptr_escape(k), (dotted + "." + k) if dotted else k, out)
    elif isinstance(value, list):
        if not value:
            out.append((pointer, dotted, value))
            return out
        for i, v in enumerate(value):
            flatten(v, pointer + "/" + str(i), f"{dotted}[{i}]", out)
    else:
        out.append((pointer, dotted, value))
    return out


def plain_text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def safe_sha_list(files):
    return [{"path": rel(p), "bytes": pathlib.Path(p).stat().st_size, "sha256": sha(p)} for p in files]


SNAP = load(SNAP_PATH)
IR = load(IR_PATH)
RB = load(RB_PATH)
FORMS = SNAP["forms"]  # handover, regular, resign, transfer, onboard
MODEL_BY_FORM = {m["sourceFormId"]: m for m in IR["models"]}
FORM_CODE = {m["sourceFormId"]: m["modelCode"] for m in IR["models"]}
IRMAP = {sid: mm for m in IR["models"] for sid, mm in m["mapping"].items()}
IRMAP_TOP = IR["mapping"]
CONTROL_TYPE_MAP = IR["controlTypeMapping"]
SYS_PROPS = {
    "id", "name", "creater", "createdTime", "modifier", "modifiedTime", "owner",
    "ownerDeptId", "ownerDeptQueryCode", "sequenceNo", "sequenceStatus",
    "workflowInstanceId", "createdDeptId",
}

# ---------------------------------------------------------------------------
# Target live readback index
# ---------------------------------------------------------------------------
TGT = {}
TGT_BY_FORM = {}
for m in IR["models"]:
    mc = m["modelCode"]
    g = RB["forms"][mc]["get"]
    attrs = json.loads(g["draftAttributesJson"])
    pub_attrs = json.loads(g["publishedAttributesJson"])
    view = json.loads(g["draftViewJson"])
    pub_view = json.loads(g["publishedViewJson"])
    props_list = RB["models"][mc]["properties"]
    prop_idx = {p["code"]: i for i, p in enumerate(props_list)}
    top_prop_idx = {p["code"]: i for i, p in enumerate(RB["properties"][mc])}
    view_row = {}
    for ri, row in enumerate(view):
        if isinstance(row, list):
            for ci, cell in enumerate(row):
                if isinstance(cell, str) and cell not in view_row:
                    view_row[cell] = (ri, ci)
    form_tgt = {
        "modelCode": mc,
        "attrs": attrs,
        "publishedAttrs": pub_attrs,
        "view": view,
        "publishedView": pub_view,
        "props": props_list,
        "propIdx": prop_idx,
        "topPropIdx": top_prop_idx,
        "viewRow": view_row,
        "draftEqualsPublishedAttrs": g["draftAttributesJson"] == g["publishedAttributesJson"],
        "draftEqualsPublishedView": g["draftViewJson"] == g["publishedViewJson"],
        "get": g,
    }
    TGT_BY_FORM[mc] = form_tgt
    for code, a in attrs.items():
        o = a.get("options") or {}
        base = {
            "model": mc, "attr": a, "options": o,
            "attrPointer": f"/forms/{mc}/get/draftAttributesJson#/{ptr_escape(code)}",
            "publishedAttrPointer": f"/forms/{mc}/get/publishedAttributesJson#/{ptr_escape(code)}",
        }
        if a.get("type") == 201:
            p = props_list[prop_idx[code]] if code in prop_idx else None
            t = dict(base, kind="subtable", prop=p, code=code)
            t["propPointer"] = f"/models/{mc}/properties/{prop_idx[code]}" if p is not None else None
            t["viewRow"] = view_row.get(code)
            t["columns"] = []
            for ci, c in enumerate(a.get("columns") or []):
                ck = c["key"]
                ct = {
                    "model": mc, "kind": "column", "code": ck, "attr": c,
                    "options": c.get("options") or {},
                    "attrPointer": f"/forms/{mc}/get/draftAttributesJson#/{ptr_escape(code)}/columns/{ci}",
                    "publishedAttrPointer": f"/forms/{mc}/get/publishedAttributesJson#/{ptr_escape(code)}/columns/{ci}",
                    "parent": code, "colIndex": ci, "prop": None, "propPointer": None,
                    "viewRow": view_row.get(code),
                    "viewNote": "subtable columns are nested in parent subtable attr; view lists only parent subtable code",
                }
                TGT[ck] = ct
                t["columns"].append(ck)
            TGT[code] = t
        else:
            p = props_list[prop_idx[code]] if code in prop_idx else None
            t = dict(base, kind="field", prop=p, code=code)
            t["propPointer"] = f"/models/{mc}/properties/{prop_idx[code]}" if p is not None else None
            t["viewRow"] = view_row.get(code)
            TGT[code] = t
TGT_BY_FORM_CODE = TGT

# ---------------------------------------------------------------------------
# RAW_PROPERTY_INVENTORY.json
# ---------------------------------------------------------------------------
PROBES = [
    "required", "isReadOnly", "isReadonly", "isHideTitle", "placeholder", "describe",
    "maxlen", "maxLength", "maxLen", "format", "options", "selectIds", "isDefault",
    "content", "defaultExtend", "customcheck", "isUnique", "isMust", "unique",
    "regular", "express", "relateField", "isCurrentEmployee", "isCurrentDepartment",
    "allList", "componentList", "relateMultiple", "size", "titleLayout", "position",
]
FORM_META_REDACTED_KEYS = {"operator", "creator", "tenantKey", "sourceId", "orgId", "orgName", "createdBy", "modifiedBy"}


def make_row(fid, srid, iid, cclass, prop, pointer, value, evidence, presence="present", group=None):
    return {
        "sourceFormId": fid,
        "sourceResourceId": srid,
        "controlInstanceId": iid,
        "controlClass": cclass,
        "property": prop,
        "jsonPointer": pointer,
        "rawValueType": jtype(value) if presence == "present" else None,
        "rawValue": value if presence == "present" else None,
        "presence": presence,
        "isEmpty": bool(is_empty(value)) if presence == "present" else None,
        "evidencePath": evidence,
        **({"group": group} if group else {}),
    }


INVENTORY_FORMS = []
INV_SUMMARY = {
    "forms": 0, "fieldControls": 0, "topLevelFieldControls": 0, "subtableColumnControls": 0,
    "subtableControls": 0, "paragraphControls": 0, "layoutContainers": 0,
    "previewTreeNodes": 0, "rawFieldLayoutEntries": 0, "rawOnlyInactiveFieldEntries": 0,
    "rawPresentRows": 0, "rawAbsentRows": 0, "normalizedPresentRows": 0, "formLevelPresentRows": 0,
    "byForm": {},
}
ALL_CONTROLS = []  # (formId, control dict) for diff phase
FORM_INV = {}

for fi, f in enumerate(FORMS):
    fid = f["sourceFormId"]
    name = f["name"]
    pv = load(RAW / fid / "preview.json")
    fl_doc = load(RAW / fid / "fields.json")
    det = load(RAW / fid / "detail.json")
    bi = load(RAW / fid / "baseInfo.json")
    meta = load(RAW / fid / "_meta.json")
    chk = load(RAW / fid / "checkNewForm.json")
    nf = load(NORM / (fid + ".json"))
    raw_paths = {n: RAW / fid / n for n in ["_meta.json", "baseInfo.json", "checkNewForm.json", "detail.json", "fields.json", "preview.json"]}
    ev = {n: rel(p) for n, p in raw_paths.items()}
    nf_path = NORM / (fid + ".json")
    ev_norm = rel(nf_path)
    layout = json.loads(pv["formLayout"]["layoutDetail"])
    active_layout_id = str(pv["formLayout"]["id"])

    # ---- preview tree traversal ----
    pv_nodes = []

    def walk_pv(node, inner, parent_inner):
        if not isinstance(node, dict):
            return
        ck = node.get("componentKey")
        child = node.get("layoutDetail")
        if ck:
            pv_nodes.append({"inner": inner, "componentKey": ck, "node": node, "parentInner": parent_inner})
        if isinstance(child, list):
            for i, ch in enumerate(child):
                walk_pv(ch, inner + "/layoutDetail/" + str(i), inner)

    walk_pv(layout, "", "")

    def pv_class(ck):
        if ck == "ColumnPanel":
            return "layout_container"
        if ck == "Paragraph":
            return "non_data_paragraph"
        if ck == "DataTable":
            return "subtable"
        return "data_field"

    pv_leaf_order = []
    pv_leaf_by_iid = {}
    containers = []

    def walk_leaf_order(parent_inner):
        for nd in [x for x in pv_nodes if x["parentInner"] == parent_inner]:
            if nd["inner"] == parent_inner:
                continue  # root node has componentKey ColumnPanel and inner '' parentInner ''
            ck = nd["componentKey"]
            if ck == "ColumnPanel":
                containers.append(nd)
                walk_leaf_order(nd["inner"])
            elif ck == "Paragraph":
                iid = str(nd["node"].get("fieldId"))
                pv_leaf_order.append(iid)
                pv_leaf_by_iid[iid] = nd
            elif ck == "DataTable":
                iid = str(nd["node"].get("tempId") or nd["node"].get("subFormId"))
                pv_leaf_order.append(iid)
                pv_leaf_by_iid[iid] = nd
                walk_leaf_order(nd["inner"])
            else:
                iid = str(nd["node"].get("fieldId"))
                pv_leaf_order.append(iid)
                pv_leaf_by_iid[iid] = nd

    walk_leaf_order("")
    # root layout object itself is a ColumnPanel container (inner '' / parentInner '')
    for r in pv_nodes:
        if r["inner"] == "" and r["parentInner"] == "" and r["componentKey"] == "ColumnPanel":
            containers.insert(0, r)
            break

    # ---- fields.json controls ----
    fl_entries = fl_doc["fieldLayoutList"]
    fjson = {}  # iid -> control skeleton
    raw_only = []
    # fields.json lists subtable columns BOTH nested under the subform entry layoutDetail
    # AND as standalone 'field' entries whose parentId == the subform entry id.
    subform_entry_map = {str(x["id"]): str(x["fieldId"]) for x in fl_entries if x["fieldType"] == "subform"}
    for e, entry in enumerate(fl_entries):
        inner = json.loads(entry["layoutDetail"])
        ftype = entry["fieldType"]
        entry_ptr = f"/fieldLayoutList/{e}/layoutDetail"
        own = {k: v for k, v in inner.items() if k != "layoutDetail"}
        child_count = len(inner.get("layoutDetail") or []) if isinstance(inner.get("layoutDetail"), list) else 0
        if ftype == "field":
            iid = str(inner.get("fieldId") or entry["fieldId"])
            cclass = "data_field"
            parent_iid = None
            if str(entry["parentId"]) in subform_entry_map:
                cclass = "subtable_column"
                parent_iid = subform_entry_map[str(entry["parentId"])]
            if iid not in pv_leaf_by_iid and cclass == "data_field":
                raw_only.append({
                    "fieldLayoutEntryIndex": e,
                    "fieldLayoutEntryId": entry["id"],
                    "fieldId": iid,
                    "title": inner.get("title"),
                    "componentKey": inner.get("componentKey"),
                    "fieldType": ftype,
                    "layoutId": str(entry["layoutId"]),
                    "parentId": str(entry["parentId"]),
                    "status": entry["status"],
                    "activePreviewLayoutId": active_layout_id,
                    "belongsToActivePreviewLayout": str(entry["layoutId"]) == active_layout_id,
                    "evidencePath": ev["fields.json"],
                    "entryPointer": entry_ptr,
                    "properties": [make_row(fid, iid, iid, "raw_only_inactive_field", d, f"{entry_ptr}#{p}", v, ev["fields.json"]) for p, d, v in flatten(own, "", "")],
                })
                continue
            fjson[iid] = {"cclass": cclass, "own": own, "ptr": entry_ptr, "entry": entry, "childCount": child_count,
                          "parent": parent_iid, "colIndex": None}
        elif ftype == "panel":
            iid = str(inner.get("fieldId") or entry["fieldId"])
            fjson[iid] = {"cclass": "non_data_paragraph", "own": own, "ptr": entry_ptr, "entry": entry, "childCount": child_count}
        elif ftype == "subform":
            iid = str(entry["fieldId"])
            fjson[iid] = {"cclass": "subtable", "own": own, "ptr": entry_ptr, "entry": entry, "childCount": child_count}
            for j, ch in enumerate(inner.get("layoutDetail") or []):
                ciid = str(ch.get("fieldId") or ch.get("tempId"))
                cown = {k: v for k, v in ch.items() if k != "layoutDetail"}
                fjson[ciid] = {"cclass": "subtable_column", "own": cown, "ptr": entry_ptr + f"#/layoutDetail/{j}",
                               "entry": entry, "childCount": 0, "parent": iid, "colIndex": j}
        else:
            raise SystemExit(f"unexpected fieldType {ftype}")
    # attach nested subform-child pointer for subtable columns (same object is listed twice in fields.json)
    for e, entry in enumerate(fl_entries):
        if entry["fieldType"] == "subform":
            inner = json.loads(entry["layoutDetail"])
            for j, ch in enumerate(inner.get("layoutDetail") or []):
                ciid = str(ch.get("fieldId") or ch.get("tempId"))
                if ciid in fjson and fjson[ciid]["cclass"] == "subtable_column":
                    fjson[ciid]["nestedPointer"] = f"/fieldLayoutList/{e}/layoutDetail#/layoutDetail/{j}"
                    fjson[ciid]["colIndex"] = j
                    fjson[ciid]["parent"] = str(entry["fieldId"])

    # ---- build controls in preview DFS leaf order ----
    pv_ck_by_inner = {n["inner"]: n["componentKey"] for n in pv_nodes}
    controls = []
    for iid in pv_leaf_order:
        nd = pv_leaf_by_iid[iid]
        ck = nd["componentKey"]
        if iid not in fjson:
            raise SystemExit(f"{fid}: preview leaf {iid} ({ck}) not in fields.json")
        fj = fjson[iid]
        cclass = fj["cclass"]
        pv_parent_ck = pv_ck_by_inner.get(nd["parentInner"])
        if (cclass == "subtable_column") != (pv_parent_ck == "DataTable"):
            raise SystemExit(f"{fid}: preview/fields.json parent mismatch for {iid}: previewParent={pv_parent_ck} fieldsClass={cclass}")
        pv_own = {k: v for k, v in nd["node"].items() if k != "layoutDetail"}
        pv_child = nd["node"].get("layoutDetail")
        pv_child_count = len(pv_child) if isinstance(pv_child, list) else 0
        pv_ptr = "/formLayout/layoutDetail#" + nd["inner"]
        same = pv_own == fj["own"] and pv_child_count == fj["childCount"]
        srid = iid  # mapping keys on source fieldId; subtables on subTableId; paragraphs fall back to instanceId
        if cclass == "non_data_paragraph":
            srid = fid
        rows = []
        for p, d, v in flatten(fj["own"], "", ""):
            rows.append(make_row(fid, srid, iid, cclass, d, f"{fj['ptr']}#{p}", v, ev["fields.json"]))
        present_names = set(fj["own"].keys())
        for probe in PROBES:
            if probe not in present_names:
                rows.append(make_row(fid, srid, iid, cclass, probe, None, None, ev["fields.json"], presence="absent"))
        ctrl = {
            "controlInstanceId": iid,
            "sourceResourceId": srid,
            "sourceFieldId": iid if cclass in ("data_field", "subtable_column") else None,
            "controlClass": cclass,
            "componentKey": ck,
            "name": fj["own"].get("title") if cclass != "subtable" else None,
            "parentControlInstanceId": fj.get("parent"),
            "rawFieldsJsonEntryIndex": None,
            "rawFieldsJsonEntryId": fj["entry"]["id"],
            "fieldsJsonPointer": fj["ptr"],
            "fieldsJsonNestedPointer": fj.get("nestedPointer"),
            "colIndex": fj.get("colIndex"),
            "previewTreePointer": pv_ptr,
            "previewFieldsRawValuesIdentical": same,
            "childCount": fj["childCount"],
            "propertyRowsPresent": sum(1 for r in rows if r["presence"] == "present"),
            "propertyRowsAbsent": sum(1 for r in rows if r["presence"] == "absent"),
            "properties": rows,
        }
        controls.append(ctrl)
        ALL_CONTROLS.append((fid, ctrl))

    # ---- layout containers ----
    container_rows = []
    for nd in containers:
        own = {k: v for k, v in nd["node"].items() if k != "layoutDetail"}
        child_count = len(nd["node"].get("layoutDetail") or [])
        iid = "layoutNode:" + nd["inner"]
        rows = [make_row(fid, fid, iid, "layout_container", d, f"/formLayout/layoutDetail#{nd['inner']}{p}", v, ev["preview.json"]) for p, d, v in flatten(own, "", "")]
        rows.append(make_row(fid, fid, iid, "layout_container", "childCount", None, child_count, ev["preview.json"]))
        container_rows.append({
            "controlInstanceId": iid,
            "sourceResourceId": fid,
            "controlClass": "layout_container",
            "componentKey": nd["componentKey"],
            "parentControlInstanceId": ("layoutNode:" + nd["parentInner"]) if nd["parentInner"] else None,
            "previewTreePointer": "/formLayout/layoutDetail#" + nd["inner"],
            "childCount": child_count,
            "properties": rows,
        })

    # ---- normalized field layer ----
    nf_by_field = {}
    for j, x in enumerate(nf.get("fields") or []):
        nf_by_field[str(x.get("fieldId"))] = (j, x)
    for ctrl in controls:
        if ctrl["controlClass"] not in ("data_field", "subtable_column"):
            ctrl["normalizedCapture"] = {
                "captured": False,
                "note": "normalized form 'fields' contains data fields only; no paragraph/panel entry exists (normalized has no controls/layout tree section).",
            }
            continue
        hit = nf_by_field.get(ctrl["controlInstanceId"])
        if not hit:
            ctrl["normalizedCapture"] = {"captured": False, "note": "not found in normalized form fields"}
            continue
        j, x = hit
        nrows = []
        for p, d, v in flatten({k: v for k, v in x.items() if k != "rawConfig"}, "", ""):
            nrows.append(make_row(fid, ctrl["sourceResourceId"], ctrl["controlInstanceId"], ctrl["controlClass"], d,
                                  f"/fields/{j}{p}", v, ev_norm, group="normalized.field"))
        ctrl["normalizedCapture"] = {
            "captured": True,
            "pointer": f"/fields/{j}",
            "rawConfigPresent": "rawConfig" in x,
            "rawConfigNote": "normalized field.rawConfig duplicates raw layoutDetail properties; enumerated once under raw layer.",
            "propertyRowsPresent": len(nrows),
            "properties": nrows,
        }
    # normalized subtable layer for subtable controls
    nf_sub_by_id = {str(s.get("subTableId")): s for s in (nf.get("subtables") or [])}
    for ctrl in controls:
        if ctrl["controlClass"] != "subtable":
            continue
        s = nf_sub_by_id.get(ctrl["controlInstanceId"])
        if not s:
            continue
        nrows = []
        for p, d, v in flatten({k: v for k, v in s.items() if k != "rawConfig"}, "", ""):
            nrows.append(make_row(fid, ctrl["sourceResourceId"], ctrl["controlInstanceId"], "subtable", d,
                                  f"/subtables/{list(nf_sub_by_id).index(ctrl['controlInstanceId'])}{p}", v, ev_norm, group="normalized.subtable"))
        ctrl["normalizedCapture"] = {
            "captured": True,
            "pointer": f"/subtables/{list(nf_sub_by_id).index(ctrl['controlInstanceId'])}",
            "rawConfigPresent": "rawConfig" in s,
            "rawConfigNote": "normalized subtable.rawConfig duplicates raw fields.json layoutDetail; raw layoutDetail/children enumerated in raw layer.",
            "propertyRowsPresent": len(nrows),
            "properties": nrows,
        }

    # ---- form-level metadata rows ----
    fl = pv["formLayout"]
    flm = fl.get("formLayoutMultiple") or {}
    form_rows = []

    def add_meta(group, evidence, pointer, value, prop):
        form_rows.append(make_row(fid, fid, None, "form_level", prop, pointer, value, evidence, group=group))

    pv_path = ev["preview.json"]
    for k in ["id", "name", "describe", "layoutType", "colorScheme", "createTime", "updateTime", "multipleLayoutId", "virtualLayout", "formId", "dataCrossLayout"]:
        if k in fl:
            add_meta("preview.formLayout", pv_path, f"/formLayout/{k}", fl[k], k)
    for k in ["id", "name", "describe", "isDefault", "versionId", "layoutType", "terminalType", "isSys", "sourceType", "parentId", "delete", "default", "createTime", "updateTime"]:
        if k in flm:
            add_meta("preview.formLayout.formLayoutMultiple", pv_path, f"/formLayout/formLayoutMultiple/{k}", flm[k], "formLayoutMultiple." + k)
    sc = (fl.get("formStyle") or {}).get("styleConfig")
    add_meta("preview.formLayout.formStyle", pv_path, "/formLayout/formStyle/styleConfig", sc, "styleConfig")
    if sc:
        try:
            scp = json.loads(sc)
            for p, d, v in flatten(scp, "", ""):
                add_meta("preview.formLayout.formStyle.parsed", pv_path, f"/formLayout/formStyle/styleConfig#{p}", v, "styleConfig." + d)
        except Exception as ex:
            add_meta("preview.formLayout.formStyle.parsedError", pv_path, "/formLayout/formStyle/styleConfig", str(ex), "styleConfigParseError")
    for k in pv["form"].keys():
        if k == "operator":
            add_meta("preview.form", pv_path, "/form/operator", "[REDACTED_PERSON_OBJECT]", "operator")
            continue
        if k in ("tenantKey", "sourceId"):
            add_meta("preview.form", pv_path, f"/form/{k}", "[REDACTED_TENANT_OR_SOURCE_ID]", k)
            continue
        v = pv["form"][k]
        if isinstance(v, (dict, list)):
            for p, d, vv in flatten(v, "", ""):
                add_meta("preview.form", pv_path, f"/form/{k}{p}", vv, k + ("." + d if d else ""))
        else:
            add_meta("preview.form", pv_path, f"/form/{k}", v, k)
    # detail
    ddata = det.get("data") or {}
    dpath = ev["detail.json"]
    for k in ["id", "name", "dataCount", "systemTable", "editTable", "formName"]:
        if k in ddata:
            add_meta("detail.data", dpath, f"/data/{k}", ddata[k], k)
    for k, v in (ddata.get("form") or {}).items():
        if k in ("orgId", "orgName"):
            add_meta("detail.data.form", dpath, f"/data/form/{k}", "[REDACTED_ORG_IDENTITY]", k)
        elif isinstance(v, (dict, list)):
            for p, d, vv in flatten(v, "", ""):
                add_meta("detail.data.form", dpath, f"/data/form/{k}{p}", vv, k + ("." + d if d else ""))
        else:
            add_meta("detail.data.form", dpath, f"/data/form/{k}", v, k)
    # baseInfo
    bpath = ev["baseInfo.json"]
    for p, d, v in flatten(bi.get("data") or {}, "", ""):
        add_meta("baseInfo.data", bpath, f"/data{p}", v, d)
    add_meta("fields.envelope", ev["fields.json"], "/formId", fl_doc.get("formId"), "formId")
    add_meta("meta", ev["_meta.json"], "/formId", meta.get("formId"), "formId")
    for k in ["formName", "module", "apiModule", "designer", "layoutMultiId", "status", "startedAt", "finishedAt", "elapsedMs"]:
        add_meta("meta", ev["_meta.json"], f"/{k}", meta.get(k), k)
    add_meta("meta", ev["_meta.json"], "/requests", f"{len(meta.get('requests') or [])} requests (GET/POST read-only capture calls)", "requests")
    add_meta("checkNewForm", ev["checkNewForm.json"], "/data/newForm", (chk.get("data") or {}).get("newForm"), "newForm")
    # normalized metadata (safe projection)
    nb = nf.get("basic") or {}
    for k, v in nb.items():
        if k == "creator":
            add_meta("normalized.basic", ev_norm, "/basic/creator", "[REDACTED_PERSON_NAME]", "creator")
        elif isinstance(v, (dict, list)):
            for p, d, vv in flatten(v, "", ""):
                add_meta("normalized.basic", ev_norm, f"/basic/{k}{p}", vv, k + ("." + d if d else ""))
        else:
            add_meta("normalized.basic", ev_norm, f"/basic/{k}", v, k)
    for pi, page in enumerate(nf.get("pages") or []):
        for p, d, v in flatten(page, "", ""):
            add_meta("normalized.pages", ev_norm, f"/pages/{pi}{p}", v, d)
    for k, v in (nf.get("configSummary") or {}).items():
        add_meta("normalized.configSummary", ev_norm, f"/configSummary/{k}", v, k)
    add_meta("normalized.events", ev_norm, "/events/foundKeys", (nf.get("events") or {}).get("foundKeys"), "events.foundKeys")
    add_meta("normalized.events", ev_norm, "/events/items", f"{len((nf.get('events') or {}).get('items') or [])} items", "events.items")
    add_meta("normalized.rules", ev_norm, "/rules/found", (nf.get("rules") or {}).get("found"), "rules.found")
    add_meta("normalized.rules", ev_norm, "/rules/note", (nf.get("rules") or {}).get("note"), "rules.note")
    for key in ["buttons", "templates"]:
        add_meta("normalized." + key, ev_norm, f"/{key}", f"{len(nf.get(key) or [])} entries", key)
    add_meta("normalized", ev_norm, "/rawRefs", f"{len(nf.get('rawRefs') or [])} rawRefs", "rawRefs")
    add_meta("normalized", ev_norm, "/relations", f"{len(nf.get('relations') or [])} entries", "relations")

    # ---- counts ----
    f_controls = [c for c in controls if c["controlClass"] == "data_field"]
    f_cols = [c for c in controls if c["controlClass"] == "subtable_column"]
    f_subs = [c for c in controls if c["controlClass"] == "subtable"]
    f_paras = [c for c in controls if c["controlClass"] == "non_data_paragraph"]
    raw_present = sum(1 for c in controls for r in c["properties"] if r["presence"] == "present")
    raw_absent = sum(1 for c in controls for r in c["properties"] if r["presence"] == "absent")
    raw_present += sum(len(c["properties"]) for c in container_rows)
    raw_present += sum(len(r["properties"]) for r in raw_only)
    norm_rows = sum(len(c.get("normalizedCapture", {}).get("properties", [])) for c in controls)
    comp_counts = dict(collections.Counter(n["componentKey"] for n in pv_nodes))
    distinct_top = set()
    for c in controls:
        for r in c["properties"]:
            if r["presence"] == "present" and "." not in r["property"] and "[" not in r["property"]:
                distinct_top.add(r["property"])

    form_inv = {
        "sourceFormId": fid,
        "sourceResourceId": fid,
        "name": name,
        "module": f["module"],
        "designer": f["designer"],
        "activePreviewLayoutId": active_layout_id,
        "evidence": {
            "raw": safe_sha_list(list(raw_paths.values())),
            "normalized": safe_sha_list([nf_path]),
        },
        "counts": {
            "previewTreeNodes": len(pv_nodes),
            "componentKeyCounts": comp_counts,
            "fieldControls": len(f_controls),
            "subtableColumnControls": len(f_cols),
            "subtableControls": len(f_subs),
            "paragraphControls": len(f_paras),
            "layoutContainers": len(container_rows),
            "rawFieldLayoutEntries": len(fl_entries),
            "rawFieldLayoutEntriesField": sum(1 for x in fl_entries if x["fieldType"] == "field"),
            "rawFieldLayoutEntriesPanel": sum(1 for x in fl_entries if x["fieldType"] == "panel"),
            "rawFieldLayoutEntriesSubform": sum(1 for x in fl_entries if x["fieldType"] == "subform"),
            "rawOnlyInactiveFieldEntries": len(raw_only),
            "rawPresentRows": raw_present,
            "rawAbsentRows": raw_absent,
            "normalizedPresentRows": norm_rows,
            "formLevelPresentRows": len(form_rows),
            "distinctTopLevelRawPropertyNames": len(distinct_top),
            "previewFieldsRawValuesIdenticalCount": sum(1 for c in controls if c.get("previewFieldsRawValuesIdentical")),
            "previewFieldsRawValuesDifferCount": sum(1 for c in controls if not c.get("previewFieldsRawValuesIdentical")),
        },
        "layoutTree": {
            "note": "All 220 preview layout nodes are accounted for: 112 leaf controls (91 fields + 3 subtables + 18 Paragraph) + 108 ColumnPanel containers. Leaf controls are in 'controls'; containers in 'layoutContainers'.",
            "nodeCount": len(pv_nodes),
            "componentKeyCounts": comp_counts,
            "containers": container_rows,
        },
        "controls": controls,
        "rawOnlyInactiveFieldLayoutEntries": raw_only,
        "formLevelProperties": form_rows,
        "normalizedFormLevel": {
            "note": "normalized form top-level: basic/pages/configSummary/events/rules/buttons/templates captured in formLevelProperties. normalized has no separate controls/layout tree section.",
            "fieldsCaptured": len(nf.get("fields") or []),
            "subtablesCaptured": len(nf.get("subtables") or []),
            "pageComponentCount": (nf.get("pages") or [{}])[0].get("componentCount"),
        },
    }
    INVENTORY_FORMS.append(form_inv)
    FORM_INV[fid] = form_inv
    INV_SUMMARY["forms"] += 1
    INV_SUMMARY["fieldControls"] += len(f_controls)
    INV_SUMMARY["subtableColumnControls"] += len(f_cols)
    INV_SUMMARY["subtableControls"] += len(f_subs)
    INV_SUMMARY["paragraphControls"] += len(f_paras)
    INV_SUMMARY["layoutContainers"] += len(container_rows)
    INV_SUMMARY["previewTreeNodes"] += len(pv_nodes)
    INV_SUMMARY["rawFieldLayoutEntries"] += len(fl_entries)
    INV_SUMMARY["rawOnlyInactiveFieldEntries"] += len(raw_only)
    INV_SUMMARY["rawPresentRows"] += raw_present
    INV_SUMMARY["rawAbsentRows"] += raw_absent
    INV_SUMMARY["normalizedPresentRows"] += norm_rows
    INV_SUMMARY["formLevelPresentRows"] += len(form_rows)
    INV_SUMMARY["byForm"][fid] = {
        "name": name,
        "fields": len(f_controls) + len(f_cols),
        "topLevelFields": len(f_controls),
        "subtableColumns": len(f_cols),
        "subtables": len(f_subs),
        "paragraphs": len(f_paras),
        "containers": len(container_rows),
        "previewTreeNodes": len(pv_nodes),
    }

INV_SUMMARY["topLevelFieldControls"] = INV_SUMMARY["fieldControls"]
INV_SUMMARY["fieldControlsIncludingColumns"] = INV_SUMMARY["fieldControls"] + INV_SUMMARY["subtableColumnControls"]

inventory = {
    "schemaVersion": "1.0.0",
    "kind": "source.raw.property.inventory.round3",
    "task": "R3-A1",
    "round": "ROUND3-LAYOUT-FULL-CLOSURE",
    "generatedAt": NOW,
    "agent": "a1-controls",
    "scope": {
        "sourceApplicationId": SNAP["sourceApplication"]["sourceApplicationId"],
        "sourceApplicationName": SNAP["sourceApplication"]["name"],
        "forms": [f["sourceFormId"] for f in FORMS],
        "readOnly": True,
    },
    "conventions": {
        "evidencePath": "path relative to workspace root D:\\奥哲迁移\\自动化; sha256 of every evidence file is in 'evidence'.",
        "jsonPointer": "RFC 6901 pointer inside the evidence JSON document. For embedded JSON strings (fields.json fieldLayoutList[i].layoutDetail, preview.json formLayout.layoutDetail, styleConfig) the form '<outerPointer>#<innerPointer>' is used; innerPointer is relative to the parsed object.",
        "property": "dotted path of the leaf inside the parsed raw object; array indices use [i].",
        "presence": "'present' = property key exists (even when value is empty string, empty array/object, false or 0); 'absent' = probed key not present in this control's raw layoutDetail. Absent probes are enumerated explicitly.",
        "rawValueType": "JSON type of raw value: string|number|boolean|null|array|object; rawValue is the exact decoded JSON value.",
        "isEmpty": "true when raw value is '' or [] or {}; false otherwise (false and 0 are NOT empty).",
        "sourceResourceId": "For the 91 mapped fields/columns this is the source fieldId (identical to TARGET_APPLICATION_IR.mapping[].sourceResourceId). For subtables it is the subTableId. For non-data controls and form-level rows it is the source formId (no field mapping exists).",
        "controlInstanceId": "Raw control instance id: fieldId for field/paragraph controls, subFormId/tempId for DataTable subtables, fieldId for subtable column fields; 'layoutNode:<innerPointer>' for layout containers. Raw fields.json entry id is in rawFieldsJsonEntryId.",
        "fieldCount": "91 = 83 top-level field controls + 8 subtable column controls (handover 6 + regular 2). The '6 subtable columns' in the task brief equals handover columns only; actual total columns is 8. 3 subtable controls are separate.",
        "rawOnlyInactiveFieldLayoutEntries": "fields.json fieldLayoutList contains 117 entries across the 5 forms. Onboard has 5 extra 'field' entries whose layoutId/parentId is an OLD layout id (5214146718002533975 x4, 8665295014678022806 x1), not the active preview layout 786537936630325250. They are not in preview.json layout tree, not in normalized fields, not in Source IR (17 fields) and not in the 91 mapped fields; recorded separately as inactive-layout residuals.",
    },
    "evidence": {
        "sourceSnapshot": {"path": rel(SNAP_PATH), "sha256": sha(SNAP_PATH)},
        "targetIr": {"path": rel(IR_PATH), "sha256": sha(IR_PATH)},
        "targetReadback": {"path": rel(RB_PATH), "sha256": sha(RB_PATH)},
        "rawFormFiles": [rel(p) for p in sorted(RAW.glob("*/*.json"))],
        "normalizedForms": [rel(p) for p in sorted(NORM.glob("*.json"))],
    },
    "summary": INV_SUMMARY,
    "forms": INVENTORY_FORMS,
}
inv_meta = dump("RAW_PROPERTY_INVENTORY.json", inventory)
print("inventory written", inv_meta)
print(json.dumps(INV_SUMMARY, ensure_ascii=False, indent=1)[:3000])
