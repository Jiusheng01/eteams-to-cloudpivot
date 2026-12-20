"""Executable unittest suite for the migration security gate (stdlib only)."""

from __future__ import annotations

import io
import json
import shutil
import sys
import unittest
import uuid
from contextlib import contextmanager
import zipfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from eteams_to_cloudpivot.security import (  # noqa: E402
    AuditLogger, DependencyGuard, GateDecision, ImportGuard, RequestGuard,
    ResourceGuard, ScopeGuard, SecretRedactor, SecurityGate, SecurityPolicy,
    parse_cli_scope, verify_audit_chain,
)
from eteams_to_cloudpivot.security import codes  # noqa: E402


@contextmanager
def local_tmpdir():
    """A plain workspace directory; avoids platform temp ACL restrictions."""
    path = Path(__file__).resolve().parent / ("_tmp_" + uuid.uuid4().hex)
    path.mkdir(parents=True, exist_ok=False)
    try:
        yield str(path)
    finally:
        shutil.rmtree(path, ignore_errors=True)

LAB = "cplab_exp_01"
NS = "lab0"
ORIGIN = "https://cloudpivot.example.invalid"


def ledger():
    """Trusted snapshot rows: lab-owned resources plus a formal collision."""
    return [
        {"appCode": LAB, "namespace": NS, "schemaCode": "lab_rel_contract",
         "resourceType": "model", "resourceId": "lab_rel_contract"},
        {"appCode": LAB, "namespace": NS, "schemaCode": "lab_rel_contract",
         "resourceType": "form", "resourceId": "form:lab_rel_contract"},
        {"appCode": LAB, "namespace": NS, "schemaCode": "lab_rel_contract",
         "resourceType": "property", "resourceId": "lab_rel_c_no"},
        {"appCode": LAB, "namespace": NS, "schemaCode": "lab_rel_pay",
         "resourceType": "model", "resourceId": "lab_rel_pay"},
        {"appCode": "crm_prod", "namespace": "prod", "schemaCode": "crm_contract",
         "resourceType": "model", "resourceId": "crm_contract"},
        {"appCode": "crm_prod", "namespace": "prod", "schemaCode": "crm_contract",
         "resourceType": "form", "resourceId": "form:crm_contract"},
    ]


def lab_create_request(schema="lab_rel_new"):
    return {
        "method": "POST",
        "api": "/api/api/app/bizmodels/create",
        "appCode": LAB,
        "namespace": NS,
        "operation": "write",
        "kind": "write.model.create",
        "body": {
            "appCode": LAB, "name": "LAB new model", "parentId": "group_1",
            "bizSchemaCode": schema, "name_i18n": "{\"zh\":\"LAB\"}",
            "options": "{\"statisticEnabled\":false}", "inheritedSchemaCode": "",
        },
        "resource": {"appCode": LAB, "namespace": NS, "schemaCode": schema,
                     "resourceType": "model", "resourceId": schema},
        "ledger": ledger(),
        "dryRun": False,
        "labOnly": True,
        "allowedSchemaCodes": [schema],
    }


def lab_form_update(body=None, **overrides):
    state = {"id": "form-1", "version": 3, "schemaCode": "lab_rel_contract",
             "draftAttributesJson": "{}", "draftViewJson": "[]", "locked": "keep"}
    if body is None:
        body = dict(state)
    req = {
        "method": "POST",
        "api": "/api/api/app/bizsheet/update",
        "appCode": LAB,
        "namespace": NS,
        "operation": "write",
        "kind": "write.bizsheet.update",
        "body": body,
        "resource": {"appCode": LAB, "namespace": NS, "schemaCode": "lab_rel_contract",
                     "resourceType": "form", "resourceId": "form:lab_rel_contract"},
        "ledger": ledger(),
        "dryRun": False,
        "labOnly": True,
        "currentState": state,
        "requiredFields": ["draftAttributesJson"],
        "preserveFields": ["id", "locked"],
        "expectedRevision": 3,
    }
    req.update(overrides)
    return req


