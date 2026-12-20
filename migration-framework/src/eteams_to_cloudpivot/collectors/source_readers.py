"""Read-only source readers for the migration-framework Source IR normalizer.

Only reads: eteams-form-export catalog + normalized forms, and the desktop
泛微/eteams-workflow-export workflow files (read-only). No network, no writes.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

FRAMEWORK_ROOT = Path(__file__).resolve().parents[3]
WORKSPACE_ROOT = FRAMEWORK_ROOT.parent

CATALOG_REL = "eteams-form-export/catalog/form-catalog.json"
NORMALIZED_FORMS_REL = "eteams-form-export/normalized/forms"
FORM_DEPENDENCY_REL = "eteams-form-export/dependencies/form-dependency-graph.json"
WORKFLOW_MAPPING_REL = "eteams-form-export/workflow-mapping/form-workflow-mapping.json"
CONTROL_REGISTRY_REL = "eteams-form-export/normalized/control-type-registry.json"

DEFAULT_WORKFLOW_EXPORT = Path(r"C:/Users/imac/Desktop/泛微/eteams-workflow-export")


def workspace_root(workspace: str | Path | None = None) -> Path:
    return Path(workspace) if workspace else WORKSPACE_ROOT


def workflow_export_root(workflow_root: str | Path | None = None) -> Path:
    if workflow_root:
        return Path(workflow_root)
    env = os.environ.get("ETEAMS_WORKFLOW_EXPORT")
    if env:
        return Path(env)
    return DEFAULT_WORKFLOW_EXPORT


def load_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def load_catalog(workspace: str | Path | None = None) -> dict:
    return load_json(workspace_root(workspace) / CATALOG_REL)


def load_normalized_forms(workspace: str | Path | None = None) -> list[dict]:
    root = workspace_root(workspace) / NORMALIZED_FORMS_REL
    out: list[dict] = []
    for module in ("workflow", "biaoge"):
        folder = root / module
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json"), key=lambda p: p.name):
            doc = load_json(path)
            doc.setdefault("module", module)
            out.append(doc)
    return out


def load_workflow_export(workflow_root: str | Path | None = None) -> tuple[dict, list[dict]]:
    root = workflow_export_root(workflow_root)
    wl = load_json(root / "workflow-list.json")
    workflows: list[dict] = []
    for item in wl.get("workflows", []):
        wid = item["workflowId"]
        workflows.append(load_json(root / "workflows" / (wid + ".json")))
    return wl, workflows


def load_form_dependency_graph(workspace: str | Path | None = None) -> dict:
    return load_json(workspace_root(workspace) / FORM_DEPENDENCY_REL)


def load_workflow_mapping(workspace: str | Path | None = None) -> dict:
    return load_json(workspace_root(workspace) / WORKFLOW_MAPPING_REL)


def load_control_registry(workspace: str | Path | None = None) -> dict:
    return load_json(workspace_root(workspace) / CONTROL_REGISTRY_REL)


def evidence_exists(path: str, workspace: str | Path | None = None) -> bool:
    p = Path(path)
    if p.is_absolute():
        return p.exists()
    return (workspace_root(workspace) / path).exists()
