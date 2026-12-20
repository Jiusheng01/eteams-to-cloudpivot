#!/usr/bin/env python3
"""Permission baseline (FULL functional-test state) planner/applier helper.

Usage:
  python tools/permission_baseline.py plan
  python tools/permission_baseline.py payload <groupCode> <outfile>
  python tools/permission_baseline.py report <groupCode> <after_dir> <outfile>

The tool is offline: it reads evidence JSON snapshots captured via the admin CDP
session (no credentials are stored there) and emits DTO payloads.  Live
transport is executed separately through tools/cdp_api_call.mjs.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from eteams_to_cloudpivot.permissions import ir as PIR, builder as PB, diff as PD  # noqa: E402

PR = ROOT / "artifacts" / "permission-research"
RUN = ROOT / "artifacts" / "runs" / "RUN-20261219-PERM-BASELINE"
GROUP_FILES = {
    "wq": PR / "get_group_wq.after.json",
    "lab_normal": PR / "get_group_lab_normal.json",
    "lab_limited": PR / "get_group_lab_limited.json",
}
DETAIL_DIRS = {g: PR / ("function_details_fresh_" + g) for g in GROUP_FILES}
SCHEMAS = ["lab_b1_missing", "lab_rel_contract", "lab_rel_pay", "lab_rel_bpay",
           "lab_rel_invoice", "lab_rel_refund", "lab_wf0_model"]
APP_CODE = "cplab_exp_01"


def _body(p: Path):
    j = json.loads(p.read_text(encoding="utf-8"))
    b = j.get("body") if isinstance(j, dict) and "body" in j else j
    return b["data"] if isinstance(b, dict) and "data" in b else b


def load_group(g: str):
    return _body(GROUP_FILES[g])


def load_details(g: str, dir_override: Path | None = None):
    d = {}
    for sc in SCHEMAS:
        p = (dir_override or DETAIL_DIRS[g]) / (sc + ".json")
        d[sc] = _body(p)
    return d


def load_catalog():
    cat = {}
    for sc in SCHEMAS:
        props = _body(PR / "bizproperties" / (sc + ".json"))
        cat[sc] = PIR.catalog_from_bizproperties(props)
    return cat


def expected_for(g: str, catalog: dict):
    return PIR.expected_full_ir(APP_CODE, g, catalog)


def actual_for(g: str, catalog: dict, dir_override: Path | None = None):
    group = load_group(g)
    details = load_details(g, dir_override)
    return PIR.ir_from_group(group, details)


def plan():
    catalog = load_catalog()
    out = {"schemaVersion": "1.0.0", "appCode": APP_CODE, "target": "FULL functional-test permission for all three existing groups",
           "catalog": {k: {"fields": len(v["fields"]), "subtables": list(v["subtables"])} for k, v in catalog.items()},
           "groups": {}}
    for g in GROUP_FILES:
        e = expected_for(g, catalog)
        a = actual_for(g, catalog)
        gaps = PD.diff_permission_ir(e, a)
        out["groups"][g] = {"groupId": a["groupId"], "actualIraSha": PIR.sha256_of(a), "expectedIraSha": PIR.sha256_of(e),
                            "gapSummary": PD.summary(gaps), "gaps": gaps[:80]}
    RUN.mkdir(parents=True, exist_ok=True)
    p = RUN / "baseline-gap-plan.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({g: out["groups"][g]["gapSummary"] for g in out["groups"]}, ensure_ascii=False, indent=1))
    print("saved", p)


def payload(g: str, outfile: str):
    """Build one array DTO for ALL models of a group from a freshly saved detail snapshot."""
    catalog = load_catalog()
    group = load_group(g)
    details = load_details(g)
    dtos = []
    for sc in SCHEMAS:
        d = details[sc]
        base = PB.build_function_dto(d)
        full = PB.apply_full_target(d, catalog[sc])
        if base != full:
            dtos.append(full)
    out = Path(outfile)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dtos, ensure_ascii=False), encoding="utf-8")
    print("group", g, "modelsWithGaps", len(dtos), "bytes", out.stat().st_size,
          "sha256", hashlib.sha256(out.read_bytes()).hexdigest())


def report(g: str, after_dir: str, outfile: str):
    catalog = load_catalog()
    e = expected_for(g, catalog)
    a = actual_for(g, catalog, Path(after_dir))
    gaps = PD.diff_permission_ir(e, a)
    r = {"schemaVersion": "1.0.0", "groupCode": g, "groupId": a["groupId"], "afterIrSha256": PIR.sha256_of(a),
         "gapSummary": PD.summary(gaps), "gaps": gaps[:50]}
    Path(outfile).write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"group": g, "gapSummary": r["gapSummary"]}, ensure_ascii=False))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if cmd == "plan":
        plan()
    elif cmd == "payload":
        payload(sys.argv[2], sys.argv[3])
    elif cmd == "report":
        report(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        raise SystemExit("unknown command " + cmd)
