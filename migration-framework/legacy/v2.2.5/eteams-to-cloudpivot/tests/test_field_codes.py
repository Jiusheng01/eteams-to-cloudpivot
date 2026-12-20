import unittest
from test_migration import base_fixture, source_fixture, spec_fixture, make_plan, app_package
from field_codes import compact_code, normalize_fields, validate_property_codes
import json


class FieldCodeTests(unittest.TestCase):
    def test_actual_overflow_and_boundary(self):
        table = "f_7966237035758390656"
        col = "f_1476244886732687504"
        self.assertEqual(len(table + "-" + col), 43)
        with self.assertRaisesRegex(ValueError, "propertyCode"):
            validate_property_codes([{"code": table, "subSchema": {"properties": [{"code": col}]}}])
        self.assertLessEqual(len(compact_code(table) + "-" + compact_code(col) + "_key"), 40)
        self.assertNotEqual(compact_code(table), compact_code(col))
        self.assertEqual(compact_code(table), compact_code(table))
        self.assertEqual(compact_code("companyName"), "companyName")
        validate_property_codes([{"code": "a"*19, "subSchema": {"properties": [{"code": "b"*20}]}}])

    def test_spec_references_map_exactly(self):
        old = "f_1476244886732687504"
        other = "f_7966237035758390658"
        controls = {"x": {"dataKey": old, "type": "Text"}, "y": {"dataKey": other, "type": "DateRange"}}
        spec = {"titleField": old, "listFields": [other+"_end"], "formulas": {old: "{"+other+"}"},
                "selectionModes": {old: "single"}, "options": {old: [{"label": old}]}}
        codes = normalize_fields(controls, spec)
        self.assertEqual(spec["titleField"], codes[old])
        self.assertEqual(spec["listFields"], [codes[other+"_end"]])
        self.assertEqual(spec["formulas"], {codes[old]: "{"+codes[other]+"}"})
        self.assertEqual(spec["options"][codes[old]][0]["label"], old)
        self.assertEqual(spec["selectionModes"], {codes[old]: "single"})

    def test_zip_title_and_view_use_target_code(self):
        old = "f_1476244886732687504"
        base = base_fixture()
        form, nodes = source_fixture(dataKey=old)
        spec = dict(spec_fixture(), titleField=old, listFields=[old])
        plan = make_plan(base, form, nodes, spec)
        target = compact_code(old)
        self.assertIn(target, plan[0])
        package = app_package(base, form, spec, plan)
        dm = json.loads(next(v for k,v in package.items() if k.endswith("target.dm.json")))
        view = json.loads(next(v for k,v in package.items() if k.endswith("target.view.json")))
        self.assertEqual(json.loads(dm["bizSchema"][0]["summary"])[0]["code"], target)
        self.assertEqual(view["bizQuery"][0]["queryColumns"][-1]["propertyCode"], target)

    def test_collisions_fail_closed(self):
        old = "f_1476244886732687504"
        with self.assertRaisesRegex(ValueError, "目标字段编码冲突"):
            normalize_fields({"x":{"type":"Text","dataKey":old},
                              "y":{"type":"Text","dataKey":compact_code(old)}}, {})
