"""CloudPivot application permission IR (v3.0.0-alpha).

Canonical, secret-free representation of the *target* application permission
configuration.  It is deliberately independent from the transport/executor so
that it can be diffed, hashed and tested offline.
"""
from __future__ import annotations

import copy
import hashlib
import json
from typing import Any, Iterable

IR_SCHEMA_VERSION = "3.0.0"

# From admin chunk 99847.68511906.js dataRangeList (dataPermissionType codes).
DATA_SCOPE_BY_CODE = {
    1: "ALL",
    2: "DEPT",
    3: "SELF",
    4: "CUSTOM",
    5: "ROLE_MANAGED",
    6: "NONE",
}
DATA_SCOPE_CODE = {v: k for k, v in DATA_SCOPE_BY_CODE.items()}
DATA_SCOPE_ZH = {
    "ALL": "全部可见",
    "DEPT": "本部门",
    "SELF": "仅自己",
    "CUSTOM": "自定义",
    "ROLE_MANAGED": "按角色管理范围",
    "NONE": "均不可见",
}

VIEW_BUTTON_CODES = [
    "ADD", "DELETE", "IMPORT", "IMPORT_ATTACHMENT", "EXPORT",
    "EXPORT_ATTACHMENT", "BATCH_UPDATE", "BATCH_PRINT", "QR_CODE", "EDITOWNER",
]
FORM_BUTTON_CODES = ["EDIT", "TEMPORARY", "SUBMIT", "COPY", "EDITOWNER", "PRINT"]
SUBTABLE_BUTTON_CODES = ["ADD", "IMPORT", "EXPORT", "DELETE", "BATCH_UPDATE"]
BUSINESS_INVOKE_CODES = ["EDIT", "DELETE", "EDITOWNER"]


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_of(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def _as_json(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return default
    return value


def _parse_containers(detail: dict, key: str) -> list[dict]:
    """Frontend detail responses have typed lists; get_group responses have a
    permissionAttributeModel copy.  Prefer the typed list."""
    v = detail.get(key)
    if isinstance(v, list):
        return v
    pam = detail.get("permissionAttributeModel") or {}
    v = pam.get(key)
    if isinstance(v, list):
        return v
    attr = _as_json(detail.get("attribute"), {})
    v = attr.get(key) if isinstance(attr, dict) else None
    return v if isinstance(v, list) else []


def _enabled_map(containers: Iterable[dict], key: str = "customBtns") -> dict[str, bool]:
    out: dict[str, bool] = {}
    for c in containers or []:
        for b in c.get(key) or []:
            code = b.get("code")
            if code:
                out[str(code)] = bool(b.get("enabled"))
    return out


def button_maps(detail: dict) -> dict:
    """Return {view:{code:bool},form:{code:bool},subtable:{subSchema:{code:bool}}}."""
    view = _enabled_map(_parse_containers(detail, "customButtonViewPerm"))
    form_containers = _parse_containers(detail, "customButtonFormPerm")
    form = _enabled_map(form_containers)
    sub: dict[str, dict[str, bool]] = {}
    for c in form_containers:
        for ct in c.get("childTableBtns") or []:
            code = ct.get("containerCode")
            if code:
                sub[str(code)] = _enabled_map([ct])
    return {"view": view, "form": form, "subtable": sub}


def field_key(schema_code: str, property_code: str) -> str:
    return schema_code + "|" + property_code


def fields_map(detail: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in detail.get("propertityPermissionGroups") or []:
        out[field_key(p.get("schemaCode", ""), p.get("propertyCode", ""))] = {
            "schemaCode": p.get("schemaCode"),
            "propertyCode": p.get("propertyCode"),
            "name": p.get("name"),
            "propertyType": p.get("propertyType"),
            "visible": bool(p.get("visible")),
            "writeAble": bool(p.get("writeAble")),
            "required": bool(p.get("required")),
            "bizPermType": p.get("bizPermType"),
        }
    return out


def business_invoke_map(detail: dict) -> dict[str, bool]:
    out: dict[str, bool] = {}
    for b in detail.get("businessInvokePermissionList") or []:
        if b.get("code"):
            out[str(b["code"])] = bool(b.get("checked"))
    return out


def model_ir_from_detail(detail: dict) -> dict:
    """Canonical per-model permission fragment from a get-function-permission-
    detail response (or a merged group node that carries typed arrays)."""
    vc = detail.get("visibleConfig") or {}
    return {
        "schemaCode": detail.get("schemaCode"),
        "schemaName": detail.get("schemaName"),
        "functionPermissionId": detail.get("id"),
        "menu": {"web": bool(vc.get("pcAble")), "mobile": bool(vc.get("mobileAble"))},
        "dataScope": DATA_SCOPE_BY_CODE.get(detail.get("dataPermissionType"), "UNKNOWN:%r" % detail.get("dataPermissionType")),
        "dataPermissionType": detail.get("dataPermissionType"),
        "conditions": copy.deepcopy(detail.get("conditions") or []),
        "permissionInheritances": copy.deepcopy(detail.get("permissionInheritances") or []),
        "buttons": button_maps(detail),
        "fields": fields_map(detail),
        "businessInvoke": business_invoke_map(detail),
    }


def ir_from_group(group: dict, details: dict[str, dict] | None = None) -> dict:
    """Build a canonical PermissionIR for one group.

    details: optional {schemaCode: get-function-permission-detail data}.  When
    absent, typed arrays are read from permissionAttributeModel/attribute of
    the group node (fields will then typically be empty because get_group does
    not hydrate field permissions).
    """
    details = details or {}
    nodes = [n for n in (group.get("dataPermissionGroups") or []) if n.get("nodeType") == "BizModel"]
    models: dict[str, dict] = {}
    for n in nodes:
        sc = n.get("schemaCode")
        d = details.get(sc)
        if d is None:
            # group node: has attribute + permissionAttributeModel; visibleConfig and dataPermissionType directly
            vc = n.get("visibleConfig") or {}
            models[sc] = {
                "schemaCode": sc, "schemaName": n.get("schemaName"),
                "functionPermissionId": n.get("id"),
                "menu": {"web": bool(vc.get("pcAble")), "mobile": bool(vc.get("mobileAble"))},
                "dataScope": DATA_SCOPE_BY_CODE.get(n.get("dataPermissionType"), "UNKNOWN"),
                "dataPermissionType": n.get("dataPermissionType"),
                "conditions": copy.deepcopy(n.get("conditions") or []),
                "permissionInheritances": copy.deepcopy(n.get("permissionInheritances") or []),
                "buttons": button_maps(n),
                "fields": fields_map(n),
                "businessInvoke": business_invoke_map(n),
            }
        else:
            m = model_ir_from_detail(d)
            m["schemaName"] = n.get("schemaName") or m.get("schemaName")
            models[sc] = m
    return {
        "schemaVersion": IR_SCHEMA_VERSION,
        "appCode": group.get("appCode"),
        "groupId": group.get("id"),
        "groupCode": group.get("code"),
        "groupName": group.get("name"),
        "enabled": bool(group.get("enabled")),
        "members": {
            "departments": _as_json(group.get("departments"), []),
            "roles": _as_json(group.get("roles"), []),
            "externalUser": bool(group.get("externalUser")),
            "internalUser": bool(group.get("internalUser")),
            "authorType": group.get("authorType"),
            "unitType": group.get("unitType"),
        },
        "models": models,
    }


def catalog_from_bizproperties(props: list[dict]) -> dict:
    """Catalog of business fields/subtables from /app/bizproperty/list."""
    fields: list[dict] = []
    subtables: dict[str, dict] = {}
    for p in props or []:
        if p.get("defaultProperty"):
            continue
        fields.append({
            "schemaCode": p.get("schemaCode"), "propertyCode": p.get("code"),
            "name": p.get("name"), "propertyType": p.get("propertyType"),
            "defaultProperty": bool(p.get("defaultProperty")),
        })
        if p.get("propertyType") == 8:
            sub = p.get("subSchema") or {}
            subschema = None
            sprops = sub.get("properties") or []
            if sprops:
                subschema = sprops[0].get("schemaCode")
            if subschema:
                subtables[subschema] = {"containerName": p.get("name"), "propertyCode": p.get("code")}
                for sp in sprops:
                    if sp.get("defaultProperty"):
                        continue
                    fields.append({
                        "schemaCode": subschema, "propertyCode": sp.get("code"),
                        "name": sp.get("name"), "propertyType": sp.get("propertyType"),
                        "defaultProperty": False,
                    })
    return {"fields": fields, "subtables": subtables}


def expected_full_model(catalog_model: dict) -> dict:
    """The FULL functional-test permission target for one model."""
    fields = {
        field_key(f["schemaCode"], f["propertyCode"]): {
            "schemaCode": f["schemaCode"], "propertyCode": f["propertyCode"],
            "visible": True, "writeAble": True,
        }
        for f in catalog_model.get("fields", [])
    }
    return {
        "menu": {"web": True, "mobile": True},
        "dataScope": "ALL",
        "buttons": {
            "view": {c: True for c in VIEW_BUTTON_CODES},
            "form": {c: True for c in FORM_BUTTON_CODES},
            "subtable": {sc: {c: True for c in SUBTABLE_BUTTON_CODES}
                         for sc in (catalog_model.get("subtables") or {})},
        },
        "fields": fields,
        "businessInvoke": {c: True for c in BUSINESS_INVOKE_CODES},
    }


def expected_full_ir(app_code: str, group_code: str, catalog: dict[str, dict]) -> dict:
    return {
        "schemaVersion": IR_SCHEMA_VERSION,
        "appCode": app_code,
        "groupCode": group_code,
        "enabled": True,
        "models": {sc: expected_full_model(cat) for sc, cat in catalog.items()},
    }
