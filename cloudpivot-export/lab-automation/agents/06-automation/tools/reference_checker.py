"""Cross-model reference checks over the phase3 read-only evidence set (local only).

Checks that form bindings, view columns, workflow field permissions, data rules and
business rules all point at fields that exist in the data model, and that summary
counts agree with the underlying arrays. No network access, no writes.
"""
from __future__ import annotations

import os
from typing import Any

from . import jsonnorm

EXPECTED_FILES = [
    "application-config.json",
    "data-model-full.json",
    "form-full.json",
    "view-full.json",
    "workflow-full.json",
    "business-rules-full.json",
    "data-rules-full.json",
    "zip-api-comparison.json",
]


def _add(checks: list, check_id: str, passed: bool, detail: str = "") -> None:
    checks.append({"id": check_id, "passed": bool(passed), "detail": detail})


def run_phase3_reference_checks(phase3_dir: str) -> dict:
    base = os.path.abspath(phase3_dir)
    docs: dict = {}
    missing_files = []
    for name in EXPECTED_FILES:
        path = os.path.join(base, name)
        if os.path.isfile(path):
            docs[name] = jsonnorm.load_json(path)
        else:
            missing_files.append(name)

    checks: list = []
    facts: dict = {"phase3Dir": base, "missingFiles": missing_files}
    _add(checks, "phase3.expected_files_present", not missing_files, str(missing_files))
    if missing_files:
        return {"checks": checks, "facts": facts, "passed": False}

    app = docs["application-config.json"]
    dm = docs["data-model-full.json"]
    fm = docs["form-full.json"]
    vw = docs["view-full.json"]
    wf = docs["workflow-full.json"]
    br = docs["business-rules-full.json"]
    dr = docs["data-rules-full.json"]
    zc = docs["zip-api-comparison.json"]

    model_fields = dm.get("fields") or []
    ui_items = dm.get("uiDataItems") or []
    field_codes = {f.get("code") for f in model_fields}
    ui_codes = {f.get("code") for f in ui_items}
    app_code = (app.get("identity") or {}).get("appCode")
    facts["appCode"] = app_code
    facts["modelFieldCount"] = len(model_fields)
    facts["uiDataItemCount"] = len(ui_items)
    facts["fieldCodeCount"] = len(field_codes)
    facts["duplicateFieldCodes"] = sorted({c for c in field_codes if sum(1 for f in model_fields if f.get("code") == c) > 1})

    # --- data model summary vs arrays ---------------------------------------
    dm_summary = dm.get("summary") or {}
    facts["dmSummaryFieldsInModelGetAll"] = dm_summary.get("fieldsInModelGetAll")
    facts["dmSummaryUiItems"] = dm_summary.get("uiDataItemsInBizpropertyListPage")
    facts["dmSummaryFieldsInZipDm"] = dm_summary.get("fieldsInZipDm")
    _add(checks, "model.summary_fields_count_matches_array",
         dm_summary.get("fieldsInModelGetAll") == len(model_fields),
         "summary=%r array=%d" % (dm_summary.get("fieldsInModelGetAll"), len(model_fields)))
    _add(checks, "model.summary_ui_items_matches_array",
         dm_summary.get("uiDataItemsInBizpropertyListPage") == len(ui_items),
         "summary=%r array=%d" % (dm_summary.get("uiDataItemsInBizpropertyListPage"), len(ui_items)))
    _add(checks, "model.ui_items_subset_of_fields", ui_codes <= field_codes,
         "ui-not-in-fields=%s" % sorted(ui_codes - field_codes))
    facts["uiItemsNotInFields"] = sorted(ui_codes - field_codes)
    breakdown = dm_summary.get("breakdown") or {}
    facts["auxiliaryKeyFields"] = breakdown.get("auxiliaryKeyFields")
    facts["zipStorageOnlyFields"] = breakdown.get("zipStorageOnlyFields")
    _add(checks, "model.ui_items_not_in_model_is_empty", breakdown.get("uiItemsNotInModel") == [],
         str(breakdown.get("uiItemsNotInModel")))
    _add(checks, "model.model_fields_not_in_zip_is_empty", breakdown.get("modelFieldsNotInZip") == [],
         str(breakdown.get("modelFieldsNotInZip")))
    facts["modelSummaryConsistent"] = (
        dm_summary.get("fieldsInModelGetAll") == len(model_fields)
        and dm_summary.get("uiDataItemsInBizpropertyListPage") == len(ui_items)
    )

    # --- form controls -> data model ---------------------------------------
    controls = fm.get("controls") or []
    facts["formControlCount"] = len(controls)
    facts["formSummaryControls"] = (fm.get("summary") or {}).get("controls")
    _add(checks, "form.summary_controls_matches_array",
         (fm.get("summary") or {}).get("controls") == len(controls),
         "summary=%r array=%d" % ((fm.get("summary") or {}).get("controls"), len(controls)))
    control_keys = [c.get("key") for c in controls]
    facts["duplicateControlKeys"] = sorted({k for k in control_keys if control_keys.count(k) > 1})
    _add(checks, "form.control_keys_unique", len(control_keys) == len(set(control_keys)),
         "duplicates=%s" % facts["duplicateControlKeys"])
    bound_controls = [c for c in controls if (c.get("binding") or {}).get("isDataField")]
    non_data_controls = [c for c in controls if not (c.get("binding") or {}).get("isDataField")]
    facts["formDataBoundControlCount"] = len(bound_controls)
    facts["formNonDataControlCount"] = len(non_data_controls)
    facts["formNonDataControlTypes"] = sorted({c.get("type") for c in non_data_controls})
    unresolved_form = []
    for c in bound_controls:
        code = (c.get("binding") or {}).get("dataItemCode")
        if code not in field_codes:
            unresolved_form.append({"key": c.get("key"), "name": c.get("name"), "dataItemCode": code})
    facts["formUnresolvedBindingCodes"] = unresolved_form
    _add(checks, "form.binding_codes_resolve_to_model", not unresolved_form,
         "unresolved=%s" % unresolved_form)
    bad_non_data = [c.get("key") for c in non_data_controls if (c.get("binding") or {}).get("dataItemCode")]
    facts["nonDataControlsWithBinding"] = bad_non_data
    _add(checks, "form.non_data_controls_have_no_dataItemCode", not bad_non_data, str(bad_non_data))
    type_mismatch = [
        {"name": c.get("name"), "controlType": c.get("type"),
         "dataItemType": (c.get("binding") or {}).get("dataItemType")}
        for c in bound_controls
        if (c.get("binding") or {}).get("dataItemType") != c.get("type")
    ]
    facts["controlTypeVsDataItemTypeMismatchCount"] = len(type_mismatch)
    facts["controlTypeVsDataItemTypeMismatchNames"] = [x["name"] for x in type_mismatch]
    facts["controlTypeVsDataItemTypeNote"] = (
        "control.type 与 model.propertyType 是两套枚举（例：control 1=单行文本，dataItem 0=短文本），"
        "数值不同不代表引用错误；本工具不将二者直接相等作为通过条件。"
    )
    draft_equal = (fm.get("summary") or {}).get("draftEqualsPublished") or {}
    facts["formDraftEqualsPublished"] = draft_equal
    _add(checks, "form.draft_equals_published_reported_true",
         bool(draft_equal) and all(v is True for v in draft_equal.values()), str(draft_equal))

    # --- view columns -> data model ----------------------------------------
    views = vw.get("views") or {}
    unresolved_view = {}
    for client in ("PC", "APP"):
        cols = (views.get(client) or {}).get("columns") or []
        bad = [c.get("propertyCode") for c in cols if c.get("propertyCode") not in field_codes]
        unresolved_view[client] = bad
        facts["view%sColumnCount" % client] = len(cols)
        _add(checks, "view.%s_columns_resolve_to_model" % client, not bad, "unresolved=%s" % bad)
        bad_schema = [c.get("propertyCode") for c in cols
                      if c.get("schemaCode") is not None and c.get("schemaCode") != app_code]
        facts["view%sColumnSchemaMismatch" % client] = bad_schema
        _add(checks, "view.%s_column_schemaCode_matches_app" % client, not bad_schema, str(bad_schema))
    facts["viewUnresolvedCodes"] = unresolved_view
    vw_summary = vw.get("summary") or {}
    facts["viewSummaryPCColumns"] = vw_summary.get("PCColumns")
    facts["viewSummaryAPPColumns"] = vw_summary.get("APPColumns")
    _add(checks, "view.summary_column_counts_match",
         vw_summary.get("PCColumns") == facts["viewPCColumnCount"]
         and vw_summary.get("APPColumns") == facts["viewAPPColumnCount"],
         "summary PC=%r APP=%r" % (vw_summary.get("PCColumns"), vw_summary.get("APPColumns")))
    facts["viewListPermissions"] = vw_summary.get("listPermissions")

    # --- workflow field permissions + edges --------------------------------
    wf_nodes = wf.get("nodes") or []
    wf_edges = wf.get("edges") or []
    activity_codes = {n.get("activityCode") for n in wf_nodes}
    facts["workflowNodeCount"] = len(wf_nodes)
    facts["workflowEdgeCount"] = len(wf_edges)
    permission_entries = []
    for n in wf_nodes:
        for perm in (n.get("propertyPermissions") or []):
            permission_entries.append({"activityCode": n.get("activityCode"), "propertyCode": perm.get("propertyCode")})
    unresolved_perm = [p for p in permission_entries if p["propertyCode"] not in field_codes]
    facts["workflowPermissionEntryCount"] = len(permission_entries)
    facts["workflowNodesWithPermissions"] = sorted({p["activityCode"] for p in permission_entries})
    facts["workflowUnresolvedPermissionCodes"] = unresolved_perm
    _add(checks, "workflow.field_permission_codes_resolve_to_model", not unresolved_perm,
         "entries=%d unresolved=%s" % (len(permission_entries), unresolved_perm[:10]))
    unresolved_edges = [e for e in wf_edges
                        if e.get("preActivityCode") not in activity_codes
                        or e.get("postActivityCode") not in activity_codes]
    facts["workflowUnresolvedEdges"] = unresolved_edges
    _add(checks, "workflow.edge_endpoints_resolve_to_nodes", not unresolved_edges,
         "unresolved=%s" % unresolved_edges)
    sheet_codes = sorted({n.get("sheetCode") for n in wf_nodes if n.get("sheetCode")})
    facts["workflowSheetCodes"] = sheet_codes
    _add(checks, "workflow.node_sheetCode_matches_app", sheet_codes == [app_code],
         "sheetCodes=%s appCode=%r" % (sheet_codes, app_code))
    wf_summary = wf.get("summary") or {}
    facts["workflowSummaryNodes"] = wf_summary.get("nodes")
    facts["workflowSummaryEdges"] = wf_summary.get("edges")
    _add(checks, "workflow.summary_counts_match",
         wf_summary.get("nodes") == len(wf_nodes) and wf_summary.get("edges") == len(wf_edges),
         "summary nodes=%r edges=%r" % (wf_summary.get("nodes"), wf_summary.get("edges")))
    facts["workflowOriginatorPermissionCount"] = wf_summary.get("originatorPermissionCount")
    facts["workflowConditionalBranches"] = wf_summary.get("conditionalBranches")

    # --- data rules -> data model ------------------------------------------
    dr_rules = dr.get("rules") or []
    facts["dataRuleCount"] = len(dr_rules)
    dr_bad = [r.get("propertyCode") for r in dr_rules if r.get("propertyCode") not in field_codes]
    facts["dataRuleUnresolvedCodes"] = dr_bad
    _add(checks, "data_rules.property_codes_resolve_to_model", not dr_bad, "unresolved=%s" % dr_bad)
    dr_bound_bad = [r.get("propertyCode") for r in dr_rules
                    if not ((r.get("boundField") or {}).get("existsInModel") is True)]
    facts["dataRuleBoundFieldExistsInModelFalse"] = dr_bound_bad
    _add(checks, "data_rules.boundField_existsInModel_all_true", not dr_bound_bad, str(dr_bound_bad))
    dr_schema_bad = [r.get("id") for r in dr_rules if r.get("schemaCode") != app_code]
    facts["dataRuleSchemaMismatch"] = dr_schema_bad
    _add(checks, "data_rules.schemaCode_matches_app", not dr_schema_bad, str(dr_schema_bad))
    _add(checks, "data_rules.summary_total_matches_array",
         (dr.get("summary") or {}).get("total") == len(dr_rules),
         "summary=%r array=%d" % ((dr.get("summary") or {}).get("total"), len(dr_rules)))
    facts["dataRuleCheckTypeDistribution"] = (dr.get("summary") or {}).get("checkTypeDistribution")

    # --- business rules summary / zip pairing ------------------------------
    br_rules = br.get("rules") or []
    facts["businessRuleCount"] = len(br_rules)
    facts["businessRuleCodes"] = [r.get("code") for r in br_rules]
    _add(checks, "business_rules.summary_total_matches_array",
         (br.get("summary") or {}).get("total") == len(br_rules),
         "summary=%r array=%d" % ((br.get("summary") or {}).get("total"), len(br_rules)))
    facts["businessRuleAllDefault"] = (br.get("summary") or {}).get("allDefaultRules")
    facts["businessRuleAllEnabled"] = (br.get("summary") or {}).get("allEnabled")
    facts["businessRuleCustomActions"] = (br.get("summary") or {}).get("totalCustomActions")
    facts["businessRuleConditionalRoutes"] = (br.get("summary") or {}).get("totalConditionalRoutes")
    facts["businessRuleZipCodesEqual"] = (br.get("zippedBusinessRuleComparison") or {}).get("codesEqual")
    _add(checks, "business_rules.zip_codes_equal_reported",
         facts["businessRuleZipCodesEqual"] is True, str(facts["businessRuleZipCodesEqual"]))
    _add(checks, "business_rules.all_default_and_enabled",
         facts["businessRuleAllDefault"] is True and facts["businessRuleAllEnabled"] is True,
         "default=%r enabled=%r" % (facts["businessRuleAllDefault"], facts["businessRuleAllEnabled"]))

    # --- application identity + zip/api conclusion -------------------------
    model_code = (dm.get("model") or {}).get("code")
    facts["modelCode"] = model_code
    _add(checks, "app.appCode_equals_model_code", app_code == model_code,
         "appCode=%r modelCode=%r" % (app_code, model_code))
    facts["zipApiSameConfiguration"] = (zc.get("overall") or {}).get("sameConfiguration")
    facts["zipApiDomainCount"] = len(zc.get("domains") or [])
    facts["zipApiUnresolvedDiscrepancies"] = (zc.get("overall") or {}).get("unresolvedDiscrepancies")
    _add(checks, "zip_api.same_configuration_reported_true",
         facts["zipApiSameConfiguration"] is True, str(facts["zipApiSameConfiguration"]))
    _add(checks, "zip_api.domain_count_is_8", facts["zipApiDomainCount"] == 8, str(facts["zipApiDomainCount"]))

    facts["unresolvedNotes"] = (
        (app.get("completeness") or {}).get("notes")
        or []
    )
    facts["phase3UnresolvedCount"] = sum(
        len((d.get("completeness") or {}).get("notes") or []) for d in (dm, fm, vw, wf, br, dr)
    )

    return {"checks": checks, "facts": facts, "passed": all(c["passed"] for c in checks)}


def summarize_checks(checks: list) -> dict:
    passed = sum(1 for c in checks if c["passed"])
    return {"total": len(checks), "passed": passed, "failed": len(checks) - passed}
