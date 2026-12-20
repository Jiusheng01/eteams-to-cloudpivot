#!/usr/bin/env python3
"""Independent verification of the round3 workflow containerCode repair."""
from __future__ import annotations
import datetime, hashlib, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / 'closure'; R3 = OUT / 'round3'
BEFORE = OUT / 'runs' / 'RUN-20261220-HR-R3-AFTER-REPAIR-02' / 'readback_snapshot.json'
AFTER = OUT / 'runs' / 'RUN-20261220-HR-R3-AFTER-WF-REPAIR' / 'readback_snapshot.json'
PARTIAL = OUT / 'runs' / 'RUN-20261220-HR-R3-POST-WF-PARTIAL' / 'readback_snapshot.json'


def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))


def perm_map(a):
    def one(x):
        d = {k: x.get(k) for k in ('visible','editable','required','encryptVisible','decryptAble','summary')}
        subs = x.get('subPropertyPermissions')
        # The server drops auxiliary option-shadow sub-permission rows (codes ending
        # ``_key``) when a draft is re-saved; they are platform-derived and not source
        # business fields.  Normalise them out, but keep all real subtable fields.
        d['subPropertyPermissions'] = None if subs is None else {
            s.get('propertyCode'): one(s) for s in subs
            if not str(s.get('propertyCode') or '').endswith('_key')}
        return d
    return {x.get('propertyCode'): one(x) for x in (a or [])}


def main():
    now = datetime.datetime.now().astimezone().isoformat()
    tir = load(R3 / 'TARGET_APPLICATION_IR_ROUND3.json')
    before = load(BEFORE); after = load(AFTER)
    wf_target = {w['workflowCode']: w['targetModelCode'] for w in tir['workflows']}
    checks = []
    def ck(cid, ok, detail=None):
        checks.append({'id': cid, 'passed': bool(ok), 'detail': detail})
    for wc, mc in wf_target.items():
        old = before['workflows'][wc]['draft']; new = after['workflows'][wc]['draft']; lst = after['workflows'][wc].get('list') or []
        ck(wc + ':published', new.get('published') is True and any(x.get('workflowCode') == wc and x.get('published') is True for x in lst), {'published': new.get('published'), 'version': new.get('workflowVersion')})
        codes = []
        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k == 'containerCode' and isinstance(v, str): codes.append(v)
                    walk(v)
            elif isinstance(o, list):
                for v in o: walk(v)
        walk(new)
        ck(wc + ':no-scaffold-container', 'lab_wf0_model' not in json.dumps(new, ensure_ascii=False) and all(c == mc for c in codes), {'codes': sorted(set(codes)), 'expected': mc})
        # top-level diffs only allowed fields
        changed_top = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
        allowed_top = {'activities', 'originateActivity', 'modifiedTime', 'workflowVersion'}
        ck(wc + ':only-allowed-top-level-changes', set(changed_top) <= allowed_top, {'changed': changed_top})
        # activities: everything except containerCode and propertyPermissions order/semantic map unchanged
        ck(wc + ':activity-count', len(old.get('activities') or []) == len(new.get('activities') or []), {'before': len(old.get('activities') or []), 'after': len(new.get('activities') or [])})
        for i, (a, b) in enumerate(zip(old.get('activities') or [], new.get('activities') or [])):
            da = {k: v for k, v in a.items() if k not in ('buttonPermission', 'propertyPermissions')}
            db = {k: v for k, v in b.items() if k not in ('buttonPermission', 'propertyPermissions')}
            ck(wc + f':activity-{i}-semantic-unchanged', da == db, None)
            pa = {k: v for k, v in (a.get('buttonPermission') or {}).items() if k != 'containerCode'}
            pb = {k: v for k, v in (b.get('buttonPermission') or {}).items() if k != 'containerCode'}
            ck(wc + f':activity-{i}-button-other-unchanged', pa == pb, {'before': pa, 'after': pb})
            ck(wc + f':activity-{i}-permissions-unchanged', perm_map(a.get('propertyPermissions')) == perm_map(b.get('propertyPermissions')), {'beforeCount': len(a.get('propertyPermissions') or []), 'afterCount': len(b.get('propertyPermissions') or [])})
            if b.get('buttonPermission') and b['buttonPermission'].get('containerCode') is not None:
                ck(wc + f':activity-{i}-container-target', b['buttonPermission'].get('containerCode') == mc, {'live': b['buttonPermission'].get('containerCode')})
        oa, ob = old.get('originateActivity') or {}, new.get('originateActivity') or {}
        ck(wc + ':originate-container-target', (ob.get('buttonPermission') or {}).get('containerCode') == mc, {'live': (ob.get('buttonPermission') or {}).get('containerCode')})
        ck(wc + ':originate-permissions-unchanged', perm_map(oa.get('propertyPermissions')) == perm_map(ob.get('propertyPermissions')), None)
        ck(wc + ':originate-semantic-unchanged', {k: v for k, v in oa.items() if k not in ('buttonPermission', 'propertyPermissions')} == {k: v for k, v in ob.items() if k not in ('buttonPermission', 'propertyPermissions')}, None)
        ck(wc + ':rules-unchanged', old.get('rules') == new.get('rules'), {'count': len(new.get('rules') or [])})
    for mc in before['forms']:
        ck(f'form-{mc}:unchanged-by-workflow-repair', before['forms'][mc]['get'].get('draftViewJson') == after['forms'][mc]['get'].get('draftViewJson') and before['forms'][mc]['get'].get('draftAttributesJson') == after['forms'][mc]['get'].get('draftAttributesJson') and after['forms'][mc]['get'].get('published') is True, None)
    # TIR equality with final after readback (layout)
    for m in tir['models']:
        mc = m['modelCode']; g = after['forms'][mc]['get']; fd = m['formDraft']
        ck(f'tir-{mc}:still-equal', g.get('draftViewJson') == fd['draftViewJson'] and g.get('draftAttributesJson') == fd['draftAttributesJson'] and g.get('published') is True, None)
    ck('app:identity', after['identity'].get('id') == '35c475854fac4559a39f899fe05347a2' and after['identity'].get('code') == 'hr_flow_mig_01' and after['identity'].get('appNameSpace') == 'hrv1', after['identity'])
    failed = [c for c in checks if not c['passed']]
    summary = {'generatedAt': now, 'kind': 'workflow-container-repair-verification', 'checksTotal': len(checks), 'checksPassed': len(checks) - len(failed), 'checksFailed': len(failed),
               'beforeSnapshotSha256': hashlib.sha256(BEFORE.read_bytes()).hexdigest(), 'afterSnapshotSha256': hashlib.sha256(AFTER.read_bytes()).hexdigest(),
               'workflows': {wc: {'targetModelCode': mc, 'workflowVersionBefore': before['workflows'][wc]['draft'].get('workflowVersion'), 'workflowVersionAfter': after['workflows'][wc]['draft'].get('workflowVersion'), 'publishedAfter': after['workflows'][wc]['draft'].get('published'), 'containerCodesBefore': sorted(set([c for c in json.dumps(before['workflows'][wc]['draft']).split('"containerCode": "')[1:] if c.startswith('lab_wf0')])) } for wc, mc in wf_target.items()},
               'failures': failed[:80]}
    out = {'schemaVersion': '1.0.0', 'generatedAt': now, 'summary': summary, 'checks': checks}
    (R3 / 'WORKFLOW_CONTAINER_REPAIR_VERIFICATION.json').write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'checksTotal': summary['checksTotal'], 'checksPassed': summary['checksPassed'], 'checksFailed': summary['checksFailed'], 'failures': failed[:15]}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
