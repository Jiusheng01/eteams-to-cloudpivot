"""JSON normalization, JSON Pointer and structural diff utilities (stdlib only).

This module is intentionally local-only: no network imports, no platform calls.
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from typing import Any, Iterable, Iterator, Sequence

_MISSING = object()


def now_iso() -> str:
    """Local timezone ISO-8601 timestamp with seconds precision."""
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def canonical_json(value: Any) -> str:
    """Deterministic JSON: sorted object keys, no insignificant whitespace."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: os.PathLike | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(value: Any) -> str:
    return sha256_bytes(canonical_json(value).encode("utf-8"))


def load_json(path: os.PathLike | str) -> Any:
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def escape_token(token: Any) -> str:
    """RFC 6901 token escaping."""
    return str(token).replace("~", "~0").replace("/", "~1")


def unescape_token(token: str) -> str:
    return token.replace("~1", "/").replace("~0", "~")


def parse_pointer(pointer: str | Sequence[Any]) -> tuple:
    if isinstance(pointer, (tuple, list)):
        return tuple(str(t) for t in pointer)
    if pointer in ("", None):
        return ()
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        raise ValueError("invalid JSON Pointer (must start with '/'): %r" % (pointer,))
    return tuple(unescape_token(t) for t in pointer.split("/")[1:])


def format_pointer(tokens: Iterable[Any]) -> str:
    tokens = list(tokens)
    if not tokens:
        return ""
    return "/" + "/".join(escape_token(t) for t in tokens)


def pointer_get(doc: Any, pointer: str | Sequence[Any], default: Any = _MISSING) -> Any:
    tokens = parse_pointer(pointer)
    cur = doc
    try:
        for token in tokens:
            if isinstance(cur, list):
                cur = cur[int(token)]
            elif isinstance(cur, dict):
                cur = cur[token]
            else:
                raise KeyError(token)
        return cur
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        if default is _MISSING:
            raise KeyError("JSON Pointer not found: %s" % format_pointer(tokens)) from exc
        return default


def pointer_exists(doc: Any, pointer: str | Sequence[Any]) -> bool:
    return pointer_get(doc, pointer, _MISSING) is not _MISSING


def iter_leaves(value: Any, pointer: str = "") -> Iterator[tuple]:
    """Yield (pointer, leaf) in deterministic order. Empty containers count as leaves."""
    if isinstance(value, dict):
        if not value:
            yield pointer, value
            return
        for key in sorted(value, key=str):
            yield from iter_leaves(value[key], pointer + "/" + escape_token(key))
    elif isinstance(value, list):
        if not value:
            yield pointer, value
            return
        for idx, item in enumerate(value):
            yield from iter_leaves(item, pointer + "/" + str(idx))
    else:
        yield pointer, value


def _make_change(tokens: tuple, kind: str, before: Any, after: Any,
                 before_present: bool, after_present: bool) -> dict:
    return {
        "pointer": format_pointer(tokens),
        "change": kind,
        "before": before,
        "after": after,
        "beforePresent": before_present,
        "afterPresent": after_present,
    }


def _diff(a: Any, b: Any, tokens: tuple, out: list, ignore: set) -> None:
    if tokens in ignore:
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for key in sorted(set(a) | set(b), key=str):
            child = tokens + (str(key),)
            if child in ignore:
                continue
            if key not in a:
                out.append(_make_change(child, "added", None, b[key], False, True))
            elif key not in b:
                out.append(_make_change(child, "removed", a[key], None, True, False))
            else:
                _diff(a[key], b[key], child, out, ignore)
        return
    if isinstance(a, list) and isinstance(b, list):
        for i in range(max(len(a), len(b))):
            child = tokens + (str(i),)
            if child in ignore:
                continue
            if i >= len(a):
                out.append(_make_change(child, "added", None, b[i], False, True))
            elif i >= len(b):
                out.append(_make_change(child, "removed", a[i], None, True, False))
            else:
                _diff(a[i], b[i], child, out, ignore)
        return
    # bool/int must not compare equal by accident (True == 1 in Python)
    if type(a) is not type(b) or a != b:
        out.append(_make_change(tokens, "changed", a, b, True, True))


def diff_json(before: Any, after: Any, ignore_paths: Iterable[str] = ()) -> list:
    """Return JSON Pointer changes between two JSON documents.

    ignore_paths: exact JSON Pointers; a node at an ignored pointer is skipped
    entirely (children are skipped with it).
    """
    ignore = set()
    for p in ignore_paths or ():
        ignore.add(parse_pointer(p))
    out: list = []
    _diff(before, after, (), out, ignore)
    return out


def diff_stats(changes: Sequence[dict]) -> dict:
    counts = {"added": 0, "removed": 0, "changed": 0}
    for ch in changes:
        counts[ch.get("change", "changed")] = counts.get(ch.get("change", "changed"), 0) + 1
    return {"total": len(changes), "added": counts["added"], "removed": counts["removed"],
            "changed": counts["changed"]}


def strip_keys(value: Any, keys: Iterable[str]) -> Any:
    """Recursively drop dict keys (used for volatile-field normalization)."""
    drop = set(keys or ())
    if isinstance(value, dict):
        return {k: strip_keys(v, drop) for k, v in value.items() if k not in drop}
    if isinstance(value, list):
        return [strip_keys(v, drop) for v in value]
    return value


def parse_embedded_json(value: Any, keys: Iterable[str]) -> Any:
    """Recursively parse JSON-encoded string fields whose key is in the key set."""
    target = set(keys or ())
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in target and isinstance(v, str):
                try:
                    out[k] = parse_embedded_json(json.loads(v), target)
                    continue
                except (ValueError, TypeError):
                    pass
            out[k] = parse_embedded_json(v, target)
        return out
    if isinstance(value, list):
        return [parse_embedded_json(v, target) for v in value]
    return value


def normalize_for_diff(value: Any, drop_keys: Iterable[str] = (),
                       parse_embedded_keys: Iterable[str] = ()) -> Any:
    """Deterministic, non-destructive normalization used before diffing."""
    out = parse_embedded_json(value, parse_embedded_keys)
    if drop_keys:
        out = strip_keys(out, drop_keys)
    return out


def dumps_pretty(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"
