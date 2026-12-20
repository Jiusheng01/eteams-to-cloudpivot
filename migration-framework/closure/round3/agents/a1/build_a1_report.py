#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build FORM_SETTINGS_DIFF.json, report.json and DEFECTS_AND_TESTS.md for R3-A1."""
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
SEV = {"mismatch": 6, "missing": 5, "unsupported": 4, "unknown": 3, "equivalent": 2, "exact_match": 1, "not_applicable": 0}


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


SNAP = load(SNAP_PATH)
IR = load(IR_PATH)
RB = load(RB_PATH)
INV = load(OUT / "RAW_PROPERTY_INVENTORY.json")
DIFF = load(OUT / "CONTROL_INSTANCE_PROPERTY_DIFF.json")
STATE = load(OUT / "_work" / "_state.json")
RB_TEXT = json.dumps(RB, ensure_ascii=False)
FORMS = SNAP["forms"]
MODEL_BY_FORM = {m["sourceFormId"]: m for m in IR["models"]}
INV_BY_FORM = {x["sourceFormId"]: x for x in INV["forms"]}
DIFF_BY_FORM = {x["formId"]: x for x in DIFF["forms"]}


def fsev(rows):
    vals = [r["classification"] for r in rows if r["classification"] != "not_applicable"]
    return max(vals, key=lambda x: SEV[x]) if vals else "not_applicable"


