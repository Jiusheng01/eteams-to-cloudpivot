import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_migration import base_fixture, source_fixture, write_zip, spec_fixture, widget
from test_new_form import fixture, wrap
from pack_chain import read_wef, plan_model, native_controls, encode, read_package

class ApiPackTests(unittest.TestCase):
    def bundle(self, choice=False):
        d=fixture(); payload=json.loads(d["layout"])["data"]
        form,nodes=source_fixture()
        c=next(iter(nodes.values()))
        if choice:
            c.update(type="Select",templateId="99",hasTemplate=True,options=[])
        payload["formLayout"]["name"]=form["name"]
        page=payload["formLayout"]["pageLayouts"][0]
        page.update(terminalType="PC",comps=[{"id":"x","type":c["type"],"config":c}])
        d["layout"]=wrap(payload)
        return d
    def test_direct_json_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/"source.json";src.write_text(encode(self.bundle()))
            base=root/"base.zip";write_zip(base,base_fixture(),"root/")
            spec=spec_fixture();spec["path"]="source.json"
            plan=root/"plan.json";plan.write_text(encode({"forms":[spec]}))
            out=root/"strict"
            script=Path(__file__).resolve().parents[1]/"scripts"/"pack_chain.py"
            result=subprocess.run([sys.executable,str(script),str(plan),"--base",str(base),"--out",str(out)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertTrue((out/"Target.zip").is_file())
            pkg=read_package(out/"Target.zip");s=json.loads(pkg["meta/form/target.form.json"])["bizSheets"][0]
            self.assertEqual(json.loads(s["publishedAttributesJson"])["text_a"]["type"],1)
            report=json.loads((out/"migration-report.json").read_text())
            self.assertEqual(report["forms"][0]["sourceFormat"],"eteams-new-form")
    def test_template_options_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"source.json"; path.write_text(encode(self.bundle(True)))
            form,nodes=read_wef(path)
            prop={"id":"a"*32,"code":"sample","name":"sample","schemaCode":"base",
                  "defaultProperty":False,"propertyType":"DROPDOWN_BOX","propertyTypeName":"下拉单选框","options":"{}"}
            w=widget("sample",7, optionsSet={"optionsType":"custom","custom":[]},options="")
            from migration_rules import target_signature
            sig=target_signature(next(iter(nodes.values())))
            protos={sig:(w,prop),"下拉单选框":(w,prop)}
            spec=spec_fixture()
            attrs,_,_,_,issues=plan_model(form,nodes,spec,{},protos,widget("group",200),widget("title",203))
            self.assertEqual([c["code"] for c in attrs["text_a"]["options"]["optionsSet"]["custom"]],["1000000000000000010","1000000000000000011"])
            d=self.bundle(True);d["templates"]={};path.write_text(encode(d))
            form,nodes=read_wef(path);*_,issues=plan_model(form,nodes,spec,{},protos,widget("group",200),widget("title",203))
            self.assertTrue(any(i["kind"]=="api_source_pending" for i in issues))

if __name__=="__main__":unittest.main()