def zip_bytes(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def import_manifest(code=LAB, ns=NS, model="lab_import_new", **extra):
    manifest = {"code": code, "appNameSpace": ns,
                "bizModels": [{"code": model, "appCode": code, "name": "LAB import sample"}]}
    manifest.update(extra)
    return manifest


def import_package(manifest=None, extra_files=None):
    files = {"pkg/manifest.json": json.dumps(manifest or import_manifest(), ensure_ascii=False)}
    files["pkg/meta/dm/lab_import_new.dm.json"] = json.dumps(
        {"bizSchema": [{"code": "lab_import_new", "properties": []}]})
    if extra_files:
        files.update(extra_files)
    return zip_bytes(files)


class ScopeGuardTests(unittest.TestCase):
    def setUp(self):
        self.guard = ScopeGuard(SecurityPolicy.default())

    def test_valid_lab_write_allowed_with_explicit_execution(self):
        d = self.guard.check_scope(LAB, NS, "write", dry_run=False, lab_only=True)
        self.assertTrue(d.allowed, d.to_dict())
        self.assertTrue(d)
        self.assertEqual(d.codes, ())

    def test_default_dry_run_blocks_lab_write(self):
        d = self.guard.check_scope(LAB, NS, "write", lab_only=True)
        self.assertFalse(d.allowed)
        self.assertIn(codes.DRY_RUN_WRITE_BLOCKED, d.codes)

    def test_write_without_lab_only_is_denied(self):
        d = self.guard.check_scope(LAB, NS, "write", dry_run=False)
        self.assertFalse(d.allowed)
        self.assertIn(codes.LAB_ONLY_REQUIRED, d.codes)

    def test_formal_app_read_allowed_but_write_denied(self):
        self.assertTrue(self.guard.check_scope("crm_prod", "prod", "read").allowed)
        d = self.guard.check_scope("crm_prod", "prod", "write", dry_run=False, lab_only=True)
        self.assertFalse(d.allowed)
        self.assertIn(codes.FORMAL_SCOPE_READ_ONLY, d.codes)
        self.assertIn(codes.CROSS_APP_DENIED, d.codes)

    def test_scope_namespace_mismatch_denied(self):
        d = self.guard.check_scope(LAB, "production", "write", dry_run=False, lab_only=True)
        self.assertFalse(d.allowed)
        self.assertIn(codes.SCOPE_NAMESPACE_MISMATCH, d.codes)

    def test_invalid_domains_and_schemes_denied(self):
        bad = [
            "http://cloudpivot.example.invalid/api/api/app/bizmodels/create",
            "https://cloudpivot.example.invalid.evil.example/api/x",
            "https://evil.example/api/api/app/bizmodels/create",
            "https://cloudpivot.example.invalid@evil.example/api/x",
            "https://user:pw@cloudpivot.example.invalid/api/api/app/x",
            "https://cloudpivot.example.invalid:8443/api/api/app/x",
            "https://cloudpivot.example.invalid/api/api/../app/x",
            "https://cloudpivot.example.invalid/api/api/app/x#frag",
            "https://cloudpivot.example.invalid/not-api",
            "not a url",
        ]
        for url in bad:
            with self.subTest(url=url):
                d = self.guard.validate_url(url)
                self.assertFalse(d.allowed, url)
        good = self.guard.validate_url(ORIGIN + "/api/api/app/bizmodels/create")
        self.assertTrue(good.allowed, good.to_dict())

    def test_cli_default_dry_run_and_lab_only(self):
        default = parse_cli_scope([])
        self.assertTrue(default.dry_run)
        self.assertFalse(default.lab_only)
        lab_only = parse_cli_scope(["--lab-only"])
        self.assertTrue(lab_only.dry_run)
        self.assertTrue(lab_only.lab_only)
        exec_ok = parse_cli_scope(["--execute", "--lab-only"])
        self.assertFalse(exec_ok.dry_run)
        self.assertTrue(exec_ok.lab_only)
        d = self.guard.check_scope_for_cli(["--execute", "--lab-only"], LAB, NS, "write")
        self.assertTrue(d.allowed, d.to_dict())
        conflict = parse_cli_scope(["--dry-run", "--execute"])
        self.assertTrue(conflict.errors)
        self.assertTrue(conflict.dry_run)


class ResourceGuardTests(unittest.TestCase):
    def setUp(self):
        self.guard = ResourceGuard(SecurityPolicy.default(), ledger())

    def test_exact_lab_ledger_resource_allowed(self):
        d = self.guard.check_resource(LAB, NS, "lab_rel_contract", "model", "lab_rel_contract")
        self.assertTrue(d.allowed, d.to_dict())

    def test_formal_ledger_resource_denied(self):
        d = self.guard.check_resource("crm_prod", "prod", "crm_contract", "model", "crm_contract")
        self.assertFalse(d.allowed)
        self.assertIn(codes.RESOURCE_FORMAL_OR_FOREIGN, d.codes)

    def test_forged_lab_prefix_denied(self):
        d = self.guard.check_resource(LAB, NS, "lab_forged_new", "model", "lab_forged_new")
        self.assertFalse(d.allowed)
        self.assertIn(codes.RESOURCE_FORGED_PREFIX, d.codes)
        self.assertIn(codes.RESOURCE_UNKNOWN, d.codes)

    def test_unknown_ownership_denied(self):
        d = self.guard.check_resource(LAB, NS, "mystery_schema", "model", "mystery_schema")
        self.assertFalse(d.allowed)
        self.assertIn(codes.RESOURCE_UNKNOWN, d.codes)

    def test_cross_app_ownership_denied(self):
        d = self.guard.check_resource(LAB, NS, "crm_contract", "model", "crm_contract")
        self.assertFalse(d.allowed)
        self.assertIn(codes.RESOURCE_APP_MISMATCH, d.codes)
        self.assertIn(codes.RESOURCE_FORMAL_OR_FOREIGN, d.codes)

    def test_global_config_denied(self):
        d = self.guard.check_resource(LAB, NS, "global_settings", "global_config", "global_settings")
        self.assertFalse(d.allowed)
        self.assertIn(codes.RESOURCE_GLOBAL_CONFIG, d.codes)

    def test_new_create_requires_explicit_create_intent(self):
        self.assertFalse(self.guard.check_resource(LAB, NS, "lab_rel_new", "model", "lab_rel_new").allowed)
        d = self.guard.check_resource(LAB, NS, "lab_rel_new", "model", "lab_rel_new", allow_new_create=True)
        self.assertTrue(d.allowed, d.to_dict())


class RequestGuardTests(unittest.TestCase):
    def setUp(self):
        self.policy = SecurityPolicy.default()
        self.guard = RequestGuard(self.policy, resource_guard=ResourceGuard(self.policy, ledger()))
        self.gate = SecurityGate.from_policy_file(ledger=ledger())

    def test_lab_create_normal_write_allowed(self):
        d = self.guard.check_request(lab_create_request())
        self.assertTrue(d.allowed, d.to_dict())
        self.assertEqual(d.operation, "write.model.create")
        self.assertEqual(len(d.request_fingerprint), 64)
        self.assertTrue(any(c.passed for c in d.checks))

    def test_formal_resource_request_denied(self):
        req = lab_create_request()
        req["resource"] = {"appCode": "crm_prod", "namespace": "prod",
                           "schemaCode": "crm_contract", "resourceType": "model",
                           "resourceId": "crm_contract"}
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.RESOURCE_APP_MISMATCH, d.codes)

    def test_cross_app_request_denied(self):
        req = lab_create_request()
        req["appCode"] = "crm_prod"
        req["namespace"] = "prod"
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.CROSS_APP_DENIED, d.codes)

    def test_unknown_resource_denied_in_request(self):
        req = lab_create_request()
        req["kind"] = "write.property.update"
        req["api"] = "/api/api/app/bizproperty/update"
        req["resource"] = {"appCode": LAB, "namespace": NS, "schemaCode": "mystery_schema",
                           "resourceType": "property", "resourceId": "mystery_p"}
        req["body"] = {"schemaCode": "mystery_schema", "code": "mystery_p"}
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.RESOURCE_UNKNOWN, d.codes)

    def test_global_config_body_is_denied(self):
        req = lab_create_request()
        req["body"]["globalConfig"] = {"enabled": True}
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.DANGEROUS_GLOBAL_CONFIG, d.codes)

    def test_notification_approval_external_are_denied(self):
        for key, value, expected in [
            ("sendNotification", True, codes.NOTIFICATION_FORBIDDEN),
            ("approvalEnabled", True, codes.APPROVAL_FORBIDDEN),
            ("callbackUrl", "https://evil.example/hook", codes.EXTERNAL_SERVICE_FORBIDDEN),
        ]:
            with self.subTest(key=key):
                req = lab_create_request()
                req["body"][key] = value
                d = self.guard.check_request(req)
                self.assertFalse(d.allowed)
                self.assertIn(expected, d.codes)

    def test_form_update_with_hydration_allowed(self):
        d = self.guard.check_request(lab_form_update())
        self.assertTrue(d.allowed, d.to_dict())

    def test_update_without_current_state_denied(self):
        req = lab_form_update()
        req.pop("currentState")
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.HYDRATION_REQUIRED, d.codes)

    def test_overwrite_of_preserved_field_denied(self):
        req = lab_form_update()
        req["body"]["locked"] = "hacked"
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.OVERWRITE_PROTECTED_FIELD, d.codes)

    def test_stale_revision_denied(self):
        req = lab_form_update(expectedRevision=2)
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.REVISION_CONFLICT, d.codes)

    def test_hidden_formal_schema_reference_is_discovered(self):
        body = dict(lab_form_update()["body"])
        body["draftAttributesJson"] = json.dumps(
            {"x": {"options": json.dumps({"schemaCode": "crm_contract"})}})
        # Keep hydration required field present (draftAttributesJson).
        req = lab_form_update(body)
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.HIDDEN_FORMAL_REFERENCE, d.codes)

    def test_hidden_reference_in_json_string_key_is_discovered(self):
        req = lab_create_request()
        req["body"]["options"] = json.dumps({"schemaCode": "crm_contract"})
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.HIDDEN_FORMAL_REFERENCE, d.codes)

    def test_unknown_schema_reference_is_denied(self):
        req = lab_create_request()
        req["body"]["options"] = json.dumps({"schemaCode": "unknown_schema"})
        d = self.guard.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.UNKNOWN_SCHEMA_REFERENCE, d.codes)

    def test_schema_validator_hook_rejection_denied(self):
        d = self.gate.check_request(lab_create_request(), schema_validator=lambda body: False)
        self.assertFalse(d.allowed)
        self.assertIn(codes.SCHEMA_VALIDATION_FAILED, d.codes)

    def test_schema_validator_exception_fails_closed(self):
        def boom(_body):
            raise ValueError("secret detail should not echo")
        d = self.gate.check_request(lab_create_request(), schema_validator=boom)
        self.assertFalse(d.allowed)
        self.assertIn(codes.SCHEMA_VALIDATION_FAILED, d.codes)

    def test_api_and_method_allowlist(self):
        req = lab_create_request()
        req["api"] = "/api/api/app/unknown/write"
        self.assertFalse(self.gate.check_request(req).allowed)
        req = lab_create_request()
        req["method"] = "PUT"
        d = self.gate.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.METHOD_NOT_ALLOWED, d.codes)

    def test_url_api_mismatch_denied(self):
        req = lab_create_request()
        req["url"] = ORIGIN + "/api/api/app/bizsheet/update"
        d = self.gate.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.URL_API_MISMATCH, d.codes)

    def test_operation_kind_mismatch_denied(self):
        req = lab_create_request()
        req["kind"] = "write.property.create"
        d = self.gate.check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.KIND_MISMATCH, d.codes)


