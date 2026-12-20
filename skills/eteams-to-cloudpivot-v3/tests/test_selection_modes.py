"""Native relation control family and explicit observed selection corrections."""
import unittest
import json
from test_migration import source_fixture, widget
from pack_chain import plan_model

def proto(typ, property_type, **options):
    return widget("p",typ,**options), {"id":"a"*32,"code":"p","schemaCode":"sample","name":"p","propertyType":property_type,
        "propertyTypeName":"p","propertyLength":0,"options":json.dumps(options),"defaultProperty":False}

class SelectionTests(unittest.TestCase):
    def plan(self, typ, options, override=None, protos=None):
        f,c=source_fixture(type=typ,isSingle=True,**options)
        spec={"code":"target"}
        if override:spec["selectionModes"]={"text_a":override}
        return plan_model(f,c,spec,{},protos or {},widget("group",200),widget("title",203))
    def test_staff_override(self):
        p=self.plan("Employee",{},"multi",{(51,"STAFF_MULTI_SELECTOR"):proto(51,"STAFF_MULTI_SELECTOR",multi="true",defaultValue=[])})
        self.assertEqual(p[0]["text_a"]["type"],51)
        self.assertEqual(p[0]["text_a"]["options"]["defaultValue"],[])
        self.assertEqual(p[2][0]["propertyType"],"STAFF_MULTI_SELECTOR")
    def test_relation_unbound(self):
        p=self.plan("FormData",{"sformId":"unmapped","formName":"other"},"multi",{"关联多选":proto(81,"MULT_WORK_SHEET",schemaCode="other",queryCode="other",displayField="name",conditions="")})
        self.assertEqual(p[0]["text_a"]["type"],81)
        self.assertEqual(p[2][0]["propertyType"],"MULT_WORK_SHEET")
        self.assertEqual(p[0]["text_a"]["options"]["schemaCode"],"")
        self.assertIsNone(p[2][0].get("relativeCode"))
        self.assertIn("relation_binding_required",[x["kind"] for x in p[4]])
    def test_customer_uses_unbound_relation(self):
        widget_, p_ = proto(80,"WORK_SHEET",schemaCode="sample",queryCode="sample",displayField="name")
        widget_["code"]="old"
        p=self.plan("Customer",{"dataCount":1},protos={"关联单选":(widget_,p_)})
        self.assertEqual(p[0]["text_a"]["type"],80)
        self.assertEqual(p[0]["text_a"]["code"],"text_a")
        self.assertEqual(p[0]["text_a"]["options"]["schemaCode"],"")
        self.assertIn("customer_model_binding_required",[x["kind"] for x in p[4]])
    def test_missing_relation_prototype_not_downgraded(self):
        with self.assertRaises(ValueError):
            self.plan("FormData",{"sformId":"missing"},"multi",{"关联单选":proto(80,"WORK_SHEET")})

if __name__=="__main__":unittest.main()
