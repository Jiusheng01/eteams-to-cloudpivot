# -*- coding: utf-8 -*-
"""离线测试：不发起任何平台请求；基于既有 raw 证据与临时样本验证采集工具链核心逻辑。

运行： python tests/run_tests.py
输出： tests/RESULTS.json, tests/RESULTS.md
"""
from __future__ import annotations
import json, os, shutil, sys, tempfile, traceback
from pathlib import Path

AGENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AGENT))
from collector import safety as S, normalize as N, ir as I, pipeline as P
from collector.config import Paths, default_form_export_root, default_workflow_export_root
from validators import validate as V

FORM_ROOT = default_form_export_root()
WF_ROOT = default_workflow_export_root()
RESULTS = []

def run(name, fn):
    t0 = __import__("time").time()
    try:
        detail = fn()
        RESULTS.append({"name": name, "passed": True, "ms": round((__import__("time").time() - t0) * 1000), "detail": detail})
    except Exception as e:
        RESULTS.append({"name": name, "passed": False, "ms": round((__import__("time").time() - t0) * 1000), "error": str(e), "trace": traceback.format_exc()[-800:]})

def t_safety_rejects_writes():
    bad = [("POST", "/api/workflow/core/form/formmanage/saveForm"), ("POST", "/api/form/datasources/saveTemplate"),
           ("POST", "/api/bs/workflow/pathdef/rule/condition/saveConditionSet"), ("POST", "/api/form/form/formmanage/deleteForm"),
           ("POST", "/api/form/datasources/updateTemplate"), ("POST", "/api/form/local/form/create"), ("POST", "/api/x/publish"),
           ("POST", "/api/workflow/core/form/formmanager/copyForm"), ("POST", "/api/form/datasources/importDataTemplate"), ("DELETE", "/api/form/formmanage/getForm")]
    rejected = []
    for m, p in bad:
        try:
            S.assert_readonly(m, p)
        except Exception:
            rejected.append((m, p)); continue
        raise AssertionError("write endpoint not rejected: %s %s" % (m, p))
    for m, p in [("POST", "/api/workflow/core/form/formmanage/getFormPage"), ("GET", "/api/workflow/core/form/builder/getFormLayout?formId=1"),
                 ("POST", "/api/formdatareport/form/old/findDeleteField"), ("POST", "/api/excel/formula/detail"), ("POST", "/api/form/datasources/queryDataTemplateById")]:
        S.assert_readonly(m, p)
    return {"rejectedWriteEndpoints": len(rejected), "allowedReadEndpoints": 5}

def t_catalog_requests_all_readonly():
    reqs = P.catalog_requests()
    for r in reqs: S.assert_readonly(r.method, r.path)
    return {"requests": len(reqs), "paths": [r.path for r in reqs]}

def t_ir_old_contract_ledger():
    d = FORM_ROOT / "raw/forms/biaoge/7962678682880711187"
    raw = N.load_form_raw(d, "biaoge"); meta = raw["meta"]
    norm = N.normalize_form(raw, meta)
    doc = I.build_form_ir(norm)
    chk = V.validate_ir_document(doc)
    assert chk["ok"], chk
    caps = doc["capabilities"]
    assert caps["fieldCount"] == 38, caps
    assert caps["relatedPanelCount"] == 4, caps
    assert len(doc["form"]["subforms"]) == 4
    names = [s.get("name") for s in doc["form"]["subforms"]]
    assert all(n in names for n in ("收款记录", "批量收款记录", "开票记录", "退款记录")), names
    return {"fields": caps["fieldCount"], "relatedPanels": caps["relatedPanelCount"], "subformNames": names, "relations": caps["relationCount"], "irVersion": doc["irVersion"]}

def t_ir_new_form():
    d = FORM_ROOT / "raw/forms/workflow/1343495096316158014"
    raw = N.load_form_raw(d, "workflow"); meta = raw["meta"]
    norm = N.normalize_form(raw, meta); doc = I.build_form_ir(norm)
    chk = V.validate_ir_document(doc); assert chk["ok"], chk
    caps = doc["capabilities"]
    assert caps["designerVersion"] if "designerVersion" in caps else True
    assert doc["designerVersion"] == "new"
    assert caps["fieldCount"] == 40, caps
    assert caps["subformCount"] >= 1
    return {"fields": caps["fieldCount"], "subforms": caps["subformCount"], "formulas": caps["formulaCount"], "relations": caps["relationCount"], "events": caps["eventCount"]}

