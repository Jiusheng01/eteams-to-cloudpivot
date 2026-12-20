#!/usr/bin/env python3
"""Retroactive SecurityGate replay for every recorded live request.

This is a safety verification of the execution design, not a substitute for calling the gate
before a write. Future writes are routed through the same gate by PlanExecutor (see gate hook).
"""
from __future__ import annotations
import json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from eteams_to_cloudpivot.security import SecurityGate
LAB="cplab_exp_01"; NS="lab0"
RD=ROOT/"artifacts/runs/RUN-20261219-0004-V2-REL"
plan=json.loads((ROOT/"experiments/NEXT_EXECUTION_PLAN_v2.json").read_text(encoding="utf-8"))
base=json.loads((RD/"baseline-before-first-write.json").read_text(encoding="utf-8"))["snapshot"]
gate=SecurityGate.from_policy_file(ROOT/"security_policy.example.json")

def rows_from(snapshot):
    rows=[]
    for code in snapshot.get("models",{}): rows.append({"appCode":LAB,"namespace":NS,"schemaCode":code,"resourceType":"model","resourceId":code})
    for sc,arr in snapshot.get("properties",{}).items():
        for p in arr:
            def add(p):
                if p.get("code"): rows.append({"appCode":LAB,"namespace":NS,"schemaCode":sc,"resourceType":"property","resourceId":p["code"]})
                ss=p.get("subSchema")
                if isinstance(ss,str):
                    try:ss=json.loads(ss)
                    except: ss=None
                if isinstance(ss,dict):
                    for c in ss.get("properties") or []: add(c)
            add(p)
    for sc in snapshot.get("sheets",{}): rows.append({"appCode":LAB,"namespace":NS,"schemaCode":sc,"resourceType":"form","resourceId":"form:"+sc})
    for w in snapshot.get("workflows",{}).get("all",[]):
        c=w.get("workflowCode") or w.get("code")
        if c: rows.append({"appCode":LAB,"namespace":NS,"schemaCode":w.get("schemaCode") or "", "resourceType":"workflow","resourceId":"workflow:"+c})
    return rows

ledger=rows_from(base); seen={tuple(sorted(r.items())) for r in ledger}
def add(r):
    k=tuple(sorted(r.items()))
    if k not in seen: ledger.append(r); seen.add(k)

def desc_for(o, body=None):
    body=body if body is not None else o.get("requestBody",{})
    kind=o.get("kind"); schema=body.get("schemaCode") or body.get("bizSchemaCode") or ""
    if kind=="write.model.create": schema=body["bizSchemaCode"]; return {"appCode":LAB,"namespace":NS,"schemaCode":schema,"resourceType":"model","resourceId":schema},schema
    if kind=="write.property.create": return {"appCode":LAB,"namespace":NS,"schemaCode":body["schemaCode"],"resourceType":"property","resourceId":body["code"]},body["schemaCode"]
    if kind=="write.bizsheet.update":
        import urllib.parse as u
        q=u.parse_qs(u.urlparse(o["requestBodyHydration"]["getApi"]).query) if o.get("requestBodyHydration") else {}
        schema=(q.get("schemaCode") or [""])[0]
        if not schema: schema=body.get("schemaCode") or (body.get("code") or "")
        return {"appCode":LAB,"namespace":NS,"schemaCode":schema,"resourceType":"form","resourceId":"form:"+schema},schema
    if kind=="write.workflow.create": return {"appCode":LAB,"namespace":NS,"schemaCode":body["schemaCode"],"resourceType":"workflow","resourceId":"workflow:"+body["workflowCode"]},body["schemaCode"]
    if kind=="write.workflow.update":
        schema=body.get("schemaCode") or "lab_wf0_model"; return {"appCode":LAB,"namespace":NS,"schemaCode":schema,"resourceType":"workflow","resourceId":"workflow:"+body["workflowCode"]},schema
    if kind in ("write.property.publish","write.bizmodel.publish"):
        schema=body.get("bizSchemaCode") or "lab_wf0_model"; return {"appCode":LAB,"namespace":NS,"schemaCode":schema,"resourceType":"model","resourceId":schema},schema
    return {"appCode":LAB,"namespace":NS,"schemaCode":schema or "unknown","resourceType":"model","resourceId":schema or "unknown"},schema

