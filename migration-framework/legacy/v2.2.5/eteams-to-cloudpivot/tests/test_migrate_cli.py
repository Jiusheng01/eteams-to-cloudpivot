"""Portable CLI behavior, using synthetic input fixtures."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_migration import SCRIPTS, base_fixture, source_fixture, write_zip
from migrate import generate_plan


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = self.root / "native base.zip"
        write_zip(self.base, base_fixture(), prefix="base/")
        self.source = self.make_source("源 配置.json", "100")

    def make_source(self, filename, id_, ref=None):
        form, nodes = source_fixture()
        form["formId"] = id_
        if ref:
            nodes["node"].update(type="FormData", sformId=ref, isSingle=True)
        path = self.root / filename
        path.write_text(json.dumps({"formLayoutVersion": form}, ensure_ascii=False), encoding="utf-8")
        return path

    def run_cli(self, name, *args, sources=None):
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(SCRIPTS / "migrate.py"),
             *(str(s) for s in (sources if sources is not None else [self.source])),
             "--base", str(self.base), "--out", str(self.root / name), *args],
            cwd=self.root, capture_output=True, text=True, encoding="utf-8")

    def test_inspect_blocks_zip_and_preserves_source(self):
        before = self.source.read_bytes()
        r = self.run_cli("audit", "--mode", "inspect")
        self.assertEqual(r.returncode, 0, r.stderr)
        details = json.loads(r.stdout)
        self.assertEqual(details["status"], "inspected")
        self.assertEqual(details["candidateCodes"], ["wef_100"])
        self.assertFalse(list((self.root / "audit").rglob("*.zip")))
        self.assertEqual(self.source.read_bytes(), before)

    def test_strict_requires_confirmation(self):
        r = self.run_cli("strict", "--mode", "strict")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(json.loads(r.stdout)["reason"], "strict_pending_differences")
        self.assertFalse(list((self.root / "strict").rglob("*.zip")))

    def test_default_direct_conversion_with_pending(self):
        r = self.run_cli("direct")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        result = json.loads(r.stdout)
        self.assertGreater(result["pending"], 0)
        self.assertFalse(result["runtimeVerified"])
        self.assertEqual(len(list((self.root / "direct").rglob("*.zip"))), 1)

    def test_draft_and_no_overwrite(self):
        r = self.run_cli("draft", "--mode", "draft")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "candidate")
        self.assertEqual(len(list((self.root / "draft").rglob("*.zip"))), 1)
        r = self.run_cli("draft", "--mode", "draft")
        self.assertEqual(r.returncode, 2)
        self.assertIn("输出目录非空", r.stderr)

    def test_strict_confirmed_scope(self):
        r = self.run_cli("strict_ok", "--mode", "strict", "--visibility", "TEST_SCOPE", "TEST_SCOPE")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "candidate")

    def test_order_and_cycles(self):
        ref = self.make_source("ref.json", "200", "100")
        plan = generate_plan([ref, self.source])
        self.assertEqual([s["code"] for s in plan["forms"]], ["wef_100", "wef_200"])
        a = self.make_source("a.json", "300", "400")
        b = self.make_source("b.json", "400", "300")
        with self.assertRaisesRegex(ValueError, "循环"):
            generate_plan([a, b])

    def test_reviewed_plan_relative_paths(self):
        plan = self.root / "plan.json"
        plan.write_text(json.dumps({"forms": [{"path": self.source.name, "code": "custom"}]}, ensure_ascii=False), encoding="utf-8")
        r = self.run_cli("planned", "--plan", str(plan), "--mode", "inspect", sources=[])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["candidateCodes"], ["custom"])

if __name__ == "__main__":
    unittest.main()
