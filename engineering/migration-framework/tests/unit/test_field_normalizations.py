import copy
import json
import unittest
from pathlib import Path

from eteams_to_cloudpivot.builders.field_normalizations import (
    apply_field_normalizations,
    apply_subtable_normalizations,
)

ROOT = Path(__file__).resolve().parents[2]


class FieldNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.widgets = {
            "m_demo_01": {"key": "m_demo_01", "type": 2, "options": {"name": "A", "maxLength": 2000}},
            "m_demo_02": {"key": "m_demo_02", "type": 1, "options": {"name": "B", "maxLength": 200}},
            "m_demo_03": {"key": "m_demo_03", "type": 24, "options": {"name": "Phone", "regexp": "invented", "regexpText": "x"}},
            "m_demo_04": {"key": "m_demo_04", "type": 24, "options": {"name": "Phone2", "regexp": "^1[0-9]{10}$", "regexpText": "ok"}},
            "m_demo_s1": {"key": "m_demo_s1", "type": 201, "options": {"rows": 2, "showTotal": True, "importable": True},
                          "columns": [{"key": "c1", "width": 180, "options": {"width": 150}},
                                      {"key": "c2", "width": 180, "options": {"width": 150}}]},
        }
        self.fields = [
            {"fieldId": "1", "name": "A", "controlType": "TextArea", "rawConfig": {"maxlen": "200"}, "describe": ""},
            {"fieldId": "2", "name": "B", "controlType": "Text", "rawConfig": {"maxlen": 200}, "describe": "说明文字"},
            {"fieldId": "3", "name": "Phone", "controlType": "Mobile", "rawConfig": {}, "validation": {}},
            {"fieldId": "4", "name": "Phone2", "controlType": "Mobile", "rawConfig": {"regular": "^1[0-9]{10}$"}, "validation": {}},
        ]
        self.fmap = {"1": "m_demo_01", "2": "m_demo_02", "3": "m_demo_03", "4": "m_demo_04"}
        self.subtables = [{"subTableId": "s1", "rawConfig": {"defaultRows": "3", "totalLine": [], "isImport": "false",
                                                             "thArray": ["235", "351"], "maxRows": "5", "showSreial": "true"}}]

    def test_textarea_raw_lowercase_maxlen_fixes_2000_mismatch(self):
        before = copy.deepcopy(self.widgets)
        r = apply_field_normalizations(self.widgets, self.fields, self.fmap)
        self.assertEqual(r["widgets"]["m_demo_01"]["options"]["maxLength"], 200)
        self.assertEqual(self.widgets, before)  # function must not mutate caller input
        self.assertTrue(any(c["rule"] == "text_maxLength_from_raw_maxlen" and c["new"] == 200 for c in r["changes"]))

    def test_describe_maps_to_tips_only_when_nonempty(self):
        r = apply_field_normalizations(self.widgets, self.fields, self.fmap)
        self.assertEqual(r["widgets"]["m_demo_02"]["options"]["tips"], "说明文字")
        self.assertNotIn("tips", r["widgets"]["m_demo_01"]["options"])

    def test_mobile_invented_regexp_removed_but_source_regex_kept(self):
        r = apply_field_normalizations(self.widgets, self.fields, self.fmap)
        self.assertEqual(r["widgets"]["m_demo_03"]["options"]["regexp"], "")
        self.assertEqual(r["widgets"]["m_demo_03"]["options"]["regexpText"], "")
        self.assertEqual(r["widgets"]["m_demo_04"]["options"]["regexp"], "^1[0-9]{10}$")
        self.assertEqual(sum(1 for c in r["changes"] if c["rule"] == "remove_invented_mobile_regexp"), 1)

    def test_subtable_rows_showtotal_importable_and_widths(self):
        before = copy.deepcopy(self.widgets)
        r = apply_subtable_normalizations(self.widgets, self.subtables, {"s1": "m_demo_s1"})
        w = r["widgets"]["m_demo_s1"]; o = w["options"]
        self.assertEqual(o["rows"], 3); self.assertFalse(o["showTotal"]); self.assertFalse(o["importable"])
        self.assertEqual([c["width"] for c in w["columns"]], [235, 351])
        self.assertEqual([c["options"]["width"] for c in w["columns"]], [235, 351])
        self.assertEqual(self.widgets, before)
        self.assertTrue(any(i["sourceKey"] == "maxRows" and i["code"] == "subtable_source_property_no_target_carrier" for i in r["issues"]))

    def test_source_without_totalLine_or_isImport_not_touched(self):
        st = [{"subTableId": "s1", "rawConfig": {"defaultRows": "2"}}]
        r = apply_subtable_normalizations(self.widgets, st, {"s1": "m_demo_s1"})
        self.assertTrue(r["widgets"]["m_demo_s1"]["options"]["showTotal"])
        self.assertTrue(r["widgets"]["m_demo_s1"]["options"]["importable"])
        self.assertEqual(r["changes"], [])

    def test_unknown_binding_is_recorded_not_silently_dropped(self):
        r = apply_field_normalizations(self.widgets, self.fields + [{"fieldId": "99", "name": "X", "controlType": "Text"}], self.fmap)
        self.assertTrue(any(i["code"] == "field_not_mapped" for i in r["issues"]))
        r2 = apply_subtable_normalizations(self.widgets, self.subtables, {"other": "x"})
        self.assertTrue(any(i["code"] == "subtable_target_missing" for i in r2["issues"]))

    @unittest.skipUnless((ROOT / "closure" / "SOURCE_APPLICATION_SNAPSHOT.json").exists(), "real round3 snapshot not present")
    def test_real_round3_snapshot_has_eight_textarea_mismatches_and_three_tips(self):
        snap = json.loads((ROOT / "closure" / "SOURCE_APPLICATION_SNAPSHOT.json").read_text(encoding="utf-8"))
        base = json.loads((ROOT / "closure" / "runs" / "RUN-20261220-HR-R3-BASELINE" / "readback_snapshot.json").read_text(encoding="utf-8"))
        tir = json.loads((ROOT / "closure" / "TARGET_APPLICATION_IR.json").read_text(encoding="utf-8"))
        fmap = {k: v["targetResourceCode"] for k, v in tir["mapping"].items()}
        total_changes = 0
        for sf in snap["forms"]:
            mc = next(m["modelCode"] for m in tir["models"] if m["sourceFormId"] == sf["sourceFormId"])
            attrs = json.loads(base["forms"][mc]["get"]["draftAttributesJson"])
            r = apply_field_normalizations(attrs, sf["fields"], fmap)
            total_changes += len(r["changes"])
            self.assertEqual(len(r["widgets"]), len(attrs))
        # 8 TextArea maxLength changes + 3 describe->tips changes + 1 invented Mobile regexp
        self.assertEqual(total_changes, 12)


if __name__ == "__main__":
    unittest.main()
