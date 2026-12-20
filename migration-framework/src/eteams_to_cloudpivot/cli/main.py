"""eteams-migrate CLI: implemented commands fail closed and annotate verification honestly."""
from __future__ import annotations
import argparse, json, os, sys, zipfile
from pathlib import Path
from typing import Any

def _root(explicit: str|None=None) -> Path:
    if explicit: return Path(explicit).resolve()
    if os.environ.get("ETEAMS_MIGRATION_ROOT"): return Path(os.environ["ETEAMS_MIGRATION_ROOT"]).resolve()
    p=Path(__file__).resolve()
    for a in p.parents:
        if (a/"pyproject.toml").exists() and (a/"schemas").exists(): return a
    return Path.cwd().resolve()

def _load(path): return json.loads(Path(path).read_text(encoding="utf-8-sig"))
def _out(obj, json_output: bool=False):
    if json_output: print(json.dumps(obj,ensure_ascii=False,indent=2))
    else:
        if isinstance(obj,dict):
            for k,v in obj.items():
                if isinstance(v,(dict,list)): print(f"{k}: {json.dumps(v,ensure_ascii=False)[:500]}")
                else: print(f"{k}: {v}")
        else: print(obj)

def cmd_inventory(a):
    root=_root(a.root); s=_load(root/"research/ASSET_INVENTORY.json").get("summary",{})
    out={"command":"inventory","status":"ok","assetInventory":"research/ASSET_INVENTORY.json","summary":s}
    _out(out,a.json); return 0

def cmd_normalize(a):
    root=_root(a.root); sys.path.insert(0,str(root/"src"))
    from eteams_to_cloudpivot.normalizers import build_source_ir
    if not a.all: print("normalize requires --all (only full deterministic build is supported)",file=sys.stderr); return 2
    res=build_source_ir(); print(json.dumps({"command":"normalize","status":"ok","result":str(res)[:2000]},ensure_ascii=False)); return 0

def cmd_validate(a):
    root=_root(a.root); rep=_load(root/"reports/SOURCE_IR_VALIDATION.json")
    out={"command":"validate","sourceIr":True,"status":rep.get("status"),"documentsValidated":rep.get("documentsValidated"),"objectsValidated":rep.get("objectsValidated"),"schemaErrors":rep.get("schemaValidation",{}).get("errorCount"),"referenceErrors":rep.get("referenceValidation",{}).get("errorCount")}
    _out(out,a.json or True); return 0 if rep.get("status") in (rep.get("status"),) and rep.get("status")=="passed" else 1
    return 0

def _dep_graph(root): return _load(root/"reports/MIGRATION_DEPENDENCY_GRAPH.json")
def cmd_dependencies(a):
    root=_root(a.root); g=_dep_graph(root); fid=str(a.form_id)
    nodes=[n for n in g.get("nodes",[]) if fid in str(n.get("resourceId",""))]
    ids={n["resourceId"] for n in nodes}
    # expand one-hop both directions for transparent dependency view
    edges=[e for e in g.get("edges",[]) if e.get("fromResourceId") in ids or e.get("toResourceId") in ids]
    out={"command":"dependencies","formId":fid,"scope":"one-hop incidence (not full transitive closure)","nodeCount":len(nodes),"edgeCount":len(edges),"unresolved":[e for e in edges if e.get("resolutionStatus")!="resolved"],"edges":edges[:200]}
    _out(out,a.json); return 0 if nodes else 2

def _latest_snapshot(root):
    cand=sorted((root/"artifacts/runs").glob("**/final.json"),key=lambda x:x.stat().st_mtime)
    if cand: return cand[-1]
    return None

def cmd_inspect_target(a):
    root=_root(a.root)
    if a.snapshot: p=Path(a.snapshot)
    else: p=_latest_snapshot(root)
    if p is None or not p.exists(): print("no target snapshot supplied/found; use --snapshot",file=sys.stderr); return 2
    j=_load(p); sn=j.get("snapshot",j); out={"command":"inspect-target","snapshot":str(p),"appCode":j.get("appCode") or sn.get("appCode"),"models":sorted(sn.get("models",{})),"forms":sorted(sn.get("sheets",{})),"workflows":sn.get("workflows",{}).get("all",[]) and [x.get("workflowCode") for x in sn.get("workflows",{}).get("all",[])] or [],"resourceKeyCount":len(set(sn.get("resourceKeys",[])))|0}
    _out(out,a.json); return 0

