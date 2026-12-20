"""Permission IR / builder / executor tests (offline, deterministic)."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from eteams_to_cloudpivot.permissions import ir as PIR
from eteams_to_cloudpivot.permissions import diff as PD
from eteams_to_cloudpivot.permissions import builder as PB
from eteams_to_cloudpivot.permissions.executor import (
    PermissionAPIExecutor, PermissionScopeError, PermissionAPIError,
)
from eteams_to_cloudpivot.permissions import zip_permissions as PZ


def sample_detail(schema="m1"):
    return {
        "id": "fp1", "schemaCode": schema, "schemaName": "Model 1",
        "permissionGroupId": "g1", "functionCode": None,
        "visibleConfig": {"pcAble": False, "mobileAble": True},
        "dataPermissionType": 6, "conditions": [], "permissionInheritances": [],
        "customButtonViewPerm": [{"containerCode": schema, "containerName": "Model 1", "customBtns": [
            {"code": "ADD", "enabled": False}, {"code": "DELETE", "enabled": True}], "childTableBtns": None}],
        "customButtonFormPerm": [{"containerCode": schema, "containerName": "Model 1", "customBtns": [
            {"code": "EDIT", "enabled": False}], "childTableBtns": None}],
        "propertityPermissionGroups": [
            {"schemaCode": schema, "propertyCode": "a", "name": "A", "propertyType": 0,
             "bizPermType": 4, "visible": True, "writeAble": False, "required": False},
        ],
        "businessInvokePermissionList": [{"code": "EDIT", "checked": False, "dataPermissionType": 6}],
    }


def sample_catalog():
    return {"fields": [
        {"schemaCode": "m1", "propertyCode": "a", "name": "A", "propertyType": 0},
        {"schemaCode": "m1", "propertyCode": "s", "name": "Sub", "propertyType": 8},
        {"schemaCode": "sub1", "propertyCode": "x", "name": "X", "propertyType": 0},
    ], "subtables": {"sub1": {"containerName": "Sub", "propertyCode": "s"}}}


class IRMappingTests(unittest.TestCase):
    def test_data_scope_enum_matches_reverse_engineered_ui(self):
        self.assertEqual(PIR.DATA_SCOPE_BY_CODE[1], "ALL")
        self.assertEqual(PIR.DATA_SCOPE_BY_CODE[2], "DEPT")
        self.assertEqual(PIR.DATA_SCOPE_BY_CODE[3], "SELF")
        self.assertEqual(PIR.DATA_SCOPE_BY_CODE[4], "CUSTOM")
        self.assertEqual(PIR.DATA_SCOPE_BY_CODE[5], "ROLE_MANAGED")
        self.assertEqual(PIR.DATA_SCOPE_BY_CODE[6], "NONE")

    def test_catalog_from_bizproperties_includes_subtable_fields(self):
        props = [
            {"defaultProperty": True, "code": "id"},
            {"defaultProperty": False, "code": "s", "name": "Sub", "propertyType": 8, "schemaCode": "m1",
             "subSchema": {"properties": [
                 {"defaultProperty": False, "code": "x", "name": "X", "propertyType": 0, "schemaCode": "sub1"},
                 {"defaultProperty": True, "code": "createdTime", "name": "Created", "propertyType": 3, "schemaCode": "sub1"},
             ]}},
        ]
        cat = PIR.catalog_from_bizproperties(props)
        keys = {(f["schemaCode"], f["propertyCode"]) for f in cat["fields"]}
        self.assertIn(("m1", "s"), keys)
        self.assertIn(("sub1", "x"), keys)
        self.assertNotIn(("sub1", "createdTime"), keys)
        self.assertIn("sub1", cat["subtables"])

    def test_mapping_file_loads_and_has_all_dimensions(self):
        m = json.loads((ROOT / "mappings/app-permission-mapping.json").read_text(encoding="utf-8"))
        for k in ("dataScope", "buttons", "menu", "fields", "apis", "save"):
            self.assertIn(k, m)
        self.assertEqual(set(m["buttons"]["view"]), set(PIR.VIEW_BUTTON_CODES))
        self.assertEqual(set(m["buttons"]["form"]), set(PIR.FORM_BUTTON_CODES))
        self.assertEqual(set(m["buttons"]["subtable"]), set(PIR.SUBTABLE_BUTTON_CODES))


class BuilderTests(unittest.TestCase):
    def test_dto_has_exact_frontend_fields(self):
        dto = PB.build_function_dto(sample_detail())
        self.assertEqual(set(dto), {
            "functionCode", "businessInvokePermissionList", "customButtonFormPerm",
            "customButtonViewPerm", "dataPermissionType", "permissionGroupId",
            "schemaCode", "propertityPermissionGroups", "permissionInheritances",
            "visibleConfig", "schemaName", "conditions"})
        self.assertEqual(dto["functionCode"], "m1")
        self.assertEqual(dto["dataPermissionType"], 6)
        self.assertEqual(dto["conditions"], [])

    def test_apply_full_target_sets_every_dimension(self):
        dto = PB.apply_full_target(sample_detail(), sample_catalog())
        self.assertEqual(dto["visibleConfig"], {"pcAble": True, "mobileAble": True})
        self.assertEqual(dto["dataPermissionType"], 1)
        v = {b["code"]: b["enabled"] for b in dto["customButtonViewPerm"][0]["customBtns"]}
        self.assertTrue(all(v.get(c) for c in PIR.VIEW_BUTTON_CODES))
        f = {b["code"]: b["enabled"] for b in dto["customButtonFormPerm"][0]["customBtns"]}
        self.assertTrue(all(f.get(c) for c in PIR.FORM_BUTTON_CODES))
        cts = dto["customButtonFormPerm"][0]["childTableBtns"]
        self.assertEqual([c["containerCode"] for c in cts], ["sub1"])
        sbt = {b["code"]: b["enabled"] for b in cts[0]["customBtns"]}
        self.assertEqual(set(sbt), set(PIR.SUBTABLE_BUTTON_CODES))
        self.assertTrue(all(sbt.values()))
        fields = {(p["schemaCode"], p["propertyCode"]): p for p in dto["propertityPermissionGroups"]}
        self.assertTrue(fields[("m1", "a")]["writeAble"])
        self.assertTrue(fields[("sub1", "x")]["visible"])
        self.assertTrue(fields[("sub1", "x")]["writeAble"])
        self.assertTrue(dto["businessInvokePermissionList"][0]["checked"])
        # input detail is not mutated
        self.assertFalse(sample_detail()["visibleConfig"]["pcAble"])

    def test_group_shell_payload_and_status_payload(self):
        g = {"id": "g1", "appCode": "cplab_exp_01", "enabled": True,
             "code": "wq", "dataPermissionGroups": [{"x": 1}], "name": "full"}
        shell = PB.build_group_shell_payload(g, [{"schemaCode": "m1"}], enabled=False)
        self.assertNotIn("dataPermissionGroups", shell)
        self.assertEqual(shell["functionPermissions"], [{"schemaCode": "m1"}])
        self.assertFalse(shell["enabled"])
        self.assertEqual(PB.build_status_payload(["g1"], False), [{"id": "g1", "enabled": False}])


class DiffTests(unittest.TestCase):
    def _actual(self):
        d = {**sample_detail(), **PB.apply_full_target(sample_detail(), sample_catalog())}
        return PIR.ir_from_group({
            "id": "g1", "code": "wq", "name": "full", "appCode": "cplab_exp_01", "enabled": True,
            "dataPermissionGroups": [{
                "nodeType": "BizModel", "schemaCode": "m1", "schemaName": "Model 1", "id": "fp1",
                "dataPermissionType": 1, "visibleConfig": {"pcAble": True, "mobileAble": True},
                "attribute": None,
            }],
        }, {"m1": d})

    def test_full_target_diff_is_zero_after_apply(self):
        expected = PIR.expected_full_ir("cplab_exp_01", "wq", {"m1": sample_catalog()})
        actual = self._actual()
        gaps = PD.diff_permission_ir(expected, actual)
        self.assertEqual(gaps, [])

    def test_diff_reports_disabled_field_and_scope(self):
        expected = PIR.expected_full_ir("cplab_exp_01", "wq", {"m1": sample_catalog()})
        actual = self._actual()
        actual["models"]["m1"]["dataScope"] = "NONE"
        actual["models"]["m1"]["fields"][PIR.field_key("m1", "a")]["writeAble"] = False
        gaps = PD.diff_permission_ir(expected, actual)
        dims = {g["dimension"] for g in gaps}
        self.assertIn("data_scope", dims)
        self.assertIn("field_editable", dims)
        plan = PD.incremental_repair_plan(gaps)
        self.assertEqual(plan["models"], ["m1"])
        self.assertEqual(plan["operation"], "update_function")

    def test_missing_subtable_buttons_are_detected(self):
        expected = PIR.expected_full_ir("cplab_exp_01", "wq", {"m1": sample_catalog()})
        actual = self._actual()
        actual["models"]["m1"]["buttons"]["subtable"] = {}
        gaps = PD.diff_permission_ir(expected, actual)
        self.assertTrue(gaps)
        self.assertTrue(all(g["dimension"] == "buttons_subtable" for g in gaps), gaps[:3])

    def test_noop_diff_creates_no_write(self):
        expected = {"groupCode": "wq", "enabled": True, "models": {}}
        actual = {"groupCode": "wq", "enabled": True, "models": {}}
        self.assertEqual(PD.incremental_repair_plan(PD.diff_permission_ir(expected, actual))["writes"], [])


class ExecutorTests(unittest.TestCase):
    def _mock(self, payload=None):
        calls = []
        def t(method, api, body):
            calls.append((method, api, body))
            return {"status": 200, "body": {"errcode": 0, "errmsg": "ok", "data": payload}}
        return t, calls

    def test_scope_guard_blocks_other_app_and_schema(self):
        t, _ = self._mock()
        ex = PermissionAPIExecutor(t, app_code="cplab_exp_01", allowed_schema_codes=["m1"], allowed_group_ids=["g1"])
        with self.assertRaises(PermissionScopeError):
            ex.update_function([{"schemaCode": "official_model", "permissionGroupId": "g1"}])
        with self.assertRaises(PermissionScopeError):
            PermissionAPIExecutor(t, app_code="prod_app").update_function([{"schemaCode": "m1"}])
        with self.assertRaises(PermissionScopeError):
            ex.update_function({"schemaCode": "m1"})  # array required (errcode 10009 in live probe)

    def test_allowed_update_function_and_status(self):
        t, calls = self._mock({"ok": True})
        ex = PermissionAPIExecutor(t, allowed_schema_codes=["m1"], allowed_group_ids=["g1"])
        r = ex.update_function([{"schemaCode": "m1", "permissionGroupId": "g1", "functionCode": "m1"}])
        self.assertEqual(r, {"ok": True})
        self.assertEqual(calls[-1][1], "/api/api/system/permission/update_function")
        ex.update_group_status(["g1"], False)
        self.assertEqual(calls[-1][2], [{"id": "g1", "enabled": False}])

    def test_destructive_delete_requires_explicit_flag(self):
        t, _ = self._mock()
        ex = PermissionAPIExecutor(t, allowed_group_ids=["g1"])
        with self.assertRaises(PermissionScopeError):
            ex.delete_group("g1")

    def test_nonzero_errcode_raises(self):
        def t(method, api, body):
            return {"status": 200, "body": {"errcode": 10009, "errmsg": "类型转换异常"}}
        ex = PermissionAPIExecutor(t, allowed_schema_codes=["m1"])
        with self.assertRaises(PermissionAPIError):
            ex.update_function([{"schemaCode": "m1"}])


class ZipPermissionTests(unittest.TestCase):
    def test_native_zip_null_permissions_and_sidecar_roundtrip(self):
        td = str(ROOT / "artifacts"); stem = "_permtest_%d" % os.getpid()
        src = os.path.join(td, stem + "_native.zip"); out = os.path.join(td, stem + "_out.zip")
        try:
            with zipfile.ZipFile(src, "w") as z:
                z.writestr("app/manifest.json", json.dumps({"code": "cplab_exp_01", "permissions": None}))
                z.writestr("app/other.json", "{}")
            a = PZ.analyze_zip_permissions(src)
            self.assertIsNone(a["manifestPermissions"])
            self.assertFalse(a["nativePermissionSectionPresent"])
            self.assertEqual(a["status"], "not_exposed_in_native_export")
            sc = PZ.build_sidecar({"appCode": "cplab_exp_01", "groupCode": "wq", "models": {}})
            r = PZ.write_sidecar_zip(src, sc, out)
            self.assertTrue(r["crcOk"])
            self.assertEqual(PZ.read_sidecar(out)["sha256"], sc["sha256"])
            self.assertTrue(PZ.analyze_zip_permissions(out)["hasSidecar"])
            self.assertEqual(zipfile.ZipFile(src).namelist(), ["app/manifest.json", "app/other.json"])
        finally:
            for p in (src, out):
                try: os.remove(p)
                except FileNotFoundError: pass


if __name__ == "__main__":
    unittest.main()