def t_ir_batch_sample():
    ids = [("workflow", "1343495096316158014"), ("workflow", "1322678715168511432"), ("workflow", "798762169432637464"),
           ("workflow", "3505780230795930291"), ("biaoge", "7962678682880711187"), ("biaoge", "3155597513032468371"),
           ("biaoge", "1476375813087611457"), ("biaoge", "1262952712939282433")]
    ok = 0; details = []
    for mod, fid in ids:
        d = FORM_ROOT / "raw/forms" / mod / fid
        if not d.is_dir(): continue
        raw = N.load_form_raw(d, mod); meta = raw.get("meta") or {"formId": fid, "module": mod, "designer": "new" if "layout" in raw else "old"}
        norm = N.normalize_form(raw, meta); doc = I.build_form_ir(norm)
        chk = V.validate_ir_document(doc); assert chk["ok"], (fid, chk)
        ok += 1; details.append({"formId": fid, "designer": doc["designerVersion"], "fields": doc["capabilities"]["fieldCount"]})
    assert ok >= 6, ok
    return {"tested": ok, "details": details}

def t_workflow_ir():
    wdir = Path(WF_ROOT) / "workflows"
    files = sorted(wdir.glob("*.json"))
    assert len(files) == 66, len(files)
    tested = 0; detail = None
    for p in files:
        wf = json.loads(p.read_text(encoding="utf-8"))
        doc = I.build_workflow_ir(wf)
        chk = V.validate_ir_document(doc); assert chk["ok"], (p.name, chk)
        tested += 1
        if doc["capabilities"]["conditionalEdgeCount"] > 0 and detail is None:
            detail = {"workflowId": doc["identity"]["id"], "name": doc["identity"]["name"], **doc["capabilities"], "conditions": len(doc["workflow"]["conditions"])}
    assert detail is not None
    return {"workflowsValidated": tested, "sampleConditionalWorkflow": detail}

def t_snapshot_and_diff():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); src = td / "src"; src.mkdir()
        (src / "a.json").write_text('{"x":1}', encoding="utf-8"); (src / "b.json").write_text('{"y":2}', encoding="utf-8")
        s1 = P.write_snapshot(src, td / "snaps", label="s1")
        s2 = P.write_snapshot(src, td / "snaps", label="s2")
        d0 = P.diff_snapshots(td / "snaps/s1.snapshot.json", td / "snaps/s2.snapshot.json")
        assert d0["identical"] is True
        (src / "b.json").write_text('{"y":3}', encoding="utf-8"); (src / "c.json").write_text('{"z":4}', encoding="utf-8")
        s3 = P.write_snapshot(src, td / "snaps", label="s3")
        d1 = P.diff_snapshots(td / "snaps/s2.snapshot.json", td / "snaps/s3.snapshot.json")
        assert d1["identical"] is False and d1["changedCount"] == 1 and d1["addedCount"] == 1 and d1["removedCount"] == 0, d1
        return {"identicalDiff": d0["identical"], "changedDetected": d1["changed"], "addedDetected": d1["added"]}

def t_doc_diff():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        a = {"fields": [{"fieldId": "1", "name": "A"}, {"fieldId": "2", "name": "B"}]}
        b = {"fields": [{"fieldId": "1", "name": "A2"}, {"fieldId": "3", "name": "C"}]}
        (td / "a.json").write_text(json.dumps(a), encoding="utf-8"); (td / "b.json").write_text(json.dumps(b), encoding="utf-8")
        d = P.diff_normalized_docs(td / "a.json", td / "b.json")
        assert d["added"] == ["3"] and d["removed"] == ["2"] and d["changed"] == ["1"], d
        return d

def t_resume_planning():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td); root = td / "raw"
        (root / "forms/workflow/1001").mkdir(parents=True); (root / "forms/workflow/1001/_meta.json").write_text('{"status":"complete"}', encoding="utf-8")
        (root / "forms/workflow/1002").mkdir(parents=True); (root / "forms/workflow/1002/_meta.json").write_text('{"status":"partial"}', encoding="utf-8")
        cat = {"forms": [{"formId": "1001", "module": "workflow"}, {"formId": "1002", "module": "workflow"}, {"formId": "1003", "module": "workflow"}], "deletedForms": []}
        plan = P.plan_form_collection(cat, root, incremental=True)
        assert [x["formId"] for x in plan["skip"]] == ["1001"] and [x["formId"] for x in plan["todo"]] == ["1002", "1003"], plan
        plan2 = P.plan_form_collection(cat, root, incremental=False)
        assert len(plan2["todo"]) == 3
        return {"skipped": [x["formId"] for x in plan["skip"]], "todo": [x["formId"] for x in plan["todo"]], "fullTodo": len(plan2["todo"])}

