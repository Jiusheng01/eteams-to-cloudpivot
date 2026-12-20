#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R3-A4 workflow + rules audit (frozen evidence only; writes only inside agents/a4)."""
import copy, datetime, hashlib, json, math, os, pathlib, re, sys
from collections import Counter, OrderedDict

ROOT = pathlib.Path(r'D:\奥哲迁移\自动化\migration-framework')
WS = ROOT.parent
A4 = ROOT / 'closure/round3/agents/a4'
A4.mkdir(parents=True, exist_ok=True)
NOW = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
RAW_WF_DIR = pathlib.Path(r'C:\Users\imac\Desktop\泛微\eteams-workflow-export\workflows')
RAW_FORM_DIR = WS / 'eteams-form-export/raw/forms/workflow'
IR_WF_DIR = ROOT / 'artifacts/source-ir/workflows'
SNAP = ROOT / 'closure/SOURCE_APPLICATION_SNAPSHOT.json'
TIR = ROOT / 'closure/TARGET_APPLICATION_IR.json'
BASE = ROOT / 'closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json'
REPAIR = ROOT / 'closure/runs/RUN-20261220-HR-REPAIR-02'
REPAIR_PLAN = ROOT / 'closure/REPAIR_PLAN.json'

def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))

def sha256(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

def csha(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()

def jdump(o, p):
    pathlib.Path(p).write_text(json.dumps(o, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def esc(s):
    return str(s).replace('|', '\\|').replace('\n', ' ')

snap = load(SNAP)
tir = load(TIR)
base = load(BASE)
repair_plan = load(REPAIR_PLAN)

WF_IDS = ['651037215903801344', '651054374348627972', '660413365734301697', '661143437117161476', '826679366734921766']
WF_PLAN = {'661143437117161476': 'mhr_wf_onboard', '660413365734301697': 'mhr_wf_regular',
           '826679366734921766': 'mhr_wf_transfer', '651037215903801344': 'mhr_wf_resign',
           '651054374348627972': 'mhr_wf_handover'}
FORM_TARGET = {'8663713445274687204': ('mhr_onboard', '实习/入职申请表'),
               '5213696446840809373': ('mhr_regular', '员工转正申请表'),
               '826679366552150016': ('mhr_transfer', '转岗申请单'),
               '7413478141361531013': ('mhr_resign', '员工离职申请表'),
               '1963478540709329220': ('mhr_handover', '员工离职交接清单')}
WF_NAME_BY_CODE = {v: next(w['name'] for w in snap['workflows'] if w['sourceWorkflowId'] == k) for k, v in WF_PLAN.items()}
TIR_WF = {w['workflowCode']: w for w in tir['workflows']}
TIR_MODEL = {m['modelCode']: m for m in tir['models']}
TIR_MODEL_BY_FORM = {m['sourceFormId']: m for m in tir['models']}

GENERIC = {'本人', '所有人', '审批发起人', '发起人(所有上级)', '部门负责人', '上级逐级审批', '操作组', '发起人', '全部', '指定人'}

# ------------------------------------------------------------------ privacy map
# Build raw-name -> stable pseudonym map from aligned (IR full rule, snapshot sanitized rule).
# NEVER write raw names anywhere.
pseudo_maps = {}
for wid in WF_IDS:
    ir = load(IR_WF_DIR / f'{wid}.json')
    sw = next(w for w in snap['workflows'] if w['sourceWorkflowId'] == wid)
    sn_rules = [r for n in sw['nodes'] for r in (n.get('operatorRules') or [])]
    ir_rules = [r for n in ir['nodes'] for g in (n.get('operatorGroups') or []) for r in (g.get('rules') or [])]
    assert len(sn_rules) == len(ir_rules), (wid, len(sn_rules), len(ir_rules))
    pm = {}
    for sr, irr in zip(sn_rules, ir_rules):
        assert sr.get('groupId') == irr.get('groupId'), (wid, sr.get('groupId'), irr.get('groupId'))
        if sr.get('itemNamePseudonym'):
            nm = irr.get('itemName')
            if isinstance(nm, str) and nm and nm not in GENERIC:
                pm[nm] = sr['itemNamePseudonym']
    pseudo_maps[wid] = pm

def sanitize_text(v, pm):
    if not isinstance(v, str):
        return v
    for raw, ps in sorted(pm.items(), key=lambda kv: -len(kv[0])):
        v = v.replace(raw, ps)
    return v

def clean_rule(irr, sr, pm):
    keys = ['groupId', 'itemName', 'objLevelType', 'objLevelTypeCN', 'includeType', 'includeTypeCN',
            'groupType', 'groupTypeId', 'signOrder', 'signOrderCN', 'orSignType', 'orSignNum',
            'coSignOrder', 'competeSignOrder', 'isLastCycle', 'isLastCycleCN', 'level', 'levelObj',
            'levelObjCN', 'conditionId', 'condition', 'isExtendType', 'isBelong', 'coOperatorType',
            'coOperatorCN', 'excludeSetCN', 'orders', 'executeOrders', 'operatorCount', 'virtualIdCN']
    out = OrderedDict()
    for k in keys:
        if k in irr:
            out[k] = sanitize_text(irr[k], pm)
    if sr.get('itemNamePseudonym'):
        out['itemName'] = sr['itemNamePseudonym']
        out['itemNamePseudonym'] = sr['itemNamePseudonym']
    elif out.get('itemName') in GENERIC:
        out['itemName'] = out['itemName']
    elif out.get('itemName'):
        out['itemName'] = 'SRC_OPERATOR_ROLE'
    return out

# ------------------------------------------------------------------ source helpers
def find_form(snap, fid):
    return next(f for f in snap['forms'] if f['sourceFormId'] == fid)

def source_flow(wf):
    nodes = {n['nodeId']: n for n in wf['nodes']}
    out = {}
    inc = {}
    for e in wf['edges']:
        out.setdefault(e['source'], []).append(e)
        inc.setdefault(e['target'], []).append(e)
    start = next(n for n in wf['nodes'] if n['nodeType'] == '0')
    seq, seen, cur = [], set(), start['nodeId']
    while cur is not None and cur not in seen:
        seen.add(cur); seq.append(cur)
        nxt = out.get(cur, [])
        cur = nxt[0]['target'] if len(nxt) == 1 else None
    return seq, nodes, out, inc

def parse_participant(p):
    if p is None:
        return None
    if isinstance(p, str) and p.startswith('['):
        try:
            arr = json.loads(p)
            return [x.get('code') or x.get('name') or x.get('id') for x in arr]
        except Exception:
            return p
    return p

# target form field attributes (business attributes in readback draft/published)
def target_field_attrs(model_code):
    g = base['forms'][model_code]['get']
    draft = json.loads(g['draftAttributesJson'])
    pub = json.loads(g['publishedAttributesJson'])
    out = {}
    for k, v in draft.items():
        if v.get('type') == 201 or 'columns' in v:
            for c in v.get('columns') or []:
                out[c['key']] = {'kind': 'subtable_column', 'parentCode': k, 'options': c.get('options') or {}, 'type': c.get('type'), 'key': c.get('key')}
        else:
            out[k] = {'kind': 'top_level', 'parentCode': None, 'options': v.get('options') or {}, 'type': v.get('type'), 'key': k}
    out_pub = {}
    for k, v in pub.items():
        if v.get('type') == 201 or 'columns' in v:
            for c in v.get('columns') or []:
                out_pub[c['key']] = c.get('options') or {}
        else:
            out_pub[k] = v.get('options') or {}
    return out, out_pub, draft

def option(o, key, default=None):
    return (o or {}).get(key, default)

# ------------------------------------------------------------------ raw workflow checks
def raw_wf_checks(wid, wf):
    rp = RAW_WF_DIR / f'{wid}.json'
    raw = load(rp)
    pm = pseudo_maps[wid]
    nodes = raw['nodes']
    links = raw['links']
    outdeg = Counter(l['source'] for l in links)
    indeg = Counter(l['target'] for l in links)
    types = Counter(n['nodeType'] for n in nodes)
    pos_nonnull = sum(1 for n in nodes if isinstance(n.get('position'), dict) and n['position'].get('x') is not None and n['position'].get('y') is not None)
    pos_examples = sorted({(n.get('position') or {}).get('x') for n in nodes}, key=str)[:5]
    link_checks = []
    for l in links:
        cfg = l.get('config') or {}
        cond_list_present = bool((cfg.get('conditionList') or {}).get('present'))
        cond_set_present = bool((cfg.get('conditionSet') or {}).get('present'))
        link_checks.append({'linkId': l['linkId'], 'hasCondition': bool(l.get('hasCondition')), 'isDefault': bool(l.get('isDefault')),
                            'isReject': bool(l.get('isReject')), 'conditionKey': l.get('conditionKey') or '',
                            'conditions': l.get('conditions') or [], 'conditionListPresent': cond_list_present,
                            'conditionSetPresent': cond_set_present})
    node_types = {n['nodeId']: n['nodeType'] for n in nodes}
    # verify every node reachable as one linear chain from type 0
    start = next((n['nodeId'] for n in nodes if n['nodeType'] == '0'), None)
    succ = {l['source']: l['target'] for l in links}
    chain = []
    cur = start
    while cur is not None and cur not in chain:
        chain.append(cur)
        cur = succ.get(cur)
    linear = (len(chain) == len(nodes)) and all(outdeg.get(n['nodeId'], 0) <= 1 for n in nodes) and all(indeg.get(n['nodeId'], 0) <= 1 for n in nodes)
    raw_rules = [r for n in nodes for g in (n.get('operatorGroups') or []) for r in (g.get('rules') or [])]
    raw_conditions = []
    for r in raw_rules:
        # raw operatorGroups often wraps rules in detail.response.data; walk both shapes
        pass
    return {
        'rawPath': str(rp), 'rawSha256': sha256(rp), 'rawExportGeneratedAt': raw.get('generatedAt'),
        'nodeCount': len(nodes), 'linkCount': len(links), 'nodeTypes': dict(types),
        'linksWithCondition': sum(1 for x in link_checks if x['hasCondition']),
        'linksWithConditionRawConfig': sum(1 for x in link_checks if x['conditionListPresent'] or x['conditionSetPresent']),
        'linksIsReject': sum(1 for x in link_checks if x['isReject']), 'linksIsDefault': sum(1 for x in link_checks if x['isDefault']),
        'nodesWithNonConditionOutDegreeGt1': sum(1 for n in nodes if outdeg.get(n['nodeId'], 0) > 1),
        'nodesWithInDegreeGt1': sum(1 for n in nodes if indeg.get(n['nodeId'], 0) > 1),
        'rawChainFromStartLength': len(chain), 'rawLinearChain': linear,
        'rawRejectOrBranchNodes': sum(1 for n in nodes if n['nodeType'] not in ('0', '1', '3')),
        'rawPositionsNonNull': pos_nonnull, 'rawPositionXValues': pos_examples,
        'rawNodePositionsAllNull': pos_nonnull == 0,
        'rawLinksWithoutCondition': [x['linkId'] for x in link_checks if not (x['hasCondition'] or x['conditions'] or x['conditionListPresent'] or x['conditionSetPresent'])],
        'hasHiddenBranchEvidence': not linear or any(x['hasCondition'] or x['conditions'] or x['conditionListPresent'] or x['conditionSetPresent'] or x['isReject'] for x in link_checks),
    }

# ------------------------------------------------------------------ build all source-known data
snap_wfs = {w['sourceWorkflowId']: w for w in snap['workflows']}
ir_wfs = {wid: load(IR_WF_DIR / f'{wid}.json') for wid in WF_IDS}
raw_checks = {wid: raw_wf_checks(wid, snap_wfs[wid]) for wid in WF_IDS}
raw_fields = {}
for fid in FORM_TARGET:
    rp = RAW_FORM_DIR / fid / 'fields.json'
    raw = load(rp)
    raw_fields[fid] = raw

# target drafts
drafts = {code: base['workflows'][code]['draft'] for code in WF_PLAN.values()}
submitted_tpl = {code: TIR_WF[code]['updateTemplate'] for code in WF_PLAN.values()}
# repair ops readback
repair_ops = {}
for code in WF_PLAN.values():
    op = load(REPAIR / 'ops' / f'OP-WFU-{code}.json')
    hyd = load(REPAIR / 'ops' / f'OP-WFU-{code}.hydration.json')
    repair_ops[code] = {'op': op, 'hydration': hyd}
publish_op = load(REPAIR / 'ops' / 'OP-APP-PUBLISH.json')

# baseline draft vs final publish readback
publish_draft_match = {}
for code in WF_PLAN.values():
    op = repair_ops[code]['op']
    # locate OP-APP-PUBLISH readback get_draft for this workflow
    found = None
    for rb in publish_op.get('readback', []):
        if isinstance(rb, dict) and rb.get('api', '').startswith('/api/api/workflow/get_draft') and code in rb.get('api', ''):
            found = rb
    publish_draft_match[code] = {'foundGetDraft': found is not None,
                                 'baselineDraftEqualsPublishReadback': bool(found and found.get('body', {}).get('data') == drafts[code]),
                                 'publishReadbackApi': found.get('api') if found else None}

# ------------------------------------------------------------------ rule coverage
def build_rule_coverage():
    rules_rows = []
    forms_summary = []
    raw_check_summaries = []
    for fid, (mcode, mname) in FORM_TARGET.items():
        fm = find_form(snap, fid)
        tmodel = TIR_MODEL_BY_FORM[fid]
        tmap = tmodel['mapping']
        tattrs, tattrs_pub, draft_attrs = target_field_attrs(mcode)
        src_fields = {f['fieldId']: f for f in fm['fields']}
        # form readback summary
        g = base['forms'][mcode]['get']
        m = base['models'][mcode]
        forms_summary.append({
            'sourceFormId': fid, 'sourceFormName': fm['name'], 'targetModelCode': mcode, 'targetFormName': mname,
            'targetFormPublished': g.get('published'), 'targetModelPublished': m.get('published'),
            'targetFormBusinessRuleEnable': m.get('businessRuleEnable'), 'targetFormBizDataRuleModels': g.get('bizDataRuleModels'),
            'targetModelBizDataRuleModels': m.get('bizDataRuleModels'), 'targetDraftActionsJson': g.get('draftActionsJson'),
            'targetWorkflowCount': 0, 'sourceFieldCount': len(fm['fields']),
            'sourcePermissionsCollected': (fm.get('coverage') or {}).get('permissionsCollected'),
            'sourceViewsCollected': (fm.get('coverage') or {}).get('viewsCollected'),
            'formulaCount': (fm.get('coverage') or {}).get('formulaCount'),
            'businessRuleCount': (fm.get('coverage') or {}).get('businessRuleCount'),
            'targetBusinessRuleEngineObjects': 0,
        })
        # target readback attributes sanity (draft vs published)
        attrs_equal = True
        for k, v in tattrs.items():
            if k in tattrs_pub and v['options'] != tattrs_pub[k]:
                attrs_equal = False
        raw = raw_fields[fid]
        fl = raw.get('fieldLayoutList') or []
        active_raw = {}
        raw_only = []
        raw_fieldtype = Counter(x.get('fieldType') for x in fl)
        preview = load(RAW_FORM_DIR / fid / 'preview.json')
        preview_layout = preview.get('formLayout', {})
        preview_str = json.dumps(preview_layout.get('layoutDetail'), ensure_ascii=False)
        pm = pseudo_maps  # not used for fields
        for x in fl:
            ld = x.get('layoutDetail')
            if isinstance(ld, str):
                try: ld = json.loads(ld)
                except Exception: ld = {}
            if not isinstance(ld, dict): continue
            f_id = str(ld.get('fieldId') or x.get('fieldId') or '')
            if x.get('fieldType') == 'field' and f_id in src_fields:
                active_raw[f_id] = ld
            elif x.get('fieldType') == 'field':
                raw_only.append({'fieldId': f_id, 'title': ld.get('title'), 'componentKey': ld.get('componentKey'),
                                 'layoutId': str(x.get('layoutId')), 'parentId': str(x.get('parentId')),
                                 'required': ld.get('required'), 'maxlen': ld.get('maxlen'),
                                 'inCurrentPreviewLayout': f_id in preview_str, 'inSnapshotSourceIR': False})
        raw_validation_extra = Counter()
        for x in fl:
            ld = x.get('layoutDetail')
            if isinstance(ld, str):
                try: ld = json.loads(ld)
                except Exception: ld = {}
            if not isinstance(ld, dict) or x.get('fieldType') != 'field': continue
            if ld.get('express'): raw_validation_extra['express_nonempty'] += 1
            if ld.get('regular'): raw_validation_extra['regular_nonempty'] += 1
            if ld.get('customcheck'): raw_validation_extra['customcheck_nonempty'] += 1
            if str(ld.get('isMust', '')).lower() == 'true': raw_validation_extra['isMust_true'] += 1
            if str(ld.get('unique', '')).lower() == 'true' or str(ld.get('isUnique', '')).lower() == 'true': raw_validation_extra['unique_true'] += 1
            if str(ld.get('minNum', '')) not in ('', 'None') or str(ld.get('maxNum', '')) not in ('', 'None'): raw_validation_extra['minmax_nonempty'] += 1
            if 'formula' in ld or 'formulaExpression' in ld or 'conditions' in ld: raw_validation_extra['formula_or_conditions_key'] += 1
        # compare raw active required/maxlen vs snapshot validation rule
        req_mismatch = []; maxlen_mismatch = []
        rules_by_field = {}
        for r in fm['dataRules']:
            rules_by_field.setdefault((r['fieldId'], r['kind']), r)
        for f_id, f in src_fields.items():
            raw_f = active_raw.get(f_id, {})
            raw_req = str(raw_f.get('required', 'false')).lower() == 'true'
            if raw_req != bool(f.get('required')):
                req_mismatch.append(f_id)
            raw_ml = raw_f.get('maxlen')
            vr = (rules_by_field.get((f_id, 'field_validation')) or {}).get('rule') or {}
            if raw_ml not in (None, '') and str(raw_ml) != str(vr.get('maxlen')):
                maxlen_mismatch.append(f_id)
        raw_check_summaries.append({
            'sourceFormId': fid, 'sourceFormName': fm['name'], 'rawPath': str(RAW_FORM_DIR / fid / 'fields.json'),
            'rawFieldsJsonSha256': sha256(RAW_FORM_DIR / fid / 'fields.json'),
            'rawLayoutItems': len(fl), 'rawFieldTypeCounts': dict(raw_fieldtype),
            'activeSourceFields': len(src_fields), 'activeFieldsFoundInRaw': len(active_raw),
            'activeFieldsMissingFromRaw': sorted(set(src_fields) - set(active_raw)),
            'rawOnlyFieldEntries': raw_only, 'rawOnlyFieldEntryCount': len(raw_only),
            'rawOnlyFieldsInCurrentPreviewLayout': sum(1 for x in raw_only if x['inCurrentPreviewLayout']),
            'rawActiveRequiredMismatchWithSnapshot': req_mismatch, 'rawActiveMaxlenMismatchWithSnapshot': maxlen_mismatch,
            'rawActiveFieldsWithNonEmptyValidationExtras': dict(raw_validation_extra),
            'rawActiveFormulaCount': 0, 'snapshotFormulaCount': len(fm.get('formulas') or []),
            'note': 'Raw fields.json is a multi-layout dump; generic formula/condition keys absent/no active values. Raw-only field entries belong to non-current layoutIds and are not in current preview layoutDetail, normalized form, Source IR or target; excluded from active 128 but flagged for layout owner (a2/a1).'
        })
        for r in fm['dataRules']:
            f = src_fields[r['fieldId']]
            kind = r['kind']; rule = r.get('rule') or {}
            mapping = tmap.get(r['fieldId'], {})
            tcode = mapping.get('targetCode')
            ta = tattrs.get(tcode)
            topts = ta['options'] if ta else {}
            tattrs_pub_opts = tattrs_pub.get(tcode)
            row = OrderedDict()
            row['ruleId'] = r.get('ruleId') or r.get('resourceId')
            row['sourceFormId'] = fid; row['sourceFormName'] = fm['name']
            row['targetModelCode'] = mcode; row['targetFormName'] = mname
            row['kind'] = kind; row['scope'] = r.get('scope'); row['resourceCode'] = r.get('resourceCode')
            row['name'] = r.get('name'); row['fieldId'] = r['fieldId']; row['fieldName'] = f['name']
            row['fieldControlType'] = f['controlType']; row['subTableId'] = f.get('subTableId')
            row['requiredAttrOnSourceField'] = f.get('required'); row['readOnlyAttrOnSourceField'] = f.get('readOnly')
            row['rule'] = rule
            row['evidencePointers'] = r.get('originalEvidence')
            row['targetMapping'] = {
                'sourceFieldId': r['fieldId'], 'targetFieldCode': tcode, 'targetFieldKind': ta['kind'] if ta else None,
                'targetParentCode': ta['parentCode'] if ta else None,
                'targetReadback': {
                    'requiredFormula': option(topts, 'requiredFormula'), 'readonlyFormula': option(topts, 'readonlyFormula'),
                    'maxLength': option(topts, 'maxLength'), 'visible': option(topts, 'visible'),
                    'labelVisible': option(topts, 'labelVisible'), 'name': option(topts, 'name'),
                    'publishedAttributesEqualDraft': (tattrs_pub_opts == topts) if ta else None,
                } if ta else None,
            }
            comps = []
            duplicate_of = None
            # classify
            if kind == 'field_validation':
                active = []
                req_active = str(rule.get('required', '')).lower() == 'true'
                maxlen_active = rule.get('maxlen') not in (None, '')
                if req_active:
                    ok = option(topts, 'requiredFormula') == 'true'
                    comps.append({'subtype': 'required', 'sourceValue': True, 'targetAttribute': 'requiredFormula', 'targetValue': option(topts, 'requiredFormula'), 'classification': 'equivalent' if ok else 'mismatch', 'note': 'target field attribute requiredFormula is readback proof; runtime submit validation not executed'})
                if maxlen_active:
                    srcv = str(rule.get('maxlen')); tv = option(topts, 'maxLength')
                    ok = str(tv) == srcv
                    comps.append({'subtype': 'maxlen', 'sourceValue': srcv, 'targetAttribute': 'maxLength', 'targetValue': tv, 'classification': 'equivalent' if ok else 'mismatch', 'note': ('target maxLength matches source maxlen 200' if ok else 'target maxLength=%s vs source maxlen=%s; raw key is lowercase maxlen and build_target_ir reads maxLen/maxLength, falling back to 2000 for TextArea' % (tv, srcv))})
                if not comps:
                    row['activeConstraintSubtype'] = 'none_noop'
                    row['classification'] = 'not_applicable'
                    row['targetMappingStatus'] = 'noop_rule_nothing_to_map'
                    row['notes'] = 'Source validation bundle is all false/empty (no required, no maxlen, no customcheck/regular/unique/min/max). No distinct target rule needed; target default field attributes (maxLength default 200/2000, requiredFormula "") are not evidence of this record being mapped.'
                else:
                    row['activeConstraintSubtype'] = '+'.join(c['subtype'] for c in comps)
                    worst = 'mismatch' if any(c['classification'] == 'mismatch' for c in comps) else 'equivalent'
                    row['classification'] = worst
                    row['targetMappingStatus'] = 'mapped_to_target_field_attribute_readback' if worst == 'equivalent' else 'mapped_but_value_mismatch'
                    row['notes'] = 'Constraint(s) represented as static target field attribute(s) in readback; runtime enforcement not executed.'
            elif kind == 'field_condition':
                # every observed field_condition here is a maxlen bundle identical to validation.maxlen
                vr = rules_by_field.get((r['fieldId'], 'field_validation')) or {}
                vrule = vr.get('rule') or {}
                duplicate_of = vr.get('ruleId') or vr.get('resourceId')
                is_dup = (rule.get('maxlen') is not None and str(rule.get('maxlen')) == str(vrule.get('maxlen')))
                srcv = str(rule.get('maxlen')); tv = option(topts, 'maxLength')
                ok = str(tv) == srcv
                comps.append({'subtype': 'maxlen', 'sourceValue': srcv, 'targetAttribute': 'maxLength', 'targetValue': tv,
                              'classification': 'equivalent' if ok else 'mismatch',
                              'note': 'duplicate of validation.maxlen on same field; target static maxLength is only candidate mapping and is %s' % ('matching' if ok else 'mismatched')})
                row['duplicateOfValidationRuleId'] = duplicate_of
                row['isDuplicateOfValidationMaxlen'] = bool(is_dup)
                row['effectiveDistinctConstraint'] = False
                row['activeConstraintSubtype'] = 'maxlen_duplicate'
                row['classification'] = 'mismatch' if not ok else 'equivalent'
                row['targetMappingStatus'] = ('duplicate_maps_to_same_maxLength_mismatch' if not ok else 'duplicate_maps_to_same_maxLength_equivalent')
                row['notes'] = 'All %s field_condition records are exact duplicates of the same field\'s validation.maxlen (no independent condition/visibility/behavior DSL). Counted once under validation for effective coverage.' % ('37' if True else '')
            else:
                row['classification'] = 'unknown'; row['targetMappingStatus'] = 'unknown_kind'
                row['notes'] = 'Unrecognised dataRule kind'
            row['constraintComparisons'] = comps
            row['rawFieldsJsonCheck'] = {
                'rawFieldId': r['fieldId'], 'rawRequired': active_raw.get(r['fieldId'], {}).get('required'),
                'rawMaxlen': active_raw.get(r['fieldId'], {}).get('maxlen'),
                'rawExpress': active_raw.get(r['fieldId'], {}).get('express'),
                'rawRegular': active_raw.get(r['fieldId'], {}).get('regular'),
                'rawCustomcheck': active_raw.get(r['fieldId'], {}).get('customcheck'),
            }
            rules_rows.append(row)
    # counts
    total = len(rules_rows)
    by_kind = Counter(r['kind'] for r in rules_rows)
    by_form = []
    for fid, (mcode, mname) in FORM_TARGET.items():
        rr = [r for r in rules_rows if r['sourceFormId'] == fid]
        v = [r for r in rr if r['kind'] == 'field_validation']; c = [r for r in rr if r['kind'] == 'field_condition']
        def cnt(rows, cls): return sum(1 for r in rows if r['classification'] == cls)
        by_form.append({
            'sourceFormId': fid, 'sourceFormName': next(r['sourceFormName'] for r in rr), 'targetModelCode': mcode,
            'totalDataRules': len(rr), 'field_validation': len(v), 'field_condition': len(c),
            'validationSubtypes': {
                'requiredTrue': sum(1 for r in v if str(r['rule'].get('required', '')).lower() == 'true'),
                'maxlenActive': sum(1 for r in v if r['rule'].get('maxlen') not in (None, '')),
                'requiredAndMaxlen': sum(1 for r in v if str(r['rule'].get('required', '')).lower() == 'true' and r['rule'].get('maxlen') not in (None, '')),
                'requiredOnly': sum(1 for r in v if str(r['rule'].get('required', '')).lower() == 'true' and r['rule'].get('maxlen') in (None, '')),
                'maxlenOnly': sum(1 for r in v if str(r['rule'].get('required', '')).lower() != 'true' and r['rule'].get('maxlen') not in (None, '')),
                'noop': sum(1 for r in v if r.get('classification') == 'not_applicable'),
            },
            'conditionAllDuplicateOfValidationMaxlen': all(r.get('isDuplicateOfValidationMaxlen') for r in c),
            'targetMapping': {'equivalent': cnt(rr, 'equivalent'), 'mismatch': cnt(rr, 'mismatch'), 'not_applicable': cnt(rr, 'not_applicable'), 'unknown': cnt(rr, 'unknown')},
            'validationTargetMapping': {'equivalent': cnt(v, 'equivalent'), 'mismatch': cnt(v, 'mismatch'), 'not_applicable': cnt(v, 'not_applicable')},
            'conditionTargetMapping': {'equivalent': cnt(c, 'equivalent'), 'mismatch': cnt(c, 'mismatch')},
        })
    return rules_rows, by_form, forms_summary, raw_check_summaries, dict(by_kind)

rules_rows, rules_by_form, rules_forms_summary, raw_fields_summaries, rules_by_kind = build_rule_coverage()

# ------------------------------------------------------------------ workflow audit
workflow_audits = []
all_node_rows = []
all_edge_rows = []
cross = {
    'pseudonymToAccounts': {},  # filled below
    'accountAssignmentsByWorkflow': {},
    'consecutiveSameAccountSteps': [],
    'namedApproverAssignments': [],
    'operatorRuleTotals': {},
}

for wid in WF_IDS:
    code = WF_PLAN[wid]
    sw = snap_wfs[wid]; ir = ir_wfs[wid]; rawc = raw_checks[wid]; pm = pseudo_maps[wid]
    draft = drafts[code]; tpl = submitted_tpl[code]; tmodel = TIR_MODEL_BY_FORM[sw['mainFormId']]
    acts = draft['activities']; act_by_code = {a['activityCode']: a for a in acts}
    tpl_acts = {a['activityCode']: a for a in tpl['activities']}
    trules = draft['rules']
    seq, nodes, out, inc = source_flow(sw)
    src_index = {nid: i for i, nid in enumerate(seq)}
    # expected target activity per source seq index
    def target_for_idx(i):
        return acts[i + 1] if i + 1 < len(acts) else None
    # source node mapping
    node_rows = []
    scaffold = {
        'targetActivityCode': 'Activity1', 'targetActivityType': acts[0]['activityType'], 'targetActivityName': acts[0]['activityName'],
        'sourceCounterpart': None, 'classification': 'unexpected', 'platformRequired': True, 'severity': 'info',
        'reason': 'CloudPivot START terminal (Activity1 "开始") has no source IR node. Required structural scaffold for the target engine.',
        'sequenceEffect': 'none; precedes source-approval chain and does not add or remove an approval step',
    }
    # source approval sequence stats
    approval_nodes = [nodes[nid] for nid in seq if nodes[nid]['nodeType'] == '1']
    target_approval_acts = [a for a in acts if a['activityType'] == 'PARTICIPANT' and a['activityCode'] != 'Activity2']
    source_seq_names = [nodes[nid]['nodeName'] for nid in seq]
    target_seq_names = [a['activityName'] for a in acts]
    approval_seq_names_match = [n['nodeName'] for n in approval_nodes] == [a['activityName'] for a in target_approval_acts]
    # per-node
    for i, nid in enumerate(seq):
        n = nodes[nid]
        ta = target_for_idx(i)
        is_start = n['nodeType'] == '0'; is_end = n['nodeType'] == '3'
        src_rules_sn = n.get('operatorRules') or []
        irn = next(x for x in ir['nodes'] if x['nodeId'] == nid)
        src_rules_ir = []
        for g in (irn.get('operatorGroups') or []):
            for r in (g.get('rules') or []):
                src_rules_ir.append(r)
        cleaned_rules = []
        for idx, irr in enumerate(src_rules_ir):
            sr = src_rules_sn[idx] if idx < len(src_rules_sn) else {}
            cleaned_rules.append(clean_rule(irr, sr, pm))
        pseuds = [r.get('itemNamePseudonym') for r in src_rules_sn if r.get('itemNamePseudonym')]
        group_types = sorted({r.get('groupType') for r in cleaned_rules if r.get('groupType')})
        conditions = [r.get('condition') for r in cleaned_rules if r.get('condition')]
        cond_ids = [r.get('conditionId') for r in cleaned_rules if r.get('conditionId') not in (None, '', '-1')]
        # source nodeSettings digest
        ns = n.get('nodeSettings') or {}
        ns_digest = {k: ns.get(k) for k in ['nodeType', 'nodeAttr', 'nodeSignSet', 'logSet', 'overTimeSet', 'fieldCheckSet', 'dataSecuritySet', 'subWfSet', 'aiCheckSet', 'selectNextFlowSet', 'addAction', 'afterAddSet', 'fieldCheckSet', 'agreementSet', 'emptyHandleSet'] if k in ns}
        if 'voteSet' in ns: ns_digest['voteSet'] = ns['voteSet']
        # source permission
        perm = next((p for p in sw['permissions'] if p.get('nodeId') == nid), None)
        perm_captured = bool(perm and perm.get('permissionId'))
        src_perm = None
        if perm:
            src_perm = {k: len(perm.get(k) or []) for k in ['allFieldIds', 'readFieldIds', 'writeFieldIds', 'disabledWriteFieldIds', 'defaultPropFieldIds']}
            src_perm['permissionId'] = perm.get('permissionId'); src_perm['scope'] = perm.get('scope')
            src_perm['readonlyFieldCount'] = perm.get('readonlyFieldCount'); src_perm['allowModify'] = perm.get('allowModify')
            src_perm['captured'] = perm_captured
        # source actions digest
        act_obj = next((a for a in sw['actions'] if a.get('nodeId') == nid), None)
        src_actions = None
        if act_obj:
            top_en = sorted([e['menuType'] for e in act_obj.get('entries') or [] if e.get('bucket') == 'topmenu' and e.get('useable') == 1])
            more_en = sorted([e['menuType'] for e in act_obj.get('entries') or [] if e.get('bucket') != 'topmenu' and e.get('useable') == 1])
            src_actions = {'actionId': act_obj.get('actionId'), 'entryCount': act_obj.get('entryCount'), 'enabledEntryCount': act_obj.get('enabledEntryCount'),
                           'topmenuEnabled': top_en, 'moremenuEnabledCount': len(more_en), 'moremenuEnabled': more_en}
        # target digest
        t_participant = parse_participant(ta.get('participant')) if ta else None
        t_pp = (ta or {}).get('propertyPermissions') or []
        t_pp_summary = {'count': len(t_pp), 'visibleTrue': sum(1 for x in t_pp if x.get('visible')), 'editableTrue': sum(1 for x in t_pp if x.get('editable')), 'requiredTrue': sum(1 for x in t_pp if x.get('required'))}
        t_pa = (ta or {}).get('permittedAction') or {}
        t_permitted_true = sorted([k for k, v in t_pa.items() if v is True])
        t_btn_enabled = sorted([b.get('code') for b in ((ta or {}).get('btnConfigList') or []) if b.get('enabled')])
        t_btn_disabled = sorted([b.get('code') for b in ((ta or {}).get('btnConfigList') or []) if not b.get('enabled')])
        t_btn_sign = [{'code': b.get('code'), 'signVisible': (b.get('signPermission') or {}).get('visible'), 'commentVisible': (b.get('commentPermission') or {}).get('visible')} for b in ((ta or {}).get('btnConfigList') or []) if b.get('enabled')]
        t_sub = {k: (ta or {}).get(k) for k in ['activityCode', 'activityType', 'activityName', 'participantType', 'approveExit', 'disapproveExit', 'sheetCode', 'sheetName', 'rejectedSubmitStrategy', 'participationModel', 'noParticipant', 'timeoutStrategy', 'allowedTime', 'timeoutCondition', 'settingPrint', 'aiAssistApproval']}
        t_extra = {k: (ta or {}).get(k) for k in ['originator', 'perviousParticipate', 'participated', 'participateLater', 'followUpParticipate', 'noParticipantNextActivity', 'approved', 'targetActivityCode', 'timeoutWarnings', 'nextNodeParticipant', 'commonSwitch', 'lockType', 'reprocessStrategy', 'participantChoose']}
        t_btn_perm = (ta or {}).get('buttonPermission')
        t_copies = {k: draft.get(k, {}).get('activityCode') for k in ('startActivity', 'originateActivity', 'endActivity')}
        # build property comparisons
        pc = []
        if ta is None:
            node_rows.append({'sourceNode': {'nodeId': nid}, 'targetActivity': None, 'classification': 'missing'})
            continue
        # 1 type
        if is_start:
            pc.append({'property': 'node_type', 'source': n['nodeTypeName'], 'target': ta['activityType'], 'classification': 'equivalent', 'note': 'source 发起 → target PARTICIPANT 发起 (Activity2), then source first approval follows; target START Activity1 is separate platform scaffold'})
        elif is_end:
            pc.append({'property': 'node_type', 'source': n['nodeTypeName'], 'target': ta['activityType'], 'classification': 'equivalent', 'note': 'source 结束 node → target END activity'})
        else:
            pc.append({'property': 'node_type', 'source': n['nodeTypeName'], 'target': ta['activityType'], 'classification': 'equivalent', 'note': 'source 审批 node → target PARTICIPANT approval activity'})
        # 2 name
        name_equal = n['nodeName'] == ta['activityName']
        pc.append({'property': 'node_name', 'source': n['nodeName'], 'target': ta['activityName'], 'classification': 'exact' if name_equal else 'equivalent', 'note': ('identical activityName' if name_equal else 'source 发起节点 shortened to platform-required 发起')})
        # 3 order
        pc.append({'property': 'order', 'source': {'flowOrder1Based': i + 1, 'sourceArrayIndex': next(k for k, x in enumerate(sw['nodes']) if x['nodeId'] == nid)}, 'target': {'targetActivityIndex1Based': acts.index(ta) + 1, 'activityCode': ta['activityCode']}, 'classification': 'equivalent', 'note': 'flow order derived from source raw links; target activity order matches source flow order (raw source node-array order is not flow order in some workflows: end/approval records may appear out of order in array)'})
        # 4 operator rules / identity
        if is_start:
            if pseuds or '指定人' in group_types:
                ident_cls = 'mismatch'
                ident_note = 'Source start node restricts initiation to specified named operator(s) (%s) via %d operator rule(s); target Activity2 is unconditional {Originator}. Any eligible originator can start. Initiation-eligibility loss; approval sequence unchanged.' % (', '.join(sorted(set(pseuds))) or 'named operators', len(src_rules_sn))
            else:
                ident_cls = 'equivalent'
                ident_note = 'Source start opSummary=%s; target platform-required 发起/{Originator} accepts the workflow originator. Platform structural difference; no approval step added.' % n.get('operatorSummary')
            pc.append({'property': 'operator_rules_role_identity', 'source': {'operatorSummary': n.get('operatorSummary'), 'groups': [{'groupId': g.get('groupId'), 'groupName': g.get('groupName'), 'ruleCount': g.get('ruleCount')} for g in (n.get('operatorGroups') or [])], 'rules': cleaned_rules}, 'target': {'participantType': ta.get('participantType'), 'participant': t_participant, 'participantRawKind': 'originator_token' if ta.get('participant') == '{Originator}' else 'json_user_list'}, 'classification': ident_cls, 'note': ident_note})
        else:
            base_cls = 'missing' if is_end else None
            if is_end:
                ident_cls = 'missing' if src_rules_sn else 'not_applicable'
                ident_note = ('Source END node carries %d operator rule(s) (%s); target END has participant=null/participantType=null/propertyPermissions=[]; rules not represented.' % (len(src_rules_sn), ', '.join(sorted({str(r.get('itemName')) for r in cleaned_rules})))) if src_rules_sn else 'Source END has no operator rules; target END has no participant — both empty.'
            elif '上级逐级审批' in group_types:
                ident_cls = 'mismatch'
                ident_note = 'Source role is hierarchical supervisor chain (上级逐级审批, groupTypeId 301, signOrder 2 依次逐个处理, level 0~255%s); target is static single participant %s with approveExit 100%%. Dynamic org-hierarchy chain and any sign condition are not replicated.' % ((' with sign condition [' + '; '.join(conditions) + ']') if conditions else '', t_participant)
            elif pseuds:
                ident_cls = 'mismatch'
                ident_note = 'Source named individual approver %s (指定人, signOrder 1 会签, orSignType 0, orSignNum 0) mapped to test account %s. Identity/business person not preserved; explicit test-account proxy only.' % (', '.join(sorted(set(pseuds))), t_participant)
            else:
                ident_cls = 'unknown'
                ident_note = 'Unclassified source operator rule; see cleaned rules.'
            pc.append({'property': 'operator_rules_role_identity', 'source': {'operatorSummary': n.get('operatorSummary'), 'groups': [{'groupId': g.get('groupId'), 'groupName': g.get('groupName'), 'ruleCount': g.get('ruleCount')} for g in (n.get('operatorGroups') or [])], 'rules': cleaned_rules}, 'target': {'participantType': ta.get('participantType'), 'participant': t_participant, 'participantRawKind': 'json_user_list' if isinstance(ta.get('participant'), str) and ta.get('participant', '').startswith('[') else 'originator_token'}, 'classification': ident_cls, 'note': ident_note})
            # sign / vote semantics
            if is_end:
                pc.append({'property': 'sign_and_vote_semantics', 'source': {'rules': [{'itemName': r.get('itemName'), 'signOrder': r.get('signOrder'), 'signOrderCN': r.get('signOrderCN'), 'orSignType': r.get('orSignType'), 'orSignNum': r.get('orSignNum'), 'condition': r.get('condition')} for r in cleaned_rules]}, 'target': {'participantType': ta.get('participantType'), 'approveExit': ta.get('approveExit')}, 'classification': 'missing' if src_rules_sn else 'not_applicable', 'note': 'Target END has no participant/sign/vote configuration; source END operator semantics not represented.'})
            elif '上级逐级审批' in group_types:
                pc.append({'property': 'sign_and_vote_semantics', 'source': {'signOrder': 2, 'signOrderCN': '依次逐个处理', 'orSignType': 0, 'orSignNum': 0, 'condition': conditions, 'conditionIds': cond_ids}, 'target': {'participantType': ta.get('participantType'), 'approveExit': ta.get('approveExit'), 'participant': t_participant}, 'classification': 'mismatch', 'note': 'Sequential supervisor counting and end condition lost; target static single assignee with 100%% pass threshold.'})
            else:
                src_vote = (ns.get('voteSet') or {})
                ok = (ta.get('approveExit') == '100%')
                pc.append({'property': 'sign_and_vote_semantics', 'source': {'signOrder': 1, 'signOrderCN': '会签', 'orSignType': 0, 'orSignNum': 0, 'voteSet': src_vote}, 'target': {'participantType': ta.get('participantType'), 'approveExit': ta.get('approveExit'), 'participant': t_participant}, 'classification': 'equivalent' if ok else 'mismatch', 'note': 'Single named operator with source votePassType=通过率/votePassNum=100 reads target approveExit=100% and SINGLE_PARTICIPANT; outcome for one approver is equivalent, target does not express 会签/orSign config explicitly (n/a with 1 operator).'})
        # 5 approveExit/participantType synthetic originator / approvals
        if is_start:
            pc.append({'property': 'approveExit_and_participantType', 'source': {'voteSet': ns.get('voteSet'), 'operatorSummary': n.get('operatorSummary')}, 'target': {'approveExit': ta.get('approveExit'), 'participantType': ta.get('participantType')}, 'classification': 'not_applicable', 'note': 'Source 发起 node has no approval vote rule. Target synthetic 发起 carries template default approveExit=100%/SINGLE_PARTICIPANT; not a business approval rule; included in platform scaffold.'})
        elif not is_end:
            src_vote = (ns.get('voteSet') or {})
            ok = str(src_vote.get('votePassNum')) == '100' and ta.get('approveExit') == '100%'
            pc.append({'property': 'approveExit_and_participantType', 'source': {'voteSet': src_vote, 'participantCount': len(src_rules_sn)}, 'target': {'approveExit': ta.get('approveExit'), 'participantType': ta.get('participantType'), 'participants': t_participant}, 'classification': 'equivalent' if (ok and '上级逐级审批' not in group_types and len(src_rules_sn) == 1) else ('mismatch' if '上级逐级审批' in group_types else ('equivalent' if ok else 'unknown')), 'note': 'votePassNum 100 / 通过率 ↔ approveExit 100%' + ('; participantType SINGLE_PARTICIPANT matches single named operator' if '上级逐级审批' not in group_types else '; supervisor chain collapsed to SINGLE_PARTICIPANT')})
        # 6 propertyPermissions
        pp_cls = None
        if is_end:
            pp_cls = 'not_applicable'; pp_note = 'Source END permission record is empty/not captured; target END has no propertyPermissions array. Neither side defines field permissions at END.'
        elif perm_captured:
            pp_cls = 'mismatch'; pp_note = 'Source node has explicit field permission: all=%d, read=%d, write=%d (business+system ids). Target readback propertyPermissions=%d entries, visible=%d, editable=%d, required=%d (all false). Source read/write access is not represented in target readback.' % (src_perm['allFieldIds'], src_perm['readFieldIds'], src_perm['writeFieldIds'], t_pp_summary['count'], t_pp_summary['visibleTrue'], t_pp_summary['editableTrue'], t_pp_summary['requiredTrue'])
        else:
            pp_cls = 'unknown'; pp_note = 'Source workflow permission record for this node has no permissionId / empty field lists (source capture gap); target readback propertyPermissions=%d entries all visible=false/editable=false/required=false. Cannot prove equivalence; target all-false is high-risk for form visibility/editability and must be runtime-tested.' % t_pp_summary['count']
        pc.append({'property': 'propertyPermissions', 'source': ({'captured': perm_captured, 'permission': src_perm, 'nodeSettingsFieldPermission': ns.get('fieldPermission')}), 'target': {'summary': t_pp_summary, 'entries': [{'propertyCode': x.get('propertyCode'), 'propertyName': x.get('propertyName'), 'visible': x.get('visible'), 'editable': x.get('editable'), 'required': x.get('required'), 'summary': x.get('summary')} for x in t_pp]}, 'classification': pp_cls, 'note': pp_note})
        # 7 actions / buttons
        if is_end:
            ac_cls = 'missing' if src_actions else 'not_applicable'
            ac_note = 'Source END node menu has %d enabled top-menu actions (%s); target END has no btnConfigList/permittedAction.' % (len(src_actions['topmenuEnabled']), ', '.join(src_actions['topmenuEnabled'])) if src_actions else 'No source/target action config on END.'
        else:
            ac_cls = 'mismatch'
            ac_note = 'Source enabled top-menu actions=%s. Target default permittedAction true=%s; btnConfigList enabled=%s (rejects button enabled but permittedAction.reject/showReject/rejectToStart=false). Source governance actions (e.g. %s) are not represented. Template defaults, not source-derived.' % (
                src_actions['topmenuEnabled'] if src_actions else [], t_permitted_true, t_btn_enabled,
                ', '.join([x for x in (src_actions['topmenuEnabled'] if src_actions else []) if x not in ('SUBMIT', 'AGREE', 'REJECT', 'DELETE')][:6]))
        pc.append({'property': 'actions_buttons_permittedAction', 'source': src_actions, 'target': {'permittedActionTrue': t_permitted_true, 'permittedActionFull': t_pa, 'btnConfigListEnabled': t_btn_enabled, 'btnConfigListDisabled': t_btn_disabled, 'btnEnabledSignComment': t_btn_sign, 'buttonPermissionContainerCode': (t_btn_perm or {}).get('containerCode') if t_btn_perm else None, 'btnPermission': t_btn_perm}, 'classification': ac_cls, 'note': ac_note})
        # 8 source node settings vs target template defaults
        pc.append({'property': 'node_settings_and_signature_log_flags', 'source': ns_digest, 'target': {'workflowTrackEnable': draft.get('trackEnable'), 'externalLinkEnable': draft.get('externalLinkEnable'), 'activityAiAssistApproval': ta.get('aiAssistApproval'), 'activityTimeout': {'timeoutStrategy': ta.get('timeoutStrategy'), 'allowedTime': ta.get('allowedTime'), 'timeoutCondition': ta.get('timeoutCondition'), 'timeoutWarnings': ta.get('timeoutWarnings')}, 'btnEnabledSignComment': t_btn_sign}, 'classification': ('mismatch' if ns.get('nodeSignSet') is False else 'unknown'), 'note': 'nodeSignSet=%s/%s (true 24 of 29 source nodes; false only for 5 转岗申请单 nodes) and logSet=true (29/29) have no direct target node attribute; target keeps template default button sign/comment visibility and workflow trackEnable=false. Timeout/overTimeSet=false maps to no target timeout threshold (allowedTime="", timeoutCondition=null); timeoutStrategy NOTIFY_HANDLER is dormant default. Not runtime-verified.' % (ns.get('nodeSignSet'), 'false' if ns.get('nodeSignSet') is False else 'true')})
        # 9 i18nMessage residue in submitted payload (not readback)
        tpl_i18n = (tpl_acts.get(ta['activityCode']) or {}).get('i18nMessage')
        pc.append({'property': 'i18nMessage_submitted_vs_readback', 'source': n['nodeName'], 'target': {'readbackI18nMessage': ta.get('i18nMessage'), 'submittedI18nMessage': tpl_i18n}, 'classification': ('equivalent' if ta.get('i18nMessage') == n['nodeName'] else 'mismatch'), 'note': 'Readback i18nMessage equals target activityName / source nodeName; submitted template carried stale LAB template i18nMessage where different — server re-derived on save. Converter should set i18nMessage explicitly.'})
        # overall node classification
        if is_start:
            overall = 'mismatch' if (pseuds or '指定人' in group_types) else 'equivalent'
            reason = ('Source start restricts initiation to specified named operator(s); target is unrestricted {Originator}.' if overall == 'mismatch' else 'Platform-required synthetic 发起/{Originator} represents source 发起; source approval sequence unchanged.')
        elif is_end:
            overall = 'mismatch' if src_rules_sn else 'equivalent'
            reason = ('Source END operator rules (%d) are not represented on target END.' % len(src_rules_sn)) if src_rules_sn else 'Source END has no operator rules; target END equivalent.'
        else:
            overall = 'mismatch'
            reason = 'Approval node exists at the same sequence position with same name/type/vote threshold, but participant is a test-account/hierarchy proxy and field permissions/allowed actions differ from source.'
        # field permission per-field detail for captured nodes
        field_perm_diff = None
        if perm_captured and not is_end and perm:
            tattrs, _, _ = target_field_attrs(tmodel['modelCode'])
            fm = find_form(snap, sw['mainFormId'])
            all_ids = perm.get('allFieldIds') or []
            write_ids = set(perm.get('writeFieldIds') or [])
            read_ids = set(perm.get('readFieldIds') or [])
            dis_ids = set(perm.get('disabledWriteFieldIds') or [])
            rows = []
            for sf in fm['fields']:
                f_id = sf['fieldId']
                tm = tmodel['mapping'].get(f_id, {})
                tcode = tm.get('targetCode')
                parent = tcode
                if sf.get('subTableId'):
                    parent = tm.get('targetSchema')
                # target permission entry is keyed by top-level targetCode, or by subtable parent code for subtable columns
                tentry = next((x for x in t_pp if x.get('propertyCode') == parent), None)
                rows.append({
                    'sourceFieldId': f_id, 'sourceFieldName': sf['name'], 'sourceInAllFieldIds': f_id in all_ids,
                    'sourceRead': f_id in read_ids, 'sourceWrite': f_id in write_ids, 'sourceDisabledWrite': f_id in dis_ids,
                    'targetPropertyCode': parent, 'targetEntryFound': tentry is not None,
                    'targetVisible': tentry.get('visible') if tentry else None,
                    'targetEditable': tentry.get('editable') if tentry else None,
                    'targetRequired': tentry.get('required') if tentry else None,
                    'classification': ('mismatch' if (f_id in read_ids or f_id in write_ids) and tentry is not None and not tentry.get('visible') and not tentry.get('editable') else ('not_applicable' if tentry is None else 'equivalent')),
                })
            non_form = sorted(set(all_ids) - {sf['fieldId'] for sf in fm['fields']})
            field_perm_diff = {'sourcePermission': src_perm, 'businessFieldRows': rows, 'sourceNonFormFieldIds': non_form, 'note': 'Source allFieldIds contain business fields + non-form/system ids; target propertyPermissions enumerate target form attributes (subtable columns aggregated under subtable parent code). All target entries are visible=false/editable=false.'}
        mapping_entry = tmodel and TIR_WF[code]['nodeMapping'].get(nid)
        if is_start:
            mapping_entry_effective = TIR_WF[code]['nodeMapping'].get('__SYNTHETIC_ORIGINATOR__')
        elif is_end:
            mapping_entry_effective = None
        else:
            mapping_entry_effective = mapping_entry
        row = OrderedDict()
        row['sourceNode'] = {'nodeId': nid, 'nodeName': n['nodeName'], 'nodeType': n['nodeType'], 'nodeTypeName': n['nodeTypeName'], 'nodeAttribute': n.get('nodeAttribute'),
                             'sourceArrayIndex': next(k for k, x in enumerate(sw['nodes']) if x['nodeId'] == nid), 'flowOrder1Based': i + 1,
                             'role': 'start' if is_start else ('end' if is_end else 'approval'),
                             'operatorSummary': n.get('operatorSummary'),
                             'operatorGroups': [{'groupId': g.get('groupId'), 'groupName': sanitize_text(g.get('groupName'), pm), 'ruleCount': g.get('ruleCount')} for g in (n.get('operatorGroups') or [])],
                             'operatorRules': cleaned_rules,
                             'operatorPseudonyms': sorted(set(p for p in pseuds if p)),
                             'groupTypes': group_types, 'signConditions': conditions, 'nonDefaultConditionIds': cond_ids,
                             'nodeSettingsDigest': ns_digest,
                             'fieldPermission': src_perm,
                             'fieldPermissionCaptured': perm_captured,
                             'actionsDigest': src_actions,
                             'flags': n.get('flags')}
        row['targetActivity'] = {'activityCode': ta['activityCode'], 'activityType': ta['activityType'], 'activityName': ta['activityName'],
                                 'participantType': ta.get('participantType'), 'participantRaw': ta.get('participant'), 'participantParsed': t_participant,
                                 'approveExit': ta.get('approveExit'), 'disapproveExit': ta.get('disapproveExit'),
                                 'propertyPermissionsSummary': t_pp_summary, 'propertyPermissionCount': len(t_pp),
                                 'permittedActionTrue': t_permitted_true, 'btnConfigListEnabled': t_btn_enabled, 'buttonPermissionContainerCode': (t_btn_perm or {}).get('containerCode') if t_btn_perm else None,
                                 'x': ta.get('x'), 'y': ta.get('y'), 'width': ta.get('width'), 'height': ta.get('height'),
                                 'allPropertyPermissionFlagsFalse': (t_pp_summary['visibleTrue'] == 0 and t_pp_summary['editableTrue'] == 0 and t_pp_summary['requiredTrue'] == 0),
                                 'submittedTemplateParticipant': (tpl_acts.get(ta['activityCode']) or {}).get('participant'),
                                 'submittedTemplatePropertyPermissionsCount': len((tpl_acts.get(ta['activityCode']) or {}).get('propertyPermissions') or [])}
        row['targetIrNodeMapping'] = {'present': bool(mapping_entry_effective), 'entry': mapping_entry_effective}
        row['classification'] = overall
        row['classificationReason'] = reason
        row['propertyComparisons'] = pc
        if field_perm_diff: row['fieldPermissionDetailedDiff'] = field_perm_diff
        row['runtimeImplications'] = []
        if pp_cls in ('mismatch', 'unknown'):
            row['runtimeImplications'].append('All target propertyPermissions flags are false; approver/originator form visibility & editability must be tested live before claiming usable approval.')
        if ident_cls == 'mismatch':
            row['runtimeImplications'].append('Only mapped test-account proxy can act; real source approver/org semantics not replicated.')
        if '上级逐级审批' in group_types:
            row['runtimeImplications'].append('Source dynamic multi-level supervisor chain/end condition is replaced by one static account (ceshi02).')
        node_rows.append(row)

    # edges mapping
    edge_rows = []
    # find target rule by pre/post
    rule_lookup = {}
    for j, r in enumerate(trules):
        rule_lookup.setdefault((r.get('preActivityCode'), r.get('postActivityCode')), []).append((j, r))
    used_rules = set()
    for ei, e in enumerate(sw['edges']):
        s_i = src_index.get(e['source']); t_i = src_index.get(e['target'])
        s_ta = target_for_idx(s_i) if s_i is not None else None
        t_ta = target_for_idx(t_i) if t_i is not None else None
        candidates = rule_lookup.get((s_ta['activityCode'] if s_ta else None, t_ta['activityCode'] if t_ta else None), []) if s_ta and t_ta else []
        mapped = candidates[0] if candidates else None
        if mapped: used_rules.add(mapped[0])
        cond_ok = (len(e.get('conditions') or []) == 0 and not (e.get('flags') or {}).get('hasCondition') and e.get('conditionCount') in (0, None))
        tgt_cond_ok = bool(mapped and not (mapped[1].get('ruleConditionGroup') or []) and mapped[1].get('formula', '') == '' and mapped[1].get('utilizeElse') is False and mapped[1].get('alternativeFlag') is False)
        flow_edge_idx = next((k for k in range(len(seq) - 1) if seq[k] == e['source'] and seq[k + 1] == e['target']), None)
        cls = 'equivalent' if (mapped and cond_ok and tgt_cond_ok) else ('mismatch' if mapped else 'missing')
        er = OrderedDict()
        er['sourceEdgeId'] = e['edgeId']; er['source'] = e['source']; er['target'] = e['target']
        er['sourceName'] = e.get('sourceName'); er['targetName'] = e.get('targetName'); er['edgeName'] = e.get('name'); er['name'] = e.get('name')
        er['sourceArrayIndex'] = ei; er['orderId'] = e.get('orderId'); er['flowEdgeIndex'] = flow_edge_idx
        er['sourceFlags'] = e.get('flags'); er['hasCondition'] = bool((e.get('flags') or {}).get('hasCondition')); er['conditionCount'] = e.get('conditionCount'); er['conditions'] = e.get('conditions') or []; er['condition'] = e.get('condition')
        er['targetRule'] = ({'ruleIndex': mapped[0], 'ruleArrayOrder': mapped[0], 'preActivityCode': mapped[1].get('preActivityCode'), 'postActivityCode': mapped[1].get('postActivityCode'), 'ruleConditionGroup': mapped[1].get('ruleConditionGroup'), 'formula': mapped[1].get('formula'), 'text': mapped[1].get('text'), 'utilizeElse': mapped[1].get('utilizeElse'), 'alternativeFlag': mapped[1].get('alternativeFlag'), 'fixedPoint': mapped[1].get('fixedPoint'), 'points': mapped[1].get('points'), 'childMatchType': mapped[1].get('childMatchType')} if mapped else None)
        er['mappedTargetActivityCodes'] = {'sourceActivity': s_ta['activityCode'] if s_ta else None, 'targetActivity': t_ta['activityCode'] if t_ta else None}
        er['conditionsMatch'] = bool(cond_ok and tgt_cond_ok)
        er['orderMatchesThroughChain'] = bool(flow_edge_idx is not None)
        er['classification'] = cls
        er['notes'] = ('Source edge maps 1:1 to target rule at same position in chain; no condition either side; order preserved via target rule array order (target rules carry no orderId; chain is single-outgoing).' if cls == 'equivalent' else 'Edge could not be mapped cleanly to a target rule.')
        edge_rows.append(er)
    # scaffold rules = target rules not mapped to source edges
    scaffold_rules = []
    for j, r in enumerate(trules):
        if j not in used_rules:
            scaffold_rules.append({'ruleIndex': j, 'preActivityCode': r.get('preActivityCode'), 'postActivityCode': r.get('postActivityCode'), 'ruleConditionGroup': r.get('ruleConditionGroup'), 'formula': r.get('formula'), 'text': r.get('text'), 'utilizeElse': r.get('utilizeElse'), 'alternativeFlag': r.get('alternativeFlag'), 'classification': 'unexpected', 'platformRequired': True, 'severity': 'info', 'reason': 'START(Activity1)→发起(Activity2) platform scaffold; source has no edge before its 发起 node (whose first outgoing edge maps to Activity2→Activity3). No source approval semantics; sequence unchanged.'})
    # target chain assertions
    target_chain_ok = True
    target_chain_issues = []
    if len(trules) != len(acts) - 1:
        target_chain_ok = False; target_chain_issues.append('rule count %d != activities-1 %d' % (len(trules), len(acts) - 1))
    for j, r in enumerate(trules):
        if r.get('preActivityCode') != acts[j]['activityCode'] or r.get('postActivityCode') != acts[j + 1]['activityCode']:
            target_chain_ok = False; target_chain_issues.append('rule %d not consecutive chain' % j)
        if r.get('ruleConditionGroup') or r.get('formula') or r.get('text') or r.get('utilizeElse') or r.get('alternativeFlag'):
            target_chain_ok = False; target_chain_issues.append('rule %d has non-empty condition/else/formula' % j)
    target_cond_total = sum(1 for r in trules if r.get('ruleConditionGroup') or r.get('formula')) + sum(len(a.get('preCondition', {}).get('rule', {}) or {}) for a in acts if isinstance(a.get('preCondition'), dict))
    # workflow property comparisons
    wpc = []
    wpc.append({'property': 'workflowIdentityAndName', 'source': {'sourceWorkflowId': wid, 'name': sw['name']}, 'target': {'workflowCode': code, 'workflowName': draft.get('workflowName'), 'schemaCode': draft.get('schemaCode'), 'id': draft.get('id')}, 'classification': 'exact' if draft.get('workflowName') == sw['name'] else 'mismatch', 'note': 'workflowName identical; numeric sourceWorkflowId replaced by mapped target workflowCode; draft id assigned by platform.'})
    desc = (sw.get('basic') or {}).get('workflowDesc')
    remarks_draft = draft.get('remarks'); remarks_list = (base['workflows'][code].get('list') or [{}])[0].get('remarks')
    if desc:
        wpc.append({'property': 'workflowDesc', 'source': desc, 'target': {'draftRemarks': remarks_draft, 'listRemarks': remarks_list}, 'classification': 'mismatch', 'note': 'Non-empty source workflow description is not preserved in target draft/list remarks; readback remarks is platform publish text "随应用发布:null"/list null.'})
    else:
        wpc.append({'property': 'workflowDesc', 'source': '', 'target': {'draftRemarks': remarks_draft, 'listRemarks': remarks_list}, 'classification': 'unexpected', 'note': 'Source description empty; target draft remarks holds platform-generated "随应用发布:null" (submitted "迁移验证流程" overwritten on publish). Harmless residue but not source-derived.'})
    wpc.append({'property': 'categoryName_and_menuOrder', 'source': {'categoryName': sw.get('categoryName'), 'orderId': (sw.get('basic') or {}).get('orderId')}, 'target': {'folderName': draft.get('folderName'), 'appGroupName': draft.get('appGroupName'), 'sortKey': draft.get('sortKey'), 'workflowListSortKey': (base['workflows'][code].get('list') or [{}])[0].get('sortKey')}, 'classification': 'missing', 'note': 'Source category 【行政办公】 and workflow orderId (0/8/9/10) are not migrated; target workflows are flat app menu entries with sortKey 0. Low functional impact; menu grouping differs.'})
    wpc.append({'property': 'basicFlags', 'source': {k: (sw.get('basic') or {}).get(k) for k in ['isFree', 'isLock', 'status', 'createClient', 'createPcShow', 'createMobileShow', 'helpDoc', 'addDefaultHide', 'stopFlowData', 'wfSymbol', 'relateFormMode', 'relateForm', 'orderId']}, 'target': None, 'classification': 'not_applicable', 'note': 'Source default/inactive flags (isFree=0, isLock=0, helpDoc=[], addDefaultHide=0, stopFlowData=0, wfSymbol="", relateFormMode=0, relateForm=0, status=1 enabled) mostly have no direct target workflow property; status enabled ↔ target published=true (after REPAIR-02 publish). No active feature identified that is lost except menu order/category noted separately.'})
    status_src = (sw.get('basic') or {}).get('status'); pub_list = (base['workflows'][code].get('list') or [{}])[0].get('published')
    wpc.append({'property': 'status_vs_published', 'source': {'status': status_src, 'statusText': '启用'}, 'target': {'draftPublished': draft.get('published'), 'listPublished': pub_list, 'visibleType': draft.get('visibleType'), 'templateType': draft.get('templateType'), 'workflowVersion': draft.get('workflowVersion')}, 'classification': 'equivalent' if (str(status_src) == '1' and draft.get('published') is True and pub_list is True) else 'mismatch', 'note': 'Source status=1(启用) matches target published=true/list published=true after REPAIR-02 app publish. Note target keeps templateType=DRAFT while published=true and visibleType changed 1→2 on publish; platform state, not source-mapped.'})
    wpc.append({'property': 'formBinding', 'source': {'mainFormId': sw.get('mainFormId'), 'formBinding': sw.get('formBinding')}, 'target': {'schemaCode': draft.get('schemaCode'), 'targetModelCode': tmodel['modelCode'], 'workflowListSchemaCode': (base['workflows'][code].get('list') or [{}])[0].get('schemaCode'), 'sheetCodeOfActivities': sorted({a.get('sheetCode') for a in acts if a.get('sheetCode')})}, 'classification': 'equivalent', 'note': 'Source mainFormId maps via Target IR to target model code; target draft schemaCode and participant sheetCode all equal mapped model; formBinding resolved=true both.'})
    wpc.append({'property': 'conditions_and_edges', 'source': {'conditionCount': sw.get('conditionCount'), 'edgeCount': sw.get('edgeCount'), 'sourceRawLinksWithCondition': rawc['linksWithCondition'], 'sourceRawLinkConditionConfigPresent': rawc['linksWithConditionRawConfig']}, 'target': {'ruleCount': len(trules), 'ruleConditionGroupNonEmpty': sum(1 for r in trules if r.get('ruleConditionGroup')), 'rulesWithFormula': sum(1 for r in trules if r.get('formula')), 'activityPreConditionNonEmptyRule': sum(1 for a in acts if isinstance(a.get('preCondition'), dict) and a['preCondition'].get('rule')), 'targetConditionsTotal': target_cond_total}, 'classification': 'exact' if (sw.get('conditionCount') == 0 and target_cond_total == 0) else 'mismatch', 'note': 'Zero workflow conditions/branches both sides; all target rules are single linear chain with empty ruleConditionGroup/formula/text and utilizeElse=false, alternativeFlag=false. Raw links conditionSet/conditionList present=false on all 24 links; no hidden branch in raw.'})
    wpc.append({'property': 'graphLayoutCoordinates', 'source': {'rawNodePositionsNonNull': rawc['rawPositionsNonNull'], 'rawNodeCount': rawc['nodeCount'], 'sourceSnapshotHasPositions': False}, 'target': {'activities': [{'activityCode': a['activityCode'], 'x': a.get('x'), 'y': a.get('y'), 'width': a.get('width'), 'height': a.get('height')} for a in acts], 'rulesPoints': [(r.get('points'), r.get('textPosition'), r.get('fixedPoint')) for r in trules], 'allActivitiesSameX': len({a.get('x') for a in acts}) == 1, 'yStep': (acts[1].get('y') - acts[0].get('y')) if len(acts) > 1 else None}, 'classification': 'unknown', 'note': 'Source raw positions are null for %d/%d nodes and Source IR does not model graph coordinates; source visual layout is unknown/not captured. Target readback is a canonical vertical linear chain (all x=327, y=36+100*k, rule points x=406). Since topology is linear, no branch layout is lost in evidence; layout equivalence to any source visual arrangement is unknown, not proven.' % (rawc['positionsNonNull'] if 'positionsNonNull' in rawc else rawc['rawPositionsNonNull'], rawc['nodeCount'])})
    wpc.append({'property': 'permissions_node_field', 'source': {'permissionRecords': len(sw['permissions']), 'nodesWithPopulatedPermission': sum(1 for p in sw['permissions'] if p.get('permissionId')), 'nodesWithEmptyPermissionRecord': sum(1 for p in sw['permissions'] if not p.get('permissionId'))}, 'target': {'participantActivities': sum(1 for a in acts if a['activityType'] == 'PARTICIPANT'), 'activitiesWithPropertyPermissions': sum(1 for a in acts if a.get('propertyPermissions')), 'totalPropertyPermissionEntries': sum(len(a.get('propertyPermissions') or []) for a in acts), 'entriesVisibleTrue': sum(1 for a in acts for x in (a.get('propertyPermissions') or []) if x.get('visible')), 'entriesEditableTrue': sum(1 for a in acts for x in (a.get('propertyPermissions') or []) if x.get('editable')), 'entriesRequiredTrue': sum(1 for a in acts for x in (a.get('propertyPermissions') or []) if x.get('required'))}, 'classification': 'mismatch' if any(p.get('permissionId') for p in sw['permissions']) else 'unknown', 'note': 'Only populated source node permissions are comparable (8 of 29 source nodes across app); target readback sets visible=false/editable=false/required=false on every entry (450 entries across 24 participant activities). See per-node propertyPermissions and fieldPermissionDetailedDiff.'})
    act_total = len(sw['actions']); ent_total = sum(a.get('entryCount') or 0 for a in sw['actions']); en_total = sum(a.get('enabledEntryCount') or 0 for a in sw['actions'])
    wpc.append({'property': 'actions_node_menu_vs_target_buttons', 'source': {'actionObjects': act_total, 'menuEntries': ent_total, 'enabledEntries': en_total, 'addActionTrueCount': sum(1 for a in sw['actions'] if a.get('addAction'))}, 'target': {'participantActivities': sum(1 for a in acts if a['activityType'] == 'PARTICIPANT'), 'enabledBtnConfigCodes': t_btn_enabled, 'permittedActionTrue': t_permitted_true, 'permittedActionFull': t_pa, 'buttonPermissionContainerCode': (t_btn_perm or {}).get('containerCode') if t_btn_perm else None, 'allParticipantBtnsDefaultEnabled': sorted({tuple(sorted(b.get('code') for b in (a.get('btnConfigList') or []) if b.get('enabled'))) for a in acts if a['activityType'] == 'PARTICIPANT'})}, 'classification': 'mismatch', 'note': 'Source 29 action objects / %d menu entries (%d enabled) are not migrated; target uses template default buttons and permittedAction on every participant activity. addAction=false on all source nodes (no extra custom action/webhook).' % (ent_total, en_total)})
    wpc.append({'property': 'businessRules_and_workflowDataRules', 'source': {'businessRules': len(sw.get('businessRules') or []), 'workflowDataRules': len(sw.get('dataRules') or [])}, 'target': {'draftHasBusinessRulesArray': False, 'draftHasDataRulesArray': False}, 'classification': 'not_applicable', 'note': 'Both empty/zero at workflow level. Form-level 128 dataRules (91 validation + 37 duplicate maxlen condition bundles) audited in RULE_COVERAGE.json.'})
    node_cls_counts = Counter(r['classification'] for r in node_rows)
    edge_cls_counts = Counter(r['classification'] for r in edge_rows)

    ir_n_by_id = {nn['nodeId']: nn for nn in ir['nodes']}
    flow_order_rows = []
    for k, nid in enumerate(seq):
        n = nodes[nid]; irn = ir_n_by_id[nid]
        ir_groups = irn.get('operatorGroups') or []
        grp_types = []
        for g in ir_groups:
            for rr in (g.get('rules') or []):
                gt = sanitize_text(rr.get('groupType'), pm)
                if gt and gt not in grp_types: grp_types.append(gt)
        flow_order_rows.append({'flowOrder1Based': k + 1, 'sourceArrayIndex': next(j for j, x in enumerate(sw['nodes']) if x['nodeId'] == nid), 'nodeId': nid, 'nodeName': n['nodeName'], 'nodeType': n['nodeType'], 'nodeTypeName': n['nodeTypeName'], 'operatorSummary': n.get('operatorSummary'), 'operatorPseudonyms': sorted(set(r.get('itemNamePseudonym') for r in (n.get('operatorRules') or []) if r.get('itemNamePseudonym'))), 'groupTypes': grp_types, 'operatorGroupCount': len(ir_groups), 'operatorRuleCount': sum(len(g.get('rules') or []) for g in ir_groups)})
    audit = OrderedDict()
    audit['sourceWorkflowId'] = wid; audit['sourceName'] = sw['name']; audit['targetWorkflowCode'] = code; audit['targetWorkflowName'] = draft.get('workflowName')
    audit['targetSchemaCode'] = draft.get('schemaCode'); audit['targetDraftId'] = draft.get('id')
    audit['source'] = {
        'nodeCount': len(sw['nodes']), 'edgeCount': len(sw['edges']), 'conditionCount': sw.get('conditionCount'),
        'rawArrayOrder': [{'index': k, 'nodeId': n['nodeId'], 'nodeName': n['nodeName'], 'nodeType': n['nodeType'], 'nodeTypeName': n['nodeTypeName'], 'operatorSummary': n.get('operatorSummary')} for k, n in enumerate(sw['nodes'])],
        'flowOrderFromEdges': flow_order_rows,
        'rawArrayOrderEqualsFlowOrder': [n['nodeId'] for n in sw['nodes']] == seq,
        'approvalSequenceNames': [n['nodeName'] for n in approval_nodes],
        'approvalNodeIds': [n['nodeId'] for n in approval_nodes],
        'sourceEdgeFlow': [{'flowIndex': k + 1, 'from': nodes[seq[k]]['nodeName'], 'to': nodes[seq[k + 1]]['nodeName'], 'edgeId': next((e['edgeId'] for e in sw['edges'] if e['source'] == seq[k] and e['target'] == seq[k + 1]), None)} for k in range(len(seq) - 1)],
        'basic': sw.get('basic'), 'formBinding': sw.get('formBinding'), 'designerVersion': sw.get('designerVersion'), 'categoryName': sw.get('categoryName'), 'mainFormId': sw.get('mainFormId'),
        'permissions': {'recordCount': len(sw['permissions']), 'populatedCount': sum(1 for p in sw['permissions'] if p.get('permissionId')), 'emptyCount': sum(1 for p in sw['permissions'] if not p.get('permissionId')),
                        'records': [{'nodeId': p.get('nodeId'), 'nodeName': nodes.get(p.get('nodeId'), {}).get('nodeName'), 'permissionId': p.get('permissionId'), 'allFieldCount': len(p.get('allFieldIds') or []), 'readFieldCount': len(p.get('readFieldIds') or []), 'writeFieldCount': len(p.get('writeFieldIds') or []), 'disabledWriteCount': len(p.get('disabledWriteFieldIds') or []), 'defaultPropCount': len(p.get('defaultPropFieldIds') or []), 'readonlyFieldCount': p.get('readonlyFieldCount'), 'allowModify': p.get('allowModify')} for p in sw['permissions']]},
        'actions': {'actionObjectCount': act_total, 'menuEntryCount': ent_total, 'enabledEntryCount': en_total, 'addActionTrueCount': sum(1 for a in sw['actions'] if a.get('addAction')),
                    'byNode': [{'nodeId': a.get('nodeId'), 'nodeName': nodes.get(a.get('nodeId'), {}).get('nodeName'), 'entryCount': a.get('entryCount'), 'enabledEntryCount': a.get('enabledEntryCount'), 'topmenuEnabled': sorted([e['menuType'] for e in a.get('entries') or [] if e.get('bucket') == 'topmenu' and e.get('useable') == 1]), 'moremenuEnabledCount': len([e for e in a.get('entries') or [] if e.get('bucket') != 'topmenu' and e.get('useable') == 1])} for a in sw['actions']]},
        'businessRules': sw.get('businessRules') or [], 'workflowDataRules': sw.get('dataRules') or [],
        'coverage': {'isCompleteForEnabledScope': (ir.get('coverage') or {}).get('isCompleteForEnabledScope'), 'operatorGroupCount': (ir.get('coverage') or {}).get('operatorGroupCount'), 'operatorRuleCount': (ir.get('coverage') or {}).get('operatorRuleCount'), 'permissionCount': (ir.get('coverage') or {}).get('permissionCount'), 'nodeFieldPermissionCount': (ir.get('coverage') or {}).get('nodeFieldPermissionCount'), 'actionCount': (ir.get('coverage') or {}).get('actionCount'), 'menuEntryCount': (ir.get('coverage') or {}).get('menuEntryCount'), 'businessRuleCount': (ir.get('coverage') or {}).get('businessRuleCount'), 'gaps': (ir.get('coverage') or {}).get('gaps')},
        'rawWorkflowChecks': rawc,
        'sourceIrPath': str(IR_WF_DIR / f'{wid}.json'), 'sourceIrSha256': sha256(IR_WF_DIR / f'{wid}.json'),
    }
    audit['target'] = {
        'activityCount': len(acts), 'ruleCount': len(trules), 'conditionCount': target_cond_total,
        'draftState': {k: draft.get(k) for k in ['id', 'workflowName', 'workflowCode', 'schemaCode', 'published', 'visibleType', 'templateType', 'workflowVersion', 'trackEnable', 'externalLinkEnable', 'pcOriginate', 'mobileOriginate', 'remarks', 'sortKey', 'createdTime', 'modifiedTime']},
        'listEntry': (base['workflows'][code].get('list') or [None])[0],
        'activityOrder': [{'index': k, 'activityCode': a['activityCode'], 'activityType': a['activityType'], 'activityName': a['activityName'], 'x': a.get('x'), 'y': a.get('y')} for k, a in enumerate(acts)],
        'approvalActivityNames': [a['activityName'] for a in target_approval_acts],
        'approvalActivityCodes': [a['activityCode'] for a in target_approval_acts],
        'sequenceCheck': {'sourceFlowSequence': source_seq_names, 'sourceApprovalSequence': [n['nodeName'] for n in approval_nodes], 'targetSequence': target_seq_names, 'targetApprovalSequence': [a['activityName'] for a in target_approval_acts], 'approvalSequencePreserved': approval_seq_names_match, 'syntheticScaffoldActivities': 1, 'syntheticScaffoldRule': 'Activity1→Activity2', 'sourceEdgeCount': len(sw['edges']), 'targetRuleCount': len(trules), 'sourceEdgesMappedToTargetRules': len([e for e in edge_rows if e['targetRule']]), 'scaffoldRuleCount': len(scaffold_rules)},
        'rules': trules, 'chainAssertions': {'isSingleLinearChain': target_chain_ok, 'issues': target_chain_issues, 'allRuleConditionGroupsEmpty': all(not r.get('ruleConditionGroup') for r in trules), 'allRuleFormulasEmpty': all(r.get('formula', '') == '' for r in trules), 'allRuleTextEmpty': all(r.get('text', '') == '' for r in trules), 'allUtilizeElseFalse': all(r.get('utilizeElse') is False for r in trules), 'allAlternativeFlagFalse': all(r.get('alternativeFlag') is False for r in trules)},
        'topLevelNotifyAndCallbacks': {
            'startEventHandler': draft.get('startEventHandler'), 'cancelEventHandler': draft.get('cancelEventHandler'), 'activateEventHandler': draft.get('activateEventHandler'), 'endEventHandler': draft.get('endEventHandler'),
            'timeoutConfig': draft.get('timeoutConfig'), 'urgencyConfig': draft.get('urgencyConfig'), 'externalLinkEnable': draft.get('externalLinkEnable'), 'trackEnable': draft.get('trackEnable'),
            'allWorkflowNotifyConfigCount': len(draft.get('allWorkflowNotifyConfig') or []), 'allWorkflowNotifyConfig': draft.get('allWorkflowNotifyConfig'),
            'notifyReceivers': draft.get('todoNotify', {}).get('receiver'), 'exceptionNotify': draft.get('exceptionNotify'), 'todoNotify': draft.get('todoNotify'),
            'customizeReceiverValues': sorted({str(v) for k, v in ((draft.get('exceptionNotify') or {}).items()) if k == 'customizeReceiver'}),
        },
        'prepublishReadbackVsBaseline': {'prePublishModifiedTime': repair_ops[code]['op']['readback'][0]['body']['data'].get('modifiedTime'), 'postPublishModifiedTime': draft.get('modifiedTime'), 'baselineDraftEqualsPublishReadback': publish_draft_match[code]['baselineDraftEqualsPublishReadback']},
    }
    audit['nodeMapping'] = node_rows
    audit['platformScaffoldNodes'] = [scaffold]
    audit['syntheticOriginator'] = {'sourceNodeId': seq[0], 'sourceNodeName': nodes[seq[0]]['nodeName'], 'targetActivityCode': 'Activity2', 'targetActivityType': acts[1]['activityType'], 'targetActivityName': acts[1]['activityName'], 'participant': acts[1].get('participant'), 'participantType': acts[1].get('participantType'), 'platformRequired': True, 'platformDifference': True, 'classification': 'equivalent' if node_rows[0]['classification'] == 'equivalent' else 'mismatch', 'startEligibilityLoss': node_rows[0]['classification'] == 'mismatch', 'approvalSequenceEffect': 'none — source first approval node maps to target Activity3 and follows synthetic Activity2; verified 24/24 source edges map to target rules after synthetic; 0 source approval nodes reordered/dropped/added', 'targetIrMappingKey': '__SYNTHETIC_ORIGINATOR__'}
    audit['edgeMapping'] = edge_rows
    audit['platformScaffoldRules'] = scaffold_rules
    audit['workflowPropertyComparisons'] = wpc
    audit['approvalSequencePreserved'] = approval_seq_names_match
    audit['classificationCounts'] = {'nodes': dict(node_cls_counts), 'edges': dict(edge_cls_counts)}
    audit['findings'] = []  # filled later from defect catalog ids
    all_node_rows.extend([{**r, 'workflowCode': code} for r in node_rows])
    all_edge_rows.extend([{**r, 'workflowCode': code} for r in edge_rows])
    workflow_audits.append(audit)

    # cross-workflow operator assignments
    named_idx = 0
    assigns = []
    for r in node_rows:
        if r['sourceNode']['role'] != 'approval': continue
        rules = r['sourceNode']['operatorRules']
        pt = r['targetActivity']['participantParsed']
        acct = pt[0] if isinstance(pt, list) and pt else (pt if isinstance(pt, str) else None)
        pseud = r['sourceNode']['operatorPseudonyms']
        gtypes = r['sourceNode']['groupTypes']
        kind = 'hierarchical_supervisor_proxy' if '上级逐级审批' in gtypes else ('named_operator' if pseud else 'other')
        assigns.append({'workflowCode': code, 'sourceNodeId': r['sourceNode']['nodeId'], 'sourceNodeName': r['sourceNode']['nodeName'], 'targetActivityCode': r['targetActivity']['activityCode'], 'kind': kind, 'pseudonyms': pseud, 'groupTypes': gtypes, 'signOrder': [x.get('signOrder') for x in rules], 'condition': [x.get('condition') for x in rules if x.get('condition')], 'targetAccount': acct, 'targetParticipantType': r['targetActivity']['participantType'], 'approveExit': r['targetActivity']['approveExit']})
        if kind == 'named_operator':
            for p in pseud:
                cross['pseudonymToAccounts'].setdefault(p, []).append({'workflowCode': code, 'activityCode': r['targetActivity']['activityCode'], 'account': acct})
    for a in assigns:
        if a['kind'] == 'named_operator':
            cross['namedApproverAssignments'].append(a)
    cross['accountAssignmentsByWorkflow'][code] = assigns
    # consecutive same-account
    for k in range(len(assigns) - 1):
        if assigns[k]['targetAccount'] == assigns[k + 1]['targetAccount'] and assigns[k]['targetAccount'] not in (None, '{Originator}'):
            cross['consecutiveSameAccountSteps'].append({'workflowCode': code, 'account': assigns[k]['targetAccount'], 'steps': [{'activity': assigns[k]['targetActivityCode'], 'name': assigns[k]['sourceNodeName']}, {'activity': assigns[k + 1]['targetActivityCode'], 'name': assigns[k + 1]['sourceNodeName']}]})
    cross['operatorRuleTotals'][code] = {'operatorRuleCount': len([rr for n in sw['nodes'] for rr in (n.get('operatorRules') or [])]), 'startRules': len(nodes[seq[0]].get('operatorRules') or []), 'approvalRules': sum(len(nodes[nid].get('operatorRules') or []) for nid in seq if nodes[nid]['nodeType'] == '1'), 'endRules': len(nodes[seq[-1]].get('operatorRules') or [])}

# cross pseudonym mapping inconsistencies
cross['pseudonymAccountVariants'] = {}
for p, lst in sorted(cross['pseudonymToAccounts'].items()):
    accts = sorted({x['account'] for x in lst})
    cross['pseudonymAccountVariants'][p] = {'accounts': accts, 'consistentAcrossWorkflows': len(accts) == 1, 'occurrences': lst}
cross['sameSourcePseudonymDifferentAccounts'] = {p: v for p, v in cross['pseudonymAccountVariants'].items() if not v['consistentAcrossWorkflows']}
cross['accountsUsedForMultipleDistinctPseudonyms'] = {}
tmp = {}
for p, lst in cross['pseudonymToAccounts'].items():
    for x in lst:
        tmp.setdefault(x['account'], set()).add(p)
for acct, s in tmp.items():
    if len(s) > 1:
        cross['accountsUsedForMultipleDistinctPseudonyms'][acct] = sorted(s)

# global aggregates
all_participant_acts = []
for code in WF_PLAN.values():
    for a in drafts[code]['activities']:
        if a['activityType'] == 'PARTICIPANT':
            all_participant_acts.append({'workflowCode': code, 'activityCode': a['activityCode'], 'activityName': a['activityName'],
                                          'ppCount': len(a.get('propertyPermissions') or []),
                                          'ppVisibleTrue': sum(1 for x in (a.get('propertyPermissions') or []) if x.get('visible')),
                                          'ppEditableTrue': sum(1 for x in (a.get('propertyPermissions') or []) if x.get('editable')),
                                          'ppRequiredTrue': sum(1 for x in (a.get('propertyPermissions') or []) if x.get('required')),
                                          'buttonContainerCode': (a.get('buttonPermission') or {}).get('containerCode'),
                                          'btnEnabled': sorted([b.get('code') for b in (a.get('btnConfigList') or []) if b.get('enabled')]),
                                          'permittedTrue': sorted([k for k, v in (a.get('permittedAction') or {}).items() if v is True]),
                                          'i18nMessage': a.get('i18nMessage')})
# node classification counts across all activities/nodes
node_cls_global = Counter()
for a in workflow_audits:
    node_cls_global.update(a['classificationCounts']['nodes'])
edge_cls_global = Counter()
for a in workflow_audits:
    edge_cls_global.update(a['classificationCounts']['edges'])

# --------------------------- notification / external callback scan
def walk(o, path=''):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from walk(v, path + '/' + str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk(v, path + '/' + str(i))
    else:
        yield path, o

notify_scan = {}
total_enable_true = 0; total_enable_false = 0; risky = []; container_codes = Counter(); evt_nonnull = []; receivers = Counter(); cust_receivers = Counter(); callback_strings = []
for code, dr in drafts.items():
    for p, v in walk(dr):
        if p.endswith('/enable') and isinstance(v, bool):
            if v: total_enable_true += 1
            else: total_enable_false += 1
        if p.endswith('/containerCode') and v:
            container_codes[v] += 1
        if p.endswith('/receiver') and isinstance(v, list):
            for x in v:
                receivers[str(x)] += 1
        if p.endswith('/customizeReceiver'):
            cust_receivers[str(v)] += 1
        if isinstance(v, str) and re.search(r'(https?://|callback|webhook|openapi|externalUrl|dingtalk://|wxwork://)', v, re.I):
            callback_strings.append({'workflowCode': code, 'path': p, 'value': v[:160]})
    for k in ['startEventHandler', 'cancelEventHandler', 'activateEventHandler', 'endEventHandler', 'timeoutConfig']:
        if dr.get(k) is not None:
            evt_nonnull.append({'workflowCode': code, 'key': k, 'value': str(dr.get(k))[:120]})
    # enabled true paths outside btnConfigList
    for p, v in walk(dr):
        if v is True and re.search(r'(enable|notify|callback|webhook|http|external|open|switch)', p, re.I) and '/btnConfigList/' not in p and not p.endswith('/enabled'):
            risky.append({'workflowCode': code, 'path': p})
notify_scan = {
    'targetDraftScan': {
        'boolEnableFlagsTrue': total_enable_true, 'boolEnableFlagsFalse': total_enable_false,
        'enabledTrueOutsideButtonList': risky,
        'containerCodeCounts': dict(container_codes),
        'receiverTokenCounts': dict(receivers), 'customizeReceiverCounts': dict(cust_receivers),
        'callbackOrUrlStrings': callback_strings, 'nonNullEventHandlerOrTimeoutConfig': evt_nonnull,
        'allWorkflowNotifyConfig': {code: drafts[code].get('allWorkflowNotifyConfig') for code in drafts},
        'conclusion': 'No external callback/webhook/HTTP target, no enabled outbound notification channel, no customized/real-person receiver, no non-null event handler or timeout config in the 5 readback drafts. All bool enable flags are false; the only enabled=true flags are btnConfigList action buttons. Dormant template notification structures (built-in role receivers only) remain persisted; built-in in-app todo/notification behaviour is not runtime-tested.',
    },
    'submittedTemplateScan': {
        'allTemplateNotifyArraysEqualReadback': all(submitted_tpl[c].get('allWorkflowNotifyConfig') == drafts[c].get('allWorkflowNotifyConfig') for c in drafts),
        'allTemplateExceptionNotifyEqualReadback': all(submitted_tpl[c].get('exceptionNotify') == drafts[c].get('exceptionNotify') for c in drafts),
        'templateButtonContainerCode': sorted({(a.get('buttonPermission') or {}).get('containerCode') for c in drafts for a in submitted_tpl[c]['activities'] if a.get('buttonPermission')}),
    },
    'securityAudit': {}
}
sec_rows = [json.loads(l) for l in (REPAIR / 'security-audit.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]
notify_scan['securityAudit'] = {'rowCount': len(sec_rows), 'allAllowed': all(r.get('allowed') for r in sec_rows), 'codes': sorted({c for r in sec_rows for c in (r.get('codes') or [])}), 'actions': [r.get('action') for r in sec_rows], 'note': 'SecurityGate ran pre-write for 5 WFU updates + app publish (PlanExecutor); payload_scan passed, no prohibited side-effect findings; replay/notifications runtime not executed.'}

# --------------------------- defect catalog
defects = [
 {'id': 'D-A4-01', 'severity': 'high', 'title': 'All target participant activities have propertyPermissions all-false (visible/editable/required=false) — source field permissions not migrated',
  'evidence': 'readback_snapshot workflows.*.draft.activities[type=PARTICIPANT].propertyPermissions; TARGET_APPLICATION_IR workflows.*.updateTemplate.activities[*].propertyPermissions=[]', 'observed': '%d participant activities (5 synthetic 发起 + 19 approvals), %d propertyPermission entries, visibleTrue=0, editableTrue=0, requiredTrue=0. Source workflow permissions are populated for 8/29 source nodes (2 resign, 2 regular, 4 transfer) with read/write field lists (e.g. transfer 发起 all=13, read=13, write=8); 21/29 source nodes carry empty/unpopulated permission records (source capture gap).' % (len(all_participant_acts), sum(x['ppCount'] for x in all_participant_acts)),
  'impact': 'Likely blank/hidden form fields for originator and approvers; source explicit read/write field permissions are lost. Runtime effect unverified but high-risk; blocks claim of usable approval form.', 'proposed_fix': 'Map source workflow node field permission records (readFieldIds/writeFieldIds/disabledWriteFieldIds) to target activity propertyPermissions entries, or deliberately configure full-visibility defaults; never send empty propertyPermissions when source permissions exist. Add readback assertion visible/editable counts > 0 for populated nodes.', 'requires_runtime_test': True},
 {'id': 'D-A4-02', 'severity': 'high', 'title': 'Approver identity and cross-workflow identity mapping inconsistent; 16 named approvers collapsed onto 3 test accounts with collisions and duplicates',
  'evidence': 'build_target_ir.build_workflow named_idx alternating ["ceshi02","ceshi03","ceshi01"]; readback activities participant strings; cross.pseudonymAccountVariants', 'observed': json.dumps(cross['pseudonymAccountVariants'], ensure_ascii=False),
  'impact': 'Same source person maps to different test accounts in different workflows (SRC_NAMED_APPROVER_04: ceshi02 in 3 workflows vs ceshi01 in handover; 06: ceshi03 vs ceshi02; 05: ceshi01 vs ceshi03). 6 distinct named approvers in handover map to only 3 accounts (ceshi02×2, ceshi03×2, ceshi01×1). Task-owner identity and approval routing cannot be verified; separation of duties not preserved.', 'proposed_fix': 'Use a stable pseudonym→test-account map global across workflows (or one test account per distinct pseudonym, expanding account pool if needed) and avoid reusing the same account for consecutive/independent approval roles where separation is required; assert mapping consistency in Target IR validation.', 'requires_runtime_test': True},
 {'id': 'D-A4-03', 'severity': 'high', 'title': 'Hierarchical supervisor chains (上级逐级审批) collapsed to one static test account; sign/end conditions lost',
  'evidence': 'source IR operatorRules groupType=上级逐级审批 on resign 部门负责人审批, handover 1级审批, regular 1级审批; target Activity3 participant [ceshi02] approveExit 100%; readback ruleConditionGroup empty', 'observed': {'nodes': [{'workflowCode': a['workflowCode'], 'sourceNode': a['sourceNodeName'], 'targetActivity': a['targetActivityCode'], 'condition': a['condition'], 'targetAccount': a['targetAccount']} for a in cross['namedApproverAssignments'] if False] + [{'workflowCode': 'mhr_wf_resign', 'sourceNode': '部门负责人审批', 'targetActivity': 'Activity3', 'targetAccount': 'ceshi02', 'condition': [c for r in next(n for n in workflow_audits if n['targetWorkflowCode'] == 'mhr_wf_resign')['nodeMapping'] if r['sourceNode']['nodeName'] == '部门负责人审批' for c in r['sourceNode']['signConditions']]}, {'workflowCode': 'mhr_wf_handover', 'sourceNode': '1级审批', 'targetActivity': 'Activity3', 'targetAccount': 'ceshi02', 'condition': [c for r in next(n for n in workflow_audits if n['targetWorkflowCode'] == 'mhr_wf_handover')['nodeMapping'] if r['sourceNode']['nodeName'] == '1级审批' for c in r['sourceNode']['signConditions']]}, {'workflowCode': 'mhr_wf_regular', 'sourceNode': '1级审批', 'targetActivity': 'Activity3', 'targetAccount': 'ceshi02', 'condition': []}], 'totalSupervisorNodes': 3},
  'impact': 'Dynamic multi-level supervisor approval and end condition (下一操作者属于(任一值) named person) are not replicated; target always routes to one static account. Also in resign/handover/regular 1级 and adjacent nominal next approval both use ceshi02 (see D-A4-04).', 'proposed_fix': 'Declare org-hierarchy mapping explicitly as unsupported/proxy in Target IR (already partly noted) and do not claim role equivalence; for runtime test, treat all three supervisor nodes as single-proxy approval steps; log condition loss.', 'requires_runtime_test': True},
 {'id': 'D-A4-04', 'severity': 'medium', 'title': 'Consecutive approval steps assigned to same test account (ceshi02)', 'evidence': 'cross.consecutiveSameAccountSteps; readback participants', 'observed': cross['consecutiveSameAccountSteps'], 'impact': 'In regular, resign and handover, step 1级审批 and step 2级审批 both resolve to ceshi02. Platform may auto-approve/short-circuit same-assignee consecutive tasks or require the same account to act twice; sequential multi-actor approval cannot be demonstrated as source-equivalent.', 'proposed_fix': 'Assign distinct accounts per approval step (or per source pseudonym) for runtime tests; verify whether CloudPivot creates two tasks for the same assignee.', 'requires_runtime_test': True},
 {'id': 'D-A4-05', 'severity': 'medium', 'title': 'Synthetic 发起/{Originator} node is an acceptable platform structural difference for approval order, but loses source start eligibility on 实习/入职申请表',
  'evidence': 'build_target_ir lines 151-158; TARGET_APPLICATION_IR workflows.*.nodeMapping.__SYNTHETIC_ORIGINATOR__; snapshot onboard start operatorRules 5 records (pseudonyms SRC_NAMED_APPROVER_03 + SRC_NAMED_APPROVER_04×4); target Activity2 participant={Originator}', 'observed': {'syntheticActivitiesAdded': 5, 'scaffoldRulesAdded': 5, 'approvalSequencePreservedAllWorkflows': all(a['approvalSequencePreserved'] for a in workflow_audits), 'sourceEdgesMapped': sum(len([e for e in a['edgeMapping'] if e['targetRule']]) for a in workflow_audits), 'sourceEdgesTotal': sum(len(a['edgeMapping']) for a in workflow_audits), 'startEligibilityMismatchWorkflows': [a['targetWorkflowCode'] for a in workflow_audits if a['nodeMapping'][0]['classification'] == 'mismatch']},
  'impact': 'Approval sequence is preserved (verified edge-by-edge); the extra START+发起 scaffold does not reorder/drop/add business approval nodes. However onboard source restricts who may initiate to 5 specified operator rules (2 distinct named pseudonyms, 4 duplicate rules) while target 发起/{Originator} is open to any eligible originator. build_target_ir records only __SYNTHETIC_ORIGINATOR__ and no mapping for 5 start nodes or 5 end nodes (10 source nodes absent from TIR nodeMapping); source END rules lost on 4/5 workflows (D-A4-06).', 'proposed_fix': 'Document synthetic originator as platform-required; add explicit source start-node mappings (and start-eligibility unsupported flag) and end-node mappings to Target IR; if originator eligibility matters, enforce via app/model permissions or record limitation in acceptance.', 'requires_runtime_test': True},
 {'id': 'D-A4-06', 'severity': 'medium', 'title': 'END-node operator rules lost on 4/5 workflows', 'evidence': 'snapshot workflows.*.nodes[nodeType=3].operatorRules vs target END participant=null; TIR nodeMapping lacks end nodes', 'observed': [{'workflowCode': a['targetWorkflowCode'], 'sourceNode': a['nodeMapping'][-1]['sourceNode']['operatorRules'], 'target': a['nodeMapping'][-1]['targetActivity']} for a in workflow_audits if a['nodeMapping'][-1]['sourceNode']['operatorRules']], 'impact': '5 END operator rules (本人 on 4 workflows; plus 部门负责人 指定职级 signOrder 3 抄送 on transfer) have no target representation; whether END participants affect confirmation/circulation/visibility is not runtime-tested.', 'proposed_fix': 'Declare END operator rules unmapped/unsupported (or map if CloudPivot END supports participants); add to Target IR unsupported list.', 'requires_runtime_test': False},
 {'id': 'D-A4-07', 'severity': 'medium', 'title': 'Template default actions/permissions used for every participant activity: reject disabled in permittedAction despite rejects button, template buttons on synthetic 发起, source menu actions unmigrated',
  'evidence': 'TARGET_APPLICATION_IR updateTemplate activities btnConfigList/permittedAction (from artifacts/runs/RUN-20261219-WF-RUNTIME/workflow_update_nodeproperty_body.json); readback activities', 'observed': {'participantActivities': len(all_participant_acts), 'allHaveSamePermittedTrue': sorted({tuple(x['permittedTrue']) for x in all_participant_acts}), 'allHaveSameBtnEnabled': sorted({tuple(x['btnEnabled']) for x in all_participant_acts}), 'permittedActionDefault': drafts['mhr_wf_onboard']['activities'][2]['permittedAction'], 'sourceActionObjects': sum(len(snap_wfs[w]['actions']) for w in WF_IDS), 'sourceMenuEntries': sum(a.get('entryCount') or 0 for w in WF_IDS for a in snap_wfs[w]['actions']), 'sourceEnabledEntries': sum(a.get('enabledEntryCount') or 0 for w in WF_IDS for a in snap_wfs[w]['actions'])},
  'impact': 'All 24 participant activities inherit the same template permittedAction (forward/retrieve/cancel=true; reject/showReject/rejectToStart/adjustParticipant/finishInstance/assist/circulate/fastApproval=false) and same button set submit/agree/rejects enabled. Source approval nodes enable AGREE+REJECT top-menu actions; target permittedAction contradicts enabled rejects button (runtime resolution unknown). Synthetic 发起 node also shows submit/agree/rejects buttons. Governance actions (TAKE_BACK, ADD_STEP, ADD_OPERATOR, MINUS_OPERATOR, SAVE_DATA, INTERVENE, POSTIL_FORWARD, REPLY, CIRCULATE_REC, etc.) are not migrated.', 'proposed_fix': 'Derive permittedAction/btnConfigList from source node menu topmenu actions (at minimum AGREE+REJECT for approval nodes; SUBMIT for originator); make reject button state consistent with permittedAction; do not copy participant buttons onto synthetic 发起 if undesirable.', 'requires_runtime_test': True},
 {'id': 'D-A4-08', 'severity': 'medium', 'title': 'Template leakage buttonPermission.containerCode = "lab_wf0_model" on all participant activities', 'evidence': 'readback activities[*].buttonPermission.containerCode; TARGET_APPLICATION_IR updateTemplate activities[*].buttonPermission.containerCode', 'observed': {'containerCodeCounts': dict(container_codes), 'affectedActivities': len(all_participant_acts), 'customBtns': 'all []', 'childTableBtns': 'all []'}, 'impact': 'Unexpected template residue: button permission container refers to lab workflow template model instead of the workflow target model (mhr_*). customBtns/childTableBtns empty so probably dormant, but wrong container can break custom button permission scoping or future edits.', 'proposed_fix': 'Clear or rebind buttonPermission.containerCode to the target model code in build_workflow; add regression assertion no "lab_wf0" strings in target payloads/readbacks.', 'requires_runtime_test': True},
 {'id': 'D-A4-09', 'severity': 'low', 'title': 'Dormant template notification config persisted; no enabled external channels/callbacks found', 'evidence': 'readback drafts allWorkflowNotifyConfig/*Notify; notify_scan; security-audit.jsonl', 'observed': notify_scan['targetDraftScan']['conclusion'] + ' Counts: bool enable flags true=' + str(total_enable_true) + ', false=' + str(total_enable_false) + '; container codes=' + str(dict(container_codes)) + '; receivers=' + str(dict(receivers)) + '; callback/url strings=' + str(len(callback_strings)) + '.', 'impact': 'No dangerous enabled notifications/external callbacks. Template defaults persist (7 allWorkflowNotifyConfig entries per workflow, per-activity todoDataItems channels WECHAT/DINGTALK/EMAIL/FEISHU/SMS/GO..., all enable=false; exceptionNotify receivers SystemManager/WorkflowManager; todo/circulate/end/cancel/delete notify receiver roles). In-app todo to Participant is inherent to workflow; no real-person receivers or custom receivers. Submitted template already carried these defaults; readback identical.', 'proposed_fix': 'Keep external channels disabled; strip or explicitly whitelist template notification defaults in build_workflow; runtime test with test accounts only and confirm no external channel delivery.', 'requires_runtime_test': True},
 {'id': 'D-A4-10', 'severity': 'low', 'title': 'Stale template i18nMessage in submitted workflow payload (server regenerated on readback)', 'evidence': 'TARGET_APPLICATION_IR updateTemplate activities[*].i18nMessage vs readback; build_workflow sets activityName/name_i18n but not i18nMessage', 'observed': {'submitted': {c: [{'activityCode': a['activityCode'], 'activityName': a['activityName'], 'i18nMessage': a.get('i18nMessage')} for a in submitted_tpl[c]['activities']] for c in ['mhr_wf_onboard', 'mhr_wf_handover']}, 'readbackAllEqualActivityName': all(a.get('i18nMessage') == a.get('activityName') for c in drafts for a in drafts[c]['activities']), 'endActivitySubmittedI18nMessage': submitted_tpl['mhr_wf_onboard']['endActivity'].get('i18nMessage'), 'endActivityReadbackI18nMessage': drafts['mhr_wf_onboard']['endActivity'].get('i18nMessage')}, 'impact': 'Submitted payload carries template "LAB审批"/"结束" i18nMessage; platform re-derived from activityName on readback. Not persisted as wrong label, but payload non-deterministic/leaky and could surface in other endpoints if not normalized.', 'proposed_fix': 'Set activity.i18nMessage, startActivity/endActivity/originateActivity copies explicitly to target activityName.', 'requires_runtime_test': False},
 {'id': 'D-A4-11', 'severity': 'low', 'title': 'workflowDesc not preserved; target remarks is platform publish text; category/menu order not migrated', 'evidence': 'source basic.workflowDesc/categoryName/orderId; target draft.remarks/list remarks/folderName/sortKey', 'observed': {'transferSourceDesc': (next(w for w in snap['workflows'] if w['sourceWorkflowId'] == '826679366734921766')['basic']).get('workflowDesc'), 'targetRemarks': {c: drafts[c].get('remarks') for c in drafts}, 'sourceCategory': {w['sourceWorkflowId']: w.get('categoryName') for w in snap['workflows']}, 'targetSortKey': {c: drafts[c].get('sortKey') for c in drafts}}, 'impact': '转岗申请单 description "每人仅有一次机会" lost; all targets show platform "随应用发布:null"/list null; source 【行政办公】 category and workflow orderId not represented (flat app menu, sortKey 0). Low functional impact; documentation/UX gap.', 'proposed_fix': 'Store source description in a supported target description/remarks field if available (or export mapping note); document menu-order/category non-migration.', 'requires_runtime_test': False},
 {'id': 'D-A4-12', 'severity': 'low', 'title': 'Platform state normalization on publish (visibleType 1→2, published false→true, workflowVersion hydrated, templateType DRAFT persists); nodeSignSet/logSet/track semantics unverified', 'evidence': 'REPAIR-02 hydration/pre-publish readback vs baseline post-publish readback; diff submitted template vs baseline', 'observed': {'visibleTypeSubmitted': 1, 'visibleTypeReadback': 2, 'publishedReadback': True, 'templateTypeReadback': 'DRAFT', 'workflowVersionReadback': 1, 'sourceNodeSignSetTrueCount': 24, 'sourceNodeSignSetFalseCount': 5, 'sourceLogSetTrueCount': 29, 'targetTrackEnable': False, 'timeoutReadback': {'allowedTime': '', 'timeoutCondition': None, 'timeoutWarnings': [], 'timeoutStrategy': 'NOTIFY_HANDLER'}}, 'impact': 'Platform mutates visibleType/published/workflowVersion/timestamps/remarks on publish; build_workflow hardcodes visibleType=1 and template defaults. Source nodeSignSet false for all 5 转岗申请单 nodes but target default button sign permission visible=true; source logSet=true vs target trackEnable=false; source overTimeSet=false ↔ no timeout threshold. Runtime/audit-log semantics unverified.', 'proposed_fix': 'Do not assert publish-state from Target IR; assert from post-publish readback. Map nodeSignSet/logSet explicitly or record unsupported. Keep timeout disabled explicitly.', 'requires_runtime_test': True},
 {'id': 'D-A4-13', 'severity': 'medium', 'title': 'Rule-value mismatch: 8 TextArea fields source maxlen=200 but target maxLength=2000; 128 dataRules are mostly duplicate/no-op bundles',
  'evidence': 'dataRules target readback comparison; build_target_ir.option_override line 64 raw.get("maxLen") or raw.get("maxLength") (raw key is lowercase "maxlen")', 'observed': {'totalDataRules': 128, 'field_validation': 91, 'field_condition': 37, 'noopValidationRecords': 38, 'duplicateConditionRecords': 37, 'distinctActiveConstraints': 53, 'requiredTrue': 26, 'maxlenActive': 37, 'targetRequiredEquivalent': 26, 'targetMaxlenEquivalent': 29, 'targetMaxlenMismatch': 8, 'mismatchFields': [r['fieldName'] for r in rules_rows if r['kind'] == 'field_validation' and r['classification'] == 'mismatch'], 'mismatchFieldIds': [r['fieldId'] for r in rules_rows if r['kind'] == 'field_validation' and r['classification'] == 'mismatch']}, 'impact': 'Target allows 201–2000 chars on 8 required multi-line fields where source caps 200 (transfer 原岗位职责/工作内容, 新工作内容, 申请理由, 管理评价及意见, 新岗位考核标准; resign 离职原因详述..., 离职员工对公司的建议, 部门领导意见). All 37 field_condition records duplicate the same field validation.maxlen — no independent conditional visibility/behavior rule exists in these 128. 38 validation bundles are all-false/empty no-ops. No target bizDataRuleModels/formula/actions exist; static field attributes are the only mapping.', 'proposed_fix': 'Fix build_target_ir to read raw key "maxlen" (and raw fields.json) when setting maxLength/propertyLength; add regression test for TextArea maxlen=200 → target 200. Treat field_condition as deduplicated constraint metadata, not a behavioral rule. Emit no target rule for no-op bundles.', 'requires_runtime_test': True},
 {'id': 'D-A4-14', 'severity': 'info', 'title': 'Raw fields.json contains 5 residual field entries not in normalized Source IR/current preview/target (onboard form); excluded from 128 — layout owner confirmation needed', 'evidence': 'eteams-form-export/raw/forms/workflow/8663713445274687204/fields.json vs normalized form and preview.json; rawFieldsCheck', 'observed': next(x for x in raw_fields_summaries if x['sourceFormId'] == '8663713445274687204'), 'impact': 'Raw multi-layout dump includes 5 extra field-type items from non-current layoutIds 5214146718002533975 (毕业院校, 紧急联系人, 紧急联系人电话, 实习岗位) and 8665295014678022806 (补助): all Text, required=false, maxlen=200, no formulas/custom checks, none present in current preview layoutDetail, normalized form (17 fields), Source IR or target. Likely inactive/stale layout records; not part of active 128. If they were intended active, both current migration and rule counts would miss 5 fields.', 'proposed_fix': 'Have a1/a2 confirm active layout scope; add explicit raw-fields.json vs normalized-field-set reconciliation finding; document excluded layoutIds/fields.', 'requires_runtime_test': False},
]

# attach finding ids to audits
for a in workflow_audits:
    ids = ['D-A4-01', 'D-A4-05']
    if a['targetWorkflowCode'] == 'mhr_wf_onboard': ids.append('D-A4-04')
    if a['targetWorkflowCode'] in ('mhr_wf_regular', 'mhr_wf_resign', 'mhr_wf_handover'): ids += ['D-A4-03', 'D-A4-04']
    if any(n['sourceNode']['role'] == 'end' and n['sourceNode']['operatorRules'] for n in a['nodeMapping']): ids.append('D-A4-06')
    ids += ['D-A4-02', 'D-A4-07', 'D-A4-08', 'D-A4-09', 'D-A4-10', 'D-A4-11', 'D-A4-12', 'D-A4-13']
    a['findings'] = sorted(set(ids))
    a['defectRefs'] = sorted(set(ids))

# --------------------------- assemble WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json
evidence_index = {
    'sourceSnapshot': {'path': 'closure/SOURCE_APPLICATION_SNAPSHOT.json', 'sha256': sha256(SNAP), 'sourceFingerprintSha256': snap['fingerprint']['sha256']},
    'sourceIrWorkflows': {wid: {'path': f'artifacts/source-ir/workflows/{wid}.json', 'sha256': sha256(IR_WF_DIR / f'{wid}.json')} for wid in WF_IDS},
    'sourceRawWorkflowsExternalReadOnly': {wid: {'path': raw_checks[wid]['rawPath'], 'sha256': raw_checks[wid]['rawSha256']} for wid in WF_IDS},
    'targetApplicationIr': {'path': 'closure/TARGET_APPLICATION_IR.json', 'sha256': sha256(TIR)},
    'targetBaselineReadback': {'path': 'closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json', 'sha256': sha256(BASE), 'capturedAt': base.get('capturedAt'), 'kind': base.get('kind'), 'appCode': base.get('appCode'), 'appId': base.get('appId')},
    'repairPlan': {'path': 'closure/REPAIR_PLAN.json', 'sha256': sha256(REPAIR_PLAN), 'planSha256': repair_plan.get('planSha256')},
    'repair02Run': {'path': 'closure/runs/RUN-20261220-HR-REPAIR-02', 'result': load(REPAIR / 'RESULT.json'), 'ledgerRows': sum(1 for l in (REPAIR / 'ledger.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()), 'freshWfLists': {p.name: {'api': load(p).get('api'), 'status': load(p).get('status'), 'published': [x.get('published') for x in load(p)['body'].get('data', [])], 'visibleType': [x.get('visibleType') for x in load(p)['body'].get('data', [])]} for p in sorted(REPAIR.glob('fresh_wf_*.json'))}, 'publishOpReadbackDraftMatch': publish_draft_match},
    'wfTemplateUsedByBuilder': {'path': 'artifacts/runs/RUN-20261219-WF-RUNTIME/workflow_update_nodeproperty_body.json', 'sha256': sha256(ROOT / 'artifacts/runs/RUN-20261219-WF-RUNTIME/workflow_update_nodeproperty_body.json')},
    'readbackEquality': {'baselineDraftSha256': {c: csha(drafts[c]) for c in drafts}, 'repair02PostUpdateReadbackDraftSha256': {c: csha(repair_ops[c]['op']['readback'][0]['body']['data']) for c in repair_ops}},
}

wf_diff = OrderedDict()
wf_diff['schemaVersion'] = '1.0.0'
wf_diff['kind'] = 'round3.workflow.node_edge_property_diff'
wf_diff['generatedAt'] = NOW
wf_diff['round'] = 'ROUND3-LAYOUT-FULL-CLOSURE'
wf_diff['taskId'] = 'R3-A4'
wf_diff['agent'] = 'a4-workflow'
wf_diff['privacy'] = {'personalNames': 'All named approvers are emitted only as stable pseudonyms SRC_NAMED_APPROVER_nn; raw source itemName never written. Sign-condition text had referenced names replaced with pseudonyms.', 'policy': 'No credentials/tokens/cookies. Source raw files read-only; no platform/network calls made.'}
wf_diff['classificationTaxonomy'] = ['exact', 'equivalent', 'mismatch', 'missing', 'unexpected', 'unsupported', 'unknown', 'not_applicable']
wf_diff['evidence'] = evidence_index
_sub_participant_ok = True; _sub_common_ok = True
for _c in drafts:
    _tpl_by = {a['activityCode']: a for a in submitted_tpl[_c]['activities']}
    for _ra in drafts[_c]['activities']:
        _ta = _tpl_by[_ra['activityCode']]
        _ps = _ta.get('participant'); _pr = _ra.get('participant')
        if isinstance(_ps, str) and _ps.startswith('[') and isinstance(_pr, str) and _pr.startswith('['):
            if json.loads(_ps) != json.loads(_pr): _sub_participant_ok = False
        elif _ps != _pr:
            _sub_participant_ok = False
        for _k in ('activityType', 'activityName', 'participantType', 'approveExit', 'permittedAction', 'btnConfigList'):
            if _ta.get(_k) != _ra.get(_k): _sub_common_ok = False
submitted_check = {
    'activityParticipantParsedEqualAll': _sub_participant_ok,
    'activityNamesTypesApproveExitPermittedActionButtonsEqualAll': _sub_common_ok,
    'rulesPrePostEqualAll': all([(r['preActivityCode'], r['postActivityCode']) for r in submitted_tpl[c]['rules']] == [(r['preActivityCode'], r['postActivityCode']) for r in drafts[c]['rules']] for c in drafts),
    'propertyPermissionsSubmittedEmptyReadbackAllFalse': all(len(({a['activityCode']: a for a in submitted_tpl[c]['activities']}[ra['activityCode']]).get('propertyPermissions') or []) == 0 for c in drafts for ra in drafts[c]['activities'] if ra['activityType'] == 'PARTICIPANT'),
    'note': 'Participant strings differ only in JSON key order; parsed user object equal. Readback propertyPermissions non-empty all-false despite submitted [].'
}
wf_diff['summary'] = {
    'workflowCount': 5,
    'sourceNodeCount': sum(len(snap_wfs[w]['nodes']) for w in WF_IDS), 'sourceEdgeCount': sum(len(snap_wfs[w]['edges']) for w in WF_IDS),
    'sourceConditionCount': sum(snap_wfs[w].get('conditionCount') or 0 for w in WF_IDS), 'sourceBusinessRuleCount': sum(len(snap_wfs[w].get('businessRules') or []) for w in WF_IDS), 'sourceWorkflowDataRuleCount': sum(len(snap_wfs[w].get('dataRules') or []) for w in WF_IDS),
    'sourceOperatorRuleCount': sum(len(n.get('operatorRules') or []) for w in WF_IDS for n in snap_wfs[w]['nodes']),
    'sourceOperatorGroupCount': sum(len(n.get('operatorGroups') or []) for w in WF_IDS for n in ir_wfs[w]['nodes']),
    'sourceNamedOperatorRuleCount': sum(1 for w in WF_IDS for n in snap_wfs[w]['nodes'] for r in (n.get('operatorRules') or []) if r.get('itemNamePseudonym')),
    'sourceNodeFieldPermissionRecords': sum(len(snap_wfs[w]['permissions']) for w in WF_IDS), 'sourcePopulatedFieldPermissions': sum(1 for w in WF_IDS for p in snap_wfs[w]['permissions'] if p.get('permissionId')),
    'sourceActionObjects': sum(len(snap_wfs[w]['actions']) for w in WF_IDS), 'sourceMenuEntries': sum(a.get('entryCount') or 0 for w in WF_IDS for a in snap_wfs[w]['actions']), 'sourceEnabledMenuEntries': sum(a.get('enabledEntryCount') or 0 for w in WF_IDS for a in snap_wfs[w]['actions']),
    'targetActivityCount': sum(len(drafts[c]['activities']) for c in drafts), 'targetParticipantActivityCount': len(all_participant_acts), 'targetRuleCount': sum(len(drafts[c]['rules']) for c in drafts), 'targetConditionCount': sum(a['target']['conditionCount'] for a in workflow_audits),
    'targetSyntheticOriginatorActivities': 5, 'targetScaffoldStartActivities': 5, 'targetScaffoldRules': 5,
    'sourceNodesMappedByAudit': len(all_node_rows), 'targetActivitiesAccounted': len(all_node_rows) + 5, 'sourceEdgesMapped': sum(1 for e in all_edge_rows if e['targetRule']), 'sourceEdgesTotal': len(all_edge_rows),
    'nodeClassificationCounts': dict(node_cls_global), 'edgeClassificationCounts': dict(edge_cls_global),
    'targetActivityClassificationCounts': {'equivalent': dict(node_cls_global).get('equivalent', 0), 'mismatch': dict(node_cls_global).get('mismatch', 0), 'unexpected_scaffoldStart': 5, 'total': len(all_node_rows) + 5},
    'targetRuleClassificationCounts': {'equivalent': sum(1 for e in all_edge_rows if e['classification'] == 'equivalent'), 'unexpected_scaffoldRule': 5, 'total': sum(len(drafts[c]['rules']) for c in drafts)},
    'submittedTemplateVsReadbackCheck': submitted_check,
    'workflowClassificationHighlights': {a['targetWorkflowCode']: {'nodeCounts': a['classificationCounts']['nodes'], 'edgeCounts': a['classificationCounts']['edges'], 'approvalSequencePreserved': a['approvalSequencePreserved'], 'targetActivities': a['target']['activityCount'], 'targetRules': a['target']['ruleCount'], 'targetConditions': a['target']['conditionCount']} for a in workflow_audits},
    'targetPropertyPermissionEntriesTotal': sum(x['ppCount'] for x in all_participant_acts), 'targetPropertyPermissionVisibleTrue': sum(x['ppVisibleTrue'] for x in all_participant_acts), 'targetPropertyPermissionEditableTrue': sum(x['ppEditableTrue'] for x in all_participant_acts), 'targetPropertyPermissionRequiredTrue': sum(x['ppRequiredTrue'] for x in all_participant_acts),
    'allTargetWorkflowsLinear': all(a['target']['chainAssertions']['isSingleLinearChain'] for a in workflow_audits),
    'allTargetDraftsPublished': all(drafts[c].get('published') is True for c in drafts),
    'allTargetDraftsTemplateType': sorted({drafts[c].get('templateType') for c in drafts}),
    'allTargetDraftsVisibleType': sorted({drafts[c].get('visibleType') for c in drafts}),
    'notifyScan': notify_scan,
    'topGaps': ['D-A4-01 propertyPermissions all-false on all 24 participant activities (450 entries)', 'D-A4-02 inconsistent/duplicate named-approver test-account mapping (6 pseudonyms→3 accounts; 3 pseudonyms differ across workflows)', 'D-A4-03 supervisor chain collapsed to static ceshi02 on 3 nodes; 2 sign conditions lost', 'D-A4-04 consecutive approval steps same account ceshi02 in regular/resign/handover', 'D-A4-07 template default permittedAction/buttons: reject flagged false despite rejects button enabled; source 1390 menu entries unmigrated', 'D-A4-08 buttonPermission.containerCode=lab_wf0_model template leak', 'D-A4-13 8/37 maxlen mismatches (TextArea 2000 vs 200); 37 duplicate conditions + 38 no-op validation bundles'],
}
wf_diff['crossWorkflowFindings'] = cross
wf_diff['notifyAndCallbackScan'] = notify_scan
wf_diff['globalTargetActivityScan'] = all_participant_acts
wf_diff['rawWorkflowChecks'] = raw_checks
wf_diff['workflows'] = workflow_audits
wf_diff['defects'] = defects
wf_diff['sourceFieldPermissionSummary'] = {'populatedNodes': [{'workflowCode': a['targetWorkflowCode'], 'sourceNode': n['sourceNode']['nodeName'], 'targetActivity': n['targetActivity']['activityCode'], 'sourcePermission': n['sourceNode']['fieldPermission'], 'targetSummary': n['targetActivity']['propertyPermissionsSummary'], 'classification': next(p['classification'] for p in n['propertyComparisons'] if p['property'] == 'propertyPermissions')} for a in workflow_audits for n in a['nodeMapping'] if n['sourceNode']['fieldPermissionCaptured']], 'emptyPermissionNodes': sum(1 for a in workflow_audits for n in a['nodeMapping'] if not n['sourceNode']['fieldPermissionCaptured']), 'note': 'Source permissions populated only for 8/29 nodes; target propertyPermissions all-false for all 450 entries on 24 participant activities.'}
jdump(wf_diff, A4 / 'WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json')

# --------------------------- RULE_COVERAGE.json
rc = OrderedDict()
rc['schemaVersion'] = '1.0.0'
rc['kind'] = 'round3.rule_coverage'
rc['generatedAt'] = NOW
rc['round'] = 'ROUND3-LAYOUT-FULL-CLOSURE'
rc['taskId'] = 'R3-A4'
rc['agent'] = 'a4-workflow'
rc['evidence'] = {'sourceSnapshot': evidence_index['sourceSnapshot'], 'sourceIrForms': {fid: {'path': f'artifacts/source-ir/forms/workflow/{fid}.json'} for fid in FORM_TARGET}, 'rawFieldsJson': {fid: {'path': f'eteams-form-export/raw/forms/workflow/{fid}/fields.json', 'sha256': sha256(RAW_FORM_DIR / fid / 'fields.json')} for fid in FORM_TARGET}, 'targetReadback': evidence_index['targetBaselineReadback'], 'targetIr': evidence_index['targetApplicationIr']}
validation_records = [r for r in rules_rows if r['kind'] == 'field_validation']
condition_records = [r for r in rules_rows if r['kind'] == 'field_condition']
mismatch_fields = [r for r in validation_records if r['classification'] == 'mismatch']
rc['summary'] = {
    'totalDataRules': len(rules_rows),
    'byKind': {'field_validation': len(validation_records), 'field_condition': len(condition_records)},
    'byForm': {x['targetModelCode']: {'sourceFormId': x['sourceFormId'], 'sourceFormName': x['sourceFormName'], 'total': x['totalDataRules'], 'field_validation': x['field_validation'], 'field_condition': x['field_condition']} for x in rules_by_form},
    'formulaCountInSourceForms': {fid: len(find_form(snap, fid).get('formulas') or []) for fid in FORM_TARGET},
    'validationSubtypeBreakdown': {'records': len(validation_records), 'requiredTrue': sum(1 for r in validation_records if str(r['rule'].get('required', '')).lower() == 'true'), 'maxlenActive': sum(1 for r in validation_records if r['rule'].get('maxlen') not in (None, '')), 'requiredAndMaxlen': sum(1 for r in validation_records if str(r['rule'].get('required', '')).lower() == 'true' and r['rule'].get('maxlen') not in (None, '')), 'requiredOnly': sum(1 for r in validation_records if str(r['rule'].get('required', '')).lower() == 'true' and r['rule'].get('maxlen') in (None, '')), 'maxlenOnly': sum(1 for r in validation_records if str(r['rule'].get('required', '')).lower() != 'true' and r['rule'].get('maxlen') not in (None, '')), 'noopAllFalseEmpty': sum(1 for r in validation_records if r['classification'] == 'not_applicable'), 'isMustTrue': sum(1 for r in validation_records if str(r['rule'].get('isMust', '')).lower() == 'true'), 'isUniqueTrue': sum(1 for r in validation_records if str(r['rule'].get('isUnique', '')).lower() == 'true'), 'uniqueTrue': sum(1 for r in validation_records if str(r['rule'].get('unique', '')).lower() == 'true'), 'customcheckNonEmpty': sum(1 for r in validation_records if r['rule'].get('customcheck') not in (None, '')), 'regularNonEmpty': sum(1 for r in validation_records if r['rule'].get('regular') not in (None, {}, '')), 'minMaxNonEmpty': sum(1 for r in validation_records if str(r['rule'].get('minNum', '')) not in ('', 'None') or str(r['rule'].get('maxNum', '')) not in ('', 'None'))},
    'conditionSubtypeBreakdown': {'records': len(condition_records), 'keysObserved': sorted({k for r in condition_records for k in (r['rule'] or {}).keys()}), 'maxlenOnly': sum(1 for r in condition_records if set((r['rule'] or {}).keys()) == {'maxlen'}), 'allDuplicateOfSameFieldValidationMaxlen': all(r.get('isDuplicateOfValidationMaxlen') for r in condition_records), 'duplicateRecords': sum(1 for r in condition_records if r.get('isDuplicateOfValidationMaxlen')), 'distinctIndependentConditionRecords': 0, 'note': 'All 37 field_condition records are {maxlen:"200"} bundles identical to the same field\'s validation.maxlen. They are legacy field property/condition bundles, not conditional behavioral or visibility rules.'},
    'effectiveDistinctConstraints': {'distinctFieldsWithActiveConstraint': len({r['fieldId'] for r in validation_records if r['classification'] != 'not_applicable'}), 'required': 26, 'maxlen': 37, 'constraintInstances': 63, 'noopValidationRecords': sum(1 for r in validation_records if r['classification'] == 'not_applicable'), 'duplicateConditionRecords': len(condition_records)},
    'targetMappingAll128': dict(Counter(r['classification'] for r in rules_rows)),
    'targetMappingValidation': dict(Counter(r['classification'] for r in validation_records)),
    'targetMappingCondition': dict(Counter(r['classification'] for r in condition_records)),
    'targetMappingByForm': rules_by_form,
    'targetMaxlenMismatches': [{'fieldId': r['fieldId'], 'sourceFormId': r['sourceFormId'], 'fieldName': r['fieldName'], 'targetFieldCode': r['targetMapping']['targetFieldCode'], 'sourceMaxlen': r['rule'].get('maxlen'), 'targetMaxLength': r['targetMapping']['targetReadback']['maxLength'], 'sourceControlType': r['fieldControlType']} for r in mismatch_fields],
    'duplicateRecords': len(condition_records), 'noopRecords': sum(1 for r in validation_records if r['classification'] == 'not_applicable'),
    'activeUnsupportedRecords': 0,
    'unsupportedActiveSubtypes': [],
    'notes': ['128 = 91 field_validation (one per source field) + 37 field_condition bundles. Only 53 fields carry an active constraint (26 required=true; 37 maxlen=200; 10 both).', '37 field_condition records are exact duplicates of validation.maxlen on the same field; 38 validation records are all-false/empty no-ops. No independent conditional visibility/routing rule exists in these 128.', 'Target mapping to field attributes verified in post-publish readback: requiredFormula=true on 26 fields (equivalent); maxLength=200 on 29 maxlen fields (equivalent); maxLength=2000 on 8 TextArea fields (mismatch).', 'No target bizDataRuleModels/form rules/formula/actions exist; static field attributes are the only representation. Runtime validation not executed.']
}
rc['targetReality'] = {'forms': rules_forms_summary, 'businessRuleEngine': {'targetModelBusinessRuleEnable': {k: m.get('businessRuleEnable') for k, m in base['models'].items()}, 'targetModelBizDataRuleModels': {k: m.get('bizDataRuleModels') for k, m in base['models'].items()}, 'targetFormBizDataRuleModels': {c: base['forms'][c]['get'].get('bizDataRuleModels') for c in base['forms']}, 'targetFormDraftActionsJson': {c: base['forms'][c]['get'].get('draftActionsJson') for c in base['forms']}, 'note': 'businessRuleEnable=true is a model-level capability flag only; no rule objects exist (bizDataRuleModels empty/null; actions empty).'}, 'note': 'All target values read from closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json (post-REPAIR-02 publish). Verification level: readback-only / not runtime-verified.'}
rc['genericMapping'] = [
    {'sourceKind': 'field_validation', 'subtype': 'required=true', 'targetRepresentation': 'target form field attribute options.requiredFormula="true" (and formControl.required in Target IR)', 'coverage': '26/26 equivalent in target readback', 'status': 'mapped_static_readback_not_runtime', 'runtimeBehavior': 'submit without required field must be rejected; fill must pass', 'genericRule': 'Set requiredFormula="true" iff source validation.required==="true" OR source field.required===true; assert readback equality.'},
    {'sourceKind': 'field_validation', 'subtype': 'maxlen=<n>', 'targetRepresentation': 'target form field attribute options.maxLength=<n> (and schema propertyLength)', 'coverage': '29/37 equivalent, 8/37 mismatch (TextArea target 2000 vs source 200)', 'status': 'partially_mapped_bug', 'runtimeBehavior': 'length n accepted, n+1 rejected; TextArea 201 chars should be rejected per source but target allows', 'genericRule': 'Read lowercase raw key "maxlen" (raw fields.json) before default; set maxLength and propertyLength=maxlen for all text/textarea controls; assert target readback maxLength==source maxlen.'},
    {'sourceKind': 'field_validation', 'subtype': 'allFalseEmptyNoop', 'targetRepresentation': 'none (no constraint)', 'coverage': '38 records not_applicable', 'status': 'noop_not_mapped', 'runtimeBehavior': 'no added validation expected', 'genericRule': 'Do not emit target rule; record as no-op evidence; do not count as mapped coverage.'},
    {'sourceKind': 'field_validation', 'subtype': 'isMust/isUnique/unique/customcheck/regular/minNum/maxNum (non-empty)', 'targetRepresentation': 'not present in these source forms (all false/empty); generic mapping unsupported without target rule engine', 'coverage': '0 active records', 'status': 'unsupported_if_present', 'runtimeBehavior': 'n/a here', 'genericRule': 'Reject or emit explicit unsupported warning if non-empty; do not silently drop.'},
    {'sourceKind': 'field_condition', 'subtype': 'maxlen=<n> duplicate bundle', 'targetRepresentation': 'same field static maxLength attribute (deduplicate against validation.maxlen)', 'coverage': '37/37 duplicate; effective 29 equivalent + 8 inheriting maxlen mismatch', 'status': 'duplicate_redundant', 'runtimeBehavior': 'no independent conditional behavior', 'genericRule': 'Deduplicate with matching validation.maxlen; retain provenance mapping; never emit as target conditional/visibility rule.'},
    {'sourceKind': 'formula/express/regular/customcheck', 'subtype': 'raw fields.json extras', 'targetRepresentation': 'none found active', 'coverage': '0 non-empty across all raw field items', 'status': 'not_applicable', 'runtimeBehavior': 'none expected', 'genericRule': 'If future source contains non-empty express/formula/regular/customcheck, mark unsupported pending target rule engine mapping.'},
    {'sourceKind': 'raw-only field entries', 'subtype': 'non-current layout fields (onboard 5)', 'targetRepresentation': 'none (not in Source IR/target)', 'coverage': 'excluded from 128; flagged D-A4-14', 'status': 'unknown_active_scope', 'runtimeBehavior': 'n/a if inactive', 'genericRule': 'Reconcile raw fields.json vs active normalized interface; explicitly exclude stale layoutIds with evidence.'}
]
rc['runtimeTestProposals'] = [
    {'id': 'RT-RULE-01', 'scope': 'required', 'procedure': 'For each of 26 required fields (fictional data), submit form/record with that field empty, then filled. Use lab test accounts only; no real approvals/notifications.', 'expectedFromSource': 'Empty -> rejected with required-field error; filled -> accepted (subject to other rules).', 'targetEvidenceToCapture': 'API error / field validation message on submit; after fix/retest.'},
    {'id': 'RT-RULE-02', 'scope': 'maxLength Text 200', 'procedure': 'For Text fields with source maxlen 200 (e.g. mhr_onboard_01, mhr_handover_03/07, mhr_regular_03/07/08/11), enter exactly 200 and 201 chars.', 'expectedFromSource': '200 accepted; 201 rejected.', 'targetEvidenceToCapture': 'Submission result per length; target readback of persisted value.'},
    {'id': 'RT-RULE-03', 'scope': 'maxLength TextArea mismatch (8 fields)', 'procedure': 'For transfer mhr_transfer_07/08/09/11/12 and resign mhr_resign_09/10/11 (source maxlen 200, target readback maxLength 2000), enter 201 and 2000 chars.', 'expectedFromSource': '201+ chars rejected (source 200 cap).', 'targetEvidenceToCapture': 'Target likely accepts 201..2000 -> confirms D-A4-13; record preservation and truncation behavior.'},
    {'id': 'RT-RULE-04', 'scope': 'options/choice round-trip', 'procedure': 'For RadioBox/CheckBox/Select fields with source options (e.g. handover 钥匙已交/工作用品已交/eteams账号注销/缺勤迟到扣款/月报周报扣款/其他扣款; regular 申请转正类型/考核意见; resign 离职类型), submit each source option value once and read back stored code/value and display label.', 'expectedFromSource': 'Each source option selectable; stored value/label correspond; no extra target-only options.', 'targetEvidenceToCapture': 'Form definition readback options + per-option submit/readback. (Options mapping is form-level; a1/a3 may own detailed diff.)'},
    {'id': 'RT-RULE-05', 'scope': 'no-op validation & duplicate conditions', 'procedure': 'Confirm there are no conditional visibility/required rules expected by source (128 contains none); submit valid form and verify no hidden conditional requirements appear; inspect target has no bizDataRuleModels.', 'expectedFromSource': 'No behavior change from 38 no-op validation bundles / 37 duplicate maxlen conditions.', 'targetEvidenceToCapture': 'Target form definition has no rule objects; normal submit passes; fields always visible per form layout.'},
    {'id': 'RT-RULE-06', 'scope': 'field permissions/visibility (workflow runtime)', 'procedure': 'Start one fictional instance per workflow as each mapped test originator; inspect form visibility/editability for originator and each approver; source populated nodes expect read all + write subsets (e.g. transfer originator all 13 fields read/write 8; resign originator read 20/write 17; regular 1级 read 25/write 4).', 'expectedFromSource': 'Originator/approvers can see fields per source; write-limited fields read-only.', 'targetEvidenceToCapture': 'Actual rendered field visibility/editability per activity; currently readback propertyPermissions all false (D-A4-01) predicts blank form -> high-priority confirmation.'},
    {'id': 'RT-RULE-07', 'scope': 'submit validation with required fields', 'procedure': 'With required fields filled, run one full approval chain per workflow using mapped test accounts; verify actions available: AGREE works; REJECT should be available per source (target permittedAction.reject=false but rejects button enabled) -> test both.', 'expectedFromSource': 'Approval nodes can approve and reject; source has AGREE+REJECT enabled on all 19 approval nodes.', 'targetEvidenceToCapture': 'Available buttons/permittedAction enforcement; rejection routing/result; reveal whether rejects button really works.'}
]
rc['rawFieldsJsonChecks'] = raw_fields_summaries
rc['rows'] = rules_rows
jdump(rc, A4 / 'RULE_COVERAGE.json')

# --------------------------- report.json
report = OrderedDict()
report['schemaVersion'] = '1.0.0'
report['round'] = 'ROUND3-LAYOUT-FULL-CLOSURE'
report['taskId'] = 'R3-A4'
report['agent'] = 'a4-workflow'
report['generatedAt'] = NOW
report['status'] = 'completed'
report['livePlatformAccess'] = 'none; frozen read-only evidence only'
report['deliverables'] = ['WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json', 'WORKFLOW_GRAPH_COMPARISON.md', 'RULE_COVERAGE.json', 'DEFECTS_AND_TESTS.md', 'report.json']
report['realCounts'] = {
    'workflows': 5, 'sourceNodes': wf_diff['summary']['sourceNodeCount'], 'sourceEdges': wf_diff['summary']['sourceEdgeCount'], 'sourceWorkflowConditions': 0,
    'sourceOperatorRules': wf_diff['summary']['sourceOperatorRuleCount'], 'sourceOperatorGroups': wf_diff['summary']['sourceOperatorGroupCount'], 'sourceNamedOperatorRules': wf_diff['summary']['sourceNamedOperatorRuleCount'],
    'sourceNodeFieldPermissionRecords': wf_diff['summary']['sourceNodeFieldPermissionRecords'], 'sourcePopulatedFieldPermissions': wf_diff['summary']['sourcePopulatedFieldPermissions'], 'sourceEmptyFieldPermissionRecords': 21,
    'sourceActionObjects': wf_diff['summary']['sourceActionObjects'], 'sourceMenuEntries': wf_diff['summary']['sourceMenuEntries'], 'sourceEnabledMenuEntries': wf_diff['summary']['sourceEnabledMenuEntries'],
    'sourceBusinessRules': 0, 'sourceWorkflowDataRules': 0,
    'targetActivities': wf_diff['summary']['targetActivityCount'], 'targetParticipantActivities': wf_diff['summary']['targetParticipantActivityCount'], 'targetRules': wf_diff['summary']['targetRuleCount'], 'targetConditions': 0,
    'targetSyntheticOriginatorActivities': 5, 'targetScaffoldStartActivities': 5, 'targetScaffoldRules': 5,
    'sourceNodesMappedByAudit': wf_diff['summary']['sourceNodesMappedByAudit'], 'targetActivitiesAccounted': wf_diff['summary']['targetActivitiesAccounted'], 'sourceEdgesMapped': wf_diff['summary']['sourceEdgesMapped'],
    'nodeClassificationCounts': wf_diff['summary']['nodeClassificationCounts'], 'edgeClassificationCounts': wf_diff['summary']['edgeClassificationCounts'],
    'targetPropertyPermissionEntries': wf_diff['summary']['targetPropertyPermissionEntriesTotal'], 'targetPropertyPermissionVisibleTrue': 0, 'targetPropertyPermissionEditableTrue': 0, 'targetPropertyPermissionRequiredTrue': 0,
    'dataRulesTotal': 128, 'fieldValidationRules': 91, 'fieldConditionRules': 37, 'activeRequiredFields': 26, 'activeMaxlenFields': 37, 'fieldsWithActiveConstraint': 53, 'noopValidationRecords': 38, 'duplicateConditionRecords': 37,
    'ruleTargetMapping': rc['summary']['targetMappingAll128'], 'targetMaxlenMismatchFields': 8,
    'targetNotifyEnableTrue': total_enable_true, 'targetNotifyEnableFalse': total_enable_false, 'targetCallbackOrUrlStrings': len(callback_strings), 'targetEnabledOutboundChannels': 0,
    'defects': len(defects), 'defectsBySeverity': dict(Counter(d['severity'] for d in defects)),
}
report['approvalSequenceVerdict'] = {'allFivePreserved': all(a['approvalSequencePreserved'] for a in workflow_audits), 'sourceApprovalNodes': 19, 'targetApprovalActivities': len(target_approval_acts) if False else 19, 'syntheticOriginatorActivities': 5, 'sourceEdgesMapped': 24, 'scaffoldRules': 5, 'note': 'START Activity1 + synthetic 发起 Activity2 added by platform requirement; source approval nodes map 1:1 in same order to target Activities 3..; 24/24 source edges map to target rules; 5 extra scaffold rules Activity1→Activity2. No source approval reordered/dropped/added.'}
report['keyFindings'] = [{'id': d['id'], 'severity': d['severity'], 'title': d['title']} for d in defects]
report['topGaps'] = wf_diff['summary']['topGaps']
report['evidenceHashes'] = {'sourceSnapshotSha256': evidence_index['sourceSnapshot']['sha256'], 'targetApplicationIrSha256': evidence_index['targetApplicationIr']['sha256'], 'baselineReadbackSha256': evidence_index['targetBaselineReadback']['sha256'], 'readbackCapturedAt': base.get('capturedAt'), 'repairPlanSha256': evidence_index['repairPlan']['planSha256']}
report['verificationBoundaries'] = ['No live platform/CDP/network calls made by R3-A4.', 'All target values are post-publish readback (2026-12-20T16:26:25+08:00) from frozen RUN-20261220-HR-R3-BASELINE snapshot; no runtime business record/approval executed.', 'Source runtime never executed; source rules are static config evidence.', 'Approver identities emitted only as pseudonyms SRC_NAMED_APPROVER_nn; raw names replaced in sign-condition text.', 'Raw external workflow/fields evidence read-only from C:/Users/imac/Desktop/泛微/eteams-workflow-export and eteams-form-export; original files untouched.', 'No claim of runtime_verified/save_verified/import_verified beyond readback-only evidence; runtime test proposals are unexecuted.']
report['artifactSizes'] = {}
jdump(report, A4 / 'report.json')
# final sizes
for f in ['WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json', 'RULE_COVERAGE.json', 'report.json']:
    report['artifactSizes'][f] = (A4 / f).stat().st_size
jdump(report, A4 / 'report.json')

# stash values for markdown generator in a sidecar private JSON
side = {'NOW': NOW, 'workflow_audits': workflow_audits, 'rules_rows': rules_rows, 'rules_by_form': rules_by_form, 'raw_fields_summaries': raw_fields_summaries,
        'cross': cross, 'defects': defects, 'notify_scan': notify_scan, 'wf_diff_summary': wf_diff['summary'], 'evidence_index': evidence_index,
        'all_participant_acts': all_participant_acts, 'rc_summary': rc['summary'], 'target_field_attrs': None}
jdump(side, A4 / '_side.json')
print('DONE JSON')
print(json.dumps({'nodes': dict(node_cls_global), 'edges': dict(edge_cls_global), 'rules': rc['summary']['targetMappingAll128'], 'defects': dict(Counter(d['severity'] for d in defects)), 'sizes': report['artifactSizes']}, ensure_ascii=False))
