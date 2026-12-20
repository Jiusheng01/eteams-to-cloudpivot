#!/usr/bin/env python3
"""Build a minimally scoped workflow container-reference repair plan from live drafts.

Root defect (R3-A4 D-A4-08): the workflow scaffold left buttonPermission.containerCode
pointing at the lab scaffold model on every participant activity and originateActivity
copy.  The generic workflow_normalizations helper rebinds only those pointers to the
real target model.  This plan updates the five workflow drafts and republishes the app;
it must not alter approval sequence, participants, rules or form definitions.
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / 'closure'; R3 = OUT / 'round3'
sys.path.insert(0, str(ROOT / 'src'))
from eteams_to_cloudpivot.core.jsonutil import plan_sha
from eteams_to_cloudpivot.builders.workflow_normalizations import (
    repair_workflow_container_references, changed_top_level_keys)

APP = 'hr_flow_mig_01'; NS = 'hrv1'; APP_ID = '35c475854fac4559a39f899fe05347a2'
SCAFFOLD = 'lab_wf0_model'


def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def dump(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan-id', default='HR-R3-WORKFLOW-CONTAINER-REPAIR-01')
    ap.add_argument('--filename', default='WORKFLOW_CONTAINER_REPAIR_01.json')
    ap.add_argument('--workflow-codes', nargs='*', default=None,
                    help='workflow codes to update in this incremental plan; app publish still covers all 5')
    ap.add_argument('--readback', default='closure/runs/RUN-20261220-HR-R3-AFTER-REPAIR-02/readback_snapshot.json')
    a = ap.parse_args()
    now = datetime.datetime.now().astimezone().isoformat()
    rd_path = pathlib.Path(a.readback)
    if not rd_path.is_absolute():
        rd_path = ROOT / rd_path
    after = load(rd_path)
    rd_rel = str(rd_path.relative_to(ROOT)).replace('\\', '/')
    tir_path = R3 / 'TARGET_APPLICATION_IR_ROUND3.json'; tir = load(tir_path)
    tir_sha = hashlib.sha256(tir_path.read_bytes()).hexdigest()
    wf_meta = {w['workflowCode']: w for w in tir['workflows']}
    ops = []; repair_records = []
    selected = set(a.workflow_codes) if a.workflow_codes else set(after['workflows'])
    for wc, w in after['workflows'].items():
        if wc not in selected:
            continue
        tm = wf_meta[wc]; mc = tm['targetModelCode']; draft = w['draft']
        r = repair_workflow_container_references(draft, target_model_code=mc, scaffold_container_codes={SCAFFOLD})
        changed = changed_top_level_keys(draft, r['draft'])
        assert set(changed) <= {'activities', 'originateActivity'}, changed
        assert r['changes'], wc
        overrides = {k: r['draft'][k] for k in changed}
        opid = 'R3-WF-' + wc.replace('mhr_wf_', '').upper() + '-CONTAINER'
        expects = []
        for c in r['changes']:
            ptr = '/data' + re.sub(r'\[(\d+)\]', r'/\1', c['path'])
            asserts = [{'jsonPointer': ptr, 'equals': mc}]
            # each readback entry is a separate GET; collect under one GET entry below
            expects.extend(asserts)
        expects = [{'jsonPointer': '/data/workflowCode', 'equals': wc},
                   {'jsonPointer': '/data/schemaCode', 'equals': mc}] + expects
        ops.append({
            'id': opid, 'kind': 'write.workflow.update', 'api': '/api/api/workflow/update', 'method': 'POST',
            'title': f'清除工作流 {wc} 的模板残留 containerCode→{mc}（仅 activities/originateActivity 的 buttonPermission.containerCode）',
            'targetResourceCode': f'workflow:{wc}/model:{mc}', 'dependsOn': [],
            'plannedRequestCount': 1, 'onFailure': 'stop_and_preserve',
            'conflictCheck': {'key': 'workflow:' + wc, 'expect': 'present'},
            'requestBodyHydration': {'mode': 'get_data_plus_overrides', 'getApi': f'/api/api/workflow/get_draft?workflowCode={wc}',
                                      'dataPointer': '/data', 'overrides': overrides},
            'readback': [{'api': f'/api/api/workflow/get_draft?workflowCode={wc}', 'method': 'GET', 'expect': expects}],
            'sourceResource': {'sourceWorkflowId': tm['sourceWorkflowId'], 'rootCause': 'D-A4-08 scaffold template leakage'},
            'verification': {'mustReadback': ['workflowCode/schemaCode', 'all changed containerCode==target model', 'approval sequence/participants/rules unchanged (independent verify)']},
            'failurePolicy': 'stop_and_preserve'
        })
        repair_records.append({'workflowCode': wc, 'targetModelCode': mc, 'opId': opid,
                               'changedTopLevelKeys': changed, 'changes': r['changes'],
                               'draftIdentitySha256': hashlib.sha256(json.dumps(draft, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
                               'postDraftSha256': hashlib.sha256(json.dumps(r['draft'], ensure_ascii=False, sort_keys=True).encode()).hexdigest()})
    # app publish op so drafts become published
    rbs = []
    for wc, w in after['workflows'].items():
        mc = wf_meta[wc]['targetModelCode']
        rbs.append({'api': f'/api/api/workflow/get_draft?workflowCode={wc}', 'method': 'GET',
                    'expect': [{'jsonPointer': '/data/published', 'equals': True}, {'jsonPointer': '/data/workflowCode', 'equals': wc}]})
        rbs.append({'api': f'/api/api/app/bizmodels/get_all?schemaCode={mc}', 'method': 'GET',
                    'expect': [{'jsonPointer': '/data/published', 'equals': True}, {'jsonPointer': '/data/code', 'equals': mc}]})
    rbs.append({'api': f'/api/api/app/apppackage/get?appCode={APP}', 'method': 'GET',
                'expect': [{'jsonPointer': '/data/id', 'equals': APP_ID}]})
    ops.append({'id': 'R3-APP-PUBLISH', 'kind': 'write.app.publish', 'api': '/api/api/app/apppackage/publish', 'method': 'POST',
                'title': '发布工作流 containerCode 修复（仅现有 hr_flow_mig_01）', 'targetResourceCode': 'app:' + APP,
                'dependsOn': [o['id'] for o in ops], 'plannedRequestCount': 1, 'onFailure': 'stop_and_preserve',
                'requestBody': {'appCode': APP}, 'readback': rbs,
                'verification': {'mustReadback': ['5/5 workflows published', '5/5 models published']}, 'failurePolicy': 'stop_and_preserve'})
    scope = load(OUT / 'MIGRATION_TARGET_SCOPE.json')
    target = {'appId': APP_ID, 'appCode': APP, 'namespace': NS, 'resourcePrefix': 'mhr_', 'appName': scope['actualIdentity']['appName'], 'folderId': scope['actualIdentity']['groupId']}
    plan = {'schemaVersion': '1.0.0', 'generatedAt': now, 'planId': a.plan_id,
            'title': '工作流模板残留 containerCode 通用修复：5 个流程草稿 + 发布（不改审批图/参与者/规则/表单）',
            'status': 'planned_not_executed', 'appCode': APP, 'namespace': NS, 'target': target,
            'sourceFingerprintSha256': tir['sourceApplication']['fingerprintSha256'],
            'targetIrPath': 'closure/round3/TARGET_APPLICATION_IR_ROUND3.json', 'targetIrSha256': tir_sha,
            'derivedFromReadback': rd_rel,
            'derivedFromReadbackSha256': hashlib.sha256(rd_path.read_bytes()).hexdigest(),
            'generation': {'source': 'live workflow get_draft drafts + generic workflow_normalizations.repair_workflow_container_references',
                           'note': 'Only top-level activities and originateActivity are overridden; all approval graph, participant, rule and form fields remain from fresh hydration and are verified unchanged.'},
            'operations': ops, 'operationCount': len(ops), 'plannedWriteCount': len(ops),
            'policy': 'closure/policy_round12.json',
            'derivation': {'defectId': 'D-A4-08', 'defect': 'buttonPermission.containerCode = lab_wf0_model leaked from scaffold on participant activities and originateActivity copies',
                           'fix': 'Generic workflow_normalizations.repair_workflow_container_references rebinds all scaffold container references to the real target model code; tests cover idempotency and custom button payload preservation.',
                           'scope': '5 workflow draft updates + app publish only; no model/property/form/permission changes.'},
            'verificationLabels': {'save': False, 'publish': False, 'runtime': False, 'businessEquivalence': False}}
    sha = plan_sha(plan); plan['planSha256'] = sha
    dump(R3 / 'plans' / a.filename, plan)
    auth = {'schemaVersion': '1.0.0', 'generatedAt': now, 'authorizationId': 'AUTH-' + a.plan_id,
            'userAuthorization': {'source': 'C:/Users/imac/Downloads/布局修复及完整迁移闭环.md §3 (2026-12-20)', 'scope': 'authorized config/layout/workflow repair and publish on existing independent hr_flow_mig_01/hrv1 only'},
            'planId': a.plan_id, 'planPath': 'closure/round3/plans/' + a.filename, 'planSha256': sha,
            'targetIdentity': {**scope['actualIdentity'], 'resourcePrefix': 'mhr_', 'folderId': scope['actualIdentity']['groupId']},
            'allowedTarget': target, 'sourceFingerprintSha256': tir['sourceApplication']['fingerprintSha256'],
            'allowedOperationIds': [o['id'] for o in ops],
            'allowedOperations': [{'id': o['id'], 'kind': o['kind'], 'api': o['api'], 'method': o['method']} for o in ops],
            'prohibited': ['any formal app write', 'any write outside hr_flow_mig_01/hrv1', 'model/field/form/permission mutation in this plan', 'changing approval graph/participants/rules', 'real employee notifications/approvals/business data'],
            'hashBound': True, 'status': 'authorized_for_single_execution'}
    dump(R3 / 'plans' / a.filename.replace('.json', '.AUTH.json'), auth)
    dump(R3 / 'WORKFLOW_CONTAINER_REPAIR_DERIVATION.json', {'generatedAt': now, 'planId': a.plan_id, 'planSha256': sha,
                                                               'targetIrSha256': tir_sha, 'repairCount': len(repair_records), 'totalChanges': sum(len(x['changes']) for x in repair_records),
                                                               'repairs': repair_records})
    print('plan', a.plan_id, 'sha', sha, 'ops', [o['id'] for o in ops], 'changes', sum(len(x['changes']) for x in repair_records))


if __name__ == '__main__':
    main()
