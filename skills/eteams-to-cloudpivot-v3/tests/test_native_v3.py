import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from test_old_form import fixture
from old_api_pack import read_old
from pack_chain import plan_model, native_controls, read_package
from bridge import apply_layout, evidence


class NativeRegression(unittest.TestCase):
    def test_native_controls_currency_and_display(self):
        bundle = fixture()
        preview = json.loads(bundle["preview"])
        root = json.loads(preview["formLayout"]["layoutDetail"])
        table = root["layoutDetail"][1]
        table["layoutDetail"][0].update(componentKey="Money", typeShort="RMB")
        nodes = [{"componentKey": t, "title": t, "fieldId": str(i)} for i, t in enumerate(
            ["Department", "Mobile", "SignatureComponent", "Money", "Paragraph"], 101)]
        nodes[3]["typeShort"] = "CNY"
        nodes[4].update(content="<p>甲</p><p>乙</p>")
        root["layoutDetail"] = nodes + [table]
        preview["formLayout"]["layoutDetail"] = json.dumps(root)
        bundle["preview"] = preview
        form, controls = read_old(bundle)
        form["_evidence"] = evidence(bundle)
        protos = native_controls([read_package(p) for p in (ROOT/"assets/cloudpivot_8.6.51").glob("*.zip")])
        spec = {"code":"example"}
        title = {"type":203,"key":"header","options":{}}
        group = {"type":200,"key":"group","options":{}}
        plan = plan_model(form, controls, spec, {}, protos, group, title)
        apply_layout(form, spec, plan)
        self.assertEqual(form["_layoutAudit"]["engine"], "v3", form["_layoutAudit"].get("reason"))
        attrs = plan[0]
        self.assertEqual([attrs[f"f_{i}"]["type"] for i in range(101,105)], [60,24,15,4])
        self.assertFalse(attrs["f_102"]["options"].get("regexp"))
        self.assertIn("department_mode_unverified", [p["kind"] for p in plan[4]])
        detail = next(v for v in attrs.values() if v["type"] == 201)
        self.assertFalse(detail["options"]["labelVisible"])
        for v in [attrs["f_104"], detail["columns"][0]]:
            self.assertIn("人民币",v["options"]["name"])
            self.assertEqual(v["options"]["format1"],"none")
        content = next(v["options"]["name"] for v in attrs.values() if v["type"] == 202)
        self.assertNotIn("<",content)
        self.assertTrue(all(c in content for c in "甲乙"))
        del protos[(15,"ATTACHMENT")]
        with self.assertRaisesRegex(ValueError, "禁止替换"):
            plan_model(*read_old(bundle), {"code":"example"}, {}, protos, group, title)

    def test_child_model_namespace(self):
        from field_codes import normalize_fields
        def key(app):
            data = {"node":{"type":"OldEditableDetail","dataKey":"f_123"}}
            return normalize_fields(data,{"code":app})["f_123"]
        self.assertEqual(key("lab1"),key("lab1"))
        self.assertNotEqual(key("lab1"),key("lab2"))
        self.assertLessEqual(len(key("lab1")),15)

    def test_legacy_picker_checkbox(self):
        bundle=fixture()
        preview=json.loads(bundle["preview"])
        root=json.loads(preview["formLayout"]["layoutDetail"])
        nodes=[dict(componentKey=t,fieldId=str(i),title=t,isUnique=v)
               for i,(t,v) in enumerate([("Department","false"),("Employee","true"),("Mobile","true")],1)]
        root["layoutDetail"]=nodes
        preview["formLayout"]["layoutDetail"]=json.dumps(root)
        bundle["preview"]=preview
        _, controls=read_old(bundle)
        from migration_rules import target_signature
        cells=[x for x in controls.values() if x.get("dataKey")]
        self.assertEqual([target_signature(x)[0] for x in cells],[61,50,24])
        self.assertTrue(cells[2]["isUnique"])
        self.assertNotIn("isUnique", cells[1])
        nodes[0]["isSingle"]=True
        preview["formLayout"]["layoutDetail"]=json.dumps(root)
        with self.assertRaisesRegex(ValueError,"模式冲突"):
            read_old(bundle)
