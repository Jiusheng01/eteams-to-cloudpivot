#!/usr/bin/env python3
"""Round 3: independent read-only baseline snapshot of hr_flow_mig_01.

All writes are disabled by construction: only CdpTransport.request_json('GET', ...) is used.
The snapshot is stored under closure/runs/RUN-20261220-HR-R3-BASELINE and is never overwritten
by later runs (fresh run id on every invocation if --run-id is supplied).
"""
from __future__ import annotations
import argparse, datetime, hashlib, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport

ADMIN_TARGET = '1E69701F615F9047C202A6BA8EB84D93'
APP = 'hr_flow_mig_01'
NS = 'hrv1'
EXPECTED_APP_ID = '35c475854fac4559a39f899fe05347a2'
MODELS = ['mhr_onboard', 'mhr_regular', 'mhr_transfer', 'mhr_resign', 'mhr_handover']
WORKFLOWS = {
    'mhr_onboard': 'mhr_wf_onboard',
    'mhr_regular': 'mhr_wf_regular',
    'mhr_transfer': 'mhr_wf_transfer',
    'mhr_resign': 'mhr_wf_resign',
    'mhr_handover': 'mhr_wf_handover',
}


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))


def dump(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--run-id', default='RUN-20261220-HR-R3-BASELINE')
    ap.add_argument('--target-id', default=ADMIN_TARGET)
    a = ap.parse_args()
    run = ROOT / 'closure' / 'runs' / a.run_id
    raw = run / 'raw'
    if raw.exists():
        raise SystemExit(f'refusing to overwrite existing snapshot: {raw}')
    raw.mkdir(parents=True)
    now = datetime.datetime.now().astimezone().isoformat()
    tr = CdpTransport(target_id=a.target_id, timeout=90)
    calls = []

    def get(name, api):
        r = tr.request_json('GET', api)
        doc = {'capturedAt': datetime.datetime.now().astimezone().isoformat(), 'api': api, 'status': r.status, 'body': r.body}
        dump(raw / (name + '.json'), doc)
        body = r.body if isinstance(r.body, dict) else {}
        calls.append({'name': name, 'api': api, 'status': r.status, 'errcode': body.get('errcode'),
                      'sha256': hashlib.sha256(json.dumps(r.body, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()})
        if r.status != 200 or body.get('errcode') not in (0, None):
            raise SystemExit(f'GET failed {name}: status={r.status} errcode={body.get("errcode")}')
        return body.get('data')

    app = get('app_get', f'/api/api/app/apppackage/get?appCode={APP}')
    if not isinstance(app, dict) or app.get('id') != EXPECTED_APP_ID:
        raise SystemExit('target app identity mismatch: refusing snapshot as baseline')
    trees = get('trees', f'/api/api/app/apppackage/trees?appCode={APP}&expandAll=true')
    snapshot = {'schemaVersion': '1.0.0', 'kind': 'target.application.snapshot.round3', 'capturedAt': now,
                'appCode': APP, 'namespace': NS, 'appId': EXPECTED_APP_ID,
                'identity': {k: app.get(k) for k in ('id', 'code', 'appCode', 'appName', 'appNameSpace', 'published', 'enabled', 'name', 'name_i18n') if k in app},
                'app': app, 'trees': trees, 'models': {}, 'properties': {}, 'forms': {}, 'workflows': {}}
    for mc in MODELS:
        snapshot['models'][mc] = get('model_' + mc, f'/api/api/app/bizmodels/get_all?schemaCode={mc}')
        pl = get('properties_' + mc, f'/api/api/app/bizproperty/list?schemaCode={mc}&formCode={mc}&sortType=')
        snapshot['properties'][mc] = pl
        snapshot['forms'][mc] = {'list': get('sheetlist_' + mc, f'/api/api/app/bizsheet/list?schemaCode={mc}')}
        snapshot['forms'][mc]['get'] = get('sheet_' + mc, f'/api/api/app/bizsheet/get?schemaCode={mc}&sheetCode={mc}')
        wc = WORKFLOWS[mc]
        snapshot['workflows'][wc] = {'list': get('workflowlist_' + wc, f'/api/api/workflow/list?schemaCode={mc}'),
                                      'draft': get('workflowdraft_' + wc, f'/api/api/workflow/get_draft?workflowCode={wc}')}
    dump(run / 'readback_snapshot.json', snapshot)
    manifest = {'runId': a.run_id, 'capturedAt': now, 'appCode': APP, 'namespace': NS, 'appId': EXPECTED_APP_ID,
                'callCount': len(calls), 'calls': calls,
                'snapshotSha256': hashlib.sha256((run / 'readback_snapshot.json').read_bytes()).hexdigest(),
                'writeCalls': 0, 'note': 'Read-only baseline; no POST/PUT/DELETE issued.'}
    dump(run / 'BASELINE_MANIFEST.json', manifest)
    print('captured', len(calls), 'GET calls; snapshot', manifest['snapshotSha256'])


if __name__ == '__main__':
    main()
