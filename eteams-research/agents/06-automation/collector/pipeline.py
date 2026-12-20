# -*- coding: utf-8 -*-
"""采集流水线：目录发现 → 表单/流程采集 → 依赖递归 → 标准化 → IR → 快照/差异 → 校验/验收。

原则：
- 在线调用只通过 GatewayClient（tools/eteams_api.mjs，文件锁+串行+限速+写接口拦截）。
- 在线函数在 tests 中只做 dry-run（不真实调用）；离线函数（normalize/ir/snapshot/diff/validate/accept）基于既有 raw 证据可重放。
- 不修改 eteams-form-export / eteams-workflow-export 原始只读资料；采集输出写入 Paths.raw_dir/normalized_dir/ir_dir。
"""
from __future__ import annotations

import concurrent.futures as _fut
import datetime as _dt
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import normalize as N
from . import ir as I
from . import safety as S
from .config import Paths, default_form_export_root, default_workflow_export_root
from .gateway import ApiRequest, GatewayClient, make_client


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# --------------------------------------------------------------------------- 1. 目录发现（只读接口）
def catalog_requests() -> List[ApiRequest]:
    """返回发现 workflow/biaoge 表单目录与分组、流程目录所需的只读请求。"""
    reqs = [
        ApiRequest("wf-forms", "POST", "/api/workflow/core/form/formmanage/getFormPage",
                   {"pageNo": 1, "pageSize": 200, "module": "workflow", "formSearchEntity": {"isDelete": 0}}),
        ApiRequest("wf-forms-deleted", "POST", "/api/workflow/core/form/formmanage/getFormPage",
                   {"pageNo": 1, "pageSize": 200, "module": "workflow", "formSearchEntity": {"isDelete": 1}}),
        ApiRequest("wf-cats", "POST", "/api/workflow/core/form/formmanage/getFormCategories", {"module": "workflow"}),
        ApiRequest("bg-forms", "POST", "/api/formdatareport/form/formmanage/getFormPage",
                   {"pageNo": 1, "pageSize": 200, "module": "biaoge", "formSearchEntity": {"isDelete": 0}}),
        ApiRequest("bg-forms-deleted", "POST", "/api/formdatareport/form/formmanage/getFormPage",
                   {"pageNo": 1, "pageSize": 200, "module": "biaoge", "formSearchEntity": {"isDelete": 1}}),
        ApiRequest("bg-cats", "POST", "/api/formdatareport/form/formmanage/getFormCategories", {"module": "biaoge"}),
        ApiRequest("wf-list", "POST", "/api/bs/workflow/pathdef/baseSet/getBaseInfoListTree", {"belongType": 1}),
    ]
    S.assert_requests_readonly(reqs)
    return reqs


def discover_catalog(client: GatewayClient, out_dir: Path, tag: str = "discover-catalog") -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    reqs = catalog_requests()
    results = client.execute(reqs, tag=tag, out_dir=out_dir)
    by_id = {r.request.id: r for r in results}
    forms = []
    deleted = []
    for rid, mod in (("wf-forms", "workflow"), ("bg-forms", "biaoge")):
        r = by_id.get(rid)
        data = (r.data if r else {}) or {}
        rows = (((data.get("pageDatas") or {}).get("result")) or []) if isinstance(data, dict) else []
        for x in rows:
            forms.append({"formId": str(x.get("id")), "name": x.get("name"), "module": mod, "status": x.get("status"), "deleted": False, "raw": {k: x.get(k) for k in ("id", "name", "status", "createTime", "creator", "formType", "tableName")}})
    for rid, mod in (("wf-forms-deleted", "workflow"), ("bg-forms-deleted", "biaoge")):
        r = by_id.get(rid)
        data = (r.data if r else {}) or {}
        rows = (((data.get("pageDatas") or {}).get("result")) or []) if isinstance(data, dict) else []
        for x in rows:
            deleted.append({"formId": str(x.get("id")), "name": x.get("name"), "module": mod, "deleted": True})
    wf_tree = (by_id.get("wf-list").data if by_id.get("wf-list") else {}) or {}
    workflows = []
    for cat in (wf_tree.get("datas") or []) if isinstance(wf_tree, dict) else []:
        for wf in cat.get("children") or []:
            workflows.append({"workflowId": str(wf.get("id")), "name": wf.get("title") or wf.get("name"), "categoryId": cat.get("id"), "categoryName": cat.get("title")})
    cat = {"generatedAt": now_iso(), "forms": forms, "deletedForms": deleted, "workflows": workflows,
           "counts": {"formsActive": len(forms), "formsDeleted": len(deleted), "workflows": len(workflows)}}
    (out_dir / "catalog.json").write_text(json.dumps(cat, ensure_ascii=False, indent=1), encoding="utf-8")
    return cat


