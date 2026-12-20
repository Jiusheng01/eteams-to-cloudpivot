#!/usr/bin/env python3
"""Execute EXP-COV-CTRL-001 after hash binding, fresh ownership snapshot and SecurityGate."""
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
assert plan_sha(plan) == plan["planSha256"] == auth["approvedPlanSha256"], "plan hash mismatch"
assert set(auth["approvedOperationIds"]) == {o["id"] for o in plan["operations"]}
assert auth.get("confirmed") is True and auth.get("appCode") == "cplab_exp_01"
ADMIN_TARGET = os.environ.get("ADMIN_CDP_TARGET_ID", "9D7F22F754D26EBB16B46328DD667D00")
tr = CdpTransport(target_id=ADMIN_TARGET)
ls = capture_snapshot(tr, "cplab_exp_01")
save_snapshot(ls, HERE / "pre-run-execution.json")
ex = PlanExecutor(plan, tr, HERE / "run", authorized=True,
                  authorization_ref="experiments/full-coverage/EXP-COV-CTRL-001/authorization.json",
                  allowed_operation_ids=auth["approvedOperationIds"])
errs = ex.preflight(ls.state())
if errs:
    (HERE / "execution_result.json").write_text(json.dumps({"executed": False, "preflightErrors": errs}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"executed": False, "preflightErrors": errs}, ensure_ascii=False))
    raise SystemExit(2)
result = ex.execute(ls.state())
(HERE / "execution_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k: result.get(k) for k in ("executed", "status", "completed", "total", "stoppedAt", "reason", "httpCalls")}, ensure_ascii=False))
raise SystemExit(0 if result.get("status") == "completed" else 3)
