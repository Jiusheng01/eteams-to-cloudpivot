import copy
import json
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from eteams_to_cloudpivot.builders.control_forms import (
    ControlContractError,
    ControlContractRegistry,
    build_field_create_body,
    build_form_control,
    build_form_draft,
    set_option,
)


class ControlFormsBuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = ControlContractRegistry.load()

    def test_registry_has_50_explicit_types(self):
        self.assertEqual(len(self.registry.types()), 50)
        self.assertIn(1, self.registry)
        self.assertEqual(self.registry.get(1).control_key, "Text")
        self.assertEqual(self.registry.get(201).property_type, 8)
        with self.assertRaises(ControlContractError):
            self.registry.get(99999)

    def test_text_field_body_from_defaults(self):
        b = build_field_create_body(self.registry, 1, schema_code="lab_cov", code="lab_cov_text", name="实验文本")
        self.assertEqual(b["propertyType"], 0)
        self.assertEqual(b["propertyLength"], 200)
        self.assertEqual(b["schemaCode"], "lab_cov")
        opts = json.loads(b["options"])
        self.assertEqual(opts["name"], "实验文本")
        self.assertEqual(opts["maxLength"], 200)
        self.assertEqual(opts["placeholder"], "请输入")
        self.assertIsInstance(opts["name_i18n"], str)

    def test_builder_does_not_mutate_registry_defaults(self):
        before = copy.deepcopy(self.registry.get(1).defaults)
        b1 = build_field_create_body(self.registry, 1, schema_code="lab_cov", code="lab_cov_a", name="A",
                                     options_overrides={"maxLength": 20})
        b2 = build_field_create_body(self.registry, 1, schema_code="lab_cov", code="lab_cov_b", name="B")
        self.assertEqual(json.loads(b1["options"])["maxLength"], 20)
        self.assertEqual(json.loads(b2["options"])["maxLength"], 200)
        self.assertEqual(before, self.registry.get(1).defaults)

    def test_non_data_and_unknown_controls_fail_closed(self):
        with self.assertRaises(ControlContractError):
            build_field_create_body(self.registry, 250, schema_code="lab_cov", code="lab_x", name="X")
        with self.assertRaises(ControlContractError):
            build_field_create_body(self.registry, 123456, schema_code="lab_cov", code="lab_x", name="X")
        with self.assertRaises(ControlContractError):
            build_field_create_body(self.registry, 1, schema_code="lab_cov", code="bad-code", name="X")

    def test_identity_override_rejected(self):
        with self.assertRaises(ControlContractError):
            build_field_create_body(self.registry, 1, schema_code="lab_cov", code="lab_x", name="X",
                                    extra={"schemaCode": "production"})

    def test_form_control_and_draft_roundtrip(self):
        text = build_form_control(self.registry, 1, key="lab_cov_text", name="实验文本")
        radio = build_form_control(self.registry, 5, key="lab_cov_radio", name="实验单选")
        self.assertEqual(radio["type"], 5)
        self.assertIn("optionsSet", radio["options"])
        self.assertEqual(radio["options"]["optionsSet"]["optionsType"], "custom")
        over = build_form_draft(self.registry, controls=[text, radio],
                                layout=[["lab_cov_text"], ["lab_cov_radio"]],
                                existing={"draftActionsJson": '[{"x":1}]', "draftHtmlJson": "[]"})
        attrs = json.loads(over["draftAttributesJson"])
        self.assertEqual(list(attrs), ["lab_cov_text", "lab_cov_radio"])
        self.assertEqual(json.loads(over["draftViewJson"]), [["lab_cov_text"], ["lab_cov_radio"]])
        self.assertEqual(over["draftActionsJson"], '[{"x":1}]')

    def test_draft_rejects_duplicate_or_layout_mismatch(self):
        text = build_form_control(self.registry, 1, key="lab_cov_text", name="A")
        with self.assertRaises(ControlContractError):
            build_form_draft(self.registry, controls=[text, text])
        with self.assertRaises(ControlContractError):
            build_form_draft(self.registry, controls=[text], layout=[["lab_cov_text"], ["lab_cov_text"]])
        with self.assertRaises(ControlContractError):
            build_form_draft(self.registry, controls=[text], layout=[["other"]])

    def test_all_data_item_controls_can_build_an_explicit_body(self):
        for t in self.registry.types():
            c = self.registry.get(t)
            if not c.requires_biz_property:
                continue
            b = build_field_create_body(self.registry, t, schema_code="lab_cov", code=f"lab_cov_{t}", name=f"实验{t}")
            self.assertEqual(b["propertyType"], c.property_type, t)
            self.assertIsInstance(json.loads(b["options"]), dict, t)

    def test_set_option_is_dotted_copy_only(self):
        opts = {"a": {"b": 1}, "c": 2}
        out = set_option(opts, "a.b", 9)
        self.assertEqual(out["a"]["b"], 9)
        self.assertEqual(opts["a"]["b"], 1)


if __name__ == "__main__":
    unittest.main()