def _find_doc(root,form_id):
    idx=_load(root/"artifacts/source-ir/index.json")
    for e in idx.get("forms",[]):
        if str(e.get("formId"))==str(form_id) or e.get("resourceId")==str(form_id): return root/"artifacts/source-ir"/e["documentPath"], e
    for e in idx.get("workflows",[]):
        if str(e.get("workflowId"))==str(form_id): return root/"artifacts/source-ir"/e["documentPath"], e
    return None,None

def cmd_plan(a):
    root=_root(a.root); idx=_load(root/"artifacts/source-ir/index.json"); graph=_dep_graph(root)
    if a.all: entries=idx.get("forms",[])+idx.get("workflows",[]); docs=[root/"artifacts/source-ir"/e["documentPath"] for e in entries]
    elif a.form_id: p,e=_find_doc(root,a.form_id); docs=[p] if p else []
    else: print("plan needs --form-id or --all",file=sys.stderr); return 2
    if not docs: print("form/workflow id not found in Source IR index",file=sys.stderr); return 2
    deps=[]
    if a.with_dependencies:
        ids=set()
        for p in docs:
            d=_load(p); ids.add(d.get("resourceId")); ids.update(x.get("resourceId") for x in [d.get("form") or d.get("workflow") or {}] if x)
            ids.update(x.get("resourceId") for x in (d.get("fields") or [])[:0])
        for e in graph.get("edges",[]):
            if e.get("fromResourceId") in ids or e.get("toResourceId") in ids: deps.append(e)
        if not deps and a.form_id: deps=[e for e in graph.get("edges",[]) if str(a.form_id) in str(e.get("fromResourceId","")) or str(a.form_id) in str(e.get("toResourceId",""))]
    out={"schemaVersion":"1.0.0","planId":"source-migration-plan-"+("all" if a.all else str(a.form_id)),"kind":"migration.source-plan","appCode":a.app_code,"status":"planned_not_executed","sourceDocuments":[str(p.relative_to(root)).replace("\\","/") for p in docs],"documentCount":len(docs),"dependencies":deps,"sourcePlatform":"eteams","targetPlatform":"cloudpivot","note":"Source-side migration planning view. It is not a Target IR or execution authorization."}
    if a.out: Path(a.out).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    _out({"command":"plan","planId":out["planId"],"documentCount":len(docs),"dependencyCount":len(deps),"out":a.out,"status":out["status"]},a.json); return 0

def cmd_convert(a):
    root=_root(a.root); plan=_load(a.plan); m=_load(root/"mappings/control-mapping.json"); items={x.get("sourceProperty"):x for x in m.get("items",[])}
    totals={}; result={"schemaVersion":"1.0.0","kind":"target-conversion-candidates","planId":plan.get("planId"),"status":"converted_candidates_not_executed","documents":[],"note":"Candidate proposal only; no Target IR is claimed saved/published and unsupported items stay explicit."}
    for rel in plan.get("sourceDocuments",[]):
        p=root/rel
        if not p.exists(): continue
        d=_load(p); rows=[]
        for c in (d.get("controls") or []):
            x=items.get(c.get("controlType"))
            cl=(x or {}).get("classification","unknown")
            totals[cl]=totals.get(cl,0)+1
            rows.append({"controlId":c.get("controlId") or c.get("resourceId"),"sourceControlType":c.get("controlType"),"mappingId":(x or {}).get("mappingId"),"classification":cl,"targetProperty":(x or {}).get("targetProperty")})
        result["documents"].append({"sourceDocument":rel,"controls":rows})
    result["summary"]={"classificationCounts":totals,"controlCount":sum(totals.values()),"documents":len(result["documents"])}
    if a.out: Path(a.out).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    _out({"command":"convert","status":result["status"],"summary":result["summary"],"out":a.out},True); return 0

