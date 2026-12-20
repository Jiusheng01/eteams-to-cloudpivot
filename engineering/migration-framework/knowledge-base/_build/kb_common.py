# -*- coding: utf-8 -*-
"""Shared helpers for migration-framework/knowledge-base build (read-only source evidence)."""
import json, os
from pathlib import Path
from datetime import datetime, timezone, timedelta

HERE = Path(__file__).resolve().parent
KB = HERE.parent
ROOT = KB.parents[1]
VERSION = '8.6.51'
NOW = datetime.now(timezone(timedelta(hours=8))).replace(microsecond=0).isoformat()

def rp(rel_path):
    return KB / rel_path

def load(rel_path):
    with open(ROOT / rel_path, encoding='utf-8') as f:
        return json.load(f)

def dump(rel_path, obj):
    p = rp(rel_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')
    return p

def write_text(rel_path, text):
    p = rp(rel_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    return p

def exists_rel(rel_path):
    return (ROOT / rel_path).exists()

def E(path, note=None, pointer=None):
    if not exists_rel(path):
        raise SystemExit('MISSING EVIDENCE PATH: ' + path)
    d = {'path': path}
    if pointer is not None: d['pointer'] = pointer
    if note is not None: d['note'] = note
    return d

def epaths(ev_list):
    out = []
    for e in ev_list:
        if isinstance(e, str): out.append(e)
        elif isinstance(e, dict) and 'path' in e: out.append(e['path'])
    return out

def check_evidence_tree(obj):
    """Walk any object; every dict with a 'path' that looks workspace-relative must exist."""
    missing = []
    n = 0
    def walk(x):
        nonlocal n
        if isinstance(x, dict):
            p = x.get('path')
            if isinstance(p, str) and ('/' in p) and not p.startswith('http'):
                n += 1
                if not exists_rel(p): missing.append(p)
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(obj)
    return {'pathsChecked': n, 'missing': missing}

def slug(s):
    return s.replace('\\', '/').replace(' ', '_')

CLOUD = 'cloudpivot-export/lab-automation/agents/'
PH3 = 'cloudpivot-export/research/phase3/'
B1 = 'cloudpivot-export/batch1-result/'
INTEG = 'cloudpivot-export/lab-automation/integration/'
ALL001 = 'cloudpivot-export/research/source/all_001-8473a9be800d45e9bb7a9fc868599b56/'