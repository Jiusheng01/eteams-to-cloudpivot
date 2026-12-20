"""Semantic diff and minimal repair-plan primitives."""
from __future__ import annotations
from typing import Any
from ..core.jsonutil import diff_json

STATUSES=("missing","unexpected","mismatch","unresolved","unsupported","equivalent")

def classify_diff(source: Any, expected: Any, actual: Any=None, *, unresolved: list|None=None, unsupported: list|None=None) -> list[dict]:
    out=[]
    for u in unresolved or []: out.append({"type":"unresolved","path":str(u),"severity":"blocking"})
    for u in unsupported or []: out.append({"type":"unsupported","path":str(u),"severity":"blocking"})
    if actual is None: return out
    for ch in diff_json(expected,actual):
        k=ch["change"]; t={"added":"unexpected","removed":"missing","changed":"mismatch"}.get(k,"mismatch")
        out.append({"type":t,"path":ch["pointer"],"before":ch.get("before"),"after":ch.get("after")})
    return out

def summarize(diffs: list[dict]) -> dict:
    counts={k:0 for k in STATUSES}
    for d in diffs: counts[d.get("type","mismatch")]=counts.get(d.get("type","mismatch"),0)+1
    counts["equivalent"]=0 if diffs else 1
    return {"counts":counts,"total":len(diffs),"blocking":sum(v for k,v in counts.items() if k not in ("equivalent",))}

def minimal_repair_plan(diffs: list[dict], *, allow_live: bool=False) -> dict:
    actions=[]
    for i,d in enumerate(diffs):
        typ=d.get("type"); path=d.get("path") or d.get("pointer") or "/"
        if typ in ("equivalent",): continue
        action={"id":f"REPAIR-{i+1:03d}","diff":d,"kind":"manual_review", "path":path, "execution":"not_supported"}
        if typ=="missing": action.update(kind="create_or_fill",execution="needs_recipe")
        elif typ=="unexpected": action.update(kind="preserve_or_review",execution="report_only")
        elif typ=="mismatch": action.update(kind="update_property",execution="patch_candidate")
        if not allow_live: action["applyAllowed"]=False
        actions.append(action)
    return {"schemaVersion":"1.0.0","generatedAt":__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),"actions":actions,"actionCount":len(actions),"minimalByPath":True,"dryRun":True,"note":"Only paths with missing/mismatch are emitted; equivalent logins/data are not rebuilt."}
