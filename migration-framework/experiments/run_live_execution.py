#!/usr/bin/env python3
"""Run the audited v2 lab plan against cplab_exp_01 under the standing user authorization."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
from eteams_to_cloudpivot.executors.live_snapshot import capture_snapshot, save_snapshot
from eteams_to_cloudpivot.executors.plan_executor import PlanExecutor, plan_sha

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--plan", default="experiments/NEXT_EXECUTION_PLAN_v2.json"); ap.add_argument("--run-dir", default="artifacts/runs/RUN-20261219-0004-V2-REL"); ap.add_argument("--max-ops", type=int); ap.add_argument("--fresh-only", action="store_true"); ap.add_argument("--no-live", action="store_true"); ap.add_argument("--auth-file", default="experiments/EXECUTION_AUTHORIZATION.json")
    a=ap.parse_args(); rd=(ROOT/a.run_dir).resolve(); rd.mkdir(parents=True,exist_ok=True)
    plan=json.loads((ROOT/a.plan).read_text(encoding="utf-8")); auth=json.loads((ROOT/a.auth_file).read_text(encoding="utf-8"))
    sha=plan_sha(plan); print("planSha",sha)
    if auth.get("confirmed") is not True or auth.get("appCode")!="cplab_exp_01" or auth.get("approvedPlanSha256")!=sha or set(auth.get("approvedOperationIds",[]))!={o["id"] for o in plan["operations"]}:
        print(json.dumps({"status":"rejected","reason":"authorization binding mismatch"},ensure_ascii=False)); return 3
    if a.no_live: print("no-live: not executing"); return 0
    tr=CdpTransport(); ls=capture_snapshot(tr,"cplab_exp_01"); save_snapshot(ls, rd/"pre-execution.json")
    print("pre-state", json.dumps(ls.state(),ensure_ascii=False)[:1000])
    if a.fresh_only: return 0
    ex=PlanExecutor(plan,tr,rd,authorized=True,authorization_ref="experiments/EXECUTION_AUTHORIZATION.json",allowed_operation_ids=auth["approvedOperationIds"])
    result=ex.execute(ls.state(),max_ops=a.max_ops)
    print(json.dumps(result,ensure_ascii=False)[:5000])
    return 0 if result.get("executed") or result.get("status")=="partial" else 2
if __name__=="__main__": raise SystemExit(main())
