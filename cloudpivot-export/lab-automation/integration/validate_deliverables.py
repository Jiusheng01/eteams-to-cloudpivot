#!/usr/bin/env python3
"""Leader acceptance checker for six read-only research modules."""
import json, hashlib, re, sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[3]
LAB = ROOT / "cloudpivot-export" / "lab-automation" / "agents"
REQUIRED = {
 "01-controls": ["control-registry.json","control-property-matrix.json","control-creation-library.json","control-dependencies.json","experiment-plan.json","report.md"],
 "02-relations": ["relation-config-library.json","relation-filter-schema.json","relation-field-mapping.json","subtable-config-library.json","eteams-relation-mapping.json","experiment-plan.json","report.md"],
 "03-forms": ["form-config-library.json","form-behavior-matrix.json","formula-library.json","validation-library.json","form-dependencies.json","experiment-plan.json","report.md"],
 "04-workflows": ["workflow-config-library.json","workflow-node-schema.json","participant-mapping.json","condition-mapping.json","field-permission-mapping.json","eteams-workflow-mapping.json","experiment-plan.json","report.md"],
 "05-rules-views": ["view-config-library.json","business-rule-library.json","data-rule-library.json","calculation-rule-library.json","actionflow-library.json","automation-library.json","experiment-plan.json","report.md"],
 "06-automation": ["api-registry.json","dependency-graph.json","validation-schema.json","experiment-runner.py","report.md"],
}
ALLOWED = {"static_verified","sample_verified","save_verified","export_verified","import_verified","runtime_verified","needs_dependency","not_verified"}
SECRET_PATTERNS = [re.compile(r"(?i)authorization\s*[:=]\s*bearer\s+[A-Za-z0-9._-]{20,}"), re.compile(r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}"), re.compile(r"(?i)(?:cookie|password|access_token|refresh_token)\s*[:=]\s*[\"\x27][^\"\x27]{20,}") ]

def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024), b""): h.update(b)
    return h.hexdigest()

def collect_statuses(v, out):
    if isinstance(v, dict):
        for k,x in v.items():
            if k in ("validationStatus","validation_status","status","currentStatus") and isinstance(x,str): out.append(x)
            collect_statuses(x,out)
    elif isinstance(v,list):
        for x in v: collect_statuses(x,out)

modules=[]; all_ok=True; totals={"files":0,"json":0,"bytes":0}
for mod, req in REQUIRED.items():
    d=LAB/mod; rows=[]; missing=[]; invalid=[]; statuses=set(); warning=[]
    for name in req:
        p=d/name
        if not p.exists(): missing.append(name); continue
        st=p.stat(); r={"file":name,"bytes":st.st_size,"sha256":digest(p),"isJson":name.endswith(".json"),"validJson":None}
        totals["files"]+=1; totals["bytes"]+=st.st_size
        if name.endswith(".json"):
            try:
                j=json.loads(p.read_text(encoding="utf-8")); totals["json"]+=1; r["validJson"]=True; r["topLevelKeys"]=list(j)[:20] if isinstance(j,dict) else None; r["isNonEmpty"]=bool(j)
                collect_statuses(j,[]); tmp=[]; collect_statuses(j,tmp); statuses.update(x for x in tmp if x in ALLOWED)
            except Exception as e: invalid.append({"file":name,"error":str(e)}); r["validJson"]=False; all_ok=False
        elif name.endswith(".md"):
            r["isNonEmpty"]=bool(p.read_text(encoding="utf-8").strip())
        elif name.endswith(".py"):
            try: compile(p.read_text(encoding="utf-8"),str(p),"exec"); r["syntaxOk"]=True
            except Exception as e: r["syntaxOk"]=False; invalid.append({"file":name,"error":str(e)}); all_ok=False
        rows.append(r)
    if missing or invalid: all_ok=False
    # broad secret scan across required text files only (not binary)
    hits=[]
    for name in req:
        p=d/name
        if p.exists() and p.suffix in (".json",".md",".py"):
            t=p.read_text(encoding="utf-8",errors="ignore")
            for pat in SECRET_PATTERNS:
                if pat.search(t): hits.append(name); break
    if hits: warning.append("secret-pattern-hit: "+",".join(hits))
    modules.append({"module":mod,"workdir":str(d),"requiredCount":len(req),"required":rows,"missing":missing,"invalid":invalid,"statusesSeen":sorted(statuses),"warnings":warning,"accepted":not missing and not invalid and not hits})

out={"schemaVersion":"1.0.0","generatedAt":datetime.now(timezone.utc).isoformat(),"kind":"leader_deliverable_acceptance","accepted":all_ok,"totals":totals,"modules":modules}
print(json.dumps(out,ensure_ascii=False,indent=2))
sys.exit(0 if all_ok else 2)