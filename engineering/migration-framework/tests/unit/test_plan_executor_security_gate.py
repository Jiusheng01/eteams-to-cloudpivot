"""P0 pre-write SecurityGate integration tests for PlanExecutor (offline, scripted transport).

Covers the mandatory pre-POST gate on the final (hydrated) body, the descriptor mapping for
every reviewed plan op kind, negative security cases with zero POST evidence, and a control
case proving an allowed op still executes once and is read back.
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
import unittest
import uuid
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from eteams_to_cloudpivot.adapters.base import TransportResponse  # noqa: E402
from eteams_to_cloudpivot.core.jsonutil import plan_sha  # noqa: E402
from eteams_to_cloudpivot.executors import plan_executor as pe  # noqa: E402
from eteams_to_cloudpivot.executors.plan_executor import PlanExecutor, build_security_descriptor  # noqa: E402
from eteams_to_cloudpivot.executors.live_snapshot import LiveSnapshot  # noqa: E402
from eteams_to_cloudpivot.security import (  # noqa: E402
    AuditLogger, GateDecision, SecurityGate, SecurityPolicy, codes,
)

LAB = "cplab_exp_01"
NS = "lab0"
ORIGIN = "https://cloudpivot.example.invalid"
_LIVE_RUN = _ROOT / "artifacts" / "runs" / "RUN-20261219-0004-V2-REL"
_PLAN = _ROOT / "experiments" / "NEXT_EXECUTION_PLAN_v2.json"


def _tmp_run() -> Path:
    path = Path(__file__).resolve().parent / ("_tmp_gate_" + uuid.uuid4().hex)
    path.mkdir(parents=True, exist_ok=False)
    return path


def base_state():
    return {
        "schemaVersion": "1.0.0", "appCode": LAB,
        "models": ["lab_model_a"], "forms": ["lab_model_a"],
        "workflows": [],
        "resourceKeys": ["app:" + LAB, "model:lab_model_a", "form:lab_model_a",
                         "field:lab_model_a.name", "field:lab_model_a.lab_col_1"],
    }


def form_body(**over):
    body = {"id": "form-1", "schemaCode": "lab_model_a", "draftAttributesJson": "{}", "draftViewJson": "[]"}
    body.update(over)
    return body


def form_op(op_id="OP-S", **over):
    op = {"id": op_id, "kind": "write.bizsheet.update", "api": "/api/api/app/bizsheet/update",
          "method": "POST", "dependsOn": [], "onFailure": "stop_and_preserve",
          "requestBodyHydration": {"mode": "get_data_plus_overrides", "getApi": "/api/api/app/bizsheet/get?schemaCode=lab_model_a&sheetCode=lab_model_a",
                                   "dataPointer": "/data", "overrides": {"draftViewJson": "[]"}},
          "readback": [{"api": "/api/api/app/bizsheet/get?schemaCode=lab_model_a&sheetCode=lab_model_a", "expect": []}]}
    op.update(over)
    return op


def prop_op(op_id="OP-P", body=None):
    b = {"appCode": LAB, "schemaCode": "lab_model_a", "code": "lab_col_new", "name": "new col"}
    if body:
        b.update(body)
    return {"id": op_id, "kind": "write.property.create", "api": "/api/api/app/bizproperty/create", "method": "POST",
            "dependsOn": [], "onFailure": "stop_and_preserve", "requestBody": b,
            "readback": [{"api": "/api/api/app/bizproperty/list?schemaCode=lab_model_a&formCode=lab_model_a&sortType=", "expect": []}]}


def model_op(op_id="OP-M", schema="lab_model_new"):
    return {"id": op_id, "kind": "write.model.create", "api": "/api/api/app/bizmodels/create", "method": "POST",
            "dependsOn": [], "onFailure": "stop_and_preserve",
            "requestBody": {"appCode": LAB, "bizSchemaCode": schema, "name": "lab model", "parentId": "group_1"},
            "readback": [{"api": "/api/api/app/bizmodels/get_all?schemaCode=" + schema, "expect": []}]}


def workflow_update_op():
    return {"id": "OP-WFU", "kind": "write.workflow.update", "api": "/api/api/workflow/update", "method": "POST",
            "dependsOn": [], "onFailure": "stop_and_preserve",
            "requestBodyHydration": {"mode": "get_data_plus_overrides", "getApi": "/api/api/workflow/get_draft?workflowCode=lab_wf_a",
                                     "dataPointer": "/data", "overrides": {"workflowName": "LAB WF"}},
            "readback": [{"api": "/api/api/workflow/get_draft?workflowCode=lab_wf_a", "expect": []}]}


def publish_op(op_id="OP-PUB", body=None, kind="write.property.publish"):
    return {"id": op_id, "kind": kind, "api": "/api/api/app/bizproperty/publish", "method": "POST", "dependsOn": [],
            "onFailure": "stop_and_preserve", "requestBody": body or {"bizSchemaCode": "lab_model_a"},
            "readback": [{"api": "/api/api/app/bizmodels/get_all?schemaCode=lab_model_a", "expect": []}]}


class ScriptedTransport:
    """In-memory transport that records every call; answers GET from a fixed table."""

    def __init__(self, gets=None, *, write_status=200, write_body=None, fail_readback=False):
        self.gets = dict(gets or {})
        self.calls = []
        self.write_status = write_status
        self.write_body = {"errcode": 0, "errmsg": "ok"} if write_body is None else write_body
        self.fail_readback = fail_readback
        self.mutated = {}

    def request_json(self, method, api, body=None):
        self.calls.append((method, api, copy.deepcopy(body)))
        if method == "POST":
            return TransportResponse(status=self.write_status, body=copy.deepcopy(self.write_body))
        if self.fail_readback:
            return TransportResponse(status=500, body={"errcode": 500, "errmsg": "readback down"})
        data = self.gets.get(api)
        if data is None:
            # a generic successful readback/list response
            return TransportResponse(status=200, body={"errcode": 0, "data": []})
        return TransportResponse(status=200, body=copy.deepcopy(data))

    def request_bytes(self, *a, **k):  # pragma: no cover - not used by PlanExecutor
        raise NotImplementedError

    @property
    def posts(self):
        return [c for c in self.calls if c[0] == "POST"]

    @property
    def gets_calls(self):
        return [c for c in self.calls if c[0] == "GET"]


def make_plan(ops, app=LAB, namespace=NS):
    plan = {"appCode": app, "target": {"appCode": app, "namespace": namespace}, "operations": ops}
    plan["planSha256"] = plan_sha(plan)
    return plan


class _Base(unittest.TestCase):
    def setUp(self):
        self.run_dir = _tmp_run()
        self.addCleanup(shutil.rmtree, self.run_dir, True)

    def executor(self, plan, transport, **kw):
        kw.setdefault("authorized", True)
        kw.setdefault("allowed_operation_ids", [o["id"] for o in plan["operations"]])
        return PlanExecutor(plan, transport, self.run_dir, **kw)

    def audit_records(self):
        return AuditLogger(self.run_dir / "security-audit.jsonl").read_records()

    def assertAuditChainOk(self, expected_count=None):
        v = AuditLogger(self.run_dir / "security-audit.jsonl").verify()
        self.assertTrue(v.ok, v)
        if expected_count is not None:
            self.assertEqual(v.count, expected_count)
        return v


class PositiveControlTests(_Base):
    def test_allowed_form_update_executes_once_after_hydration_and_reads_back(self):
        get_api = form_op()["requestBodyHydration"]["getApi"]
        hydrated = {"errcode": 0, "data": form_body(draftAttributesJson="{\"a\":1}")}
        tr = ScriptedTransport({get_api: hydrated})
        ex = self.executor(make_plan([form_op()]), tr)
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertEqual(res["status"], "completed")
        self.assertEqual(len(tr.posts), 1)
        _, api, body = tr.posts[0]
        self.assertEqual(api, "/api/api/app/bizsheet/update")
        self.assertEqual(body, {"id": "form-1", "schemaCode": "lab_model_a", "draftAttributesJson": "{\"a\":1}", "draftViewJson": "[]"})
        self.assertEqual(len(tr.gets_calls), 2)
        self.assertEqual(tr.gets_calls[0][1], get_api)
        self.assertTrue(tr.gets_calls[1][1].startswith("/api/api/app/bizsheet/get?"))
        records = self.audit_records()
        self.assertEqual(len(records), 1)
        self.assertTrue(records[0]["allowed"])
        self.assertEqual(records[0]["caller"], "PlanExecutor")
        self.assertEqual(records[0]["action"], "OP-S")
        self.assertEqual(records[0]["metadata"]["operation_kind"], "write.bizsheet.update")
        self.assertAuditChainOk(1)

    def test_allowed_property_create_executes_once(self):
        tr = ScriptedTransport()
        ex = self.executor(make_plan([prop_op()]), tr)
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertEqual(len(tr.posts), 1)
        self.assertEqual(tr.posts[0][2]["code"], "lab_col_new")
        self.assertEqual(len(tr.gets_calls), 1)

    def test_gate_receives_final_hydrated_body_kind_api_scope_resource_and_ledger(self):
        get_api = form_op()["requestBodyHydration"]["getApi"]
        hydrated = {"errcode": 0, "data": form_body(draftAttributesJson="{\"a\":1}")}
        seen = []

        class SpyGate:
            audit_logger = None

            def check_request(self, request):
                seen.append(request)
                return SecurityGate.from_policy_file().check_request(request)

        tr = ScriptedTransport({get_api: hydrated})
        ex = self.executor(make_plan([form_op()]), tr, security_gate=SpyGate())
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertEqual(len(seen), 1)
        req = seen[0]
        self.assertEqual(req["method"], "POST")
        self.assertEqual(req["api"], "/api/api/app/bizsheet/update")
        self.assertEqual(req["kind"], "write.bizsheet.update")
        self.assertEqual(req["appCode"], LAB)
        self.assertEqual(req["namespace"], NS)
        self.assertEqual(req["body"], tr.posts[0][2])  # final body == body the gate saw
        self.assertEqual(req["body"]["draftAttributesJson"], "{\"a\":1}")  # hydrated value
        self.assertEqual(req["resource"], {"appCode": LAB, "namespace": NS, "schemaCode": "lab_model_a", "resourceType": "form", "resourceId": "form:lab_model_a"})
        self.assertTrue(req["ledger"])
        self.assertIn({"appCode": LAB, "namespace": NS, "schemaCode": "lab_model_a", "resourceType": "model", "resourceId": "lab_model_a"}, req["ledger"])
        self.assertIs(req["dryRun"], False)
        self.assertIs(req["labOnly"], True)
        self.assertEqual(req["currentState"], hydrated["data"])

    def test_model_create_establishes_form_row_for_following_update(self):
        ops = [model_op(), form_op(op_id="OP-S", requestBodyHydration={"mode": "get_data_plus_overrides", "getApi": "/api/api/app/bizsheet/get?schemaCode=lab_model_new&sheetCode=lab_model_new", "dataPointer": "/data", "overrides": {"draftViewJson": "[]"}}, dependsOn=["OP-M"]),
               prop_op(op_id="OP-P", body={"schemaCode": "lab_model_new"} ) | {"dependsOn": ["OP-M"]}]
        get_api = ops[1]["requestBodyHydration"]["getApi"]
        tr = ScriptedTransport({get_api: {"errcode": 0, "data": {"id": "form-new", "schemaCode": "lab_model_new", "draftAttributesJson": "{}"}}})
        ex = self.executor(make_plan(ops), tr)
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertEqual(len(tr.posts), 3)
        self.assertEqual(len(self.audit_records()), 3)
        self.assertAuditChainOk(3)

    def test_workflow_update_with_known_workflow_ledger_allowed(self):
        ledger = pe.ledger_from_state(base_state()) + [{"appCode": LAB, "namespace": NS, "schemaCode": "lab_model_a", "resourceType": "workflow", "resourceId": "workflow:lab_wf_a"}]
        get_api = workflow_update_op()["requestBodyHydration"]["getApi"]
        tr = ScriptedTransport({get_api: {"errcode": 0, "data": {"id": "wf-1", "schemaCode": "lab_model_a", "workflowCode": "lab_wf_a"}}})
        ex = self.executor(make_plan([workflow_update_op()]), tr, resource_ledger=ledger)
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertEqual(len(tr.posts), 1)
        self.assertEqual(tr.posts[0][2]["workflowCode"], "lab_wf_a")

    def test_publish_operation_goes_through_gate(self):
        tr = ScriptedTransport()
        ex = self.executor(make_plan([publish_op()]), tr)
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertEqual(len(tr.posts), 1)
        rec = self.audit_records()[0]
        self.assertTrue(rec["allowed"])
        self.assertEqual(rec["metadata"]["operation_kind"], "write.property.publish")

    def test_permission_function_array_goes_through_prewrite_gate(self):
        dto = {"schemaCode": "lab_model_a", "functionCode": "lab_model_a",
               "permissionGroupId": "group-lab", "visibleConfig": {"pcAble": True, "mobileAble": True}}
        op = {"id": "OP-PERM", "kind": "write.permission.function",
              "api": "/api/api/system/permission/update_function", "method": "POST",
              "dependsOn": [], "onFailure": "stop_and_preserve", "requestBody": [dto],
              "readback": [{"api": "/api/api/system/permission/get_apppackage?appCode=" + LAB, "expect": []}]}
        tr = ScriptedTransport()
        ex = self.executor(make_plan([op]), tr)
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertEqual(len(tr.posts), 1)
        rec = self.audit_records()[0]
        self.assertTrue(rec["allowed"])
        self.assertEqual(rec["metadata"]["operation_kind"], "write.permission.function")


class FailClosedNegativeTests(_Base):
    def _assert_no_post_and_audited(self, ex, tr, expected_code=None):
        res = ex.execute(base_state())
        self.assertFalse(res["executed"], res)
        self.assertIn(res["status"], ("stopped", "rejected"), res)
        self.assertEqual(len(tr.posts), 0, tr.posts)
        records = self.audit_records()
        self.assertGreaterEqual(len(records), 1)
        self.assertFalse(records[-1]["allowed"])
        if expected_code is not None:
            self.assertIn(expected_code, records[-1]["codes"])
        self.assertAuditChainOk()
        return res, records[-1]

    def test_explicit_none_gate_denied_before_any_call(self):
        tr = ScriptedTransport()
        ex = self.executor(make_plan([prop_op()]), tr, security_gate=None)
        res, rec = self._assert_no_post_and_audited(ex, tr, pe.GATE_UNAVAILABLE)
        self.assertEqual(res["status"], "rejected")
        self.assertTrue(any("security gate unavailable" in e for e in res["preflightErrors"]))
        self.assertEqual(len(tr.calls), 0)

    def test_unconstructible_default_gate_denied_and_audited(self):
        tr = ScriptedTransport()
        ex = self.executor(make_plan([prop_op()]), tr, policy_path=self.run_dir / "missing-policy.json")
        self.assertIsNone(ex.security_gate)
        res, rec = self._assert_no_post_and_audited(ex, tr, pe.GATE_UNAVAILABLE)
        self.assertEqual(res["status"], "rejected")
        self.assertEqual(len(tr.calls), 0)

    def test_default_gate_is_constructed_when_omitted(self):
        ex = self.executor(make_plan([prop_op()]), ScriptedTransport())
        self.assertIsInstance(ex.security_gate, SecurityGate)
        self.assertEqual(ex.security_gate.policy.lab_app_code, LAB)

    def test_injected_gate_returning_deny_blocks_post(self):
        class DenyGate:
            audit_logger = None

            def check_request(self, request):
                return GateDecision.deny(["policy says no"], ["UNIT_DENY"], operation=request.get("kind", ""))

        tr = ScriptedTransport()
        ex = self.executor(make_plan([prop_op()]), tr, security_gate=DenyGate())
        res, rec = self._assert_no_post_and_audited(ex, tr, "UNIT_DENY")
        self.assertIn("security gate denied", res["reason"])

    def test_gate_exception_fails_closed(self):
        class BoomGate:
            audit_logger = None

            def check_request(self, request):
                raise RuntimeError("gate exploded with secret=abc")

        tr = ScriptedTransport()
        ex = self.executor(make_plan([prop_op()]), tr, security_gate=BoomGate())
        res, rec = self._assert_no_post_and_audited(ex, tr, pe.GATE_EVALUATION_ERROR)
        self.assertNotIn("secret=abc", json.dumps(rec, ensure_ascii=False))

    def test_gate_returning_non_decision_or_truthy_garbage_fails_closed(self):
        for value in (object(), True, None, {"allowed": True}):
            with self.subTest(value=type(value).__name__):
                run_dir = _tmp_run()
                self.addCleanup(shutil.rmtree, run_dir, True)

                class GarbageGate:
                    audit_logger = None

                    def check_request(self, request):
                        return value

                tr = ScriptedTransport()
                ex = PlanExecutor(make_plan([prop_op()]), tr, run_dir, authorized=True, allowed_operation_ids=["OP-P"], security_gate=GarbageGate())
                res = ex.execute(base_state())
                self.assertFalse(res["executed"], res)
                self.assertEqual(len(tr.posts), 0)
                records = AuditLogger(run_dir / "security-audit.jsonl").read_records()
                self.assertFalse(records[-1]["allowed"])

    def test_unmapped_kind_fails_closed_with_audit(self):
        ops = [{"id": "OP-X", "kind": "write.custom.unknown", "api": "/api/api/app/bizmodels/create", "method": "POST", "dependsOn": [],
                "onFailure": "stop_and_preserve", "requestBody": {"bizSchemaCode": "lab_model_x"},
                "readback": [{"api": "/api/api/app/bizmodels/get_all?schemaCode=lab_model_x", "expect": []}]}]
        tr = ScriptedTransport()
        ex = self.executor(make_plan(ops), tr)
        res, rec = self._assert_no_post_and_audited(ex, tr, pe.DESCRIPTOR_UNSUPPORTED)
        self.assertIn("write.custom.unknown", res["reason"])

    def test_app_publish_lab_app_allowed_and_foreign_app_denied(self):
        op = {"id": "OP-APPPUB", "kind": "write.app.publish", "api": "/api/api/app/apppackage/publish", "method": "POST", "dependsOn": [],
              "onFailure": "stop_and_preserve", "requestBody": {"appCode": LAB},
              "readback": [{"api": "/api/api/app/apppackage/get?appCode=" + LAB, "expect": []}]}
        tr = ScriptedTransport()
        run_dir = _tmp_run()
        self.addCleanup(shutil.rmtree, run_dir, True)
        ex = PlanExecutor(make_plan([op]), tr, run_dir, authorized=True,
                          allowed_operation_ids=["OP-APPPUB"])
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertEqual(len(tr.posts), 1)
        rec = AuditLogger(run_dir / "security-audit.jsonl").read_records()
        self.assertTrue(rec[-1]["allowed"])

        foreign = {"id": "OP-APPPUB", "kind": "write.app.publish", "api": "/api/api/app/apppackage/publish", "method": "POST", "dependsOn": [],
                   "onFailure": "stop_and_preserve", "requestBody": {"appCode": "production_app"},
                   "readback": [{"api": "/api/api/app/apppackage/get?appCode=production_app", "expect": []}]}
        tr2 = ScriptedTransport()
        run_dir2 = _tmp_run()
        self.addCleanup(shutil.rmtree, run_dir2, True)
        ex2 = PlanExecutor(make_plan([foreign]), tr2, run_dir2, authorized=True,
                           allowed_operation_ids=["OP-APPPUB"])
        res2 = ex2.execute(base_state())
        self.assertFalse(res2["executed"])
        self.assertEqual(len(tr2.posts), 0)
        self.assertIn("foreign appCode", str(res2))

    def test_permission_runtime_import_and_query_write_paths_are_fail_closed(self):
        cases = [
            ("write.workflow.permission", "/api/api/system/permission/update_function"),
            ("runtime.businessrule.execute", "/api/api/runtime/business_rule/execute"),
            ("write.import.package", "/api/api/app/apppackage/import"),
            ("write.query.update", "/api/api/app/query/update"),
        ]
        for kind, api in cases:
            with self.subTest(kind=kind):
                run_dir = _tmp_run()
                self.addCleanup(shutil.rmtree, run_dir, True)
                op = {"id": "OP-X", "kind": kind, "api": api, "method": "POST", "dependsOn": [],
                      "onFailure": "stop_and_preserve", "requestBody": {"schemaCode": "lab_model_a"},
                      "readback": [{"api": "/api/api/app/bizmodels/get_all?schemaCode=lab_model_a", "expect": []}]}
                tr = ScriptedTransport()
                ex = PlanExecutor(make_plan([op]), tr, run_dir, authorized=True, allowed_operation_ids=["OP-X"])
                res = ex.execute(base_state())
                self.assertFalse(res["executed"], res)
                self.assertEqual(len(tr.posts), 0)
                records = AuditLogger(run_dir / "security-audit.jsonl").read_records()
                self.assertGreaterEqual(len(records), 1)
                self.assertFalse(records[-1]["allowed"])
                self.assertTrue(AuditLogger(run_dir / "security-audit.jsonl").verify().ok)

    def test_query_update_kind_has_no_reviewed_descriptor(self):
        op = {"id": "OP-Q", "kind": "write.query.update", "api": "/api/api/app/query/update", "method": "POST", "dependsOn": [],
              "onFailure": "stop_and_preserve",
              "requestBodyHydration": {"mode": "get_data_plus_overrides", "getApi": "/api/api/app/query/get?schemaCode=lab_model_a&code=lab_model_a",
                                       "dataPointer": "/data", "overrides": {"queryColumns": []}},
              "readback": [{"api": "/api/api/app/query/get?schemaCode=lab_model_a&code=lab_model_a", "expect": []}]}
        tr = ScriptedTransport({op["requestBodyHydration"]["getApi"]: {"errcode": 0, "data": {"code": "lab_model_a", "schemaCode": "lab_model_a"}}})
        ex = self.executor(make_plan([op]), tr)
        res, rec = self._assert_no_post_and_audited(ex, tr, pe.DESCRIPTOR_UNSUPPORTED)
        self.assertEqual(res["status"], "stopped")

    def test_forged_lab_prefix_property_under_unknown_schema_denied(self):
        op = prop_op(body={"schemaCode": "lab_not_in_ledger", "code": "lab_forged_col"})
        tr = ScriptedTransport()
        ex = self.executor(make_plan([op]), tr)
        res, rec = self._assert_no_post_and_audited(ex, tr)
        self.assertTrue(any(c in rec["codes"] for c in (codes.RESOURCE_FORGED_PREFIX, codes.RESOURCE_UNKNOWN, codes.UNKNOWN_SCHEMA_REFERENCE, pe.DESCRIPTOR_INVALID)), rec["codes"])

    def test_foreign_plan_appcode_rejected(self):
        tr = ScriptedTransport()
        ex = self.executor(make_plan([prop_op()], app="crm_prod", namespace="prod"), tr)
        res, rec = self._assert_no_post_and_audited(ex, tr, pe.PREFLIGHT_REJECTED)
        self.assertEqual(len(tr.calls), 0)

    def test_foreign_appcode_in_body_denied(self):
        # Nested JSON string: legacy preflight only scans plain dict keys, the gate decodes it.
        body = {"options": json.dumps({"appCode": "crm_prod"})}
        tr = ScriptedTransport()
        ex = self.executor(make_plan([prop_op(body=body)]), tr)
        res, rec = self._assert_no_post_and_audited(ex, tr)
        self.assertTrue(any(c in rec["codes"] for c in (codes.FOREIGN_APP_REFERENCE, codes.HIDDEN_FORMAL_REFERENCE)), rec["codes"])
        self.assertEqual(res["status"], "stopped")

    def test_foreign_appcode_only_in_hydration_denied_zero_post(self):
        get_api = form_op()["requestBodyHydration"]["getApi"]
        hydrated = {"errcode": 0, "data": form_body(draftAttributesJson="{\"appCode\":\"crm_prod\"}")}
        tr = ScriptedTransport({get_api: hydrated})
        ex = self.executor(make_plan([form_op()]), tr)
        res, rec = self._assert_no_post_and_audited(ex, tr)
        self.assertTrue(any(c in rec["codes"] for c in (codes.FOREIGN_APP_REFERENCE, codes.HIDDEN_FORMAL_REFERENCE)), rec["codes"])
        self.assertEqual(len(tr.gets_calls), 1)  # hydration GET happened, POST did not

    def test_external_url_only_in_hydration_denied_zero_post(self):
        get_api = form_op()["requestBodyHydration"]["getApi"]
        hydrated = {"errcode": 0, "data": form_body(draftAttributesJson="{\"x\":\"https://evil.example/hook\"}")}
        tr = ScriptedTransport({get_api: hydrated})
        ex = self.executor(make_plan([form_op()]), tr)
        res, rec = self._assert_no_post_and_audited(ex, tr, codes.EXTERNAL_SERVICE_FORBIDDEN)
        self.assertEqual(len(tr.posts), 0)

    def test_notification_and_callback_fields_denied(self):
        for field, value, code in (("sendNotification", True, codes.NOTIFICATION_FORBIDDEN),
                                   ("callbackUrl", "evil.example/cb", codes.EXTERNAL_SERVICE_FORBIDDEN)):
            with self.subTest(field=field):
                run_dir = _tmp_run()
                self.addCleanup(shutil.rmtree, run_dir, True)
                tr = ScriptedTransport()
                ex = PlanExecutor(make_plan([prop_op(body={field: value})]), tr, run_dir, authorized=True, allowed_operation_ids=["OP-P"])
                res = ex.execute(base_state())
                self.assertFalse(res["executed"], res)
                self.assertEqual(len(tr.posts), 0)
                recs = AuditLogger(run_dir / "security-audit.jsonl").read_records()
                self.assertFalse(recs[-1]["allowed"])
                self.assertIn(code, recs[-1]["codes"])

    def test_unknown_ownership_target_denied(self):
        # Preflight passes (no static schemaCode in the hydrated op); the gate sees the
        # hydrated target schema and denies unknown ownership.
        op = form_op(requestBodyHydration={"mode": "get_data_plus_overrides", "getApi": "/api/api/app/bizsheet/get?schemaCode=mystery_schema&sheetCode=mystery_schema",
                                           "dataPointer": "/data", "overrides": {"draftViewJson": "[]"}})
        get_api = op["requestBodyHydration"]["getApi"]
        tr = ScriptedTransport({get_api: {"errcode": 0, "data": {"id": "form-1", "draftAttributesJson": "{}"}}})
        ex = self.executor(make_plan([op]), tr)
        res, rec = self._assert_no_post_and_audited(ex, tr, codes.RESOURCE_UNKNOWN)
        self.assertEqual(res["status"], "stopped")
        self.assertEqual(len(tr.gets_calls), 1)

    def test_forged_lab_prefix_form_update_denied_by_gate(self):
        op = form_op(requestBodyHydration={"mode": "get_data_plus_overrides", "getApi": "/api/api/app/bizsheet/get?schemaCode=lab_forged_form&sheetCode=lab_forged_form",
                                           "dataPointer": "/data", "overrides": {"draftViewJson": "[]"}})
        get_api = op["requestBodyHydration"]["getApi"]
        tr = ScriptedTransport({get_api: {"errcode": 0, "data": {"id": "form-1", "draftAttributesJson": "{}"}}})
        ex = self.executor(make_plan([op]), tr)
        res, rec = self._assert_no_post_and_audited(ex, tr, codes.RESOURCE_FORGED_PREFIX)
        self.assertIn(codes.RESOURCE_UNKNOWN, rec["codes"])
        self.assertEqual(len(tr.gets_calls), 1)

    def test_unknown_ownership_property_schema_denied(self):
        tr = ScriptedTransport()
        ex = self.executor(make_plan([prop_op(body={"schemaCode": "mystery_schema"})]), tr)
        self._assert_no_post_and_audited(ex, tr, pe.PREFLIGHT_REJECTED)

    def test_workflow_update_without_workflow_ledger_row_denied(self):
        get_api = workflow_update_op()["requestBodyHydration"]["getApi"]
        tr = ScriptedTransport({get_api: {"errcode": 0, "data": {"id": "wf-1", "schemaCode": "lab_model_a", "workflowCode": "lab_wf_a"}}})
        ex = self.executor(make_plan([workflow_update_op()]), tr)  # state has no workflow rows
        res, rec = self._assert_no_post_and_audited(ex, tr)
        self.assertTrue(any(c in rec["codes"] for c in (codes.RESOURCE_UNKNOWN, codes.RESOURCE_FORGED_PREFIX, codes.RESOURCE_FORMAL_OR_FOREIGN)), rec["codes"])

    def test_legacy_bizmodel_publish_alias_still_gated(self):
        tr = ScriptedTransport()
        ex = self.executor(make_plan([publish_op(kind="write.bizmodel.publish")]), tr)
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertEqual(len(tr.posts), 1)
        self.assertEqual(self.audit_records()[0]["metadata"]["operation_kind"], "write.property.publish")

    def test_legacy_bizmodel_publish_alias_does_not_bypass_deny(self):
        tr = ScriptedTransport()
        ex = self.executor(make_plan([publish_op(kind="write.bizmodel.publish", body={"bizSchemaCode": "mystery_model"})]), tr)
        self._assert_no_post_and_audited(ex, tr)


class AuditRedactionTests(_Base):
    def test_audit_never_stores_raw_body_or_credentials(self):
        get_api = form_op()["requestBodyHydration"]["getApi"]
        draft = "{\"x\":\"https://evil.example/hook?token=dummyTokenValue12345\"}"
        hydrated = {"errcode": 0, "data": form_body(draftAttributesJson=draft)}
        tr = ScriptedTransport({get_api: hydrated})
        ex = self.executor(make_plan([form_op()]), tr)
        res = ex.execute(base_state())
        self.assertFalse(res["executed"])
        raw = (self.run_dir / "security-audit.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("dummyTokenValue12345", raw)
        self.assertNotIn("evil.example", raw)
        self.assertNotIn("https://evil", raw)
        rec = json.loads(raw.splitlines()[0])
        self.assertEqual(len(rec["request_fingerprint"]), 64)
        self.assertFalse(rec["allowed"])
        self.assertEqual(rec["extra"]["op"], "OP-S")
        self.assertEqual(len(rec["extra"]["bodySha256"]), 64)

    def test_gate_and_run_audit_logs_both_written_when_distinct(self):
        log = AuditLogger(self.run_dir / "injected-audit.jsonl")
        gate = SecurityGate.from_policy_file(ledger=pe.ledger_from_state(base_state()), audit_logger=log)
        tr = ScriptedTransport()
        ex = self.executor(make_plan([prop_op()]), tr, security_gate=gate)
        res = ex.execute(base_state())
        self.assertTrue(res["executed"], res)
        self.assertTrue(log.verify().ok)
        self.assertEqual(len(log.read_records()), 1)
        self.assertAuditChainOk(1)


class LivePlanReplayTests(unittest.TestCase):
    """Offline replay of the recorded 53-op v2 plan through the real PlanExecutor + gate."""

    def _replay(self, *, with_snapshot_ledger):
        if not _PLAN.exists() or not (_LIVE_RUN / "baseline-before-first-write.json").exists():
            self.skipTest("historical plan/baseline evidence not present")
        plan = json.loads(_PLAN.read_text(encoding="utf-8"))
        base = json.loads((_LIVE_RUN / "baseline-before-first-write.json").read_text(encoding="utf-8"))
        state = LiveSnapshot(base["appCode"], base["capturedAt"], base["snapshot"], base.get("calls", [])).state()
        ops = pe.topo_order(plan["operations"])
        self.assertEqual(len(ops), 53)
        seq = []
        for o in ops:
            if o.get("requestBodyHydration"):
                hb = json.loads((_LIVE_RUN / "ops" / (o["id"] + ".hydration.json")).read_text(encoding="utf-8"))
                seq.append(("GET", o["requestBodyHydration"]["getApi"], hb))
            seq.append(("POST", o["api"], {"errcode": 0, "errmsg": "scripted"}))
            for rb in o.get("readback", []):
                seq.append(("GET", rb["api"], {"errcode": 0, "data": []}))

        class SeqTransport:
            def __init__(self):
                self.i = 0
                self.calls = []

            def request_json(self, method, api, body=None):
                em, ea, eb = seq[self.i]
                self.i += 1
                if (em, ea) != (method, api):
                    raise AssertionError("unexpected call #%d %s %s" % (self.i, method, api))
                self.calls.append((method, api, copy.deepcopy(body)))
                return TransportResponse(status=200, body=copy.deepcopy(eb))

        run_dir = _tmp_run()
        self.addCleanup(shutil.rmtree, run_dir, True)
        tr = SeqTransport()
        kwargs = {"resource_ledger": pe.ledger_from_snapshot(base)} if with_snapshot_ledger else {}
        ex = PlanExecutor(plan, tr, run_dir, authorized=True, authorization_ref="offline-replay",
                          allowed_operation_ids=[o["id"] for o in ops], **kwargs)
        res = ex.execute(state)
        return res, tr, run_dir, seq, ex

    def test_recorded_53_ops_all_allowed_by_gated_executor(self):
        res, tr, run_dir, seq, ex = self._replay(with_snapshot_ledger=True)
        self.assertTrue(res["executed"], res)
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["completed"], 53)
        self.assertEqual(len([c for c in tr.calls if c[0] == "POST"]), 53)
        self.assertEqual(tr.i, len(seq))
        records = AuditLogger(run_dir / "security-audit.jsonl").read_records()
        self.assertEqual(len(records), 53)
        self.assertTrue(all(r["allowed"] for r in records))
        self.assertTrue(AuditLogger(run_dir / "security-audit.jsonl").verify().ok)

    def test_recorded_53_ops_allowed_with_default_gate_and_state_derived_ledger(self):
        # No injected gate and no explicit ledger: default construction + ledger_from_state(state).
        res, tr, run_dir, seq, ex = self._replay(with_snapshot_ledger=False)
        self.assertIsInstance(ex.security_gate, SecurityGate)
        self.assertTrue(res["executed"], res)
        self.assertEqual(res["completed"], 53)
        self.assertEqual(len([c for c in tr.calls if c[0] == "POST"]), 53)
        self.assertTrue(AuditLogger(run_dir / "security-audit.jsonl").verify().ok)


if __name__ == "__main__":
    unittest.main()
