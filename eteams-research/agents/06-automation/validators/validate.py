# -*- coding: utf-8 -*-
"""校验器：IR 结构、引用完整性、敏感信息、采集验收。纯离线只读。"""
from __future__ import annotations
import json, os, re
from pathlib import Path
from typing import Any, Dict, Iterable, List

REQUIRED_COMMON = ("irVersion", "documentType", "generatedAt", "generator", "identity", "source", "versions", "designerVersion", "capabilities", "rawRefs", "extensions", "verification")
REQUIRED_FORM = REQUIRED_COMMON + ("form",)
REQUIRED_WORKFLOW = REQUIRED_COMMON + ("workflow",)
VALID_LEVELS = {"static_verified", "api_verified", "sample_verified", "cross_sample_verified", "inferred", "needs_dependency", "not_verified"}

SENSITIVE = [
    ("cookie_header", re.compile(r"(?i)\b(cookie|set-cookie)\s*[:=]\s*[^\s,;]{8,}")),
    ("bearer_token", re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{16,}")),
    ("jwt", re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{6,}")),
    ("password", re.compile(r"(?i)(\"?(password|passwd|pwd)\"?\s*[:=]\s*\")[^\"]{3,}\"")),
    ("token_field", re.compile(r"(?i)\"?(accessToken|refreshToken|sessionId|jsessionid|authorization)\"?\s*[:=]\s*\"[^\"]{8,}\"")),
]


def validate_ir_document(doc: Dict[str, Any]) -> Dict[str, Any]:
    errors: List[str] = []
    dt = (doc or {}).get("documentType")
    req = REQUIRED_FORM if dt == "form" else (REQUIRED_WORKFLOW if dt == "workflow" else None)
    if not req:
        return {"ok": False, "errors": ["unknown or missing documentType: %r" % (dt,)]}
    for k in req:
        if k not in doc or doc[k] is None:
            errors.append("missing required key: " + k)
    ident = doc.get("identity") or {}
    if not ident.get("id"): errors.append("identity.id missing")
    lvl = (doc.get("verification") or {}).get("level")
    if lvl and lvl not in VALID_LEVELS: errors.append("invalid verification level: %r" % (lvl,))
    if dt == "form":
        f = doc.get("form") or {}
        for k in ("fields", "subforms", "relations", "formulas"):
            if k not in f: errors.append("form.%s missing" % k)
        for i, fld in enumerate(f.get("fields") or []):
            if not fld.get("id"): errors.append("form.fields[%d].id missing" % i)
            if not fld.get("control"): errors.append("form.fields[%d].control missing" % i)
            if not isinstance(fld.get("extensions"), dict): errors.append("form.fields[%d].extensions missing" % i)
        caps = doc.get("capabilities") or {}
        if caps.get("fieldCount") not in (None, len(f.get("fields") or [])):
            errors.append("capabilities.fieldCount mismatch")
    else:
        wf = doc.get("workflow") or {}
        for k in ("basic", "formBinding", "nodes", "edges", "conditions"):
            if k not in wf: errors.append("workflow.%s missing" % k)
        caps = doc.get("capabilities") or {}
        if caps.get("nodeCount") not in (None, len(wf.get("nodes") or [])): errors.append("capabilities.nodeCount mismatch")
        if caps.get("edgeCount") not in (None, len(wf.get("edges") or [])): errors.append("capabilities.edgeCount mismatch")
    return {"ok": not errors, "errors": errors, "documentType": dt, "id": ident.get("id")}


def check_referential_integrity(form_ids: Iterable[str], relations: Iterable[Dict[str, Any]], templates: Iterable[Dict[str, Any]] = ()) -> Dict[str, Any]:
    known = {str(x) for x in form_ids}
    dangling, unknown = [], []
    for r in relations:
        tgt = r.get("targetFormId") or (r.get("target") or {}).get("formId") if isinstance(r.get("target"), dict) else r.get("targetFormId")
        if not tgt:
            unknown.append({"source": r.get("sourceFormId") or r.get("from"), "field": r.get("fieldName") or r.get("sourceFieldName"), "reason": "empty_target"})
        elif str(tgt) not in known:
            dangling.append({"source": r.get("sourceFormId") or r.get("from"), "target": str(tgt), "field": r.get("fieldName") or r.get("sourceFieldName")})
    return {"knownForms": len(known), "relationsChecked": len(list(relations)) if isinstance(relations, list) else None, "danglingTargets": dangling[:200], "danglingCount": len(dangling), "emptyTargets": unknown[:200], "emptyTargetCount": len(unknown)}


def scan_sensitive(paths: Iterable[Path], max_bytes: int = 8 * 1024 * 1024) -> Dict[str, Any]:
    hits = []
    for root in paths:
        root = Path(root)
        files = [root] if root.is_file() else [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in (".json", ".md", ".txt", ".py", ".js", ".mjs", ".csv")]
        for p in files:
            try:
                if p.stat().st_size > max_bytes: continue
                t = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            for name, rx in SENSITIVE:
                m = rx.search(t)
                if m:
                    hits.append({"file": str(p), "type": name, "excerpt": m.group(0)[:40]}); break
    return {"filesScanned": True, "hitCount": len(hits), "hits": hits[:50], "ok": len(hits) == 0}


def acceptance_summary(catalog: Dict[str, Any], raw_root: Path, normalized_root: Path | None = None, ir_dir: Path | None = None) -> Dict[str, Any]:
    active = [f for f in (catalog.get("forms") or []) if not f.get("deleted")]
    deleted = [f for f in (catalog.get("forms") or []) if f.get("deleted")]
    out: Dict[str, Any] = {"active": len(active), "deleted": len(deleted), "rawMissing": [], "normalizedMissing": [], "irMissing": []}
    for f in active + deleted:
        d = Path(raw_root) / "forms" / str(f.get("module")) / str(f.get("formId"))
        if not d.is_dir(): out["rawMissing"].append(str(f.get("formId")))
    if normalized_root:
        for f in active:
            p = Path(normalized_root) / str(f.get("module")) / (str(f.get("formId")) + ".json")
            if not p.exists(): out["normalizedMissing"].append(str(f.get("formId")))
    if ir_dir:
        for f in active:
            p = Path(ir_dir) / ("form-%s.json" % f.get("formId"))
            if not p.exists(): out["irMissing"].append(str(f.get("formId")))
    out["rawCoverage"] = round((len(active) - len(out["rawMissing"])) / max(1, len(active)) * 100, 2)
    if normalized_root: out["normalizedCoverage"] = round((len(active) - len(out["normalizedMissing"])) / max(1, len(active)) * 100, 2)
    if ir_dir: out["irCoverage"] = round((len(active) - len(out["irMissing"])) / max(1, len(active)) * 100, 2)
    out["passed"] = len(out["rawMissing"]) == 0 and not out["normalizedMissing"] and not out["irMissing"]
    return out