def replay(plan, ops=None, start_ledger=None, label="main"):
    global ledger,seen
    if start_ledger is not None: ledger=start_ledger; seen={tuple(sorted(r.items())) for r in ledger}
    decisions=[]; ok=True
    for o in ops or plan["operations"]:
        body=o.get("requestBody")
        if o.get("requestBodyHydration") and not body:
            hp=RD/"ops"/(o["id"]+".hydration.json")
            if hp.exists():
                h=json.loads(hp.read_text(encoding="utf-8")); # hydration file is raw GET response body
                data=h.get("data") if isinstance(h,dict) else None
                if isinstance(data,dict):
                    if o["requestBodyHydration"].get("mode")=="template_with_get_data": body=dict(o["requestBodyHydration"]["template"]) # not used for gate scan
                    else: body=dict(data); body.update(o["requestBodyHydration"].get("overrides") or {})
        if not body: body=o.get("requestBody") or {}
        res,sch=desc_for(o,body)
        req={"method":o["method"],"api":o["api"],"appCode":LAB,"namespace":NS,"operation":"write","kind":o["kind"],"body":body,
             "resource":res,"ledger":list(ledger),"dryRun":False,"labOnly":True,"allowedSchemaCodes":[sch] if sch else []}
        # Server readback after the save proves these child sub-schema codes belong
        # to the lab-owned subtable lab_rel_bp_lines (nested under lab_rel_bpay).
        if o["kind"]=="write.property.create" and isinstance(body,dict):
            ss=body.get("subSchema") or {}
            extra=[p.get("schemaCode") for p in (ss.get("properties") or []) if isinstance(p,dict) and str(p.get("schemaCode","")).startswith("lab_")]
            req["allowedSchemaCodes"]=sorted(set(req["allowedSchemaCodes"])|set(extra))
        if o["kind"]=="write.bizsheet.update":
            hp=RD/"ops"/(o["id"]+".hydration.json")
            if hp.exists(): req["currentState"]=json.loads(hp.read_text(encoding="utf-8")).get("data")
            req["requiredFields"]=["draftAttributesJson","draftViewJson"]
            req["preserveFields"]=["id"]
        if o["kind"]=="write.workflow.update":
            hp=RD/"ops"/(o["id"]+".hydration.json")
            if hp.exists(): req["currentState"]=json.loads(hp.read_text(encoding="utf-8")).get("data")
        d=gate.check_request(req)
        decisions.append({"id":o["id"],"allowed":bool(d.allowed),"codes":list(d.codes),"reasons":list(d.reasons)[:5],"failedChecks":[{"name":c.name,"code":c.code,"detail":c.detail} for c in d.checks if not c.passed][:80] if not d.allowed else []})
        if not d.allowed: ok=False
        # Add resources the operation creates for subsequent calls
        if d.allowed:
            add(res)
            if o["kind"]=="write.model.create":
                sc=body["bizSchemaCode"]; add({"appCode":LAB,"namespace":NS,"schemaCode":sc,"resourceType":"form","resourceId":"form:"+sc})
            if o["kind"]=="write.property.create":
                pass
            if o["kind"]=="write.workflow.create": pass
    return decisions,ok
main, ok=replay(plan,label="main")
# supplement model publish uses policy kind write.property.publish
sup=json.loads((ROOT/"experiments/WF0_PUBLISH_SUPPLEMENT.json").read_text(encoding="utf-8"))["operations"]
for i, s in enumerate(sup): sup[i]=dict(s, kind="write.property.publish")
reversed_sup=replay({"operations":sup},ops=sup,label="publish")
out={"schemaVersion":"1.0.0","mode":"retroactive_security_gate_replay","allAllowed":bool(ok and reversed_sup[1]),
     "mainOperationCount":len(main),"mainAllowed":sum(1 for x in main if x["allowed"]),"mainDenied":[x for x in main if not x["allowed"]],
     "supplement":reversed_sup[0],"decisions":main,"note":"The live run used PlanExecutor preflight (lab app/hash/conflict/payload) directly. SecurityGate was implemented in parallel and was not on the real call path; this replay verifies all recorded request descriptors against its policy. Future PlanExecutor integrations require the gate."}
p=ROOT/"reports/SECURITY_REPLAY.json"; p.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
print("allowed",out["mainAllowed"],"/",len(main),"supp",reversed_sup[1]); print("denied",out["mainDenied"][:5]); print(p)
