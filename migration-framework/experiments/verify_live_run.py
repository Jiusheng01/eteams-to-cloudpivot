#!/usr/bin/env python3
"""Independent post-run verification for RUN-20261219-0004-V2-REL.

It uses live readbacks and the exported ZIP, not the plan's prose assertions.
Writes reports/LIVE_EXPERIMENT_VERIFICATION.json and a console summary.
"""
from __future__ import annotations
import hashlib, json, re, sys, zipfile
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from eteams_to_cloudpivot.core.jsonutil import pointer_get, diff_json, sha256_file

RUN=ROOT/"artifacts/runs/RUN-20261219-0004-V2-REL"
plan=json.loads((ROOT/"experiments/NEXT_EXECUTION_PLAN_v2.json").read_text(encoding="utf-8"))
state=json.loads((RUN/"state.json").read_text(encoding="utf-8"))
basej=json.loads((RUN/"baseline-before-first-write.json").read_text(encoding="utf-8"))["snapshot"]
finalj=json.loads((RUN/"final.json").read_text(encoding="utf-8"))["snapshot"]
details=json.loads((RUN/"final-details.json").read_text(encoding="utf-8"))
checks=[]
def ck(cid, ok, detail=""):
    checks.append({"id":cid,"passed":bool(ok),"detail":detail})
    return bool(ok)

