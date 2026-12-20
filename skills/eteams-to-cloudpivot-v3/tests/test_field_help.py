"""Keep legacy per-field help in the native Tips property, not the placeholder."""
import json
import unittest
from test_migration import source_fixture, base_fixture, make_plan, spec_fixture
from pack_chain import encode
class FieldHelpTests(unittest.TestCase):
    def test_help_copied_as_plain_text(self):
        b=base_fixture()
        sheet=json.loads(b['meta/form/base.form.json'])
        attrs=json.loads(sheet['bizSheets'][0]['draftAttributesJson'])
        attrs['sample']['options']['tips']='sample help'
        sheet['bizSheets'][0]['draftAttributesJson']=encode(attrs)
        b['meta/form/base.form.json']=encode(sheet).encode()
        f,nodes=source_fixture(describe='请详细说明 <事项>',placeholder='请输入')
        attrs,_,_,_,audit=make_plan(b,f,nodes,spec_fixture())
        self.assertEqual(attrs['text_a']['options']['tips'],'请详细说明 &lt;事项&gt;')
        self.assertEqual(attrs['text_a']['options']['placeholder'],'请输入')
        self.assertIn('field_help_runtime_unverified',[x['kind'] for x in audit])
        f,nodes=source_fixture()
        attrs,_,_,_,_=make_plan(b,f,nodes,spec_fixture())
        self.assertEqual(attrs['text_a']['options']['tips'],'')
    def test_no_native_tips_reports_loss(self):
        f,nodes=source_fixture(describe='说明')
        *_,audit=make_plan(base_fixture(),f,nodes,spec_fixture())
        self.assertIn('field_help_unmapped',[x['kind'] for x in audit])
if __name__=='__main__':unittest.main()
