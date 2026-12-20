import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pack_chain import read_package
from preflight import base_checks, is_approved_builtin_base


class BuiltinBaseTests(unittest.TestCase):
    def test_exact_bundled_native_base_is_approved(self):
        path = ROOT / "assets/cloudpivot_8.6.51/native_base_all_controls_8.6.51.zip"
        base = read_package(path)
        self.assertTrue(is_approved_builtin_base(base))
        self.assertEqual(base_checks(base), [])

    def test_modified_builtin_base_is_not_implicitly_trusted(self):
        path = ROOT / "assets/cloudpivot_8.6.51/native_base_all_controls_8.6.51.zip"
        base = read_package(path)
        base["README.md"] = b"modified"
        self.assertFalse(is_approved_builtin_base(base))
        self.assertTrue(base_checks(base))


if __name__ == "__main__":
    unittest.main()
