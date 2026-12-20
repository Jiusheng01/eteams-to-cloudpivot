import json
import unittest
from test_migration import base_fixture, widget
from test_old_form import fixture
from pack_chain import native_controls, plan_model, encode
from old_api_pack import read_old
from validate_migration import check_readback
from preflight import base_checks

class DropdownTests(unittest.TestCase):
    def test_dropdown_key_main_and_child(self):
        base=base_fixture()
        dm=json.loads(base['meta/dm/base.dm.json'])
        properties=dm['bizSchema'][0]['properties']
        text=properties[1]
        properties.extend([dict(text,code='choice',propertyType='DROPDOWN_BOX',propertyTypeName='下拉单选框',optionProperty=True),
             dict(text,code='choice_key',optionsKeyProperty=True,options='{"isOptionsKeyProperty":true}'),
             dict(text,code='detail',propertyType='CHILD_TABLE',propertyTypeName='子表',subSchema={'code':'detail','parentCode':'base','subSchema':True,'properties':[]})])
        base['meta/dm/base.dm.json']=encode(dm).encode()
        screen=json.loads(base['meta/form/base.form.json'])
        a=json.loads(screen['bizSheets'][0]['draftAttributesJson'])
        opts={'dictionary':{},'businessModel':{},'optionsType':'custom','custom':[]}
        a['choice']=widget('choice',7,optionsSet=opts,options=opts)
        a['detail']=dict(widget('detail',201,rows='2',editable=True),columns=[])
        screen['bizSheets'][0]['draftAttributesJson']=encode(a)
        base['meta/form/base.form.json']=encode(screen).encode()
        f,controls=read_old(fixture())
        sub=next(c for c in controls.values() if c['type']=='OldEditableDetail')
        choice=next(c for c in controls.values() if c['type']=='Select')
        sub['columns'].append(dict(choice,dataKey='detail_choice'))
        plan=plan_model(f,controls,{'code':'target'}, {},native_controls([base]),widget('group',200),widget('title',203))
        attrs,_,props,_,_=plan
        choice_code=f['_fieldCodeMapping'][choice['dataKey']]
        self.assertIsInstance(attrs[choice_code]['options']['options'],dict)
        self.assertEqual(attrs[choice_code]['options']['options']['custom'][0]['code'],'1000000000000000028')
        self.assertTrue(next(p for p in props if p['code']==choice_code+'_key')['optionsKeyProperty'])
        child=next(p for p in props if p['propertyType']=='CHILD_TABLE')['subSchema']
        self.assertTrue(next(p for p in child['properties'] if p['code']=='detail_choice_key')['optionsKeyProperty'])
    def test_native_radio_option_key_equivalent(self):
        base=base_fixture()
        dm=json.loads(base['meta/dm/base.dm.json'])
        props=dm['bizSchema'][0]['properties']; text=props[1]
        props.extend([dict(text,code='radio',propertyType='RADIO',propertyTypeName='单选框',optionProperty=True),
                      dict(text,code='dropdown',propertyType='DROPDOWN_BOX',propertyTypeName='下拉单选框',optionProperty=True),
                      dict(text,code='dropdown_key',propertyType='SHORT_TEXT',optionProperty=False,optionsKeyProperty=True,options='{"isOptionsKeyProperty":true}')])
        base['meta/dm/base.dm.json']=encode(dm).encode()
        f=json.loads(base['meta/form/base.form.json']); a=json.loads(f['bizSheets'][0]['draftAttributesJson'])
        a.update(radio=widget('radio',5),dropdown=widget('dropdown',7))
        f['bizSheets'][0]['draftAttributesJson']=encode(a)
        base['meta/form/base.form.json']=encode(f).encode()
        n=native_controls([base])
        self.assertEqual(n[("option_key",5,"RADIO")]["propertyType"],"SHORT_TEXT")
        self.assertEqual(n[(5,"RADIO")][0]["type"],5)
    def test_changed_draft_not_accepted(self):
        base=base_fixture()
        f=json.loads(base['meta/form/base.form.json'])
        f['bizSheets'][0]['existDraft']=True
        base['meta/form/base.form.json']=encode(f).encode()
        self.assertTrue(any(i['kind']=='base_form_not_clean_published' for i in base_checks(base)))

if __name__=='__main__':unittest.main()
