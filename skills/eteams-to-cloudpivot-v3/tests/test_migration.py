"""Synthetic regression fixtures only; not a native CloudPivot runtime certification."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
from pack_chain import encode, plan_model, remap_base, read_package, validate, app_package, native_controls
from preflight import base_checks


def widget(key, kind=1, **options):
    return {'key': key, 'type': kind, 'options': {'name': key, 'span': 24, **options}}


def base_fixture():
    app_id = 'a' * 32
    manifest = {'id': app_id, 'code': 'base', 'name': 'Base', 'bizModels': [{'code': 'base', 'name': 'Base'}],
                'permissions': {'permissionGroups': [], 'roles': None, 'departments': None,
                                'visibleType': 'TEST_SCOPE', 'mobileVisibleType': 'TEST_SCOPE',
                                'appPackage': {'id': app_id, 'code': 'base', 'name': 'Base'}}}
    model = {'code': 'base', 'name': 'Base', 'properties': [
        {'id': 'b' * 32, 'code': 'name', 'defaultProperty': True, 'propertyType': 'SHORT_TEXT'},
        {'id': 'c' * 32, 'code': 'sample', 'name': 'sample', 'schemaCode': 'base',
         'defaultProperty': False, 'propertyType': 'SHORT_TEXT', 'propertyTypeName': '短文本',
         'propertyLength': 200, 'options': '{}'}]}
    attrs = {'sample': widget('sample'), 'title': widget('title', 203), 'group': widget('group', 200)}
    sheet = {'code': 'base', 'schemaCode': 'base', 'formType': 'DEFAULT_SHEET', 'published': True,
             'draftAttributesJson': encode(attrs), 'publishedAttributesJson': encode(attrs),
             'draftViewJson': encode([['title'], ['group'], ['sample']]),
             'publishedViewJson': encode([['title'], ['group'], ['sample']])}
    docs = {'manifest.json': manifest, 'meta/dm/base.dm.json': {'bizSchema': [model]},
            'meta/form/base.form.json': {'bizSheets': [sheet]},
            'meta/workflow/base.workflow.json': {'processTemplateMetadas': []},
            'meta/view/base.view.json': {'bizQuery': [{'code': 'base', 'schemaCode': 'base',
                'queryColumns': [{'propertyCode': 'name'}]}]}, 'dependencies/platform/role/role.json': {'roles': []}}
    return {**{p: encode(v).encode() for p, v in docs.items()}, 'version.md': b'8.6.51', 'README.md': b'test'}


def source_fixture(**extra):
    c = {'type': 'Text', 'title': 'database value', 'dataKey': 'text_a', 'maxLen': 200,
         'flow': {'nodeId': 'node', 'parent': 'ROOT', 'nodes': [], 'linkedNodes': {}}, **extra}
    form = {'formId': '100', 'name': 'Target', 'pageLayouts': [{'terminalType': 'PC', 'comps': [{'configMap': c}]}]}
    return form, {'node': c}


def spec_fixture():
    return {'path': 'source.wef', 'code': 'target', 'expectedVisibility': {'visibleType': 'TEST_SCOPE', 'mobileVisibleType': 'TEST_SCOPE'}}


def make_plan(base, form, nodes, spec):
    protos = native_controls([base])
    return plan_model(form, nodes, spec, {'100': 'target'}, protos, widget('group', 200), widget('title', 203))


def write_zip(path, files, prefix=''):
    with ZipFile(path, 'w') as z:
        for name, data in files.items():
            z.writestr(prefix + name, data)


class MigrationTests(unittest.TestCase):
    def test_base_remap_does_not_replace_business_text_or_external_id(self):
        base = base_fixture()
        m = json.loads(base['manifest.json'])
        m.update(note='database value', externalId='a'*32, externalToken='d'*32)
        base['manifest.json'] = encode(m).encode()
        out = json.loads(remap_base(base, 'base', 'target', 'Target')['manifest.json'])
        self.assertEqual(out['note'], 'database value')
        self.assertEqual(out['externalId'], 'a'*32)
        self.assertEqual(out['externalToken'], 'd'*32)
        self.assertNotEqual(out['id'], m['id'])
        self.assertEqual(out['permissions']['appPackage']['id'], out['id'])

    def test_field_loss_report(self):
        base = base_fixture()
        form, nodes = source_fixture(maxLen=300, unique=True, isUnique=False, isHide=True, defaultValue=0)
        attrs, _, _, _, audit = make_plan(base, form, nodes, spec_fixture())
        kinds = {i['kind'] for i in audit}
        self.assertTrue({'text_length_difference', 'conflicting_unique_flags', 'default_value_unverified', 'conflicting_visibility_flags'} <= kinds)
        self.assertEqual(attrs['text_a']['options']['maxLength'], 200)
        self.assertFalse(attrs['text_a']['options']['visible'])
        self.assertFalse(attrs['text_a']['options'].get('noRepeat', False))

    def test_base_rejects_workflow_actions_and_permissions(self):
        self.assertEqual(base_checks(base_fixture()), [])
        for path, mutator in [
            ('meta/workflow/base.workflow.json', lambda d: d.update(processTemplateMetadas=[{'id': 'old'}])),
            ('meta/form/base.form.json', lambda d: d['bizSheets'][0].update(publishedActionsJson='[{"script":"x"}]')),
            ('manifest.json', lambda d: d['permissions'].update(permissionGroups=[{'id': 'old'}])),
        ]:
            with self.subTest(path=path):
                b = base_fixture(); doc = json.loads(b[path]); mutator(doc); b[path] = encode(doc).encode()
                self.assertTrue(base_checks(b))

    def test_native_empty_envelopes_and_null_permissions(self):
        base = base_fixture()
        manifest = json.loads(base['manifest.json'])
        manifest.update(permissions=None, visibleType='PART_VISIABLE',
                        mobileVisibleType='MOBILE_PART_VISIBLE_PERM',
                        parentApp=encode({'appCode': 'base'}))
        base['manifest.json'] = encode(manifest).encode()
        environment = 'dependencies/platform/environment/environment.json'
        report = 'meta/report/base.report.json'
        base[environment] = b'{"recordList":[],"schemaVersion":"1.0"}'
        base[report] = encode({'id': 'd'*32, 'reportIEModel': None,
                               'reportImportExportModels': None, 'schemaVersion': '1.0',
                               'type': 'Report'}).encode()
        base['meta/form/PageRefFile/PageRefFile.json'] = b'{}'
        base['dependencies/platform/bizMethod/bizMethod.json'] = b'{"categories":[],"methodsMap":{},"services":[]}'
        base['dependencies/platform/datasource/datasource.json'] = b'{"relativeAdvanceDataSource":null,"relativeReportAdvanceDataSource":null}'
        base['dependencies/platform/dictionary/dictionary.json'] = b'{"dictionaries":[],"records":[]}'
        self.assertEqual(base_checks(base), [])
        form, nodes = source_fixture(); spec = spec_fixture()
        spec['expectedVisibility'] = {'visibleType': 'PART_VISIABLE', 'mobileVisibleType': 'MOBILE_PART_VISIBLE_PERM'}
        plan = make_plan(base, form, nodes, spec)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'candidate.zip'; write_zip(p, app_package(base, form, spec, plan))
            self.assertEqual(validate(p, 'target', plan)['readback'], 'passed')
            result = read_package(p)
            out_manifest = json.loads(result['manifest.json'])
            self.assertIsNone(out_manifest['permissions'])
            self.assertEqual(json.loads(out_manifest['parentApp']), {'appCode': 'target'})
            for path in base:
                if path.startswith('dependencies/') or path in ('version.md', 'README.md', 'meta/form/PageRefFile/PageRefFile.json'):
                    self.assertEqual(result[path], base[path])
            out_report = json.loads(result['meta/report/target.report.json'])
            self.assertIsNone(out_report['reportIEModel'])
            self.assertNotEqual(out_report['id'], 'd'*32)
            self.assertEqual(len(base), len(result))
        for path, key, value in [(environment, 'recordList', [{'id': 'old'}]),
                                 (report, 'reportIEModel', {'id': 'old'})]:
            with self.subTest(path=path):
                bad = dict(base); doc = json.loads(bad[path]); doc[key] = value
                bad[path] = encode(doc).encode()
                self.assertTrue(base_checks(bad))

    def test_custom_style_not_generated_or_accepted_as_base(self):
        base = base_fixture(); path = 'meta/form/base.form.json'
        form, nodes = source_fixture(); spec = spec_fixture()
        plan = make_plan(base, form, nodes, spec)
        pkg = app_package(base, form, spec, plan)
        target_path = next(k for k in pkg if k.endswith('.form.json'))
        target = json.loads(pkg[target_path])
        for phase in ('draft', 'published'):
            self.assertFalse(json.loads(target['bizSheets'][0].get(phase + 'HtmlJson') or 'null'))
        doc = json.loads(base[path]); doc['bizSheets'][0]['draftHtmlJson'] = encode([{'tagName': 'style', 'innerHTML': 'body{}'}])
        base[path] = encode(doc).encode()
        self.assertTrue(base_checks(base))
        target['bizSheets'][0]['publishedHtmlJson'] = encode([{'tagName': 'style', 'innerHTML': 'body{}'}])
        pkg[target_path] = encode(target).encode()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'bad.zip'; write_zip(p, pkg)
            with self.assertRaises(ValueError): validate(p, 'target', plan)

    def test_readback_catches_title_and_model_change(self):
        base = base_fixture(); form, nodes = source_fixture(); spec = spec_fixture()
        plan = make_plan(base, form, nodes, spec)
        pkg = app_package(base, form, spec, plan)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'test.zip'; write_zip(p, pkg)
            self.assertEqual(validate(p, 'target', plan)['readback'], 'passed')
            readback = read_package(p)
            sheet = json.loads(readback['meta/form/target.form.json'])['bizSheets'][0]
            self.assertEqual(json.loads(sheet['publishedAttributesJson'])['text_a']['options']['name'], 'database value')
            form_path = next(k for k in pkg if k.endswith('.form.json'))
            doc = json.loads(pkg[form_path]); s = doc['bizSheets'][0]; attrs = json.loads(s['publishedAttributesJson'])
            attrs['text_a']['options']['name'] = 'corrupt'; s['publishedAttributesJson'] = encode(attrs)
            damaged = dict(pkg); damaged[form_path] = encode(doc).encode(); write_zip(p, damaged)
            with self.assertRaises(ValueError): validate(p, 'target', plan)
            dm_path = next(k for k in pkg if k.endswith('.dm.json'))
            doc = json.loads(pkg[dm_path]); doc['bizSchema'][0]['properties'][-1]['propertyLength'] = 1
            damaged = dict(pkg); damaged[dm_path] = encode(doc).encode(); write_zip(p, damaged)
            with self.assertRaises(ValueError): validate(p, 'target', plan)

    def test_unbound_relation_imports_as_unpublished_draft(self):
        base = base_fixture()
        form = {"formId": "100", "name": "Relation Draft"}
        spec = {"code": "relation_draft"}
        relation_widget = widget("relation_a", 81, schemaCode="", queryCode="", displayField="")
        relation_prop = {"id": "d" * 32, "code": "relation_a", "name": "Related records",
                         "schemaCode": "relation_draft", "propertyType": "MULT_WORK_SHEET",
                         "propertyTypeName": "关联多选", "defaultProperty": False,
                         "published": False, "options": "{}"}
        audit = [{"kind": "relation_binding_required", "field": "relation_a",
                  "detail": "Target model not migrated"}]
        package = app_package(base, form, spec,
                              ({"relation_a": relation_widget}, [["relation_a"]],
                               [relation_prop], [], audit))
        dm_path = next(k for k in package if k.endswith("meta/dm/relation_draft.dm.json"))
        form_path = next(k for k in package if k.endswith("meta/form/relation_draft.form.json"))
        model = json.loads(package[dm_path])["bizSchema"][0]
        screen = json.loads(package[form_path])
        self.assertFalse(model["published"])
        self.assertFalse(next(p for p in model["properties"] if p.get("code") == "relation_a")["published"])
        self.assertFalse(screen["bizSheets"][0]["published"])
        self.assertTrue(screen["bizSheets"][0]["existDraft"])
        draft = json.loads(screen["bizSheets"][0]["draftAttributesJson"])
        self.assertEqual(draft["relation_a"]["type"], 81)
        self.assertEqual(draft["relation_a"]["options"]["schemaCode"], "")

    def test_cli_modes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); base = root/'base.zip'; write_zip(base, base_fixture(), 'base-root/')
            form, _ = source_fixture(maxLen=300)
            (root/'source.wef').write_text(encode({'formLayoutVersion': form}), encoding='utf-8')
            (root/'plan.json').write_text(encode({'forms': [spec_fixture()]}), encoding='utf-8')
            for mode, expected, has_zip in [('inspect', 0, False), ('strict', 1, False), ('draft', 0, True)]:
                with self.subTest(mode=mode):
                    out = root/mode
                    result = subprocess.run([sys.executable, str(SCRIPTS/'pack_chain.py'), str(root/'plan.json'),
                        '--base', str(base), '--out', str(out), '--mode', mode], capture_output=True, text=True)
                    self.assertEqual(result.returncode, expected, result.stderr)
                    self.assertEqual((out/'Target.zip').exists(), has_zip)
                    report = json.loads((out/'migration-report.json').read_text(encoding='utf-8'))
                    self.assertEqual(report['mode'], mode)
                    self.assertTrue(report['forms'][0]['pending'])
            form, _ = source_fixture()
            (root/'source.wef').write_text(encode({'formLayoutVersion': form}), encoding='utf-8')
            out = root/'strict_ok'
            result = subprocess.run([sys.executable, str(SCRIPTS/'pack_chain.py'), str(root/'plan.json'),
                '--base', str(base), '--out', str(out)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((out/'Target.zip').exists())


if __name__ == '__main__':
    unittest.main()
