#!/usr/bin/env python3
"""Local validator + authorization-gated request generator for cplab_exp_01 experiments.

Default commands are local-only. `execute-authorized` is the only transport loop and refuses
to run without an explicit confirmed authorization file bound to the plan SHA-256.
"""
from __future__ import annotations
import argparse, json, sys, hashlib, copy
from pathlib import Path
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path: sys.path.insert(0, str(HERE))
from tools import jsonnorm, paths, batch1_checks as b1, zip_validator, reference_checker, config_diff
from tools import authorized_executor as ax, snapshot_zip

def _load(p): return json.loads(Path(p).read_text(encoding="utf-8"))

def _summary(res):
    checks = res.get("checks", []) if isinstance(res, dict) else []
    return {"passed": bool(res.get("passed")), "checks": len(checks), "checksPassed": sum(1 for c in checks if c.get("passed") is True)}

def check_batch1():
    z = paths.BATCH1_RESULT_DIR / "after-batch1.zip"
    out = b1.batch1_checks(str(z))
    return {"kind": "batch1-check", "file": str(z), **_summary(out), "result": out}

def check_phase3():
    out = reference_checker.run_phase3_reference_checks(str(paths.PHASE3_DIR))
    return {"kind": "phase3-reference-check", "dir": str(paths.PHASE3_DIR), **_summary(out), "result": out}

def validate_zip(zip_path):
    out = zip_validator.validate_native_zip(str(zip_path))
    return {"kind": "zip-validate", "file": str(zip_path), **_summary(out), "result": out}

def validate_plan(plan_path):
    j = _load(plan_path)
    if "operations" in j:
        errs = ax.validate_operations(j)
        dep_err = None; order = []
        try: order = [o["id"] for o in ax.topological_sort(j.get("operations", []))]
        except Exception as e: dep_err = str(e); errs.append(dep_err)
        return {"kind":"operation-plan-validate","plan":str(plan_path),"valid":not errs,"errors":errs,"operationCount":len(j.get("operations",[])),"batchCount":j.get("batchCount"),"status":j.get("status"),"executed":j.get("executed"),"counts":ax.request_count_summary(j.get("operations",[])),"topologicalOrder":order,"planSha256":ax.canonical_plan_sha(j)}
    p = Path(plan_path); errors = []
    if j.get("executed") is not False: errors.append("executed must be false")
    if j.get("appCode") != "cplab_exp_01": errors.append("appCode must be cplab_exp_01")
    batches = j.get("batches", [])
    if not batches: errors.append("batches missing")
    for i, b in enumerate(batches):
        for k in ("id", "title", "goal", "dependsOn", "assertions"):
            if k not in b: errors.append(f"batch[{i}] missing {k}")
        if b.get("executed") is True: errors.append("batch marked executed")
    return {"kind": "plan-validate", "plan": str(plan_path), "valid": not errors, "errors": errors, "batchCount": len(batches), "status": j.get("status"), "executed": j.get("executed")}

def dry_run(plan_path):
    pv = validate_plan(plan_path)
    if not pv["valid"]: return {**pv, "dryRun": True, "writesExecuted": 0}
    j = _load(plan_path)
    out = {"kind":"dry-run","dryRun":True,"plan":plan_path,"valid":True,"appCode":j.get("appCode"),"writesExecuted":0,"networkCalls":0,"note":"No network call made. execute-authorized additionally requires a confirmed SHA-bound authorization file."}
    if "operations" in j:
        reqs = ax.generate_requests(j)
        out.update({"operationCount":len(reqs),"counts":ax.request_count_summary(j["operations"]),"firstRequests":reqs[:3],"generatedRequestsSha256":jsonnorm.sha256_json(reqs)})
    else: out["batchCount"] = len(j.get("batches", []))
    return out

def generate_requests_cmd(plan_path):
    j = _load(plan_path); errs = ax.validate_operations(j)
    if errs: return {"kind":"generate-requests","valid":False,"errors":errs}
    reqs = ax.generate_requests(j)
    return {"kind":"generate-requests","valid":True,"plan":plan_path,"planSha256":ax.canonical_plan_sha(j),"counts":ax.request_count_summary(j["operations"]),"requests":reqs}

