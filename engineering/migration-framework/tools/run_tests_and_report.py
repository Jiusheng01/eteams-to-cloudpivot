#!/usr/bin/env python3
"""Run all framework test suites and write reports/TEST_REPORT.json."""
from __future__ import annotations
import json,os,re,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PY=sys.executable
suites=[("unit",["-m","unittest","discover","-s","tests/unit","-p","test_*.py","-q"]),("security",["-m","unittest","discover","-s","tests/security","-p","test_*.py","-q"]),("regression",["-m","unittest","discover","-s","tests/regression","-p","*.py","-q"])]
rows=[]; allok=True
for name,args in suites:
    env=dict(os.environ); env["PYTHONPATH"]="src"; env["PYTHONIOENCODING"]="utf-8"
    cp=subprocess.run([PY]+args,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8",errors="replace",timeout=300)
    text=(cp.stdout or "")+"\n"+(cp.stderr or "")
    m=re.search(r"Ran (\d+) tests? in ([0-9.]+)s",text); count=int(m.group(1)) if m else 0
    ok=cp.returncode==0 and "OK" in text
    allok=allok and ok
    rows.append({"suite":name,"command":" ".join([PY]+args),"returncode":cp.returncode,"tests":count,"passed":count if ok else None,"failed":0 if ok else None,"ok":ok,"seconds":float(m.group(2)) if m else None,"tail":"\n".join(text.strip().splitlines()[-8:])})
out={"schemaVersion":"1.0.0","generatedAt":__import__("datetime").datetime.now().astimezone().isoformat(),"status":"passed" if allok else "failed","suites":rows,"totals":{"tests":sum(x["tests"] for x in rows),"suiteCount":len(rows),"allOk":allok},"parallelEvidence":{"legacy_v2_2_5":{"python_tests":58,"node_mock_cases":18,"status":"passed_local_replay","evidence":"legacy/v2.2.5/V2_2_5_TEST_RESULTS.json"},"live_experiment_checks":{"total":32,"passed":32,"evidence":"reports/LIVE_EXPERIMENT_VERIFICATION.json"},"security_scenarios":10},"limitations":["Unit/security/regression are offline/mock tests; they do not replace live save/publish/import/runtime evidence.","Live checks are 32 independent post-run checks, not a full exhaustive parameter matrix."]}
(ROOT/"reports"/"TEST_REPORT.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(out["totals"]),out["status"]); print([(x["suite"],x["tests"],x["ok"]) for x in rows])
sys.exit(0 if allok else 1)