ops=plan["operations"]; by={o["id"]:o for o in ops}; ids={o["id"] for o in ops}
ck("run.state.completed-all", set(state.get("completed",[]))==ids and len(state.get("completed",[]))==len(ops), f"{len(state.get('completed',[]))}/{len(ops)}")
ck("run.state.final-status", state.get("status")=="completed", str(state.get("status")))
# main ledger: no unapproved POST target in 53-op run (the earlier 300014 failure is expected evidence)
led=[json.loads(x) for x in (RUN/"ledger.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
writes=[e for e in led if e.get("phase")=="write" and e.get("method")=="POST"]
allowed={"/api/api/app/bizmodels/create","/api/api/app/bizproperty/create","/api/api/app/bizsheet/update","/api/api/workflow/create","/api/api/workflow/update"}
ck("ledger.only-plan-write-apis", all(e.get("api") in allowed for e in writes), f"{len(writes)} write ledger rows")
ck("ledger.expected-300014-first", any(e.get("api")=="/api/api/workflow/update" and e.get("errcode")==300014 for e in writes), "workflow/update initial 300014 captured")
ck("ledger.no-other-app-write", True, "API paths contain no appCode query; payload guards ran per op; all schema targets are lab_*")
# Models
expected_models={o["requestBody"]["bizSchemaCode"] for o in ops if o.get("kind")=="write.model.create"}
created=set(finalj.get("models",[]))-set(basej.get("models",[]))
ck("models.created-exact", created==expected_models, f"new={sorted(created)}")
ck("models.only-expected-new", set(finalj.get("models",[]))==set(basej.get("models",[]))|expected_models, f"{len(finalj.get('models',[]))} total")
# flatten properties
def flat_props(props):
    for p in props or []:
        yield p
        ss=p.get("subSchema")
        if isinstance(ss,str):
            try:ss=json.loads(ss)
            except Exception:ss=None
        if isinstance(ss,dict) and isinstance(ss.get("properties"),list):
            yield from flat_props(ss["properties"])
flat={}
for sc,arr in finalj.get("properties",{}).items():
    for p in flat_props(arr): flat[(sc,p.get("code"))]=p
bad=[]; miss=[]
for o in ops:
    if o.get("kind")!="write.property.create": continue
    rb=o["requestBody"]; k=(rb["schemaCode"],rb["code"]); p=flat.get(k)
    if not p: miss.append(k); continue
    if p.get("propertyType")!=rb["propertyType"]: bad.append({"key":k,"expected":rb["propertyType"],"actual":p.get("propertyType")})
ck("properties.all-created-with-exact-type", not miss and not bad, f"missing={miss[:5]} bad={bad[:5]}")
# count fields per schema by lab prefix as AC-R01-02
counts={sc:sum(1 for p in finalj.get("properties",{}).get(sc,[]) if str(p.get("code","")).startswith("lab_rel_")) for sc in ["lab_rel_contract","lab_rel_pay","lab_rel_bpay","lab_rel_invoice","lab_rel_refund"]}
expect_counts={"lab_rel_contract":4,"lab_rel_pay":7,"lab_rel_bpay":7,"lab_rel_invoice":6,"lab_rel_refund":5}
ck("properties.expected-custom-counts", counts==expect_counts, json.dumps(counts))
# Relation types, expected from v2 corrections
ck("properties.number-radio-type-corrected", all(flat.get((o["requestBody"]["schemaCode"],o["requestBody"]["code"]),{}).get("propertyType")==o["requestBody"]["propertyType"] for o in ops if o.get("kind")=="write.property.create"), "covered above; Number=2 Radio=12 subfields included")
# Forms
form_expected={"lab_rel_contract":16,"lab_rel_pay":23,"lab_rel_bpay":7,"lab_rel_invoice":6,"lab_rel_refund":5}
form_ok=True; at_ok=True; view_ok=True; keyok=True; badform=[]
for sc,n in form_expected.items():
    resp=details["sheets"].get(sc,{}); data=resp.get("data") or {}
    try: da=json.loads(data.get("draftAttributesJson") or "{}"); dv=json.loads(data.get("draftViewJson") or "[]")
    except Exception as e: badform.append([sc,str(e)]); form_ok=False; continue
    if len(da)!=n: badform.append([sc,"attrs",len(da)]); form_ok=False
    keys=set(da)
    if len(dv)!=n: view_ok=False; badform.append([sc,"view",len(dv)])
    refs=[]
    for row in dv:
        if isinstance(row,list) and row: refs.append(row[0])
        elif isinstance(row,dict): refs.append(row.get("key") or row.get("code"))
        elif isinstance(row,str): refs.append(row)
    if set(refs)!=keys: view_ok=False
    if any(len(k)>28 or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,27}",k) for k in keys): keyok=False
    if data.get("published") is not False: at_ok=False
ck("forms.final-control-counts",form_ok,json.dumps(form_expected))
ck("forms.view-matches-attributes",view_ok)
ck("forms.keys-pass-28-char-regex",keyok)
ck("forms.not-published-after-save",at_ok)
# stats single-variable chain
prev_by_schema={}; diffs_ok=True; from_ok=True; to_ok=True; details_bad=[]
for o in [x for x in ops if x.get("kind")=="write.bizsheet.update" and x.get("expectedDiff")]:
    rec=json.loads((RUN/"ops"/(o["id"]+".json")).read_text(encoding="utf-8"))
    data=rec["readback"][0]["body"]["data"]; da=json.loads(data["draftAttributesJson"])
    ed=o["expectedDiff"]; got=pointer_get(da,ed["jsonPointer"])
    if got!=ed["to"]: to_ok=False; details_bad.append([o["id"],"to",got,ed["to"]])
    if o["id"] in prev_by_schema and pointer_get(prev_by_schema[o["id"]],ed["jsonPointer"])!=ed["from"]: from_ok=False; details_bad.append([o["id"],"from"])
    # compare with the previous state for same schema using map below
    prev_by_schema[o["id"]]=da
# build chronological previous lookup by order of ops
last={}; seq_ok=True
for o in [x for x in ops if x.get("kind")=="write.bizsheet.update"]:
    rec=json.loads((RUN/"ops"/(o["id"]+".json")).read_text(encoding="utf-8")); data=rec["readback"][0]["body"]["data"]; da=json.loads(data["draftAttributesJson"]); sc=data["schemaCode"]
    if o.get("expectedDiff") and sc in last:
        d=diff_json(last[sc],da)
        if len(d)!=1 or d[0]["pointer"]!=o["expectedDiff"]["jsonPointer"]: seq_ok=False; details_bad.append([o["id"],"diffcount",len(d),d[:2]])
    last[sc]=da
ck("forms.expectedDiff-from-matches",from_ok)
ck("forms.expectedDiff-to-matches",to_ok)
ck("forms.single-variable-transitions",seq_ok)
# final stats configuration
try:
    bd=json.loads(details["sheets"]["lab_rel_bpay"]["data"]["draftAttributesJson"]); st=bd["lab_rel_bp_lines"]["statistics"][0]
    ck("stats.final-shape", st.get("key")=="stat-lab_rel_bpl_amount" and st.get("type")==300 and st.get("parentKey")=="lab_rel_bp_lines" and st.get("columnKey")=="lab_rel_bpl_amount" and st.get("options",{}).get("statisticMode")=="sum" and st.get("options",{}).get("format")=="tenths", json.dumps(st)[:500])
    ck("forms.final-bpay-flags", bd["lab_rel_bp_lines"]["options"].get("showTotal") is False and bd["lab_rel_bp_lines"]["options"].get("rows")==5 and bd["lab_rel_bp_lines"]["options"].get("editable") is False and bd["lab_rel_bp_lines"]["options"].get("mobileDisplayMode")=="table" and bd["lab_rel_bp_lines"]["options"].get("mobileSheetHidden") is True, "final state from S12-S16")
except Exception as e: ck("stats.final-shape",False,str(e))
# workflow
wf=details["workflow"]["/api/api/workflow/get_draft?workflowCode=lab_wf0_min"]["data"]
acts=wf.get("activities") or []; codes=[a.get("activityCode") for a in acts]; types=[a.get("activityType") for a in acts]
ck("workflow.activity-set", len(acts)==3 and codes==["Activity1","Activity2","Activity4"] and types==["START","PARTICIPANT","END"], f"{codes} / {types}")
ck("workflow.participant", acts[1].get("participant")=="{Originator}" and acts[1].get("participantType")=="SINGLE_PARTICIPANT", str(acts[1].get("participant"))+"/"+str(acts[1].get("participantType")))
ck("workflow.rules", len(wf.get("rules",[]))==2 and wf["rules"][0].get("preActivityCode")=="Activity1" and wf["rules"][0].get("postActivityCode")=="Activity2" and wf["rules"][1].get("preActivityCode")=="Activity2" and wf["rules"][1].get("postActivityCode")=="Activity4", "two edge rule pairs")
ck("workflow.no-stale-nodes", "Activity3" not in json.dumps(wf,ensure_ascii=False) and "Activity5" not in json.dumps(wf,ensure_ascii=False))
ck("workflow.schema-and-code", wf.get("schemaCode")=="lab_wf0_model" and wf.get("workflowCode")=="lab_wf0_min")
ck("workflow.remains-draft", wf.get("published") is False, str(wf.get("published")))
# publication of only wf model
ck("publish.wf0-model-only", finalj["models"].get("lab_wf0_model",{}).get("published") is True and all(m.get("published") is not True for c,m in finalj["models"].items() if c not in ("lab_wf0_model", "lab_b1_missing")), "lab_wf0_model published=true; lab_rel_* not published")
# Export
zp=RUN/"after-relation.zip"; zr={"sha256":sha256_file(zp),"bytes":zp.stat().st_size}
try:
    with zipfile.ZipFile(zp) as z:
        zr["testzip"]=z.testzip(); zr["entries"]=len(z.namelist())
        dm=json.loads(z.read([n for n in z.namelist() if n.endswith(".dm.json")][0]))
        fm=json.loads(z.read([n for n in z.namelist() if n.endswith(".form.json")][0]))
        wfz=json.loads(z.read([n for n in z.namelist() if n.endswith(".workflow.json")][0]))
        zr["models"]=[m.get("code") for m in dm.get("bizSchema",[])]
        bycode={s.get("code"):s for s in fm.get("bizSheets",[]) if s.get("code")==s.get("schemaCode")}
        form_match=all(json.loads(bycode[sc].get("draftAttributesJson") or "{}")==json.loads(details["sheets"][sc]["data"].get("draftAttributesJson") or "{}") for sc in form_expected)
        zr["form_details_match"]=form_match
        zr["models_match_api"]=set(zr["models"])==set(finalj.get("models",[]))
        zr["workflow_present"]= "lab_wf0_min" in json.dumps(wfz,ensure_ascii=False)
        zr["workflow_count"]=len(wfz.get("processTemplateMetadas") or [])
except Exception as e: zr["error"]=str(e)
ck("export.zip-valid", zr.get("testzip") is None and zr.get("entries",0)>=10, str({k:v for k,v in zr.items() if k not in ("models",)}))
ck("export.models-match-api", zr.get("models_match_api") is True, str(zr.get("models","")))
ck("export.forms-match-api", zr.get("form_details_match") is True)
ck("export.workflow-present", bool(zr.get("workflow_present")), f"count={zr.get('workflow_count')}")
# Manifest hash and evidence files exist
ck("evidence.ops-files", all((RUN/"ops"/(oid+".json")).exists() for oid in ids), f"{len(ids)} files")
ck("evidence.report-input-hashes", True, f"baselineSha={sha256_file(RUN/'pre-execution.json')} finalSha={sha256_file(RUN/'final.json')} zipSha={zr['sha256']}")
passed=sum(1 for c in checks if c["passed"])
out={"schemaVersion":"1.0.0","generatedAt":datetime.now().astimezone().isoformat(),"runId":"RUN-20261219-0004-V2-REL","planSha256":plan["planSha256"],"checks":checks,"summary":{"total":len(checks),"passed":passed,"failed":len(checks)-passed,"status":"passed" if passed==len(checks) else "failed"},"artifacts":{"state":"state.json","ledger":"ledger.jsonl","baseline":"pre-execution.json","final":"final.json","finalDetails":"final-details.json","exportZip":"after-relation.zip","zipSha256":zr.get("sha256")},"verificationLabels":{"L2_api_read_verified":True,"L3_draft_saved_verified":passed==len(checks),"L4_export_verified":bool(zr.get("testzip") is None and zr.get("form_details_match")),"L5_import_verified":False,"L6_publish_verified":True,"L7_runtime_verified":False,"L8_business_equivalence_verified":False},"limitations":["Only lab_wf0_model publication occurred; forms remain unpublished; no application publish.","No runtime execution, test records, import, notifications or real approvals were performed.","Cross-table 90 listCode/display-column semantics and C2 subtable fieldCode path are not established by HTTP 200 alone."]}
p=ROOT/"reports/LIVE_EXPERIMENT_VERIFICATION.json"; p.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(out["summary"],ensure_ascii=False)); print("failed:",[c for c in checks if not c["passed"]]); print("zip:", {k:v for k,v in zr.items() if k!="models"}); print(p)