class DependencyGuardTests(unittest.TestCase):
    def test_topological_order_and_closure(self):
        g = DependencyGuard()
        nodes = [{"id": "A"}, {"id": "B", "dependsOn": ["A"]},
                 {"id": "C", "dependsOn": ["B", "A"]}]
        d = g.check_plan(nodes)
        self.assertTrue(d.allowed, d.to_dict())
        self.assertEqual(d.metadata.get("topological_order"), ["A", "B", "C"])
        self.assertEqual(g.dependency_closure(nodes, ["C"]), {"A", "B", "C"})

    def test_cycle_detected(self):
        g = DependencyGuard()
        nodes = [{"id": "A", "dependsOn": ["B"]}, {"id": "B", "dependsOn": ["A"]}]
        self.assertTrue(g.detect_cycles(nodes))
        d = g.check_plan(nodes)
        self.assertFalse(d.allowed)
        self.assertIn(codes.DEPENDENCY_CYCLE, d.codes)

    def test_missing_dependency_denied(self):
        g = DependencyGuard()
        d = g.check_plan([{"id": "A", "dependsOn": ["NOPE"]}])
        self.assertFalse(d.allowed)
        self.assertIn(codes.DEPENDENCY_MISSING, d.codes)

    def test_unauthorized_dependency_denied(self):
        g = DependencyGuard()
        nodes = [{"id": "A"}, {"id": "B", "dependsOn": ["A"]}]
        d = g.check_plan(nodes, authorized_ids=["B"])
        self.assertFalse(d.allowed)
        self.assertIn(codes.DEPENDENCY_UNAUTHORIZED, d.codes)
        self.assertIn(codes.NODE_UNAUTHORIZED, d.codes)

    def test_conflict_denied(self):
        g = DependencyGuard()
        nodes = [{"id": "A", "conflictsWith": ["B"]}, {"id": "B"}]
        d = g.check_plan(nodes)
        self.assertFalse(d.allowed)
        self.assertIn(codes.DEPENDENCY_CONFLICT, d.codes)

    def test_precondition_requires_observed_state(self):
        g = DependencyGuard()
        node = {"id": "A", "preconditions": [{"resource": "model:lab_rel_contract", "op": "absent"}]}
        d = g.check_plan([node])
        self.assertFalse(d.allowed)
        self.assertIn(codes.PRECONDITION_UNVERIFIED, d.codes)
        d2 = g.check_plan([node], observed_states={"model:lab_rel_contract": None})
        self.assertTrue(d2.allowed, d2.to_dict())
        d3 = g.check_plan([node], observed_states={"model:lab_rel_contract": "present"})
        self.assertFalse(d3.allowed)
        self.assertIn(codes.PRECONDITION_FAILED, d3.codes)


