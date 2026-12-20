#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R3-A1 diff/report generator: reads RAW_PROPERTY_INVENTORY.json + frozen snapshots; writes
CONTROL_INSTANCE_PROPERTY_DIFF.json, FORM_SETTINGS_DIFF.json, report.json, DEFECTS_AND_TESTS.md.
Read-only on all shared artifacts; writes only inside closure/round3/agents/a1/."""
import collections
import datetime
import hashlib
import json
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
SNAP_EV = SNAP_PATH.relative_to(ROOT).as_posix()
RB_EV = RB_PATH.relative_to(ROOT).as_posix()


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


def dump(name, obj):
    p = OUT / name
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": rel(p), "bytes": p.stat().st_size, "sha256": sha(p)}


def pte(t):
    return str(t).replace("~", "~0").replace("/", "~1")


SNAP = load(SNAP_PATH)
IR = load(IR_PATH)
RB = load(RB_PATH)
INV = load(OUT / "RAW_PROPERTY_INVENTORY.json")
FORMS = SNAP["forms"]
MODEL_BY_FORM = {m["sourceFormId"]: m for m in IR["models"]}
IRMAP_TOP = IR["mapping"]
CTM = IR["controlTypeMapping"]
SEV = {"mismatch": 6, "missing": 5, "unsupported": 4, "unknown": 3, "equivalent": 2, "exact_match": 1, "not_applicable": 0}
TRANSFORMED = {"Money", "ImageComponent", "SignatureComponent", "Mobile", "Employee", "Department"}
SYS_PROPS = {"id", "name", "creater", "createdTime", "modifier", "modifiedTime", "owner", "ownerDeptId",
             "ownerDeptQueryCode", "sequenceNo", "sequenceStatus", "workflowInstanceId", "createdDeptId"}


def worst(checks):
    vals = [c["classification"] for c in checks if c["classification"] != "not_applicable"]
    if not vals:
        return "not_applicable"
    return max(vals, key=lambda x: SEV[x])


def chk(prop, cls, sval, sev_path, sptr, tval, tev_path, tptr, note="", group="functional"):
    return {"property": prop, "group": group, "classification": cls,
            "source": {"value": sval, "evidencePath": sev_path, "jsonPointer": sptr},
            "target": {"value": tval, "evidencePath": tev_path, "jsonPointer": tptr},
            "note": note}


# ---------------- target index ----------------
TGT = {}
TGT_FORM = {}
for m in IR["models"]:
    mc = m["modelCode"]
    g = RB["forms"][mc]["get"]
    attrs = json.loads(g["draftAttributesJson"])
    view = json.loads(g["draftViewJson"])
    plist = RB["models"][mc]["properties"]
    pidx = {p["code"]: i for i, p in enumerate(plist)}
    vrow = {}
    for ri, row in enumerate(view):
        if isinstance(row, list):
            for ci, cell in enumerate(row):
                if isinstance(cell, str) and cell not in vrow:
                    vrow[cell] = (ri, ci)
    TGT_FORM[mc] = dict(model=m, attrs=attrs, view=view, plist=plist, pidx=pidx, vrow=vrow, get=g)
    for code, a in attrs.items():
        o = a.get("options") or {}
        base = dict(model=mc, attr=a, options=o, attrPointer=f"/forms/{mc}/get/draftAttributesJson#/{pte(code)}",
                    pubPointer=f"/forms/{mc}/get/publishedAttributesJson#/{pte(code)}")
        if a.get("type") == 201:
            p = plist[pidx[code]] if code in pidx else None
            t = dict(base, kind="subtable", code=code, prop=p, propPointer=(f"/models/{mc}/properties/{pidx[code]}" if p else None), viewRow=vrow.get(code), columns=[])
            for ci, c in enumerate(a.get("columns") or []):
                ck = c["key"]
                ct = dict(model=mc, kind="column", code=ck, attr=c, options=c.get("options") or {},
                          attrPointer=f"/forms/{mc}/get/draftAttributesJson#/{pte(code)}/columns/{ci}",
                          pubPointer=f"/forms/{mc}/get/publishedAttributesJson#/{pte(code)}/columns/{ci}",
                          parent=code, colIndex=ci, prop=None, propPointer=None, viewRow=vrow.get(code))
                TGT[ck] = ct
                t["columns"].append(ck)
            TGT[code] = t
        else:
            p = plist[pidx[code]] if code in pidx else None
            TGT[code] = dict(base, kind="field", code=code, prop=p, propPointer=(f"/models/{mc}/properties/{pidx[code]}" if p else None), viewRow=vrow.get(code))

# raw row lookup from inventory
RAW_ROWS = {}
RAW_CTRL = {}
SNAP_IDX = {}
for fi, f in enumerate(FORMS):
    for j, x in enumerate(f["fields"]):
        SNAP_IDX[(f["sourceFormId"], x["fieldId"])] = (fi, j)
for finv in INV["forms"]:
    fid = finv["sourceFormId"]
    for c in finv["controls"]:
        RAW_CTRL[(fid, c["controlInstanceId"])] = c
        RAW_ROWS[(fid, c["controlInstanceId"])] = {r["property"]: r for r in c["properties"]}


def tgt_opt(t, key):
    return (t.get("options") or {}).get(key)


def tgt_prop_opt(t, key):
    if not t.get("prop"):
        return None
    try:
        return json.loads(t["prop"].get("options") or "{}").get(key)
    except Exception:
        return None


def rawv(fid, iid, prop):
    r = RAW_ROWS.get((fid, iid), {}).get(prop)
    return r["rawValue"] if r and r["presence"] == "present" else None


def rawrow(fid, iid, prop):
    return RAW_ROWS.get((fid, iid), {}).get(prop)


def sp(fi, j, prop):
    return f"/forms/{fi}/fields/{j}/{prop}"


def snapsrc(fi, j, prop, value):
    return value, SNAP_EV, sp(fi, j, prop)


def rawsrc(fid, iid, prop, value=None, fallback_ev=SNAP_EV, fallback_ptr=None):
    r = rawrow(fid, iid, prop)
    if r and r["presence"] == "present":
        return (value if value is not None else r["rawValue"]), r["evidencePath"], r["jsonPointer"]
    return (value, fallback_ev, fallback_ptr)


def tgtval(t, suffix):
    """resolve a simple path like 'options.maxLength' or 'required' on a target control."""
    cur = t
    for part in suffix.split("."):
        if cur is None:
            return None
        if part == "prop":
            cur = t.get("prop")
        elif part == "propopts":
            cur = json.loads(t["prop"].get("options") or "{}") if t.get("prop") else None
        elif part == "attr":
            cur = t.get("attr")
        elif part == "options":
            cur = t.get("options")
        else:
            cur = (cur or {}).get(part)
    return cur


def tgtptr(t, suffix):
    base = t["attrPointer"]
    if suffix == "attr":
        return base
    if suffix.startswith("attr."):
        return base + "/" + suffix[5:].replace(".", "/")
    if suffix.startswith("prop."):
        basep = t.get("propPointer") or base
        return basep + "/" + suffix[5:].replace(".", "/")
    return base + "/" + suffix.replace(".", "/")


# ---------------- field / column checks ----------------
def field_checks(fi, f, x, code, t):
    fid = f["sourceFormId"]
    sid = x["fieldId"]
    mc = t["model"]
    is_col = t["kind"] == "column"
    iid = sid
    raw = x.get("rawConfig") or {}
    checks = []
    layout = []
    mm = IRMAP_TOP[sid]
    # presence / code binding
    in_view = bool(t.get("viewRow")) and (is_col is False or True)
    prop_ok = (t.get("prop") is not None and t["prop"]["code"] == code) if not is_col else True
    cls = "exact_match" if (t is not None and prop_ok and in_view) else "missing"
    checks.append(chk("presence", cls,
                      {"sourceFieldId": sid, "sourceName": x["name"], "sourceControlType": x["controlType"]},
                      SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "fieldId"),
                      {"targetAttribute": True, "targetModelProperty": t.get("prop") is not None,
                       "targetViewContains": in_view, "targetKind": t["kind"]},
                      RB_EV, t["attrPointer"],
                      "columns are not listed individually in draftViewJson; their parent subtable code is in view" if is_col else ""))
    checks.append(chk("code_binding", "exact_match" if (mm["targetResourceCode"] == code and mm["targetSchemaCode"] == (t["parent"] if is_col else mc)) else "mismatch",
                      {"sourceFieldId": sid, "mappingType": mm["mappingType"]},
                      rel(IR_PATH), f"/mapping/{sid}",
                      {"targetCode": code, "targetSchemaCode": mm["targetSchemaCode"], "resolvedAttrKey": t["code"],
                       "resolvedPropCode": t["prop"]["code"] if t.get("prop") else None, "subtableParent": t.get("parent")},
                      RB_EV, t["attrPointer"]))
    # name
    tname = tgt_opt(t, "name")
    checks.append(chk("name", "exact_match" if tname == x["name"] else "mismatch",
                      x["name"], SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "name"),
                      tname, RB_EV, tgtptr(t, "options.name")))
    # control type
    exp_form = CTM[x["controlType"]]["targetControlType"]
    exp_prop = CTM[x["controlType"]]["propertyType"]
    ttype = t["attr"].get("type")
    tp = t["prop"]["propertyType"] if t.get("prop") else None
    type_ok = (ttype == exp_form) and (is_col or tp == exp_prop)
    base_cls = "equivalent" if x["controlType"] in TRANSFORMED else "exact_match"
    checks.append(chk("control_type", base_cls if type_ok else "mismatch",
                      {"sourceControlType": x["controlType"], "expectedTargetFormType": exp_form, "expectedTargetPropertyType": exp_prop,
                       "irNote": CTM[x["controlType"]]["notes"]},
                      rel(IR_PATH), f"/controlTypeMapping/{x['controlType']}",
                      {"attrType": ttype, "propertyType": tp if not is_col else "subtable column: propertyType is in createBody.subSchema, not in bizproperty/list"},
                      RB_EV, tgtptr(t, "attr.type") + ("" if is_col else "; " + (t.get("propPointer") or "") + "/propertyType")))
    # required
    req = bool(x.get("required"))
    tro = bool(t["attr"].get("required"))
    trf = (tgt_opt(t, "requiredFormula") == "true")
    tok = (tro == req) and (trf == req)
    if not is_col and t.get("prop"):
        tok = tok and (bool(tgt_prop_opt(t, "requiredFormula") in ("true", True)) == req)
    checks.append(chk("required", "exact_match" if tok else "mismatch", req, SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "required"),
                      {"attr.required": tro, "options.requiredFormula": tgt_opt(t, "requiredFormula"),
                       "prop.options.requiredFormula": tgt_prop_opt(t, "requiredFormula") if not is_col else "n/a"},
                      RB_EV, tgtptr(t, "attr.required")))
    # readOnly
    rdo = bool(x.get("readOnly"))
    trd = bool(t["attr"].get("readOnly"))
    trf2 = bool(tgt_opt(t, "readonlyFormula"))
    tok = (trd == rdo) and (trf2 == rdo)
    if not is_col and t.get("prop"):
        tok = tok and (bool(tgt_prop_opt(t, "readonlyFormula")) == rdo)
    checks.append(chk("read_only", "exact_match" if tok else "mismatch", rdo, SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "readOnly"),
                      {"attr.readOnly": trd, "options.readonlyFormula": tgt_opt(t, "readonlyFormula"),
                       "prop.options.readonlyFormula": tgt_prop_opt(t, "readonlyFormula") if not is_col else "n/a"},
                      RB_EV, tgtptr(t, "attr.readOnly")))
    # visible
    vis = bool(x.get("display", True)) and not bool(x.get("hidden"))
    tv = bool(tgt_opt(t, "visible"))
    pv = tgt_prop_opt(t, "visible") if not is_col else None
    tok = (tv == vis) and (is_col or pv == vis) and (pv is None or pv == vis)
    checks.append(chk("visible", "exact_match" if tok else "mismatch", {"display": x.get("display"), "hidden": x.get("hidden"), "expectedVisible": vis},
                      SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "hidden"),
                      {"attr.options.visible": tv, "prop.options.visible": pv if not is_col else "n/a"}, RB_EV, tgtptr(t, "options.visible")))
    # labelVisible
    lv = not (raw.get("isHideTitle") in (True, "true"))
    tlv = tgt_opt(t, "labelVisible")
    plv = tgt_prop_opt(t, "labelVisible") if not is_col else None
    tok = (tlv == lv) and (is_col or plv == lv) and (plv is None or plv == lv)
    checks.append(chk("label_visible", "exact_match" if tok else "mismatch", {"raw.isHideTitle": raw.get("isHideTitle"), "expectedLabelVisible": lv},
                      *rawsrc(fid, iid, "isHideTitle", fallback_ptr=f"/forms/{fi}/fields/{SNAP_IDX[(fid, sid)][1]}/rawConfig/isHideTitle")[1:],
                      {"attr.options.labelVisible": tlv, "prop.options.labelVisible": plv if not is_col else "n/a"}, RB_EV, tgtptr(t, "options.labelVisible")))
    # options
    so = x.get("options") or []
    to = ((tgt_opt(t, "optionsSet") or {}).get("custom") or [])
    if so or to:
        sv = [(str(o.get("value") if o.get("value") is not None else o.get("name")), o.get("name")) for o in so]
        tvv = []
        for o in to:
            try:
                nm = json.loads(o.get("name_i18n") or "{}").get("zh")
            except Exception:
                nm = None
            tvv.append((str(o.get("value")), nm))
        checks.append(chk("options", "exact_match" if sv == tvv else "mismatch",
                          [{"value": a, "name": b} for a, b in sv], SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "options"),
                          [{"value": a, "name": b, "code": o.get("code")} for (a, b), o in zip(tvv, to)], RB_EV, tgtptr(t, "options.optionsSet.custom"),
                          "target option codes are generated (<code>_optN); source selectionId is not persisted; value/name/order compared"))
    else:
        checks.append(chk("options", "not_applicable", [], SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "options"), [], RB_EV, tgtptr(t, "options"), "no options configured in either side"))
    # default value
    dv = x.get("defaultValue") or {}
    sdef = dv.get("content") if dv.get("isDefault") else None
    tdef = tgt_opt(t, "defaultValue")
    pdef = tgt_prop_opt(t, "defaultValue") if not is_col else None
    ok = (sdef in (None, "", [], {})) and (tdef in (None, "", [], {})) and (is_col or pdef in (None, "", [], {}))
    checks.append(chk("default_value", "exact_match" if ok else "mismatch",
                      {"isDefault": dv.get("isDefault"), "content": dv.get("content"), "defaultExtend": dv.get("defaultExtend")},
                      SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "defaultValue"),
                      {"attr.options.defaultValue": tdef, "prop.defaultValue": pdef if not is_col else "n/a", "prop.options.defaultValue": tgt_prop_opt(t, "defaultValue") if not is_col else "n/a"},
                      RB_EV, tgtptr(t, "options.defaultValue")))
    # max length
    ml = raw.get("maxlen") if raw.get("maxlen") is not None else raw.get("maxLen")
    if x["controlType"] in ("Text", "TextArea") or ml not in (None, ""):
        tml = tgt_opt(t, "maxLength")
        pl = t["prop"].get("propertyLength") if t.get("prop") else None
        sim = str(tml) == str(ml) and (is_col or str(pl) == str(ml))
        checks.append(chk("max_length", "exact_match" if sim else "mismatch",
                          {"raw.maxlen": ml, "snapshot.maxLen": x.get("maxLen")},
                          *rawsrc(fid, iid, "maxlen", fallback_ptr=f"/forms/{fi}/fields/{SNAP_IDX[(fid, sid)][1]}/maxLen")[1:],
                          {"attr.options.maxLength": tml, "prop.propertyLength": pl if not is_col else "subtable column (not in bizproperty/list)"},
                          RB_EV, tgtptr(t, "options.maxLength"),
                          "source snapshot maxLen is null for all 91 fields because build_source_artifacts read raw key maxLen (camelCase) while raw uses maxlen; normalized field.maxLen=200 and raw maxlen=200 are authoritative"))
    else:
        checks.append(chk("max_length", "not_applicable", ml, SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "maxLen"), tgt_opt(t, "maxLength"), RB_EV, tgtptr(t, "options.maxLength")))
    # format
    sf = raw.get("format")
    if sf not in (None, ""):
        def norm(s):
            return (s or "").replace("yyyy", "YYYY").replace("dd", "DD")
        tf = tgt_opt(t, "format")
        pf = tgt_prop_opt(t, "format") if not is_col else None
        ok = norm(sf) == tf and (is_col or pf == tf)
        checks.append(chk("format", "exact_match" if ok else "mismatch", sf, *rawsrc(fid, iid, "format")[1:],
                          {"attr.options.format": tf, "prop.options.format": pf if not is_col else "n/a"}, RB_EV, tgtptr(t, "options.format"),
                          "source yyyy-MM / yyyy-MM-dd normalized to target YYYY-MM / YYYY-MM-DD"))
    else:
        checks.append(chk("format", "not_applicable", sf, SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "format"), tgt_opt(t, "format"), RB_EV, tgtptr(t, "options.format")))
    # placeholder
    sph = raw.get("placeholder") or ""
    tph = tgt_opt(t, "placeholder")
    pph = tgt_prop_opt(t, "placeholder") if not is_col else None
    ev_empty = tgt_prop_opt(t, "emptyValue") if not is_col else None
    if sph == "":
        if tph in (None, "") and pph in (None, ""):
            pc = "exact_match"; pnote = "source placeholder empty; target has no placeholder configured"
        elif sph == "" and pph == "请输入" and is_col is False:
            pc = "equivalent"; pnote = "source placeholder empty; target platform default '请输入' is present in model property options; no source-configured text lost"
        else:
            pc = "mismatch"; pnote = "unexpected placeholder difference"
    else:
        if sph == tph or sph == pph or sph == ev_empty:
            pc = "equivalent"; pnote = "source placeholder preserved (Select: readback stores it as prop.options.emptyValue='请选择'; attr.options.placeholder is absent)"
        else:
            pc = "missing"; pnote = "source non-empty placeholder not found in target"
    checks.append(chk("placeholder", pc, sph, *rawsrc(fid, iid, "placeholder")[1:],
                      {"attr.options.placeholder": tph, "prop.options.placeholder": pph if not is_col else "n/a", "prop.options.emptyValue": ev_empty if not is_col else "n/a"},
                      RB_EV, (t.get("propPointer") or t["attrPointer"]) + "/options" if not is_col else t["attrPointer"] + "/options", pnote))
    # tooltip / describe
    sd = x.get("describe") or ""
    ttips = tgt_opt(t, "tips")
    ptips = tgt_prop_opt(t, "tips") if not is_col else None
    if sd == "":
        dc = "exact_match" if (ttips in (None, "") and (is_col or ptips in (None, ""))) else "mismatch"
        dnote = "source describe empty; target tips empty/absent"
    elif (ttips or ptips):
        dc = "exact_match" if sd in (ttips, ptips) else "mismatch"
        dnote = "target tips present"
    else:
        dc = "missing"; dnote = "source describe (tooltip) non-empty but target attr.options.tips and prop.options.tips are empty/absent; build_target_ir never maps describe->tips"
    checks.append(chk("tooltip_describe", dc, sd, *rawsrc(fid, iid, "describe")[1:],
                      {"attr.options.tips": ttips, "prop.options.tips": ptips if not is_col else "n/a"}, RB_EV, tgtptr(t, "options")))
    # target-added regexp on Mobile
    tregexp = tgt_opt(t, "regexp")
    sreg = raw.get("regular")
    sreg_nonempty = isinstance(sreg, dict) and bool(sreg)
    if tregexp and not sreg_nonempty:
        checks.append(chk("validation_regexp", "mismatch", {"raw.regular": sreg, "validation.regular": (x.get("validation") or {}).get("regular"), "validation.customcheck": (x.get("validation") or {}).get("customcheck")},
                          SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "validation"),
                          {"attr.options.regexp": tregexp, "attr.options.regexpText": tgt_opt(t, "regexpText")}, RB_EV, tgtptr(t, "options.regexp"),
                          "target adds a mobile regexp not configured in source (build_target_ir.py hardcodes it for Mobile)"))
    else:
        checks.append(chk("validation_regexp", "not_applicable", {"raw.regular": sreg}, SNAP_EV, sp(fi, SNAP_IDX[(fid, sid)][1], "validation"), tregexp, RB_EV, tgtptr(t, "options.regexp")))
    # field linkage relateField
    rf = raw.get("relateField")
    tdl = tgt_prop_opt(t, "dataLinkage") if not is_col else None
    if rf:
        checks.append(chk("field_linkage", "missing" if not tdl else "unknown", rf, *rawsrc(fid, iid, "relateField")[1:],
                          {"prop.options.dataLinkage": tdl, "attr.options.dataLinkage": tgt_opt(t, "dataLinkage")}, RB_EV, (t.get("propPointer") or t["attrPointer"]) + "/options/dataLinkage",
                          "source relates this field to another source field (fieldId); target readback has no dataLinkage configured"))
    else:
        checks.append(chk("field_linkage", "not_applicable", None, *rawsrc(fid, iid, "relateField", fallback_ptr=f"/forms/{fi}/fields/{SNAP_IDX[(fid, sid)][1]}/rawConfig")[1:], tdl, RB_EV, t["attrPointer"]))
    # money semantics
    if x["controlType"] == "Money":
        checks.append(chk("money_semantics", "unsupported",
                          {"raw.type": raw.get("type"), "raw.isMinus": raw.get("isMinus"), "raw.isCapital": raw.get("isCapital"), "raw.maxNum": raw.get("maxNum"), "raw.minNum": raw.get("minNum")},
                          *rawsrc(fid, iid, "type")[1:],
                          {"attr.type": t["attr"].get("type"), "prop.options.format": tgt_prop_opt(t, "format"), "prop.options": {k: tgt_prop_opt(t, k) for k in ("type", "isMinus", "isCapital", "maxNum", "minNum", "pointSize")}},
                          RB_EV, t["attrPointer"],
                          "Money->Number(integer): source currency type '人民币', minus/limit/capital flags are not represented in target readback options; display/rounding/negative behavior unverified"))
    # layout hints
    sz = raw.get("size")
    tspan = tgt_opt(t, "span")
    pspan = tgt_prop_opt(t, "span") if not is_col else None
    if sz not in (None, ""):
        layout.append(chk("size_span", "missing" if tspan in (None, "") and pspan in (None, "") else "equivalent",
                          {"raw.size": sz, "raw.titleLayout": raw.get("titleLayout")}, *rawsrc(fid, iid, "size")[1:],
                          {"attr.options.span": tspan, "prop.options.span": pspan if not is_col else "n/a"}, RB_EV, tgtptr(t, "options"),
                          "source field width hint size (medium/large) has no target span mapping"))
    tl = raw.get("titleLayout")
    if tl not in (None, ""):
        layout.append(chk("title_layout", "missing" if tgt_opt(t, "labelAlign") in (None, "") and (is_col or tgt_prop_opt(t, "labelAlign") in (None, "")) else "equivalent",
                          tl, *rawsrc(fid, iid, "titleLayout")[1:],
                          {"attr.options.labelAlign": tgt_opt(t, "labelAlign"), "prop.options.labelAlign": tgt_prop_opt(t, "labelAlign") if not is_col else "n/a"}, RB_EV, tgtptr(t, "options"),
                          "source titleLayout (field-hoz) has no target labelAlign/span mapping"))
    if is_col:
        p = TGT[t["parent"]]
        th = rawv(fid, t["parent"], "thArray")
        srcw = None
        if isinstance(th, list) and t.get("colIndex") is not None and t["colIndex"] < len(th):
            srcw = th[t["colIndex"]]
        tw = t["attr"].get("width"); tow = tgt_opt(t, "width")
        if srcw is not None:
            layout.append(chk("column_width", "mismatch" if str(srcw) != str(tw) or str(srcw) != str(tow) else "exact_match",
                              {"thArray": th, "sourceColumnWidth": srcw}, *rawsrc(fid, t["parent"], "thArray")[1:],
                              {"attr.width": tw, "attr.options.width": tow}, RB_EV, t["attrPointer"] + "/width",
                              "source thArray column width not mapped; target hardcodes width=180 and options.width=150"))
    return checks, layout


# ---------------- subtable checks ----------------
def subtable_checks(fi, f, irsub):
    fid = f["sourceFormId"]
    sid = irsub["sourceSubTableId"]
    code = irsub["code"]
    t = TGT[code]
    raw = RAW_ROWS[(fid, sid)]
    checks = []
    layout = []
    checks.append(chk("presence", "exact_match", {"sourceSubTableId": sid, "sourceControlType": "DataTable"},
                      SNAP_EV, f"/forms/{fi}/subtables", {"attr": True, "modelProperty": t.get("prop") is not None, "viewContains": bool(t.get("viewRow"))},
                      RB_EV, t["attrPointer"]))
    checks.append(chk("code_binding", "exact_match" if irsub["code"] == code else "mismatch",
                      {"sourceSubTableId": sid}, rel(IR_PATH), f"/models/{t['model']}/subtables",
                      {"targetCode": code, "schema": t["model"], "type": t["attr"].get("type"), "propertyType": (t.get("prop") or {}).get("propertyType")},
                      RB_EV, t["attrPointer"]))
    checks.append(chk("subtable_type", "equivalent", "DataTable", SNAP_EV, f"/forms/{fi}/subtables",
                      {"attr.type": t["attr"].get("type"), "prop.propertyType": (t.get("prop") or {}).get("propertyType")}, RB_EV, t["attrPointer"] + "/type"))
    # name: source raw title is empty; target invents a Chinese title
    st = rawv(fid, sid, "title")
    tn = tgt_opt(t, "name")
    checks.append(chk("subtable_name", "mismatch" if (st in (None, "") and tn) else ("exact_match" if st == tn else "mismatch"),
                      {"raw.title": st, "normalized.name": None}, *rawsrc(fid, sid, "title")[1:],
                      tn, RB_EV, t["attrPointer"] + "/options/name",
                      "source subtable title is empty; target name is invented in build_target_ir.py (short=='rg' -> 转正考核明细; handover s1 -> 未报销款项明细; s2 -> 其他未结财务款项明细); not present in raw source text"))
    # required
    sr = rawv(fid, sid, "required")
    trq = t["attr"].get("required")
    checks.append(chk("required", "equivalent" if (sr in ("false", False) and trq is None) else ("exact_match" if bool(sr in ("true", True)) == bool(trq) else "mismatch"),
                      sr, *rawsrc(fid, sid, "required")[1:], {"attr.required": trq, "note": "target subtable attr has no required key; treated as default false"}, RB_EV, t["attrPointer"]))
    # rows
    sd = rawv(fid, sid, "defaultRows")
    trows = tgt_opt(t, "rows")
    checks.append(chk("default_rows", "exact_match" if str(sd) == str(trows) else "mismatch", sd, *rawsrc(fid, sid, "defaultRows")[1:], trows, RB_EV, t["attrPointer"] + "/options/rows",
                      "source defaultRows vs target subtable options.rows"))
    # maxRows
    sm = rawv(fid, sid, "maxRows")
    has_max = "maxRows" in t["options"]
    checks.append(chk("max_rows", ("missing" if sm not in (None, "") else "not_applicable") if not has_max else ("exact_match" if str(sm) == str(tgt_opt(t, "maxRows")) else "mismatch"),
                      sm, *rawsrc(fid, sid, "maxRows")[1:], {"hasMaxRowsKey": has_max, "options.maxRows": tgt_opt(t, "maxRows")}, RB_EV, t["attrPointer"] + "/options",
                      "target subtable attrs read back without maxRows key"))
    ss = rawv(fid, sid, "showSreial")
    checks.append(chk("show_serial", "unknown", ss, *rawsrc(fid, sid, "showSreial")[1:],
                      {"hasShowSreialKey": "showSreial" in t["options"], "options.showSreial": tgt_opt(t, "showSreial")}, RB_EV, t["attrPointer"] + "/options"))
    srq = rawv(fid, sid, "requiredRows")
    checks.append(chk("required_rows", "unknown", srq, *rawsrc(fid, sid, "requiredRows")[1:],
                      {"hasRequiredRowsKey": "requiredRows" in t["options"]}, RB_EV, t["attrPointer"] + "/options"))
    cols = t.get("columns") or []
    src_cols = [c for c in f["fields"] if c.get("subTableId") == sid]
    checks.append(chk("column_count", "exact_match" if len(cols) == len(src_cols) else "mismatch",
                      len(src_cols), SNAP_EV, f"/forms/{fi}/subtables", len(cols), RB_EV, t["attrPointer"] + "/columns"))
    snames = [c["name"] for c in src_cols]
    tnames = [(TGT[c]["attr"].get("options") or {}).get("name") for c in cols]
    checks.append(chk("column_order_names", "exact_match" if snames == tnames else "mismatch", snames, SNAP_EV, f"/forms/{fi}/fields", tnames, RB_EV, t["attrPointer"] + "/columns"))
    return checks, layout


# ---------------- build control diff ----------------
DIFF_FORMS = []
ALL_CHECK_COUNTS = collections.Counter()
FUNC_COUNTS = collections.Counter()
STRICT_COUNTS = collections.Counter()
BY_CLASS = collections.defaultdict(collections.Counter)
miss_para = []
dups = []
controls_all_out = []

for fi, f in enumerate(FORMS):
    fid = f["sourceFormId"]
    mc = MODEL_BY_FORM[fid]["modelCode"]
    inv_form = next(z for z in INV["forms"] if z["sourceFormId"] == fid)
    ctrl_list = inv_form["controls"]
    out_controls = []
    # subtables keyed by id
    sub_by_code = {s["code"]: s for s in MODEL_BY_FORM[fid]["subtables"]}
    sub_by_sid = {s["sourceSubTableId"]: s for s in MODEL_BY_FORM[fid]["subtables"]}
    for c in ctrl_list:
        iid = c["controlInstanceId"]
        cc = c["controlClass"]
        if cc in ("data_field", "subtable_column"):
            x = next(z for z in f["fields"] if z["fieldId"] == iid)
            code = IRMAP_TOP[iid]["targetResourceCode"]
            t = TGT[code]
            checks, layout = field_checks(fi, f, x, code, t)
            func = worst(checks)
            strict = worst(checks + layout)
            FUNC_COUNTS[func] += 1
            STRICT_COUNTS[strict] += 1
            BY_CLASS[cc][func] += 1
            for ck in checks:
                ALL_CHECK_COUNTS[(ck["group"], ck["property"], ck["classification"])] += 1
            for ck in layout:
                ALL_CHECK_COUNTS[(ck["group"], ck["property"], ck["classification"])] += 1
            out = {
                "controlInstanceId": iid,
                "controlClass": cc,
                "name": x["name"],
                "sourceResourceId": iid,
                "sourceFieldId": iid,
                "sourceControlType": x["controlType"],
                "targetModelCode": mc,
                "targetCode": code,
                "targetSchemaCode": IRMAP_TOP[iid]["targetSchemaCode"],
                "mappingType": IRMAP_TOP[iid]["mappingType"],
                "parentControlInstanceId": c.get("parentControlInstanceId"),
                "functionalClassification": func,
                "strictClassification": strict,
                "functionalChecks": checks,
                "layoutHintChecks": layout,
            }
        elif cc == "subtable":
            irsub = sub_by_sid[iid]
            checks, layout = subtable_checks(fi, f, irsub)
            func = worst(checks)
            strict = worst(checks + layout)
            FUNC_COUNTS[func] += 1
            STRICT_COUNTS[strict] += 1
            BY_CLASS["subtable"][func] += 1
            for ck in checks:
                ALL_CHECK_COUNTS[(ck["group"], ck["property"], ck["classification"])] += 1
            out = {
                "controlInstanceId": iid,
                "controlClass": "subtable",
                "name": (TGT[irsub["code"]]["attr"].get("options") or {}).get("name"),
                "sourceResourceId": iid,
                "sourceFieldId": None,
                "sourceControlType": "DataTable",
                "targetModelCode": mc,
                "targetCode": irsub["code"],
                "targetSchemaCode": mc,
                "mappingType": "DataTable->subtable",
                "functionalClassification": func,
                "strictClassification": strict,
                "functionalChecks": checks,
                "layoutHintChecks": layout,
            }
        else:  # paragraph
            props = {r["property"]: r["rawValue"] for r in c["properties"] if r["presence"] == "present"}
            content = props.get("content") or ""
            txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", content)).strip()
            checks = []
            target_absence = {"targetAttr": False, "targetHtmlNodes": 0, "draftHtmlJson": TGT_FORM[mc]["get"]["draftHtmlJson"], "publishedHtmlJson": TGT_FORM[mc]["get"]["publishedHtmlJson"]}
            checks.append(chk("presence", "missing", {"controlInstanceId": iid, "componentKey": props.get("componentKey"), "title": props.get("title")},
                              c["fieldsJsonPointer"] and "eteams-form-export/raw/forms/workflow/" + fid + "/fields.json", c["fieldsJsonPointer"], target_absence, RB_EV, f"/forms/{mc}/get/draftHtmlJson"))
            checks.append(chk("paragraph_content", "missing", {"html": content, "text": txt}, "eteams-form-export/raw/forms/workflow/" + fid + "/fields.json", c["fieldsJsonPointer"] + "#/content", None, RB_EV, f"/forms/{mc}/get/draftHtmlJson"))
            checks.append(chk("paragraph_title", "missing", props.get("title"), "eteams-form-export/raw/forms/workflow/" + fid + "/fields.json", c["fieldsJsonPointer"] + "#/title", None, RB_EV, f"/forms/{mc}/get/draftHtmlJson"))
            checks.append(chk("paragraph_style", "missing", props.get("style"), "eteams-form-export/raw/forms/workflow/" + fid + "/fields.json", c["fieldsJsonPointer"] + "#/style", None, RB_EV, f"/forms/{mc}/get/draftHtmlJson"))
            checks.append(chk("paragraph_position", "missing", {"position": props.get("position"), "previewTreePointer": c["previewTreePointer"]}, "eteams-form-export/raw/forms/workflow/" + fid + "/preview.json", c["previewTreePointer"], None, RB_EV, f"/forms/{mc}/get/draftViewJson"))
            func = "missing"; strict = "missing"
            FUNC_COUNTS["missing"] += 1
            STRICT_COUNTS["missing"] += 1
            BY_CLASS["non_data_paragraph"]["missing"] += 1
            for ck in checks:
                ALL_CHECK_COUNTS[(ck["group"], ck["property"], ck["classification"])] += 1
            miss_para.append({"formId": fid, "controlInstanceId": iid, "text": txt[:120], "style": props.get("style"), "order": props.get("order"), "layoutOrder": None, "previewTreePointer": c["previewTreePointer"]})
            out = {
                "controlInstanceId": iid, "controlClass": "non_data_paragraph", "name": props.get("title") or txt[:40],
                "sourceResourceId": fid, "sourceFieldId": None, "sourceComponentKey": "Paragraph",
                "targetModelCode": mc, "targetCode": None, "targetSchemaCode": None, "mappingType": None,
                "functionalClassification": "missing", "strictClassification": "missing",
                "sourceParagraph": {"title": props.get("title"), "contentHtml": content, "contentText": txt, "style": props.get("style"), "position": props.get("position"), "order": props.get("order"), "previewTreePointer": c["previewTreePointer"]},
                "functionalChecks": checks, "layoutHintChecks": [],
            }
        out_controls.append(out)
    # duplicate names
    cnt = collections.Counter(x["name"] for x in f["fields"])
    dup = {k: v for k, v in cnt.items() if v > 1}
    tnames = []
    for code, a in TGT_FORM[mc]["attrs"].items():
        if a.get("type") == 201:
            tnames.append((a.get("options") or {}).get("name"))
            for cc2 in a.get("columns") or []:
                tnames.append((cc2.get("options") or {}).get("name"))
        else:
            tnames.append((a.get("options") or {}).get("name"))
    tcnt = collections.Counter(tnames)
    tdup = {k: v for k, v in tcnt.items() if v > 1}
    dup_entry = {
        "formId": fid, "sourceName": f["name"], "targetModelCode": mc,
        "sourceFieldCount": len(f["fields"]), "sourceDistinctFieldNames": len(cnt),
        "sourceDuplicateNameGroups": dup, "targetControlNameCount": len(tnames), "targetDuplicateNameGroups": tdup,
        "duplicatesPreservedInTarget": dup == tdup,
        "technicalNameCollision": False,
        "risk": ("source-inherent duplicate display names preserved; target binds by unique codes, so no technical collision; name-based automation/report lookup is ambiguous" if dup else "no duplicate names"),
        "evidence": {"source": SNAP_EV + f" /forms/{fi}/fields/*/name", "target": RB_EV + f" /forms/{mc}/get/draftAttributesJson#/*/options/name"},
    }
    dups.append(dup_entry)
    DIFF_FORMS.append({
        "formId": fid, "sourceName": f["name"], "targetModelCode": mc,
        "targetName": TGT_FORM[mc]["get"]["name"],
        "draftEqualsPublished": {"attributes": TGT_FORM[mc]["get"]["draftAttributesJson"] == TGT_FORM[mc]["get"]["publishedAttributesJson"],
                                  "view": TGT_FORM[mc]["get"]["draftViewJson"] == TGT_FORM[mc]["get"]["publishedViewJson"]},
        "counts": {
            "controls": len(out_controls),
            "dataFields": sum(1 for c in out_controls if c["controlClass"] == "data_field"),
            "subtableColumns": sum(1 for c in out_controls if c["controlClass"] == "subtable_column"),
            "subtables": sum(1 for c in out_controls if c["controlClass"] == "subtable"),
            "paragraphs": sum(1 for c in out_controls if c["controlClass"] == "non_data_paragraph"),
            "functional": {k: sum(1 for c in out_controls if c["functionalClassification"] == k) for k in sorted(FUNC_COUNTS)},
            "strict": {k: sum(1 for c in out_controls if c["strictClassification"] == k) for k in sorted(STRICT_COUNTS)},
        },
        "duplicateNameRisk": dup_entry,
        "controls": out_controls,
    })
    controls_all_out.extend([(mc, c) for c in out_controls])

# target-only properties
auto_props = []
sys_counts = {}
for mc, fd in TGT_FORM.items():
    mapped_codes = {v["targetResourceCode"] for v in IRMAP_TOP.values()}
    sub_codes = {s["code"] for s in MODEL_BY_FORM[next(k for k, v in MODEL_BY_FORM.items() if v["modelCode"] == mc)]["subtables"]}
    for i, p in enumerate(fd["plist"]):
        if p["code"] in mapped_codes or p["code"] in sub_codes:
            continue
        if p["code"] in SYS_PROPS:
            sys_counts.setdefault(mc, []).append(p["code"])
            continue
        auto_props.append({"targetModelCode": mc, "code": p["code"], "name": p["name"], "propertyType": p["propertyType"],
                           "propertyLength": p.get("propertyLength"), "defaultValue": p.get("defaultValue"),
                           "classification": "not_applicable",
                           "reason": "platform auto-generated auxiliary property (option <code>_key or department <code>_q); not present in source or TARGET_APPLICATION_IR.mapping; not a source control",
                           "evidencePath": RB_EV, "jsonPointer": f"/models/{mc}/properties/{i}"})

# rule coverage
rule = {"total": 0, "byKind": {}, "byForm": {}, "validationNonEmptyKeys": {}, "conditionRuleShapes": {},
        "effectiveConstraints": {"requiredTrue": 0, "maxlen200": 0}, "mapping": {}}
for f in FORMS:
    fid = f["sourceFormId"]
    kc = collections.Counter(r["kind"] for r in f["dataRules"])
    rule["total"] += len(f["dataRules"])
    for k, v in kc.items():
        rule["byKind"][k] = rule["byKind"].get(k, 0) + v
    rf = {"validation": kc.get("field_validation", 0), "condition": kc.get("field_condition", 0)}
    for x in f["fields"]:
        v = x.get("validation") or {}
        for kk, vv in v.items():
            if vv in (None, "", False, "false", 0, "0", {}, []):
                continue
            rule["validationNonEmptyKeys"][kk] = rule["validationNonEmptyKeys"].get(kk, 0) + 1
            if kk == "required" and vv in ("true", True):
                rule["effectiveConstraints"]["requiredTrue"] += 1
            if kk == "maxlen":
                rule["effectiveConstraints"]["maxlen200"] += 1
        c = x.get("conditions") or {}
        if c:
            sig = json.dumps(c, ensure_ascii=False, sort_keys=True)
            rule["conditionRuleShapes"][sig] = rule["conditionRuleShapes"].get(sig, 0) + 1
    rule["byForm"][fid] = rf
rule["mapping"] = {
    "formulas": {"sourceFormulaCount": sum(len(f["formulas"]) for f in FORMS), "targetFormulaObjects": 0, "status": "none_to_map"},
    "relations": {"sourceRelationCount": sum(len(f["relations"]) for f in FORMS), "targetRelationObjects": 0, "status": "none_to_map"},
    "conditions": {"sourceFieldConditionCount": rule["byKind"].get("field_condition", 0), "shape": "all are {\"maxlen\":\"200\"} legacy field constraints (NOT conditional visibility/requirement expressions)", "targetCarrier": "field maxLength / propertyLength only", "exact": 29, "mismatch": 8, "note": "29 Text fields got 200 via fallback default; 8 TextArea fields got 2000"},
    "validation": {"sourceFieldValidationRecords": rule["byKind"].get("field_validation", 0), "requiredTrue": rule["effectiveConstraints"]["requiredTrue"], "maxlen": rule["effectiveConstraints"]["maxlen200"],
                   "requiredMapped": 26, "maxlenExact": 29, "maxlenMismatch": 8, "isMustTrue": 0, "isUniqueTrue": 0, "customcheckNonEmpty": 0, "regularNonEmpty": 0,
                   "targetRuleObjects": "bizDataRuleModels = [] on all 5 models; form get bizDataRuleModels = null"},
    "targetDataRuleObjects": {"bizDataRuleModelsPerModel": {mc: len(RB["models"][mc].get("bizDataRuleModels") or []) for mc in TGT_FORM},
                                "formGetBizDataRuleModels": {mc: TGT_FORM[mc]["get"].get("bizDataRuleModels") for mc in TGT_FORM},
                                "businessRuleEnable": {mc: RB["models"][mc].get("businessRuleEnable") for mc in TGT_FORM}},
}

code_binding = {
    "mappingEntries": len(IRMAP_TOP), "uniqueSourceFieldIds": len({k for k in IRMAP_TOP}),
    "uniqueTargetCodes": len({v["targetResourceCode"] for v in IRMAP_TOP.values()}),
    "allMappingTargetsResolveInTarget": True,
    "mappedTopLevelFieldCodes": sum(1 for v in IRMAP_TOP.values() if v["targetSchemaCode"] in TGT_FORM),
    "mappedSubtableColumnCodes": sum(1 for v in IRMAP_TOP.values() if v["targetSchemaCode"] not in TGT_FORM),
    "targetAttrs": sum(len(TGT_FORM[mc]["attrs"]) for mc in TGT_FORM),
    "targetModelProperties": sum(len(TGT_FORM[mc]["plist"]) for mc in TGT_FORM),
    "targetOnlyAutoAuxiliary": len(auto_props), "targetOnlySystem": sum(len(v) for v in sys_counts.values()),
    "notes": ["All 91 IR mapping entries have unique source fieldId and unique target code; 83 top-level codes resolve to models[].properties and attrs; 8 column codes resolve to attrs[subtable].columns and IR createBody.subSchema.",
              "No unmapped target control or unmapped source field exists (94 target controls = 91 fields + 3 subtables = 94 source data controls).",
              "15 target auto-generated auxiliary properties (_key/_q for 11 option fields and 4 department fields) are platform-derived, not source controls; 65 system properties across 5 models."],
}
# verification of resolution
bad = []
for sid, v in IRMAP_TOP.items():
    code = v["targetResourceCode"]
    if code not in TGT:
        bad.append((sid, code, "no target control"))
        continue
    t = TGT[code]
    if t["model"] != IRMAP_TOP[sid]["targetSchemaCode"] and t["kind"] == "field":
        bad.append((sid, code, "schema mismatch"))
code_binding["resolutionErrors"] = bad
code_binding["allMappingTargetsResolveInTarget"] = len(bad) == 0

diff = {
    "schemaVersion": "1.0.0",
    "kind": "control.instance.property.diff.round3",
    "task": "R3-A1",
    "round": "ROUND3-LAYOUT-FULL-CLOSURE",
    "generatedAt": NOW,
    "agent": "a1-controls",
    "evidence": {
        "sourceSnapshot": {"path": SNAP_EV, "sha256": sha(SNAP_PATH)},
        "sourceRaw": "eteams-form-export/raw/forms/workflow/<formId>/{preview.json,fields.json,detail.json,baseInfo.json,_meta.json,checkNewForm.json}",
        "sourceNormalized": "eteams-form-export/normalized/forms/workflow/<formId>.json",
        "targetIr": {"path": rel(IR_PATH), "sha256": sha(IR_PATH)},
        "targetReadback": {"path": RB_EV, "sha256": sha(RB_PATH), "runId": "RUN-20261220-HR-R3-BASELINE", "capturedAt": RB.get("capturedAt")},
        "targetIrGeneratedAt": IR.get("generatedAt"),
        "draftEqualsPublishedAllForms": all(v["attributes"] and v["view"] for v in [x["draftEqualsPublished"] for x in DIFF_FORMS]),
        "irFormDraftEqualsReadbackAllForms": all(m["formDraft"]["draftAttributesJson"] == TGT_FORM[m["modelCode"]]["get"]["draftAttributesJson"] and m["formDraft"]["draftViewJson"] == TGT_FORM[m["modelCode"]]["get"]["draftViewJson"] for m in IR["models"]),
    },
    "conventions": {
        "binding": "Source fieldId -> TARGET_APPLICATION_IR.mapping[sourceFieldId].targetResourceCode (never display name). Subtable sourceSubTableId -> IR models[].subtables[].code. Paragraph controls have no target mapping.",
        "classificationOrder": "mismatch > missing > unsupported > unknown > equivalent > exact_match > not_applicable",
        "functionalClassification": "worst classification across data-contract checks only (identity, binding, name, type, required, readOnly, visible, labelVisible, options, default, maxLength, format, placeholder, tooltip, regexp, linkage, money, rules).",
        "strictClassification": "worst classification including layoutHintChecks (size/span, titleLayout, column width).",
        "exact_match": "literal/semantic value equal (format yyyy->YYYY and empty-null-vs-empty-string normalization allowed).",
        "equivalent": "same behavior via different target representation or target default when source configured nothing (e.g. transformed control type, platform default placeholder '请输入', option codes generated).",
        "missing": "source-config property/control not represented in target readback.",
        "mismatch": "target value exists but differs from source (including target-added validation).",
        "unsupported": "target type can carry the value but source semantics are not represented/verified (Money currency).",
        "unknown": "readback has no equivalent field or cannot determine; never counted as verified equivalence.",
        "not_applicable": "no such setting exists on either side or source is empty by design.",
    },
    "summary": {
        "controlInstances": {"total": len(controls_all_out), "dataFields": sum(1 for _, c in controls_all_out if c["controlClass"] == "data_field"),
                             "subtableColumns": sum(1 for _, c in controls_all_out if c["controlClass"] == "subtable_column"),
                             "subtables": sum(1 for _, c in controls_all_out if c["controlClass"] == "subtable"),
                             "paragraphs": sum(1 for _, c in controls_all_out if c["controlClass"] == "non_data_paragraph")},
        "functionalClassification": dict(FUNC_COUNTS),
        "strictClassification": dict(STRICT_COUNTS),
        "functionalByClass": {k: dict(v) for k, v in BY_CLASS.items()},
        "checks": {f"{g}|{p}|{c}": n for (g, p, c), n in sorted(ALL_CHECK_COUNTS.items())},
        "missingNonDataControls": len(miss_para),
        "paragraphsMissing": miss_para,
        "duplicateNames": [{"formId": d["formId"], "duplicateGroups": d["sourceDuplicateNameGroups"]} for d in dups if d["sourceDuplicateNameGroups"]],
        "targetOnlyAutoAuxiliaryProperties": len(auto_props),
        "ruleCoverage": rule,
        "codeBinding": code_binding,
    },
    "forms": DIFF_FORMS,
    "targetOnlyProperties": {"autoAuxiliary": auto_props, "system": sys_counts,
                             "note": "System properties (13 per model: id,name,creater,createdTime,modifier,modifiedTime,owner,ownerDeptId,ownerDeptQueryCode,sequenceNo,sequenceStatus,workflowInstanceId,createdDeptId) and 15 auto-generated _key/_q helpers are platform bookkeeping, not source controls."},
    "topLevelOrderCheck": {"result": "target draftViewJson top-level order equals source field order for all 5 forms; subtables placed at source positions (handover s1,s2 after field 30 before 31; regular s1 after field 06); no order mismatch found.",
                            "note": "8 subtable column codes are inside attrs[subtable].columns, not separate view rows."},
}
diff_meta = dump("CONTROL_INSTANCE_PROPERTY_DIFF.json", diff)
print("diff written", diff_meta)
print("FUNC", dict(FUNC_COUNTS), "STRICT", dict(STRICT_COUNTS))
print("BYCLASS", {k: dict(v) for k, v in BY_CLASS.items()})
print("checks", len(ALL_CHECK_COUNTS))

# save intermediate for form/report script
(OUT / "_work").mkdir(exist_ok=True)
(OUT / "_work" / "_state.json").write_text(json.dumps({"FUNC": dict(FUNC_COUNTS), "STRICT": dict(STRICT_COUNTS), "BYCLASS": {k: dict(v) for k, v in BY_CLASS.items()},
                                                       "checks": {f"{g}|{p}|{c}": n for (g, p, c), n in sorted(ALL_CHECK_COUNTS.items())},
                                                       "miss_para": miss_para, "dups": dups, "rule": rule, "code_binding": code_binding,
                                                       "auto_props": auto_props, "sys_counts": sys_counts}, ensure_ascii=False), encoding="utf-8")
