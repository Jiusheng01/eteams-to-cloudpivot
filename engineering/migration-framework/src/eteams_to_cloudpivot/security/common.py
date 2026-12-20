"""Shared, security-neutral helpers for the migration security gate.

This module deliberately has no network or filesystem side effects at import
time.  The helpers here are used by every guard so that canonicalisation,
fingerprinting and identifier validation are identical everywhere.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping

# Authoritative deployment constants.  A policy may be loaded from JSON, but
# it is validated against these values where a write is concerned.
TARGET_ORIGIN = "https://cloudpivot.example.invalid"
TARGET_HOST = "cloudpivot.example.invalid"
LAB_APP_CODE = "cplab_exp_01"
LAB_NAMESPACE = "lab0"

# CloudPivot identifiers are opaque, but they are always single path-safe
# tokens.  We intentionally reject whitespace, path separators, NUL and
# percent-escaped values: none is needed by a legitimate app/schema code.
_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


def is_safe_identifier(value: Any) -> bool:
    """Return True only for a non-empty, path-safe platform identifier."""
    return isinstance(value, str) and bool(_IDENTIFIER_RE.fullmatch(value))


def require_identifier(value: Any, field: str = "identifier") -> str:
    """Return value when it is a safe identifier, otherwise raise ValueError."""
    if not is_safe_identifier(value):
        raise ValueError("%s must be a path-safe identifier" % field)
    return value


def normalise_key(key: Any) -> str:
    """Normalise a field/header name for case/underscore-insensitive matching.

    Punctuation commonly found in form/header keys is removed; Unicode letters
    (including Chinese sensitive-key names) are retained.
    """
    text = str(key).strip().lower()
    return re.sub(r"[\s_\-./:]+", "", text)


def _jsonable(value: Any) -> Any:
    """Best-effort deterministic JSON representation for hashing.

    Unknown objects are represented by their redacted-by-convention type name
    only (never by repr, which could leak a secret in a fingerprint input is
    still only hashed, but avoiding repr is a useful hygiene boundary).
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
            raise ValueError("non-finite float is not canonical JSON")
        return value
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted((_jsonable(v) for v in value), key=lambda x: canonical_json(x))
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"__bytes_sha256__": hashlib.sha256(bytes(value)).hexdigest()}
    iso_method = getattr(value, "isoformat", None)
    if callable(iso_method):
        try:
            return iso_method()
        except Exception:
            pass
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return _jsonable(to_dict())
    return {"__unserializable__": type(value).__name__}


def canonical_json(value: Any) -> str:
    """Return a deterministic UTF-8 JSON string for *value*.

    Dictionary keys are sorted and separators are compact.  The function is
    suitable for hashing evidence but is never an authorisation primitive.
    """
    return json.dumps(_jsonable(value), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def sha256_hex(data: str | bytes) -> str:
    """Return a lowercase hexadecimal SHA-256 digest."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def stable_fingerprint(value: Any) -> str:
    """Return a 64-character SHA-256 fingerprint of a JSON-like value."""
    return sha256_hex(canonical_json(value))


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp ending in Z (second precision)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def dedupe(values: Iterable[str]) -> tuple[str, ...]:
    """Return unique strings in first-seen order."""
    seen: set[str] = set()
    out: list[str] = []
    for item in values:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return tuple(out)


def redact_for_reason(text: Any, limit: int = 240) -> str:
    """Bound the length of a human-readable reason without changing content.

    This helper does not redact secrets by itself.  Callers that echo payload
    text must run it through the SecretRedactor first.  The default does not
    echo payload text at all; details are constant strings in the guards.
    """
    value = str(text).replace("\r", " ").replace("\n", " ").strip()
    if len(value) > limit:
        return value[: limit - 3] + "..."
    return value


def deep_merge(base: Mapping[str, Any], overrides: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively return a copy of base with overrides applied.

    Neither input is mutated.  This is the safe hydration primitive: fields
    absent from overrides are retained from the server-observed base.
    """
    if not isinstance(base, Mapping):
        raise TypeError("base must be a mapping")
    if not isinstance(overrides, Mapping):
        raise TypeError("overrides must be a mapping")
    out: dict[str, Any] = {}
    for key, value in base.items():
        out[key] = _copy(value)
    for key, value in overrides.items():
        if key in out and isinstance(out[key], Mapping) and isinstance(value, Mapping):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = _copy(value)
    return out


def _copy(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _copy(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_copy(v) for v in value]
    if isinstance(value, tuple):
        return tuple(_copy(v) for v in value)
    return value


def is_mapping(value: Any) -> bool:
    """Small readable alias used by guards when rejecting malformed input."""
    return isinstance(value, Mapping)
