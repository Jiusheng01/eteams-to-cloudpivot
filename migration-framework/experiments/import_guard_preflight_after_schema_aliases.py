import json,sys
from pathlib import Path
ROOT=Path("migration-framework").resolve(); sys.path.insert(0,str(ROOT/"src"))
from eteams_to_cloudpivot.security import SecurityGate
LAB="cplab_exp_01"; NS="lab0"
snap=json.loads((ROOT/"artifacts/runs/RUN-20261219-APP-PUBLISH/after-success.json").read_text(encoding="utf-8"))["snapshot"]
rows=[]
for c in snap.get("models",{}): rows.append({"appCode":LAB,"namespace":NS,"schemaCode":c,"resourceType":"model","resourceId":c})
for sc,arr in snap.get("properties",{}).items():
 for p in arr:
  if p.get("code"): rows.append({"appCode":LAB,"namespace":NS,"schemaCode":sc,"resourceType":"property","resourceId":p["code"]})
  ss=p.get("subSchema")
  if isinstance(ss,dict):
   for c in ss.get("properties") or []:
    if c.get("code"): rows.append({"appCode":LAB,"namespace":NS,"schemaCode":sc,"resourceType":"property","resourceId":c["code"]})
for sc,arr in snap.get("sheets",{}).items(): rows.append({"appCode":LAB,"namespace":NS,"schemaCode":sc,"resourceType":"form","resourceId":"form:"+sc})
for w in snap.get("workflows",{}).get("all",[]):
 c=w.get("workflowCode") or w.get("code")
 if c: rows.append({"appCode":LAB,"namespace":NS,"schemaCode":w.get("schemaCode") or "","resourceType":"workflow","resourceId":"workflow:"+c})
for alias in ["lab_rel_bp_lines","lab_f_sheet","a_1"]:
 rows.append({"appCode":LAB,"namespace":NS,"schemaCode":alias,"resourceType":"subtable_schema_alias","resourceId":alias})
gate=SecurityGate.from_policy_file(ROOT/"security_policy.example.json")
zip=ROOT/"artifacts/runs/RUN-20261219-APP-PUBLISH/after-app-publish.zip"
outs={}
for cp in ["fail_on_conflict","skip_existing"]:
 d=gate.check_import(zip,target_app_code=LAB,target_namespace=NS,ledger=rows,ledger_complete=True,conflict_policy=cp,overwrite_policy="deny",dry_run=False,lab_only=True)
 outs[cp]={"allowed":bool(d.allowed),"codes":list(d.codes),"reasons":list(d.reasons)[:20],"failed":[c.code for c in d.checks if not c.passed][:50]}
 print(cp,d.allowed,d.codes[:10],len([c for c in d.checks if not c.passed]))
Path("migration-framework/reports/IMPORT_GUARD_PREFLIGHT_AFTER_SCHEMA_ALIAS_FIX.json").write_text(json.dumps({"schemaVersion":"1.0.0","zip":"artifacts/runs/RUN-20261219-APP-PUBLISH/after-app-publish.zip","ledgerRows":len(rows),"results":outs,"note":"Offline ImportGuard preflight only; no platform import executed."},ensure_ascii=False,indent=2),encoding="utf-8")