def t_referential_and_sensitive():
    ref = V.check_referential_integrity(["1", "2"], [{"sourceFormId": "1", "fieldName": "f", "targetFormId": "2"}, {"sourceFormId": "1", "fieldName": "g", "targetFormId": "999"}, {"sourceFormId": "1", "fieldName": "h", "targetFormId": None}])
    assert ref["danglingCount"] == 1 and ref["emptyTargetCount"] == 1, ref
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "bad.json").write_text('{"header":"' + 'Cook' + 'ie: SESSION=abcdef1234567890"}', encoding="utf-8")
        (td / "good.json").write_text('{"name":"ok"}', encoding="utf-8")
        s1 = V.scan_sensitive([td]); assert s1["hitCount"] == 1 and not s1["ok"], s1
        (td / "bad.json").unlink()
        s2 = V.scan_sensitive([td]); assert s2["ok"] and s2["hitCount"] == 0, s2
    return {"danglingDetected": ref["danglingCount"], "emptyDetected": ref["emptyTargetCount"], "sensitiveDetected": 1, "cleanAfterRemoval": True}

def t_acceptance_existing():
    cat = json.loads((FORM_ROOT / "catalog/form-catalog.json").read_text(encoding="utf-8"))
    acc = V.acceptance_summary(cat, FORM_ROOT / "raw", FORM_ROOT / "normalized/forms")
    assert acc["active"] == 157 and acc["deleted"] == 23 and acc["rawCoverage"] == 100.0 and acc["normalizedCoverage"] == 100.0, acc
    assert acc["passed"] is True
    return {k: acc[k] for k in ("active", "deleted", "rawCoverage", "normalizedCoverage", "passed")}

def t_normalize_all_raw_stats():
    stats = P.normalize_raw_tree(FORM_ROOT / "raw", None) if False else None
    # 在临时目录重放全部 180 个 raw 的标准化，验证可复现
    with tempfile.TemporaryDirectory() as td:
        st = P.normalize_raw_tree(FORM_ROOT / "raw", Path(td) / "norm")
        assert st["failed"] == 0, st["errors"][:3]
        assert st["total"] == 180 and st["byDesigner"].get("old") == 63 and st["byDesigner"].get("new") == 117, st
        return {"total": st["total"], "ok": st["ok"], "byDesigner": st["byDesigner"]}

for name, fn in [
    ("safety_write_rejection", t_safety_rejects_writes),
    ("catalog_requests_readonly", t_catalog_requests_all_readonly),
    ("ir_old_contract_ledger_relatedPanels", t_ir_old_contract_ledger),
    ("ir_new_form", t_ir_new_form),
    ("ir_batch_samples", t_ir_batch_sample),
    ("workflow_ir_66", t_workflow_ir),
    ("snapshot_and_diff", t_snapshot_and_diff),
    ("doc_diff", t_doc_diff),
    ("resume_planning", t_resume_planning),
    ("referential_and_sensitive", t_referential_and_sensitive),
    ("acceptance_existing_export", t_acceptance_existing),
    ("normalize_all_raw_replay", t_normalize_all_raw_stats),
]:
    run(name, fn)

passed = sum(1 for r in RESULTS if r["passed"]); total = len(RESULTS)
out = {"generatedAt": __import__("datetime").datetime.now().isoformat(timespec="seconds"), "passed": passed, "total": total, "allPassed": passed == total, "environment": {"formRoot": str(FORM_ROOT), "workflowRoot": str(WF_ROOT), "python": sys.version.split()[0]}, "results": RESULTS}
(Path(__file__).parent / "RESULTS.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
md = ["# 测试结果（离线，无平台写请求）\n", f"- 生成时间：{out['generatedAt']}", f"- 通过：**{passed}/{total}**  allPassed={out['allPassed']}", "", "| 测试 | 结果 | 耗时ms | 摘要 |", "| --- | --- | ---: | --- |"]
for r in RESULTS:
    detail = json.dumps(r.get("detail"), ensure_ascii=False) if r["passed"] else r.get("error", "")[:200]
    md.append(f"| {r['name']} | {'PASS' if r['passed'] else 'FAIL'} | {r['ms']} | {detail[:220]} |")
(Path(__file__).parent / "RESULTS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print(json.dumps({"passed": passed, "total": total, "allPassed": out["allPassed"], "failed": [r["name"] + ': ' + str(r.get("error") or r.get("trace"))[:300] for r in RESULTS if not r["passed"]]}, ensure_ascii=False, indent=1))
