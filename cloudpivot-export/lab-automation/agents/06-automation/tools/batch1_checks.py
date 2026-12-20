"""Batch1-specific local checks over after-batch1.zip and its API readback.

Only reads local evidence files. No platform calls, no writes.
"""
from __future__ import annotations

import json
import os
from typing import Any

from . import jsonnorm, zip_reader

BATCH1_SHA256 = "7eb1cf0a1413967dc0b8addd80f43d77a6c7390174db8cbef1801da8b86fbdbe"
BATCH1_EXPECTED_ENTRY_COUNT = 10
BATCH1_TOP_CONTROLS = {
    "lab_f_addr": 14,
    "lab_f_ddmulti": 19,
    "lab_ctl_ocr": 250,
    "lab_ctl_esign": 251,
    "lab_f_sheet": 201,
}
BATCH1_SHEET_COLUMNS = {"lab_f_stext": 1, "lab_f_snum": 4}
BATCH1_CUSTOM_PROPS = ["lab_f_addr", "lab_f_ddmulti", "lab_f_ocr", "lab_f_esign", "lab_f_sheet"]
BATCH1_EXPECTED_VIEW = [["lab_f_addr"], ["lab_f_ddmulti"], ["lab_ctl_ocr"], ["lab_ctl_esign"], ["lab_f_sheet"]]


def _add(checks: list, check_id: str, passed: bool, detail: str = "") -> None:
    checks.append({"id": check_id, "passed": bool(passed), "detail": detail})


def _load_zip_docs(zip_path: str) -> dict:
    loaded = zip_reader.read_zip_documents(zip_path)
    docs = {name.replace("\\", "/"): doc for name, doc in loaded["documents"].items()}
    return {"summary": loaded["summary"], "docs": docs, "jsonErrors": loaded["jsonErrors"]}


