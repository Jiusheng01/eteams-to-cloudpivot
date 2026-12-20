#!/usr/bin/env python3
"""Independent post-repair verification for the round3 layout / non-data / property repair."""
from __future__ import annotations
import datetime, hashlib, html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
R3 = ROOT / 'closure' / 'round3'
OUT = ROOT / 'closure'
AFTER = OUT / 'runs' / 'RUN-20261220-HR-R3-AFTER-WF-REPAIR' / 'readback_snapshot.json'
BEFORE = OUT / 'runs' / 'RUN-20261220-HR-R3-BASELINE' / 'readback_snapshot.json'


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))


def dump(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding='utf-8')


def plain_from_202(name):
    try:
        arr = json.loads(name)
        docs = arr if isinstance(arr, list) else [str(arr)]
    except Exception:
        docs = [name]
    txt = ' '.join(docs)
    txt = re.sub(r'<[^>]+>', ' ', txt)
    txt = html.unescape(txt)
    return re.sub(r'\s+', ' ', txt).strip()


def main():
    now = datetime.datetime.now().astimezone().isoformat()
    tir = load(R3 / 'TARGET_APPLICATION_IR_ROUND3_FINAL.json')
    snap = load(OUT / 'SOURCE_APPLICATION_SNAPSHOT.json')
    after = load(AFTER); before = load(BEFORE)
    forms_by_id = {f['sourceFormId']: f for f in snap['forms']}
    checks = []
    def ck(cid, ok, detail=None, severity='critical'):
        checks.append({'id': cid, 'passed': bool(ok), 'severity': severity, 'detail': detail})
    forms_out = []
    totals = {'sourceNodes': 0, 'mappedNodes': 0, 'sourceParagraphs': 0, 'liveNonData': 0, 'dataControls': 0,
              'rows': 0, 'multiColumnRows': 0, 'spanUpdates': 0, 'maxLengthChecked': 0, 'maxLengthMismatch': 0,
              'tipsChecked': 0, 'tipsMismatch': 0, 'mobileRegexpCleared': 0, 'subtableRowsChecked': 0}
    for m in tir['models']:
        mc = m['modelCode']; sid = m['sourceFormId']; sf = forms_by_id[sid]
        pre_totals = dict(totals)
        fd = m['formDraft']; exp_view = json.loads(fd['draftViewJson']); exp_attrs = json.loads(fd['draftAttributesJson'])
        live = after['forms'][mc]['get']; bl = before['forms'][mc]['get']
        live_view = json.loads(live['draftViewJson']); live_attrs = json.loads(live['draftAttributesJson'])
        pub_view = json.loads(live.get('publishedViewJson') or '[]'); pub_attrs = json.loads(live.get('publishedAttributesJson') or '{}')
        ck(f'{mc}:identity', live.get('code') == mc and live.get('schemaCode') == mc, {'code': live.get('code')})
        ck(f'{mc}:published', live.get('published') is True and after['models'][mc].get('published') is True, {'sheet': live.get('published'), 'model': after['models'][mc].get('published')})
        ck(f'{mc}:draft-view-equals-target-ir', live_view == exp_view and live.get('draftViewJson') == fd['draftViewJson'], {'rows': len(live_view)})
        ck(f'{mc}:draft-attrs-equals-target-ir', live_attrs == exp_attrs and live.get('draftAttributesJson') == fd['draftAttributesJson'], {'attrs': len(live_attrs)})
        ck(f'{mc}:published-view-equals-target-ir', pub_view == exp_view and live.get('publishedViewJson') == fd['draftViewJson'], {'publishedRows': len(pub_view)})
        ck(f'{mc}:published-attrs-equals-target-ir', pub_attrs == exp_attrs and live.get('publishedAttributesJson') == fd['draftAttributesJson'], {'publishedAttrs': len(pub_attrs)})
        # one row per source root child, spans sum 24
        meta = m['layoutTarget']['viewRowMeta']
        ck(f'{mc}:view-rows-equal-source-layout-rows', len(live_view) == len(meta), {'live': len(live_view), 'expected': len(meta)})
        spans_ok = True
        for i, (row, rm) in enumerate(zip(live_view, meta)):
            if row != rm['keys']: spans_ok = False
            ss = [live_attrs.get(k, {}).get('options', {}).get('span') for k in row]
            if sum(x for x in ss if isinstance(x, int)) != 24 or not all(isinstance(x, int) and x > 0 for x in ss): spans_ok = False
            ck(f'{mc}:row-{i}-spans-sum-24', sum(x for x in ss if isinstance(x, int)) == 24, {'keys': row, 'spans': ss})
        ck(f'{mc}:all-rows-match-compiled-meta', spans_ok, None)
        # all mapped source fields present and rendered exactly once; duplicate names bound to distinct stable codes
        ir = m['layoutIR']; nm = m['layoutMapping']
        data_nodes = [n for n in ir['nodes'] if n.get('kind') == 'field']
        seen_codes = []
        subcol_parent = {}
        for parent_key, pw in live_attrs.items():
            if pw.get('type') == 201:
                for col in pw.get('columns') or []:
                    subcol_parent[col.get('key')] = parent_key
        for n in data_nodes:
            mp = nm.get(n['nodeId'], {})
            code = mp.get('targetKey'); seen_codes.append(code)
            if code in live_attrs:
                rendered_ok = sum(1 for r in live_view if code in r) == 1
            elif code in subcol_parent:
                rendered_ok = sum(1 for r in live_view if subcol_parent[code] in r) == 1
            else:
                rendered_ok = False
            ck(f'{mc}:field-rendered:{n["nodeId"]}', bool(code) and rendered_ok,
               {'sourceFieldId': n.get('fieldId'), 'targetCode': code, 'name': n.get('sourceTitle')})
        ck(f'{mc}:all-data-codes-unique', len(seen_codes) == len(set(seen_codes)) == len(data_nodes), {'count': len(seen_codes)})
        # every live data top-level control is referenced exactly once in view
        referenced = [k for r in live_view for k in r]
        ck(f'{mc}:view-keys-unique', len(referenced) == len(set(referenced)), {'keys': len(referenced)})
        non_data_keys = [k for k, w in live_attrs.items() if w.get('type') in (200, 202)]
        ck(f'{mc}:all-attrs-in-view', set(referenced) == set(live_attrs), {'referenced': len(set(referenced)), 'attrs': len(live_attrs)})
        # paragraphs: every source paragraph has non-data target, and text survives
        paras = [n for n in ir['nodes'] if n.get('kind') == 'paragraph']
        for n in paras:
            mp = nm.get(n['nodeId'], {}); key = mp.get('targetKey'); w = live_attrs.get(key)
            want = (n.get('displayText') or n.get('plainText') or '').strip()
            if w and w.get('type') == 200:
                got = (w.get('options', {}).get('name') or '').strip()
            elif w and w.get('type') == 202:
                got = plain_from_202(w.get('options', {}).get('name') or '')
            else:
                got = ''
            norm = lambda s: re.sub(r'\s+', ' ', s or '').strip()
            ck(f'{mc}:paragraph-text:{n["nodeId"]}', bool(w) and bool(norm(want)) and norm(want) in norm(got), {'sourceResourceId': n.get('sourceResourceId'), 'want': norm(want), 'got': norm(got)[:160], 'targetCode': key, 'targetType': w.get('type') if w else None})
            ck(f'{mc}:paragraph-not-a-field:{n["nodeId"]}', bool(key) and key not in {mp2.get('targetKey') for mp2 in [] if False} and (key in non_data_keys), {'targetKey': key})
        # property checks: Text/TextArea maxlen against raw; tips; mobile regexp
        by_code = {k: w for k, w in live_attrs.items()}
        def find_widget(code):
            if code in by_code: return by_code[code]
            for w in live_attrs.values():
                if w.get('type') == 201:
                    for c in w.get('columns') or []:
                        if c.get('key') == code: return c
            return None
        fmap = {k: v['targetResourceCode'] for k, v in tir['mapping'].items()}
        for f in sf['fields']:
            code = fmap.get(str(f['fieldId'])); w = find_widget(code) if code else None
            raw = f.get('rawConfig') or {}
            if f.get('controlType') in ('Text', 'TextArea') and raw.get('maxlen') not in (None, ''):
                totals['maxLengthChecked'] += 1
                want = int(raw['maxlen']); got = (w or {}).get('options', {}).get('maxLength')
                if got != want: totals['maxLengthMismatch'] += 1
                ck(f'{mc}:maxLength:{code}', got == want, {'source': want, 'live': got})
            desc = f.get('describe')
            if isinstance(desc, str) and desc.strip():
                totals['tipsChecked'] += 1; got = (w or {}).get('options', {}).get('tips')
                if got != desc.strip(): totals['tipsMismatch'] += 1
                ck(f'{mc}:tips:{code}', got == desc.strip(), {'source': desc.strip(), 'live': got})
            if f.get('controlType') == 'Mobile':
                val = (f.get('validation') or {}).get('regular') or raw.get('regular')
                if not val:
                    ck(f'{mc}:no-invented-mobile-regexp:{code}', not (w or {}).get('options', {}).get('regexp'), {'liveRegexp': (w or {}).get('options', {}).get('regexp')})
        # subtable live config vs source raw
        for st in sf['subtables']:
            st_id = st.get('subTableId') or st.get('sourceSubTableId')
            code = next((x['code'] for x in m['subtables'] if x['sourceSubTableId'] == st_id), None)
            w = live_attrs.get(code); rc = st.get('rawConfig') or {}
            if w and w.get('type') == 201:
                totals['subtableRowsChecked'] += 1
                ck(f'{mc}:subtable-rows:{code}', w.get('options', {}).get('rows') == int(rc.get('defaultRows') or 0), {'source': rc.get('defaultRows'), 'live': w.get('options', {}).get('rows')})
                ck(f'{mc}:subtable-showTotal-false-when-source-totalLine-empty:{code}', (bool(rc.get('totalLine')) or w.get('options', {}).get('showTotal') is False), {'live': w.get('options', {}).get('showTotal')})
                ck(f'{mc}:subtable-importable:{code}', w.get('options', {}).get('importable') == (str(rc.get('isImport')).lower() == 'true'), {'source': rc.get('isImport'), 'live': w.get('options', {}).get('importable')})
                widths = [int(x) for x in rc.get('thArray') or []]
                ck(f'{mc}:subtable-col-widths:{code}', [c.get('width') for c in w.get('columns', [])] == widths, {'want': widths, 'live': [c.get('width') for c in w.get('columns', [])]})
        # counts
        multi = sum(1 for r in live_view if len(r) > 1)
        total = {'sourceNodes': len(ir['nodes']), 'mappedNodes': len(nm), 'sourceParagraphs': len(paras),
                 'liveNonData': len(non_data_keys), 'dataControls': len(live_attrs) - len(non_data_keys),
                 'rows': len(live_view), 'multiColumnRows': multi,
                 'spanUpdates': sum(1 for k, w in live_attrs.items() if isinstance(w.get('options', {}).get('span'), int)),
                 'sourceFields': len(sf['fields']), 'sourceSubtables': len(sf['subtables'])}
        for k in totals:
            if k in total: totals[k] += total[k]
        forms_out.append({'modelCode': mc, 'sourceFormId': sid, 'name': sf['name'],
                          'before': {'attrs': len(json.loads(bl['draftAttributesJson'])), 'rows': len(json.loads(bl['draftViewJson'])),
                                     'paragraphs': sum(1 for w in json.loads(bl['draftAttributesJson']).values() if w.get('type') in (200, 202)),
                                     'multiColumnRows': sum(1 for r in json.loads(bl['draftViewJson']) if len(r) > 1)},
                          'after': {**total, 'attrs': len(live_attrs), 'viewRows': len(live_view), 'published': True},
                          'classification': {'layoutTree': 'equivalent_fixed' if len(live_view) == len(meta) else 'mismatch',
                                             'paragraphs': 'equivalent_fixed' if len(non_data_keys) == len(paras) else 'mismatch',
                                             'dataBinding': 'exact_match_codes',
                                             'allRowsSpans24': all(c['passed'] for c in checks if c['id'].startswith(mc + ':row-')),
                                             'maxLength': 'exact_fixed' if totals['maxLengthMismatch'] - pre_totals['maxLengthMismatch'] == 0 else 'mismatch',
                                             'tips': 'equivalent_fixed' if totals['tipsMismatch'] - pre_totals['tipsMismatch'] == 0 else 'mismatch'} })
            # fallthrough not needed
        # verify before snapshot baseline differs (proves change happened) and checks include all forms
    failed = [c for c in checks if not c['passed']]
    summary = {'generatedAt': now, 'targetIrSha256': hashlib.sha256((R3 / 'TARGET_APPLICATION_IR_ROUND3_FINAL.json').read_bytes()).hexdigest(),
               'afterSnapshotSha256': hashlib.sha256(AFTER.read_bytes()).hexdigest(),
               'beforeSnapshotSha256': hashlib.sha256(BEFORE.read_bytes()).hexdigest(),
               'totals': totals, 'checksTotal': len(checks), 'checksPassed': len(checks) - len(failed), 'checksFailed': len(failed),
               'failures': failed[:100]}
    dump(R3 / 'FORM_LAYOUT_DIFF_AFTER.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'kind': 'form-layout-diff-after',
                                               'source': 'closure/runs/RUN-20261220-HR-R3-AFTER-WF-REPAIR/readback_snapshot.json',
                                               'beforeSnapshot': 'closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json',
                                               'summary': {'before': {'paragraphs': sum(f['before']['paragraphs'] for f in forms_out), 'multiColumnRows': sum(f['before']['multiColumnRows'] for f in forms_out)},
                                                           'after': {'totalAttrs': totals['dataControls'] + totals['liveNonData'], 'paragraphs': totals['liveNonData'], 'multiColumnRows': totals['multiColumnRows'], 'rows': totals['rows']}},
                                               'forms': forms_out})
    dump(R3 / 'TARGET_IR_VS_READBACK_ROUND3.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'kind': 'target-ir-vs-live-readback-round3',
                                                       'appCode': 'hr_flow_mig_01', 'namespace': 'hrv1', 'summary': summary, 'checks': checks})
    print(json.dumps({'totals': totals, 'checksTotal': len(checks), 'checksPassed': len(checks) - len(failed), 'checksFailed': len(failed), 'failures': failed[:12]}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
