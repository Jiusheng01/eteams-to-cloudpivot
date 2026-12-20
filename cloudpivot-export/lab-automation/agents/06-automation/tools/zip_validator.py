"""Structural validation of native cloudpivot application ZIP exports (local only)."""
from __future__ import annotations

import os
import zipfile
from typing import Any

from . import jsonnorm, zip_reader


def _add(checks: list, check_id: str, passed: bool, detail: str = "") -> None:
    checks.append({"id": check_id, "passed": bool(passed), "detail": detail})


def validate_native_zip(zip_path: str) -> dict:
    """Validate the common structure of a native cloudpivot app ZIP.

    Returns {"checks": [...], "facts": {...}, "passed": bool, "summary": {...}}.
    This only reads local files; it never calls a platform endpoint.
    """
    loaded = zip_reader.read_zip_documents(zip_path)
    summary = loaded["summary"]
    docs_raw = loaded["documents"]
    docs = {name.replace("\\", "/"): doc for name, doc in docs_raw.items()}
    json_errors = loaded["jsonErrors"]
    checks: list = []
    facts: dict = {
        "zip_valid": summary["zipValid"],
        "zip_sha256": summary["sha256"],
        "zip_bytes": summary["bytes"],
        "zip_entry_count": summary["entryCount"],
        "zip_file_entry_count": summary["fileEntryCount"],
        "zip_json_entry_count": summary["jsonEntryCount"],
        "zip_unsafe_path_count": len(summary["unsafePaths"]),
        "zip_duplicate_count": len(summary["duplicates"]),
        "zip_encrypted_count": len(summary["encryptedEntries"]),
        "zip_json_error_count": len(json_errors),
        "zip_single_root": summary["singleRoot"],
        "zip_root_prefix": summary["rootPrefixes"][0] if summary["singleRoot"] else None,
    }

    _add(checks, "zip.valid", summary["zipValid"], "; ".join(summary["errors"]))
    _add(checks, "zip.no_unsafe_paths", not summary["unsafePaths"], str(summary["unsafePaths"]))
    _add(checks, "zip.no_duplicates", not summary["duplicates"], str(summary["duplicates"]))
    _add(checks, "zip.no_encryption", not summary["encryptedEntries"], str(summary["encryptedEntries"]))
    _add(checks, "zip.limits_ok", not summary["limitViolations"], "; ".join(summary["limitViolations"]))
    _add(checks, "zip.single_root", summary["singleRoot"], str(summary["rootPrefixes"]))
    _add(checks, "zip.all_json_parsed", not json_errors, str(json_errors[:5]))

    names = [e["normalized"] for e in summary["entries"] if not e["isDir"]]

    def has_suffix(suffix: str) -> bool:
        return any(n == suffix or n.endswith("/" + suffix) for n in names)

    manifest = None
    for n in names:
        if n == "manifest.json" or n.endswith("/manifest.json"):
            manifest = docs.get(n)
            break
    facts["manifest_code"] = manifest.get("code") if isinstance(manifest, dict) else None
    facts["manifest_name"] = manifest.get("name") if isinstance(manifest, dict) else None
    biz_models = manifest.get("bizModels") if isinstance(manifest, dict) else None
    biz_model_codes = []
    if isinstance(biz_models, list):
        for m in biz_models:
            if isinstance(m, dict) and m.get("code"):
                biz_model_codes.append(m.get("code"))
    facts["manifest_biz_model_count"] = len(biz_model_codes)

    dm = None
    for n in names:
        if n.endswith(".dm.json") and "/meta/dm/" in n:
            dm = docs.get(n)
            break
    dm_schemas = dm.get("bizSchema") if isinstance(dm, dict) else None
    facts["dm_biz_schema_count"] = len(dm_schemas) if isinstance(dm_schemas, list) else 0
    first_schema = dm_schemas[0] if isinstance(dm_schemas, list) and dm_schemas else {}
    facts["dm_first_code"] = first_schema.get("code") if isinstance(first_schema, dict) else None
    facts["dm_property_count"] = len(first_schema.get("properties") or []) if isinstance(first_schema, dict) else 0

    form = None
    for n in names:
        if n.endswith(".form.json") and "/meta/form/" in n:
            form = docs.get(n)
            break
    sheets = form.get("bizSheets") if isinstance(form, dict) else None
    facts["form_sheet_count"] = len(sheets) if isinstance(sheets, list) else 0
    first_sheet = sheets[0] if isinstance(sheets, list) and sheets else {}
    facts["form_first_code"] = first_sheet.get("code") if isinstance(first_sheet, dict) else None
    facts["form_first_published"] = first_sheet.get("published") if isinstance(first_sheet, dict) else None
    facts["form_draft_sheet_count"] = sum(
        1 for s in (sheets or []) if isinstance(s, dict) and s.get("draftAttributesJson")
    ) if isinstance(sheets, list) else 0

    view = None
    for n in names:
        if n.endswith(".view.json") and "/meta/view/" in n:
            view = docs.get(n)
            break
    biz_query = view.get("bizQuery") if isinstance(view, dict) else None
    if isinstance(biz_query, list):
        facts["view_biz_query_count"] = len(biz_query)
    elif isinstance(biz_query, dict):
        facts["view_biz_query_count"] = 1
    else:
        facts["view_biz_query_count"] = 0

    wf = None
    for n in names:
        if n.endswith(".workflow.json") and "/meta/workflow/" in n:
            wf = docs.get(n)
            break
    templates = wf.get("processTemplateMetadas") if isinstance(wf, dict) else None
    facts["workflow_template_count"] = len(templates) if isinstance(templates, list) else 0

    version_text = ""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for n in zf.namelist():
                if n.replace("\\", "/").endswith("/version.md") or n == "version.md":
                    version_text = zf.read(n).decode("utf-8-sig").strip()
                    break
    except Exception:
        version_text = ""
    facts["version_md"] = version_text
    facts["version_md_looks_semver"] = bool(version_text) and version_text.count(".") == 2 and all(
        part.isdigit() for part in version_text.split(".")
    )

    code = facts["manifest_code"]
    expected = ["manifest.json", "version.md", "README.md",
                "dependencies/platform/environment/environment.json"]
    if code:
        expected += ["meta/dm/%s.dm.json" % code, "meta/form/%s.form.json" % code,
                     "meta/view/%s.view.json" % code, "meta/workflow/%s.workflow.json" % code,
                     "meta/report/%s.report.json" % code]
    missing = [e for e in expected if not has_suffix(e)]
    facts["required_entry_count"] = len(expected)
    facts["missing_required_entries"] = missing
    facts["missing_required_entry_count"] = len(missing)

    _add(checks, "entries.required_present", not missing and bool(code), "missing: %s" % missing)
    _add(checks, "manifest.present_with_code", isinstance(manifest, dict) and bool(code), "code=%r" % (code,))
    _add(checks, "manifest.has_biz_models", bool(biz_model_codes), "bizModels=%s" % biz_model_codes)
    _add(checks, "dm.schema_present", facts["dm_biz_schema_count"] >= 1,
         "bizSchema count=%d" % facts["dm_biz_schema_count"])
    _add(checks, "manifest.model_matches_dm", bool(facts["dm_first_code"]) and facts["dm_first_code"] in biz_model_codes,
         "dm code=%r, manifest bizModels=%s" % (facts["dm_first_code"], biz_model_codes))
    _add(checks, "form.sheet_present", facts["form_sheet_count"] >= 1,
         "bizSheets=%d" % facts["form_sheet_count"])
    _add(checks, "form.first_sheet_matches_model", facts["form_first_code"] == facts["dm_first_code"],
         "form=%r dm=%r" % (facts["form_first_code"], facts["dm_first_code"]))
    _add(checks, "view.biz_query_present", facts["view_biz_query_count"] >= 1,
         "bizQuery entries=%d" % facts["view_biz_query_count"])
    _add(checks, "workflow.process_templates_present", isinstance(templates, list),
         "processTemplateMetadas is %s" % type(templates).__name__)
    _add(checks, "version.md_looks_semver", facts["version_md_looks_semver"], repr(version_text))

    return {
        "checks": checks,
        "facts": facts,
        "passed": all(c["passed"] for c in checks),
        "summary": {
            "path": os.path.abspath(zip_path),
            "entryCount": summary["entryCount"],
            "rootPrefixes": summary["rootPrefixes"],
            "sha256": summary["sha256"],
        },
    }


def summarize_checks(checks: list) -> dict:
    passed = sum(1 for c in checks if c["passed"])
    return {"total": len(checks), "passed": passed, "failed": len(checks) - passed}
