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

    def test_unified_capture_uses_current_form_converter(self):
        new = read(ROOT / "examples/new.json")
        new["exportSchemaVersion"] = 6
        old = read(ROOT / "examples/old.json")
        old.update(module="workflow", exportSchemaVersion=4, formId=str(old["formId"]))
        identities = [{k: form[k] for k in ("module", "formId")} for form in (new, old)]
        captured = self.d / "browser-download.json"
        write_json(captured, {
            "schema": "eteams-app-capture/1", "root": identities[0], "expectedForms": identities,
            "forms": [{"bundle": form} for form in (new, old)], "discovery": {"selected": 1}, "issues": [],
        })
        out = self.d / "capture-plan"
        result = self.invoke(captured, out, "--mode", "plan")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([f["id"] for f in read(out / "inventory.json")],
                         [new["formId"], old["formId"]])
        self.assertEqual(read(out / "source-1-form-1.json")["layout"], new["layout"])
        self.assertEqual(read(out / "summary.json")["applicationExports"][0]["workflowCountForReview"], 1)

    def test_application_directory_reports_missing_form_and_blocks_strict(self):
        new = read(ROOT / "examples/new.json")
        new["exportSchemaVersion"] = 6
        package = self.d / "package"
        present = {"module": "workflow", "formId": new["formId"]}
        missing = {"module": "biaoge", "formId": "9000000000000000090"}
        detail = f"forms/workflow/{new['formId']}.json"
        (package / "forms/workflow").mkdir(parents=True)
        write_json(package / detail, new)
        manifest = {"schemaVersion": 1, "scope": "current-form-direct-workflows-and-their-bound-forms",
                    "status": "partial", "applications": [{
                        "rootForm": present, "forms": [
                            {**present, "detailFile": detail}, {**missing, "detailFile": None, "status": "missing"},
                        ], "workflows": [{"workflowId": "9000000000000000091"}],
                    }]}
        write_json(package / "applications.json", manifest)
        out = self.d / "partial"
        result = self.invoke(package, out, "--mode", "strict")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        report = read(out / "summary.json")
        self.assertEqual(report["applicationExports"][0]["missingFormKeys"], ["biaoge/9000000000000000090"])
        self.assertTrue((out / "plan.json").is_file())
        self.assertFalse(list(out.rglob("*.zip")))
        manifest["applications"][0]["forms"][0]["detailFile"] = "../outside.json"
        write_json(package / "applications.json", manifest)
        invalid = self.invoke(package / "applications.json", self.d / "invalid", "--mode", "plan")
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("导出路径", invalid.stderr)

    def test_snapshot(self):
        self.assertEqual(screen([])["status"], "review")
        item = dict(visible=False, required=True, editable=False)
        node = dict(activityType="PARTICIPANT", propertyPermissions=[item])
        self.assertIn("hidden_required", screen([json.dumps(node)])["issues"])
        item["visible"] = True
        self.assertEqual(screen([node])["status"], "screened")
        item["visible"] = "false"
        self.assertEqual(screen([node])["status"], "review")
