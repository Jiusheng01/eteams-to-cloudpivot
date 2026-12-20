"""Regression for old API → native-shaped candidate ZIP (synthetic base only)."""
import json
import subprocess
import tempfile
import unittest
import sys
from pathlib import Path
from test_old_form import fixture
from test_migration import base_fixture, widget, write_zip, spec_fixture, SCRIPTS
from pack_chain import read_wef, plan_model, native_controls, read_package, encode

class OldApiPackTests(unittest.TestCase):
    def test_old_api_zip_and_strict_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            source=root/'old.json'; source.write_text(json.dumps(fixture()))
            base=base_fixture(); bp=root/'base.zip'; write_zip(bp,base,'root/')
            samples=base_fixture()
            dm=json.loads(samples['meta/dm/base.dm.json'])
            schema=dm['bizSchema'][0]; prototype=schema['properties'][1]
            table=dict(prototype,code='detail',propertyType='CHILD_TABLE',propertyTypeName='子表',
                       subSchema={'code':'detail','parentCode':'base','subSchema':True,'properties':[
                           {'id':'sys','code':'name','name':'名称','defaultProperty':True,'schemaCode':'detail'}]})
            choice=dict(prototype,code='choice',propertyType='RADIO',propertyTypeName='单选框')
            schema['properties'] += [table,choice]
            samples['meta/dm/base.dm.json']=encode(dm).encode()
            form=json.loads(samples['meta/form/base.form.json'])
            attrs=json.loads(form['bizSheets'][0]['draftAttributesJson'])
            attrs.update(detail=dict(widget('detail',201,rows='2',editable=True),columns=[]),
                         choice=widget('choice',5,optionsSet={'optionsType':'custom'}))
            form['bizSheets'][0]['draftAttributesJson']=encode(attrs)
            samples['meta/form/base.form.json']=encode(form).encode()
            np=root/'native.zip';write_zip(np,samples,'root/')
            plan=root/'plan.json';plan.write_text(encode({'forms':[dict(spec_fixture(),path='old.json')]}))
            args=[sys.executable,str(SCRIPTS/'pack_chain.py'),str(plan),'--base',str(bp),'--native',str(np)]
            strict=subprocess.run(args+['--out',str(root/'strict'),'--mode','strict'],capture_output=True,text=True)
            self.assertNotEqual(strict.returncode,0)
            self.assertFalse(list((root/'strict').glob('*.zip')))
            result=subprocess.run(args+['--out',str(root/'draft'),'--mode','draft'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            report=json.loads((root/'draft/migration-report.json').read_text())
            self.assertEqual(report['forms'][0]['sourceFormat'],'eteams-old-form')
            self.assertEqual(report['outputs'][0]['readback'],'passed')
            archive=read_package(Path(report['outputs'][0]['path']))
            dm=json.loads(archive['meta/dm/target.dm.json'])
            p={x['code']:x for x in dm['bizSchema'][0]['properties']}
            mapping=report['forms'][0]['fieldCodeMapping']
            key=mapping['f_1000000000000000020']; col=mapping['f_1000000000000000021']
            self.assertLessEqual(len(key+'-'+col),40)
            self.assertNotEqual(key,'f_1000000000000000020')
            self.assertEqual([x['code'] for x in p[key]['subSchema']['properties']],['name',col])
            sheet=json.loads(archive['meta/form/target.form.json'])['bizSheets'][0]
            attrs=json.loads(sheet['draftAttributesJson'])
            w=attrs[key]
            self.assertTrue(w['options']['editable'])
            self.assertEqual(w['options']['rows'],'2')
            self.assertEqual(w['columns'][0]['key'],col)
            self.assertEqual(w['columns'][0]['options']['requiredFormula'],'true')
            self.assertEqual(w['columns'][0]['parentKey'],key)
            self.assertEqual(attrs[mapping['f_1000000000000000019']]['options']['optionsSet']['custom'][0]['code'],'1000000000000000028')
    def test_multi_column_nodes_not_lost(self):
        from layout import layout_tree
        f=lambda node,parent,typ,children: {'type':typ,'flow':{'nodeId':node,'parent':parent,'nodes':children,'linkedNodes':{}}}
        result=layout_tree({'a':f('a','ROOT','MultiColumn',['b','c']),
                            'b':f('b','a','InternalContainer',[]),'c':f('c','a','InternalContainer',[])})
        self.assertEqual(len(result['rootRows'][0]['items'][0]['slots']),2)

if __name__=='__main__':unittest.main()