FS_FORMS = []
FS_COUNTS = collections.Counter()
FS_BY_PROP = collections.defaultdict(collections.Counter)
for fi, f in enumerate(FORMS):
    fid = f["sourceFormId"]
    m = MODEL_BY_FORM[fid]
    mc = m["modelCode"]
    pv = load(RAW / fid / "preview.json")
    nf = load(NORM / (fid + ".json"))
    g = RB["forms"][mc]["get"]
    model = RB["models"][mc]
    fl = pv["formLayout"]
    ld = json.loads(fl["layoutDetail"])
    dform = DIFF_BY_FORM[fid]
    rows = []

    def add(setting, sval, sev_path, sptr, tval, tptr, cls, note=""):
        rows.append({"setting": setting, "classification": cls,
                     "source": {"value": sval, "evidencePath": sev_path, "jsonPointer": sptr},
                     "target": {"value": tval, "evidencePath": RB_EV, "jsonPointer": tptr}, "note": note})

    # names
    add("form_name", {"preview.form.name": pv["form"]["name"], "normalized.name": nf["name"]},
        SNAP_EV, f"/forms/{fi}/name", g["name"], f"/forms/{mc}/get/name",
        "exact_match" if pv["form"]["name"] == g["name"] == nf["name"] else "mismatch")
    add("model_name", nf["name"], rel(NORM / (fid + ".json")), "/name", model["name"], f"/models/{mc}/name",
        "exact_match" if nf["name"] == model["name"] else "mismatch")
    add("layout_title", fl["name"], rel(RAW / fid / "preview.json"), "/formLayout/name", g["name"], f"/forms/{mc}/get/name",
        "exact_match" if fl["name"] == g["name"] else "mismatch",
        "source layout title differs from source form name; target only carries form name" if fl["name"] != g["name"] else "")
    # description
    desc = nf["basic"].get("description") or ""
    desc_in_target = (desc in RB_TEXT) if desc else None
    tdesc = {"model.remarks": model.get("remarks"), "form_get_has_description_field": any(k in g for k in ("describe", "description")),
             "app.appDescription": RB["app"].get("appDescription"), "literal_source_description_found_anywhere_in_readback": desc_in_target}
    add("description", {"normalized.basic.description": desc, "preview.form.describe": pv["form"].get("describe"), "formLayout.describe": fl.get("describe")},
        rel(NORM / (fid + ".json")), "/basic/description", tdesc, f"/models/{mc}/remarks",
        ("missing" if not desc_in_target else "equivalent") if desc else "exact_match",
        "source description text does not occur anywhere in target readback (0 occurrences); model.remarks null, form get has no description field, appDescription null" if desc and not desc_in_target else ("both empty" if not desc else "preserved"))
    # state
    add("status_enabled", {"status": "enable", "deleted": False}, rel(NORM / (fid + ".json")), "/basic/status",
        {"published": g["published"], "version": g["version"], "modelPublished": model["published"], "enabledApp": RB["identity"]["enabled"]},
        f"/forms/{mc}/get/published", "equivalent",
        "source enable/not-deleted vs target published=true/version=1/model published=true; different platform state vocabulary; runtime enablement not exercised")
    add("designer", "old", SNAP_EV, f"/forms/{fi}/designer", {"present": False}, f"/forms/{mc}/get", "unknown",
        "target readback has no designer-version field; target uses the new designer; designer semantics not comparable")
    add("layout_type", fl.get("layoutType"), rel(RAW / fid / "preview.json"), "/formLayout/layoutType",
        {"form_get.layoutType": g.get("layoutType"), "draftHtmlJson": g["draftHtmlJson"]}, f"/forms/{mc}/get/layoutType", "unknown",
        "source layoutType='pc'; target readback layoutType=null and no HTML layout nodes; PC rendering not verified")
    add("color_scheme", fl.get("colorScheme"), rel(RAW / fid / "preview.json"), "/formLayout/colorScheme", {"present": False},
        f"/forms/{mc}/get", "not_applicable" if fl.get("colorScheme") == "" else "missing", "source colorScheme empty")
    sc = (fl.get("formStyle") or {}).get("styleConfig") or ""
    add("form_style_config", {"length": len(sc), "styleConfig": sc}, rel(RAW / fid / "preview.json"), "/formLayout/formStyle/styleConfig",
        {"targetStyleConfig": None, "draftHtmlJson": g["draftHtmlJson"]}, f"/forms/{mc}/get/draftHtmlJson",
        "missing" if sc else "not_applicable",
        "source form style (head title/describe alignment, background image theme) has no target representation; only handover has non-empty styleConfig" if sc else "source styleConfig empty")
    # layout counts
    src_nodes = INV_BY_FORM[fid]["counts"]["previewTreeNodes"]
    tview_rows = len(json.loads(g["draftViewJson"]))
    thtml = len(json.loads(g["draftHtmlJson"]))
    add("layout_component_count", {"previewTreeNodes": src_nodes, "paragraphs": INV_BY_FORM[fid]["counts"]["paragraphControls"],
                                  "layoutContainers": INV_BY_FORM[fid]["counts"]["layoutContainers"]},
        rel(RAW / fid / "preview.json"), "/formLayout/layoutDetail", {"draftViewRows": tview_rows, "draftHtmlNodes": thtml, "publishedHtmlNodes": len(json.loads(g["publishedHtmlJson"]))},
        f"/forms/{mc}/get/draftViewJson", "mismatch",
        f"source {src_nodes} layout nodes vs target {tview_rows} view rows + {thtml} HTML nodes; paragraphs and containers are absent")
    paras = INV_BY_FORM[fid]["counts"]["paragraphControls"]
    add("paragraph_control_count", paras, rel(RAW / fid / "fields.json"), "/fieldLayoutList", {"targetParagraphs": 0, "draftHtmlJson": g["draftHtmlJson"]},
        f"/forms/{mc}/get/draftHtmlJson", "missing" if paras else "exact_match")
    add("data_field_count", {"sourceFields": len(f["fields"]), "topLevel": len([x for x in f["fields"] if not x.get("subTableId")]), "subtableColumns": len([x for x in f["fields"] if x.get("subTableId")])},
        SNAP_EV, f"/forms/{fi}/fieldCount", {"mappedFields": dform["counts"]["dataFields"] + dform["counts"]["subtableColumns"]}, f"/forms/{mc}/get/draftAttributesJson",
        "exact_match" if len(f["fields"]) == dform["counts"]["dataFields"] + dform["counts"]["subtableColumns"] else "mismatch")
    nsub = len(f["subtables"])
    tsub = dform["counts"]["subtables"]
    add("subtable_count", nsub, SNAP_EV, f"/forms/{fi}/subtables", tsub, f"/forms/{mc}/get/draftAttributesJson", "exact_match" if nsub == tsub else "mismatch")
    add("layout_js_code", ld.get("jsCode"), rel(RAW / fid / "preview.json"), "/formLayout/layoutDetail#/jsCode", {"present": False}, f"/forms/{mc}/get/draftHtmlJson",
        "exact_match" if (ld.get("jsCode") or "") == "" else "missing", "both sides no custom JS code" if (ld.get("jsCode") or "") == "" else "")
    flm = fl.get("formLayoutMultiple") or {}
    add("layout_multiple", {"isDefault": flm.get("isDefault"), "terminalType": flm.get("terminalType"), "layoutType": flm.get("layoutType"),
                            "isSys": flm.get("isSys"), "sourceType": flm.get("sourceType"), "count": 1},
        rel(RAW / fid / "preview.json"), "/formLayout/formLayoutMultiple", {"views": ["published default single form view"], "count": 1}, f"/forms/{mc}/get/draftViewJson",
        "equivalent", "single default PC/FLOW layout represented by one published form view; target type names differ")
    nbuttons = len(nf.get("buttons") or [])
    tacts = len(json.loads(g["draftActionsJson"]))
    add("buttons", nbuttons, rel(NORM / (fid + ".json")), "/buttons", tacts, f"/forms/{mc}/get/draftActionsJson", "exact_match" if nbuttons == tacts else "mismatch")
    ntmpl = len(nf.get("templates") or [])
    tpt = len(json.loads(g["printTemplateJson"]))
    add("print_templates", ntmpl, rel(NORM / (fid + ".json")), "/templates", {"printTemplateCount": tpt, "printTemplateJson": json.loads(g["printTemplateJson"])},
        f"/forms/{mc}/get/printTemplateJson", "equivalent" if ntmpl == 0 else ("exact_match" if ntmpl == tpt else "mismatch"),
        "source configured no custom print template; target auto-created one default print template named after the form; platform default, behavior unverified" if ntmpl == 0 else "")
    nevents = len((nf.get("events") or {}).get("items") or [])
    add("form_events", {"eventsFoundKeys": (nf.get("events") or {}).get("foundKeys"), "items": nevents}, rel(NORM / (fid + ".json")), "/events", {"actions": tacts},
        f"/forms/{mc}/get/draftActionsJson", "exact_match" if nevents == 0 and tacts == 0 else "unknown", "no source form events captured and target actions list empty")
    brules = (nf.get("rules") or {}).get("found")
    tbr = len(model.get("bizDataRuleModels") or [])
    add("form_level_business_rules", {"rules.found": brules, "note": (nf.get("rules") or {}).get("note"), "sourceCoverageGapFormLevelBusinessRulesCollected": False},
        rel(NORM / (fid + ".json")), "/rules", {"bizDataRuleModels": tbr, "model.businessRuleEnable": model.get("businessRuleEnable")},
        f"/models/{mc}/bizDataRuleModels", "unknown",
        "source form-level business rules were not collected (no independent business-rule/event object in designer payload); target bizDataRuleModels=[] with businessRuleEnable=true; equivalence unknown")
    add("form_permissions", {"permissions": [], "collected": False}, SNAP_EV, f"/forms/{fi}/permissions", {"readbackPermissionModel": "not part of this snapshot"}, f"/forms/{mc}/get", "unknown",
        "source form/menu/button/data permissions were not collected; permission baseline is owned by R3-A5; cannot claim source-equivalent")
    add("list_views", {"views": [v.get("availability") for v in f["views"]], "collected": False}, SNAP_EV, f"/forms/{fi}/views", {"targetView": "platform default query/list; readback form view is a flat field code list"}, f"/forms/{mc}/get/draftViewJson", "unknown",
        "source list views were not collected (ViewIR placeholder); list/view equivalence owned by R3-A3")

    fc = collections.Counter(r["classification"] for r in rows)
    for k, v in fc.items():
        FS_COUNTS[k] += v
    for r in rows:
        FS_BY_PROP[r["setting"]][r["classification"]] += 1
    FS_FORMS.append({
        "formId": fid, "sourceName": f["name"], "targetModelCode": mc, "targetName": g["name"],
        "sourceMetadataCaptured": {"inventoryFormLevelRows": INV_BY_FORM[fid]["counts"]["formLevelPresentRows"],
                                   "previewFormLayoutKeys": len(pv["formLayout"]), "previewFormKeys": len(pv["form"]),
                                   "normalizedBasicKeys": len(nf.get("basic") or {}), "normalizedConfigSummary": nf.get("configSummary")},
        "counts": dict(fc),
        "overallClassification": fsev(rows),
        "settings": rows,
    })