# --------------------------------------------------------------------------- 2. 表单采集（在线，经网关）
def plan_form_collection(catalog: Dict[str, Any], raw_root: Path, incremental: bool = True) -> Dict[str, List[dict]]:
    """根据已有 raw 目录与 _meta.json 判断待采集/跳过（断点续跑 + 增量）。"""
    todo, skip = [], []
    for f in catalog.get("forms", []) + catalog.get("deletedForms", []):
        d = Path(raw_root) / "forms" / f["module"] / f["formId"]
        meta_p = d / "_meta.json"
        if incremental and meta_p.exists():
            try:
                meta = json.loads(meta_p.read_text(encoding="utf-8"))
                if meta.get("status") == "complete" or (meta.get("designer") == "old" and (d / "preview.json").exists() and (d / "fields.json").exists()):
                    skip.append(f); continue
            except Exception:
                pass
        todo.append(f)
    return {"todo": todo, "skip": skip}


def form_requests(f: dict) -> List[ApiRequest]:
    """单表单采集请求序列（只读）：getForm → checkNewForm → 新版/老版布局 → 模板读取另由 collect_form 追加。"""
    mod = f["module"]; api = "workflow" if mod == "workflow" else "formdatareport"
    fid = f["formId"]
    return [
        ApiRequest("detail", "POST", f"/api/{api}/form/formmanage/getForm", {"module": mod, "form": {"id": fid}}),
        ApiRequest("checkNewForm", "POST", f"/api/{api}/form/core/checkNewForm", {"formId": fid, "module": mod}),
    ]


