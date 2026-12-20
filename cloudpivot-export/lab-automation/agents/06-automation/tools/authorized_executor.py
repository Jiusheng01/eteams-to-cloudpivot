"""Authorization-gated execution primitives for cplab_exp_01 experiments (stdlib only).

This module implements pure planning/preflight functions and an opt-in transport loop.
No network call happens during import, preflight, dry-run or generate-requests.
"""
from __future__ import annotations
import copy, json, re
from typing import Any
from . import jsonnorm

REQUIRED_OP_KEYS = ("id", "experimentId", "api", "method", "requestBody", "targetResourceCode", "dependsOn", "plannedRequestCount", "readback", "assertions", "onFailure")
ALLOWED_METHODS = ("GET", "POST")
FORBIDDEN_API_WORDS = ("publish", "delete", "remove", "logical_delete", "clear_all", "reset_all")

class ExecutorError(Exception): pass
class AuthorizationError(ExecutorError): pass
class DependencyError(ExecutorError): pass

def resolve_variables(value: Any, variables: dict) -> Any:
    """Resolve {{name}} placeholders in a plan request body; exact placeholders keep type."""
    if isinstance(value, str):
        m = re.fullmatch(r"\{\{([A-Za-z0-9_.-]+)\}\}", value)
        if m and m.group(1) in variables: return variables[m.group(1)]
        def repl(mm):
            k = mm.group(1)
            if k not in variables: raise ExecutorError("unresolved variable: " + k)
            return str(variables[k])
        return re.sub(r"\{\{([A-Za-z0-9_.-]+)\}\}", repl, value)
    if isinstance(value, dict): return {k: resolve_variables(v, variables) for k, v in value.items()}
    if isinstance(value, list): return [resolve_variables(v, variables) for v in value]
    return value

def hydrate_request_body(op: dict, response_body: dict) -> dict:
    """Merge a GET response data object with explicit overrides (complete POST body)."""
    spec = op.get("requestBodyHydration") or {}
    data = _get_pointer(response_body, spec.get("dataPointer", "/data"))
    if not isinstance(data, dict): raise ExecutorError("hydration source data is not an object: " + str(op.get("id")))
    if spec.get("mode") == "template_with_get_data" and isinstance(spec.get("template"), dict):
        def subst(v):
            if isinstance(v, str):
                m = re.fullmatch(r"<get_draft\.data\.([A-Za-z0-9_]+)>", v)
                if m:
                    return copy.deepcopy(data.get(m.group(1)))
            if isinstance(v, dict): return {k: subst(x) for k, x in v.items()}
            if isinstance(v, list): return [subst(x) for x in v]
            return v
        return subst(copy.deepcopy(spec["template"]))
    body = copy.deepcopy(data)
    body.update(copy.deepcopy(spec.get("overrides", {})))
    return body

def generate_requests(plan: dict) -> list:
    """Generate exact request list; hydration ops are marked until live GET data is merged."""
    variables = plan.get("variables", {}) or {}
    out = []
    for i, op in enumerate(plan.get("operations", [])):
        method = str(op.get("method", "")).upper()
        if op.get("requestBodyHydration"):
            out.append({"index": i, "operationId": op.get("id"), "experimentId": op.get("experimentId"), "method": method, "api": op.get("api"), "requestBody": None, "requiresHydration": True, "requestBodyHydration": op.get("requestBodyHydration"), "targetResourceCode": op.get("targetResourceCode"), "dependsOn": list(op.get("dependsOn", [])), "plannedRequestCount": op.get("plannedRequestCount", 1)})
            continue
        body = resolve_variables(op.get("requestBody"), variables)
        if method == "GET" and body not in (None, {}, []):
            raise ExecutorError("GET operation must have empty requestBody: " + str(op.get("id")))
        out.append({"index": i, "operationId": op.get("id"), "experimentId": op.get("experimentId"), "method": method, "api": op.get("api"), "headers": {"Content-Type": "application/json"} if body not in (None, {}) else {}, "requestBody": body, "targetResourceCode": op.get("targetResourceCode"), "dependsOn": list(op.get("dependsOn", [])), "plannedRequestCount": op.get("plannedRequestCount", 1)})
    return out

