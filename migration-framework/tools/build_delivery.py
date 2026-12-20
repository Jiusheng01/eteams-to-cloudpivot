#!/usr/bin/env python3
"""Build safe general framework package and private evidence archive."""
from __future__ import annotations
import hashlib, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; WS=ROOT.parent
OUT=WS/"eteams-to-cloudpivot-v3.0.0-alpha.zip"; PRIV=WS/"eteams-to-cloudpivot-v3.0.0-alpha-private-evidence.zip"
PRIVATE_PREFIXES=("artifacts/source-ir/","artifacts/runs/","research/","legacy/v2.2.5/_tmp/")
EXCLUDE_PARTS={"__pycache__","_work","_build","_tmp",".venv","dist",".pip-tmp",".pkgtest",".pytest_cache",".mypy_cache"}
def excluded(rel):
    if rel == "reports/DELIVERY_MANIFEST.json": return True
    if any(rel.startswith(x) for x in PRIVATE_PREFIXES): return True
    if any(part in EXCLUDE_PARTS for part in rel.split("/")): return True
    if rel.endswith(".pyc") or any(part.endswith(".egg-info") for part in rel.split("/")): return True
    return False
def add(z, p, arc):
    zi=zipfile.ZipInfo(arc,date_time=(2026,1,1,0,0,0)); zi.compress_type=zipfile.ZIP_DEFLATED; zi.external_attr=0o644<<16
    with p.open("rb") as f: z.writestr(zi,f.read())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
files=sorted(p for p in ROOT.rglob("*") if p.is_file() and not excluded(p.relative_to(ROOT).as_posix()))
with zipfile.ZipFile(OUT,"w",zipfile.ZIP_DEFLATED) as z:
    for p in files: add(z,p,"eteams-to-cloudpivot-v3.0.0-alpha/"+p.relative_to(ROOT).as_posix())
    addreadme=("eteams-to-cloudpivot v3.0.0-alpha\n\nGeneral distribution excludes private eteams config evidence "
               "(artifacts/source-ir, artifacts/runs, research) which is in the separate private-evidence archive.\n"
               "See README.md, reports/FINAL_REPORT.md, reports/UNSUPPORTED_FEATURES.md.\n"
               "This package is alpha: no import, runtime or business-equivalence verification.\n")
    zi=zipfile.ZipInfo("eteams-to-cloudpivot-v3.0.0-alpha/DISTRIBUTION_README.txt",date_time=(2026,1,1,0,0,0)); z.writestr(zi,addreadme.encode("utf-8"))
priv=sorted(p for p in ROOT.rglob("*") if p.is_file() and any(p.relative_to(ROOT).as_posix().startswith(x) for x in PRIVATE_PREFIXES) and p.relative_to(ROOT).as_posix().split("/")[0]!="__pycache__" and "_tmp" not in p.parts)
with zipfile.ZipFile(PRIV,"w",zipfile.ZIP_DEFLATED) as z:
    for p in priv: add(z,p,"eteams-to-cloudpivot-v3.0.0-alpha-private/"+p.relative_to(ROOT).as_posix())
manifest={"schemaVersion":"1.0.0","version":"3.0.0-alpha","general":{"path":str(OUT),"sha256":sha(OUT),"bytes":OUT.stat().st_size,"entries":len(files)+1},"privateEvidence":{"path":str(PRIV),"sha256":sha(PRIV),"bytes":PRIV.stat().st_size,"entries":len(priv)},"generalExcludedPrivateRoots":["artifacts/source-ir/","artifacts/runs/","research/","legacy/v2.2.5/_tmp/"],"note":"General package excludes private source config evidence and live lab evidence. No credentials are written."}
(ROOT/"reports/DELIVERY_MANIFEST.json").write_text(__import__("json").dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8")
print(__import__("json").dumps(manifest,ensure_ascii=False))
