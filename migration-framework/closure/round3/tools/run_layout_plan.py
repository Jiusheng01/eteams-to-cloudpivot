#!/usr/bin/env python3
"""Execute a hash-bound round3 layout repair plan through the existing PlanExecutor/SecurityGate.

Writes only after fresh read-only state, authorization hash check, preflight, and per-request
SecurityGate. All writes go to the existing independent hr_flow_mig_01/hrv1 only.
"""
from __future__ import annotations
import argparse, datetime, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / 'closure'
ROUND3 = OUT / 'round3'
sys.path.insert(0, str(ROOT / 'src'))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
from eteams_to_cloudpivot.executors.plan_executor import PlanExecutor, hydrate
from eteams_to_cloudpivot.core.jsonutil import plan_sha

ADMIN_TARGET = '1E69701F615F9047C202A6BA8EB84D93'
APP = 'hr_flow_mig_01'; NS = 'hrv1'; APP_ID = '35c475854fac4559a39f899fe05347a2'


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))


def write(p, o):
    pathlib.Path(p).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(p).write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan', required=True, help='plan path relative to migration-framework')
    ap.add_argument('--auth', required=True)
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--preflight-only', action='store_true')
    a = ap.parse_args()
    planp = ROOT / a.plan
    authp = ROOT / a.auth
    plan = load(planp); auth = load(authp)
    assert plan_sha(plan) == plan['planSha256'] == auth['planSha256'], 'plan hash mismatch'
    assert auth['allowedOperationIds'] == [o['id'] for o in plan['operations']], 'authorized operation set mismatch'
    assert plan['appCode'] == APP and plan['namespace'] == NS and auth['allowedTarget']['appId'] == APP_ID
    assert auth['allowedTarget']['appCode'] == APP and auth['allowedTarget']['namespace'] == NS
    run = OUT / 'runs' / a.run_id
    if run.exists():
        raise SystemExit(f'refusing to reuse existing run dir: {run}')
    run.mkdir(parents=True)
    now = lambda: datetime.datetime.now().astimezone().isoformat()
    tr = CdpTransport(target_id=ADMIN_TARGET, timeout=90)

    def get(name, api):
        r = tr.request_json('GET', api)
        write(run / (name + '.json'), {'capturedAt': now(), 'api': api, 'status': r.status, 'body': r.body})
        if r.status != 200 or not isinstance(r.body, dict) or r.body.get('errcode') not in (0, None):
            raise SystemExit(f'GET failed {name}: status={r.status} errcode={(r.body or {}).get("errcode") if isinstance(r.body, dict) else None}')
        return r.body.get('data')

    app = get('fresh_app_get', f'/api/api/app/apppackage/get?appCode={APP}')
    assert app.get('id') == APP_ID and app.get('appNameSpace') == NS and app.get('code') == APP, 'target identity mismatch'
    trees = get('fresh_trees', f'/api/api/app/apppackage/trees?appCode={APP}&expandAll=true')

    def flat(ns):
        out = []
        for n in ns or []:
            out.append(n); out += flat(n.get('children'))
        return out

    nodes = flat(trees)
    models = sorted({n.get('code') for n in nodes if n.get('type') == 'BizModel' and n.get('code')})
    properties = {}; sheets = {}; sheet_details = {}; workflows = []
    for mc in models:
        properties[mc] = get('fresh_props_' + mc, f'/api/api/app/bizproperty/list?schemaCode={mc}&formCode={mc}&sortType=') or []
        sheets[mc] = get('fresh_sheets_' + mc, f'/api/api/app/bizsheet/list?schemaCode={mc}') or []
        sheet_details[mc] = get('fresh_sheet_' + mc, f'/api/api/app/bizsheet/get?schemaCode={mc}&sheetCode={mc}')
        workflows += get('fresh_wf_' + mc, f'/api/api/workflow/list?schemaCode={mc}') or []
    workflow_details = {}
    for w in workflows:
        wc = w.get('workflowCode')
        if wc:
            workflow_details[wc] = get('fresh_wfdraft_' + wc, f'/api/api/workflow/get_draft?workflowCode={wc}')
    # resource keys: exact observed state, never prefix inference
    resource_keys = ['app:' + APP]
    for n in nodes:
        if n.get('type') == 'BizModel':
            resource_keys += ['model:' + n['code'], 'form:' + n['code']]
        elif n.get('type') == 'Folder' and n.get('code'):
            resource_keys.append('folder:' + n['code'])
    for mc, props in properties.items():
        for p in props:
            resource_keys.append(f'field:{mc}.{p.get("code")}')
    for w in workflows:
        if w.get('workflowCode'):
            resource_keys.append('workflow:' + w['workflowCode'])
    state = {'resourceKeys': sorted(set(resource_keys)), 'models': models,
             'forms': sorted(sheets),
             'workflows': [{'workflowCode': w.get('workflowCode'), 'schemaCode': w.get('schemaCode') or APP} for w in workflows]}
    write(run / 'pre_execution_state.json', {'capturedAt': now(), 'state': state, 'app': app, 'trees': trees,
                                             'properties': properties, 'sheets': sheets,
                                             'sheet_details': sheet_details, 'workflows': workflows})
    ledger = [{'appCode': APP, 'namespace': NS, 'schemaCode': APP, 'resourceType': 'app', 'resourceId': APP}]
    for mc in models:
        ledger += [{'appCode': APP, 'namespace': NS, 'schemaCode': mc, 'resourceType': 'model', 'resourceId': mc},
                   {'appCode': APP, 'namespace': NS, 'schemaCode': mc, 'resourceType': 'form', 'resourceId': 'form:' + mc}]
    for mc, props in properties.items():
        for p in props:
            ledger.append({'appCode': APP, 'namespace': NS, 'schemaCode': mc, 'resourceType': 'property', 'resourceId': p.get('code')})
            sub = p.get('subSchema')
            if isinstance(sub, str):
                try: sub = json.loads(sub)
                except Exception: sub = None
            if isinstance(sub, dict):
                for child in sub.get('properties') or []:
                    if child.get('code'):
                        ledger.append({'appCode': APP, 'namespace': NS, 'schemaCode': child.get('schemaCode') or mc, 'resourceType': 'property', 'resourceId': child['code']})
    for w in workflows:
        if w.get('workflowCode'):
            ledger.append({'appCode': APP, 'namespace': NS, 'schemaCode': w.get('schemaCode') or APP, 'resourceType': 'workflow', 'resourceId': 'workflow:' + w['workflowCode']})
    write(run / 'ledger_seed.json', {'ledgerRows': len(ledger), 'ledger': ledger})

    ex = PlanExecutor(plan, tr, run, authorized=True,
                      authorization_ref=a.auth,
                      allowed_operation_ids=auth['allowedOperationIds'],
                      resource_ledger=ledger,
                      policy_path=OUT / 'policy_round12.json')
    ex._ensure_ledger(state)
    errs = ex.preflight(state)
    write(run / 'preflight.json', {'checkedAt': now(), 'errors': errs, 'operationCount': len(plan['operations']),
                                   'planSha256': plan['planSha256'], 'ledgerRows': len(ledger),
                                   'stateSummary': {'models': models, 'forms': sorted(sheets), 'workflows': len(workflows)}})
    if errs:
        print('PREFLIGHT_ERRORS', errs[:25])
        write(run / 'RESULT.json', {'runId': a.run_id, 'status': 'preflight_rejected', 'errors': errs,
                                    'planSha256': plan['planSha256']})
        raise SystemExit(2)
    if a.preflight_only:
        gate_results = []
        for op in plan['operations']:
            hyd = None; body = op.get('requestBody')
            if op.get('requestBodyHydration'):
                # Fresh GET data was already captured above for both bizsheet and workflow hydration.
                get_api = op['requestBodyHydration'].get('getApi', '')
                if 'workflow/get_draft' in get_api:
                    wc = get_api.split('workflowCode=', 1)[1].split('&', 1)[0]
                    hyd = {'data': workflow_details[wc]}
                else:
                    mc = op['targetResourceCode'].split('/')[0]
                    hyd = {'data': sheet_details[mc]}
                body = hydrate(op, hyd)
            # evaluate the FINAL hydrated body through the pre-write SecurityGate, local audit only
            decision, _created = ex._evaluate_write(op, body, hyd)
            gate_results.append({'op': op['id'], 'allowed': bool(decision.allowed),
                                 'codes': list(decision.codes), 'reasons': list(decision.reasons)[:5]})
        write(run / 'gate_dry_run.json', {'checkedAt': now(), 'results': gate_results, 'note': 'Local gate evaluation only; no POST issued.'})
        for r in gate_results:
            print('GATE_DRY_RUN', r['op'], r['allowed'], r['codes'], r['reasons'][:2])
        if not all(r['allowed'] for r in gate_results):
            raise SystemExit(3)
        print('PREFLIGHT_OK', len(plan['operations']), 'operations; gate dry-run passed; no POST issued')
        raise SystemExit(0)
    res = ex.execute(state)
    write(run / 'execution_result.json', res)
    print('EXECUTION', {k: v for k, v in res.items() if k != 'state'}, 'httpCalls', tr.call_count)
    write(run / 'RESULT.json', {'runId': a.run_id, 'planSha256': plan['planSha256'],
                                'status': 'completed' if res.get('status') == 'completed' else 'stopped_or_failed',
                                'executionResult': {k: v for k, v in res.items() if k != 'state'}})
    raise SystemExit(0 if res.get('status') == 'completed' else 1)


if __name__ == '__main__':
    main()
