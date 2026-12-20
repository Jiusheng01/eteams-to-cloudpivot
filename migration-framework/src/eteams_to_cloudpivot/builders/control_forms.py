"""Deterministic builders for CloudPivot data-model fields and form controls.

The contract is derived from the versioned control registry / defaults captured
for 8.6.51.  Builders never invent a control type: callers must select an
explicit registered ``controlType``.  They only produce request bodies; all
live execution still goes through the hash-bound, guarded PlanExecutor.
"""
from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONTRACTS = ROOT / "config" / "control-contracts-8.6.51.json"
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{1,63}$")


class ControlContractError(ValueError):
    pass


@dataclass(frozen=True)
class ControlContract:
    control_type: int
    control_key: str
    control_name: str
    property_type: int | None
    requires_biz_property: bool
    category: str
    defaults: dict[str, Any]
    schema_properties: dict[str, Any]


class ControlContractRegistry:
    def __init__(self, contracts: Mapping[int, ControlContract], version: str = "8.6.51"):
        self._contracts = dict(contracts)
        self.version = version

    @classmethod
    def load(cls, path: str | Path | None = None) -> "ControlContractRegistry":
        p = Path(path or DEFAULT_CONTRACTS)
        raw = json.loads(p.read_text(encoding="utf-8"))
        out: dict[int, ControlContract] = {}
        for item in raw["controls"]:
            c = ControlContract(
                control_type=int(item["controlType"]),
                control_key=str(item["controlKey"]),
                control_name=str(item["controlName"]),
                property_type=item.get("propertyType"),
                requires_biz_property=bool(item.get("requiresBizProperty")),
                category=str(item.get("controlCategory", "")),
                defaults=copy.deepcopy(item.get("defaults") or {}),
                schema_properties=copy.deepcopy(item.get("schemaProperties") or {}),
            )
            out[c.control_type] = c
        return cls(out, raw.get("platformVersion", "8.6.51"))

    def get(self, control_type: int) -> ControlContract:
        try:
            return self._contracts[int(control_type)]
        except KeyError as exc:
            raise ControlContractError(f"unregistered controlType: {control_type}") from exc

    def __contains__(self, control_type: int) -> bool:
        return int(control_type) in self._contracts

    def types(self) -> list[int]:
        return sorted(self._contracts)


def _key(value: str, what: str) -> str:
    if not isinstance(value, str) or not KEY_RE.fullmatch(value):
        raise ControlContractError(f"invalid {what}: {value!r}")
    return value


def _stringify_nested_i18n(value: Any) -> Any:
    """Defaults store name_i18n as JSON text; keep that wire representation."""
    if isinstance(value, Mapping):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return value


def _with_title(defaults: Mapping[str, Any], title: str, overrides: Mapping[str, Any] | None) -> dict[str, Any]:
    d = copy.deepcopy(dict(defaults))
    opts = copy.deepcopy(d.get("options") or {})
    opts["name"] = title
    opts["name_i18n"] = json.dumps({"zh": title}, ensure_ascii=False, separators=(",", ":"))
    if overrides:
        for k, v in overrides.items():
            opts[k] = copy.deepcopy(v)
    d["options"] = opts
    if "title" in d:
        d["title"] = title
    return d


def build_field_create_body(
    registry: ControlContractRegistry,
    control_type: int,
    *,
    schema_code: str,
    code: str,
    name: str,
    options_overrides: Mapping[str, Any] | None = None,
    property_length: int | None = None,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a ``bizproperty/create`` body for a data-item-backed control.

    The control type comes from the caller; unknown types fail closed.  Form
    defaults are cloned (never shared) and only explicitly requested option
    overrides are applied.
    """
    _key(schema_code, "schemaCode")
    _key(code, "field code")
    c = registry.get(control_type)
    if not c.requires_biz_property or c.property_type is None:
        raise ControlContractError(
            f"controlType {control_type} is not a data-item-backed field; use build_form_control"
        )
    opts_doc = _with_title(c.defaults, name, options_overrides)
    opts = opts_doc["options"]
    length = property_length
    if length is None:
        candidate = opts.get("maxLength")
        length = candidate if isinstance(candidate, int) and candidate >= 0 else 0
    body: dict[str, Any] = {
        "schemaCode": schema_code,
        "code": code,
        "name": name,
        "name_i18n": json.dumps({"zh": name}, ensure_ascii=False, separators=(",", ":")),
        "propertyType": c.property_type,
        "propertyLength": length,
        # The proven bizproperty/create requests carry an empty top-level
        # defaultValue; the control default is serialized inside options.
        "defaultValue": "",
        "propertyIndex": False,
        "propertyEmpty": False,
        "relativeCode": "",
        "virtualField": False,
        "options": json.dumps(opts, ensure_ascii=False, separators=(",", ":")),
    }
    # Relation-backed controls require explicit target metadata and are never
    # guessed here.  Callers may supply only validated, explicit extra keys.
    if extra:
        for k, v in extra.items():
            if k in {"appCode", "schemaCode", "code", "propertyType"}:
                raise ControlContractError(f"extra must not override identity field {k}")
            body[k] = copy.deepcopy(v)
    return body


def build_form_control(
    registry: ControlContractRegistry,
    control_type: int,
    *,
    key: str,
    name: str,
    options_overrides: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build one ``draftAttributesJson`` control entry."""
    _key(key, "control key")
    c = registry.get(control_type)
    d = _with_title(c.defaults, name, options_overrides)
    return {"key": key, "type": c.control_type, "options": d["options"], "historyOpt": {}}


def build_form_draft(
    registry: ControlContractRegistry,
    *,
    controls: Iterable[Mapping[str, Any]],
    layout: list[list[str]] | None = None,
    existing: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build overrides for a hydrated ``bizsheet/update`` request.

    ``existing`` may be the GET ``data`` object; only the four draft JSON
    strings are returned as overrides, so the executor can use the proven
    ``get_data_plus_overrides`` hydration mode and preserve all other fields.
    """
    attrs: dict[str, Any] = {}
    keys: list[str] = []
    for c in controls:
        entry = copy.deepcopy(dict(c))
        k = entry.get("key")
        _key(k, "control key")
        if k in attrs:
            raise ControlContractError(f"duplicate form control key: {k}")
        # Verify the control type still exists in the versioned registry.
        registry.get(int(entry.get("type")))
        attrs[k] = entry
        keys.append(k)
    view = layout if layout is not None else [[k] for k in keys]
    flat = [x for row in view for x in row]
    if sorted(flat) != sorted(keys) or len(flat) != len(keys):
        raise ControlContractError("layout must reference every control key exactly once")
    old_actions = (existing or {}).get("draftActionsJson") or "[]"
    old_html = (existing or {}).get("draftHtmlJson") or "[]"
    return {
        "draftAttributesJson": json.dumps(attrs, ensure_ascii=False, separators=(",", ":")),
        "draftViewJson": json.dumps(view, ensure_ascii=False, separators=(",", ":")),
        "draftActionsJson": old_actions,
        "draftHtmlJson": old_html,
    }


def set_option(options: Mapping[str, Any], path: str, value: Any) -> dict[str, Any]:
    """Return a copy with one dotted option path set (no eval)."""
    out = copy.deepcopy(dict(options))
    parts = path.split(".")
    cur = out
    for p in parts[:-1]:
        nxt = cur.get(p)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[p] = nxt
        cur = nxt
    cur[parts[-1]] = copy.deepcopy(value)
    return out