def preflight_cmd(plan_path, state_path, authorization_path=None):
    j = _load(plan_path); state = _load(state_path); auth = _load(authorization_path) if authorization_path else None
    return {"kind":"preflight", "plan":plan_path, "state":state_path, "result":ax.preflight(j, state, auth)}

class FakeTransport:
    def __init__(self, responses): self.responses=responses; self.calls=[]
    def request_json(self, method, api, body=None):
        self.calls.append({"method":method,"api":api,"body":body})
        key=(method,api); r=self.responses.get(key, {"status":200,"body":{"errcode":0,"data":{}}})
        return r
    def request_bytes(self, method, api, body=None): return {"status":200,"body":b"not-a-zip"}

def _authorized_executor_selftest():
    ops=[
      {"id":"T1","experimentId":"TEST-1","api":"/api/api/app/bizmodels/create","method":"POST","requestBody":{"code":"lab_test_model"},"targetResourceCode":"lab_test_model","dependsOn":[],"plannedRequestCount":1,"conflictCheck":{"key":"model:lab_test_model","expect":"absent"},"readback":[{"api":"/api/api/app/bizmodels/get_all?schemaCode=lab_test_model","expect":[{"jsonPointer":"/data/code","equals":"lab_test_model"}]}],"assertions":["created model readback"],"onFailure":"stop_and_preserve"},
      {"id":"T2","experimentId":"TEST-1","api":"/api/api/app/bizproperty/create","method":"POST","requestBody":{"schemaCode":"lab_test_model","code":"lab_test_text","propertyType":0},"targetResourceCode":"lab_test_text","dependsOn":["T1"],"plannedRequestCount":1,"conflictCheck":{"key":"field:lab_test_model.lab_test_text","expect":"absent"},"readback":[{"api":"/api/api/app/bizproperty/list?schemaCode=lab_test_model","expect":[{"jsonPointer":"/data/0/code","equals":"lab_test_text"}]}],"assertions":["field exists after save"],"onFailure":"stop_and_preserve"}
    ]
    plan={"schemaVersion":"1.0.0","planId":"SELFTEST","appCode":"cplab_exp_01","status":"designed_not_authorized","executed":False,"operations":ops,"authorizationScope":{"allowedOperationIds":["T1","T2"]}}
    sha=ax.canonical_plan_sha(plan); auth={"confirmed":True,"appCode":"cplab_exp_01","approvedPlanSha256":sha,"approvedOperationIds":["T1","T2"]}
    state={"resourceKeys":[]}; tr=FakeTransport({("GET","/api/api/app/bizmodels/get_all?schemaCode=lab_test_model"):{"status":200,"body":{"errcode":0,"data":{"code":"lab_test_model"}}},("GET","/api/api/app/bizproperty/list?schemaCode=lab_test_model"):{"status":200,"body":{"errcode":0,"data":[{"code":"lab_test_text"}]}}})
    pf=ax.preflight(plan,state,auth); r=ax.execute_authorized(plan,auth,tr,state)
    noauth=ax.preflight(plan,state,None); bad=ax.preflight(plan,{"resourceKeys":["model:lab_test_model"]},auth)
    cyc=copy.deepcopy(ops); cyc[1]["dependsOn"]=["T1","T2"]; dep_cycle=ax.topological_sort(cyc) if False else None
    cycle_ok=False
    try: ax.topological_sort(cyc)
    except ax.DependencyError: cycle_ok=True
    fail_tr=FakeTransport({("POST","/api/api/app/bizproperty/create"):{"status":200,"body":{"errcode":50000,"errmsg":"selftest failure"}}})
    fail=ax.execute_authorized(plan,auth,fail_tr,state)
    return {"ok": bool(pf["valid"] and r["executed"] and not noauth["valid"] and not bad["valid"] and cycle_ok and fail.get("stopped")), "preflightValid":pf["valid"], "topologicalOrder":pf["topologicalOrder"], "gateRejectsMissingAuthorization":not noauth["valid"], "conflictDetected":not bad["valid"], "cycleDetected":cycle_ok, "executeCalls":len(tr.calls), "executeResult":r["ledger"]["status"], "stopOnFailure":fail.get("stopped"), "failureCalls":len(fail_tr.calls), "requestCountSummary":ax.request_count_summary(ops), "generated":ax.generate_requests(plan)[0]}

