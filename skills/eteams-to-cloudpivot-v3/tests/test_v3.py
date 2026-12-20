import json
import sys
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run import prepare, read, write_json
from permission_audit import screen
from test_migration import source_fixture
from test_old_form import fixture


class PortableTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.d = Path(temp.name)

    def invoke(self, src, out, *args):
        return subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts/run.py"),
                               str(src), "--out", str(out), *args], cwd=self.d,
                              capture_output=True, encoding="utf8")

    def test_directory_and_missing_paragraph_id(self):
        doc = fixture()
        preview = json.loads(doc["preview"])
        tree = json.loads(preview["formLayout"]["layoutDetail"])
        tree["layoutDetail"].insert(0, {"componentKey": "Paragraph", "content": "分组说明"})
        preview["formLayout"]["layoutDetail"] = json.dumps(tree)
        write_json(self.d / "preview.json", preview)
        write_json(self.d / "fields.json", json.loads(doc["fields"]))
        write_json(self.d / "templates.json", doc["templates"])
        out = self.d / "草稿"
        r = self.invoke(self.d, out, "--mode", "draft")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        report = read(out / "result/packages/migration-report.json")
        self.assertEqual(report["outputs"][0]["readback"], "passed")
        audit = report["forms"][0]["layoutAudit"]
        self.assertEqual(audit["engine"], "v3", audit)
        self.assertEqual(audit["coverage"]["mapped"]["paragraphs"], 1)
        self.assertNotEqual(self.invoke(self.d, out).returncode, 0)

    def test_review(self):
        form, _ = source_fixture(type="Customer")
        path = self.d / "a.wef"
        write_json(path, {"formLayoutVersion": form})
        out = self.d / "review"
        self.assertEqual(self.invoke(path, out).returncode, 2)
        answers = read(out / "selection-review.json")
        with self.assertRaises(ValueError):
            prepare([path], self.d, answers)
        answers["100"]["text_a"]["mode"] = "single"
        plan = prepare([path], self.d, answers)
        self.assertEqual(plan["forms"][0]["selectionModes"], {"text_a":"single"})

    def test_strict(self):
        out = self.d / "strict"
        self.assertEqual(self.invoke(ROOT / "examples/old.json", out, "--mode", "strict").returncode, 2)
        self.assertFalse(list(out.rglob("*.zip")))
        self.assertEqual(read(out / "summary.json")["status"], "blocked")

    def test_snapshot(self):
        self.assertEqual(screen([])["status"], "review")
        item = dict(visible=False, required=True, editable=False)
        node = dict(activityType="PARTICIPANT", propertyPermissions=[item])
        self.assertIn("hidden_required", screen([json.dumps(node)])["issues"])
        item["visible"] = True
        self.assertEqual(screen([node])["status"], "screened")
        item["visible"] = "false"
        self.assertEqual(screen([node])["status"], "review")