def batch1_checks(zip_path: str) -> dict:
    """Validate the Batch1 after-batch1.zip against recorded Batch1 facts."""
    loaded = _load_zip_docs(zip_path)
    summary = loaded["summary"]
    docs = loaded["docs"]
    checks: list = []
    facts: dict = {
        "zip_sha256": summary["sha256"],
        "zip_entry_count": summary["entryCount"],
        "zip_sha256_matches_recorded": summary["sha256"] == BATCH1_SHA256,
        "zip_entry_count_is_10": summary["entryCount"] == BATCH1_EXPECTED_ENTRY_COUNT,
    }

    def doc(suffix: str) -> Any:
        for name, value in docs.items():
            if name.endswith(suffix):
                return value
        return None

    manifest = doc("/manifest.json") or {}
    dm = doc(".dm.json") or {}
    form = doc(".form.json") or {}
    view = doc(".view.json") or {}
    workflow = doc(".workflow.json") or {}

    biz_model_codes = [m.get("code") for m in (manifest.get("bizModels") or []) if isinstance(m, dict)]
    facts["manifest_code"] = manifest.get("code")
    facts["manifest_has_model"] = "lab_b1_missing" in biz_model_codes
    facts["manifest_biz_model_codes"] = biz_model_codes

    schemas = dm.get("bizSchema") or []
    first_schema = schemas[0] if schemas else {}
    props = {p.get("code"): p for p in (first_schema.get("properties") or []) if isinstance(p, dict)}
    facts["dm_property_codes"] = sorted(props)
    facts["dm_property_count"] = len(props)
    facts["custom_props_present"] = all(c in props for c in BATCH1_CUSTOM_PROPS)
    facts["dm_custom_props"] = [c for c in BATCH1_CUSTOM_PROPS if c in props]
    sheet_prop = props.get("lab_f_sheet") or {}
    sub_props = ((sheet_prop.get("subSchema") or {}).get("properties") or [])
    sub_codes = {p.get("code"): p.get("propertyType") for p in sub_props if isinstance(p, dict)}
    facts["sheet_property_type"] = sheet_prop.get("propertyType")
    facts["sheet_subtable_children"] = sub_codes
    facts["sheet_children_are_custom"] = all(c in sub_codes for c in BATCH1_SHEET_COLUMNS)

    sheets = form.get("bizSheets") or []
    sheet = sheets[0] if sheets else {}
    facts["form_sheet_count"] = len(sheets)
    facts["form_sheet_code"] = sheet.get("code")
    facts["form_sheet_published"] = sheet.get("published")
    facts["form_existDraft"] = sheet.get("existDraft")

    draft_attrs = sheet.get("draftAttributesJson")
    try:
        attrs = json.loads(draft_attrs) if isinstance(draft_attrs, str) else (draft_attrs or {})
    except Exception:
        attrs = {}
    if not isinstance(attrs, dict):
        attrs = {}
    facts["draft_control_count"] = len(attrs)
    facts["draft_control_keys"] = sorted(attrs)
    facts["draft_control_types"] = {k: (v.get("type") if isinstance(v, dict) else None) for k, v in attrs.items()}

    sheet_ctl = attrs.get("lab_f_sheet") if isinstance(attrs.get("lab_f_sheet"), dict) else {}
    cols = sheet_ctl.get("columns") or []
    col_types = {c.get("key"): c.get("type") for c in cols if isinstance(c, dict)}
    facts["sheet_column_count"] = len(cols)
    facts["sheet_column_types"] = col_types
    opts = sheet_ctl.get("options") if isinstance(sheet_ctl.get("options"), dict) else {}
    facts["sheet_showTotal"] = opts.get("showTotal")

    stats = sheet_ctl.get("statistics") or []
    stat = stats[0] if stats else {}
    stat_opts = stat.get("options") if isinstance(stat.get("options"), dict) else {}
    facts["statistic_count"] = len(stats)
    facts["statistic_key"] = stat.get("key")
    facts["statistic_type"] = stat.get("type")
    facts["statistic_parentKey"] = stat.get("parentKey")
    facts["statistic_columnKey"] = stat.get("columnKey")
    facts["statistic_path"] = stat.get("path")
    facts["statistic_mode"] = stat_opts.get("statisticMode")
    facts["statistic_format"] = stat_opts.get("format")

    draft_view = sheet.get("draftViewJson")
    try:
        view_json = json.loads(draft_view) if isinstance(draft_view, str) else draft_view
    except Exception:
        view_json = None
    facts["draft_view"] = view_json
    facts["draft_view_matches"] = view_json == BATCH1_EXPECTED_VIEW
    facts["publishedAttributesJson_is_empty"] = sheet.get("publishedAttributesJson") in (None, "", "null")
    facts["publishedViewJson_is_empty"] = sheet.get("publishedViewJson") in (None, "", "null")
    facts["draftActionsJson"] = sheet.get("draftActionsJson")
    facts["draftHtmlJson"] = sheet.get("draftHtmlJson")
    facts["draftActionsJson_is_empty_list"] = sheet.get("draftActionsJson") == "[]"
    facts["draftHtmlJson_is_empty_list"] = sheet.get("draftHtmlJson") == "[]"

    facts["ocr_control_unbound"] = "lab_ctl_ocr" not in props
    facts["esign_control_unbound"] = "lab_ctl_esign" not in props
    facts["ocr_data_item_exists"] = "lab_f_ocr" in props
    facts["esign_data_item_exists"] = "lab_f_esign" in props
    facts["workflow_template_count"] = len(workflow.get("processTemplateMetadas") or [])
    facts["view_biz_query_count"] = len(view.get("bizQuery") or [])

    _add(checks, "batch1.zip_sha256_matches_recorded", facts["zip_sha256_matches_recorded"], facts["zip_sha256"])
    _add(checks, "batch1.entry_count_10", facts["zip_entry_count_is_10"], str(facts["zip_entry_count"]))
    _add(checks, "batch1.manifest_code_cplab_exp_01", facts["manifest_code"] == "cplab_exp_01", str(facts["manifest_code"]))
    _add(checks, "batch1.manifest_has_model_lab_b1_missing", facts["manifest_has_model"], str(biz_model_codes))
    _add(checks, "batch1.custom_props_present", facts["custom_props_present"], str(facts["dm_custom_props"]))
    _add(checks, "batch1.sheet_property_type_CHILD_TABLE", facts["sheet_property_type"] == "CHILD_TABLE",
         str(facts["sheet_property_type"]))
    _add(checks, "batch1.sheet_subtable_children", facts["sheet_children_are_custom"], str(sub_codes))
    _add(checks, "batch1.top_controls_exactly_5", set(attrs) == set(BATCH1_TOP_CONTROLS),
         str(sorted(attrs)))
    _add(checks, "batch1.top_control_types", facts["draft_control_types"] == BATCH1_TOP_CONTROLS,
         str(facts["draft_control_types"]))
    _add(checks, "batch1.sheet_two_columns", facts["sheet_column_count"] == 2 and col_types == BATCH1_SHEET_COLUMNS,
         str(col_types))
    _add(checks, "batch1.sheet_showTotal_true", facts["sheet_showTotal"] is True, str(facts["sheet_showTotal"]))
    _add(checks, "batch1.statistic_count_1", facts["statistic_count"] == 1, str(facts["statistic_count"]))
    _add(checks, "batch1.statistic_key_rule", facts["statistic_key"] == "stat-lab_f_snum", str(facts["statistic_key"]))
    _add(checks, "batch1.statistic_type_300", facts["statistic_type"] == 300, str(facts["statistic_type"]))
    _add(checks, "batch1.statistic_parentKey_matches_sheet", facts["statistic_parentKey"] == "lab_f_sheet",
         str(facts["statistic_parentKey"]))
    _add(checks, "batch1.statistic_columnKey_references_number_col", facts["statistic_columnKey"] == "lab_f_snum"
         and col_types.get("lab_f_snum") == 4, str(facts["statistic_columnKey"]))
    _add(checks, "batch1.statistic_mode_sum", facts["statistic_mode"] == "sum", str(facts["statistic_mode"]))
    _add(checks, "batch1.statistic_format_integer", facts["statistic_format"] == "integer", str(facts["statistic_format"]))
    _add(checks, "batch1.draft_view_matches", facts["draft_view_matches"], str(view_json))
    _add(checks, "batch1.published_false", facts["form_sheet_published"] is False, str(facts["form_sheet_published"]))
    _add(checks, "batch1.publishedAttributesJson_empty", facts["publishedAttributesJson_is_empty"],
         str(sheet.get("publishedAttributesJson")))
    _add(checks, "batch1.publishedViewJson_empty", facts["publishedViewJson_is_empty"],
         str(sheet.get("publishedViewJson")))
    _add(checks, "batch1.draftActionsJson_empty_list", facts["draftActionsJson_is_empty_list"],
         str(facts["draftActionsJson"]))
    _add(checks, "batch1.draftHtmlJson_empty_list", facts["draftHtmlJson_is_empty_list"], str(facts["draftHtmlJson"]))
    _add(checks, "batch1.ocr_control_unbound", facts["ocr_control_unbound"], "lab_ctl_ocr not in dm properties")
    _add(checks, "batch1.esign_control_unbound", facts["esign_control_unbound"], "lab_ctl_esign not in dm properties")
    _add(checks, "batch1.redundant_ocr_esign_data_items_exist",
         facts["ocr_data_item_exists"] and facts["esign_data_item_exists"],
         "lab_f_ocr=%s lab_f_esign=%s" % (facts["ocr_data_item_exists"], facts["esign_data_item_exists"]))

    return {"checks": checks, "facts": facts, "passed": all(c["passed"] for c in checks)}


