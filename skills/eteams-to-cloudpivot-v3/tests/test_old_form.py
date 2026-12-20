import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from old_form import inspect_old

def fixture():
    f={'componentKey':'Select','fieldId':'1000000000000000019','title':'选项','required':'false','isReadOnly':'false','templateId':'99','options':[]}
    subfield={'componentKey':'Text','fieldId':'1000000000000000021','title':'行文本','required':'true','maxlen':'200'}
    sub={'componentKey':'DataTable','subFormId':'1000000000000000020','defaultRows':'2','layoutDetail':[subfield],'thArray':['100']}
    root={'componentKey':'ColumnPanel','size':'1','layoutDetail':[f,sub]}
    def row(n,id_,parent,typ):
        return {'id':id_,'parentId':parent,'layoutId':1,'fieldId':int(n.get('fieldId') or n['subFormId']),'fieldType':typ,'layoutDetail':json.dumps(n)}
    return {'source':'eteams-old-form','formId':'123','layoutMultiId':'9',
            'preview':json.dumps({'formId':'123','formLayout':{'id':'1','multipleLayoutId':'9','name':'测试','layoutDetail':json.dumps(root)}}),
            'fields':json.dumps({'formId':'123','fieldLayoutList':[row(f,'11',1,'field'),row(sub,'12',1,'subform'),row(subfield,'13',12,'field')]}),
            'templates':{'99':{'definition':json.dumps({'templateId':'99','formDataTemplate':{'dropDownLevel':'1'}}),
            'details':json.dumps({'templateId':'99','templateDetailsList':[{'templateId':'99','order':'2','name':'后','valueKey':'1000000000000000029','defOption':False,'isDelete':False},{'templateId':'99','order':'1','name':'前','valueKey':'1000000000000000028','defOption':False,'isDelete':False}]})}}}

class TestOldForm(unittest.TestCase):
    def test_consistency_and_choices(self):
        r=inspect_old(fixture())
        self.assertEqual(r['validatedFieldRecords'],3)
        self.assertEqual([x['title'] for x in r['fields']],['选项','行文本'])
        self.assertFalse(r['fields'][0]['required'])
        self.assertEqual([x['value'] for x in r['fields'][0]['options']],['1000000000000000028','1000000000000000029'])
        self.assertEqual(r['layout']['children'][1]['defaultRows'],'2')
        self.assertIn('editable_detail_table_target_unverified',[x['kind'] for x in r['pending']])
    def test_missing_template(self):
        b=fixture();b['templates']={}
        self.assertIn('missing_or_invalid_template',[x['kind'] for x in inspect_old(b)['pending']])
    def test_mismatch(self):
        b=fixture();d=json.loads(b['fields']);d['fieldLayoutList'][0]['parentId']=99;b['fields']=json.dumps(d)
        self.assertEqual(inspect_old(b)['validatedFieldRecords'],2)
    def test_other_layout_records_not_migrated(self):
        b=fixture(); d=json.loads(b['fields'])
        foreign=dict(d['fieldLayoutList'][0],layoutId=888,id="old")
        extra=dict(foreign,fieldId=987)
        d['fieldLayoutList'] += [foreign,extra]; b['fields']=json.dumps(d)
        r=inspect_old(b)
        self.assertEqual(r['validatedFieldRecords'],3)
        self.assertEqual(r['fieldRecordCount'],3)
        self.assertEqual(r['allFieldRecordCount'],5)
        self.assertEqual(len(r['otherLayoutRecords']),2)
        self.assertNotIn('record_not_in_layout',[x['kind'] for x in r['pending']])
    def test_bad_ids(self):
        b=fixture();b['formId']='124'
        with self.assertRaises(ValueError):inspect_old(b)

if __name__=='__main__':unittest.main()
