"""Source IR v3 schema contract tests (offline)."""
import copy
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from eteams_to_cloudpivot.ir.envelope import OBJECT_TYPES  # noqa: E402
from eteams_to_cloudpivot.ir.schema import load_schema, validate, validate_document  # noqa: E402

ART = ROOT / "artifacts" / "source-ir"


class SchemaContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = load_schema()

    def test_schema_is_draft_2020_12_and_self_contained(self):
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(self.schema["$id"], "urn:eteams:source-ir:3.0.0")
        self.assertIn("$defs", self.schema)
        refs = []
        def walk(x):
            if isinstance(x, dict):
                if "$ref" in x:
                    refs.append(x["$ref"])
                for v in x.values():
                    walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)
        walk(self.schema)
        self.assertTrue(refs)
        for r in refs:
            self.assertTrue(r.startswith("#/"), r)

    def test_all_21_object_types_defined(self):
        self.assertEqual(len(OBJECT_TYPES), 21)
        for name in OBJECT_TYPES:
            self.assertIn(name, self.schema["$defs"], name)
            self.assertIn("$defs", self.schema)

    def test_every_object_definition_extends_common_envelope(self):
        for name in OBJECT_TYPES:
            d = self.schema["$defs"][name]
            self.assertIn("allOf", d, name)
            self.assertIn({"$ref": "#/$defs/CommonEnvelope"}, d["allOf"], name)
            second = d["allOf"][1]
            self.assertIn("objectType", second["required"], name)
            self.assertEqual(second["properties"]["objectType"], {"const": name}, name)

    def test_common_envelope_has_eleven_required_fields(self):
        ce = self.schema["$defs"]["CommonEnvelope"]
        expected = {"schemaVersion", "sourcePlatform", "sourceVersion", "resourceId",
                    "resourceCode", "name", "dependencies", "originalEvidence",
                    "normalizationStatus", "unsupportedProperties", "validationStatus"}
        self.assertTrue(expected.issubset(set(ce["required"])))
        self.assertIn("extensions", ce["required"])
        self.assertEqual(ce["properties"]["schemaVersion"]["const"], "3.0.0")
        self.assertEqual(ce["properties"]["sourcePlatform"]["const"], "eteams")

    def test_validator_detects_missing_required_and_bad_const(self):
        s = {"type": "object", "required": ["a"], "properties": {"a": {"const": 1}}}
        self.assertEqual(validate({"a": 1}, s), [])
        self.assertTrue(validate({}, s))
        self.assertTrue(validate({"a": 2}, s))

    def test_envelope_required_field_is_enforced_on_real_application(self):
        index = json.loads((ART / "index.json").read_text(encoding="utf-8"))
        app = copy.deepcopy(index["applications"][0])
        ref = {"$ref": "#/$defs/ApplicationIR"}
        self.assertEqual(validate(app, ref, self.schema), [])
        del app["name"]
        self.assertTrue(validate(app, ref, self.schema))

    def test_index_and_manifest_validate(self):
        for name in ("index.json", "manifest.json", "deleted-forms.json", "migration-plan.json"):
            doc = json.loads((ART / name).read_text(encoding="utf-8"))
            self.assertEqual(validate_document(doc, self.schema), [], name)

    def test_schema_rejects_wrong_document_type(self):
        doc = json.loads((ART / "index.json").read_text(encoding="utf-8"))
        doc["documentType"] = "wrong"
        self.assertTrue(validate_document(doc, self.schema))


if __name__ == "__main__":
    unittest.main()
