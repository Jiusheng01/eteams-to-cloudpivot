"""Read the unified e-teams export as input to the existing form converter."""

import json
from pathlib import Path
import re


CAPTURE_SCHEMA = "eteams-app-capture/1"
APPLICATION_SCOPE = "current-form-direct-workflows-and-their-bound-forms"
FORM_SOURCES = {"eteams-new-form": 6, "eteams-old-form": 4}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def form_key(record):
    module, form_id = record["module"], record["formId"]
    if module not in ("workflow", "biaoge") or not isinstance(form_id, str) or not re.fullmatch(r"[0-9]+", form_id):
        raise ValueError(f"无效的泛微表单标识 {module}/{form_id}")
    return f"{module}/{form_id}"


def checked_bundle(bundle, key):
    source = bundle.get("source")
    if (form_key(bundle) != key or source not in FORM_SOURCES
            or bundle.get("exportSchemaVersion") != FORM_SOURCES[source]):
        raise ValueError(f"表单 {key} 与导出清单或配置版本不一致")
    return bundle


def insert_unique(records, key, value):
    if key in records:
        raise ValueError(f"统一导出中重复出现表单 {key}")
    records[key] = value


def read_application_input(source, document):
    """Return form bundles and intake metadata, or None for an ordinary source."""
    if not isinstance(document, dict):
        return None
    schema = document.get("schema")
    bundles = {}
    if isinstance(schema, str) and schema.startswith("eteams-app-capture/"):
        if schema != CAPTURE_SCHEMA:
            raise ValueError(f"不支持的统一采集版本 {schema}")
        expected = {}
        for form in document["expectedForms"]:
            insert_unique(expected, form_key(form), form)
        root_key = form_key(document["root"])
        if root_key not in expected:
            raise ValueError("统一采集缺少入口表单")
        for form in document["forms"]:
            bundle = form["bundle"]
            key = form_key(bundle)
            if key not in expected:
                raise ValueError(f"表单 {key} 超出统一采集清单")
            insert_unique(bundles, key, checked_bundle(bundle, key))
        missing = sorted(expected.keys() - bundles.keys())
        workflow_count = document["discovery"]["selected"]
        status = "partial" if document["issues"] or missing or any(b.get("issues") for b in bundles.values()) else "complete"
        kind = "capture"
    elif document.get("scope") == APPLICATION_SCOPE and "applications" in document:
        if document.get("schemaVersion") != 1:
            raise ValueError("不支持的应用清单版本")
        root = source.parent.resolve()
        seen = {}
        workflow_ids = set()
        missing = []
        for app in document["applications"]:
            members = {}
            for form in app["forms"]:
                key = form_key(form)
                insert_unique(members, key, form)
                detail = form.get("detailFile")
                if key in seen:
                    if seen[key] != detail:
                        raise ValueError(f"表单 {key} 对应多个导出文件")
                    continue
                seen[key] = detail
                if detail is None and form.get("status") == "missing":
                    missing.append(key)
                    continue
                path = Path("forms") / (key + ".json")
                if detail != path.as_posix():
                    raise ValueError(f"表单 {key} 的导出路径与清单结构不一致")
                resolved = (root / path).resolve()
                if not resolved.is_relative_to(root):
                    raise ValueError(f"表单 {key} 的导出路径超出应用包")
                bundles[key] = checked_bundle(read_json(resolved), key)
            if form_key(app["rootForm"]) not in members:
                raise ValueError("应用清单缺少入口表单")
            workflow_ids.update(flow["workflowId"] for flow in app["workflows"])
        workflow_count = len(workflow_ids)
        status = document["status"]
        kind = "manifest"
    else:
        return None
    return bundles, {
        "path": str(source.resolve()), "kind": kind, "status": status,
        "formCount": len(bundles), "missingFormKeys": sorted(missing),
        "workflowCountForReview": workflow_count,
    }
