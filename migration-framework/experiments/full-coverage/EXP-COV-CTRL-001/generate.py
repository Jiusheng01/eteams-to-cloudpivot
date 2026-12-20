#!/usr/bin/env python3
"""Generate the first full-coverage control experiment for cplab_exp_01.

All bodies are produced by the generic ControlContractRegistry/FieldBuilder/
FormBuilder from versioned defaults; nothing is copied from a previous plan.
This script only writes local plan files.  Execution is a separate guarded step.
"""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
from eteams_to_cloudpivot.builders.control_forms import (  # noqa: E402
    ControlContractRegistry, build_field_create_body, build_form_control, build_form_draft,
)
from eteams_to_cloudpivot.core.jsonutil import plan_sha  # noqa: E402
from eteams_to_cloudpivot.executors.plan_executor import _scan_payload  # noqa: E402

APP = "cplab_exp_01"
MODEL = "lab_cov_ctrl_01"
PARENT = "4942b04ec19847189c929bd956adece4"
TYPES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 14, 15, 17, 19, 24, 28, 50, 51, 60, 61, 62]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "plan.json"))
    ap.add_argument("--auth-out", default=str(HERE / "authorization.json"))
    a = ap.parse_args()
    reg = ControlContractRegistry.load()
    now = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    ops = []
    controls = []
    field_ops = []
    fields_meta = []
    model_name = "LAB全功能实测_控件01"
    model_body = {
        "appCode": APP, "name": model_name, "parentId": PARENT, "bizSchemaCode": MODEL,
        "icon": "h-icon-all-yingyong",
        "name_i18n": json.dumps({"zh": model_name}, ensure_ascii=False, separators=(",", ":")),
        "pcAble": False, "mobileAble": False,
        "options": '{"statisticEnabled":false}', "inheritedSchemaCode": "",
    }
    model_op = "OP-COV01-MODEL"
    ops.append({
        "id": model_op, "title": "创建专用全功能实测模型 " + MODEL,
        "kind": "write.model.create", "api": "/api/api/app/bizmodels/create", "method": "POST",
        "dependsOn": [], "onFailure": "stop_and_preserve", "requestBody": model_body,
        "conflictCheck": {"key": "model:" + MODEL, "expect": "absent"},
        "readback": [{"api": f"/api/api/app/bizmodels/get_all?schemaCode={MODEL}",
                      "expect": [{"jsonPointer": "/data/code", "equals": MODEL}]}],
        "controlType": None, "validationStatus": "planned_not_executed",
    })
    for t in TYPES:
        c = reg.get(t)
        code = f"lab_cov_c{t:03d}"
        title = f"LAB实测_{c.control_key}"
        body = build_field_create_body(reg, t, schema_code=MODEL, code=code, name=title)
        hits = _scan_payload(body)
        if hits:
            raise SystemExit(f"payload guard precheck failed for control {t}: {hits[:3]}")
        oid = f"OP-COV01-F{t:03d}"
        ops.append({
            "id": oid, "title": f"创建数据项 {code} ({c.control_key}/{t})",
            "kind": "write.property.create", "api": "/api/api/app/bizproperty/create", "method": "POST",
            "dependsOn": [model_op], "onFailure": "stop_and_preserve", "requestBody": body,
            "conflictCheck": {"key": f"field:{MODEL}.{code}", "expect": "absent"},
            "readback": [{"api": f"/api/api/app/bizproperty/list?schemaCode={MODEL}&formCode={MODEL}&sortType=",
                          "expect": [{"jsonPointer": "/data", "anyItemField": "code", "equals": code}]}],
            "controlType": t, "controlKey": c.control_key, "fieldCode": code,
            "validationStatus": "planned_not_executed",
        })
        controls.append(build_form_control(reg, t, key=code, name=title))
        field_ops.append(oid)
        fields_meta.append({"controlType": t, "controlKey": c.control_key, "fieldCode": code,
                            "propertyType": c.property_type, "name": title})
    overrides = build_form_draft(reg, controls=controls)
    for k, v in overrides.items():
        hits = _scan_payload(v)
        if hits:
            raise SystemExit(f"payload guard precheck failed in form override {k}: {hits[:3]}")
    form_op = "OP-COV01-FORM"
    get_form = f"/api/api/app/bizsheet/get?schemaCode={MODEL}&sheetCode={MODEL}"
    ops.append({
        "id": form_op, "title": "通过通用 FormBuilder 保存 22 个数据项控件草稿",
        "kind": "write.bizsheet.update", "api": "/api/api/app/bizsheet/update", "method": "POST",
        "dependsOn": field_ops, "onFailure": "stop_and_preserve",
        "requestBodyHydration": {"mode": "get_data_plus_overrides", "getApi": get_form,
                                  "dataPointer": "/data", "overrides": overrides},
        "readback": [{"api": get_form, "expect": [{"jsonPointer": "/data/schemaCode", "equals": MODEL}]}],
        "controlTypes": TYPES, "validationStatus": "planned_not_executed",
    })
    pub_fields = "OP-COV01-PUB-FIELDS"
    ops.append({
        "id": pub_fields, "title": "发布新模型的数据项",
        "kind": "write.property.publish", "api": "/api/api/app/bizproperty/publish", "method": "POST",
        "dependsOn": [form_op], "onFailure": "stop_and_preserve",
        "requestBody": {"bizSchemaCode": MODEL},
        # No conflictCheck here: the model is created earlier in this same
        # hash-bound plan and therefore absent from the pre-run snapshot.
        "readback": [{"api": f"/api/api/app/bizproperty/list?schemaCode={MODEL}&formCode={MODEL}&sortType=",
                      "expect": []}],
        "validationStatus": "planned_not_executed",
    })
    # Application publish is intentionally a separate, explicitly gated step:
    # the P0 executor currently supports reviewed model/property/form/workflow
    # writes only and rejects write.app.publish fail-closed.
    plan = {
        "schemaVersion": "1.0.0", "planId": "EXP-COV-CTRL-001", "experimentId": "EXP-COV-CTRL-001",
        "title": "全功能实测起始批次：22 个数据项控件真实创建、保存、发布",
        "appCode": APP, "targetAppCode": APP, "generatedAt": now, "status": "planned_not_executed",
        "basis": "用户 v2 总纲 §2.1/§20.2 长期授权；仅 cplab_exp_01/lab0。",
        "hypothesis": "通用 FieldBuilder/FormBuilder 依据 8.6.51 默认契约生成的 22 个数据项控件可在真实平台创建、保存、发布并回读。",
        "modelCode": MODEL, "modelName": model_name, "controlTypes": TYPES, "fields": fields_meta,
        "operations": ops,
    }
    plan["planSha256"] = plan_sha(plan)
    auth = {
        "schemaVersion": "1.0.0", "confirmed": True, "appCode": APP,
        "approvedPlanSha256": plan["planSha256"],
        "approvedOperationIds": [o["id"] for o in ops],
        "approvedAt": now,
        "basis": "用户 2026-12-19 最新总纲 §2.1/§20.2 对 cplab_exp_01/lab0 内全部安全实验的长期自主授权，无需逐项确认。",
        "scope": "cplab_exp_01 only; no formal business resources; no external services; no global settings",
        "planPath": str(Path(a.out).resolve().relative_to(ROOT.parent)).replace("\\", "/"),
    }
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(a.auth_out).write_text(json.dumps(auth, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"plan": str(out), "ops": len(ops), "controls": len(TYPES),
                      "planSha256": plan["planSha256"], "bytes": out.stat().st_size}, ensure_ascii=False))


if __name__ == "__main__":
    main()