def validate_operations(plan: dict) -> list:
    errors = []
    ops = plan.get("operations")
    if not isinstance(ops, list) or not ops: return ["operations must be a non-empty array"]
    seen = set()
    for i, op in enumerate(ops):
        for k in REQUIRED_OP_KEYS:
            if k == "requestBody" and op.get("requestBodyHydration"): continue
            if k not in op: errors.append(f"operations[{i}] missing {k}")
        oid = op.get("id");
        if oid in seen: errors.append("duplicate operation id: " + str(oid))
        seen.add(oid)
        method = str(op.get("method", "")).upper()
        if method not in ALLOWED_METHODS: errors.append(f"{oid}: method not allowed: {method}")
        api = str(op.get("api", ""))
        if not api.startswith("/api/api/"): errors.append(f"{oid}: api must start /api/api/")
        if method != "GET" and any(w in api.lower() for w in FORBIDDEN_API_WORDS): errors.append(f"{oid}: forbidden write API {api}")
        if op.get("onFailure") != "stop_and_preserve": errors.append(f"{oid}: onFailure must be stop_and_preserve")
        if not isinstance(op.get("plannedRequestCount", 1), int) or op.get("plannedRequestCount", 1) < 1: errors.append(f"{oid}: plannedRequestCount invalid")
        if not isinstance(op.get("assertions"), list) or not op.get("assertions"): errors.append(f"{oid}: assertions required")
        rb = op.get("readback")
        if not isinstance(rb, list) or not rb: errors.append(f"{oid}: readback required")
        if op.get("requestBodyHydration"):
            hs=op["requestBodyHydration"]
            if not str(hs.get("getApi","")).startswith("/api/api/"): errors.append(f"{oid}: hydration getApi invalid")
            if hs.get("mode") == "template_with_get_data":
                if not isinstance(hs.get("template"), dict) or not hs.get("template"): errors.append(f"{oid}: hydration template required")
            elif not isinstance(hs.get("overrides"), dict) or not hs.get("overrides"): errors.append(f"{oid}: hydration overrides required")
    return errors

def topological_sort(operations: list) -> list:
    by_id = {o["id"]: o for o in operations}
    if len(by_id) != len(operations): raise DependencyError("duplicate operation ids")
    indeg = {i: 0 for i in by_id}; outgoing = {i: [] for i in by_id}
    for o in operations:
        for dep in o.get("dependsOn", []):
            if dep not in by_id: raise DependencyError(f"missing dependency {dep} for {o["id"]}")
            if dep == o["id"]: raise DependencyError("self dependency: " + dep)
            outgoing[dep].append(o["id"]); indeg[o["id"]] += 1
    q = sorted(i for i,d in indeg.items() if d == 0); out=[]
    while q:
        x=q.pop(0); out.append(by_id[x])
        for y in sorted(outgoing[x]):
            indeg[y]-=1
            if indeg[y]==0: q.append(y); q.sort()
    if len(out) != len(by_id): raise DependencyError("dependency cycle detected")
    return out

def resource_conflicts(plan: dict, state: dict) -> list:
    """Compare op.conflictCheck ({key, expect: absent|present}) with a state resource index."""
    have = set(state.get("resourceKeys", state.get("resources", [])))
    violations=[]; created={}
    for o in plan.get("operations", []):
        cc = o.get("conflictCheck")
        if not cc: continue
        key=cc.get("key"); expect=cc.get("expect")
        if not key or expect not in ("absent","present"): violations.append({"op":o.get("id"),"error":"invalid conflictCheck"}); continue
        exists = key in have
        if expect == "absent" and exists: violations.append({"op":o.get("id"),"error":"resource already exists: "+key})
        if expect == "present" and not exists: violations.append({"op":o.get("id"),"error":"required existing resource missing: "+key})
        if expect == "absent":
            if key in created: violations.append({"op":o.get("id"),"error":"duplicate planned creation: "+key})
            created[key]=o.get("id")
    return violations

def request_count_summary(operations: list) -> dict:
    writes=reads=exports=0
    for o in operations:
        n=int(o.get("plannedRequestCount",1)); m=o.get("method","GET").upper(); api=o.get("api","")
        if m == "GET": reads+=n
        elif api.endswith("/apppackage/export"): exports+=n
        else: writes+=n
    return {"operations":len(operations),"plannedHttpCalls":sum(int(o.get("plannedRequestCount",1)) for o in operations),"plannedWriteCalls":writes,"plannedReadCalls":reads,"plannedExportCalls":exports}

