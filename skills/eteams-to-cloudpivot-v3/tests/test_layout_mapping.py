import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from layout import layout_tree
from migration_rules import target_signature
from pack_chain import native_controls, encode

def node(key, typ, parent='ROOT', nodes=(), links=None, top=0, **extra):
    return {'type':typ,'title':key,'dataKey':key,'flow':{'nodeId':key,'parent':parent,
             'nodes':list(nodes),'linkedNodes':links or {}},'layout':{'offsetTop':top},**extra}

class LayoutMappingTests(unittest.TestCase):
    def test_group_and_empty_column_and_direct_rows(self):
        controls = {x['flow']['nodeId']: x for x in [
            node('g','Collapse',links={'0':'gslot'}),
            node('gslot','InternalContainer','g',nodes=['three']),
            node('three','ColumnThree','gslot',links={'2':'c3','0':'c1','1':'c2'}),
            node('c1','InternalContainer','three',nodes=['x','y']),
            node('c2','InternalContainer','three'),
            node('c3','InternalContainer','three',nodes=['z']),
            node('x','Text','c1'), node('y','Text','c1',top=40),node('z','Text','c3'),
            node('a','Text',top=100,columnRatio=6),node('b','Text',top=100,columnRatio=6),
            node('c','Text',top=100,singleRow=True),
        ]}
        result=layout_tree(controls)
        self.assertEqual(result['counts']['Collapse'],1)
        root=result['rootRows']
        three=root[0]['items'][0]['rows'][0]['items'][0]['rows'][0]['items'][0]
        self.assertEqual(three['columnCount'],3)
        self.assertEqual([x['node'] for x in three['slots']],['c1','c2','c3'])
        self.assertEqual(three['slots'][1]['rows'],[])
        self.assertEqual([r['columnCount'] for r in root],[1,2,1])
        self.assertEqual(root[1]['confidence'],'same_offset_candidate')

    def test_unknown_and_conflicting_hierarchy(self):
        with self.assertRaises(ValueError):
            layout_tree({'a':node('a','Container',nodes=['missing'])})
        with self.assertRaises(ValueError):
            layout_tree({'a':node('a','Text','missing')})

    def test_exact_mapping_modes_and_native_types(self):
        self.assertEqual(target_signature({'type':'Phone'}),(24,'SHORT_TEXT'))
        self.assertEqual(target_signature({'type':'Image'}),(10,'ATTACHMENT'))
        self.assertEqual(target_signature({'type':'Sign'}),(15,'ATTACHMENT'))
        self.assertEqual(target_signature({'type':'Employee','isSingle':False}),(51,'STAFF_MULTI_SELECTOR'))
        self.assertIsNone(target_signature({'type':'Department'}))
        props=[{'code':k,'propertyType':'ATTACHMENT','propertyTypeName':'附件'} for k in ('image','file','sign')]
        widgets={k:{'type':t,'options':{}} for k,t in [('image',10),('file',9),('sign',15)]}
        sample={'sample.dm.json':encode({'bizSchema':[{'code':'a','properties':props}]}).encode(),
                'sample.form.json':encode({'bizSheets':[{'schemaCode':'a','draftAttributesJson':encode(widgets)}]}).encode()}
        protos=native_controls([sample])
        self.assertEqual(protos['附件'][0]['type'],9)
        self.assertEqual(protos[(10,'ATTACHMENT')][0]['type'],10)
        self.assertEqual(protos[(15,'ATTACHMENT')][0]['type'],15)

if __name__ == '__main__':
    unittest.main()