app_ctx = {
    "sourceApplication": {"sourceApplicationId": SNAP["sourceApplication"]["sourceApplicationId"], "name": SNAP["sourceApplication"]["name"]},
    "targetApplication": {"appId": RB["appId"], "appCode": RB["appCode"], "namespace": RB["namespace"], "name": RB["identity"]["name"],
                          "enabled": RB["identity"]["enabled"], "appDescription": RB["app"].get("appDescription")},
    "differences": [{"setting": "application_name", "source": SNAP["sourceApplication"]["name"], "target": RB["identity"]["name"], "classification": "equivalent",
                     "note": "intentional new target application; SELECTED_APPLICATION.targetPlan.suggestedAppName was 入职转正转岗迁移验证; target appCode hr_flow_mig_01, namespace hrv1"},
                    {"setting": "application_description", "source": None, "target": RB["app"].get("appDescription"), "classification": "exact_match", "note": "both empty"},
                    {"setting": "application_group", "source": None, "target": {"groupId": RB["app"].get("groupId"), "groupName": RB["app"].get("appGroupName")}, "classification": "not_applicable",
                     "note": "target uses an existing default group per SELECTED_APPLICATION; no source equivalent modelled"}],
}
fs_doc = {
    "schemaVersion": "1.0.0", "kind": "form.settings.diff.round3", "task": "R3-A1", "round": "ROUND3-LAYOUT-FULL-CLOSURE", "generatedAt": NOW, "agent": "a1-controls",
    "evidence": {"sourceSnapshot": {"path": SNAP_EV, "sha256": sha(SNAP_PATH)}, "targetIr": {"path": rel(IR_PATH), "sha256": sha(IR_PATH)},
                 "targetReadback": {"path": RB_EV, "sha256": sha(RB_PATH), "runId": "RUN-20261220-HR-R3-BASELINE"},
                 "rawPerForm": "eteams-form-export/raw/forms/workflow/<formId>/{preview.json,detail.json,baseInfo.json,fields.json,_meta.json}",
                 "normalizedPerForm": "eteams-form-export/normalized/forms/workflow/<formId>.json",
                 "inventory": "migration-framework/closure/round3/agents/a1/RAW_PROPERTY_INVENTORY.json"},
    "conventions": {"classification": "mismatch>missing>unsupported>unknown>equivalent>exact_match>not_applicable; unknown never counted as verified equivalence"},
    "summary": {"forms": 5, "settingsCompared": sum(len(x["settings"]) for x in FS_FORMS), "classificationCounts": dict(FS_COUNTS),
                "bySetting": {k: dict(v) for k, v in FS_BY_PROP.items()},
                "formsWithGaps": [x["formId"] for x in FS_FORMS if x["overallClassification"] in ("mismatch", "missing", "unsupported")],
                "notComparableOrUnknown": [x["formId"] for x in FS_FORMS if x["overallClassification"] == "unknown"]},
    "applicationContext": app_ctx,
    "forms": FS_FORMS,
    "globalGaps": [
        {"gap": "form_permissions_not_collected", "scope": "all 5 forms", "owner": "R3-A5", "status": "unknown", "detail": "source permissions [] / collected false; target permission baseline not in this snapshot"},
        {"gap": "list_views_not_collected", "scope": "all 5 forms", "owner": "R3-A3", "status": "unknown", "detail": "source views are not_collected placeholders; only the form view layout is in target readback"},
        {"gap": "form_level_business_rules_not_collected", "scope": "all 5 forms", "owner": "R3-A4/R3-A1", "status": "unknown", "detail": "designer payload had no independent form-level business rule/event object; target bizDataRuleModels=[]"},
        {"gap": "source_layout_containers_not_enumerated_in_Source_IR", "scope": "220 nodes; 108 containers + 18 paragraphs", "owner": "R3-A2/R3-A1", "status": "missing", "detail": "Source IR coverage declares layout_containers_not_enumerated; R3-A1 RAW_PROPERTY_INVENTORY now enumerates all 220 nodes from raw preview tree"},
    ],
}
fs_meta = dump("FORM_SETTINGS_DIFF.json", fs_doc)
print("form settings written", fs_meta)
print("FS counts", dict(FS_COUNTS))
for k, v in FS_BY_PROP.items():
    if any(x in v for x in ("mismatch", "missing", "unknown")):
        print("  ", k, dict(v))