def gate(plan: dict, authorization: dict | None) -> list:
    errs=[]
    if not authorization or authorization.get("confirmed") is not True: return ["authorization not confirmed"]
    if authorization.get("appCode") != plan.get("appCode"): errs.append("authorization appCode mismatch")
    if authorization.get("approvedPlanSha256") != canonical_plan_sha(plan): errs.append("approvedPlanSha256 mismatch")
    allowed=set(authorization.get("approvedOperationIds", []))
    allids={o.get("id") for o in plan.get("operations", [])}
    scope=set(plan.get("authorizationScope",{}).get("allowedOperationIds", allids))
    if not allowed: errs.append("approvedOperationIds empty")
    if not allowed <= allids: errs.append("authorization contains unknown operation IDs")
    if allowed != scope: errs.append("approvedOperationIds must equal plan authorizationScope.allowedOperationIds")
    return errs

def canonical_plan_sha(plan: dict) -> str:
    return jsonnorm.sha256_json({"appCode": plan.get("appCode"), "operations": plan.get("operations", [])})

def preflight(plan: dict, state: dict, authorization: dict | None = None) -> dict:
    errs=validate_operations(plan); conflicts=[]; order=[]; dep_error=None; auth_errs=[]
    try: order=[o["id"] for o in topological_sort(plan.get("operations", []))]
    except Exception as e: dep_error=str(e); errs.append(dep_error)
    try: conflicts=resource_conflicts(plan, state)
    except Exception as e: conflicts=[{"error":str(e)}]
    auth_errs = gate(plan, authorization) if authorization is not None else ["authorization not confirmed"]
    return {"valid": not errs and not conflicts and not auth_errs, "errors":errs, "dependencyError":dep_error, "conflicts":conflicts, "authorizationErrors":auth_errs, "topologicalOrder":order, "counts":request_count_summary(plan.get("operations", [])), "authorized":not auth_errs, "planSha256":canonical_plan_sha(plan)}

class MemoryLedger:
    def __init__(self): self.entries=[]; self.status="ready"; self.stoppedAt=None
    def record(self, operationId, phase, method, api, status, errcode=None, note=None):
        self.entries.append({"seq":len(self.entries)+1,"operationId":operationId,"phase":phase,"method":method,"api":api,"httpStatus":status,"errcode":errcode,"note":note})
    def summary(self):
        writes=sum(1 for e in self.entries if e["phase"]=="write"); reads=sum(1 for e in self.entries if e["phase"] in ("readback","hydration-read")); exps=sum(1 for e in self.entries if e["phase"]=="export")
        return {"status":self.status,"stoppedAt":self.stoppedAt,"totalCalls":len(self.entries),"writeCalls":writes,"readbackCalls":reads,"exportCalls":exps,"entries":self.entries}

def _get_pointer(doc, pointer):
    if pointer in ("", "/"): return doc
    cur=doc
    for raw in pointer.lstrip("/").split("/"):
        tok=raw.replace("~1","/").replace("~0","~")
        if isinstance(cur,list): cur=cur[int(tok)]
        else: cur=cur[tok]
    return cur

def check_readback(response: dict, expectations: list) -> list:
    fails=[]
    if not isinstance(response,dict) or response.get("status") != 200 or (isinstance(response.get("body"),dict) and response["body"].get("errcode") not in (0,None)):
        fails.append("readback HTTP/errcode failure")
    for exp in expectations or []:
        ptr=exp.get("jsonPointer","")
        try: got=_get_pointer(response.get("body"),ptr)
        except Exception as e: fails.append(f"{ptr}: path error {e}"); continue
        if "equals" in exp and got != exp["equals"]: fails.append(f"{ptr}: {got!r} != {exp["equals"]!r}")
        if "contains" in exp and (not isinstance(got,list) or exp["contains"] not in got): fails.append(f"{ptr}: missing contains {exp["contains"]!r}")
    return fails