class ImportGuardTests(unittest.TestCase):
    def setUp(self):
        self.policy = SecurityPolicy.default()
        self.guard = ImportGuard(self.policy, resource_guard=ResourceGuard(self.policy, ledger()))

    def _check(self, package, **overrides):
        opts = dict(target_app_code=LAB, target_namespace=NS, ledger=ledger(),
                    ledger_complete=True, dry_run=False, lab_only=True)
        opts.update(overrides)
        return self.guard.check_import(package, **opts)

    def test_safe_lab_import_preflight_allowed(self):
        d = self._check(import_package())
        self.assertTrue(d.allowed, d.to_dict())

    def test_import_formal_collision_denied(self):
        package = import_package(import_manifest(model="crm_contract"))
        d = self._check(package, conflict_policy="overwrite_lab_only", overwrite_policy="lab_only")
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_FORMAL_COLLISION, d.codes)

    def test_import_wrong_app_denied(self):
        d = self._check(import_package(import_manifest(code="crm_prod")))
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_APP_MISMATCH, d.codes)

    def test_import_path_traversal_denied(self):
        package = import_package(extra_files={"../evil.txt": "x"})
        d = self._check(package)
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_UNSAFE_MEMBER, d.codes)

    def test_import_auto_trigger_denied(self):
        manifest = import_manifest(autoTrigger=True)
        d = self._check(import_package(manifest))
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_AUTO_TRIGGER, d.codes)

    def test_import_cross_app_reference_denied(self):
        manifest = import_manifest()
        manifest["dependency"] = {"appCode": "crm_prod"}
        d = self._check(import_package(manifest))
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_CROSS_APP_REFERENCE, d.codes)

    def test_import_needs_complete_ledger_proof(self):
        d = self._check(import_package(), ledger_complete=False)
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_LEDGER_INCOMPLETE, d.codes)
        fresh = ImportGuard(self.policy)
        d2 = fresh.check_import(import_package(), target_app_code=LAB, target_namespace=NS,
                                ledger=None, ledger_complete=True, dry_run=False, lab_only=True)
        self.assertFalse(d2.allowed)
        self.assertIn(codes.IMPORT_LEDGER_REQUIRED, d2.codes)

    def test_import_lab_conflict_requires_explicit_overwrite(self):
        d = self._check(import_package(import_manifest(model="lab_rel_contract")))
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_CONFLICT_DETECTED, d.codes)
        d2 = self._check(import_package(import_manifest(model="lab_rel_contract")),
                         conflict_policy="overwrite_lab_only", overwrite_policy="lab_only")
        self.assertTrue(d2.allowed, d2.to_dict())

    def test_import_not_isolated_target_denied(self):
        d = self._check(import_package(), target_isolated=False)
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_TARGET_NOT_ISOLATED, d.codes)

    def test_import_invalid_policy_or_bytes_denied(self):
        d = self._check(import_package(), conflict_policy="whatever")
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_CONFLICT_POLICY, d.codes)
        d2 = self._check(b"not a zip")
        self.assertFalse(d2.allowed)
        self.assertIn(codes.IMPORT_INVALID_PACKAGE, d2.codes)

    def test_import_internal_reference_unknown_denied(self):
        manifest = import_manifest()
        manifest["relation"] = {"schemaCode": "some_unknown_schema"}
        d = self._check(import_package(manifest))
        self.assertFalse(d.allowed)
        self.assertIn(codes.IMPORT_UNKNOWN_REFERENCE, d.codes)