def collect_form(client: GatewayClient, f: dict, raw_root: Path, gap_override: Optional[int] = None, retries: int = 2) -> dict:
    """在线采集单表单（新版/老版自动识别），原始响应归档 raw_root/forms/<module>/<id>/。"""
    mod = f["module"]; api = "workflow" if mod == "workflow" else "formdatareport"; fid = f["formId"]
    d = Path(raw_root) / "forms" / mod / fid; d.mkdir(parents=True, exist_ok=True)
    meta = {"formId": fid, "formName": f.get("name"), "module": mod, "apiModule": api, "status": "partial", "startedAt": now_iso(), "requests": [], "files": [], "errors": [], "warnings": []}
    def call(req: ApiRequest, name: str, form: bool = False):
        r = client.execute([req], tag=f"form-{mod}-{fid}-{name}", out_dir=d, gap=gap_override)
        return r[0] if r else None
    detail = call(form_requests(f)[0], "detail")
    chk = call(form_requests(f)[1], "checkNewForm")
    new_form = bool(((chk.data if chk else {}) or {}).get("newForm"))
    meta["designer"] = "new" if new_form else "old"
    if not new_form:
        r1 = call(ApiRequest("preview", "POST", f"/api/{api}/form/old/findPreviewFrom", {"formId": fid, "module": mod}, body_type="form"), "preview")
        r2 = call(ApiRequest("fields", "POST", f"/api/{api}/form/old/findFieldLayoutList", {"formId": fid, "module": mod}), "fields")
        ok = bool(r1 and r1.ok and r2 and r2.ok)
    else:
        r1 = call(ApiRequest("baseInfo", "POST", "/api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner", {"formId": fid, "module": mod, "type": "form"}), "baseInfo")
        r2 = call(ApiRequest("layout", "GET", f"/api/{api}/form/builder/getFormLayout?formId={fid}"), "layout")
        ok = bool(r1 and r1.ok and r2 and r2.ok)
        # 模板
        try:
            raw = N.load_form_raw(d, mod)
            tids = sorted(N.scan_template_ids(raw.get("layout") or {}).keys())
            for i, tid in enumerate(tids[:20]):
                call(ApiRequest(f"tpl-src-{tid}", "POST", f"/api/form/datasources/queryDataSourcesByTemplateId/{tid}", {"templateId": tid}), f"templates/{tid}.queryDataSourcesByTemplateId")
                call(ApiRequest(f"tpl-def-{tid}", "POST", "/api/form/datasources/queryDataTemplateById", {"templateId": tid}), f"templates/{tid}.queryDataTemplateById")
                call(ApiRequest(f"tpl-detail-{tid}", "POST", "/api/formdatareport/biaoge/queryDateDetailsByDetails", {"templateId": tid, "detailsLevel": "1"}), f"templates/{tid}.queryDateDetailsByDetails")
        except Exception as e:
            meta["warnings"].append(f"template collection warning: {e}")
    meta["status"] = "complete" if ok else "partial"
    meta["finishedAt"] = now_iso()
    (d / "_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta


def collect_forms(client: GatewayClient, catalog: Dict[str, Any], raw_root: Path, concurrency: int = 1, resume: bool = True, max_forms: Optional[int] = None) -> dict:
    """批量采集（默认 concurrency=1 串行，保护平台；断点续跑跳过 complete）。"""
    if concurrency > 1:
        raise ValueError("concurrency>1 不被推荐：网关为串行文件锁，且需控制对泛微平台的压力")
    plan = plan_form_collection(catalog, raw_root, incremental=resume)
    todo = plan["todo"][:max_forms] if max_forms else plan["todo"]
    results = {"planned": len(plan["todo"]), "skipped": len(plan["skip"]), "attempted": len(todo), "complete": 0, "partial": 0, "items": []}
    for f in todo:
        m = collect_form(client, f, raw_root)
        results["items"].append({"formId": f["formId"], "module": f["module"], "status": m["status"], "designer": m.get("designer")})
        results["complete" if m["status"] == "complete" else "partial"] += 1
    results["finishedAt"] = now_iso()
    return results


# --------------------------------------------------------------------------- 3. 离线重放：标准化 + IR + 依赖递归
def normalize_raw_tree(raw_root: Path, out_dir: Optional[Path] = None) -> Dict[str, Any]:
    """遍历 raw_root/forms/*/* 生成标准化 JSON（离线、可重放）。返回统计。"""
    raw_root = Path(raw_root)
    out = Path(out_dir) if out_dir else (raw_root.parent / "normalized-rebuild")
    out.mkdir(parents=True, exist_ok=True)
    stats = {"total": 0, "ok": 0, "failed": 0, "byDesigner": {}, "errors": []}
    for mod in ("workflow", "biaoge"):
        base = raw_root / "forms" / mod
        if not base.is_dir(): continue
        for d in sorted(base.iterdir()):
            if not d.is_dir(): continue
            stats["total"] += 1
            try:
                raw = N.load_form_raw(d, mod)
                meta = raw.get("meta") or {}
                if "designer" not in meta:
                    meta = {**meta, "formId": d.name, "module": mod, "designer": "new" if "layout" in raw else "old"}
                norm = N.normalize_form(raw, meta)
                N.write_normalized(out, norm)
                stats["ok"] += 1
                stats["byDesigner"][norm.get("designer")] = stats["byDesigner"].get(norm.get("designer"), 0) + 1
            except Exception as e:
                stats["failed"] += 1
                stats["errors"].append({"formId": d.name, "module": mod, "error": str(e)[:200]})
    return stats


def build_ir_from_normalized(normalized_root: Path, out_dir: Path, workflow_export_root: Optional[Path] = None) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    binding_map = {}
    if workflow_export_root:
        wl = Path(workflow_export_root) / "workflow-list.json"
        if wl.exists():
            for w in json.loads(wl.read_text(encoding="utf-8")).get("workflows", []):
                for lf in w.get("linkedForms") or []:
                    binding_map.setdefault(str(lf.get("formId")), []).append({"workflowId": w.get("workflowId"), "workflowName": w.get("name") or lf.get("formName"), "formName": lf.get("formName")})
    stats = {"forms": 0, "formIR": 0, "workflows": 0, "workflowIR": 0, "errors": []}
    for mod in ("workflow", "biaoge"):
        base = Path(normalized_root) / mod
        if not base.is_dir(): continue
        for p in sorted(base.glob("*.json")):
            stats["forms"] += 1
            try:
                norm = json.loads(p.read_text(encoding="utf-8"))
                doc = I.build_form_ir(norm, bindings=binding_map.get(str(norm.get("formId"))))
                (out_dir / f"form-{norm.get('formId')}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
                stats["formIR"] += 1
            except Exception as e:
                stats["errors"].append({"form": p.name, "error": str(e)[:200]})
    if workflow_export_root:
        wdir = Path(workflow_export_root) / "workflows"
        if wdir.is_dir():
            for p in sorted(wdir.glob("*.json")):
                stats["workflows"] += 1
                try:
                    wf = json.loads(p.read_text(encoding="utf-8"))
                    doc = I.build_workflow_ir(wf)
                    (out_dir / f"workflow-{wf.get('workflowId')}.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
                    stats["workflowIR"] += 1
                except Exception as e:
                    stats["errors"].append({"file": p.name, "error": str(e)[:200]})
    return stats


def discover_dependencies(form_irs: Iterable[dict], workflow_irs: Iterable[dict]) -> Dict[str, Any]:
    """从 IR 中递归发现表单↔表单、流程↔表单依赖（含关联筛选/字段映射/子表展示），返回去重后的依赖表。"""
    deps = []
    nodes = {}
    def add(src, dst, kind, detail):
        if not src or not dst: return
        deps.append({"from": str(src), "to": str(dst), "kind": kind, "detail": detail})
    for doc in form_irs:
        fid = str(doc["identity"]["id"]); nodes[fid] = {"type": "form", "name": doc["identity"].get("name")}
        for r in (doc.get("form") or {}).get("relations") or []:
            tgt = r.get("target", {}).get("formId") if isinstance(r.get("target"), dict) else r.get("targetFormId")
            add(fid, tgt, "relation", {"fieldId": r.get("sourceFieldId"), "controlType": r.get("controlType"), "hasFilter": bool(r.get("filter"))})
        for sf in (doc.get("form") or {}).get("subforms") or []:
            tgt = (sf.get("target") or {}).get("formId") if isinstance(sf.get("target"), dict) else sf.get("targetFormId")
            add(fid, tgt, "subform:" + str(sf.get("kind")), {"subformId": sf.get("id"), "name": sf.get("name"), "mode": sf.get("mode")})
        for fo in (doc.get("form") or {}).get("formulas") or []:
            for prm in fo.get("parameters") or []:
                add(fid, prm.get("formId"), "formula-parameter", {"formulaId": fo.get("formulaId"), "fieldId": prm.get("fieldId")})
        for b in doc.get("bindings") or doc.get("form", {}).get("bindings") or []:
            add("workflow:" + str(b.get("workflowId")), fid, "workflow-primary-form", {"workflowName": b.get("workflowName")})
    for doc in workflow_irs:
        wid = "workflow:" + str(doc["identity"]["id"]); nodes[wid] = {"type": "workflow", "name": doc["identity"].get("name")}
        fb = (doc.get("workflow") or {}).get("formBinding") or {}
        if fb.get("mainFormId"): add(wid, fb.get("mainFormId"), "workflow-primary-form", {"mode": fb.get("relateFormMode")})
    # cycle detection
    adj: Dict[str, set] = {}
    for d in deps:
        adj.setdefault(d["from"], set()).add(d["to"])
    cycles, seen = [], set()
    def dfs(start, cur, path):
        if len(cycles) >= 50: return
        for nxt in adj.get(cur, ()):
            if nxt == start:
                key = tuple(sorted(path))
                if key not in seen: seen.add(key); cycles.append(path + [start])
            elif nxt not in path and len(path) < 8:
                dfs(start, nxt, path + [nxt])
    for s in list(adj):
        dfs(s, s, [s])
    return {"generatedAt": now_iso(), "nodeCount": len(nodes), "edgeCount": len(deps), "byKind": {k: sum(1 for d in deps if d["kind"] == k) for k in sorted({d["kind"] for d in deps})}, "danglingTargets": sorted({d["to"] for d in deps if d["to"] not in nodes})[:200], "cycles": cycles, "edges": deps}


# --------------------------------------------------------------------------- 4. 快照与差异
def write_snapshot(root: Path, snapshot_dir: Path, label: Optional[str] = None, glob_pattern: str = "**/*.json") -> dict:
    root = Path(root); snapshot_dir = Path(snapshot_dir); snapshot_dir.mkdir(parents=True, exist_ok=True)
    label = label or _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    h = hashlib.sha256(); files = []
    for p in sorted(root.glob(glob_pattern)):
        if not p.is_file(): continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        digest = sha256_file(p)
        files.append({"path": rel, "sha256": digest, "bytes": p.stat().st_size})
        h.update(rel.encode("utf-8")); h.update(digest.encode("utf-8"))
    snap = {"snapshotVersion": "1.0", "label": label, "createdAt": now_iso(), "root": str(root), "fileCount": len(files), "digest": h.hexdigest(), "files": files}
    (snapshot_dir / f"{label}.snapshot.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    (snapshot_dir / "latest.json").write_text(json.dumps({"label": label, "digest": snap["digest"], "fileCount": len(files), "createdAt": snap["createdAt"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"label": label, "digest": snap["digest"], "fileCount": len(files)}


def diff_snapshots(a_path: Path, b_path: Path) -> dict:
    a = json.loads(Path(a_path).read_text(encoding="utf-8")); b = json.loads(Path(b_path).read_text(encoding="utf-8"))
    am = {f["path"]: f["sha256"] for f in a.get("files", [])}; bm = {f["path"]: f["sha256"] for f in b.get("files", [])}
    added = sorted(set(bm) - set(am)); removed = sorted(set(am) - set(bm)); changed = sorted(k for k in (set(am) & set(bm)) if am[k] != bm[k])
    return {"from": a.get("label"), "to": b.get("label"), "identical": a.get("digest") == b.get("digest"), "addedCount": len(added), "removedCount": len(removed), "changedCount": len(changed), "added": added[:100], "removed": removed[:100], "changed": changed[:100]}


def diff_normalized_docs(old_path: Path, new_path: Path, key: str = "fields") -> dict:
    """两份标准化/IR JSON 的字段级差异（用于版本变化比较）。"""
    a = json.loads(Path(old_path).read_text(encoding="utf-8")); b = json.loads(Path(new_path).read_text(encoding="utf-8"))
    def index(doc):
        arr = doc.get(key) if isinstance(doc, dict) else []
        if arr is None and isinstance(doc, dict) and isinstance(doc.get("form"), dict):
            arr = doc["form"].get(key)
        out = {}
        for x in (arr or []):
            if isinstance(x, dict):
                k = str(x.get("fieldId") or x.get("id") or x.get("name"))
                out[k] = x
        return out
    ai, bi = index(a), index(b)
    changed = [k for k in set(ai) & set(bi) if json.dumps(ai[k], sort_keys=True, ensure_ascii=False) != json.dumps(bi[k], sort_keys=True, ensure_ascii=False)]
    return {"key": key, "added": sorted(set(bi) - set(ai)), "removed": sorted(set(ai) - set(bi)), "changed": sorted(changed), "unchangedCount": len(set(ai) & set(bi)) - len(changed)}


# --------------------------------------------------------------------------- 5. 验收辅助
def acceptance_check(catalog_path: Path, raw_root: Path, normalized_root: Optional[Path] = None) -> dict:
    cat = json.loads(Path(catalog_path).read_text(encoding="utf-8"))
    cat_forms = cat.get("forms") or []
    active = [f for f in cat_forms if not f.get("deleted")]
    deleted = [f for f in cat_forms if f.get("deleted")]
    raw_root = Path(raw_root)
    missing_raw, raw_files = [], 0
    for f in cat_forms:
        d = raw_root / "forms" / f.get("module", "") / str(f.get("formId"))
        if not d.is_dir():
            missing_raw.append(f.get("formId")); continue
        raw_files += sum(1 for p in d.iterdir() if p.is_file())
    out = {"generatedAt": now_iso(), "catalogTotal": len(cat_forms), "active": len(active), "deleted": len(deleted), "missingRawDirs": len(missing_raw), "rawFiles": raw_files}
    if normalized_root:
        nr = Path(normalized_root)
        missing_norm = [f["formId"] for f in active if not (nr / f.get("module", "") / (str(f["formId"]) + ".json")).exists()]
        out["missingNormalized"] = len(missing_norm)
        out["normalizedCoverage"] = round((len(active) - len(missing_norm)) / max(1, len(active)) * 100, 2)
    out["passed"] = out["missingRawDirs"] == 0 and out.get("missingNormalized", 0) == 0
    return out
