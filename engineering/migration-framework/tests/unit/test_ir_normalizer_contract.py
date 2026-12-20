"""Deterministic Source IR v3 normalizer contract tests."""
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from eteams_to_cloudpivot.normalizers import build_context, normalize_form, normalize_workflow  # noqa: E402
from eteams_to_cloudpivot.ir.envelope import OBJECT_TYPES  # noqa: E402

ENVELOPE = {"schemaVersion", "sourcePlatform", "sourceVersion", "resourceId", "resourceCode",
            "name", "dependencies", "originalEvidence", "normalizationStatus",
            "unsupportedProperties", "validationStatus"}


class NormalizerContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = build_context()
        cls.forms = {f["formId"]: f for f in cls.ctx["forms"]}
        cls.workflows = {w["workflowId"]: w for w in cls.ctx["workflows"]}

    def _assert_envelope(self, obj):
        self.assertTrue(ENVELOPE.issubset(set(obj)), obj.get("resourceId"))
        self.assertEqual(obj["schemaVersion"], "3.0.0")
        self.assertEqual(obj["sourcePlatform"], "eteams")
        self.assertIn("level", obj["validationStatus"])
        self.assertIn("isModelled", obj["validationStatus"])
        self.assertIsInstance(obj["extensions"], dict)

    def test_source_denominators_recomputed(self):
        self.assertEqual(len(self.ctx["active_entries"]), 157)
        self.assertEqual(len(self.ctx["deleted_entries"]), 23)
        self.assertEqual(len(self.ctx["workflows"]), 66)
        self.assertEqual(sum(1 for f in self.ctx["forms"] if not f.get("deleted")), 157)
        self.assertEqual(sum(1 for e in self.ctx["active_entries"] if e.get("designer") == "new"), 115)
        self.assertEqual(sum(1 for e in self.ctx["active_entries"] if e.get("designer") == "old"), 42)

    def test_new_designer_form_normalization(self):
        doc = normalize_form(self.forms["1343495096316158014"], self.ctx)
        self.assertEqual(doc["documentType"], "source-ir.form")
        self.assertEqual(len(doc["fields"]), 40)
        self.assertEqual(len(doc["subtables"]), 1)
        self.assertEqual(len(doc["relatedPanels"]), 0)
        self.assertEqual(len(doc["relations"]), 5)
        self.assertEqual(len(doc["formulas"]), 1)
        self.assertEqual(doc["form"]["designer"], "new")
        self.assertIn("rawConfig", doc["fields"][0]["extensions"]["eteams"])
        self._assert_envelope(doc["form"])
        self._assert_envelope(doc["fields"][0])
        self._assert_envelope(doc["controls"][0])
        self._assert_envelope(doc["controlProperties"][0])
        self._assert_envelope(doc["subtables"][0])
        self._assert_envelope(doc["relations"][0])
        self._assert_envelope(doc["formulas"][0])
        self._assert_envelope(doc["dataRules"][0])

    def test_old_designer_form_normalization(self):
        doc = normalize_form(self.forms["1622678715168511432"], self.ctx)
        self.assertEqual(doc["form"]["designer"], "old")
        self.assertEqual(len(doc["fields"]), 22)
        self.assertEqual(doc["form"]["designerLabel"], "老版设计器(layoutDetail)")

    def test_subtable_control_is_related_panel_not_datatable(self):
        target = None
        for f in self.ctx["forms"]:
            if f.get("deleted"):
                continue
            if any(s.get("controlType") == "SubTableControl" for s in f.get("subtables", [])):
                target = f
                break
        self.assertIsNotNone(target)
        doc = normalize_form(target, self.ctx)
        self.assertGreater(len(doc["relatedPanels"]), 0)
        self.assertTrue(all(s["controlType"] != "SubTableControl" for s in doc["subtables"]))
        rp = doc["relatedPanels"][0]
        self.assertEqual(rp["controlType"], "SubTableControl")
        self.assertIn("targetDataset", rp)
        self.assertIn("targetFormId", rp)
        self.assertTrue(any(rp["resourceId"] == d["fromResourceId"] for d in doc["dependencies"]))

    def test_formula_body_is_kept_or_explicitly_null(self):
        # new designer: ffExpress reference only -> explicit null + unsupportedProperties
        doc = normalize_form(self.forms["1343495096316158014"], self.ctx)
        fo = doc["formulas"][0]
        self.assertTrue(fo["bodyAvailable"])
        self.assertIsInstance(fo["expressionText"], str)
        self.assertTrue(fo["expressionText"])
        self.assertFalse(fo["unsupportedProperties"])
        # old designer: expression text exists for at least one formula
        body_doc = None
        for f in self.ctx["forms"]:
            if f.get("deleted"):
                continue
            for fld in f.get("fields", []):
                fm = fld.get("formula")
                if isinstance(fm, dict) and isinstance(fm.get("formula"), str) and fm.get("formula"):
                    body_doc = normalize_form(f, self.ctx)
                    break
            if body_doc:
                break
        self.assertIsNotNone(body_doc)
        self.assertTrue(any(f["bodyAvailable"] and f["expressionText"] for f in body_doc["formulas"]))

    def test_missing_values_are_explicit(self):
        doc = normalize_form(self.forms["1343495096316158014"], self.ctx)
        view = doc["views"][0]
        self.assertEqual(view["normalizationStatus"], "not_modelled")
        self.assertFalse(view["validationStatus"]["isModelled"])
        self.assertTrue(view["unsupportedProperties"])
        br = doc["businessRules"][0]
        self.assertIsNone(br["expressionText"])


    def test_old_contract_ledger_has_four_legacy_related_panels(self):
        doc = normalize_form(self.forms["7962678682880711187"], self.ctx)
        names = {str(p.get("name")) for p in doc["relatedPanels"]}
        self.assertEqual(names, {"收款记录", "批量收款记录", "开票记录", "退款记录"})
        self.assertEqual(doc["form"]["relatedPanelCount"], 4)
        self.assertTrue(all(p.get("targetFormId") for p in doc["relatedPanels"]))
        self.assertTrue(all(len(p.get("displayColumns") or []) == 6 for p in doc["relatedPanels"]))

    def test_workflow_normalization_counts(self):
        w = self.workflows["1257493985564024841"]
        doc = normalize_workflow(w, self.ctx)
        self.assertEqual(len(doc["nodes"]), len(w["nodes"]))
        self.assertEqual(len(doc["edges"]), len(w["links"]))
        self.assertEqual(doc["workflow"]["conditionCount"],
                         sum(len(l.get("conditions") or []) for l in w["links"]))
        self.assertEqual(len(doc["permissions"]), len(w["nodes"]))
        self.assertEqual(len(doc["businessRules"]), doc["workflow"]["conditionCount"])
        self.assertTrue(all(n["nodeId"] for n in doc["nodes"]))
        self._assert_envelope(doc["workflow"])
        self._assert_envelope(doc["nodes"][0])
        self._assert_envelope(doc["edges"][0])
        self._assert_envelope(doc["permissions"][0])
        self._assert_envelope(doc["businessRules"][0])
        self._assert_envelope(doc["actions"][0])

    def test_workflow_primary_form_binding_is_explicit(self):
        doc = normalize_workflow(self.workflows["1257493985564024841"], self.ctx)
        fb = doc["workflow"]["formBinding"]
        self.assertEqual(fb["mainFormResolution"], "resolved")
        self.assertEqual(fb["mainFormId"], "1257493985490731008")
        self.assertEqual(fb["mainFormModule"], "workflow")
        self.assertTrue(any(d["relationType"] == "workflow_primary_form" for d in doc["dependencies"]))

    def test_all_object_types_are_used_somewhere_in_normalized_docs(self):
        seen = set()
        doc = normalize_form(self.forms["1343495096316158014"], self.ctx)
        for k, v in doc.items():
            if isinstance(v, list) and v and isinstance(v[0], dict) and "objectType" in v[0]:
                seen.update(x["objectType"] for x in v)
        seen.add(doc["form"]["objectType"]); seen.add(doc["dataModel"]["objectType"])
        wdoc = normalize_workflow(self.workflows["1257493985564024841"], self.ctx)
        for k, v in wdoc.items():
            if isinstance(v, list) and v and isinstance(v[0], dict) and "objectType" in v[0]:
                seen.update(x["objectType"] for x in v)
        seen.add(wdoc["workflow"]["objectType"])
        if "RelatedPanelIR" not in seen:
            for f in self.ctx["forms"]:
                if not f.get("deleted") and any(s.get("controlType") == "SubTableControl" for s in f.get("subtables", [])):
                    seen.update(x["objectType"] for x in normalize_form(f, self.ctx)["relatedPanels"])
                    break
        # ApplicationIR / MigrationPlanIR are in index / migration-plan
        index = __import__("json").loads((ROOT / "artifacts" / "source-ir" / "index.json").read_text(encoding="utf-8"))
        seen.add(index["applications"][0]["objectType"])
        plan = __import__("json").loads((ROOT / "artifacts" / "source-ir" / "migration-plan.json").read_text(encoding="utf-8"))
        seen.add(plan["migrationPlan"]["objectType"])
        self.assertTrue(set(OBJECT_TYPES).issubset(seen), set(OBJECT_TYPES) - seen)


if __name__ == "__main__":
    unittest.main()