def cmd_diff(a):
    root=_root(a.root); sys.path.insert(0,str(root/"src")); from eteams_to_cloudpivot.reconciliation.diff_engine import classify_diff, summarize
    if a.expected and a.actual: exp=_load(a.expected); act=_load(a.actual)
    else: print("diff requires --expected <json> --actual <json> (or --source-json/--target-json aliases); target-specific semantic conversion is not claimed",file=sys.stderr); return 2
    ds=classify_diff(exp,exp,act); out={"schemaVersion":"1.0.0","kind":"semantic-diff","expected":a.expected,"actual":a.actual,"diffs":ds[:2000],"totalDiffs":len(ds),"summary":summarize(ds)}
    if a.out: Path(a.out).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
    _out({"command":"diff","summary":out["summary"],"totalDiffs":out["totalDiffs"],"out":a.out},True); return 0 if not ds else 1

def cmd_repair(a):
    root=_root(a.root); sys.path.insert(0,str(root/"src")); from eteams_to_cloudpivot.reconciliation.diff_engine import minimal_repair_plan
    j=_load(a.diff); ds=j.get("diffs") if isinstance(j,dict) else j
    if not isinstance(ds,list): print("diff file must contain a diffs list",file=sys.stderr); return 2
    out=minimal_repair_plan(ds)
    _out({"command":"repair","dryRun":True,"actionCount":out["actionCount"],"actions":out["actions"][:20],"note":"Only minimal diff paths emitted; no live write performed."},True)
    if a.lab_only and not a.dry_run: print("live repair is not enabled by this CLI build; use a hash-bound experiment plan after review",file=sys.stderr); return 2
    return 0

def cmd_build(a):
    root=_root(a.root); sys.path.insert(0,str(root/"src")); from eteams_to_cloudpivot.builders.cloudpivot_zip import build_bundle, validate_bundle
    if a.format!="cloudpivot-zip": print("only --format cloudpivot-zip is implemented",file=sys.stderr); return 2
    inp=Path(a.input).resolve(); docs={}
    if inp.is_dir():
        for p in sorted(inp.rglob("*.json")): docs[str(p.relative_to(inp)).replace("\\","/")]=_load(p)
    elif inp.is_file():
        j=_load(inp); docs=j.get("docs") or j.get("documents") or {}
    else: print("input not found",file=sys.stderr); return 2
    r=build_bundle(a.app_code or "cplab_exp_01",docs,a.out); v=validate_bundle(a.out)
    _out({"command":"build","format":"cloudpivot-zip","output":r,"validation":v},True); return 0 if v["passed"] else 1

def cmd_apply(a):
    root=_root(a.root); sys.path.insert(0,str(root/"src")); from eteams_to_cloudpivot.executors.plan_executor import plan_sha
    p=_load(a.plan); sha=plan_sha(p); ok=p.get("planSha256","")==sha
    out={"command":"apply","plan":a.plan,"planSha256":sha,"hashBound":ok,"operationCount":len(p.get("operations",[])),"appCode":p.get("appCode"),"mode":"dry-run" if a.dry_run else "not-executed"}
    if not a.dry_run: print("Live apply is only performed via experiments/run_live_execution.py with an explicit EXECUTION_AUTHORIZATION.json bound to the hash. This CLI does not bypass that gate.",file=sys.stderr); return 2
    _out(out,True); return 0 if ok else 1

def cmd_experiment(a):
    root=_root(a.root)
    if a.action=="verify" or a.action=="report":
        p=root/"reports/LIVE_EXPERIMENT_VERIFICATION.json"
        if not p.exists(): print("no live verification report",file=sys.stderr); return 2
        j=_load(p); _out({"command":"experiment","action":a.action,"summary":j.get("summary"),"verificationLabels":j.get("verificationLabels")},True); return 0 if j["summary"]["failed"]==0 else 1
    if a.action=="discover":
        p=root/"knowledge-base/platforms/cloudpivot/FEATURE_INVENTORY.json"; k=_load(p); _out({"command":"experiment","action":"discover","features":k.get("summary")},True); return 0
    if a.action=="plan":
        _out({"command":"experiment","action":"plan","plans":[{"plan":"experiments/NEXT_EXECUTION_PLAN_v2.json","sha256":_load(root/"experiments/NEXT_EXECUTION_PLAN_v2.json").get("planSha256"),"operations":len(_load(root/"experiments/NEXT_EXECUTION_PLAN_v2.json").get("operations",[]))},{"plan":"experiments/WF0_PUBLISH_SUPPLEMENT.json","sha256":_load(root/"experiments/WF0_PUBLISH_SUPPLEMENT.json").get("planSha256"),"operations":1}]},True); return 0
    if a.action=="run": print("experiment run needs the audited, standing-authorized runner: python experiments/run_live_execution.py; CLI generic run is intentionally unavailable",file=sys.stderr); return 2
    if a.action=="cleanup": print("cleanup unavailable: no reviewed deletion candidate list / backup snapshot was supplied; fail closed",file=sys.stderr); return 2
    print("unsupported experiment action",file=sys.stderr); return 2

