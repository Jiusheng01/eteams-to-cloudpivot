"""Deterministic v3 Source IR normalizers.

Public API (also re-exported from eteams_to_cloudpivot.normalizers):
    build_context(workspace=None, workflow_root=None)
    normalize_form(form, ctx) -> form source-ir document
    normalize_workflow(workflow, ctx) -> workflow source-ir document
    normalize_forms(forms, ctx) / normalize_workflows(workflows, ctx)

The normalizer is deterministic: no wall-clock timestamps, no randomness; all IDs
derive from source identifiers. Unknown/missing source attributes stay explicit
(null / null-valued fields / unsupportedProperties / gaps).
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from eteams_to_cloudpivot.ir.envelope import envelope, evidence, dependency_ref, unspecified, SCHEMA_VERSION
from eteams_to_cloudpivot.ir.serialize import sha256_file

GENERATOR = "eteams_to_cloudpivot.normalizers.source_ir/3.0.0"

PROPERTY_KEYS = (
    "required", "readOnly", "hidden", "display", "defaultValue", "options",
    "optionCount", "templateId", "maxLen", "format", "placeholder", "describe",
    "subTableId", "groupTitle", "order", "formula", "conditions", "validation", "relation",
)

RELATION_DEP_KINDS = ("external_related_detail", "related_workflow")


def _jtype(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def _text_name(value: Any) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("nameAlias", "value", "name", "text", "title"):
            if value.get(key):
                return str(value[key])
    return None


def _order_num(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 1e18


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]


def make_dependency_id(from_rid: str, to_rid: str, relation_type: str, discriminator: str = "") -> str:
    return "eteams:dependency:" + _short_hash(from_rid + "|" + relation_type + "|" + to_rid + "|" + discriminator)


def make_dependency_ir(
    *,
    from_rid: str,
    from_type: str,
    to_rid: str,
    to_type: str,
    relation_type: str,
    resolution_status: str,
    target_name: str | None,
    evidence_list: list[dict],
    detail: dict | None = None,
    discriminator: str = "",
) -> dict:
    did = make_dependency_id(from_rid, to_rid, relation_type, discriminator)
    is_unresolved = resolution_status == "unresolved"
    obj = envelope(
        "DependencyIR",
        resource_id=did,
        resource_code=relation_type,
        name=(str(target_name) if target_name else (to_rid or "")),
        original_evidence=evidence_list,
        validation_level=("needs_dependency" if is_unresolved else "sample_verified"),
        basis=(
            "Dependency edge derived from captured eteams source relation; target resolution status is explicit."
        ),
        extensions={"detail": detail or {}},
    )
    obj.update(
        {
            "dependencyId": did,
            "fromResourceId": from_rid,
            "fromResourceType": from_type,
            "toResourceId": to_rid,
            "toResourceType": to_type,
            "relationType": relation_type,
            "resolutionStatus": resolution_status,
            "targetName": target_name,
            "detail": detail or {},
        }
    )
    return obj


def build_context(workspace: str | Path | None = None, workflow_root: str | Path | None = None) -> dict:
    """Load all read-only evidence and precompute deterministic snapshot metadata."""
    from eteams_to_cloudpivot.collectors import source_readers as R

    ws = R.workspace_root(workspace)
    wf_root = R.workflow_export_root(workflow_root)
    catalog = R.load_catalog(ws)
    forms = R.load_normalized_forms(ws)
    wl, workflows = R.load_workflow_export(wf_root)

    entries = catalog.get("forms", [])
    catalog_index = {e["formId"]: (i, e) for i, e in enumerate(entries)}
    active = [e for e in entries if not e.get("deleted")]
    deleted = [e for e in entries if e.get("deleted")]
    form_module = {e["formId"]: e.get("module") for e in entries}
    form_name = {e["formId"]: e.get("name") for e in entries}
    form_designer = {e["formId"]: e.get("designer") for e in entries}

    normalized_ids = {d["formId"] for d in forms}
    active_ids = {e["formId"] for e in active}
    deleted_ids = {e["formId"] for e in deleted}
    missing_normalized = sorted(active_ids - normalized_ids)

    legacy_related_panels = {}
    formula_details = {}
    formula_detail_index = {}
    fr_path = ws / "eteams-research" / "agents" / "02-form-logic" / "formula-registry.json"
    if fr_path.exists():
        fr = json.loads(fr_path.read_text(encoding="utf-8-sig"))
        for fi, it in enumerate(fr.get("items") or []):
            fidx = str(it.get("formulaId") or "")
            if fidx:
                formula_details[fidx] = it
                formula_detail_index[fidx] = fi
    legacy_related_path = ws / "eteams-research" / "agents" / "03-relations" / "external-detail-schema.json"
    if legacy_related_path.exists():
        lr = json.loads(legacy_related_path.read_text(encoding="utf-8-sig"))
        for i, it in enumerate(lr.get("relationSubtableDisplay") or []):
            if it.get("designer") == "old":
                legacy_related_panels.setdefault(str(it.get("formId")), []).append((i, it))

    ats = [catalog.get("generatedAt") or ""]
    ats += [d.get("generatedAt") or "" for d in forms]
    ats.append(wl.get("generatedAt") or "")
    snapshot_at = max([a for a in ats if a] or ["unknown"])

    catalog_path = ws / R.CATALOG_REL
    wl_path = wf_root / "workflow-list.json"
    snapshot = {
        "generatedAtPolicy": "max(source generatedAt); deterministic, not wall-clock",
        "sourceSnapshotAt": snapshot_at,
        "formCatalog": {
            "path": "eteams-form-export/catalog/form-catalog.json",
            "generatedAt": catalog.get("generatedAt"),
            "sha256": sha256_file(catalog_path) if catalog_path.exists() else None,
            "totals": catalog.get("totals"),
        },
        "normalizedForms": {
            "path": "eteams-form-export/normalized/forms",
            "documentCount": len(forms),
            "activeCount": len(active_ids),
            "deletedCount": len(deleted_ids),
        },
        "workflowExport": {
            "path": wf_root.as_posix(),
            "workflowListGeneratedAt": wl.get("generatedAt"),
            "workflowListSha256": sha256_file(wl_path) if wl_path.exists() else None,
            "workflowCount": wl.get("total"),
            "collectionSummary": wl.get("collectionSummary"),
        },
    }

    return {
        "workspace": ws,
        "workflow_root": wf_root,
        "catalog": catalog,
        "catalog_index": catalog_index,
        "catalog_entries": entries,
        "forms": forms,
        "active_entries": active,
        "deleted_entries": deleted,
        "active_ids": active_ids,
        "deleted_ids": deleted_ids,
        "form_module": form_module,
        "form_name": form_name,
        "form_designer": form_designer,
        "formula_details": formula_details,
        "formula_detail_index": formula_detail_index,
        "legacy_related_panels": legacy_related_panels,
        "missing_normalized": missing_normalized,
        "workflow_list": wl,
        "workflows": workflows,
        "workflow_list_index": {x["workflowId"]: x for x in wl.get("workflows", [])},
        "snapshot": snapshot,
        "snapshot_at": snapshot_at,
    }


def resolve_form_target(target_id: str | None, source_key: str, ctx: dict) -> tuple[str, str, str | None, str | None]:
    """Return (resolutionStatus, targetResourceId, targetName, module)."""
    if not target_id:
        return ("unresolved", "unresolved:form-ref:" + source_key, None, None)
    mod = ctx["form_module"].get(target_id)
    nm = ctx["form_name"].get(target_id)
    if target_id in ctx["active_ids"]:
        return ("resolved", "eteams:form:" + str(mod) + ":" + target_id, nm, mod)
    if target_id in ctx["deleted_ids"]:
        return ("deleted_excluded", "deleted:form:" + str(mod) + ":" + target_id, nm, mod)
    return ("unresolved", "unresolved:form:" + target_id, nm, mod)


def resolve_related_panel_target(dataset: dict | None, ctx: dict):
    """Resolve a SubTableControl dataset (dataset.id is NOT a form id) to a form by dataset text.

    eteams dataset.id is a report dataset id (e.g. 1258206572074639378) while the form id is
    different (e.g. 1258206572003844096). Resolution uses the dataset text/module against the
    enabled catalog: exact match first, then a unique substring match (e.g. '发票申请' -> '发票申请表').
    Returns (resolutionStatus, targetResourceId, targetName, module, matchedFormId, method).
    """
    if not dataset or not isinstance(dataset, dict):
        return ("unresolved", "unresolved:related-panel-dataset:missing", None, None, None, "no_dataset")
    text = dataset.get("text") or ""
    dmod = dataset.get("module")
    active = ctx["active_entries"]
    same_mod = [e for e in active if dmod is None or e.get("module") == dmod]
    exact = [e for e in same_mod if e.get("name") == text]
    if len(exact) == 1:
        e = exact[0]
        return ("resolved", "eteams:form:" + str(e["module"]) + ":" + e["formId"], e.get("name"), e["module"], e["formId"], "datasetTextExact")
    if text:
        sub = [e for e in same_mod if text in (e.get("name") or "")]
        if len(sub) == 1:
            e = sub[0]
            return ("resolved", "eteams:form:" + str(e["module"]) + ":" + e["formId"], e.get("name"), e["module"], e["formId"], "datasetTextUniqueSubstring")
        # dataset.module may be a dataset namespace (e.g. "form") not a catalog module: try cross-module unique text match
        exact_all = [e for e in active if e.get("name") == text]
        if len(exact_all) == 1:
            e = exact_all[0]
            return ("resolved", "eteams:form:" + str(e["module"]) + ":" + e["formId"], e.get("name"), e["module"], e["formId"], "datasetTextExactAcrossModule")
        sub_all = [e for e in active if text in (e.get("name") or "")]
        if len(sub_all) == 1:
            e = sub_all[0]
            return ("resolved", "eteams:form:" + str(e["module"]) + ":" + e["formId"], e.get("name"), e["module"], e["formId"], "datasetTextUniqueSubstringAcrossModule")
    deleted = [e for e in ctx["deleted_entries"] if text and text in (e.get("name") or "")]
    if len(deleted) == 1:
        e = deleted[0]
        return ("deleted_excluded", "deleted:form:" + str(e["module"]) + ":" + e["formId"], e.get("name"), e["module"], e["formId"], "datasetTextDeletedMatch")
    did = dataset.get("id")
    return ("unresolved", "unresolved:related-panel-dataset:" + str(did), text or None, dmod, None, "datasetTextNoUniqueMatch")


def normalize_form(form: dict, ctx: dict) -> dict:
    """Normalize one enabled normalized form into a Source IR v3 form document."""
    module = form.get("module")
    form_id = form.get("formId")
    name = _text_name(form.get("name"))
    designer = form.get("designer") or "unknown"
    norm_rel = "eteams-form-export/normalized/forms/" + str(module) + "/" + str(form_id) + ".json"
    ci = ctx["catalog_index"].get(form_id)
    cat_ev = []
    if ci is not None:
        cat_ev = [evidence("eteams-form-export/catalog/form-catalog.json", "/forms/" + str(ci[0]), "catalog")]
    form_ev = [evidence(norm_rel, None, "normalized")] + cat_ev
    for rr in form.get("rawRefs") or []:
        p = "eteams-form-export/" + str(rr).replace("\\", "/")
        form_ev.append(evidence(p, None, "raw"))
    if ci is None:
        form_ev.append(evidence("eteams-form-export/catalog/form-catalog.json", None, "catalog"))

    form_rid = "eteams:form:" + str(module) + ":" + str(form_id)
    data_model_rid = "eteams:data-model:" + str(module) + ":" + str(form_id)
    cat_entry = ci[1] if ci else {}
    basic = form.get("basic") or {}
    table_name = basic.get("tableName") or cat_entry.get("tableName") or cat_entry.get("formCode")
    form_code = cat_entry.get("formCode") or table_name
    category_id = form.get("categoryId")
    category_name = form.get("categoryName")
    capabilities = form.get("configSummary") or {}
    raw_fields = form.get("fields") or []
    raw_subtables = form.get("subtables") or []
    raw_relations = form.get("relations") or []

    fields: list[dict] = []
    controls: list[dict] = []
    control_properties: list[dict] = []
    data_rules: list[dict] = []
    formulas: list[dict] = []
    doc_dependencies: list[dict] = []

    def form_dep_ref(target_rid: str, relation_type: str, resolution: str, target_name, target_type=None, detail=None):
        return dependency_ref(
            target_rid, relation_type, resolution,
            target_name=target_name, target_resource_type=target_type,
            evidence_path=norm_rel, detail=detail,
        )

    for i, fld in enumerate(raw_fields):
        fid = fld.get("fieldId") or ("missing-field-" + str(i))
        fname = _text_name(fld.get("name"))
        field_rid = "eteams:field:" + str(module) + ":" + str(form_id) + ":" + str(fid)
        field_ev = [evidence(norm_rel, "/fields/" + str(i), "normalized")]
        rel = fld.get("relation") if isinstance(fld.get("relation"), dict) else None
        f_deps = []
        if rel:
            kind = rel.get("kind")
            tgt = rel.get("targetFormId")
            if kind in RELATION_DEP_KINDS:
                res, t_rid, t_name, _ = resolve_form_target(tgt, str(form_id) + ":" + str(fid), ctx)
                f_deps.append(form_dep_ref(t_rid, "form_relation:" + str(kind), res, t_name, "FormIR",
                                           {"sourceFieldId": fid, "targetFormId": tgt}))
        env = envelope(
            "FieldIR", resource_id=field_rid, resource_code=fld.get("code"), name=fname,
            dependencies=f_deps, original_evidence=field_ev,
        )
        for k, v in fld.items():
            if k in ("rawConfig", "name"):
                continue
            env[k] = copy.deepcopy(v)
        env["name"] = fname
        env["nameRaw"] = copy.deepcopy(fld.get("name"))
        env["fieldId"] = fid
        env["formId"] = form_id
        env["module"] = module
        env["fieldCode"] = fld.get("code")
        env["dataTypeRaw"] = fld.get("typeRaw")
        env["extensions"] = {"eteams": {"rawConfig": copy.deepcopy(fld.get("rawConfig")),
                                        "normalizedKeys": list(fld.keys())}}
        fields.append(env)

        # ControlIR for this field component
        ctrl_rid = "eteams:control:" + str(module) + ":" + str(form_id) + ":field:" + str(fid)
        ctrl_natural = "field:" + str(fid)
        raw_cfg = fld.get("rawConfig") if isinstance(fld.get("rawConfig"), dict) else {}
        ctrl = envelope(
            "ControlIR", resource_id=ctrl_rid, resource_code=fld.get("code"), name=fname,
            original_evidence=field_ev,
        )
        ctrl.update({
            "controlId": ctrl_natural, "formId": form_id, "module": module, "role": "field",
            "controlType": fld.get("controlType"), "typeRaw": fld.get("typeRaw"),
            "fieldId": fid, "title": fname, "code": fld.get("code"),
            "codeSource": fld.get("codeSource"), "order": fld.get("order"),
            "groupTitle": fld.get("groupTitle"), "subTableId": fld.get("subTableId"),
            "display": fld.get("display"), "hidden": fld.get("hidden"),
            "layout": copy.deepcopy(raw_cfg.get("layout")), "flow": copy.deepcopy(raw_cfg.get("flow")),
            "componentKey": raw_cfg.get("componentKey") or fld.get("controlType"),
        })
        controls.append(ctrl)

        for key in PROPERTY_KEYS:
            present = key in fld
            value = copy.deepcopy(fld.get(key)) if present else None
            cp = envelope(
                "ControlPropertyIR",
                resource_id="eteams:control-property:" + str(module) + ":" + str(form_id) + ":" + str(fid) + ":" + key,
                resource_code=key, name=(str(fname) + "." + key if fname else key),
                original_evidence=[evidence(norm_rel, "/fields/" + str(i) + "/" + key, "normalized")],
            )
            cp.update({
                "controlId": ctrl_natural, "controlResourceId": ctrl_rid, "formId": form_id,
                "module": module, "fieldId": fid, "propertyKey": key,
                "valueType": _jtype(value), "value": value, "present": present,
            })
            control_properties.append(cp)

        val = fld.get("validation")
        if val:
            dr = envelope(
                "DataRuleIR",
                resource_id="eteams:data-rule:" + str(module) + ":" + str(form_id) + ":" + str(fid) + ":validation",
                resource_code="field_validation", name=(str(fname) + " validation"),
                original_evidence=[evidence(norm_rel, "/fields/" + str(i) + "/validation", "normalized")],
            )
            dr.update({"ruleId": dr["resourceId"], "kind": "field_validation", "scope": "field",
                       "fieldId": fid, "rule": copy.deepcopy(val)})
            data_rules.append(dr)
        cond = fld.get("conditions")
        if cond:
            dr = envelope(
                "DataRuleIR",
                resource_id="eteams:data-rule:" + str(module) + ":" + str(form_id) + ":" + str(fid) + ":condition",
                resource_code="field_condition", name=(str(fname) + " condition"),
                original_evidence=[evidence(norm_rel, "/fields/" + str(i) + "/conditions", "normalized")],
            )
            dr.update({"ruleId": dr["resourceId"], "kind": "field_condition", "scope": "field",
                       "fieldId": fid, "rule": copy.deepcopy(cond)})
            data_rules.append(dr)

        fm = fld.get("formula")
        if isinstance(fm, dict) and fm:
            expr = fm.get("formula") if isinstance(fm.get("formula"), str) else None
            has_body = bool(expr)
            fid_formula = fm.get("id") or str(i)
            fo = envelope(
                "FormulaIR",
                resource_id="eteams:formula:" + str(module) + ":" + str(form_id) + ":" + str(fid) + ":" + str(fid_formula),
                resource_code=fm.get("id"), name=fm.get("name") or (str(fname) + " formula"),
                original_evidence=[evidence(norm_rel, "/fields/" + str(i) + "/formula", "normalized")],
                normalization_status=("normalized" if has_body else "partial"),
                unsupported_properties=([] if has_body else [unspecified(
                    "expressionText",
                    "new-designer getFormLayout only exposes ffExpress {name,id}; formula body is loaded separately by ExcelFormulaSelect and is not in captured evidence",
                )]),
            )
            fo.update({
                "formulaId": fm.get("id"), "formId": form_id, "module": module,
                "ownerFieldId": fid, "ownerFieldName": fname, "name": fm.get("name"),
                "expressionText": expr, "bodyAvailable": has_body,
                "parameters": copy.deepcopy(fm.get("parameters") or []),
                "returnType": fm.get("returnType"), "execute": fm.get("excute"),
                "designerVersion": designer,
            })
            fd = (ctx.get("formula_details") or {}).get(str(fm.get("id")))
            if isinstance(fd, dict) and (fd.get("formulaBody") or fd.get("formulaBodyOld")):
                body = fd.get("formulaBody") or fd.get("formulaBodyOld")
                if not has_body:
                    fo["expressionText"] = body
                    fo["bodyAvailable"] = True
                    fo["normalizationStatus"] = "normalized"
                    fo["unsupportedProperties"] = []
                fi = (ctx.get("formula_detail_index") or {}).get(str(fm.get("id")), 0)
                fo["originalEvidence"].append(evidence(
                    "eteams-research/agents/02-form-logic/formula-registry.json",
                    "/items/" + str(fi), "api_formula_detail",
                    "Formula body retrieved by read-only POST /api/excel/formula/detail",
                ))
                fo["parameters"] = copy.deepcopy(fd.get("parameters") or fo.get("parameters") or [])
                fo["returnType"] = fd.get("returnType") or fo.get("returnType")
                fo.setdefault("extensions", {})["formulaDetail"] = {
                    "formulaBodyOld": fd.get("formulaBodyOld"),
                    "functions": fd.get("functions") or [],
                    "verificationLevel": fd.get("verificationLevel"),
                    "source": "eteams-research formula-registry.json",
                }
            formulas.append(fo)

    # layouts (form page level)
    layouts: list[dict] = []
    pages = form.get("pages") or []
    for i, page in enumerate(pages):
        li = envelope(
            "LayoutIR",
            resource_id="eteams:layout:" + str(module) + ":" + str(form_id) + ":" + str(i),
            resource_code=page.get("layoutType"), name=(str(name) + " layout " + str(i)),
            original_evidence=[evidence(norm_rel, "/pages/" + str(i), "normalized")],
            validation_level="sample_verified",
        )
        ordered = sorted(raw_fields, key=lambda f: _order_num(f.get("order")))
        field_layouts = []
        for f2 in ordered:
            rc = f2.get("rawConfig") if isinstance(f2.get("rawConfig"), dict) else {}
            field_layouts.append({
                "fieldId": f2.get("fieldId"), "order": f2.get("order"),
                "layout": copy.deepcopy(rc.get("layout")), "flow": copy.deepcopy(rc.get("flow")),
            })
        groups = []
        for f2 in ordered:
            g = f2.get("groupTitle")
            if g is not None and g not in groups:
                groups.append(g)
        li.update({
            "layoutId": page.get("pageId"), "pageId": page.get("pageId"), "formId": form_id,
            "module": module, "scope": "form_page", "designerVersion": designer,
            "terminalType": page.get("terminalType"), "layoutType": page.get("layoutType"),
            "pageVersion": page.get("pageVersion"), "componentCount": page.get("componentCount"),
            "fieldOrder": [f.get("fieldId") for f in ordered], "groupTitles": groups,
            "fieldLayouts": field_layouts,
        })
        layouts.append(li)

    # regular subtables + cross-table related panels (SubTableControl) are kept apart
    subtables: list[dict] = []
    related_panels: list[dict] = []
    for i, s in enumerate(raw_subtables):
        sid = s.get("subTableId") or ("missing-subtable-" + str(i))
        s_ev = [evidence(norm_rel, "/subtables/" + str(i), "normalized")]
        s_name = _text_name(s.get("name"))
        if s.get("controlType") == "SubTableControl":
            props = s.get("properties") if isinstance(s.get("properties"), dict) else {}
            dataset = props.get("dataset") if isinstance(props.get("dataset"), dict) else None
            dataset_id = dataset.get("id") if dataset else None
            res, t_rid, t_name, tmod, target_id, resolution_method = resolve_related_panel_target(dataset, ctx)
            rp_rid = "eteams:related-panel:" + str(module) + ":" + str(form_id) + ":" + str(sid)
            rp = envelope(
                "RelatedPanelIR", resource_id=rp_rid, resource_code=(dataset_id or None), name=s_name,
                dependencies=[dependency_ref(t_rid, "related_panel_dataset", res, target_name=t_name,
                                            target_resource_type="FormIR", evidence_path=norm_rel,
                                            detail={"subTableId": sid, "targetDatasetId": dataset_id,
                                                    "targetFormId": target_id})],
                original_evidence=s_ev,
                normalization_status=("normalized" if (dataset is not None and res != "unresolved") else "partial"),
                unsupported_properties=([] if dataset is not None else [unspecified(
                    "dataset", "SubTableControl properties.dataset is missing; target form is unknown")]),
            )
            rp.update({
                "panelId": rp_rid, "subTableId": sid, "formId": form_id, "module": module,
                "name": s_name, "nameRaw": s.get("name"), "controlType": s.get("controlType"),
                "typeRaw": s.get("typeRaw"), "targetFormId": target_id,
                "targetDatasetId": dataset_id,
                "targetDatasetText": dataset.get("text") if dataset else None,
                "targetFormName": t_name, "targetModule": tmod,
                "targetResolution": res, "targetResolutionMethod": resolution_method,
                "targetDataset": copy.deepcopy(dataset),
                "bindLinkToDataSet": props.get("bindLinkToDataSet"),
                "datasetFieldCount": len(props.get("field") or []),
                "eventGroupCount": len(props.get("eventGroup") or []),
                "properties": {k: copy.deepcopy(v) for k, v in props.items() if k not in ("field", "eventGroup")},
                "fieldIds": [x.get("id") for x in (props.get("field") or []) if isinstance(x, dict)],
            })
            related_panels.append(rp)

            ctrl_rid = "eteams:control:" + str(module) + ":" + str(form_id) + ":related-panel:" + str(sid)
            ctrl = envelope("ControlIR", resource_id=ctrl_rid, resource_code=(dataset_id or target_id), name=s_name,
                            original_evidence=s_ev)
            ctrl.update({
                "controlId": "related-panel:" + str(sid), "formId": form_id, "module": module,
                "role": "related_panel", "controlType": "SubTableControl",
                "typeRaw": s.get("typeRaw"), "fieldId": None, "title": s_name,
                "subTableId": sid, "targetFormId": target_id,
                "componentKey": props.get("componentKey") or "SubTableControl",
                "bindLinkToDataSet": props.get("bindLinkToDataSet"),
                "layout": copy.deepcopy((s.get("rawConfig") or {}).get("layout") if isinstance(s.get("rawConfig"), dict) else None),
            })
            controls.append(ctrl)

            doc_dependencies.append(make_dependency_ir(
                from_rid=rp_rid, from_type="RelatedPanelIR", to_rid=t_rid,
                to_type=("FormIR" if res == "resolved" else "unresolved"),
                relation_type="related_panel_dataset", resolution_status=res, target_name=t_name,
                evidence_list=s_ev, detail={"subTableId": sid, "targetDatasetId": dataset_id, "targetFormId": target_id},
            ))
        else:
            st = envelope("SubtableIR", resource_id="eteams:subtable:" + str(module) + ":" + str(form_id) + ":" + str(sid),
                          resource_code=s.get("code"), name=s_name, original_evidence=s_ev)
            st.update({
                "subTableId": sid, "formId": form_id, "module": module, "name": s_name,
                "code": s.get("code"), "controlType": s.get("controlType"), "typeRaw": s.get("typeRaw"),
                "fieldIds": list(s.get("fieldIds") or []), "fieldCount": s.get("fieldCount", len(s.get("fieldIds") or [])),
                "properties": copy.deepcopy(s.get("properties") or {}),
                "designerVersion": designer,
            })
            st["extensions"] = {"eteams": {"rawConfig": copy.deepcopy(s.get("rawConfig"))}}
            subtables.append(st)

            ctrl_rid = "eteams:control:" + str(module) + ":" + str(form_id) + ":subtable:" + str(sid)
            ctrl = envelope("ControlIR", resource_id=ctrl_rid, resource_code=s.get("code"), name=s_name, original_evidence=s_ev)
            ctrl.update({
                "controlId": "subtable:" + str(sid), "formId": form_id, "module": module,
                "role": "subtable", "controlType": s.get("controlType"), "typeRaw": s.get("typeRaw"),
                "fieldId": None, "title": s_name, "subTableId": sid,
                "componentKey": (s.get("properties") or {}).get("componentKey") or s.get("controlType"),
            })
            controls.append(ctrl)

    # Older designers expose SubTableControl only in preview.layoutDetail, not in
    # normalized subtables. The captured external-detail-schema study has the 7 old
    # controls with display columns and filters; attach them here without duplication.
    existing_rp = {(str((rp.get("name") or "")), str(rp.get("targetFormId") or "")) for rp in related_panels}
    for src_index, item in (ctx.get("legacy_related_panels") or {}).get(str(form_id), []):
        title = item.get("title") or "related panel"
        target_fid = str(item.get("targetFormId") or "")
        key = (str(title), target_fid)
        if key in existing_rp:
            continue
        tmod = item.get("targetModule") or "workflow"
        t_name = item.get("targetFormName") or title
        t_rid = "eteams:form:" + str(tmod) + ":" + target_fid
        slug = hashlib.sha1((title + "|" + target_fid).encode("utf-8")).hexdigest()[:12]
        rp_rid = "eteams:related-panel:" + str(module) + ":" + str(form_id) + ":legacy:" + slug
        display_cols = []
        for raw in item.get("displayColumns") or []:
            if isinstance(raw, str) and "_" in raw:
                fid, ftitle = raw.split("_", 1)
            else:
                fid, ftitle = str(raw), str(raw)
            display_cols.append({"fieldId": fid, "title": ftitle, "raw": raw})
        ev_path = "eteams-research/agents/03-relations/external-detail-schema.json"
        ev = [evidence(ev_path, "/relationSubtableDisplay/" + str(src_index), "derived_legacy_subtable_control")]
        rp = envelope(
            "RelatedPanelIR", resource_id=rp_rid, resource_code=target_fid or None, name=title,
            dependencies=[dependency_ref(t_rid, "related_panel_dataset", "resolved", target_name=t_name,
                                        target_resource_type="FormIR", evidence_path=ev_path,
                                        detail={"targetFormId": target_fid, "legacyDesigner": True})],
            original_evidence=ev,
            normalization_status="normalized",
            unsupported_properties=[],
        )
        rp.update({
            "panelId": rp_rid, "subTableId": item.get("fieldId") or ("legacy-" + slug),
            "formId": form_id, "module": module, "name": title,
            "nameRaw": {"value": "子表", "nameAlias": title, "type": 0},
            "controlType": item.get("controlsKey") or "SubTableControl", "typeRaw": "layoutDetail",
            "targetFormId": target_fid, "targetDatasetId": target_fid,
            "targetDatasetText": t_name, "targetFormName": t_name, "targetModule": tmod,
            "targetResolution": "resolved", "targetResolutionMethod": "captured_external_detail_registry",
            "targetDataset": {"id": target_fid, "text": t_name, "type": "LOGIC", "module": tmod},
            "bindLinkToDataSet": True, "datasetFieldCount": len(display_cols),
            "eventGroupCount": 0,
            "properties": {"legacyDesigner": True, "filterParams": copy.deepcopy(item.get("filterParams")),
                           "filterQueryParams": copy.deepcopy(item.get("filterQueryParams")),
                           "conditionOperate": item.get("conditionOperate"), "isFilterSub": item.get("isFilterSub"),
                           "showNumCount": item.get("showNumCount"), "filterIsNull": item.get("filterIsNull")},
            "fieldIds": [c["fieldId"] for c in display_cols],
            "displayColumns": display_cols,
            "designerVersion": "old",
        })
        related_panels.append(rp)
        ctrl_rid = "eteams:control:" + str(module) + ":" + str(form_id) + ":related-panel:legacy:" + slug
        ctrl = envelope("ControlIR", resource_id=ctrl_rid, resource_code=target_fid or None, name=title, original_evidence=ev)
        ctrl.update({
            "controlId": "related-panel:legacy:" + slug, "formId": form_id, "module": module,
            "role": "related_panel", "controlType": "SubTableControl", "typeRaw": "layoutDetail",
            "fieldId": item.get("fieldId"), "title": title, "subTableId": item.get("fieldId") or ("legacy-" + slug),
            "targetFormId": target_fid, "componentKey": "SubTableControl", "bindLinkToDataSet": True,
            "layout": None,
        })
        controls.append(ctrl)
        doc_dependencies.append(make_dependency_ir(
            from_rid=rp_rid, from_type="RelatedPanelIR", to_rid=t_rid, to_type="FormIR",
            relation_type="related_panel_dataset", resolution_status="resolved", target_name=t_name,
            evidence_list=ev, detail={"targetFormId": target_fid, "legacyDesigner": True},
        ))

    # relations
    relations: list[dict] = []
    for i, r in enumerate(raw_relations):
        kind = r.get("kind")
        src_field = r.get("sourceFieldId")
        rel_rid = "eteams:relation:" + str(module) + ":" + str(form_id) + ":" + str(i)
        r_ev = [evidence(norm_rel, "/relations/" + str(i), "normalized")]
        rel_deps = []
        resolution = "not_applicable"
        target_rid = None
        if kind in RELATION_DEP_KINDS:
            resolution, target_rid, t_name, _ = resolve_form_target(
                r.get("targetFormId"), str(form_id) + ":" + str(src_field), ctx)
            if t_name is None:
                t_name = r.get("targetFormName") or None
            rel_deps.append(dependency_ref(target_rid, "form_relation:" + str(kind), resolution,
                                            target_name=t_name, target_resource_type="FormIR",
                                            evidence_path=norm_rel, detail={"sourceFieldId": src_field}))
            doc_dependencies.append(make_dependency_ir(
                from_rid=("eteams:field:" + str(module) + ":" + str(form_id) + ":" + str(src_field))
                if src_field else form_rid,
                from_type=("FieldIR" if src_field else "FormIR"),
                to_rid=target_rid, to_type=("FormIR" if resolution == "resolved" else "unresolved"),
                relation_type="form_relation:" + str(kind), resolution_status=resolution,
                target_name=t_name, evidence_list=r_ev,
                detail={"relationId": rel_rid, "sourceFieldId": src_field,
                        "targetFormId": r.get("targetFormId")},
            ))
        rr = envelope("RelationIR", resource_id=rel_rid, resource_code=(r.get("sourceFieldCode") or None),
                      name=(r.get("sourceFieldName") or "relation " + str(i)), dependencies=rel_deps,
                      original_evidence=r_ev,
                      normalization_status=("partial" if resolution == "unresolved" else "normalized"),
                      unsupported_properties=([] if resolution != "unresolved" else [unspecified(
                          "targetFormId", "source relation target form is null or not present in the enabled form catalog")]))
        for k, v in r.items():
            rr[k] = copy.deepcopy(v)
        rr["relationId"] = rel_rid
        rr["formId"] = form_id
        rr["module"] = module
        rr["targetResolution"] = resolution
        relations.append(rr)

    # explicit placeholders: form-level business rules and views are not captured in designer evidence
    rules_obj = form.get("rules") or {}
    rules_note = rules_obj.get("note") if isinstance(rules_obj, dict) else None
    business_rules: list[dict] = []
    br = envelope(
        "BusinessRuleIR",
        resource_id="eteams:business-rule:" + str(module) + ":" + str(form_id) + ":form-level-placeholder",
        resource_code="form-level-business-rules", name=(str(name) + " form-level business rules (not modelled)"),
        original_evidence=[evidence(norm_rel, "/rules", "normalized")],
        normalization_status="not_modelled", validation_level="not_verified", is_modelled=False,
        unsupported_properties=[unspecified(
            "formLevelBusinessRules",
            rules_note or "no independent form-level business rule/event object was present in the designer response",
        )],
    )
    br.update({"ruleId": br["resourceId"], "kind": "form_level_business_rule_gap", "scope": "form",
               "expressionText": None, "conditionId": None, "edgeId": None,
               "foundInSource": bool(rules_obj.get("found")) if isinstance(rules_obj, dict) else False})
    business_rules.append(br)

    views: list[dict] = []
    vw = envelope(
        "ViewIR",
        resource_id="eteams:view:" + str(module) + ":" + str(form_id) + ":list-views-placeholder",
        resource_code="list_views", name=(str(name) + " views (not collected)"),
        original_evidence=[evidence(norm_rel, None, "normalized")],
        normalization_status="not_modelled", validation_level="not_verified", is_modelled=False,
        unsupported_properties=[unspecified(
            "views", "platform list/view column configuration was not part of the captured form-export payload; views placeholder only")],
    )
    vw.update({"viewId": vw["resourceId"], "formId": form_id, "module": module,
               "kind": "list_views", "availability": "not_collected"})
    views.append(vw)

    form_ir = envelope(
        "FormIR", resource_id=form_rid, resource_code=form_code, name=name,
        original_evidence=form_ev,
    )
    form_ir.update({
        "formId": form_id, "module": module, "moduleName": form.get("moduleName"),
        "designer": designer, "designerLabel": form.get("designerLabel"),
        "status": form.get("status"), "deleted": bool(form.get("deleted")),
        "categoryId": category_id, "categoryName": category_name,
        "description": basic.get("description"), "tableName": table_name,
        "formCode": form_code, "createTime": basic.get("createTime"),
        "creator": basic.get("creator"), "formType": basic.get("formType"),
        "pageCount": len(pages), "dataModelId": data_model_rid,
        "fieldCount": len(fields), "subtableCount": len(subtables),
        "relatedPanelCount": len(related_panels), "relationCount": len(relations),
        "formulaCount": len(formulas), "dataRuleCount": len(data_rules),
        "capabilities": capabilities,
    })
    form_ir["extensions"] = {"eteams": {"basic": copy.deepcopy(basic), "configSummary": copy.deepcopy(capabilities),
                                         "rawRefs": copy.deepcopy(form.get("rawRefs") or []),
                                         "normalizedSchemaVersion": form.get("schemaVersion")}}

    dm = envelope("DataModelIR", resource_id=data_model_rid, resource_code=table_name,
                  name=(str(name) + " data model"), original_evidence=form_ev)
    dm.update({
        "formId": form_id, "module": module, "tableName": table_name,
        "fieldIds": [f.get("fieldId") for f in raw_fields], "fieldCount": len(raw_fields),
        "designer": designer, "dataModelKind": "form_table", "primaryFieldId": None,
        "subtableCount": len(subtables), "relatedPanelCount": len(related_panels),
    })

    formula_body_available = sum(1 for f in formulas if f.get("bodyAvailable"))
    coverage = {
        "isCompleteForEnabledScope": True,
        "fieldCount": len(fields), "sourceFieldCount": len(raw_fields),
        "topLevelFieldCount": sum(1 for f in raw_fields if not f.get("subTableId")),
        "subtableFieldCount": sum(1 for f in raw_fields if f.get("subTableId")),
        "subtableCount": len(subtables), "relatedPanelCount": len(related_panels),
        "relationCount": len(relations), "formulaCount": len(formulas),
        "formulaBodyAvailableCount": formula_body_available,
        "formulaBodyUnavailableCount": len(formulas) - formula_body_available,
        "validationRuleCount": sum(1 for r in data_rules if r.get("kind") == "field_validation"),
        "conditionRuleCount": sum(1 for r in data_rules if r.get("kind") == "field_condition"),
        "controlCount": len(controls), "controlPropertyCount": len(control_properties),
        "layoutCount": len(layouts), "viewCount": len(views),
        "businessRuleCount": 0,
        "businessRulePlaceholderCount": len(business_rules),
        "permissionsCollected": False,
        "viewsCollected": False,
        "formLevelBusinessRulesCollected": False,
        "gaps": [
            {"kind": "formula_body_unavailable", "count": len(formulas) - formula_body_available,
             "detail": "new designer only exposes ffExpress reference; old designer body captured when present"},
            {"kind": "views_not_collected", "count": 1,
             "detail": "ViewIR placeholder only; platform list view config not in captured payload"},
            {"kind": "form_level_business_rules_not_found", "count": 1,
             "detail": rules_note or "no independent rule/event object in designer response"},
            {"kind": "form_permissions_not_collected", "count": 1,
             "detail": "form-level permission payloads not part of the captured normalized form"},
            {"kind": "layout_containers_not_enumerated", "count": len(pages),
             "detail": "page componentCount includes non-field layout containers; only field-level layout/flow retained"},
        ],
    }

    doc = {
        "schemaVersion": SCHEMA_VERSION,
        "documentType": "source-ir.form",
        "generatedAt": ctx["snapshot_at"],
        "generator": GENERATOR,
        "snapshot": ctx["snapshot"],
        "form": form_ir,
        "dataModel": dm,
        "fields": fields,
        "controls": controls,
        "controlProperties": control_properties,
        "layouts": layouts,
        "subtables": subtables,
        "relatedPanels": related_panels,
        "relations": relations,
        "formulas": formulas,
        "permissions": [],
        "views": views,
        "businessRules": business_rules,
        "dataRules": data_rules,
        "actions": [],
        "dependencies": doc_dependencies,
        "coverage": coverage,
        "extensions": {"eteams": {"normalizedSchemaVersion": form.get("schemaVersion"),
                                   "designer": designer}},
    }
    return doc
def _dig(obj: Any, *keys: str) -> Any:
    cur = obj
    for k in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def _operator_groups(node: dict) -> tuple[list[dict], int]:
    groups: list[dict] = []
    total_rules = 0
    for g in node.get("operatorGroups") or []:
        if not isinstance(g, dict):
            continue
        data = _dig(g, "detail", "response", "data") or []
        rules: list[dict] = []
        for r in data if isinstance(data, list) else []:
            if not isinstance(r, dict):
                continue
            rr = copy.deepcopy(r)
            refs = []
            for d in r.get("hrmBrowserDataDtos") or []:
                if isinstance(d, dict):
                    refs.append({"id": d.get("id"), "entityType": d.get("_entityType") or d.get("entityType"),
                                 "name": d.get("name"), "title": d.get("title")})
            rr.pop("hrmBrowserDataDtos", None)
            rr["operatorRefs"] = refs
            rr["operatorCount"] = len(refs)
            rules.append(rr)
        total_rules += len(rules)
        groups.append({"groupId": g.get("groupId"), "groupName": g.get("groupName"),
                       "ruleCount": g.get("ruleCount"), "rules": rules})
    return groups, total_rules


def _node_menu_entries(node: dict) -> list[dict]:
    data = _dig(node, "config", "nodeMenu", "response", "data") or {}
    entries: list[dict] = []
    if not isinstance(data, dict):
        return entries
    for bucket in ("topmenu", "moremenu", "hidemenu"):
        for it in data.get(bucket) or []:
            if not isinstance(it, dict):
                continue
            entries.append({
                "bucket": bucket, "id": it.get("id"), "menuType": it.get("menutype"),
                "useable": it.get("useable"), "orderId": it.get("orderid"),
                "istop": it.get("istop"), "title": it.get("title") or it.get("defaultName"),
                "defaultName": it.get("defaultName"),
            })
    return entries


def normalize_workflow(w: dict, ctx: dict) -> dict:
    """Normalize one workflow export document into a Source IR v3 workflow document."""
    wid = w.get("workflowId")
    wname = w.get("workflowName")
    wl_info = ctx["workflow_list_index"].get(wid, {})
    wf_root = ctx["workflow_root"]
    wf_path = (Path(wf_root) / "workflows" / (str(wid) + ".json")).as_posix()
    wl_path = (Path(wf_root) / "workflow-list.json").as_posix()
    wf_ev = [evidence(wf_path, None, "raw"), evidence(wl_path, "/workflows", "catalog")]
    wf_rid = "eteams:workflow:" + str(wid)

    basic = w.get("basic") or {}
    base_vals = _dig(basic, "baseSet", "response", "data", "data") or {}
    if not isinstance(base_vals, dict):
        base_vals = {}
    versions = _dig(basic, "versions", "response", "data") or []
    relate_form = _dig(basic, "relateForm", "response", "data") or {}
    org_control = _dig(basic, "orgControl", "response", "data")
    ref_info = _dig(basic, "refInfo", "response", "data")
    judge_has_history = _dig(basic, "judgeHasHistory", "response", "data")

    form_items = base_vals.get("formId") or []
    main_ids = [x.get("id") for x in form_items if isinstance(x, dict) and x.get("id")]
    main_names = [x.get("name") for x in form_items if isinstance(x, dict) and x.get("name")]
    if not main_ids and isinstance(relate_form, dict) and relate_form.get("formId"):
        main_ids = [relate_form.get("formId")]
    main_id = main_ids[0] if main_ids else None
    binding_res, binding_rid, binding_name, binding_module = resolve_form_target(
        main_id, "workflow:" + str(wid), ctx)
    linked_forms = wl_info.get("linkedForms") or []

    form_binding = {
        "mainFormId": main_id,
        "mainFormIds": main_ids,
        "mainFormName": binding_name or (main_names[0] if main_names else None),
        "mainFormModule": binding_module,
        "mainFormResolution": binding_res,
        "mainFormResolved": binding_res == "resolved",
        "linkedForms": copy.deepcopy(linked_forms),
        "relateFormId": relate_form.get("formId") if isinstance(relate_form, dict) else None,
        "relateFormMode": base_vals.get("relateFormMode"),
        "bindingSource": "basic.baseSet.response.data.data.formId",
    }

    binding_deps = []
    doc_dependencies: list[dict] = []
    for mid in (main_ids or [None]):
        res, t_rid, t_name, _ = resolve_form_target(mid, "workflow:" + str(wid), ctx)
        if t_name is None and main_names:
            t_name = main_names[0]
        binding_deps.append(dependency_ref(t_rid, "workflow_primary_form", res, target_name=t_name,
                                            target_resource_type="FormIR", evidence_path=wf_path))
        doc_dependencies.append(make_dependency_ir(
            from_rid=wf_rid, from_type="WorkflowIR", to_rid=t_rid,
            to_type=("FormIR" if res == "resolved" else "unresolved"),
            relation_type="workflow_primary_form", resolution_status=res,
            target_name=t_name, evidence_list=[evidence(wf_path, "/basic/baseSet", "raw")],
            detail={"workflowId": wid, "targetFormId": mid},
        ))

    nodes: list[dict] = []
    permissions: list[dict] = []
    actions: list[dict] = []
    business_rules: list[dict] = []
    node_names: dict[str, str] = {}
    for i, n in enumerate(w.get("nodes") or []):
        nid = n.get("nodeId") or ("missing-node-" + str(i))
        nname = n.get("nodeName")
        node_names[nid] = nname
        n_ev = [evidence(wf_path, "/nodes/" + str(i), "raw")]
        n_rid = "eteams:workflow-node:" + str(wid) + ":" + str(nid)
        og, rule_total = _operator_groups(n)
        fp = _dig(n, "fieldPermission", "response", "data") or {}
        if not isinstance(fp, dict):
            fp = {}
        perm_id = fp.get("permissionId")
        perm_ev = [evidence(wf_path, "/nodes/" + str(i) + "/fieldPermission", "raw")]
        perm_rid = "eteams:permission:workflow:" + str(wid) + ":node:" + str(nid) + ":field"
        perm = envelope("PermissionIR", resource_id=perm_rid, resource_code=perm_id,
                        name=(str(nname) + " field permission"), original_evidence=perm_ev,
                        normalization_status=("normalized" if fp else "partial"))
        perm.update({
            "permissionId": perm_id, "scope": "workflow_node_field_permission",
            "formId": fp.get("formId"), "nodeId": nid, "workflowId": wid,
            "allFieldIds": list(fp.get("allFieldIds") or []),
            "readFieldIds": list(fp.get("readFieldIds") or []),
            "writeFieldIds": list(fp.get("writeFieldIds") or []),
            "disabledWriteFieldIds": list(fp.get("disabledWriteFieldIds") or []),
            "defaultPropFieldIds": list(fp.get("defaultPropFieldIds") or []),
            "readonlyFieldCount": fp.get("readonlyFieldCount"),
            "allowModify": fp.get("allowModify"),
            "fieldListCount": len(fp.get("fieldList") or []),
            "fieldPermissionSummary": copy.deepcopy(n.get("fieldPermissionSummary")),
        })
        permissions.append(perm)

        node_settings_raw = _dig(n, "config", "nodeSet", "response", "data", "data") or {}
        if not isinstance(node_settings_raw, dict):
            node_settings_raw = {}
        layout_raw = _dig(n, "config", "nodeLayout", "response", "data") or {}
        if isinstance(layout_raw, dict):
            layout_settings = {k: v for k, v in layout_raw.items() if k != "displayLayoutForm"}
            layout_settings["hasDisplayLayoutForm"] = bool(layout_raw.get("displayLayoutForm"))
        else:
            layout_settings = {}
        menu_entries = _node_menu_entries(n)
        add_action = bool(n.get("hasAddAction"))
        xml_attrs = n.get("xmlAttrs") or {}
        flags = {
            "hasAddAction": add_action,
            "isHaveSubWorkflow": xml_attrs.get("isHaveSubWorkflow") if isinstance(xml_attrs, dict) else None,
            "operatorGroupCount": len(og),
            "operatorRuleCount": rule_total,
        }
        node_ir = envelope("WorkflowNodeIR", resource_id=n_rid, resource_code=nid, name=nname,
                           original_evidence=n_ev)
        node_ir.update({
            "nodeId": nid, "workflowId": wid, "nodeName": nname,
            "nodeType": n.get("nodeType"), "nodeTypeName": n.get("nodeTypeName"),
            "nodeAttribute": n.get("nodeAttribute"), "position": copy.deepcopy(n.get("position")),
            "operatorSummary": n.get("operatorNameStr"), "operatorGroups": og,
            "operatorGroupCount": len(og), "operatorRuleCount": rule_total,
            "fieldPermissionId": perm_id, "fieldPermissionResourceId": perm_rid,
            "fieldPermissionSummary": copy.deepcopy(n.get("fieldPermissionSummary")),
            "nodeSettings": copy.deepcopy(node_settings_raw), "layoutSettings": layout_settings,
            "flags": flags, "hasAddAction": add_action,
            "menuEntryCount": len(menu_entries),
        })
        node_ir["extensions"] = {"eteams": {"xmlAttrs": copy.deepcopy(xml_attrs),
                                            "configKeys": sorted((n.get("config") or {}).keys()),
                                            "menus": copy.deepcopy(_dig(n, "config", "nodeMenu", "response", "data") or {})}}
        nodes.append(node_ir)

        action_rid = "eteams:action:workflow:" + str(wid) + ":node:" + str(nid) + ":menu"
        if menu_entries:
            ac = envelope("ActionIR", resource_id=action_rid, resource_code="workflow_node_menu",
                          name=(str(nname) + " node menu actions"), original_evidence=n_ev)
            ac.update({
                "actionId": action_rid, "kind": "workflow_node_menu_set", "scope": "workflow_node",
                "ownerId": n_rid, "nodeId": nid, "workflowId": wid, "entries": menu_entries,
                "entryCount": len(menu_entries),
                "enabledEntryCount": sum(1 for e in menu_entries if e.get("useable") in (1, True, "1")),
                "addAction": add_action,
            })
            actions.append(ac)

    edges: list[dict] = []
    conditions_total = 0
    conditional_edges = 0
    for i, l in enumerate(w.get("links") or []):
        lid = l.get("linkId") or ("missing-link-" + str(i))
        e_ev = [evidence(wf_path, "/links/" + str(i), "raw")]
        e_rid = "eteams:workflow-edge:" + str(wid) + ":" + str(lid)
        src = l.get("source")
        tgt = l.get("target")
        raw = l.get("raw") or {}
        conds = l.get("conditions") or []
        if conds:
            conditional_edges += 1
            conditions_total += len(conds)
        flags = {
            "hasCondition": bool(l.get("hasCondition")),
            "isDefault": bool(l.get("isDefault")),
            "isReject": bool(l.get("isReject")),
            "hasAddAction": str(raw.get("hasAddAction", "0")) in ("1", "true", "True"),
        }
        tips = raw.get("linkTipsInfo") if isinstance(raw, dict) else None
        edge_ir = envelope("WorkflowEdgeIR", resource_id=e_rid, resource_code=lid,
                           name=l.get("linkName") or ("edge " + str(lid)), original_evidence=e_ev)
        edge_ir.update({
            "edgeId": lid, "workflowId": wid, "name": l.get("linkName"),
            "source": src, "target": tgt,
            "sourceName": node_names.get(src), "targetName": node_names.get(tgt),
            "orderId": l.get("orderId"), "flags": flags,
            "conditionKey": l.get("conditionKey"), "condition": copy.deepcopy(conds[0]) if conds else None,
            "conditions": copy.deepcopy(conds), "conditionCount": len(conds),
            "tipsInfo": tips or "",
        })
        edge_ir["extensions"] = {"eteams": {"xmlAttrs": copy.deepcopy(raw)}}
        edges.append(edge_ir)

        for j, cond in enumerate(conds):
            if not isinstance(cond, dict):
                continue
            cid = cond.get("conditionId") or (str(lid) + "-" + str(j))
            br_rid = ("eteams:business-rule:workflow:" + str(wid) + ":edge:" + str(lid) + ":condition:" + str(cid))
            br = envelope("BusinessRuleIR", resource_id=br_rid, resource_code=cid,
                          name=cond.get("conditionName") or cond.get("conditionCn") or ("condition " + str(cid)),
                          original_evidence=[evidence(wf_path, "/links/" + str(i) + "/conditions/" + str(j), "raw")])
            br.update({
                "ruleId": br_rid, "kind": "workflow_condition", "scope": "workflow_edge",
                "workflowId": wid, "edgeId": lid, "conditionId": cid,
                "conditionName": cond.get("conditionName"), "expressionText": cond.get("conditionCn"),
                "source": cond.get("source"), "sqlwhere": cond.get("sqlwhere"),
                "conditionKey": l.get("conditionKey"),
            })
            business_rules.append(br)

    wf_ir = envelope("WorkflowIR", resource_id=wf_rid,
                     resource_code=wl_info.get("code") or base_vals.get("wfSymbol") or wid,
                     name=wname, dependencies=binding_deps, original_evidence=wf_ev)
    wf_ir.update({
        "workflowId": wid, "workflowName": wname, "designerVersion": "n/a",
        "status": wl_info.get("status") or base_vals.get("status"),
        "statusText": wl_info.get("statusText"),
        "categoryId": wl_info.get("categoryId"), "categoryName": wl_info.get("categoryName"),
        "code": wl_info.get("code") or base_vals.get("wfSymbol"),
        "workflowType": copy.deepcopy(base_vals.get("workflowType") or wl_info.get("workflowType")),
        "basic": {k: copy.deepcopy(base_vals.get(k)) for k in (
            "workflowName", "workflowDesc", "wfSymbol", "relateFormMode", "relateForm", "isFree",
            "isLock", "status", "createClient", "createPcShow", "createMobileShow", "helpDoc",
            "addDefaultHide", "stopFlowData", "orderId"
        )},
        "formBinding": form_binding,
        "versions": copy.deepcopy(versions),
        "orgControl": copy.deepcopy(org_control),
        "refInfo": copy.deepcopy(ref_info),
        "judgeHasHistory": judge_has_history,
        "nodeCount": len(nodes), "edgeCount": len(edges),
        "conditionCount": conditions_total, "conditionalEdgeCount": conditional_edges,
        "operatorGroupCount": sum(1 for n in nodes for _ in n.get("operatorGroups") or []),
        "operatorRuleCount": sum(n.get("operatorRuleCount") or 0 for n in nodes),
        "permissionCount": len(permissions), "actionCount": len(actions),
        "menuEntryCount": sum(a.get("entryCount", 0) for a in actions),
    })
    wf_ir["extensions"] = {"eteams": {"listInfo": copy.deepcopy(wl_info),
                                      "collection": copy.deepcopy(w.get("collection")),
                                      "rawFilesCount": len(w.get("rawFiles") or [])}}

    coverage = {
        "isCompleteForEnabledScope": True,
        "nodeCount": len(nodes), "edgeCount": len(edges),
        "conditionCount": conditions_total, "conditionalEdgeCount": conditional_edges,
        "operatorGroupCount": wf_ir["operatorGroupCount"],
        "operatorRuleCount": wf_ir["operatorRuleCount"],
        "permissionCount": len(permissions), "nodeFieldPermissionCount": len(permissions),
        "actionCount": len(actions), "menuEntryCount": wf_ir["menuEntryCount"],
        "businessRuleCount": len(business_rules),
        "formBindingResolved": binding_res,
        "gaps": [
            {"kind": "workflow_form_binding_unresolved" if binding_res == "unresolved" else "none",
             "count": 0 if binding_res != "unresolved" else 1,
             "detail": "workflow primary form not present in enabled form catalog" if binding_res == "unresolved" else ""},
            {"kind": "workflow_node_settings_partial", "count": 0,
             "detail": "node menu/settings summarized; full raw responses remain referenced by workflow JSON pointer"},
        ],
    }

    return {
        "schemaVersion": SCHEMA_VERSION,
        "documentType": "source-ir.workflow",
        "generatedAt": ctx["snapshot_at"],
        "generator": GENERATOR,
        "snapshot": ctx["snapshot"],
        "workflow": wf_ir,
        "nodes": nodes,
        "edges": edges,
        "permissions": permissions,
        "businessRules": business_rules,
        "actions": actions,
        "dataRules": [],
        "dependencies": doc_dependencies,
        "coverage": coverage,
        "extensions": {"eteams": {"workflowExportSchemaVersion": w.get("schemaVersion")}},
    }

def normalize_forms(forms, ctx):
    """Normalize a list of normalized form documents (deleted entries are skipped)."""
    return [normalize_form(f, ctx) for f in forms if not f.get("deleted")]


def normalize_workflows(workflows, ctx):
    """Normalize a list of workflow export documents."""
    return [normalize_workflow(w, ctx) for w in workflows]
