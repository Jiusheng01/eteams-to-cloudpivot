"""Full-artifact schema + reference validation tests for Source IR v3."""
import hashlib
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from eteams_to_cloudpivot.ir.schema import load_schema, validate_document  # noqa: E402
from eteams_to_cloudpivot.ir.serialize import sha256_json  # noqa: E402
from eteams_to_cloudpivot.normalizers.build import _walk_envelopes  # noqa: E402

ART = ROOT / "artifacts" / "source-ir"
REPORTS = ROOT / "reports"


class FullArtifactsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = load_schema()
        cls.errors = []
        cls.ids = set()
        cls.id_types = {}
        cls.env_deps = []
        cls.field_count = 0
        cls.node_count = 0
        cls.edge_count = 0
        cls.condition_count = 0
        cls.subtable_count = 0
        cls.related_count = 0
        cls.formula_count = 0
        cls.formula_body_count = 0
        cls.form_files = sorted((ART / "forms").glob("*/*.json"))
        cls.wf_files = sorted((ART / "workflows").glob("*.json"))
        cls.form_ids = set()
        cls.deleted_ids = set(json.loads((ART / "deleted-forms.json").read_text(encoding="utf-8"))["items"][i]["formId"]
                              for i in range(23))
        for p in cls.form_files + cls.wf_files:
            doc = json.loads(p.read_text(encoding="utf-8"))
            errs = validate_document(doc, cls.schema)
            if errs:
                cls.errors.append((p.name, errs[:5]))
            if doc.get("documentType") == "source-ir.form":
                cls.form_ids.add(doc["form"]["formId"])
                cls.field_count += len(doc["fields"])
                cls.subtable_count += len(doc["subtables"])
                cls.related_count += len(doc["relatedPanels"])
                cls.formula_count += len(doc["formulas"])
                cls.formula_body_count += sum(1 for f in doc["formulas"] if f.get("bodyAvailable"))
            elif doc.get("documentType") == "source-ir.workflow":
                cls.node_count += len(doc["nodes"])
                cls.edge_count += len(doc["edges"])
                cls.condition_count += sum(len(e.get("conditions") or []) for e in doc["edges"])
            for e in _walk_envelopes(doc):
                cls.ids.add(e["resourceId"])
                cls.id_types.setdefault(e["resourceId"], e.get("objectType"))
                for d in e.get("dependencies", []) or []:
                    cls.env_deps.append((e["resourceId"], d.get("targetResourceId"),
                                         d.get("targetResourceType"), d.get("resolutionStatus")))

    def test_full_schema_validation_all_documents(self):
        self.assertEqual(self.errors, [])
        self.assertEqual(len(self.form_files), 157)
        self.assertEqual(len(self.wf_files), 66)

    def test_actual_counts_match_baseline(self):
        self.assertEqual(self.field_count, 2655)
        self.assertEqual(self.node_count, 339)
        self.assertEqual(self.edge_count, 301)
        self.assertEqual(self.condition_count, 34)
        self.assertEqual(self.subtable_count, 30)
        self.assertEqual(self.related_count, 19)
        self.assertEqual(self.formula_count, 50)
        self.assertEqual(self.formula_body_count, 50)
        self.assertEqual(len(self.form_ids), 157)
        self.assertFalse(self.form_ids & self.deleted_ids)

    def test_all_envelope_dependency_refs_resolve(self):
        bad = []
        for src, tgt, ttype, status in self.env_deps:
            if status == "resolved":
                if tgt not in self.ids:
                    bad.append((src, tgt))
                elif ttype and self.id_types.get(tgt) != ttype:
                    bad.append((src, tgt, ttype, self.id_types.get(tgt)))
            elif status == "unresolved" and not str(tgt).startswith("unresolved:"):
                bad.append((src, tgt, status))
        self.assertEqual(bad[:20], [])

    def test_index_and_report_consistency(self):
        index = json.loads((ART / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(len(index["forms"]), 157)
        self.assertEqual(len(index["workflows"]), 66)
        self.assertEqual(len(index["applications"]), 2)
        self.assertEqual(index["deletedForms"]["count"], 23)
        self.assertFalse(index["deletedForms"]["countsAsUnresolvedDependency"])
        v = json.loads((REPORTS / "SOURCE_IR_VALIDATION.json").read_text(encoding="utf-8"))
        self.assertEqual(v["status"], "passed")
        self.assertEqual(v["schemaValidation"]["errorCount"], 0)
        self.assertEqual(v["referenceValidation"]["errorCount"], 0)
        self.assertEqual(v["evidenceValidation"]["missingPaths"], [])
        self.assertEqual(v["objectsValidated"], 63754)
        self.assertEqual(v["baseline"]["actual"]["fieldCount"], 2655)
        self.assertTrue(v["baseline"]["matchesTaskBaseline"])

    def test_unresolved_report_and_deleted_exclusion(self):
        u = json.loads((REPORTS / "UNRESOLVED_DEPENDENCIES.json").read_text(encoding="utf-8"))
        self.assertEqual(u["total"], 19)
        self.assertEqual(u["deletedFormsExcluded"]["count"], 23)
        self.assertFalse(u["deletedFormsExcluded"]["countsAsUnresolvedDependency"])
        g = json.loads((REPORTS / "MIGRATION_DEPENDENCY_GRAPH.json").read_text(encoding="utf-8"))
        self.assertEqual(g["summary"]["edgeCount"], 334)
        self.assertEqual(g["summary"]["unresolvedCount"], 19)
        self.assertEqual(g["summary"]["byResolutionStatus"].get("resolved"), 315)
        for item in u["items"]:
            self.assertNotIn(item.get("targetFormId"), self.deleted_ids)

    def test_manifest_hashes_are_consistent(self):
        m = json.loads((ART / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(m["files"]), 226)
        self.assertEqual(m["buildId"], sha256_json([{"path": f["path"], "sha256": f["sha256"]} for f in m["files"]]))
        self.assertEqual(m["counts"]["formDocuments"], 157)
        self.assertEqual(m["counts"]["workflowDocuments"], 66)
        listed = {f["path"] for f in m["files"]}
        self.assertIn("index.json", listed)
        self.assertIn("deleted-forms.json", listed)
        self.assertIn("migration-plan.json", listed)


if __name__ == "__main__":
    unittest.main()
