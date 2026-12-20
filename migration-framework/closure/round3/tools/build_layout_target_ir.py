#!/usr/bin/env python3
"""Round 3: rebuild Target IR form drafts from the full source layout tree.

Reads the frozen read-only baseline target (draft widgets) and the frozen source raw
preview/fields documents, runs the generic layouts module for every form, and emits a
new Target IR plus source-layout inventory / mapping / before-diff artifacts.

No network calls. No platform writes. Existing data widgets are reused by target
code; only layout spans, control ordering and explicitly mapped display controls are
changed. Also maps the three non-empty source `describe` help texts to target `tips`.
"""
from __future__ import annotations
import copy, datetime, hashlib, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[3]  # migration-framework
WORKSPACE = ROOT.parent
ROUND3 = ROOT / 'closure' / 'round3'
sys.path.insert(0, str(ROOT / 'src'))
from eteams_to_cloudpivot.layouts import extract_source_layout, compile_target_layout
from eteams_to_cloudpivot.core.jsonutil import plan_sha  # noqa: F401
from eteams_to_cloudpivot.builders.field_normalizations import (
    apply_field_normalizations, apply_subtable_normalizations)


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))


def dump(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


def sha_file(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def main():
    now = datetime.datetime.now().astimezone().isoformat()
    archive = ROUND3 / 'archive'
    archive.mkdir(parents=True, exist_ok=True)
    pre_path = ROOT / 'closure' / 'TARGET_APPLICATION_IR.json'
    pre_archive = archive / 'TARGET_APPLICATION_IR_PRE_LAYOUT.json'
    if not pre_archive.exists():
        pre_archive.write_bytes(pre_path.read_bytes())
    pre_sha = sha_file(pre_archive)

    tir = load(pre_archive)
    snapshot = load(ROOT / 'closure' / 'SOURCE_APPLICATION_SNAPSHOT.json')
    baseline = load(ROOT / 'closure' / 'runs' / 'RUN-20261220-HR-R3-BASELINE' / 'readback_snapshot.json')
    forms_by_id = {f['sourceFormId']: f for f in snapshot['forms']}
    map_by_source = tir['mapping']

    source_inventory = []
    layout_mapping = []
    layout_diff_before = []
    models_out = []
    errors = []

    for model in tir['models']:
        mc = model['modelCode']
        sid = model['sourceFormId']
        sf = forms_by_id[sid]
        rawdir = WORKSPACE / 'eteams-form-export' / 'raw' / 'forms' / 'workflow' / sid
        preview_doc = load(rawdir / 'preview.json')
        fields_doc = load(rawdir / 'fields.json')
        ir = extract_source_layout(preview_doc, fields_doc)
        live_sheet = baseline['forms'][mc]['get']
        live_attrs = json.loads(live_sheet['draftAttributesJson'])
        live_view = json.loads(live_sheet['draftViewJson'])
        fmap = {k: v['targetResourceCode'] for k, v in map_by_source.items()}
        submap = {s['sourceSubTableId']: s['code'] for s in model['subtables']}
        out = compile_target_layout(ir, model_code=mc, field_code_by_source_id=fmap,
                                    target_field_controls=live_attrs,
                                    subtable_code_by_source_table_id=submap)
        # data-driven post-layout normalizations: raw maxlen/describe/mobile regexp and subtable rows/widths
        attrs = out['draftAttributes']
        f_norm = apply_field_normalizations(attrs, sf['fields'], fmap)
        attrs = f_norm['widgets']
        s_norm = apply_subtable_normalizations(attrs, sf['subtables'], submap)
        attrs = s_norm['widgets']
        out['draftAttributes'] = attrs
        out['draftAttributesJson'] = json.dumps(attrs, ensure_ascii=False, separators=(',', ':'))
        out['leadPostprocessing'] = {
            'fieldNormalizationChanges': f_norm['changes'],
            'fieldNormalizationIssues': f_norm['issues'],
            'maxLengthSchemaResiduals': f_norm['maxLengthResiduals'],
            'subtableNormalizationChanges': s_norm['changes'],
            'subtableNormalizationIssues': s_norm['issues'],
            'note': 'A2 generic layout compiler output plus generic builders.field_normalizations: raw maxlen→maxLength, describe→tips, remove invented Mobile regexp when source lacks one, subtable defaultRows/totalLine/isImport/thArray mappings. Every change is recorded above.'}
        out['fingerprintSha256AfterPostprocess'] = hashlib.sha256(
            (mc + '\n' + out['draftAttributesJson'] + '\n' + out['draftViewJson']).encode('utf-8')).hexdigest()

        model2 = copy.deepcopy(model)
        model2['formDraft'] = {
            'draftAttributesJson': out['draftAttributesJson'],
            'draftViewJson': out['draftViewJson'],
        }
        model2['layoutIR'] = ir
        summary = {k: copy.deepcopy(v) for k, v in out.items()
                   if k not in ('draftAttributes', 'draftAttributesJson', 'draftViewJson')}
        model2['layoutTarget'] = summary
        model2['layoutMapping'] = out['nodeMapping']
        # Flat final control list in rendered layout order (data + non-data).
        flat = []
        for ri, row in enumerate(out['draftView']):
            for key in row:
                w = attrs[key]
                o = w.get('options', {})
                flat.append({'targetCode': key, 'type': w.get('type'), 'name': o.get('name'),
                             'span': o.get('span'), 'rowIndex': ri,
                             'isDataControl': w.get('type') not in (200, 202, 497, 498, 499, 500)})
        model2['topLevelControls'] = [x for x in flat if x['isDataControl']]
        model2['finalLayoutControls'] = flat
        models_out.append(model2)

        source_inventory.append({
            'modelCode': mc, 'sourceFormId': sid, 'name': sf['name'],
            'rawPreview': str(rawdir / 'preview.json'), 'rawFields': str(rawdir / 'fields.json'),
            'previewSha256': sha_file(rawdir / 'preview.json'), 'fieldsSha256': sha_file(rawdir / 'fields.json'),
            'layoutIR': ir})
        layout_mapping.append({'modelCode': mc, 'sourceFormId': sid, 'layoutMapping': out['nodeMapping'],
                               'viewRowMeta': out['viewRowMeta'], 'coverage': out['coverage'],
                               'validation': out['validation']})

        # before diff: rows are flat single key and paragraphs/group/span semantics missing
        missing_paragraphs = [n for n in ir['nodes'] if n.get('kind') == 'paragraph']
        multi_rows = [m for m in out['viewRowMeta'] if m['columnCount'] > 1]
        before_rows = [{'rowIndex': i, 'keys': r, 'spans': [live_attrs.get(k, {}).get('options', {}).get('span') for k in r]}
                       for i, r in enumerate(live_view)]
        layout_diff_before.append({
            'modelCode': mc, 'sourceFormId': sid,
            'sourceCounts': ir.get('counts'),
            'before': {'draftAttributes': len(live_attrs), 'draftViewRows': len(live_view),
                       'paragraphControls': sum(1 for w in live_attrs.values() if w.get('type') in (200, 202)),
                       'dataControls': sum(1 for w in live_attrs.values() if w.get('type') not in (200, 202)),
                       'rows': before_rows},
            'afterExpected': {'draftAttributes': len(attrs), 'draftViewRows': len(out['draftView']),
                              'paragraphControls': sum(1 for w in attrs.values() if w.get('type') in (200, 202)),
                              'dataControls': sum(1 for w in attrs.values() if w.get('type') not in (200, 202)),
                              'multiColumnRowsExpected': len(multi_rows),
                              'nonDataControls': [{'key': k, 'type': w.get('type'), 'name': w.get('options', {}).get('name')}
                                                  for k, w in attrs.items() if w.get('type') in (200, 202)]},
            'beforeMissingParagraphCount': len(missing_paragraphs),
            'beforeMissingParagraphSourceIds': [n.get('sourceId') or n.get('nodeId') for n in missing_paragraphs],
            'classification': {'layout': 'missing (before)' if len(live_attrs) != len(attrs) else 'check',
                               'rowOrder': 'missing_multi_column_rows' if not any(len(r) > 1 for r in live_view) else 'present'},
            'evidence': ['closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json', str(rawdir / 'preview.json')]
        })

    tir2 = copy.deepcopy(tir)
    tir2['generatedAt'] = now
    tir2['generator'] = 'closure/round3/tools/build_layout_target_ir.py + eteams_to_cloudpivot.layouts'
    tir2['kind'] = 'target.application.ir.round3'
    tir2['models'] = models_out
    tir2['layoutMigration'] = {
        'sourceFingerprintSha256': snapshot['fingerprint']['sha256'],
        'preLayoutTargetIrSha256': pre_sha,
        'sourceRawReconciledAt': now,
        'targetLiveBaselineSha256': sha_file(ROOT / 'closure' / 'runs' / 'RUN-20261220-HR-R3-BASELINE' / 'readback_snapshot.json'),
        'notes': [
            'Source layout extracted from raw preview.json + fields.json for all five forms; fields.json contains 5 orphan legacy field entries on onboard that are NOT placed in preview tree (kept in audit, not migrated as active controls).',
            'Target data widgets are copied from fresh baseline; layout compiler only sets options.span and appends native non-data controls (200 Group Title, 202 Description). Existing workflow/schema are unchanged.',
            'Source describe help text on 3 transfer fields mapped to target tips (reported in leadPostprocessing).'
        ],
        'validation': {'compileErrors': errors}
    }
    tir2['validation'] = {**tir.get('validation', {}), 'status': 'target_ir_round3_layout_compiled',
                          'layoutCompileErrors': errors}
    if errors:
        raise SystemExit('layout build errors: ' + '; '.join(errors))

    new_tir_path = ROUND3 / 'TARGET_APPLICATION_IR_ROUND3.json'
    dump(new_tir_path, tir2)
    dump(ROUND3 / 'FORM_LAYOUT_SOURCE_INVENTORY.json', {
        'schemaVersion': '1.0.0', 'generatedAt': now,
        'sourceFingerprintSha256': snapshot['fingerprint']['sha256'],
        'counts': {x['modelCode']: x['layoutIR'].get('counts') for x in source_inventory},
        'forms': source_inventory})
    dump(ROUND3 / 'FORM_LAYOUT_MAPPING.json', {
        'schemaVersion': '1.0.0', 'generatedAt': now,
        'mappingPolicy': 'one row per source layout node; target key/type/span/row recorded; see layouts module docs',
        'forms': layout_mapping})
    dump(ROUND3 / 'FORM_LAYOUT_DIFF_BEFORE.json', {
        'schemaVersion': '1.0.0', 'generatedAt': now,
        'targetLiveBaseline': 'closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json',
        'summary': {'forms': len(layout_diff_before),
                    'sourceParagraphs': sum(x['sourceCounts']['paragraphs'] for x in layout_diff_before),
                    'targetBeforeParagraphs': sum(x['before']['paragraphControls'] for x in layout_diff_before),
                    'targetAfterParagraphs': sum(x['afterExpected']['paragraphControls'] for x in layout_diff_before),
                    'targetBeforeDataControls': sum(x['before']['dataControls'] for x in layout_diff_before),
                    'targetBeforeMultiColumnRows': sum(sum(1 for r in x['before']['rows'] if len(r['keys']) > 1) for x in layout_diff_before),
                    'targetExpectedMultiColumnRows': sum(x['afterExpected']['multiColumnRowsExpected'] for x in layout_diff_before)},
        'forms': layout_diff_before})
    summary = {'generatedAt': now, 'targetIrPath': str(new_tir_path.relative_to(ROOT)).replace('\\', '/'),
               'targetIrSha256': sha_file(new_tir_path), 'preLayoutTargetIrSha256': pre_sha,
               'models': [{'modelCode': m['modelCode'], 'draftAttributes': len(m['layoutTarget']['draftAttributes']) if 'draftAttributes' in m['layoutTarget'] else len(m['finalLayoutControls']),
                           'viewRows': len(json.loads(m['formDraft']['draftViewJson'])),
                           'nonDataControls': len([x for x in m['finalLayoutControls'] if not x['isDataControl']]),
                           'multiColumnRows': len([r for r in m['layoutTarget']['viewRowMeta'] if r['columnCount'] > 1])} for m in models_out]}
    dump(ROUND3 / 'FORM_LAYOUT_BUILD_SUMMARY.json', summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
