"""Read-only risk screen for CloudPivot workflow snapshots."""
import argparse
from collections import Counter
import json
from pathlib import Path


def participants(data):
    if isinstance(data, list):
        for value in data:
            yield from participants(value)
    elif isinstance(data, dict):
        if data.get("activityType") == "PARTICIPANT":
            yield data
        for value in data.values():
            yield from participants(value)
    elif isinstance(data, str) and "activityType" in data and data.lstrip().startswith(("{", "[")):
        yield from participants(json.loads(data))


def flatten(rows):
    if not isinstance(rows, list):
        raise ValueError("invalid_permissions")
    for item in rows:
        if not isinstance(item, dict):
            raise ValueError("invalid_permissions")
        yield item
        if item.get("subPropertyPermissions") is not None:
            yield from flatten(item["subPropertyPermissions"])


def screen(data):
    results = []
    for node in participants(data):
        reasons = set()
        try:
            rows = list(flatten(node.get("propertyPermissions")))
        except ValueError:
            rows = []
            reasons.add("invalid_permissions")
        if not rows:
            reasons.add("missing_permissions")
        elif any(type(r.get(k)) is not bool for r in rows for k in ("visible", "editable", "required")):
            reasons.add("incomplete_flags")
        else:
            if not any(r["visible"] for r in rows):
                reasons.add("no_visible_fields")
            if any(r["editable"] and not r["visible"] for r in rows):
                reasons.add("hidden_editable")
            if any(r["required"] and not r["visible"] for r in rows):
                reasons.add("hidden_required")
        results.append({"activityCode": node.get("activityCode"), "entries": len(rows),
                        "issues": sorted(reasons)})
    counts = Counter(issue for r in results for issue in r["issues"])
    return {"status": "review" if counts or not results else "screened",
            "reason": None if results else "no_participant_found",
            "participantOccurrences": len(results), "issues": dict(counts),
            "businessEquivalenceVerified": False, "nodes": results}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("snapshot", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result = screen(json.loads(a.snapshot.read_text(encoding="utf-8-sig")))
    with a.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(result["status"], result["participantOccurrences"], result["issues"])
    raise SystemExit(2 if result["status"] == "review" else 0)
