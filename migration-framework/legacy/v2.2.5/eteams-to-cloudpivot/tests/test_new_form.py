import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from new_form import read_new

def wrap(x):return json.dumps({'code':200,'status':True,'data':x,'fail':False})
def fixture():
    c={'id':'1000000000000000009','type':'Select','config':{'type':'Select','templateId':'99'}}
    return {'source':'eteams-new-form','module':'workflow','formId':'1','activeLayoutId':'2','layoutMultiId':'3','componentCount':1,
        'layout':wrap({'form':{'id':'1','module':'workflow'},'formLayoutMultiple':{'id':'3','isDefault':True},'formLayout':{'id':'2','multipleLayoutId':'3','pageLayouts':[{'pageId':'2','module':'WORKFLOW','comps':[c]}]}}),
        'baseInfo':wrap({'newDesigner':True,'defaultLayoutId':'3','defaultLayout':True}),
        'templates':{'99':json.dumps({'formDataTemplate':{'id':'99','name':'测试','dropDownLevel':'1','detailsList':[{'templateId':'99','name':'后','valueKey':'1000000000000000011','order':'2','defOption':False},{'templateId':'99','name':'前','valueKey':'1000000000000000010','order':'1','defOption':True},{'templateId':'99','name':'归档','valueKey':'old','order':'0','archive':True}]}})},
        'dictionaries':{},'issues':[]}
class TestNewForm(unittest.TestCase):
    def test_valid(self):
        _,pages,m=read_new(fixture());self.assertEqual(len(pages[0][1]),1)
        self.assertEqual([x['label'] for x in m['sourceTemplates']['99']['options']],['前','后'])
        self.assertEqual(m['pending'],[])
    def test_missing_template(self):
        x=fixture();x['templates']={};self.assertEqual(read_new(x)[2]['pending'][0]['kind'],'missing_or_invalid_template')
    def test_wrong_layout(self):
        x=fixture();x['activeLayoutId']='4'
        with self.assertRaises(ValueError):read_new(x)
    def test_business_default(self):
        x=fixture();x['module']='biaoge';x['baseInfo']=None
        d=json.loads(x['layout'])['data'];d['form']['module']='biaoge'
        d['formLayoutMultiple']['terminalType']='PC'
        d['formLayout']['pageLayouts'][0].update(module='FORMDATAREPORT',terminalType='PC')
        x['layout']=wrap(d)
        self.assertEqual(read_new(x)[2]['module'],'biaoge')
        d['formLayout']['pageLayouts'][0]['module']='WORKFLOW';x['layout']=wrap(d)
        with self.assertRaises(ValueError):read_new(x)
    def test_wrong_count(self):
        x=fixture();x['componentCount']=2
        with self.assertRaises(ValueError):read_new(x)
if __name__=='__main__':unittest.main()