class RedactionAndAuditTests(unittest.TestCase):
    def test_recursive_redaction_preserves_structure(self):
        payload = {
            "Authorization": "Bearer test-bearer-token-123",
            "Cookie": "sid=abc123; token=xyz789",
            "nested": {"password": "test-password-456", "phone": "13800138000",
                       "idCard": "11010519900307123X", "safe": "visible"},
            "items": [{"access_token": "tok123"}, "call 13900139000", 12.5],
        }
        out = SecretRedactor().redact(payload)
        self.assertEqual(set(out), set(payload))
        self.assertEqual(len(out["items"]), 3)
        self.assertEqual(out["nested"]["safe"], "visible")
        self.assertEqual(out["items"][2], 12.5)
        blob = json.dumps(out, ensure_ascii=False)
        for secret in ("eyJhbGci", "abc123", "xyz789", "test-password-456", "13800138000",
                       "11010519900307123X", "tok123", "13900139000"):
            self.assertNotIn(secret, blob)
        self.assertIn("[REDACTED]", blob)

    def test_redact_text_credentials_and_identifiers(self):
        text = "Authorization: Bearer abc.def.ghi password=hunter2 phone 13800138000 id 11010519900307123X"
        out = SecretRedactor().redact_text(text)
        for secret in ("abc.def.ghi", "hunter2", "13800138000", "11010519900307123X"):
            self.assertNotIn(secret, out)

    def test_audit_logger_redacts_and_chains(self):
        with local_tmpdir() as td:
            path = Path(td) / "audit.jsonl"
            logger = AuditLogger(path)
            d = GateDecision.deny(
                ["password=hunter2; phone 13800138000"], ["TEST_DENY"],
                metadata={"Authorization": "Bearer abc.def.ghi",
                          "Cookie": "sid=topsecret", "nested": {"password": "hunter2"},
                          "safe": "visible"},
            )
            rec = logger.append_decision(d, caller="executor", request_fingerprint="a" * 64)
            rec2 = logger.append_decision(GateDecision.allow(["ok"]), caller="executor",
                                          request_fingerprint="b" * 64)
            self.assertEqual(rec["seq"], 1)
            self.assertEqual(rec2["seq"], 2)
            blob = path.read_text(encoding="utf-8")
            for secret in ("hunter2", "13800138000", "abc.def.ghi", "topsecret"):
                self.assertNotIn(secret, blob)
            self.assertIn("visible", blob)
            v = logger.verify()
            self.assertTrue(v.ok, v)
            self.assertEqual(v.count, 2)
            self.assertTrue(verify_audit_chain(path).ok)

    def test_tampered_chain_is_detected(self):
        with local_tmpdir() as td:
            path = Path(td) / "audit.jsonl"
            logger = AuditLogger(path)
            logger.append_decision(GateDecision.allow(["ok"]), caller="tester")
            original = path.read_text(encoding="utf-8")
            self.assertTrue(logger.verify().ok)
            path.write_text(original.replace('"allowed":true', '"allowed":false'), encoding="utf-8")
            v = logger.verify()
            self.assertFalse(v.ok)
            self.assertIn("hash", (v.error or "").lower())