def execute_authorized(plan: dict, authorization: dict, transport, state: dict, completed_ids=None):
    """Execute only after gate passes. transport.request_json(method, api, body)->{status,body}.
    Every failure stops immediately; completed_ids provides resume/idempotency."""
    pf=preflight(plan, state, authorization)
    if not pf["valid"]: return {"executed":False,"stopped":True,"preflight":pf,"ledger":MemoryLedger().summary()}
    ledger=MemoryLedger(); completed=set(completed_ids or []); order=topological_sort(plan["operations"]); ops={o["id"]:o for o in order}
    for oid in pf["topologicalOrder"]:
        if oid in completed: continue
        op=ops[oid]
        if op["method"] == "GET":
            try: r=transport.request_json("GET",op["api"],None)
            except Exception as e: ledger.status="stopped"; ledger.stoppedAt=oid; ledger.record(oid,"write","GET",op["api"],None,note=str(e)); return {"executed":False,"stopped":True,"stoppedAt":oid,"ledger":ledger.summary()}
            ledger.record(oid,"readback","GET",op["api"],r.get("status"),(r.get("body") or {}).get("errcode") if isinstance(r.get("body"),dict) else None)
            if r.get("status")!=200: ledger.status="stopped"; ledger.stoppedAt=oid; return {"executed":False,"stopped":True,"stoppedAt":oid,"ledger":ledger.summary()}
            completed.add(oid); continue
        body_for_send=op.get("requestBody")
        if op.get("requestBodyHydration"):
            hs=op["requestBodyHydration"]
            try: hr=transport.request_json("GET",hs["getApi"],None)
            except Exception as e: ledger.status="stopped"; ledger.stoppedAt=oid; ledger.record(oid,"hydration-read","GET",hs["getApi"],None,note=str(e)); return {"executed":False,"stopped":True,"stoppedAt":oid,"ledger":ledger.summary()}
            herr=(hr.get("body") or {}).get("errcode") if isinstance(hr.get("body"),dict) else None
            ledger.record(oid,"hydration-read","GET",hs["getApi"],hr.get("status"),herr)
            if hr.get("status")!=200 or herr not in (0,None): ledger.status="stopped"; ledger.stoppedAt=oid; return {"executed":False,"stopped":True,"stoppedAt":oid,"ledger":ledger.summary()}
            try: body_for_send=hydrate_request_body(op,hr.get("body"))
            except Exception as e: ledger.status="stopped"; ledger.stoppedAt=oid; ledger.record(oid,"hydration-error","GET",hs["getApi"],None,note=str(e)); return {"executed":False,"stopped":True,"stoppedAt":oid,"ledger":ledger.summary()}
        try: r=transport.request_json(op["method"],op["api"],body_for_send)
        except Exception as e: ledger.status="stopped"; ledger.stoppedAt=oid; ledger.record(oid,"write",op["method"],op["api"],None,note=str(e)); return {"executed":False,"stopped":True,"stoppedAt":oid,"ledger":ledger.summary()}
        body=r.get("body") if isinstance(r,dict) else None; err=(body or {}).get("errcode") if isinstance(body,dict) else None
        ledger.record(oid,"write",op["method"],op["api"],r.get("status"),err)
        if r.get("status")!=200 or err not in (0,None): ledger.status="stopped"; ledger.stoppedAt=oid; return {"executed":False,"stopped":True,"stoppedAt":oid,"ledger":ledger.summary()}
        rb_fail=[]
        for rb in op.get("readback",[]):
            try: rr=transport.request_json("GET",rb["api"],None)
            except Exception as e: rb_fail.append(str(e)); break
            ledger.record(oid,"readback","GET",rb["api"],rr.get("status"),(rr.get("body") or {}).get("errcode") if isinstance(rr.get("body"),dict) else None)
            rb_fail.extend(check_readback(rr,rb.get("expect",[])))
        if rb_fail: ledger.status="stopped"; ledger.stoppedAt=oid; ledger.record(oid,"assertion","GET",op["api"],None,note="; ".join(rb_fail)); return {"executed":False,"stopped":True,"stoppedAt":oid,"readbackFailures":rb_fail,"ledger":ledger.summary()}
        completed.add(oid)
    ledger.status="completed"
    return {"executed":True,"stopped":False,"completedOperations":sorted(completed),"ledger":ledger.summary(),"note":"No ZIP export executed by this primitive; use export/diff function separately after authorization."}
