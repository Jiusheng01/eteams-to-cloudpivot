#!/usr/bin/env python3
"""Run a read-only/trusted-UI CDP evaluation via tools/cdp_eval.mjs with JSON on stdin."""
import argparse, json, os, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
NODE = os.environ.get('DSH_NODE') or r'C:\Users\imac\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
ap = argparse.ArgumentParser()
ap.add_argument('--expr-file')
ap.add_argument('--expr')
ap.add_argument('--page-substr', default='cloudpivot.example.invalid')
ap.add_argument('--trusted-click-selector')
ap.add_argument('--out')
ap.add_argument('--timeout', type=int, default=180)
a = ap.parse_args()
expr = Path(a.expr_file).read_text(encoding='utf-8') if a.expr_file else (a.expr or '')
payload = {'expression': expr}
if a.trusted_click_selector:
    payload['trustedClickSelector'] = a.trusted_click_selector
env = dict(os.environ); env['PAGE_URL_SUBSTR'] = a.page_substr
cp = subprocess.run([NODE, str(ROOT/'tools'/'cdp_eval.mjs')], input=json.dumps(payload, ensure_ascii=False), text=True, encoding='utf-8', errors='replace', stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=a.timeout)
if a.out:
    Path(a.out).write_text(cp.stdout, encoding='utf-8')
else:
    print(cp.stdout[:20000])
if cp.stderr:
    print(cp.stderr[:2000], file=sys.stderr)
raise SystemExit(cp.returncode)