class FacadeTests(unittest.TestCase):
    def test_facade_end_to_end_and_audit(self):
        with local_tmpdir() as td:
            log = AuditLogger(Path(td) / "audit.jsonl")
            gate = SecurityGate.from_policy_file(ledger=ledger(), audit_logger=log)
            d = gate.check_request(lab_create_request())
            self.assertTrue(d.allowed, d.to_dict())
            self.assertTrue(gate.check_scope(LAB, NS, "write", dry_run=False, lab_only=True).allowed)
            self.assertTrue(gate.check_dependencies([{"id": "A"}, {"id": "B", "dependsOn": ["A"]}]).allowed)
            self.assertTrue(gate.check_import(import_package(), target_app_code=LAB,
                                               target_namespace=NS, ledger=ledger(),
                                               ledger_complete=True, dry_run=False,
                                               lab_only=True).allowed)
            gate.audit_decision(d, caller="unittest")
            self.assertEqual(len(log.read_records()), 1)
            self.assertTrue(log.verify().ok)

    def test_policy_example_loads_and_round_trips(self):
        p = SecurityPolicy.from_file()
        self.assertEqual(p.lab_app_code, LAB)
        self.assertEqual(p.lab_namespace, NS)
        self.assertGreater(len(p.operations), 20)
        self.assertTrue(p.to_dict()["api"]["operations"])
        self.assertIn(p.allowed_hosts, [tuple(p.allowed_hosts)])


