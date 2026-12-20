# -*- coding: utf-8 -*-
"""采集工具链 CLI（默认离线；在线命令明确需 --online，且只能经 tools/eteams_api.mjs 只读网关）。

示例：
  python -m collector.cli normalize --raw ../../../eteams-form-export/raw --out ./_work/normalized
  python -m collector.cli ir --normalized ../../../eteams-form-export/normalized/forms --out ./_work/ir
  python -m collector.cli snapshot --root ../../../eteams-form-export/normalized/forms --snapshot-dir ./_work/snapshots --label baseline
  python -m collector.cli diff --a ./_work/snapshots/a.snapshot.json --b ./_work/snapshots/b.snapshot.json
  python -m collector.cli validate-ir --dir ./source-ir-examples
  python -m collector.cli accept --catalog ../../../eteams-form-export/catalog/form-catalog.json --raw ../../../eteams-form-export/raw --normalized ../../../eteams-form-export/normalized/forms
  python -m collector.cli catalog --online --out ./_work/catalog
  python -m collector.cli collect-forms --online --raw ./_work/raw --max-forms 1
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

from . import pipeline as P
from .config import Paths, default_form_export_root, default_workflow_export_root
from .gateway import make_client
from validators import validate as V


def main(argv=None):
    ap = argparse.ArgumentParser(prog="collector.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("normalize"); p.add_argument("--raw", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("ir"); p.add_argument("--normalized", required=True); p.add_argument("--out", required=True); p.add_argument("--workflow-export")
    p = sub.add_parser("deps"); p.add_argument("--ir-dir", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("snapshot"); p.add_argument("--root", required=True); p.add_argument("--snapshot-dir", required=True); p.add_argument("--label")
    p = sub.add_parser("diff"); p.add_argument("--a", required=True); p.add_argument("--b", required=True)
    p = sub.add_parser("validate-ir"); p.add_argument("--dir", required=True)
    p = sub.add_parser("accept"); p.add_argument("--catalog", required=True); p.add_argument("--raw", required=True); p.add_argument("--normalized")
    p = sub.add_parser("catalog"); p.add_argument("--online", action="store_true"); p.add_argument("--out", required=True)
    p = sub.add_parser("collect-forms"); p.add_argument("--online", action="store_true"); p.add_argument("--raw", required=True); p.add_argument("--catalog-json"); p.add_argument("--max-forms", type=int); p.add_argument("--gap", type=int, default=350)

    a = ap.parse_args(argv)
    if a.cmd == "normalize":
        print(json.dumps(P.normalize_raw_tree(Path(a.raw), Path(a.out)), ensure_ascii=False, indent=1)); return 0
    if a.cmd == "ir":
        print(json.dumps(P.build_ir_from_normalized(Path(a.normalized), Path(a.out), Path(a.workflow_export) if a.workflow_export else default_workflow_export_root()), ensure_ascii=False, indent=1)); return 0
    if a.cmd == "deps":
        firs = [json.loads(x.read_text(encoding="utf-8")) for x in sorted(Path(a.ir_dir).glob("form-*.json"))]
        wirs = [json.loads(x.read_text(encoding="utf-8")) for x in sorted(Path(a.ir_dir).glob("workflow-*.json"))]
        res = P.discover_dependencies(firs, wirs)
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({k: res[k] for k in ("nodeCount", "edgeCount", "byKind", "cycles")}, ensure_ascii=False)[:500]); return 0
    if a.cmd == "snapshot":
        print(json.dumps(P.write_snapshot(Path(a.root), Path(a.snapshot_dir), a.label), ensure_ascii=False)); return 0
    if a.cmd == "diff":
        print(json.dumps(P.diff_snapshots(Path(a.a), Path(a.b)), ensure_ascii=False, indent=1)); return 0
    if a.cmd == "validate-ir":
        bad = 0; out = []
        for p in sorted(Path(a.dir).glob("*.json")):
            if p.name.endswith("schema.json"): continue
            r = V.validate_ir_document(json.loads(p.read_text(encoding="utf-8")))
            out.append(r); bad += 0 if r["ok"] else 1
        print(json.dumps({"files": len(out), "invalid": bad, "errors": [x for x in out if not x["ok"]][:5]}, ensure_ascii=False, indent=1)); return 0 if bad == 0 else 1
    if a.cmd == "accept":
        cat = json.loads(Path(a.catalog).read_text(encoding="utf-8"))
        res = V.acceptance_summary(cat, Path(a.raw), Path(a.normalized) if a.normalized else None)
        print(json.dumps(res, ensure_ascii=False, indent=1)); return 0 if res.get("passed") else 1
    if a.cmd in ("catalog", "collect-forms"):
        if not a.online:
            print("ONLINE_REQUIRED: 该命令会调用泛微只读接口，必须显式加 --online；调用经 tools/eteams_api.mjs 网关串行执行。", file=sys.stderr); return 2
        client = make_client(Paths.from_args(None), gap=getattr(a, "gap", 350))
        if a.cmd == "catalog":
            print(json.dumps(P.discover_catalog(client, Path(a.out)).get("counts"), ensure_ascii=False)); return 0
        cat = json.loads(Path(a.catalog_json).read_text(encoding="utf-8")) if a.catalog_json else P.discover_catalog(client, Path(a.raw).parent / "catalog")
        print(json.dumps(P.collect_forms(client, cat, Path(a.raw), concurrency=1, resume=True, max_forms=a.max_forms), ensure_ascii=False, indent=1)); return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
