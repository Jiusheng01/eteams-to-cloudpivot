"""JSON configuration diff CLI + reusable API (local-only)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Iterable

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from tools import jsonnorm
else:
    from . import jsonnorm


def run_config_diff(before_path: str, after_path: str, *,
                    ignore_paths: Iterable[str] = (),
                    drop_keys: Iterable[str] = (),
                    parse_embedded_keys: Iterable[str] = (),
                    expect_changed: Iterable[str] | None = None,
                    expect_unchanged: Iterable[str] | None = None) -> dict:
    """Compare two JSON files; optionally assert the exact set of changed pointers."""
    before_raw = jsonnorm.load_json(before_path)
    after_raw = jsonnorm.load_json(after_path)
    before = jsonnorm.normalize_for_diff(before_raw, drop_keys, parse_embedded_keys)
    after = jsonnorm.normalize_for_diff(after_raw, drop_keys, parse_embedded_keys)
    changes = jsonnorm.diff_json(before, after, ignore_paths)
    actual = sorted(ch["pointer"] for ch in changes)
    expect_changed_list = sorted(expect_changed or [])
    expect_unchanged_list = sorted(expect_unchanged or [])

    missing_expected = []
    unexpected = []
    expectations_applied = bool(expect_changed is not None or expect_unchanged is not None)
    if expect_changed is not None:
        missing_expected = sorted(set(expect_changed_list) - set(actual))
        unexpected = sorted(set(actual) - set(expect_changed_list))
    unchanged_violations = []
    for p in expect_unchanged_list:
        for ptr in actual:
            if ptr == p or ptr.startswith(p + "/"):
                unchanged_violations.append(ptr)
    unchanged_violations = sorted(set(unchanged_violations))

    passed = not missing_expected and not unexpected and not unchanged_violations
    return {
        "schemaVersion": "1.0",
        "documentType": "json-config-diff",
        "generatedAt": jsonnorm.now_iso(),
        "before": {"path": os.path.abspath(before_path), "sha256": jsonnorm.sha256_file(before_path),
                   "bytes": os.path.getsize(before_path)},
        "after": {"path": os.path.abspath(after_path), "sha256": jsonnorm.sha256_file(after_path),
                  "bytes": os.path.getsize(after_path)},
        "options": {"ignorePaths": list(ignore_paths or []), "dropKeys": list(drop_keys or []),
                    "parseEmbeddedKeys": list(parse_embedded_keys or [])},
        "summary": jsonnorm.diff_stats(changes),
        "changes": changes,
        "expectations": {
            "applied": expectations_applied,
            "expectChanged": expect_changed_list,
            "expectUnchanged": expect_unchanged_list,
            "missingExpectedChanges": missing_expected,
            "unexpectedChanges": unexpected,
            "unchangedViolations": unchanged_violations,
            "passed": passed,
        },
        "passed": passed,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Local JSON config diff (read-only, no network)")
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", help="write full diff JSON to this path")
    ap.add_argument("--ignore", action="append", default=[], help="exact JSON Pointer to ignore (repeatable)")
    ap.add_argument("--drop-key", action="append", default=[], help="drop this key name recursively (repeatable)")
    ap.add_argument("--parse-embedded", action="append", default=[], help="parse JSON string field by key name (repeatable)")
    ap.add_argument("--expect-changed", action="append", default=None,
                    help="expected changed JSON Pointer; when given, changed set must match exactly (repeatable)")
    ap.add_argument("--expect-unchanged", action="append", default=[], help="pointer that must not change (repeatable)")
    args = ap.parse_args(argv)

    result = run_config_diff(
        args.before, args.after, ignore_paths=args.ignore, drop_keys=args.drop_key,
        parse_embedded_keys=args.parse_embedded,
        expect_changed=args.expect_changed if args.expect_changed is not None else None,
        expect_unchanged=args.expect_unchanged,
    )
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(jsonnorm.dumps_pretty(result))
    print(json.dumps({"passed": result["passed"], "summary": result["summary"],
                      "expectations": result["expectations"]}, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
