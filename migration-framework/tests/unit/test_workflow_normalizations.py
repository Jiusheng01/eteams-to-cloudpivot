import copy
import json
import unittest
from pathlib import Path

from eteams_to_cloudpivot.builders.workflow_normalizations import (
    changed_top_level_keys,
    repair_workflow_container_references,
)

ROOT = Path(__file__).resolve().parents[2]


class WorkflowNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.draft = {
            "schemaCode": "demo_model", "workflowCode": "demo_wf", "workflowVersion": 1,
            "activities": [
                {"activityCode": "Activity1", "buttonPermission": {"containerCode": None}},
                {"activityCode": "Activity2", "buttonPermission": {"containerCode": "lab_wf0_model", "customBtns": []}},
                {"activityCode": "Activity3", "buttonPermission": {"containerCode": "lab_wf0_model", "customBtns": [{"x": "lab_wf0_model"}]}},
                {"activityCode": "Activity4"},
            ],
            "originateActivity": {"activityCode": "Activity2", "buttonPermission": {"containerCode": "lab_wf0_model"}},
            "startActivity": {"activityCode": "Activity1"},
            "rules": [{"preActivityCode": "Activity1", "postActivityCode": "Activity2"}],
        }

    def test_rebinds_all_nested_container_codes_and_only_that_field(self):
        before = copy.deepcopy(self.draft)
        r = repair_workflow_container_references(self.draft, target_model_code="demo_model", scaffold_container_codes={"lab_wf0_model"})
        out = r["draft"]
        codes = []
        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k == "containerCode": codes.append(v)
                    walk(v)
            elif isinstance(o, list):
                for v in o: walk(v)
        walk(out)
        self.assertEqual(codes, [None, "demo_model", "demo_model", "demo_model"])
        self.assertEqual(self.draft, before)
        self.assertEqual(changed_top_level_keys(self.draft, out), ["activities", "originateActivity"])
        self.assertEqual(len(r["changes"]), 3)
        # custom button payload must not be rewritten just because it mentions the old string
        self.assertEqual(out["activities"][2]["buttonPermission"]["customBtns"], [{"x": "lab_wf0_model"}])
        self.assertEqual(out["rules"], self.draft["rules"])

    def test_same_target_is_unchanged_and_idempotent(self):
        r1 = repair_workflow_container_references(self.draft, target_model_code="demo_model")
        r2 = repair_workflow_container_references(r1["draft"], target_model_code="demo_model")
        self.assertTrue(r2["unchanged"]); self.assertEqual(r2["changes"], [])
        self.assertEqual(r1["draft"], r2["draft"])

    def test_explicit_scaffold_restriction_rebinds_only_known_code(self):
        d = {"activities": [{"buttonPermission": {"containerCode": "other_foreign"}}, {"buttonPermission": {"containerCode": "lab_wf0_model"}}]}
        r = repair_workflow_container_references(d, target_model_code="demo_model", scaffold_container_codes={"lab_wf0_model"})
        self.assertEqual([a["buttonPermission"]["containerCode"] for a in r["draft"]["activities"]], ["other_foreign", "demo_model"])

    def test_models_without_containers_unchanged(self):
        d = {"activities": [{"activityCode": "A"}], "rules": []}
        r = repair_workflow_container_references(d, target_model_code="demo_model")
        self.assertTrue(r["unchanged"])

    @unittest.skipUnless((ROOT / "closure" / "runs" / "RUN-20261220-HR-R3-AFTER-REPAIR-02" / "readback_snapshot.json").exists(), "real snapshot not present")
    def test_real_five_workflows_leak_counts(self):
        snap = json.loads((ROOT / "closure" / "runs" / "RUN-20261220-HR-R3-AFTER-REPAIR-02" / "readback_snapshot.json").read_text(encoding="utf-8"))
        wf_to_model = {"mhr_wf_onboard": "mhr_onboard", "mhr_wf_regular": "mhr_regular",
                       "mhr_wf_transfer": "mhr_transfer", "mhr_wf_resign": "mhr_resign",
                       "mhr_wf_handover": "mhr_handover"}
        total = 0
        for wc, w in snap["workflows"].items():
            draft = w["draft"]
            target = wf_to_model[wc]
            r = repair_workflow_container_references(draft, target_model_code=target, scaffold_container_codes={"lab_wf0_model"})
            total += len(r["changes"])
            self.assertEqual(r["changes"] and all(c["new"] == target for c in r["changes"]), bool(r["changes"]))
        self.assertEqual(total, 29)  # onboard 4 + regular 6 + transfer 5 + resign 6 + handover 8


if __name__ == "__main__":
    unittest.main()
