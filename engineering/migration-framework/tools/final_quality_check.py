import json, hashlib, zipfile, tomllib
from pathlib import Path
R=Path(__file__).resolve().parents[1]
errs=[]; n=0
for p in R.rglob("*.json"):
    if any(part in ("_work","_build","_tmp",".pip-tmp",".pkgtest") for part in p.parts): continue
    try: json.loads(p.read_text(encoding="utf-8-sig")); n+=1
    except Exception as e: errs.append(str(p)+": "+str(e))
req=["schemas/source-ir-v3.schema.json","schemas/target-ir.schema.json","mappings/control-mapping.json","mappings/formula-mapping.json","reports/FINAL_REPORT.md","reports/CAPABILITY_MATRIX.json","reports/FEATURE_COVERAGE.json","reports/MIGRATION_READINESS_MATRIX.json","reports/TEST_REPORT.json","reports/UNSUPPORTED_FEATURES.md","reports/LIVE_EXPERIMENT_VERIFICATION.json","reports/SOURCE_IR_VALIDATION.json","reports/SOURCE_COVERAGE.md","reports/MIGRATION_DEPENDENCY_GRAPH.json","reports/UNRESOLVED_DEPENDENCIES.json","reports/FORMULA_COVERAGE.json","reports/UNSUPPORTED_FORMULAS.json","knowledge-base/platforms/cloudpivot/FEATURE_INVENTORY.json","research/ASSET_INVENTORY.json","research/ASSET_INVENTORY.md","research/EXISTING_CAPABILITY_AUDIT.md","research/RESEARCH_GAPS.json","experiments/NEXT_EXECUTION_PLAN_v2.json","experiments/PLAN_VALIDATION.json","artifacts/source-ir/index.json","artifacts/source-ir/manifest.json","EVIDENCE_INDEX.json","VALIDATION_MATRIX.json","EXPERIMENT_LEDGER.json","FEATURE_TEST_MATRIX.json"]
missing=[x for x in req if not (R/x).exists()]
mp=tomllib.loads((R/"pyproject.toml").read_text(encoding="utf-8"))
dm=json.loads((R/"reports/DELIVERY_MANIFEST.json").read_text(encoding="utf-8"))
for k in ("general","privateEvidence"):
    p=Path(dm[k]["path"]); h=hashlib.sha256(p.read_bytes()).hexdigest(); print(k,p.name,p.stat().st_size,h==dm[k]["sha256"],zipfile.ZipFile(p).testzip())
print("json_parsed",n,"json_errors",len(errs),"missing",missing,"pyproject_name",mp["project"]["name"])
if errs: print(errs[:5])
