#!/usr/bin/env python3
"""Read-only preflight: capture fresh live state and evaluate PlanExecutor guards."""
from __future__ import annotations
import json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
from eteams_to_cloudpivot.executors.live_snapshot import capture_snapshot, save_snapshot
from eteams_to_cloudpivot.executors.plan_executor import PlanExecutor, plan_sha

plan = json.loads((HERE / "plan.json").read_text(encoding="utf-8"))
auth = json.loads((HERE / "authorization.json").read_text(encoding="utf-8"))
assert plan_sha(plan) == plan["planSha256"] == auth["approvedPlanSha256"]
assert set(auth["approvedOperationIds"]) == {o["id"] for o in plan["operations"]}
ADMIN_TARGET = os.environ.get("ADMIN_CDP_TARGET_ID", "9D7F22F754D26EBB16B46328DD667D00")
tr = CdpTransport(target_id=ADMIN_TARGET)
ls = capture_snapshot(tr, "cplab_exp_01")
save_snapshot(ls, HERE / "pre-execution.json")
ex = PlanExecutor(plan, tr, HERE / "run", authorized=True,
                  authorization_ref=str(HERE / "authorization.json"),
                  allowed_operation_ids=auth["approvedOperationIds"])
errs = ex.preflight(ls.state())
out = {"planSha256": plan_sha(plan), "state": ls.state(), "preflightErrors": errs,
       "preflightOk": not errs, "networkWrites": 0}
(HERE / "preflight.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: out[k] for k in ("planSha256", "preflightOk", "preflightErrors", "networkWrites")}, ensure_ascii=False))
raise SystemExit(0 if not errs else 2)
