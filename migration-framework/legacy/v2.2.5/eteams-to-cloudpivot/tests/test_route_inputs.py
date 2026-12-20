import json
import tempfile
import unittest
from pathlib import Path
from test_migration import base_fixture, source_fixture, write_zip
from route_inputs import route

class RoutingTests(unittest.TestCase):
    def test_content_detection(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            wef=p/'wrong-extension.json'
            form,_=source_fixture()
            wef.write_text(json.dumps({'formLayoutVersion':form}))
            cp=p/'other.wef';cp.write_text(json.dumps({'source':'cloudpivot-form-config','exportSchemaVersion':2}))
            self.assertEqual(route([wef,cp])['recommendedAction'],'compare_source_and_target')
    def test_base_detection(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root);good=p/'template.any'; bad=p/'draft.zip';src=p/'source.wef'
            write_zip(good,base_fixture(),prefix='root/')
            base=base_fixture();f=json.loads(base['meta/form/base.form.json']);f['bizSheets'][0]['existDraft']=True
            base['meta/form/base.form.json']=json.dumps(f).encode()
            write_zip(bad,base,prefix='root/')
            form,_=source_fixture();src.write_text(json.dumps({'formLayoutVersion':form}))
            report=route([src,good,bad])
            self.assertEqual(report['selectedBase'],str(good))
            self.assertEqual(report['recommendedAction'],'plan_wef_migration')
            self.assertTrue(report['requiresExplicitDraftApproval'])
            self.assertFalse(report['runtimeImportVerified'])
            self.assertEqual(route([src,bad])['recommendedAction'],'inspect_wef_find_clean_base')
    def test_api_routes_by_version(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root);src=p/'source.json';base=p/'base.zip'
            src.write_text('{"source":"eteams-new-form"}');write_zip(base,base_fixture(),prefix='root/')
            self.assertEqual(route([src,base])['recommendedAction'],'plan_new_api_migration')
            src.write_text('{"source":"eteams-old-form"}')
            self.assertEqual(route([src,base])['recommendedAction'],'plan_old_api_migration')
    def test_api_json_preferred_to_compatibility_wef(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root);wef=p/'source.wef';api=p/'source.json'
            form,_=source_fixture();wef.write_text(json.dumps({'formLayoutVersion':form}))
            api.write_text('{"source":"eteams-new-form"}')
            self.assertEqual(route([wef,api])['recommendedAction'],'inspect_new_api_find_clean_base')
            api.write_text('{"source":"eteams-old-form"}')
            self.assertEqual(route([wef,api])['recommendedAction'],'inspect_old_api_find_clean_base')
    def test_multiple_bases_unselected(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root);a=p/'a.zip';b=p/'b.zip'
            write_zip(a,base_fixture(),prefix='root/');write_zip(b,base_fixture(),prefix='root/')
            self.assertIsNone(route([a,b])['selectedBase'])

if __name__=='__main__':unittest.main()