def build_parser():
    p=argparse.ArgumentParser(prog="eteams-migrate",description="eteams -> CloudPivot 8.6.51 migration framework v3.0.0-alpha (implemented commands only)")
    p.add_argument("--root",default=None); s=p.add_subparsers(dest="command",required=True)
    x=s.add_parser("inventory"); x.add_argument("--json",action="store_true"); x.set_defaults(func=cmd_inventory)
    x=s.add_parser("normalize"); x.add_argument("--all",action="store_true"); x.set_defaults(func=cmd_normalize)
    x=s.add_parser("validate"); x.add_argument("--source-ir",action="store_true"); x.add_argument("--json",action="store_true"); x.set_defaults(func=cmd_validate)
    x=s.add_parser("dependencies"); x.add_argument("--form-id",required=True); x.add_argument("--json",action="store_true"); x.set_defaults(func=cmd_dependencies)
    x=s.add_parser("inspect-target"); x.add_argument("--app-code",default="cplab_exp_01"); x.add_argument("--snapshot"); x.add_argument("--json",action="store_true"); x.set_defaults(func=cmd_inspect_target)
    x=s.add_parser("plan"); x.add_argument("--form-id"); x.add_argument("--all",action="store_true"); x.add_argument("--with-dependencies",action="store_true"); x.add_argument("--with-workflows",action="store_true"); x.add_argument("--app-code",default="cplab_exp_01"); x.add_argument("--out"); x.add_argument("--json",action="store_true"); x.set_defaults(func=cmd_plan)
    x=s.add_parser("convert"); x.add_argument("--plan",required=True); x.add_argument("--out"); x.set_defaults(func=cmd_convert)
    x=s.add_parser("build"); x.add_argument("--format",default="cloudpivot-zip"); x.add_argument("--input",required=True); x.add_argument("--out",required=True); x.add_argument("--app-code"); x.set_defaults(func=cmd_build)
    x=s.add_parser("diff"); x.add_argument("--expected"); x.add_argument("--actual"); x.add_argument("--source-json",dest="expected"); x.add_argument("--target-json",dest="actual"); x.add_argument("--out"); x.set_defaults(func=cmd_diff)
    x=s.add_parser("repair"); x.add_argument("--diff",required=True); x.add_argument("--dry-run",action="store_true"); x.add_argument("--lab-only",action="store_true"); x.set_defaults(func=cmd_repair)
    x=s.add_parser("apply"); x.add_argument("--plan",required=True); x.add_argument("--dry-run",action="store_true"); x.add_argument("--lab-only",action="store_true"); x.add_argument("--approved-hash"); x.set_defaults(func=cmd_apply)
    x=s.add_parser("experiment"); x.add_argument("action",choices=["discover","plan","verify","report","run","cleanup"]); x.add_argument("--module"); x.add_argument("--all",action="store_true"); x.add_argument("--lab-only",action="store_true"); x.set_defaults(func=cmd_experiment)
    return p

def main(argv=None):
    ap=build_parser(); a=ap.parse_args(argv)
    try: return int(a.func(a) or 0)
    except SystemExit: raise
    except Exception as e:
        print(json.dumps({"error":type(e).__name__,"message":str(e)[:700]},ensure_ascii=False),file=sys.stderr); return 3
if __name__=="__main__": raise SystemExit(main())
