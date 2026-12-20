#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression checks for the v3 takeover asset audit deliverables.

Read-only: no platform/network calls. Run from anywhere:
  python migration-framework/tests/regression/legacy_audit_regression_test.py
"""
import hashlib
import json
import os
import sys
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAMEWORK = HERE.parents[1]
WORKSPACE = HERE.parents[2]
RESEARCH = FRAMEWORK / 'research'
LEGACY = FRAMEWORK / 'legacy' / 'v2.2.5'
INV_PATH = RESEARCH / 'ASSET_INVENTORY.json'
GAPS_PATH = RESEARCH / 'RESEARCH_GAPS.json'
AUDIT_MD = RESEARCH / 'EXISTING_CAPABILITY_AUDIT.md'
CATEGORIES = {'原始采集','标准化','前端静态','API证据','已验证配置','候选配置','实验失败证据','迁移脚本','回归测试','公司专用','通用知识','废弃'}


def load_json(p):
    with open(p, 'r', encoding='utf-8') as f:
        return json.load(f)


class InventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inv = load_json(INV_PATH)
        cls.assets = cls.inv['assets']
        cls.bypath = {a['path']: a for a in cls.assets}

    def test_required_fields_and_enums(self):
        req = ['path','sha256','size','mtime','category','version','trustLevel','notes','duplicateGroup']
        self.assertGreater(len(self.assets), 2000)
        for a in self.assets:
            for k in req:
                self.assertIn(k, a)
            self.assertEqual(len(a['sha256']), 64)
            int(a['sha256'], 16)
            self.assertGreaterEqual(a['size'], 0)
            self.assertIn(a['category'], CATEGORIES)
            self.assertTrue(a['trustLevel'].startswith('T'))
            self.assertIsInstance(a['notes'], str)
            self.assertIn('+08:00', a['mtime'])
        self.assertEqual(len(self.bypath), len(self.assets), 'paths must be unique')

    def test_summary_consistency(self):
        s = self.inv['summary']
        self.assertEqual(s['totalFiles'], len(self.assets))
        self.assertEqual(s['totalBytes'], sum(a['size'] for a in self.assets))
        self.assertEqual(sum(v['files'] for v in s['byCategory'].values()), len(self.assets))
        self.assertEqual(sum(s['byTrustLevel'].values()), len(self.assets))
        self.assertEqual(s['uniqueSha256'], len({a['sha256'] for a in self.assets}))
        self.assertEqual(s['hashErrors'], len(self.inv['scanErrors']))
        self.assertEqual(len(s['byCategory']), 12)

    def test_duplicate_groups_are_sha_consistent(self):
        groups = {g['duplicateGroup']: g for g in self.inv['duplicateGroups']}
        for g in self.inv['duplicateGroups']:
            self.assertGreater(g['count'], 1)
            self.assertEqual(g['count'], len(g['paths']))
            self.assertTrue(all(self.bypath[p]['sha256'] == g['sha256'] for p in g['paths']))
            for p in g['paths']:
                self.assertEqual(self.bypath[p]['duplicateGroup'], g['duplicateGroup'])
        # any ungrouped record must not share its sha with another record
        bysha = {}
        for a in self.assets:
            bysha.setdefault(a['sha256'], []).append(a)
        for sha, arr in bysha.items():
            if len(arr) > 1:
                self.assertIsNotNone(arr[0]['duplicateGroup'], 'duplicate sha must have duplicateGroup')
                self.assertIn(arr[0]['duplicateGroup'], groups)

    def test_key_hashes_match_known_evidence(self):
        key = WORKSPACE / 'cloudpivot-export/batch1-result/after-batch1.zip'
        rec = self.bypath[key.as_posix()]
        self.assertEqual(rec['sha256'], '7eb1cf0a1413967dc0b8addd80f43d77a6c7390174db8cbef1801da8b86fbdbe')
        self.assertEqual(rec['size'], 14541)
        # on-disk bytes still match the inventory at test time
        with open(key, 'rb') as f:
            self.assertEqual(hashlib.sha256(f.read()).hexdigest(), rec['sha256'])
        for suffix in ('cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN.json',
                       'cloudpivot-export/lab-automation/integration/BATCH_EXPERIMENT_MASTER_PLAN.json',
                       'eteams-research/reports/baseline-verification.json'):
            p = (WORKSPACE / suffix).as_posix()
            self.assertIn(p, self.bypath)
            self.assertEqual(len(self.bypath[p]['sha256']), 64)

    def test_inventory_has_sensitive_metadata_only_note(self):
        hits = [a for a in self.assets if 'user-info-login' in a['path']]
        self.assertTrue(hits, 'login-related evidence should be registered metadata-only')
        self.assertIn('未读取', hits[0]['notes'])


class ClaimLimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch_dir = WORKSPACE / 'cloudpivot-export/batch1-result'
        cls.ver = load_json(cls.batch_dir / 'batch1/round2/verification.json')

    def test_batch1_39_checks_all_true_but_draft_only(self):
        self.assertTrue(self.ver['allPassed'])
        self.assertEqual(len(self.ver['checks']), 39)
        self.assertTrue(all(self.ver['checks'].values()))
        self.assertEqual(self.ver['failedChecks'], [])
        self.assertEqual(self.ver['zip']['sha256'], '7eb1cf0a1413967dc0b8addd80f43d77a6c7390174db8cbef1801da8b86fbdbe')
        self.assertFalse(self.ver['draftVsPublishedGap']['zip_publishedAttributesJson_present'])
        zpath = self.batch_dir / 'after-batch1.zip'
        with zipfile.ZipFile(zpath) as z:
            formname = [n for n in z.namelist() if n.endswith('.form.json')][0]
            form = json.loads(z.read(formname))
            sheet = form['bizSheets'][0]
            self.assertFalse(sheet['published'])
            self.assertTrue(sheet['existDraft'])
            self.assertIsNone(sheet['publishedAttributesJson'])
            self.assertIsNone(sheet['publishedViewJson'])
            self.assertEqual(set(json.loads(sheet['draftAttributesJson']).keys()),
                             {'lab_f_addr','lab_f_ddmulti','lab_ctl_ocr','lab_ctl_esign','lab_f_sheet'})

    def test_next_execution_plan_is_unexecuted_and_52_ops(self):
        p = load_json(WORKSPACE / 'cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN.json')
        self.assertEqual(p['status'], 'designed_not_authorized')
        self.assertFalse(p['executed'])
        self.assertEqual(p['actualApiCalls'], 0)
        self.assertEqual(len(p['operations']), 52)
        self.assertTrue(all(o['method'] == 'POST' for o in p['operations']))
        from collections import Counter
        kinds = Counter(o['kind'] for o in p['operations'])
        self.assertEqual(kinds, {'write.model.create':5,'write.property.create':29,'write.bizsheet.update':16,'write.workflow.create':1,'write.workflow.update':1})
        self.assertEqual(p['planSha256'], 'a765d2cf75fef0da978b415de9f488c58b2126149e71f3be14bf09f71f34fe83')
        self.assertEqual(p['postWriteExport']['method'], 'POST')
        self.assertEqual(p['postWriteExport']['api'], '/api/api/app/apppackage/export')
        val = load_json(WORKSPACE / 'cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN_VALIDATION.json')
        self.assertTrue(val['validationOnly'])
        self.assertEqual(val['operationCount'], 52)
        self.assertEqual(val['errors'], [])
        self.assertEqual(val['conflicts'], [])
        self.assertFalse(val['executed'])

    def test_master_plan_is_design_only(self):
        m = load_json(WORKSPACE / 'cloudpivot-export/lab-automation/integration/BATCH_EXPERIMENT_MASTER_PLAN.json')
        self.assertEqual(m['status'], 'designed_not_authorized')
        self.assertFalse(m['executed'])
        self.assertEqual(len(m['batches']), 27)
        self.assertIn('不可', m['summary']['rawSumCaution'])


class SourceRecountTests(unittest.TestCase):
    def test_raw_and_normalized_counts(self):
        raw = list((WORKSPACE / 'eteams-form-export/raw').rglob('*'))
        raw = [p for p in raw if p.is_file()]
        self.assertEqual(len(raw), 1215)
        self.assertEqual(sum(p.stat().st_size for p in raw), 11641985)
        norm = list((WORKSPACE / 'eteams-form-export/normalized/forms').glob('*/*.json'))
        self.assertEqual(len(norm), 180)

    def test_workflow_counts_recomputed(self):
        wfdir = Path('C:/Users/imac/Desktop/泛微/eteams-workflow-export/workflows')
        if not wfdir.is_dir():
            self.skipTest('desktop workflow dir unavailable on this host')
        files = sorted(wfdir.glob('*.json'))
        self.assertEqual(len(files), 66)
        nodes = links = cond = groups = 0
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            nodes += len(d.get('nodes', []))
            links += len(d.get('links', []))
            cond += sum(1 for l in d.get('links', []) if l.get('hasCondition'))
            groups += sum(len(n.get('operatorGroups') or []) for n in d.get('nodes', []))
        self.assertEqual((nodes, links, cond, groups), (339, 301, 34, 347))

    def test_workspace_workflow_export_has_no_json_workflows(self):
        files = [p for p in (WORKSPACE / 'eteams-workflow-export').rglob('*') if p.is_file()]
        self.assertEqual(len(files), 4)
        self.assertEqual(len(list((WORKSPACE / 'eteams-workflow-export').glob('*.json'))), 0)


class LegacyV225Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.man = load_json(LEGACY / 'V2_2_5_FILE_MANIFEST.json')
        cls.res = load_json(LEGACY / 'V2_2_5_TEST_RESULTS.json')

    def test_manifest_and_extracted_files(self):
        self.assertEqual(self.man['fileCount'], 57)
        self.assertEqual(len(self.man['files']), 57)
        self.assertEqual(self.man['totalBytes'], 1324243)
        self.assertTrue(self.man['allMembersMatchZip'])
        self.assertEqual(self.man['sourceArchive']['sha256'], 'c9b53333efb6abca2b0d9e6c64c746ac4a7c2612040bc5cd2091ae9f5bc1ecd8')
        root = Path(self.man['extractedRoot'])
        for f in self.man['files']:
            p = root / f['path']
            self.assertTrue(p.is_file(), str(p))
            self.assertEqual(p.stat().st_size, f['size'])
        # all extracted files accounted for (no leftover pycache in the manifest tree)
        actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
        self.assertEqual(actual, {f['path'] for f in self.man['files']})

    def test_test_counts_are_real_and_conditional(self):
        t = self.res['offlineTestResults']
        self.assertEqual(t['python']['staticallyDefinedTestMethods'], 58)
        self.assertEqual(t['python']['discoveredAndRun'], 58)
        self.assertEqual(t['python']['finalRun']['passed'], 58)
        self.assertEqual(t['python']['finalRun']['failed'], 0)
        self.assertEqual(t['python']['finalRun']['errors'], 0)
        self.assertTrue(t['python']['finalRun']['allPassed'])
        self.assertEqual(t['python']['defaultCodepageRun']['passed'], 56)
        self.assertEqual(t['python']['defaultCodepageRun']['errors'], 2)
        self.assertEqual(t['node']['testFiles'], 4)
        self.assertEqual(t['node']['casesReportedByTests'], 18)
        self.assertTrue(t['node']['allPassed'])

    def test_required_v225_deliverables_exist(self):
        for n in ('V2_2_5_AUDIT.md','V2_2_5_FILE_MANIFEST.json','V2_2_5_TEST_RESULTS.json','run_offline_tests.py'):
            self.assertTrue((LEGACY / n).is_file(), n)


class GapsAndDocsTests(unittest.TestCase):
    def test_gaps_structure_and_priorities(self):
        g = load_json(GAPS_PATH)
        self.assertEqual(g['summary']['total'], len(g['gaps']))
        for p in ('P0','P1','P2','P3'):
            self.assertGreater(g['summary'][p], 0)
            self.assertTrue(any(x['priority'] == p for x in g['gaps']))
        for x in g['gaps']:
            self.assertTrue(x['id'].startswith('GAP-' + x['priority'] + '-'))
            self.assertTrue(x['gap'])
            self.assertTrue(x['evidence'])
            self.assertTrue(x['nextAction'])
        # P0 items must mention the three critical limits
        p0 = ' '.join(x['title'] + ' ' + x['gap'] for x in g['gaps'] if x['priority'] == 'P0')
        self.assertIn('39/39', p0)
        self.assertIn('52', p0)
        self.assertIn('runtime_verified', p0)

    def test_audit_doc_has_required_limitations(self):
        t = AUDIT_MD.read_text(encoding='utf-8')
        for s in ('39/39', 'published=false', 'designed_not_authorized', 'import_verified', 'runtime_verified',
                  '2655', '1215', '241', '237', '58/58', '56/58', '18'):
            self.assertIn(s, t)

    def test_audit_script_compiles(self):
        src = (FRAMEWORK / 'tools' / 'audit_assets.py').read_text(encoding='utf-8')
        compile(src, str(FRAMEWORK / 'tools' / 'audit_assets.py'), 'exec')


if __name__ == '__main__':
    unittest.main(verbosity=2)
