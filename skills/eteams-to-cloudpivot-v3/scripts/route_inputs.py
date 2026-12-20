"""Classify supplied files and identify clean base candidates without writing or importing."""
import argparse
import json
from pathlib import Path
from zipfile import is_zipfile, BadZipFile
from pack_chain import read_package
from preflight import base_checks, visibility_scope

KINDS = {"eteams-old-form": "eteams_old_json", "eteams-new-form": "eteams_new_json",
         "cloudpivot-form-config": "cloudpivot_json"}


def classify(path):
    result = {"path": str(path), "kind": "unknown"}
    try:
        if is_zipfile(path):
            result["kind"] = "zip_unverified"
            base = read_package(path)
            manifest = json.loads(base["manifest.json"])
            code = manifest["code"]
            result.update(kind="cloudpivot_native_zip", code=code, version="8.6.51")
            blockers = base_checks(base)
            if not blockers:
                form = json.loads(base[f"meta/form/{code}.form.json"])["bizSheets"][0]
                attrs = json.loads(form["publishedAttributesJson"])
                types = {w["type"] for w in attrs.values()}
                view = json.loads(base[f"meta/view/{code}.view.json"])
                queries = view.get("bizQuery", [])
                has_name = any(col.get("propertyCode") == "name" for q in queries for col in q.get("queryColumns", []))
                if not {1, 200, 203} <= types or not has_name:
                    blockers.append({"kind": "base_missing_reusable_prototypes"})
            result.update(baseCandidate=not blockers, baseBlockers=blockers,
                          visibilityScope=visibility_scope(manifest))
            return result
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(doc, dict):
            return result
        discriminator = doc.get("source")
        if discriminator in KINDS:
            result["kind"] = KINDS[discriminator]
            return result
        layout = doc.get("formLayoutVersion")
        if isinstance(layout, dict) and isinstance(layout.get("pageLayouts"), list):
            result.update(kind="wef", name=layout.get("name"), formId=str(layout["formId"]) if layout.get("formId") is not None else None,
                          pcPages=sum(p.get("terminalType") == "PC" for p in layout["pageLayouts"]))
        return result
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, BadZipFile) as exc:
        result["issue"] = str(exc)
        if result["kind"] == "cloudpivot_native_zip":
            result["baseCandidate"] = False
        return result


def route(paths):
    items = [classify(p) for p in paths]
    sources = [p for p in items if p["kind"] in ("wef", "eteams_old_json", "eteams_new_json")]
    target = [p for p in items if p["kind"] == "cloudpivot_json"]
    native = [p for p in items if p["kind"] == "cloudpivot_native_zip"]
    bases = [p["path"] for p in native if p.get("baseCandidate")]
    # This is an intent hint, not a grant to import or use draft mode.
    if sources and target:
        action = "compare_source_and_target"
    elif any(p["kind"] == "eteams_new_json" for p in sources):
        action = "plan_new_api_migration" if bases else "inspect_new_api_find_clean_base"
    elif any(p["kind"] == "eteams_old_json" for p in sources):
        action = "plan_old_api_migration" if bases else "inspect_old_api_find_clean_base"
    elif sources:
        action = "plan_wef_migration" if bases else "inspect_wef_find_clean_base"
    elif target:
        action = "inspect_cloudpivot"
    elif native:
        action = "inspect_native_templates"
    else:
        action = "unrecognized_inputs"
    return {"items":items,"recommendedAction":action,"baseCandidates":bases,
            "selectedBase":bases[0] if len(bases)==1 else None,
            "nativeSamples":[p["path"] for p in native],
            "requiresExplicitDraftApproval":True,"runtimeImportVerified":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files",type=Path,nargs="+")
    args=parser.parse_args()
    print(json.dumps(route(args.files),ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
