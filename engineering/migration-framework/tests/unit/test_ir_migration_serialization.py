"""Source IR version migration / serialization tests."""
import copy
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
WS = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))

from eteams_to_cloudpivot.ir.migrate import detect_version, migrate_document, migrate_v1_document  # noqa: E402
from eteams_to_cloudpivot.ir.schema import load_schema, validate  # noqa: E402
from eteams_to_cloudpivot.ir.serialize import canonical_json  # noqa: E402
from eteams_to_cloudpivot.ir.models import IRRecord  # noqa: E402


class MigrationSerializationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = load_schema()
        cls.v1 = json.loads((WS / "eteams-research" / "source-ir" / "examples" /
                             "form-new-1343495096316158014.json").read_text(encoding="utf-8"))

    def test_detect_v1(self):
        self.assertEqual(detect_version(self.v1), "1.0")

    def test_v1_to_v3_is_lossless_and_envelope_complete(self):
        migrated = migrate_document(self.v1)
        self.assertEqual(migrated["schemaVersion"], "3.0.0")
        self.assertEqual(migrated["documentType"], "source-ir.legacy-adapter")
        env = migrated["envelope"]
        self.assertEqual(env["schemaVersion"], "3.0.0")
        self.assertEqual(env["sourcePlatform"], "eteams")
        self.assertIn("resourceId", env)
        self.assertIn("originalEvidence", env)
        self.assertEqual(env["normalizationStatus"], "partial")
        self.assertFalse(env["validationStatus"]["isModelled"])
        self.assertEqual(env["validationStatus"]["level"], "not_verified")
        self.assertEqual(env["extensions"]["legacyV1"], self.v1)
        self.assertEqual(migrated["extensions"]["legacyV1"], self.v1)
        errs = validate(env, {"$ref": "#/$defs/CommonEnvelope"}, self.schema)
        self.assertEqual(errs, [])

    def test_migration_is_idempotent(self):
        migrated = migrate_document(self.v1)
        again = migrate_document(migrated)
        self.assertEqual(again["schemaVersion"], "3.0.0")
        self.assertEqual(again, migrated)

    def test_v2_upgrade(self):
        v2 = {"schemaVersion": "2.0.0", "documentType": "x", "extensions": {}}
        out = migrate_document(v2)
        self.assertEqual(out["schemaVersion"], "3.0.0")
        self.assertIn("migrationNote", out["extensions"])

    def test_unknown_version_raises(self):
        with self.assertRaises(ValueError):
            migrate_document({"schemaVersion": "9.9.9"})

    def test_irrecord_roundtrip_on_real_application(self):
        index = json.loads((ROOT / "artifacts" / "source-ir" / "index.json").read_text(encoding="utf-8"))
        app = index["applications"][0]
        rec = IRRecord.from_dict(app)
        self.assertEqual(rec.to_dict(), app)

    def test_canonical_json_is_order_independent(self):
        a = {"b": [1, 2], "a": {"y": 1, "x": 2}}
        b = {"a": {"x": 2, "y": 1}, "b": [1, 2]}
        self.assertEqual(canonical_json(a), canonical_json(b))


if __name__ == "__main__":
    unittest.main()
