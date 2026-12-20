import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from cloudpivot_form import BY_TYPE, default_options, inspect_cloudpivot, schema_info, js_truthy

class CloudPivotFormTest(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(len(BY_TYPE),51)
        self.assertEqual(sum(x['info']['formControllerType']==k for k,x in BY_TYPE.items()),51)
        self.assertEqual(default_options(1)['maxLength'],200)
        self.assertEqual(default_options(2)['maxLength'],2000)
        self.assertEqual(default_options(19)['multi'],True)
        self.assertEqual(default_options(7)['optionsSet']['custom'][1]['code'],'option2')
        self.assertEqual(default_options(80)['mainTableCode'],'')
        self.assertFalse(schema_info(250)['nativeSampleObserved'])
        self.assertTrue(schema_info(203)['nativeSampleObserved'])
        self.assertTrue(js_truthy({}))
        self.assertTrue(js_truthy([]))
        self.assertFalse(js_truthy(0))
    def test_default_isolation(self):
        a=default_options(7);a['optionsSet']['custom'][0]['value']='changed'
        self.assertEqual(default_options(7)['optionsSet']['custom'][0]['value'],'选项一')
    def fixture(self,version):
        attrs={'f':{'type':1,'options':dict(default_options(1),span=24)}}
        sheet={'code':'demo','schemaCode':'demo','draftViewJson':json.dumps([['f']]),'draftAttributesJson':json.dumps(attrs)}
        fields=[{'code':'f','schemaCode':'demo','type':0,'isSystem':False}] if version==2 else [{'code':'f','schemaCode':'demo','propertyType':0,'defaultProperty':False}]
        if version==1:
            sheet=json.dumps({'errcode':0,'data':sheet});fields=json.dumps({'errcode':0,'data':fields})
        return dict(source='cloudpivot-form-config',exportSchemaVersion=version,schemaCode='demo',sheetCode='demo',sheet=sheet,fields=fields)
    def test_v2_v3(self):
        for version in (1,2):
            doc=self.fixture(version);r=inspect_cloudpivot(doc)
            self.assertEqual(r['fieldCount'],1)
            self.assertEqual(r['phases']['draft']['boundWidgetCount'],1)
            self.assertFalse(r['phases']['draft']['boundTypeMismatches'])
            self.assertEqual(r['phases']['draft']['defaultPropertyKeysPresent'],36)
    def test_mismatches(self):
        d=self.fixture(2);d['fields'][0]['type']=99
        r=inspect_cloudpivot(d)
        self.assertEqual(len(r['phases']['draft']['boundTypeMismatches']),1)
        d['sheetCode']='wrong'
        with self.assertRaises(ValueError): inspect_cloudpivot(d)
    def test_duplicate(self):
        d=self.fixture(2);d['fields']*=2
        with self.assertRaises(ValueError): inspect_cloudpivot(d)

if __name__=='__main__': unittest.main()
