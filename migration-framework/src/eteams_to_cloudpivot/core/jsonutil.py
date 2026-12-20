"""Deterministic JSON utilities shared by validation and reconciliation."""
from __future__ import annotations
import copy, hashlib, json
from pathlib import Path
from typing import Any

_MISSING=object()

def canonical_json(v: Any) -> str: return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",",":"))
def sha256_json(v: Any) -> str: return hashlib.sha256(canonical_json(v).encode("utf-8")).hexdigest()
def sha256_file(p: str | Path) -> str:
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for c in iter(lambda:f.read(1024*1024), b""): h.update(c)
    return h.hexdigest()
def plan_sha(plan: dict) -> str:
    return sha256_json({"appCode": plan.get("appCode"), "operations": plan.get("operations", [])})
def load_json(p: str | Path) -> Any:
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def pointer_get(doc: Any, pointer: str, default: Any = _MISSING) -> Any:
    if pointer in ("", "/", None): return doc
    cur=doc
    for raw in pointer.lstrip("/").split("/"):
        tok=raw.replace("~1","/").replace("~0","~")
        if isinstance(cur,list): cur=cur[int(tok)]
        elif isinstance(cur,dict): cur=cur[tok]
        else: raise KeyError(pointer)
    return cur
def diff_json(a: Any, b: Any, pointer: str="") -> list[dict]:
    out=[]
    if isinstance(a,dict) and isinstance(b,dict):
        for k in sorted(set(a)|set(b)):
            p=pointer+"/"+str(k).replace("~","~0").replace("/","~1")
            if k not in a: out.append({"pointer":p,"change":"added","after":b[k]})
            elif k not in b: out.append({"pointer":p,"change":"removed","before":a[k]})
            else: out.extend(diff_json(a[k],b[k],p))
    elif isinstance(a,list) and isinstance(b,list):
        n=max(len(a),len(b))
        for i in range(n):
            p=pointer+"/"+str(i)
            if i>=len(a): out.append({"pointer":p,"change":"added","after":b[i]})
            elif i>=len(b): out.append({"pointer":p,"change":"removed","before":a[i]})
            else: out.extend(diff_json(a[i],b[i],p))
    elif a != b: out.append({"pointer":pointer or "/","change":"changed","before":a,"after":b})
    return out
def deepcopy(v): return copy.deepcopy(v)