def batch1_readback_diff(zip_path: str, readback_path: str, request_path: str | None = None) -> dict:
    """Compare ZIP draft JSON strings with the API readback (and optional request payload)."""
    loaded = _load_zip_docs(zip_path)
    docs = loaded["docs"]
    form = None
    for name, value in docs.items():
        if name.endswith(".form.json"):
            form = value
            break
    sheets = (form or {}).get("bizSheets") or []
    sheet = sheets[0] if sheets else {}
    readback = jsonnorm.load_json(readback_path)
    request = jsonnorm.load_json(request_path) if request_path else None

    fields = ["draftAttributesJson", "draftViewJson", "draftActionsJson", "draftHtmlJson",
              "publishedAttributesJson", "publishedViewJson", "published"]
    checks: list = []
    facts: dict = {"fields": {}}
    for f in fields:
        zip_val = sheet.get(f)
        rb_val = readback.get(f)
        req_val = request.get(f) if isinstance(request, dict) else None
        equal = zip_val == rb_val
        facts["fields"][f] = {
            "zipEqualsReadback": equal,
            "requestEqualsReadback": (req_val == rb_val) if request is not None else None,
            "zipPresent": zip_val is not None,
            "zipType": type(zip_val).__name__,
        }
        _add(checks, "batch1.readback.%s_zip_equals_readback" % f, equal,
             "zip type=%s readback type=%s" % (type(zip_val).__name__, type(rb_val).__name__))
        if request is not None:
            _add(checks, "batch1.request.%s_request_equals_readback" % f, req_val == rb_val, "")

    parsed_equal = False
    try:
        parsed_equal = json.loads(sheet.get("draftAttributesJson")) == json.loads(readback.get("draftAttributesJson"))
    except Exception:
        parsed_equal = False
    facts["parsed_draftAttributes_equal"] = parsed_equal
    _add(checks, "batch1.readback.parsed_draftAttributes_equal", parsed_equal, "")

    zip_keys = set(sheet.keys())
    rb_keys = set(readback.keys())
    facts["zipOnlyKeys"] = sorted(zip_keys - rb_keys)
    facts["readbackOnlyKeys"] = sorted(rb_keys - zip_keys)
    facts["commonKeyCount"] = len(zip_keys & rb_keys)
    _add(checks, "batch1.readback.zip_key_diff_is_formType_vs_sheetType",
         facts["zipOnlyKeys"] == ["formType", "formTypeName"] and facts["readbackOnlyKeys"] == ["sheetType", "sheetTypeName"],
         "zipOnly=%s readbackOnly=%s" % (facts["zipOnlyKeys"], facts["readbackOnlyKeys"]))

    facts["zipSheetPublished"] = sheet.get("published")
    facts["readbackPublished"] = readback.get("published")
    return {"checks": checks, "facts": facts, "passed": all(c["passed"] for c in checks)}
