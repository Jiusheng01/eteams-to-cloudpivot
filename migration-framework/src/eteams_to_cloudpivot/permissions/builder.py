"""Permission config builder: canonical target -> CloudPivot save DTOs.

The field names mirror the exact DTO produced by the Vue frontend in
saveDataPermissionGroup (chunk 72111) so that API parity is testable.
"""
from __future__ import annotations

import copy

from .ir import (
    BUSINESS_INVOKE_CODES, FORM_BUTTON_CODES, SUBTABLE_BUTTON_CODES,
    VIEW_BUTTON_CODES, field_key,
)


def _btn(code: str, enabled: bool = True) -> dict:
    return {"code": code, "name": code, "enabled": bool(enabled), "type": None,
            "customButton": False, "showPermCode": None}


def build_function_dto(detail: dict) -> dict:
    """Frontend saveDataPermissionGroup mapping (exact field subset)."""
    cond = []
    for row in detail.get("conditions") or []:
        cond.append([{**x, "schemaCode": detail["schemaCode"]} for x in (row or [])])
    return {
        "functionCode": detail.get("functionCode") or detail["schemaCode"],
        "businessInvokePermissionList": copy.deepcopy(detail.get("businessInvokePermissionList") or []),
        "customButtonFormPerm": copy.deepcopy(detail.get("customButtonFormPerm") or []),
        "customButtonViewPerm": copy.deepcopy(detail.get("customButtonViewPerm") or []),
        "dataPermissionType": detail.get("dataPermissionType"),
        "permissionGroupId": detail.get("permissionGroupId"),
        "schemaCode": detail["schemaCode"],
        "propertityPermissionGroups": copy.deepcopy(detail.get("propertityPermissionGroups") or []),
        "permissionInheritances": copy.deepcopy(detail.get("permissionInheritances") or []),
        "visibleConfig": copy.deepcopy(detail.get("visibleConfig")),
        "schemaName": detail.get("schemaName"),
        "conditions": cond,
    }


def _enable_all_buttons(dto: dict, kind: str, codes: list[str]) -> None:
    keys = "customButtonViewPerm" if kind == "view" else "customButtonFormPerm"
    containers = dto.get(keys) or []
    if not containers:
        containers = [{"containerCode": dto["schemaCode"], "containerName": dto.get("schemaName") or dto["schemaCode"],
                       "customBtns": [], "childTableBtns": None, "businessRuleCode": []}]
        dto[keys] = containers
    for c in containers:
        btns = c.setdefault("customBtns", [])
        by = {b.get("code"): b for b in btns}
        for code in codes:
            if code in by:
                by[code]["enabled"] = True
            else:
                btns.append(_btn(code, True))


def _enable_subtable_buttons(dto: dict, subschema: str, container_name: str) -> None:
    forms = dto.get("customButtonFormPerm") or []
    if not forms:
        forms = [{"containerCode": dto["schemaCode"], "containerName": dto.get("schemaName") or dto["schemaCode"],
                  "customBtns": [], "childTableBtns": None, "businessRuleCode": []}]
        dto["customButtonFormPerm"] = forms
    c = forms[0]
    cts = c.get("childTableBtns")
    if not isinstance(cts, list):
        cts = []
        c["childTableBtns"] = cts
    target = None
    for ct in cts:
        if ct.get("containerCode") == subschema:
            target = ct
            break
    if target is None:
        target = {"containerCode": subschema, "containerName": container_name,
                  "customBtns": [], "childTableBtns": None, "businessRuleCode": []}
        cts.append(target)
    target["containerName"] = target.get("containerName") or container_name
    btns = target.setdefault("customBtns", [])
    by = {b.get("code"): b for b in btns}
    for code in SUBTABLE_BUTTON_CODES:
        if code in by:
            by[code]["enabled"] = True
        else:
            btns.append(_btn(code, True))


def _ensure_fields(dto: dict, catalog_model: dict) -> None:
    """Make the field-permission list cover every business field, all allowed."""
    have = {field_key(p.get("schemaCode", ""), p.get("propertyCode", "")): p
            for p in dto.get("propertityPermissionGroups") or []}
    for f in catalog_model.get("fields", []):
        k = field_key(f["schemaCode"], f["propertyCode"])
        p = have.get(k)
        if p is None:
            p = {
                "bizPermType": 4,
                "name": f.get("name"),
                "propertyCode": f.get("propertyCode"),
                "propertyType": f.get("propertyType"),
                "schemaCode": f.get("schemaCode"),
                "writeAble": True,
                "visible": True,
                "decryptAble": False,
            }
            dto.setdefault("propertityPermissionGroups", []).append(p)
            have[k] = p
        else:
            p["visible"] = True
            p["writeAble"] = True


def apply_full_target(detail: dict, catalog_model: dict) -> dict:
    """Apply the FULL functional-test target to a fresh detail response and
    return the resulting update_function DTO (never mutate the input)."""
    dto = build_function_dto(detail)
    dto["visibleConfig"] = {"pcAble": True, "mobileAble": True}
    dto["dataPermissionType"] = 1  # ALL
    dto["conditions"] = []
    dto["permissionInheritances"] = []
    _enable_all_buttons(dto, "view", VIEW_BUTTON_CODES)
    _enable_all_buttons(dto, "form", FORM_BUTTON_CODES)
    for sub, meta in (catalog_model.get("subtables") or {}).items():
        _enable_subtable_buttons(dto, sub, meta.get("containerName") or sub)
    _ensure_fields(dto, catalog_model)
    # business invoke (EDIT/DELETE/EDITOWNER): checked=true, data scope ALL
    biz = dto.get("businessInvokePermissionList") or []
    by = {b.get("code"): b for b in biz}
    for code in BUSINESS_INVOKE_CODES:
        if code in by:
            by[code]["checked"] = True
            by[code]["dataPermissionType"] = 1
        else:
            biz.append({"code": code, "name": code, "businessType": None, "businessRuleCode": None,
                        "checked": True, "dataRange": [], "dataPermissionType": 1,
                        "dataPermissionTypes": None, "combinedRange": None, "permissionName": None})
    dto["businessInvokePermissionList"] = biz
    return dto


def build_group_shell_payload(group_detail: dict, function_permissions: list[dict], enabled: bool | None = None) -> dict:
    """Payload for updatePermissionGroupAndFunction (group-level Save button).

    Frontend does: {...permissionGroupDetail, dataPermissionGroups: undefined,
    functionPermissions: [...], enabled: t}
    """
    p = copy.deepcopy(group_detail)
    p.pop("dataPermissionGroups", None)
    p["functionPermissions"] = copy.deepcopy(function_permissions)
    p["enabled"] = bool(group_detail.get("enabled")) if enabled is None else bool(enabled)
    return p


def build_status_payload(group_ids: list[str], enabled: bool) -> list[dict]:
    """Payload for updatePermissionGroupStatus (changePermissionStatus(t))."""
    return [{"id": gid, "enabled": bool(enabled)} for gid in group_ids]
