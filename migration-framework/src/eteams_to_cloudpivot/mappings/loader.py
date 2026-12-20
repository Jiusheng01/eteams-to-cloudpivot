"""Machine-readable mapping library loader.

Usage:
    from eteams_to_cloudpivot.mappings import load_mapping, available_mappings
    mapping = load_mapping("control-mapping")
    mapping = load_mapping("control-mapping.json")

The JSON files live in <migration-framework>/mappings/. load_mapping returns a
fresh dict (callers cannot mutate the cached source). Names are restricted to
the mapping directory (no path traversal). The loader performs lightweight
structural validation so a broken mapping file fails loudly.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MAPPINGS_DIR = Path(__file__).resolve().parents[3] / "mappings"

REQUIRED_ITEM_FIELDS = (
    "mappingId", "sourceType", "sourceProperty", "targetType", "targetProperty",
    "transformation", "prerequisites", "dependencies", "limitations",
    "confidence", "verificationStatus", "evidence", "testCases",
    "testedPlatformVersion", "classification",
)
ALLOWED_CLASSIFICATIONS = {
    "direct", "transformed", "composite", "needs_dependency",
    "needs_manual_review", "unsupported", "unknown",
}
ALLOWED_VERIFICATION = {
    "static_verified", "sample_verified", "save_verified", "export_verified",
    "import_verified", "runtime_verified", "needs_dependency", "not_verified",
}


def available_mappings() -> list[str]:
    """Return sorted mapping file names (without .json) found in mappings/."""
    if not MAPPINGS_DIR.is_dir():
        return []
    return sorted(p.stem for p in MAPPINGS_DIR.glob("*.json") if p.is_file())


def mapping_path(name: str) -> Path:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("mapping name must be a non-empty string")
    base = name.strip().replace("\\", "/").split("/")[-1]
    if base.endswith(".json"):
        base = base[:-5]
    if not base or base.startswith(".") or base in {".."}:
        raise ValueError("invalid mapping name: %r" % (name,))
    path = MAPPINGS_DIR / (base + ".json")
    if not path.is_file():
        raise KeyError("unknown mapping %r; available: %s" % (name, ", ".join(available_mappings())))
    return path


def _iter_entries(obj: Any):
    """Yield (location, entry) for every mapping entry in a file."""
    if isinstance(obj, dict):
        for key in ("items", "mappings", "entries"):
            seq = obj.get(key)
            if isinstance(seq, list):
                for i, entry in enumerate(seq):
                    yield "%s[%d]" % (key, i), entry
        for key in ("functionMappings", "operatorMappings", "fieldMappings", "instances", "prototypeEntries"):
            seq = obj.get(key)
            if isinstance(seq, list):
                for i, entry in enumerate(seq):
                    yield "%s[%d]" % (key, i), entry


def validate_mapping(mapping: dict, source: str = "<mapping>") -> list[str]:
    """Return a list of structural problems (empty list means structurally valid)."""
    problems: list[str] = []
    if not isinstance(mapping, dict):
        return [source + ": top level must be an object"]
    seen: set[str] = set()
    count = 0
    for location, entry in _iter_entries(mapping):
        if not isinstance(entry, dict):
            problems.append(source + ":" + location + ": entry must be an object")
            continue
        count += 1
        for field in REQUIRED_ITEM_FIELDS:
            if field not in entry:
                problems.append(source + ":" + location + ": missing " + field)
        mid = entry.get("mappingId")
        if mid in seen:
            problems.append(source + ":" + location + ": duplicate mappingId " + str(mid))
        seen.add(mid)
        if entry.get("classification") not in ALLOWED_CLASSIFICATIONS:
            problems.append(source + ":" + location + ": bad classification " + repr(entry.get("classification")))
        if entry.get("verificationStatus") not in ALLOWED_VERIFICATION:
            problems.append(source + ":" + location + ": bad verificationStatus " + repr(entry.get("verificationStatus")))
        ev = entry.get("evidence")
        if not isinstance(ev, list) or not ev:
            problems.append(source + ":" + location + ": evidence must be a non-empty list")
        if not isinstance(entry.get("testCases"), list):
            problems.append(source + ":" + location + ": testCases must be a list")
        if not isinstance(entry.get("limitations"), list):
            problems.append(source + ":" + location + ": limitations must be a list")
        if not isinstance(entry.get("prerequisites"), list):
            problems.append(source + ":" + location + ": prerequisites must be a list")
        if not isinstance(entry.get("dependencies"), list):
            problems.append(source + ":" + location + ": dependencies must be a list")
    if count == 0:
        problems.append(source + ": no mapping entries found")
    return problems


def load_mapping(name: str, validate: bool = True) -> dict:
    """Load and return one mapping JSON document by file stem or file name.

    Raises KeyError for an unknown mapping name, ValueError for invalid names or
    structural problems. A new object is returned on every call.
    """
    path = mapping_path(name)
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if validate:
        problems = validate_mapping(data, path.name)
        if problems:
            raise ValueError("invalid mapping " + path.name + ": " + "; ".join(problems[:10]))
    return data