def selftest():
    b = check_batch1(); z = validate_zip(paths.BATCH1_RESULT_DIR / "after-batch1.zip"); r = check_phase3()
    before = {"a": {"b": 1}, "keep": [1, 2]}; after = {"a": {"b": 2}, "keep": [1, 2]}
    changes = jsonnorm.diff_json(before, after); diff_ok = [c.get("pointer") for c in changes] == ["/a/b"]
    samezip = snapshot_zip.compare_zips(paths.BATCH1_RESULT_DIR / "after-batch1.zip", paths.BATCH1_RESULT_DIR / "after-batch1.zip")
    axst = _authorized_executor_selftest()
    ok = bool(b["passed"] and z["passed"] and r["passed"] and diff_ok and samezip["equal"] and axst["ok"])
    return {"kind":"self-test","ok":ok,"batch1":{"passed":b["passed"],"checks":b["checks"],"checksPassed":b["checksPassed"]},"zip":{"passed":z["passed"],"checks":z["checks"],"checksPassed":z["checksPassed"]},"phase3References":{"passed":r["passed"],"checks":r["checks"],"checksPassed":r["checksPassed"]},"diffAssertion":{"ok":diff_ok,"changedPointers":[c.get("pointer") for c in changes]},"sameZipDiffEqual":samezip["equal"],"authorizedExecutor":axst,"networkCalls":0,"writes":0}

def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only local experiment validator and authorization-gated request generator.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("self-test","check-batch1","check-phase3"): sub.add_parser(n)
    zp=sub.add_parser("validate-zip"); zp.add_argument("zip_path")
    pp=sub.add_parser("validate-plan"); pp.add_argument("plan_path")
    dp=sub.add_parser("dry-run"); dp.add_argument("plan_path")
    gp=sub.add_parser("generate-requests"); gp.add_argument("plan_path")
    hp=sub.add_parser("plan-hash"); hp.add_argument("plan_path")
    pf=sub.add_parser("preflight"); pf.add_argument("plan_path"); pf.add_argument("state_path"); pf.add_argument("--authorization")
    df=sub.add_parser("diff"); df.add_argument("before"); df.add_argument("after"); df.add_argument("--expect-changed", action="append", default=[])
    zd=sub.add_parser("diff-zip"); zd.add_argument("before"); zd.add_argument("after")
    args=ap.parse_args(argv)
    try:
        if args.cmd=="self-test": out=selftest()
        elif args.cmd=="check-batch1": out=check_batch1()
        elif args.cmd=="check-phase3": out=check_phase3()
        elif args.cmd=="validate-zip": out=validate_zip(args.zip_path)
        elif args.cmd=="validate-plan": out=validate_plan(args.plan_path)
        elif args.cmd=="dry-run": out=dry_run(args.plan_path)
        elif args.cmd=="generate-requests": out=generate_requests_cmd(args.plan_path)
        elif args.cmd=="plan-hash": out={"kind":"plan-hash","plan":args.plan_path,"planSha256":ax.canonical_plan_sha(_load(args.plan_path))}
        elif args.cmd=="preflight": out=preflight_cmd(args.plan_path,args.state_path,args.authorization)
        elif args.cmd=="diff-zip": out=snapshot_zip.compare_zips(args.before,args.after)
        else: out=config_diff.run_config_diff(args.before,args.after,expect_changed=args.expect_changed or None)
        print(json.dumps(out,ensure_ascii=False,indent=2))
        if args.cmd=="preflight": return 0 if out.get("result",{}).get("valid") else 2
        return 0 if out.get("ok",out.get("passed",out.get("valid",True))) else 2
    except Exception as e:
        print(json.dumps({"error":type(e).__name__,"message":str(e)},ensure_ascii=False)); return 3

if __name__ == "__main__": raise SystemExit(main())