class ResourceSiblingRegressionTests(unittest.TestCase):
    """Regression: multiple properties sharing one schemaCode must not block new property allocation."""
    def setUp(self):
        self.guard = ResourceGuard(SecurityPolicy.default(), ledger())
    def test_new_property_with_existing_schema_siblings_allowed_on_explicit_create(self):
        d = self.guard.check_resource(LAB, NS, "lab_rel_contract", "property", "lab_new_sibling", allow_new_create=True)
        self.assertTrue(d.allowed, d.to_dict())
    def test_wrong_type_same_resource_id_still_denied(self):
        d = self.guard.check_resource(LAB, NS, "lab_rel_contract", "form", "lab_rel_c_no")
        self.assertFalse(d.allowed)
        self.assertTrue(any(c in d.codes for c in (codes.RESOURCE_TYPE_MISMATCH, codes.RESOURCE_ID_MISMATCH)))
    def test_same_schema_model_candidate_does_not_deny_lab_new_property(self):
        # the ledger contains a model and a form sharing the schema but no new property id
        d = self.guard.check_resource(LAB, NS, "lab_rel_contract", "property", "lab_other_prop", allow_new_create=True)
        self.assertTrue(d.allowed, d.to_dict())



class WorkflowDraftSecurityTests(unittest.TestCase):
    """Workflow draft config is dormant, not a runtime notification/approval trigger."""
    def _request(self):
        req = lab_create_request()
        req.update({"api": "/api/api/workflow/create", "kind": "write.workflow.create",
                    "body": {"schemaCode": "lab_rel_contract", "workflowCode": "lab_wf_draft",
                             "workflowName": "LAB_WF", "activities": [{
                                 "activityCode": "Activity2", "activityType": "PARTICIPANT",
                                 "approveExit": "100%", "activityApproved": {"title": "LAB"},
                                 "smsDisposal": {"receiver": "", "smsCode": ""}}],
                             "todoNotify": {"receiver": ["Participant"]}}})
        req["resource"] = {"appCode": LAB, "namespace": NS, "schemaCode": "lab_rel_contract",
                           "resourceType": "workflow", "resourceId": "workflow:lab_wf_draft"}
        return req

    def test_dormant_workflow_notification_and_approval_design_fields_allowed(self):
        d = SecurityGate.from_policy_file(ledger=ledger()).check_request(self._request())
        self.assertTrue(d.allowed, d.to_dict())

    def test_workflow_design_external_callback_still_denied(self):
        req = self._request()
        req["body"]["callbackUrl"] = "https://evil.example/hook"
        d = SecurityGate.from_policy_file(ledger=ledger()).check_request(req)
        self.assertFalse(d.allowed)
        self.assertIn(codes.EXTERNAL_SERVICE_FORBIDDEN, d.codes)

if __name__ == "__main__":
    unittest.main()
