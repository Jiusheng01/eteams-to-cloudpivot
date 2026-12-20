"""Offline tests for NativeZipInspector and ImportPlanner.

No test in this file sends any network request or performs a platform import.
The real export ZIPs are read from artifact paths; every plan is asserted to
have ``import_executed is False`` and every sequence step ``executed is False``.
"""
from __future__ import annotations

import io
import sys
import unittest
import zipfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from eteams_to_cloudpivot.zipimport import (  # noqa: E402
    ImportPlanner, NativeZipInspector,
)

LAB = "cplab_exp_01"
NS = "lab0"
ZIP_PUBLISH = _ROOT / "artifacts" / "runs" / "RUN-20261219-APP-PUBLISH" / "after-app-publish.zip"
ZIP_RELATION = _ROOT / "artifacts" / "runs" / "RUN-20261219-0004-V2-REL" / "after-relation.zip"


def _lab_ledger(inspection):
    """Build a complete laboratory ownership ledger covering all package codes."""
    codes = set()
    for key in ("schemaCode", "code", "workflowCode"):
        ref = inspection.references.get(key)
        if ref:
            codes.update(ref.get("distinct_values", []))
    for group in ("modelCodeList", "formCodeList", "workflowCodeList", "appCodeList"):
        for row in inspection.code_candidates.get(group, []):
            if row.get("code"):
                codes.add(row["code"])
    return [
        {
            "appCode": LAB,
            "namespace": NS,
            "schemaCode": code,
            "resourceType": "model",
            "resourceId": code,
        }
        for code in sorted(codes) if code
    ]


class NativeZipInspectorTests(unittest.TestCase):
    def test_inspector_parses_real_export_zip(self):
        self.assertTrue(ZIP_PUBLISH.exists(), "expected real export ZIP fixture")
        inspection = NativeZipInspector().inspect(ZIP_PUBLISH)
        self.assertEqual(inspection.manifest.get("code"), LAB)
        self.assertEqual(inspection.manifest.get("appNameSpace"), NS)
        self.assertEqual(inspection.member_count, 11)
        self.assertTrue(inspection.crc_all_ok)
        self.assertEqual(inspection.package_sha256,
                         "5058ec92f81a1bc3130bcf00788c0d153d9cc7878866861478e9f37beb924fd6")
        self.assertTrue(inspection.manifest_path.endswith("manifest.json"))
        self.assertEqual(inspection.references["schemaCode"]["distinct"], 9)
        self.assertIn("lab_rel_contract", inspection.references["schemaCode"]["distinct_values"])

    def test_inspector_accepts_bytes_and_relation_zip(self):
        raw = ZIP_RELATION.read_bytes()
        inspection = NativeZipInspector().inspect(raw, source="memory:after-relation.zip")
        self.assertEqual(inspection.package_bytes, len(raw))
        self.assertTrue(inspection.crc_all_ok)
        self.assertEqual(inspection.manifest.get("code"), LAB)

    def test_inspector_rejects_non_zip(self):
        with self.assertRaises(Exception):
            NativeZipInspector().inspect(b"this is not a zip")


class ImportPlannerTests(unittest.TestCase):
    def setUp(self):
        self.inspection = NativeZipInspector().inspect(ZIP_PUBLISH)
        self.ledger = _lab_ledger(self.inspection)
        self.planner = ImportPlanner()

    def test_planner_denies_wrong_target(self):
        plan = self.planner.plan(
            ZIP_PUBLISH, target_app_code="formal_business_app", target_namespace="prod",
            ledger=self.ledger, ledger_complete=True, conflict_policy="fail_on_conflict",
        )
        self.assertFalse(plan.plan_allowed)
        self.assertFalse(plan.guard_decision.allowed)
        self.assertTrue(any("IMPORT_TARGET_NOT_ISOLATED" in c for c in plan.guard_decision.codes))

    def test_planner_denies_incomplete_ledger(self):
        plan = self.planner.plan(
            ZIP_PUBLISH, ledger=self.ledger, ledger_complete=False,
            conflict_policy="skip_existing",
        )
        self.assertFalse(plan.plan_allowed)
        self.assertIn("IMPORT_LEDGER_INCOMPLETE", plan.guard_decision.codes)

    def test_planner_allows_skip_existing_for_isolated_lab(self):
        plan = self.planner.plan(
            ZIP_PUBLISH, ledger=self.ledger, ledger_complete=True,
            conflict_policy="skip_existing",
        )
        self.assertTrue(plan.plan_allowed, plan.guard_decision.to_dict())
        self.assertTrue(plan.guard_decision.allowed)
        self.assertIs(plan.import_executed, False)
        for step in plan.sequence:
            self.assertIs(step["executed"], False)

    def test_planner_payload_and_codemap_are_drafts(self):
        plan = self.planner.plan(
            ZIP_PUBLISH, ledger=self.ledger, ledger_complete=True,
            conflict_policy="skip_existing", group_id="3b7f290bb2884995949f6426e0998b73",
        )
        payload = plan.payload_draft
        for field in ("fileName", "groupId", "codeMap", "dependencies",
                      "override", "permissionOverride", "referenceList"):
            self.assertIn(field, payload)
        self.assertEqual(payload["groupId"], "3b7f290bb2884995949f6426e0998b73")
        self.assertIs(payload["override"], False)
        self.assertEqual(plan.code_map_draft["appCodeList"][0]["newCode"], LAB)
        self.assertTrue(all(row["status"] == "draft_no_server_check"
                            for row in plan.code_map_draft["modelCodeList"]))

    def test_planner_denies_unsafe_zip_member(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("../../evil.json", '{"schemaCode":"evil"}')
            zf.writestr("manifest.json", '{"code":"cplab_exp_01","appNameSpace":"lab0"}')
        plan = self.planner.plan(
            buf.getvalue(), ledger=self.ledger, ledger_complete=True,
            conflict_policy="skip_existing",
        )
        self.assertFalse(plan.plan_allowed)
        self.assertTrue(any("unsafe" in n for n in plan.inspection.unsafe_members)
                        or any("IMPORT_UNSAFE_MEMBER" == c for c in plan.guard_decision.codes))

    def test_planner_denies_formal_collision(self):
        foreign_ledger = list(self.ledger) + [
            {
                "appCode": "formal_business",
                "namespace": "prod",
                "schemaCode": "lab_rel_pay",
                "resourceType": "model",
                "resourceId": "lab_rel_pay",
            }
        ]
        plan = self.planner.plan(
            ZIP_PUBLISH, ledger=foreign_ledger, ledger_complete=True,
            conflict_policy="overwrite_lab_only", overwrite_policy="lab_only",
        )
        self.assertFalse(plan.plan_allowed)
        self.assertIn("IMPORT_FORMAL_COLLISION", plan.guard_decision.codes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
