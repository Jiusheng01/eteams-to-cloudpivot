import contextlib, io, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from eteams_to_cloudpivot.cli.main import main
cases=[["inventory","--json"],["validate","--source-ir","--json"],["inspect-target","--snapshot",str(ROOT/"artifacts/runs/RUN-20261219-0004-V2-REL/final.json")],["plan","--form-id","7962678682880711187","--with-dependencies","--json"],["apply","--plan",str(ROOT/"experiments/NEXT_EXECUTION_PLAN_v2.json"),"--dry-run"],["experiment","verify"],["experiment","discover"],["experiment","plan"]]
results=[]
for args in cases:
    out=io.StringIO(); err=io.StringIO()
    try:
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err): rc=main(args)
    except Exception as e: rc=99; err.write(str(e))
    results.append({"args":args,"rc":rc,"stdoutPrefix":out.getvalue()[:160],"stderrPrefix":err.getvalue()[:160]})
print(json.dumps(results,ensure_ascii=False,indent=2))
