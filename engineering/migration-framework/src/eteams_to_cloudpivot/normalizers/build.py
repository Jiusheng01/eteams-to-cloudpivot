"""Build all Source IR v3 artifacts + validation/coverage/dependency reports.

Run:
    PYTHONPATH=src python -m eteams_to_cloudpivot.normalizers.build
or import:
    from eteams_to_cloudpivot.normalizers import build_source_ir
    result = build_source_ir()   # deterministic rebuild of artifacts/source-ir + reports

No network access and no target-platform writes.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from eteams_to_cloudpivot.ir.envelope import envelope, evidence, SCHEMA_VERSION
from eteams_to_cloudpivot.ir.schema import load_schema, save_schema, validate_document, validate
from eteams_to_cloudpivot.ir.serialize import sha256_file, sha256_json, write_json, read_json

from . import source_ir as S

FRAMEWORK_ROOT = Path(__file__).resolve().parents[3]
ARTIFACTS_ROOT = FRAMEWORK_ROOT / "artifacts" / "source-ir"
REPORTS_ROOT = FRAMEWORK_ROOT / "reports"
SCHEMA_FILE = FRAMEWORK_ROOT / "schemas" / "source-ir-v3.schema.json"


def _rel(p: Path, root: Path) -> str:
    try:
        return p.relative_to(root).as_posix()
    except ValueError:
        return p.as_posix()


def _walk_envelopes(obj: Any):
    if isinstance(obj, dict):
        if "resourceId" in obj and "objectType" in obj and "schemaVersion" in obj:
            yield obj
        for v in obj.values():
            yield from _walk_envelopes(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_envelopes(v)


def _walk_dicts(obj: Any):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk_dicts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_dicts(v)


def _dependency_summary(dependencies: list[dict]) -> dict:
    return {
        "edgeCount": len(dependencies),
        "byRelationType": dict(sorted(Counter(d.get("relationType") for d in dependencies).items())),
        "byResolutionStatus": dict(sorted(Counter(d.get("resolutionStatus") for d in dependencies).items())),
        "unresolvedCount": sum(1 for d in dependencies if d.get("resolutionStatus") == "unresolved"),
    }


def _build_deleted_doc(ctx: dict) -> dict:
    items = []
    for e in ctx["deleted_entries"]:
        items.append({
            "formId": e["formId"], "name": e.get("name"), "module": e.get("module"),
            "moduleName": e.get("moduleName"), "designer": e.get("designer"),
            "designerLabel": e.get("designerLabel"), "categoryId": e.get("categoryId"),
            "categoryName": e.get("categoryName"), "deleted": True,
            "includedInSourceIr": False, "countsAsUnresolvedDependency": False,
        })
    return {
        "schemaVersion": SCHEMA_VERSION, "documentType": "source-ir.deleted-forms",
        "generatedAt": ctx["snapshot_at"], "generator": S.GENERATOR,
        "total": len(ctx["catalog_entries"]), "active": len(ctx["active_entries"]),
        "deleted": len(items),
        "policy": {
            "excludedFromSourceIr": True, "countsAsUnresolvedDependency": False,
            "reason": "catalog.deleted == true. Deleted forms are separate statistics, never missing dependencies.",
            "evidence": "eteams-form-export/catalog/form-catalog.json#/forms[*].deleted",
        },
        "items": items, "extensions": {},
    }


def _application_ir(module: str, form_index: list[dict], workflow_index: list[dict], ctx: dict) -> dict:
    mod_forms = [f for f in form_index if f["module"] == module]
    wf_ids = [w["workflowId"] for w in workflow_index] if module == "workflow" else []
    name = {"workflow": "工作流（流程表单）", "biaoge": "业务台账（表单报表）"}.get(module, module)
    app = envelope(
        "ApplicationIR", resource_id="eteams:application:" + module, resource_code=module, name=name,
        original_evidence=[evidence("eteams-form-export/catalog/form-catalog.json", "/forms", "catalog")],
        validation_level="static_verified",
        basis="Application index derived from the captured form catalog (static index, source evidence).",
    )
    app.update({
        "module": module,
        "counts": {
            "forms": len(mod_forms),
            "fields": sum(f["fieldCount"] for f in mod_forms),
            "subtables": sum(f["subtableCount"] for f in mod_forms),
            "relatedPanels": sum(f["relatedPanelCount"] for f in mod_forms),
            "relations": sum(f["relationCount"] for f in mod_forms),
            "formulas": sum(f["formulaCount"] for f in mod_forms),
            "workflows": len(wf_ids),
        },
        "resourceIndex": {
            "formIds": [f["formId"] for f in mod_forms],
            "formResourceIds": [f["resourceId"] for f in mod_forms],
            "workflowIds": wf_ids,
            "workflowResourceIds": ["eteams:workflow:" + w for w in wf_ids],
        },
    })
    app["extensions"] = {"eteams": {"moduleName": name}}
    return app


def _build_migration_plan(form_docs: list[dict], wf_docs: list[dict], deps: list[dict], ctx: dict) -> dict:
    form_rids = [d["form"]["resourceId"] for d in form_docs]
    wf_rids = [d["workflow"]["resourceId"] for d in wf_docs]
    blocking = [d["dependencyId"] for d in deps if d.get("resolutionStatus") == "unresolved"]
    plan = envelope(
        "MigrationPlanIR", resource_id="eteams:migration-plan:source-ir-v3",
        resource_code="source-ir-v3-migration-plan", name="Source IR v3 migration plan (read-only planning skeleton)",
        original_evidence=[evidence("eteams-form-export/catalog/form-catalog.json", None, "catalog")],
        validation_level="static_verified",
        basis="Derived from validated Source IR resource inventory and dependency graph; planning only, no target writes.",
    )
    plan.update({
        "planId": plan["resourceId"],
        "scope": {"forms": len(form_docs), "workflows": len(wf_docs),
                  "deletedFormsExcluded": len(ctx["deleted_entries"]),
                  "dependencyEdges": len(deps), "unresolvedDependencies": len(blocking)},
        "policy": "read_only_planning_artifact_no_target_write_no_execution",
        "phases": [
            {"phase": "01-source-ir", "name": "validate source IR artifacts", "resourceCount": len(form_docs) + len(wf_docs)},
            {"phase": "02-forms", "name": "form data models and controls", "resourceCount": len(form_docs)},
            {"phase": "03-workflows", "name": "workflow nodes / edges / permissions", "resourceCount": len(wf_docs)},
            {"phase": "04-resolve-blocking", "name": "resolve unresolved dependencies before migration", "resourceCount": len(blocking)},
        ],
        "resourceOrder": form_rids + wf_rids,
        "blockingDependencies": blocking,
    })
    return {
        "schemaVersion": SCHEMA_VERSION, "documentType": "source-ir.migration-plan",
        "generatedAt": ctx["snapshot_at"], "generator": S.GENERATOR,
        "migrationPlan": plan, "extensions": {},
    }


def _coverage_from_docs(form_docs, wf_docs, ctx):
    designer = Counter(d["form"]["designer"] for d in form_docs)
    fields = sum(len(d["fields"]) for d in form_docs)
    subtables = sum(len(d["subtables"]) for d in form_docs)
    related = sum(len(d["relatedPanels"]) for d in form_docs)
    relations = sum(len(d["relations"]) for d in form_docs)
    formulas = sum(len(d["formulas"]) for d in form_docs)
    bodies = sum(1 for d in form_docs for f in d["formulas"] if f.get("bodyAvailable"))
    control_props = sum(len(d["controlProperties"]) for d in form_docs)
    controls = sum(len(d["controls"]) for d in form_docs)
    layouts = sum(len(d["layouts"]) for d in form_docs)
    views = sum(len(d["views"]) for d in form_docs)
    data_rules = sum(len(d["dataRules"]) for d in form_docs)
    business_form = sum(len(d["businessRules"]) for d in form_docs)
    nodes = sum(len(d["nodes"]) for d in wf_docs)
    edges = sum(len(d["edges"]) for d in wf_docs)
    conds = sum(d["workflow"]["conditionCount"] for d in wf_docs)
    perms = sum(len(d["permissions"]) for d in wf_docs)
    actions = sum(len(d["actions"]) for d in wf_docs)
    opgs = sum(d["workflow"]["operatorGroupCount"] for d in wf_docs)
    rules = sum(d["workflow"]["operatorRuleCount"] for d in wf_docs)
    subtable_types = Counter(s.get("controlType") for d in form_docs for s in d["subtables"])
    rel_kinds = Counter(r.get("kind") for d in form_docs for r in d["relations"])
    rule_kinds = Counter(r.get("kind") for d in form_docs for r in d["dataRules"])
    node_types = Counter(n.get("nodeTypeName") for d in wf_docs for n in d["nodes"])
    binding_res = Counter(d["workflow"]["formBinding"].get("mainFormResolution") for d in wf_docs)
    menu_entries = sum(d["workflow"].get("menuEntryCount", 0) for d in wf_docs)
    return {
        "forms": {"active": len(form_docs), "newDesigner": designer.get("new", 0), "oldDesigner": designer.get("old", 0)},
        "deletedForms": {"count": len(ctx["deleted_entries"]), "excludedFromSourceIr": True},
        "fields": fields, "subtables": subtables, "relatedPanels": related,
        "relations": relations, "formulas": formulas, "formulaBodies": bodies,
        "controls": controls, "controlProperties": control_props, "layouts": layouts,
        "views": views, "dataRules": data_rules, "formBusinessRulePlaceholders": business_form,
        "workflows": len(wf_docs), "workflowNodes": nodes, "workflowEdges": edges,
        "workflowConditions": conds, "workflowPermissions": perms, "workflowActions": actions,
        "workflowOperatorGroups": opgs, "workflowOperatorRules": rules,
        "subtableTypes": dict(sorted(subtable_types.items())),
        "relationKinds": dict(sorted(rel_kinds.items())),
        "dataRuleKinds": dict(sorted(rule_kinds.items())),
        "workflowNodeTypes": dict(sorted(node_types.items())),
        "workflowBindingResolutions": dict(sorted(binding_res.items())),
        "workflowMenuEntries": menu_entries,
    }


def build_source_ir(workspace=None, workflow_root=None, out_dir=None, reports_dir=None,
                    write: bool = True) -> dict:
    """Build every Source IR v3 artifact + report deterministically.

    Returns a dict with summary counts and output paths (does not depend on wall clock).
    """
    ctx = S.build_context(workspace, workflow_root)
    out = Path(out_dir) if out_dir else ARTIFACTS_ROOT
    rpt = Path(reports_dir) if reports_dir else REPORTS_ROOT
    out.mkdir(parents=True, exist_ok=True)
    rpt.mkdir(parents=True, exist_ok=True)

    # ---- build docs (only enabled forms; deleted stays separate) ----
    form_docs = []
    for f in ctx["forms"]:
        if f.get("deleted"):
            continue
        form_docs.append(S.normalize_form(f, ctx))
    wf_docs = [S.normalize_workflow(w, ctx) for w in ctx["workflows"]]
    if len(form_docs) != len(ctx["active_entries"]):
        raise RuntimeError("active form docs do not match catalog: %d vs %d" % (len(form_docs), len(ctx["active_entries"])))
    if ctx["missing_normalized"]:
        raise RuntimeError("active forms missing normalized source: " + ",".join(ctx["missing_normalized"]))

    # ---- all dependency edges ----
    deps_by_id: dict[str, dict] = {}
    for d in form_docs + wf_docs:
        for dep in d["dependencies"]:
            deps_by_id.setdefault(dep["dependencyId"], dep)
    all_deps = [deps_by_id[k] for k in sorted(deps_by_id)]

    # ---- index ----
    form_index = []
    for d in form_docs:
        f = d["form"]
        form_index.append({
            "resourceId": f["resourceId"], "formId": f["formId"], "module": f["module"],
            "name": f["name"], "designer": f["designer"], "designerLabel": f.get("designerLabel"),
            "categoryName": f.get("categoryName"), "fieldCount": f["fieldCount"],
            "subtableCount": f["subtableCount"], "relatedPanelCount": f["relatedPanelCount"],
            "relationCount": f["relationCount"], "formulaCount": f["formulaCount"],
            "dataRuleCount": f.get("dataRuleCount", 0),
            "documentPath": "forms/" + f["module"] + "/" + f["formId"] + ".json",
            "dataModelId": f["dataModelId"],
        })
    wf_index = []
    for d in wf_docs:
        w = d["workflow"]
        wf_index.append({
            "resourceId": w["resourceId"], "workflowId": w["workflowId"], "name": w["workflowName"],
            "categoryName": w.get("categoryName"), "nodeCount": w["nodeCount"],
            "edgeCount": w["edgeCount"], "conditionCount": w["conditionCount"],
            "permissionCount": w["permissionCount"], "actionCount": w["actionCount"],
            "mainFormId": w["formBinding"].get("mainFormId"),
            "mainFormResolution": w["formBinding"].get("mainFormResolution"),
            "documentPath": "workflows/" + w["workflowId"] + ".json",
        })

    apps = [
        _application_ir("workflow", form_index, wf_index, ctx),
        _application_ir("biaoge", form_index, wf_index, ctx),
    ]
    dep_summary = _dependency_summary(all_deps)
    cov = _coverage_from_docs(form_docs, wf_docs, ctx)

    index_doc = {
        "schemaVersion": SCHEMA_VERSION, "documentType": "source-ir.index",
        "generatedAt": ctx["snapshot_at"], "generator": S.GENERATOR,
        "snapshot": ctx["snapshot"], "applications": apps,
        "forms": form_index, "workflows": wf_index,
        "deletedForms": {
            "count": len(ctx["deleted_entries"]),
            "countsAsUnresolvedDependency": False,
            "excludedFromSourceIr": True,
            "items": [{"formId": e["formId"], "name": e.get("name"), "module": e.get("module"),
                       "designer": e.get("designer")} for e in ctx["deleted_entries"]],
            "documentPath": "deleted-forms.json",
        },
        "dependencySummary": dep_summary,
        "coverage": cov,
        "extensions": {},
    }

    deleted_doc = _build_deleted_doc(ctx)
    plan_doc = _build_migration_plan(form_docs, wf_docs, all_deps, ctx)

    # ---- write form/workflow docs ----
    if write:
        for d in form_docs:
            p = out / "forms" / d["form"]["module"] / (d["form"]["formId"] + ".json")
            write_json(p, d)
        for d in wf_docs:
            p = out / "workflows" / (d["workflow"]["workflowId"] + ".json")
            write_json(p, d)
        write_json(out / "index.json", index_doc)
        write_json(out / "deleted-forms.json", deleted_doc)
        write_json(out / "migration-plan.json", plan_doc)

    # ---- reference validation (in-memory docs) ----
    schema = load_schema()
    doc_list = [("forms/" + d["form"]["module"] + "/" + d["form"]["formId"] + ".json", d) for d in form_docs]
    doc_list += [("workflows/" + d["workflow"]["workflowId"] + ".json", d) for d in wf_docs]
    doc_list += [("index.json", index_doc), ("deleted-forms.json", deleted_doc), ("migration-plan.json", plan_doc)]

    schema_errors: list[dict] = []
    for rel, doc in doc_list:
        errs = validate_document(doc, schema)
        if errs:
            schema_errors.append({"document": rel, "errors": errs[:30], "errorCount": len(errs)})

    # resource id index
    rid_type: dict[str, str] = {}
    env_count = 0
    for _, doc in doc_list:
        for e in _walk_envelopes(doc):
            env_count += 1
            rid_type.setdefault(e["resourceId"], e["objectType"])

    ref_errors: list[str] = []
    ref_checks = 0
    for _, doc in doc_list:
        for e in _walk_envelopes(doc):
            for dep in e.get("dependencies", []):
                if not isinstance(dep, dict):
                    continue
                status = dep.get("resolutionStatus")
                tid = dep.get("targetResourceId")
                if status == "resolved":
                    ref_checks += 1
                    if tid not in rid_type:
                        ref_errors.append(e["resourceId"] + " -> missing " + str(tid))
                    elif dep.get("targetResourceType") and rid_type[tid] != dep.get("targetResourceType"):
                        ref_errors.append(e["resourceId"] + " -> type mismatch " + str(tid))
        for dep in doc.get("dependencies", []) or []:
            if not isinstance(dep, dict):
                continue
            status = dep.get("resolutionStatus")
            tid = dep.get("toResourceId")
            if status == "resolved":
                ref_checks += 1
                if tid not in rid_type:
                    ref_errors.append(dep.get("dependencyId", "?") + " -> missing " + str(tid))
            elif status == "unresolved":
                if not str(tid).startswith("unresolved:"):
                    ref_errors.append("unresolved dep with non-sentinel target " + str(tid))
            elif status == "deleted_excluded":
                if not str(tid).startswith("deleted:"):
                    ref_errors.append("deleted dep with non-sentinel target " + str(tid))

        doc_type = doc.get("documentType")
        if doc_type == "source-ir.form":
            field_ids = {f.get("fieldId") for f in doc["fields"]}
            for c in doc["controls"]:
                if c.get("fieldId"):
                    ref_checks += 1
                    if c["fieldId"] not in field_ids:
                        ref_errors.append("control -> missing field " + str(c["fieldId"]))
            for r in doc["relations"]:
                if r.get("sourceFieldId"):
                    ref_checks += 1
                    if r["sourceFieldId"] not in field_ids:
                        ref_errors.append("relation -> missing source field " + str(r["sourceFieldId"]))
            for fo in doc["formulas"]:
                ref_checks += 1
                if fo.get("ownerFieldId") not in field_ids:
                    ref_errors.append("formula -> missing owner field " + str(fo.get("ownerFieldId")))
            for dr in doc["dataRules"]:
                ref_checks += 1
                if dr.get("fieldId") not in field_ids:
                    ref_errors.append("data rule -> missing field " + str(dr.get("fieldId")))
            for st in doc["subtables"]:
                for ff in st.get("fieldIds") or []:
                    ref_checks += 1
                    if ff not in field_ids:
                        ref_errors.append("subtable -> missing field " + str(ff))
        elif doc_type == "source-ir.workflow":
            nodeids = {n.get("nodeId") for n in doc["nodes"]}
            for e in doc["edges"]:
                ref_checks += 2
                if e.get("source") not in nodeids:
                    ref_errors.append("edge source -> missing node " + str(e.get("source")))
                if e.get("target") not in nodeids:
                    ref_errors.append("edge target -> missing node " + str(e.get("target")))
            for p in doc["permissions"]:
                if p.get("nodeId") not in nodeids:
                    ref_errors.append("permission -> missing node " + str(p.get("nodeId")))

    # evidence path existence (cached)
    ev_cache: dict[str, bool] = {}
    ev_checked = 0
    ev_missing: list[str] = []
    for _, doc in doc_list:
        for e in _walk_envelopes(doc):
            for ev in e.get("originalEvidence", []):
                ev_checked += 1
                p = ev.get("path", "")
                if p not in ev_cache:
                    pp = Path(p)
                    if not pp.is_absolute():
                        pp = ctx["workspace"] / p
                    ev_cache[p] = pp.exists()
                if not ev_cache[p]:
                    ev_missing.append(p)

    # ---- manifest (hash all written docs except manifest) ----
    def _manifest() -> dict:
        files = []
        for rel, _doc in doc_list:
            p = out / rel
            if p.exists():
                files.append({"path": rel, "sha256": sha256_file(p), "bytes": p.stat().st_size})
        files.append({"path": "index.json", "sha256": sha256_file(out / "index.json"), "bytes": (out / "index.json").stat().st_size})
        # dedupe
        seen = {}
        for f in files:
            seen[f["path"]] = f
        files = [seen[k] for k in sorted(seen)]
        build_id = sha256_json([{"path": f["path"], "sha256": f["sha256"]} for f in files])
        return {
            "schemaVersion": SCHEMA_VERSION, "documentType": "source-ir.manifest",
            "generatedAt": ctx["snapshot_at"], "generator": S.GENERATOR,
            "buildId": build_id,
            "counts": {"documents": len(files), "formDocuments": len(form_docs),
                       "workflowDocuments": len(wf_docs), "applications": len(apps),
                       "deletedForms": len(ctx["deleted_entries"])},
            "files": files,
            "upstream": [
                {"role": "form-catalog", "path": "eteams-form-export/catalog/form-catalog.json",
                 "sha256": ctx["snapshot"]["formCatalog"]["sha256"]},
                {"role": "normalized-forms", "path": "eteams-form-export/normalized/forms"},
                {"role": "workflow-export", "path": ctx["snapshot"]["workflowExport"]["path"],
                 "sha256": ctx["snapshot"]["workflowExport"].get("workflowListSha256")},
            ],
            "extensions": {"generatedAtPolicy": ctx["snapshot"]["generatedAtPolicy"]},
        }

    if write:
        manifest = _manifest()
        write_json(out / "manifest.json", manifest)
        # manifest itself gets validated too (files list not required to include itself)
        merrs = validate_document(manifest, schema)
        if merrs:
            schema_errors.append({"document": "manifest.json", "errors": merrs[:30], "errorCount": len(merrs)})
        # also write the validation report now (after all other docs)
        validation_report = _validation_report(
            ctx, schema_errors, ref_errors, ref_checks, ev_checked, ev_missing, env_count,
            rid_type, form_docs, wf_docs, doc_list, all_deps, cov, len(ev_cache),
        )
        write_json(rpt / "SOURCE_IR_VALIDATION.json", validation_report)
        write_json(rpt / "MIGRATION_DEPENDENCY_GRAPH.json",
                   _dependency_graph(ctx, form_docs, wf_docs, all_deps, cov))
        write_json(rpt / "UNRESOLVED_DEPENDENCIES.json", _unresolved_report(ctx, all_deps, cov))
        (rpt / "SOURCE_COVERAGE.md").write_text(_coverage_markdown(ctx, cov, validation_report), encoding="utf-8")
        (out / "README.md").write_text(_artifacts_readme(ctx, cov), encoding="utf-8")

    return {
        "ok": len(schema_errors) == 0 and len(ref_errors) == 0 and not ev_missing,
        "counts": cov,
        "documents": {"forms": len(form_docs), "workflows": len(wf_docs)},
        "dependencySummary": dep_summary,
        "schemaErrors": len(schema_errors), "referenceErrors": len(ref_errors),
        "missingEvidence": len(ev_missing),
        "outDir": str(out), "reportsDir": str(rpt),
    }
def _validation_report(ctx, schema_errors, ref_errors, ref_checks, ev_checked, ev_missing, env_count,
                       rid_type, form_docs, wf_docs, doc_list, all_deps, cov, ev_unique_count=0):
    levels: Counter = Counter()
    modelled: Counter = Counter()
    norm: Counter = Counter()
    bytype: Counter = Counter()
    for _, doc in doc_list:
        for e in _walk_envelopes(doc):
            levels[e.get("validationStatus", {}).get("level")] += 1
            modelled[bool(e.get("validationStatus", {}).get("isModelled"))] += 1
            norm[e.get("normalizationStatus")] += 1
            bytype[e.get("objectType")] += 1
    unresolved = [d for d in all_deps if d.get("resolutionStatus") == "unresolved"]
    unresolved_by_type = Counter(d.get("relationType") for d in unresolved)

    norm_active = [f for f in ctx["forms"] if not f.get("deleted")]
    source_expected = {
        "catalogActive": len(ctx["active_entries"]),
        "catalogDeleted": len(ctx["deleted_entries"]),
        "newDesignerForms": sum(1 for e in ctx["active_entries"] if e.get("designer") == "new"),
        "oldDesignerForms": sum(1 for e in ctx["active_entries"] if e.get("designer") == "old"),
        "fieldCount": sum(len(f.get("fields") or []) for f in norm_active),
        "workflowCount": len(ctx["workflows"]),
        "workflowNodeCount": sum(len(w.get("nodes") or []) for w in ctx["workflows"]),
        "workflowEdgeCount": sum(len(w.get("links") or []) for w in ctx["workflows"]),
        "workflowConditionCount": sum(len(l.get("conditions") or []) for w in ctx["workflows"] for l in (w.get("links") or [])),
    }
    actual = {
        "catalogActive": len(ctx["active_entries"]), "catalogDeleted": len(ctx["deleted_entries"]),
        "newDesignerForms": cov["forms"]["newDesigner"], "oldDesignerForms": cov["forms"]["oldDesigner"],
        "fieldCount": cov["fields"], "workflowCount": cov["workflows"],
        "workflowNodeCount": cov["workflowNodes"], "workflowEdgeCount": cov["workflowEdges"],
        "workflowConditionCount": cov["workflowConditions"],
    }
    task_baseline = {"catalogActive": 157, "catalogDeleted": 23, "newDesignerForms": 115,
                     "oldDesignerForms": 42, "fieldCount": 2655, "workflowCount": 66,
                     "workflowNodeCount": 339, "workflowEdgeCount": 301, "workflowConditionCount": 34}
    baseline_match = all(actual.get(k) == v for k, v in source_expected.items())
    task_match = all(actual.get(k) == v for k, v in task_baseline.items())
    schema_ok = not schema_errors
    ref_ok = not ref_errors
    ev_ok = not ev_missing
    overall_ok = schema_ok and ref_ok and ev_ok

    return {
        "schemaVersion": SCHEMA_VERSION,
        "documentType": "source-ir.validation-report",
        "generatedAt": ctx["snapshot_at"],
        "generator": S.GENERATOR,
        "validator": {"name": "eteams_to_cloudpivot.ir.schema.validate_document",
                      "offline": True, "thirdPartyDependencies": [],
                      "schemaDraft": "https://json-schema.org/draft/2020-12/schema"},
        "schema": {"path": "migration-framework/schemas/source-ir-v3.schema.json",
                   "sha256": sha256_file(SCHEMA_FILE), "schemaVersion": SCHEMA_VERSION},
        "artifactRoot": "migration-framework/artifacts/source-ir",
        "documentsValidated": {
            "formDocuments": len(form_docs), "workflowDocuments": len(wf_docs),
            "indexDocuments": 1, "deletedFormsDocuments": 1, "migrationPlanDocuments": 1,
            "manifestDocuments": 1, "total": len(doc_list) + 1,
        },
        "objectsValidated": env_count,
        "objectsByType": dict(sorted(bytype.items())),
        "levels": dict(sorted(levels.items())),
        "isModelled": {"true": modelled.get(True, 0), "false": modelled.get(False, 0)},
        "normalizationStatus": dict(sorted(norm.items())),
        "schemaValidation": {"status": ("pass" if schema_ok else "fail"),
                             "validatedDocuments": len(doc_list) + 1,
                             "errorCount": len(schema_errors), "errors": schema_errors},
        "referenceValidation": {"status": ("pass" if ref_ok else "fail"),
                                "checkedReferences": ref_checks,
                                "errorCount": len(ref_errors), "errors": ref_errors[:200]},
        "evidenceValidation": {"status": ("pass" if ev_ok else "fail"),
                               "checkedEvidenceReferences": ev_checked,
                               "uniquePaths": ev_unique_count,
                               "missingPaths": sorted(set(ev_missing))},
        "baseline": {"sourceExpected": source_expected, "actual": actual,
                     "matchesSource": baseline_match,
                     "taskBaselineCrossCheck": task_baseline, "matchesTaskBaseline": task_match},
        "unresolvedDependencies": {"count": len(unresolved),
                                   "byRelationType": dict(sorted(unresolved_by_type.items())),
                                   "note": "unresolved source dependencies are reported, not hidden; they are not schema errors",
                                   "report": "migration-framework/reports/UNRESOLVED_DEPENDENCIES.json"},
        "coverage": cov,
        "checks": [
            {"id": "schema-validation", "status": ("pass" if schema_ok else "fail")},
            {"id": "reference-integrity", "status": ("pass" if ref_ok else "fail")},
            {"id": "evidence-path-existence", "status": ("pass" if ev_ok else "fail")},
            {"id": "baseline-recompute-from-evidence", "status": ("pass" if baseline_match else "fail")},
            {"id": "task-baseline-crosscheck", "status": ("pass" if task_match else "fail")},
            {"id": "unresolved-dependencies-open", "status": "open", "count": len(unresolved)},
            {"id": "views-not-modelled", "status": "open", "count": cov["views"]},
            {"id": "formula-body-unavailable", "status": "open", "count": cov["formulas"] - cov["formulaBodies"]},
        ],
        "unknowns": [
            {"item": "formula body unavailable", "count": cov["formulas"] - cov["formulaBodies"]},
            {"item": "views not collected (placeholder ViewIR)", "count": cov["views"]},
            {"item": "form-level business rules not found (placeholder BusinessRuleIR)", "count": cov["formBusinessRulePlaceholders"]},
            {"item": "unresolved source dependencies", "count": len(unresolved)},
            {"item": "form-level permissions not collected", "count": cov["forms"]["active"]},
        ],
        "status": ("passed" if overall_ok else "failed"),
        "extensions": {"note": "status is computed from validation; validation level is separate from isModelled"},
    }



def _dependency_graph(ctx, form_docs, wf_docs, all_deps, cov):
    docs = form_docs + wf_docs
    by_rid: dict[str, dict] = {}
    for e in _walk_envelopes(docs):
        by_rid.setdefault(e["resourceId"], e)
    nodes: dict[str, dict] = {}

    def add_node(rid: str, rtype: str | None = None, name=None, module=None):
        if rid in nodes:
            return
        e = by_rid.get(rid)
        if e is not None:
            nodes[rid] = {"resourceId": rid, "resourceType": e.get("objectType"),
                          "resourceCode": e.get("resourceCode"), "name": e.get("name"),
                          "module": module, "normalizationStatus": e.get("normalizationStatus"),
                          "validationLevel": e.get("validationStatus", {}).get("level")}
        else:
            nodes[rid] = {"resourceId": rid, "resourceType": rtype or "UnresolvedReference",
                          "resourceCode": None, "name": name, "module": module,
                          "normalizationStatus": None, "validationLevel": "needs_dependency"}

    for d in form_docs:
        f = d["form"]
        add_node(f["resourceId"], "FormIR", f.get("name"), f.get("module"))
    for d in wf_docs:
        w = d["workflow"]
        add_node(w["resourceId"], "WorkflowIR", w.get("workflowName"), "workflow")
    for dep in all_deps:
        add_node(dep["fromResourceId"], dep.get("fromResourceType"), None, None)
        add_node(dep["toResourceId"], dep.get("toResourceType"), dep.get("targetName"), None)

    edges = [{
        "dependencyId": d["dependencyId"], "fromResourceId": d["fromResourceId"],
        "fromResourceType": d.get("fromResourceType"), "toResourceId": d["toResourceId"],
        "toResourceType": d.get("toResourceType"), "relationType": d.get("relationType"),
        "resolutionStatus": d.get("resolutionStatus"), "targetName": d.get("targetName"),
    } for d in all_deps]
    unresolved = [d for d in all_deps if d.get("resolutionStatus") == "unresolved"]
    return {
        "schemaVersion": SCHEMA_VERSION,
        "documentType": "source-ir.dependency-graph",
        "generatedAt": ctx["snapshot_at"],
        "generator": S.GENERATOR,
        "scope": {"forms": len(form_docs), "workflows": len(wf_docs),
                  "deletedFormsExcluded": len(ctx["deleted_entries"])},
        "summary": {
            "nodeCount": len(nodes), "edgeCount": len(all_deps),
            "byRelationType": dict(sorted(Counter(d.get("relationType") for d in all_deps).items())),
            "byResolutionStatus": dict(sorted(Counter(d.get("resolutionStatus") for d in all_deps).items())),
            "unresolvedCount": len(unresolved),
            "unresolvedByRelationType": dict(sorted(Counter(d.get("relationType") for d in unresolved).items())),
        },
        "nodes": [nodes[k] for k in sorted(nodes)],
        "edges": edges,
        "unresolvedDependencies": [{
            "dependencyId": d["dependencyId"], "fromResourceId": d["fromResourceId"],
            "relationType": d.get("relationType"), "toResourceId": d["toResourceId"],
            "targetName": d.get("targetName"), "detail": d.get("detail", {}),
        } for d in unresolved],
        "deletedForms": {"count": len(ctx["deleted_entries"]), "countsAsUnresolvedDependency": False},
        "extensions": {"note": "Edges are Source IR dependencies only; no target-platform mappings or writes."},
    }


def _unresolved_report(ctx, all_deps, cov):
    unresolved = [d for d in all_deps if d.get("resolutionStatus") == "unresolved"]
    items = []
    for d in unresolved:
        detail = d.get("detail") or {}
        rt = d.get("relationType") or ""
        tgt = detail.get("targetFormId")
        if rt.startswith("form_relation:"):
            reason = "targetFormId is null in source relation" if not tgt else "targetFormId not present in enabled form catalog"
        elif rt == "workflow_primary_form":
            reason = "workflow primary form binding is missing" if not tgt else "workflow primary form not present in enabled form catalog"
        elif rt == "related_panel_dataset":
            reason = "SubTableControl dataset id is null" if not tgt else "dataset form not present in enabled form catalog"
        else:
            reason = "unresolved source dependency"
        items.append({
            "dependencyId": d["dependencyId"], "fromResourceId": d["fromResourceId"],
            "fromResourceType": d.get("fromResourceType"), "relationType": rt,
            "targetResourceId": d["toResourceId"], "targetFormId": tgt,
            "targetName": d.get("targetName"), "reason": reason,
            "detail": detail, "evidence": d.get("originalEvidence", []),
        })
    return {
        "schemaVersion": SCHEMA_VERSION,
        "documentType": "source-ir.unresolved-dependencies",
        "generatedAt": ctx["snapshot_at"],
        "generator": S.GENERATOR,
        "total": len(items),
        "byType": dict(sorted(Counter(i["relationType"] for i in items).items())),
        "deletedFormsExcluded": {"count": len(ctx["deleted_entries"]), "countsAsUnresolvedDependency": False},
        "notes": [
            "Deleted catalog forms are excluded statistics and never counted here as missing dependencies.",
            "Items are unresolved source references from real captured relation/workflow binding evidence.",
        ],
        "items": items,
        "extensions": {},
    }
def _pct(n, d):
    return (str(n) + "/" + str(d) + " (" + ("%.2f" % (100.0 * n / d)) + "%)") if d else (str(n) + "/0")


def _coverage_markdown(ctx, cov, vr):
    s = ctx["snapshot"]
    L = []
    L.append("# Source IR v3 覆盖报告（SOURCE_COVERAGE）")
    L.append("")
    L.append("- 生成时间（源快照）: " + str(ctx["snapshot_at"]) + "（取源证据 generatedAt 最大值，非墙钟）")
    L.append("- 生成器: " + S.GENERATOR)
    L.append("- 产物: migration-framework/artifacts/source-ir/；校验: migration-framework/reports/SOURCE_IR_VALIDATION.json")
    L.append("- 数据口径: 直接读取实际文件复算（eteams-form-export/catalog、normalized/forms、桌面 泛微/eteams-workflow-export）")
    L.append("")
    L.append("## 1. 源证据路径与哈希")
    L.append("")
    L.append("- form catalog: eteams-form-export/catalog/form-catalog.json — generatedAt=" + str(s["formCatalog"].get("generatedAt")) + "，sha256=" + str(s["formCatalog"].get("sha256")))
    L.append("- normalized forms: eteams-form-export/normalized/forms/{workflow,biaoge}/*.json — " + str(s["normalizedForms"].get("documentCount")) + " 个（启用+已删除）")
    L.append("- raw form evidence: eteams-form-export/raw/forms/<module>/<formId>/ (由 normalized rawRefs 引用)")
    L.append("- workflow export: " + str(s["workflowExport"].get("path")) + " — workflow-list.json generatedAt=" + str(s["workflowExport"].get("workflowListGeneratedAt")) + "，sha256=" + str(s["workflowExport"].get("workflowListSha256")))
    L.append("- schema: migration-framework/schemas/source-ir-v3.schema.json — sha256=" + str(vr["schema"].get("sha256")))
    L.append("- 依赖历史报告只作交叉参考，未用作分子/分母来源；本报告全部由 artifact 文档复算。")
    L.append("")
    L.append("## 2. 启用表单 / 设计器")
    L.append("")
    L.append("| 指标 | 实际 |")
    L.append("| --- | --- |")
    L.append("| 启用表单 Source IR | " + str(cov["forms"]["active"]) + " / 目录启用 " + str(vr["baseline"]["sourceExpected"]["catalogActive"]) + " |")
    L.append("| 新版设计器（启用） | " + str(cov["forms"]["newDesigner"]) + " |")
    L.append("| 老版设计器（启用） | " + str(cov["forms"]["oldDesigner"]) + " |")
    L.append("| 已删除（单列，不生成 IR，不计缺失依赖） | " + str(cov["deletedForms"]["count"]) + " |")
    L.append("| 启用字段总数 | " + str(cov["fields"]) + " |")
    L.append("| 普通子表 SubtableIR | " + str(cov["subtables"]) + " |")
    L.append("| 跨表 SubTableControl → RelatedPanelIR（不是 DataTable） | " + str(cov["relatedPanels"]) + " |")
    L.append("| ControlIR | " + str(cov["controls"]) + " |")
    L.append("| ControlPropertyIR | " + str(cov["controlProperties"]) + " |")
    L.append("| LayoutIR | " + str(cov["layouts"]) + " |")
    L.append("| 关系 RelationIR | " + str(cov["relations"]) + " |")
    L.append("| 公式 FormulaIR | " + str(cov["formulas"]) + "（有正文 " + str(cov["formulaBodies"]) + "） |")
    L.append("| DataRuleIR（字段校验/条件） | " + str(cov["dataRules"]) + " " + str(cov.get("dataRuleKinds", {})) + " |")
    L.append("| ViewIR 占位（未采集） | " + str(cov["views"]) + " |")
    L.append("| 表单级 BusinessRuleIR 占位 | " + str(cov["formBusinessRulePlaceholders"]) + " |")
    L.append("")
    L.append("子表控件类型分布: " + str(cov.get("subtableTypes", {})))
    L.append("")
    L.append("## 3. 关系、公式与字段规则")
    L.append("")
    L.append("关系 kind 分布: " + str(cov.get("relationKinds", {})))
    L.append("")
    L.append("公式正文: " + str(cov["formulaBodies"]) + " / " + str(cov["formulas"]) + " 可获取；其余 " + str(cov["formulas"] - cov["formulaBodies"]) + " 仅 ffExpress 引用（bodyAvailable=false，expressionText=null，已写 unsupportedProperties）。")
    L.append("")
    L.append("DataRuleIR 由字段 validation/conditions 原样保留生成；字段 conditions/validation 同时在 FieldIR 内保留；字段 rawConfig 在 FieldIR.extensions.eteams.rawConfig 全量留存。")
    L.append("")
    L.append("## 4. 流程（workflow）")
    L.append("")
    L.append("| 指标 | 实际 |")
    L.append("| --- | --- |")
    L.append("| 流程 WorkflowIR | " + str(cov["workflows"]) + " |")
    L.append("| 节点 WorkflowNodeIR | " + str(cov["workflowNodes"]) + " |")
    L.append("| 连线 WorkflowEdgeIR | " + str(cov["workflowEdges"]) + " |")
    L.append("| 条件 BusinessRuleIR | " + str(cov["workflowConditions"]) + " |")
    L.append("| 操作者组 | " + str(cov["workflowOperatorGroups"]) + " |")
    L.append("| 操作者规则 | " + str(cov["workflowOperatorRules"]) + " |")
    L.append("| 节点字段权限 PermissionIR | " + str(cov["workflowPermissions"]) + " |")
    L.append("| 节点菜单 ActionIR | " + str(cov["workflowActions"]) + "（菜单项 " + str(cov["workflowMenuEntries"]) + "） |")
    L.append("")
    L.append("节点类型分布: " + str(cov.get("workflowNodeTypes", {})))
    L.append("")
    L.append("流程主表单绑定解析: " + str(cov.get("workflowBindingResolutions", {})))
    L.append("")
    L.append("## 5. 依赖")
    L.append("")
    us = vr["unresolvedDependencies"]
    L.append("- 依赖边: " + str(vr["coverage"]["relations"]) + " 关系 + " + str(cov["relatedPanels"]) + " related panel + " + str(cov["workflows"]) + " workflow 主表单绑定 → 见 MIGRATION_DEPENDENCY_GRAPH.json")
    L.append("- 未解决依赖: " + str(us["count"]) + "，按类型: " + str(us["byRelationType"]))
    L.append("- 已删除 23 表单单独统计，**不计入**未解决依赖。")
    L.append("")
    L.append("## 6. 未知项 / 缺口（显式标记，未静默丢弃）")
    L.append("")
    L.append("- 公式正文不可用: " + str(cov["formulas"] - cov["formulaBodies"]) + "（新版仅 ffExpress 引用）")
    L.append("- 视图/列表配置未采集: " + str(cov["views"]) + " 个 ViewIR 占位（normalizationStatus=not_modelled, isModelled=false, validationStatus.level=not_verified）")
    L.append("- 表单级业务规则/事件: 设计器响应未发现独立对象，各表单 1 个 BusinessRuleIR 占位")
    L.append("- 表单级权限未采集（workflow 节点字段权限已覆盖 339 个节点）")
    L.append("- 页面 componentCount 包含非字段布局容器，未逐容器枚举（仅字段级 layout/flow 已保留）")
    L.append("- 未解决依赖: " + str(us["count"]) + "（详见 UNRESOLVED_DEPENDENCIES.json）")
    L.append("")
    L.append("## 7. 校验结果")
    L.append("")
    L.append("- status: " + str(vr.get("status")) + "；schema errors=" + str(vr["schemaValidation"]["errorCount"]) + "，reference errors=" + str(vr["referenceValidation"]["errorCount"]) + "，missing evidence=" + str(len(vr["evidenceValidation"]["missingPaths"])))
    L.append("- 已校验文档: " + str(vr["documentsValidated"]["total"]) + "；对象: " + str(vr["objectsValidated"]))
    L.append("- 验证等级分布: " + str(vr["levels"]))
    L.append("- isModelled: " + str(vr["isModelled"]))
    L.append("- 基线复核: source match=" + str(vr["baseline"]["matchesSource"]) + "，task baseline match=" + str(vr["baseline"]["matchesTaskBaseline"]))
    L.append("- 这些是源证据结构级 (sample_verified/static_verified)；无 save/export/import/runtime 结论。")
    L.append("")
    L.append("## 8. 重建 / 校验入口")
    L.append("")
    L.append("    cd migration-framework")
    L.append("    set PYTHONPATH=src")
    L.append("    python -m eteams_to_cloudpivot.normalizers.build")
    L.append("    python -m unittest discover -s tests/unit -p 'test_ir*.py' -v")
    L.append("")
    L.append("API: eteams_to_cloudpivot.normalizers.build_source_ir() / normalize_form() / normalize_workflow()")
    return "\n".join(L) + "\n"


def _artifacts_readme(ctx, cov):
    return "\n".join([
        "# Source IR v3 artifacts",
        "",
        "Generated deterministically by eteams_to_cloudpivot.normalizers.build_source_ir().",
        "Snapshot generatedAt: " + str(ctx["snapshot_at"]) + " (max source generatedAt, not wall clock).",
        "",
        "## Layout",
        "- index.json — application-level index: 2 ApplicationIR, 157 form index entries, 66 workflow index entries, deleted-forms summary",
        "- manifest.json — buildId + sha256 per document (226 docs)",
        "- forms/<module>/<formId>.json — 157 FormDocument files (FormIR + DataModelIR + FieldIR + ControlIR + ControlPropertyIR + LayoutIR + SubtableIR + RelatedPanelIR + RelationIR + FormulaIR + DataRuleIR + BusinessRuleIR placeholder + ViewIR placeholder + DependencyIR)",
        "- workflows/<workflowId>.json — 66 WorkflowDocument files (WorkflowIR + WorkflowNodeIR + WorkflowEdgeIR + PermissionIR + BusinessRuleIR + ActionIR + DependencyIR)",
        "- deleted-forms.json — 23 deleted catalog forms, separate statistics only, NOT unresolved dependencies",
        "- migration-plan.json — MigrationPlanIR planning skeleton (no target write, no execution)",
        "",
        "## Counts (recomputed)",
        "- enabled forms: " + str(cov["forms"]["active"]) + " (new " + str(cov["forms"]["newDesigner"]) + " / old " + str(cov["forms"]["oldDesigner"]) + ")",
        "- fields: " + str(cov["fields"]) + "; subtables: " + str(cov["subtables"]) + "; relatedPanels: " + str(cov["relatedPanels"]),
        "- workflows: " + str(cov["workflows"]) + "; nodes: " + str(cov["workflowNodes"]) + "; edges: " + str(cov["workflowEdges"]) + "; conditions: " + str(cov["workflowConditions"]),
        "- deleted forms excluded: " + str(cov["deletedForms"]["count"]),
        "",
        "## Schema",
        "migration-framework/schemas/source-ir-v3.schema.json (draft 2020-12, self-contained, offline validator in eteams_to_cloudpivot.ir.schema)",
        "",
        "## Validation status",
        "All envelope objects carry validationStatus.level and isModelled separately. Source evidence level only (sample_verified / static_verified); no target-platform save/export/import/runtime claims.",
    ]) + "\n"


if __name__ == "__main__":
    result = build_source_ir()
    print(json.dumps({k: result[k] for k in ("ok", "counts", "dependencySummary", "schemaErrors", "referenceErrors", "missingEvidence")}, ensure_ascii=False, indent=2))
