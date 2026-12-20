#!/usr/bin/env python3
"""Generate a hash-bound incremental layout repair plan from the round3 Target IR.

Only form draft save (draftAttributesJson/draftViewJson) and app publish (to publish
the saved drafts) are included. No schema/property/workflow/permission mutations.
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[3]  # migration-framework
ROUND3 = ROOT / 'closure' / 'round3'
OUT = ROOT / 'closure'
sys.path.insert(0, str(ROOT / 'src'))
from eteams_to_cloudpivot.core.jsonutil import plan_sha


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))


def dump(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan-id', required=True)
    ap.add_argument('--filename', required=True)
    ap.add_argument('--models', nargs='+', required=True)
    ap.add_argument('--title', default='布局与非数据控件通用修复（增量）')
    a = ap.parse_args()
    now = datetime.datetime.now().astimezone().isoformat()
    tir_path = ROUND3 / 'TARGET_APPLICATION_IR_ROUND3.json'
    tir = load(tir_path)
    scope = load(OUT / 'MIGRATION_TARGET_SCOPE.json')
    base = load(OUT / 'runs' / 'RUN-20261220-HR-R3-BASELINE' / 'readback_snapshot.json')
    APP = tir['targetApplication']['appCode']; NS = tir['targetApplication']['namespace']; PREFIX = tir['targetApplication']['resourcePrefix']
    app_id = scope['actualIdentity']['appId']; app_name = scope['actualIdentity']['appName']; folder_id = scope['actualIdentity']['groupId']
    assert APP == 'hr_flow_mig_01' and NS == 'hrv1' and app_id == '35c475854fac4559a39f899fe05347a2'
    models = [m for m in tir['models'] if m['modelCode'] in a.models]
    if len(models) != len(a.models):
        raise SystemExit('unknown model in --models')
    ops = []
    for m in models:
        mc = m['modelCode']
        fd = m['formDraft']
        view = fd['draftViewJson']; attrs = fd['draftAttributesJson']
        opid = 'R3-' + mc.replace('mhr_', '').upper() + '-FORM'
        ops.append({
            'id': opid,
            'kind': 'write.bizsheet.update',
            'api': '/api/api/app/bizsheet/update',
            'method': 'POST',
            'title': f'保存表单布局 {mc}：{len(json.loads(view))} 行 / {len(json.loads(attrs))} 个控件（含 {sum(1 for w in json.loads(attrs).values() if w.get("type") in (200,202))} 个原生展示控件与 24 栅格 span）',
            'targetResourceCode': f'{mc}/form:{mc}',
            'dependsOn': [],
            'plannedRequestCount': 1,
            'onFailure': 'stop_and_preserve',
            'conflictCheck': {'key': f'form:{mc}', 'expect': 'present'},
            'requestBodyHydration': {
                'mode': 'get_data_plus_overrides',
                'getApi': f'/api/api/app/bizsheet/get?schemaCode={mc}&sheetCode={mc}',
                'dataPointer': '/data',
                'overrides': {'draftAttributesJson': attrs, 'draftViewJson': view}
            },
            'readback': [
                {'api': f'/api/api/app/bizsheet/get?schemaCode={mc}&sheetCode={mc}', 'method': 'GET',
                 'expect': [{'jsonPointer': '/data/code', 'equals': mc},
                            {'jsonPointer': '/data/schemaCode', 'equals': mc},
                            {'jsonPointer': '/data/draftViewJson', 'equals': view},
                            {'jsonPointer': '/data/draftAttributesJson', 'equals': attrs}]}
            ],
            'sourceResource': {'sourceFormId': m['sourceFormId'], 'layoutFingerprint': m['layoutTarget'].get('fingerprintSha256')},
            'verification': {'mustReadback': ['draftViewJson exact string', 'draftAttributesJson exact string', 'code/schemaCode'],
                             'note': 'independently re-read and semantically compare after publish; this readback is not runtime proof'},
            'failurePolicy': 'stop_and_preserve'
        })
    # one app publish after all selected form drafts
    pub_dep = [o['id'] for o in ops]
    rb = []
    for m in models:
        mc = m['modelCode']; fd = m['formDraft']
        rb.append({'api': f'/api/api/app/bizsheet/get?schemaCode={mc}&sheetCode={mc}', 'method': 'GET',
                   'expect': [{'jsonPointer': '/data/published', 'equals': True},
                              {'jsonPointer': '/data/draftViewJson', 'equals': fd['draftViewJson']},
                              {'jsonPointer': '/data/publishedViewJson', 'equals': fd['draftViewJson']},
                              {'jsonPointer': '/data/draftAttributesJson', 'equals': fd['draftAttributesJson']},
                              {'jsonPointer': '/data/publishedAttributesJson', 'equals': fd['draftAttributesJson']}]})
        rb.append({'api': f'/api/api/app/bizmodels/get_all?schemaCode={mc}', 'method': 'GET',
                   'expect': [{'jsonPointer': '/data/code', 'equals': mc}, {'jsonPointer': '/data/published', 'equals': True}]})
    ops.append({
        'id': 'R3-APP-PUBLISH',
        'kind': 'write.app.publish',
        'api': '/api/api/app/apppackage/publish',
        'method': 'POST',
        'title': f'发布保存后的表单草稿（仅应用 {APP}；保存→发布回读）',
        'targetResourceCode': 'app:' + APP,
        'dependsOn': pub_dep,
        'plannedRequestCount': 1,
        'onFailure': 'stop_and_preserve',
        'requestBody': {'appCode': APP},
        'readback': rb,
        'verification': {'mustReadback': ['form published=true', 'publishedViewJson == draftViewJson', 'publishedAttributesJson == draftAttributesJson', 'model published=true'],
                         'note': 'L6 publish only; runtime separately verified or left unverified'},
        'failurePolicy': 'stop_and_preserve'
    })
    target = {'appId': app_id, 'appCode': APP, 'namespace': NS, 'resourcePrefix': PREFIX, 'appName': app_name, 'folderId': folder_id}
    plan = {
        'schemaVersion': '1.0.0', 'generatedAt': now, 'planId': a.plan_id, 'title': a.title,
        'status': 'planned_not_executed', 'appCode': APP, 'namespace': NS, 'target': target,
        'sourceFingerprintSha256': tir['sourceApplication']['fingerprintSha256'],
        'targetIrPath': 'closure/round3/TARGET_APPLICATION_IR_ROUND3.json',
        'targetIrSha256': hashlib.sha256(tir_path.read_bytes()).hexdigest(),
        'parentPreLayoutTargetIrSha256': tir['layoutMigration']['preLayoutTargetIrSha256'],
        'generation': {'source': 'TARGET_APPLICATION_IR_ROUND3.json', 'script': 'closure/round3/tools/build_layout_plan.py',
                       'note': 'Incremental form layout repair only. Existing models/fields/workflows/permissions are unchanged by this plan; operation payloads bind exact source-layout-derived draft JSON.'},
        'operations': ops, 'operationCount': len(ops), 'plannedWriteCount': len(ops),
        'policy': 'closure/policy_round12.json',
        'derivation': {'defect': 'P0: source full layout tree (rows/columns, 18 Paragraph non-data controls, fixed business labels, group headings) was not extracted into Source IR; converter flattened all forms to single-column rows and omitted display controls.',
                       'fix': 'Generic layouts module extracts raw source layout tree and compiles native CloudPivot 200/202 controls + 24-grid span rows; Target IR rebuilt for all five forms.',
                       'scope': 'Only draftAttributesJson/draftViewJson overrides per form, then app publish. No model/field/property/workflow creation or update, no permission change.'},
        'verificationLabels': {'save': False, 'publish': False, 'runtime': False, 'businessEquivalence': False},
    }
    sha = plan_sha(plan); plan['planSha256'] = sha
    plan_path = ROUND3 / 'plans' / a.filename
    dump(plan_path, plan)
    auth = {
        'schemaVersion': '1.0.0', 'generatedAt': now, 'authorizationId': 'AUTH-' + a.plan_id,
        'userAuthorization': {'source': 'C:/Users/imac/Downloads/布局修复及完整迁移闭环.md §3 (2026-12-20)', 'scope': 'explicit authorization for layout/full-configuration repair, publish and guarded writes in existing independent hr_flow_mig_01/hrv1 only; no per-item confirmation required'},
        'planId': a.plan_id, 'planPath': 'closure/round3/plans/' + a.filename, 'planSha256': sha,
        'targetIdentity': {**scope['actualIdentity'], 'resourcePrefix': PREFIX, 'folderId': folder_id},
        'allowedTarget': target,
        'sourceFingerprintSha256': tir['sourceApplication']['fingerprintSha256'],
        'allowedOperationIds': [o['id'] for o in ops],
        'allowedOperations': [{'id': o['id'], 'kind': o['kind'], 'api': o['api'], 'method': o['method']} for o in ops],
        'prohibited': ['any formal app write', 'any write outside hr_flow_mig_01/hrv1', 'cplab_exp_01 or other app mutation in this plan', 'schema/field/workflow/permission mutation in this plan', 'real employee notifications or approvals', 'real business data'],
        'hashBound': True, 'status': 'authorized_for_single_execution',
        'evidence': ['closure/round3/TARGET_APPLICATION_IR_ROUND3.json', 'closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json']
    }
    auth_path = ROUND3 / 'plans' / a.filename.replace('.json', '.AUTH.json')
    dump(auth_path, auth)
    print('plan', a.plan_id, 'sha', sha, 'ops', [o['id'] for o in ops])
    print(str(plan_path))
    print(str(auth_path))


if __name__ == '__main__':
    main()
