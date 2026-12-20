"""Workflow draft normalization helpers for cross-application template residue.

The workflow converter used a proven lab workflow template as a shape scaffold.  That
template is safe only if every copied field is rebound to the target model.  One
known residue is ``buttonPermission.containerCode`` pointing at the scaffold model
(``lab_wf0_model``).  This module removes such foreign container references by
rebinding them to the target model code, recursively, and records every change.

It is a pure in-memory transformation, no network or filesystem access.
"""
from __future__ import annotations
import copy
from typing import Any, Mapping


def _walk_replace(obj: Any, *, target_code: str, source_codes: set[str] | None, path: str, changes: list[dict[str, Any]]):
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if k == "containerCode" and isinstance(v, str) and v.strip():
                # Rebind non-empty container references that are not the target code.
                if v != target_code and (source_codes is None or v in source_codes):
                    obj[k] = target_code
                    changes.append({"path": path + "/containerCode", "old": v, "new": target_code,
                                    "rule": "rebind_workflow_button_container_to_target_model"})
            else:
                _walk_replace(v, target_code=target_code, source_codes=source_codes, path=path + "/" + str(k), changes=changes)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _walk_replace(v, target_code=target_code, source_codes=source_codes, path=path + f"[{i}]", changes=changes)


def repair_workflow_container_references(draft: Mapping[str, Any], *,
                                          target_model_code: str,
                                          scaffold_container_codes: set[str] | None = None) -> dict[str, Any]:
    """Return a deep-copied draft with foreign buttonPermission.containerCode rebound.

    ``scaffold_container_codes`` defaults to any non-target non-empty code found in
    the draft's button containers; callers can pass the known scaffold code to
    restrict rewrites.  Nothing else is changed and no new keys are introduced.
    """
    if not target_model_code:
        raise ValueError("target_model_code required")
    out = copy.deepcopy(dict(draft))
    changes: list[dict[str, Any]] = []
    _walk_replace(out, target_code=target_model_code, source_codes=scaffold_container_codes,
                  path="", changes=changes)
    return {"draft": out, "changes": changes, "unchanged": not changes,
            "targetModelCode": target_model_code}


def changed_top_level_keys(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    """Return top-level keys whose values differ (deep equality via ==)."""
    keys = set(before) | set(after)
    return sorted(k for k in keys if before.get(k) != after.get(k))
