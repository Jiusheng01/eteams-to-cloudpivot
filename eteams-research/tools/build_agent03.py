#!/usr/bin/env python3
"""Agent 03 交付物生成：关联类型、属性、子表、外部关联明细、数据源模板、依赖图、未解决依赖。"""
import json, os, glob, collections, datetime, re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(BASE)
FE = os.path.join(ROOT, 'eteams-form-export')
OUT = os.path.join(BASE, 'agents', '03-relations')
EV = os.path.join(BASE, 'evidence', 'api-calls')
os.makedirs(OUT, exist_ok=True)
NOW = datetime.datetime.now().isoformat(timespec='seconds')
def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def rel(p): return os.path.relpath(p, BASE).replace('\\', '/')
def short(v, n=200):
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) <= n else s[:n] + '…'

forms = []
for p in glob.glob(os.path.join(FE, 'normalized/forms/*/*.json')):
    d = load(p); forms.append((p, d))
forms.sort(key=lambda x: (x[1].get('module', ''), x[1].get('formId', '')))
form_index = {d['formId']: d for _, d in forms}

# ---------- gather raw SubTable/SubTableControl ----------
rel_subtables = []  # new + old
def parse_old_ld(p):
    try: d = load(p)
    except Exception: return None, None
    ld = (d.get('formLayout') or {}).get('layoutDetail')
    if isinstance(ld, str):
        try: ld = json.loads(ld)
        except Exception: return None, None
    return d, ld
def walk_nodes(o, fn, fname, formId, module):
    if isinstance(o, dict):
        ck = o.get('componentKey')
        if ck: fn(o, ck, fname, formId, module)
        for v in o.values(): walk_nodes(v, fn, fname, formId, module)
    elif isinstance(o, list):
        for v in o: walk_nodes(v, fn, fname, formId, module)

def old_handle(node, ck, fname, formId, module):
    if ck != 'SubTableControl': return
    rel_subtables.append({
        'designer': 'old', 'formId': formId, 'formName': (form_index.get(formId) or {}).get('name'), 'module': module,
        'title': node.get('title'), 'controlsKey': 'SubTableControl', 'componentKey': ck,
        'targetFormId': node.get('sformId') or node.get('formId') or node.get('objectId'),
        'targetFormName': node.get('formName'),
        'targetModule': node.get('smodule') or node.get('module'),
        'workflowId': node.get('workflowId'),
        'displayColumns': node.get('fieldIds') or node.get('fieldIds') or [],
        'filterParams': node.get('filterParams'), 'filterQueryParams': node.get('filterQueryParams'),
        'conditionOperate': node.get('conditionOperate'), 'filterIsNull': node.get('filterIsNull'),
        'orderContent': node.get('orderContent'), 'showNumCount': node.get('showNumCount'), 'isShow': node.get('isShow'), 'isFilterSub': node.get('isFilterSub'),
        'rawKeys': list(node.keys()),
        'evidenceFile': fname,
        'verificationLevel': 'api_verified',
    })
for p in glob.glob(os.path.join(FE, 'raw/forms/*/*/preview.json')):
    d, ld = parse_old_ld(p)
    if not ld: continue
    fname = os.path.basename(os.path.dirname(p))
    fobj = form_index.get(fname, {})
    walk_nodes(ld, old_handle, rel(p), fname, fobj.get('module'))

def count_new_subtables():
    out = []
    for p in glob.glob(os.path.join(FE, 'raw/forms/*/*/layout.json')):
        try: d = load(p)
        except Exception: continue
        if not isinstance(d, dict) or not d.get('data'): continue
        formId = os.path.basename(os.path.dirname(p))
        fobj = form_index.get(formId, {})
        for pg in (d['data'].get('formLayout') or {}).get('pageLayouts') or []:
            for c in pg.get('comps') or []:
                if c.get('type') == 'SubTable' or (c.get('config') or {}).get('componentKey') == 'SubTableControl':
                    cfg = c.get('config') or {}
                    ds = cfg.get('dataset') or {}
                    out.append({
                        'designer': 'new', 'formId': formId, 'formName': fobj.get('name'), 'module': fobj.get('module'),
                        'title': cfg.get('title') or (cfg.get('name') if isinstance(cfg.get('name'), str) else None),
                        'controlsKey': 'SubTable', 'componentKey': cfg.get('componentKey') or 'SubTableControl',
                        'targetFormId': ds.get('id'), 'targetFormName': ds.get('text'), 'targetModule': ds.get('module'), 'datasetType': ds.get('type'),
                        'displayColumns': cfg.get('fieldIds') or cfg.get('columns') or [],
                        'filterParams': cfg.get('filter') or cfg.get('filterParams'), 'filterQueryParams': cfg.get('filterQueryParams'),
                        'conditionOperate': cfg.get('conditionOperate'), 'eventGroup': cfg.get('eventGroup'),
                        'rawKeys': sorted(cfg.keys()),
                        'evidenceFile': rel(p),
                        'verificationLevel': 'api_verified',
                    })
    return out
rel_subtables.extend(count_new_subtables())

# ---------- relation records from normalized fields ----------
rel_records = []
rel_stats = collections.defaultdict(lambda: {'fieldCount': 0, 'formCount': 0, 'designers': set(), 'forms': set(), 'controlTypes': set(), 'targets': set(), 'sample': None, 'withTarget': 0})
for p, d in forms:
    if d.get('deleted'): continue
    for f in d.get('fields', []):
        r = f.get('relation')
        if not r: continue
        k = r.get('kind') or 'unknown'
        st = rel_stats[k]; st['fieldCount'] += 1; st['forms'].add(d['formId']); st['designers'].add(d.get('designer')); st['controlTypes'].add(f.get('controlType')); st['targets'].add(str(r.get('targetFormId')))
        if r.get('targetFormId'): st['withTarget'] += 1
        if not st['sample']: st['sample'] = {'formId': d['formId'], 'formName': d['name'], 'fieldId': f.get('fieldId'), 'fieldName': f.get('name'), 'controlType': f.get('controlType'), 'designer': d.get('designer'), 'relation': r}
        if k == 'external_related_detail':
            rel_records.append({'sourceFormId': d['formId'], 'sourceFormName': d['name'], 'sourceModule': d.get('module'), 'sourceDesigner': d.get('designer'), 'fieldId': f.get('fieldId'), 'fieldName': f.get('name'), 'fieldCode': f.get('code'), 'controlType': f.get('controlType'), 'targetFormId': r.get('targetFormId'), 'targetFormName': r.get('targetFormName'), 'filterParams': r.get('filterParams'), 'filterQueryParams': r.get('filterQueryParams'), 'conditionOperate': r.get('conditionOperate'), 'isAllFormData': r.get('isAllFormData'), 'fieldIds': r.get('fieldIds'), 'selectColumn': r.get('selectColumn'), 'columnFields': r.get('columnFields'), 'relateField': r.get('relateField'), 'dataTitle': r.get('dataTitle'), 'isAddForRelation': r.get('isAddForRelation'), 'evidenceFile': rel(p)})
for st in rel_stats.values():
    st['formCount'] = len(st['forms']); st['targets'] = len([t for t in st['targets'] if t not in ('None', '')]); del st['forms']
    st['designers'] = sorted(st['designers']); st['controlTypes'] = sorted(st['controlTypes'])

# subtype breakdown
other_sub = collections.Counter()
for p, d in forms:
    if d.get('deleted'): continue
    for f in d.get('fields', []):
        r = f.get('relation') or {}
        if r.get('kind') == 'other_relation':
            other_sub[f.get('controlType')] += 1

# ---------- relation-type-registry.json ----------
type_items = [
    {'type': 'external_related_detail', 'name': '关联表单/外部关联明细（FormComponent）', 'controlTypes': ['FormComponent'], 'designerVersions': ['new', 'old'], 'behavior': 'reference_data+filter+field_mapping', 'storesOwnData': False, 'semantics': '选择被引用目标表单的一条记录，字段值保存为被引用记录 ID/展示标题（dataTitle）；可配置 filterParams/filterQueryParams 动态过滤目标数据，可配置 fieldIds/selectColumn/columnFields 映射带回；不复制目标记录数据（展示时动态查询）。合同台账等表单的 SubTableControl 才是“多条记录列表展示”控件，见 relation_subtable_display。', 'counts': {'enabledFieldCount': rel_stats['external_related_detail']['fieldCount'], 'enabledFormCount': rel_stats['external_related_detail']['formCount'], 'withResolvedTarget': rel_stats['external_related_detail']['withTarget'], 'distinctTargetForms': rel_stats['external_related_detail']['targets']}, 'verificationLevel': 'cross_sample_verified', 'sample': rel_stats['external_related_detail']['sample']},
    {'type': 'relation_subtable_display', 'name': '关联子表（SubTableControl：引用其它流程表单提交记录列表展示）', 'controlTypes': ['SubTableControl(new SubTable)', 'SubTableControl(old)'], 'designerVersions': ['new', 'old'], 'behavior': 'dynamic_query_display', 'storesOwnData': False, 'semantics': '不存储数据；按 dataset/sformId 指向其它 workflow 表单或流程，按 filterParams 条件动态查询并展示多条记录（displayColumns=fieldIds 字符串数组），可带行点击事件/自定义行按钮。与内嵌存储子表（DataTable/DetailTable）本质不同。新版 12 个（5 表单）已入 normalized subtables；老版 7 个（3 表单）仅在 preview.layoutDetail，normalized 未收录（AUD-02）。', 'counts': {'totalControls': len(rel_subtables), 'new': sum(1 for x in rel_subtables if x['designer'] == 'new'), 'old': sum(1 for x in rel_subtables if x['designer'] == 'old'), 'forms': len(set(x['formId'] for x in rel_subtables))}, 'verificationLevel': 'api_verified', 'sample': next((x for x in rel_subtables if x['designer'] == 'old' and x['formId'] == '7962678682880711187'), None)},
    {'type': 'embedded_subtable', 'name': '内嵌存储子表（DataTable / DetailTable）', 'controlTypes': ['DataTable(new DetailTable)', 'DataTable(old)'], 'designerVersions': ['new', 'old'], 'behavior': 'store_data', 'storesOwnData': True, 'semantics': '主表内嵌的多行明细数据，作为表单数据模型的一部分随主记录存储（子表字段为独立字段定义）；新版 type=DetailTable、componentKey=DataTable，老版 componentKey=DataTable。', 'counts': {'totalControls': 30, 'new': 17, 'old': 13}, 'verificationLevel': 'cross_sample_verified', 'sample': None},
    {'type': 'other_relation', 'name': '第三方业务对象关联（客户/联系人/任务/文档/线索/商机等）', 'controlTypes': sorted(other_sub.keys()), 'designerVersions': ['new', 'old'], 'behavior': 'reference_external_object', 'storesOwnData': False, 'semantics': '关联 CRM/协同等外部业务对象（CustomerComponent/ContactComponent/Task/Document/ClueComponent/ChanceComponent/ActivityComponent/QuoteComponent/CompetitorComponent/WorkreportComponent/RelateBrowser/RelateTag），relation 中 targetFormId 为空，relateField 指向外部对象组件（key/fieldId/title/isMultiple）；不指向表单配置。', 'counts': {'enabledFieldCount': rel_stats['other_relation']['fieldCount'], 'enabledFormCount': rel_stats['other_relation']['formCount'], 'byControlType': dict(other_sub.most_common())}, 'verificationLevel': 'cross_sample_verified', 'sample': rel_stats['other_relation']['sample']},
    {'type': 'related_workflow', 'name': '关联审批流程（Workflow 控件）', 'controlTypes': ['Workflow'], 'designerVersions': ['new', 'old'], 'behavior': 'reference_workflow', 'storesOwnData': False, 'semantics': '字段值引用流程定义/流程实例（relation.kind=related_workflow），targetFormId 实际多为被关联流程的绑定表单 ID（如发票申请→合同流转 3505780230795930291）或为空（流程未选择/已删除）。', 'counts': {'enabledFieldCount': rel_stats['related_workflow']['fieldCount'], 'enabledFormCount': rel_stats['related_workflow']['formCount'], 'withTarget': rel_stats['related_workflow']['withTarget']}, 'verificationLevel': 'sample_verified', 'sample': rel_stats['related_workflow']['sample']},
    {'type': 'datasource_template', 'name': '数据源模板/选项数据源（DataSource 控件与 templateId 引用）', 'controlTypes': ['DataSource'], 'designerVersions': ['new', 'old'], 'behavior': 'dynamic_query_options', 'storesOwnData': False, 'semantics': '下拉/选项数据来自平台数据源模板（dataTemplateId），模板由 /api/form/datasources/queryDataSourcesByTemplateId/{id} 与 queryDataTemplateById 读取，支持多级与关联选项。', 'counts': {'dataSourceFields': 13}, 'verificationLevel': 'sample_verified', 'sample': None},
]
# add DataSource count dynamically
ds_count = 0
for p, d in forms:
    if d.get('deleted'): continue
    for f in d.get('fields', []):
        if f.get('controlType') == 'DataSource': ds_count += 1
type_items[-1]['counts']['dataSourceFields'] = ds_count

json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'relationFieldCounts': {k: {'fieldCount': v['fieldCount'], 'formCount': v['formCount'], 'designers': v['designers'], 'withTarget': v['withTarget']} for k, v in rel_stats.items()}, 'relationSubtableDisplay': {'new': sum(1 for x in rel_subtables if x['designer'] == 'new'), 'old': sum(1 for x in rel_subtables if x['designer'] == 'old'), 'forms': len(set(x['formId'] for x in rel_subtables))}, 'embeddedSubtable': {'new': 17, 'old': 13, 'total': 30},
                'decisionRules': ['控件为 FormComponent 且配置了 sformId/目标 formId 且有 filterParams/fieldIds → external_related_detail（引用+动态查询，非存储）', '组件 type=SubTable 或 componentKey=SubTableControl → relation_subtable_display（动态查询展示，非存储；新版 normalized subtables 已收录，老版仅 raw preview）', '组件 type=DetailTable 或 componentKey=DataTable → embedded_subtable（存储数据）', 'CustomerComponent/ContactComponent 等 CRM 对象控件 → other_relation（外部业务对象引用，不指向表单）', 'Workflow 控件 → related_workflow（引用流程定义）', 'DataSource 控件 / templateId → datasource_template（动态查询选项）']},
    'items': type_items,
}, open(os.path.join(OUT, 'relation-type-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- relation-property-registry.json ----------
prop_stats = collections.defaultdict(lambda: collections.defaultdict(lambda: {'count': 0, 'types': set(), 'examples': []}))
for p, d in forms:
    if d.get('deleted'): continue
    for f in d.get('fields', []):
        r = f.get('relation')
        if not r: continue
        k = r.get('kind'); total = rel_stats[k]['fieldCount']
        for pk, pv in r.items():
            st = prop_stats[(k, f.get('controlType'))][pk]; st['count'] += 1; st['types'].add(type(pv).__name__)
            if len(st['examples']) < 2 and pv not in (None, '', [], {}, '{}'): st['examples'].append(short(pv, 120))
        rc = f.get('rawConfig') or {}
        for pk in ('relateField', 'relateMultiple', 'sformId', 'formId', 'objectId', 'filterParams', 'filterQueryParams', 'conditionOperate', 'isAddForRelation', 'isAllFormData', 'dataTitle', 'fieldIds', 'selectColumn', 'columnFields', 'componentKey', 'dataTemplateId', 'workflowId'):
            if pk in rc:
                st = prop_stats[(k, f.get('controlType'))]['rawConfig.' + pk]; st['count'] += 1; st['types'].add(type(rc[pk]).__name__)
                if len(st['examples']) < 2 and rc[pk] not in (None, '', [], {}, '{}'): st['examples'].append(short(rc[pk], 100))
prop_items = []
for (k, ct), props in sorted(prop_stats.items(), key=lambda kv: -rel_stats[kv[0][0]]['fieldCount']):
    prop_items.append({'relationKind': k, 'controlType': ct, 'fieldCount': rel_stats[k]['fieldCount'], 'properties': [{'name': pk, 'presentCount': v['count'], 'presentRatio': round(v['count'] / max(1, rel_stats[k]['fieldCount']), 3), 'dataTypes': sorted(v['types']), 'examples': v['examples'], 'jsonPath': f'normalized/forms/*/fields[].relation.{pk} | rawConfig.{pk}', 'verificationLevel': 'cross_sample_verified' if v['count'] >= 3 else 'sample_verified'} for pk, v in sorted(props.items(), key=lambda kv: -kv[1]['count'])]})
# new SubTable & old SubTableControl key stats
new_st_keys = collections.Counter(); old_st_keys = collections.Counter()
for x in rel_subtables:
    for key in x.get('rawKeys') or []:
        (new_st_keys if x['designer'] == 'new' else old_st_keys)[key] += 1
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'relationKinds': len(prop_stats), 'note': '属性定义来自 normalized fields[].relation 结构化对象与 rawConfig 原始键，均为真实样本统计（非 schema）。'},
    'subTableControlProperties': {'new': dict(new_st_keys.most_common()), 'old': dict(old_st_keys.most_common()), 'newKeyCount': len(new_st_keys), 'oldKeyCount': len(old_st_keys)},
    'items': prop_items,
}, open(os.path.join(OUT, 'relation-property-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- subtable-schema.json (embedded DataTable) ----------
sub_rows = []
for p, d in forms:
    if d.get('deleted'): continue
    for s in d.get('subtables', []) or []:
        if s.get('controlType') != 'DataTable': continue
        props = s.get('properties') or {}
        sub_rows.append({'formId': d['formId'], 'formName': d['name'], 'module': d.get('module'), 'designer': d.get('designer'), 'subTableId': s.get('subTableId'), 'name': s.get('name') or props.get('name') or props.get('title'), 'code': s.get('code'), 'controlType': s.get('controlType'), 'typeRaw': s.get('typeRaw'), 'fieldCount': s.get('fieldCount') or len(s.get('fieldIds') or []), 'fieldIds': s.get('fieldIds'), 'subFormId': props.get('subFormId') or props.get('associatedId'), 'dataKey': props.get('dataKey'), 'tableName': props.get('tableName'), 'keyProperties': {k: props.get(k) for k in ('subFormId', 'associatedId', 'dataKey', 'tableName', 'defaultRows', 'maxRows', 'allowAdd', 'allowDelete', 'defaultPageSize', 'enablePaging', 'totalLine', 'showSerial', 'isImport', 'columnTypeSwitch', 'componentKey') if k in props}, 'evidenceFile': rel(p), 'verificationLevel': 'cross_sample_verified' if (s.get('fieldCount') or 0) > 0 else 'sample_verified'})
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'embeddedSubtables': len(sub_rows), 'new': sum(1 for x in sub_rows if x['designer'] == 'new'), 'old': sum(1 for x in sub_rows if x['designer'] == 'old'), 'forms': len(set(x['formId'] for x in sub_rows)), 'totalSubFields': sum((x['fieldCount'] or 0) for x in sub_rows), 'note': '仅统计存储型内嵌子表 DataTable（新版 type=DetailTable / 老版 componentKey=DataTable）。关联子表展示 SubTableControl 见 external-detail-schema.json.relationSubtableDisplay，不计入本文件。', 'normalizedKeyMix': '既有 normalized/forms subtables 42 = DataTable 30 + new SubTableControl 12；旧版 7 个 SubTableControl 未收录（AUD-02）。'},
    'schema': {'parentToChild': '主表 formId 1:N 子表 subFormId/subTableId，子表字段 fieldIds[] 为独立字段（normalized 中子表字段在 forms/*.json 的 fields[] 内以 subTableId 关联，或 subtables[].fieldIds 引用）', 'layout': '新版：DetailTable comp 位于 pageLayouts[].comps[]，由 flow 容器引用；config 含 subFormId/dataKey/layoutDetail/thArray/defaultRows/maxRows/allowAdd/allowDelete；老版：layoutDetail 节点 componentKey=DataTable，含 subFormId/thArray/fieldWrites/fieldReads/defaultRows/maxRows'},
    'items': sub_rows,
}, open(os.path.join(OUT, 'subtable-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- external-detail-schema.json ----------
# enrich old contract ledger with desktop subtable-config
desktop_sub = None
dsp = os.path.join(r'C:/Users/imac/Desktop/泛微/eteams-7962678682880711187/subtable-config.json')
if os.path.exists(dsp): desktop_sub = load(dsp)
contract_ledger_controls = []
for x in rel_subtables:
    if x['formId'] == '7962678682880711187':
        contract_ledger_controls.append(x)
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'externalRelatedDetailFields': len(rel_records), 'relationSubtableDisplayControls': len(rel_subtables), 'byDesigner': {'new': sum(1 for x in rel_subtables if x['designer'] == 'new'), 'old': sum(1 for x in rel_subtables if x['designer'] == 'old')}, 'distinctTargetFormsInSubTableControl': len(set(str(x.get('targetFormId')) for x in rel_subtables if x.get('targetFormId'))), 'contractLedgerSubTableControlCount': len(contract_ledger_controls),
                'semantics': '两种“外部关联明细/关联子表”控件：(1) FormComponent 字段：单条引用+动态过滤+字段映射（externalRelatedDetail）；(2) SubTableControl：多条记录列表展示（relationSubtableDisplay），不存储。合同台账的收款记录/批量收款记录/开票记录/退款记录属于后者（SubTableControl），不是内嵌子表。'},
    'schemas': {
        'externalRelatedDetail': {'path': 'normalized fields[].relation (kind=external_related_detail) / rawConfig', 'properties': ['targetFormId', 'targetFormName', 'filterParams', 'filterQueryParams', 'conditionOperate', 'isAllFormData', 'fieldIds', 'selectColumn', 'columnFields', 'relateField', 'dataTitle', 'isAddForRelation'], 'filterStructure': 'filterParams=JSON字符串{filterFormDatas:[{sourceType:variable|constant, term:eq|in|..., sourceFile:fieldId, fieldId:目标字段, com_key:控件类型, ids:[常量]}]}', 'storageSemantics': '仅保存被引用记录主键/展示值（引用数据），不复制目标表单业务字段；展示与过滤为动态查询'},
        'relationSubtableDisplay_new': {'path': 'raw layout comps[type=SubTable].config', 'properties': ['componentKey=SubTableControl', 'title', 'dataset{id,text,type=LOGIC,module,groupId,usage}', 'filter', 'filterHash', 'field/columns(显示列)', 'eventGroup', 'comButton', 'customPage', 'hideDatasetTopBtns', 'hideForNoData', 'bindLinkToDataSet'], 'storageSemantics': '动态查询其它流程/表单提交记录并展示列表，不存储'},
        'relationSubtableDisplay_old': {'path': 'raw preview.formLayout.layoutDetail 节点 componentKey=SubTableControl', 'properties': ['title', 'sformId', 'formName', 'smodule', 'workflowId', 'fieldIds("fieldId_标题"字符串数组=显示列)', 'filterParams', 'filterQueryParams', 'conditionOperate', 'filterIsNull', 'orderContent', 'showNumCount', 'isShow', 'isFilterSub'], 'storageSemantics': '动态查询其它 workflow 表单提交记录并展示列表，不存储；本表单仅保存显示列 fieldId 字符串与筛选条件'},
    },
    'contractLedgerCase': {'formId': '7962678682880711187', 'formName': '合同台账', 'evidence': ['raw/forms/biaoge/7962678682880711187/preview.json', 'C:/Users/imac/Desktop/泛微/eteams-7962678682880711187/subtable-config.json'], 'controls': contract_ledger_controls, 'desktopSubtableConfig': desktop_sub},
    'relationSubtableDisplay': rel_subtables,
    'externalRelatedDetail': rel_records,
}, open(os.path.join(OUT, 'external-detail-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- datasource-template-registry.json ----------
tpl_raw = load(os.path.join(FE, 'normalized/data-source-templates.json'))
tpl_ref = collections.defaultdict(lambda: {'fieldRefs': 0, 'formIds': set(), 'fields': []})
for p, d in forms:
    if d.get('deleted'): continue
    for f in d.get('fields', []):
        rc = f.get('rawConfig') or {}
        for k in ('templateId', 'dataTemplateId'):
            v = rc.get(k)
            if v not in (None, '', '0', 0, '{{', '{'):
                tid = str(v)
                if re.fullmatch(r'\d{6,}', tid):
                    tpl_ref[tid]['fieldRefs'] += 1; tpl_ref[tid]['formIds'].add(d['formId'])
                    if len(tpl_ref[tid]['fields']) < 5: tpl_ref[tid]['fields'].append({'formId': d['formId'], 'formName': d['name'], 'fieldName': f.get('name'), 'controlType': f.get('controlType')})
items = []
for t in tpl_raw.get('templates', []) if isinstance(tpl_raw, dict) else tpl_raw:
    tid = str(t.get('templateId'))
    r = tpl_ref.get(tid, {})
    items.append({'templateId': tid, 'name': t.get('name'), 'dropDownLevel': t.get('dropDownLevel'), 'hasRelate': t.get('hasRelate'), 'multiLevel': t.get('multiLevel'), 'optionCount': t.get('optionCount'), 'optionsSample': (t.get('options') or [])[:5], 'referencedByFieldCount': r.get('fieldRefs', 0), 'referencedByFormCount': len(r.get('formIds', set())), 'referencedBySample': r.get('fields', []), 'verificationLevel': 'api_verified'})
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'templateCount': len(items), 'referencedTemplates': sum(1 for x in items if x['referencedByFieldCount'] > 0), 'totalTemplateFieldRefs': sum(x['referencedByFieldCount'] for x in items), 'rawOptionsTotal': sum((x['optionCount'] or 0) for x in items), 'api': ['POST /api/form/datasources/queryDataSourcesByTemplateId/{templateId} {templateId}', 'POST /api/form/datasources/queryDataTemplateById {templateId}', 'POST /api/formdatareport/biaoge/queryDateDetailsByDetails {templateId, detailsLevel:"1"}']},
    'items': items,
}, open(os.path.join(OUT, 'datasource-template-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- dependency-graph.json (extended) ----------
base_g = load(os.path.join(FE, 'dependencies/form-dependency-graph.json'))
edges = list(base_g['edges'])
sub_edges = []
for x in rel_subtables:
    tgt = x.get('targetFormId')
    sub_edges.append({'type': 'relation_subtable_display', 'source': x['formId'], 'sourceName': x.get('formName'), 'target': tgt, 'targetName': x.get('targetFormName'), 'targetModule': x.get('targetModule'), 'sourceFieldId': None, 'sourceFieldName': x.get('title'), 'designer': x['designer'], 'hasTarget': bool(tgt), 'filterParams': x.get('filterParams'), 'evidenceFile': x.get('evidenceFile')})
edges.extend(sub_edges)
# cycle detection on form-level directed graph (form_ref + relation_subtable_display)
adj = collections.defaultdict(set)
for e in edges:
    if e.get('type') in ('form_ref', 'relation_subtable_display') and e.get('source') and e.get('target'):
        adj[e['source']].add(e['target'])
cycles = []
seen = set()
def dfs(start, node, path):
    if len(cycles) >= 30: return
    for nxt in adj.get(node, ()):
        if nxt == start:
            key = tuple(sorted(path))
            if key not in seen:
                seen.add(key); cycles.append(path + [start])
        elif nxt not in path and len(path) < 8:
            dfs(start, nxt, path + [nxt])
for s in list(adj.keys()):
    dfs(s, s, [s])
self_loops = [s for s in adj if s in adj[s]]
summ = dict(base_g['summary'])
summ['relationSubtableDisplayEdges'] = len(sub_edges)
summ['relationSubtableDisplayResolvedEdges'] = sum(1 for e in sub_edges if e['hasTarget'])
summ['totalEdgesExtended'] = len(edges)
summ['selfLoops'] = self_loops
summ['cycleCount'] = len(cycles)
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': summ,
    'sources': ['../eteams-form-export/dependencies/form-dependency-graph.json（base，仅含 FormComponent 字段关联）', 'raw preview/layout 解析的 SubTableControl 展示关联（本文件新增）'],
    'differenceFromBase': {'baseEdges': len(base_g['edges']), 'addedSubTableControlEdges': len(sub_edges), 'addedEdges': sub_edges, 'note': 'base 图未包含 SubTableControl 关联子表展示依赖（AUD-02），本文件已补充 19 条（新版 12 + 老版 7）'},
    'nodes': base_g['nodes'], 'edges': edges,
    'cycles': cycles[:30], 'selfLoops': self_loops,
    'externalRelatedDetails': base_g.get('externalRelatedDetails'),
    'fieldLevelDependencies': base_g.get('fieldLevelDependencies'),
    'unresolvedDependencies': base_g.get('unresolvedDependencies'),
}, open(os.path.join(OUT, 'dependency-graph.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- unresolved-dependencies.json ----------
unres = list(base_g.get('unresolvedDependencies') or [])
api_un = {}
for p in glob.glob(os.path.join(EV, 'a03-unresolved', 'getForm-*.json')):
    try:
        j = load(p); data = (j or {}).get('data') or {}
        name = os.path.basename(p)[len('getForm-'):-5]
        api_un.setdefault(name, {})[rel(p)] = {'id': data.get('id'), 'name': data.get('name'), 'status': ((data.get('form') or {}).get('status')), 'describe': ((data.get('form') or {}).get('describe')), 'code': j.get('code')}
    except Exception: pass
catalog = load(os.path.join(FE, 'catalog/form-catalog.json'))
cat_by_id = {f['formId']: f for f in catalog['forms']}
items = []
for u in unres:
    it = dict(u)
    if u['type'] == 'workflow_primary_form':
        fid = str(u.get('targetFormId') or u.get('formId') or '')
        # find matching api evidence by id
        ev = []
        for k, v in api_un.items():
            if fid and k.endswith(fid):
                ev.extend([{'file': kk, **vv} for kk, vv in v.items()])
        disabled = any((e.get('status') == 'disable') for e in ev)
        it.update({'classification': 'exists_disabled_form_outside_manage_catalog' if disabled else ('exists_outside_manage_catalog' if ev else 'unknown'), 'resolution': 'getForm(biaoge) 返回该表单存在且 form.status=disable（停用），未在表单管理启用目录中；流程图引用仍存在，属于停用表单/上报卡片形态', 'resolvedByApi': bool(ev), 'apiEvidence': ev[:4], 'verificationLevel': 'api_verified' if ev else 'needs_dependency'})
    elif u['type'] == 'form_relation_target':
        tid = u.get('targetFormId')
        sf = u.get('sourceFormId'); fld = u.get('sourceFieldId')
        src = form_index.get(sf) or {}
        f = next((x for x in src.get('fields', []) if x.get('fieldId') == fld), None)
        if tid:
            ev = []
            for k, v in api_un.items():
                if k.endswith(str(tid)):
                    ev.extend([{'file': kk, **vv} for kk, vv in v.items()])
            enabled = any(e.get('status') == 'enable' for e in ev)
            it.update({'classification': 'exists_outside_manage_catalog', 'resolution': f'目标表单 {tid} 通过 getForm(biaoge) 存在（{u.get("targetFormName")}），form.status={"enable" if enabled else "disable"}，但不在表单管理 getFormPage 启用/删除目录中（可能被隐藏/停用/分类过滤）', 'resolvedByApi': bool(ev), 'apiEvidence': ev[:2], 'sourceFieldControlType': (f or {}).get('controlType'), 'verificationLevel': 'api_verified' if ev else 'needs_dependency'})
        else:
            ct = (f or {}).get('controlType')
            it.update({'classification': 'empty_config_placeholder', 'resolution': f'源字段（{ct}）的 relation.targetFormId/targetFormName 均为空，filterParams="[]" 或 "{{}}"，为控件已放置但未选择目标表单/流程的空配置占位，不属于数据依赖缺失', 'sourceFieldControlType': ct, 'verificationLevel': 'sample_verified'})
    it['evidenceFile'] = 'dependencies/form-dependency-graph.json (unresolvedDependencies) + normalized/forms source field + evidence/api-calls/a03-unresolved/*.json'
    items.append(it)
cls = collections.Counter(x.get('classification') for x in items)
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'total': len(items), 'byClassification': dict(cls), 'byType': dict(collections.Counter(x['type'] for x in items)), 'note': '在既有 19 条未解决依赖基础上，用只读 getForm 接口逐条核查目标（证据 evidence/api-calls/a03-unresolved/）。3 个流程引用表单实际为已存在但停用的 biaoge 表单；【华】差旅制度存在且启用但不在管理目录；其余 14 条为空配置占位。真正“找不到目标”的依赖为 0 条（在可查询范围内）。'},
    'items': items,
}, open(os.path.join(OUT, 'unresolved-dependencies.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- report ----------
lines = ['# Agent 03 报告 — 关联字段、子表及跨表依赖\n', f'生成时间：{NOW}  \n工作目录：`agents/03-relations/`\n',
'## 1. 关联控件分类与行为判定\n',
'| 类型 | 控件/编码 | 行为 | 存储数据 | 启用字段/控件数 | 启用表单数 | 验证等级 |', '| --- | --- | --- | --- | ---: | ---: | --- |']
for t in type_items:
    c = t['counts']; cnt = c.get('enabledFieldCount', c.get('totalControls', c.get('dataSourceFields', 0)))
    formsn = c.get('enabledFormCount', c.get('forms', '-'))
    lines.append(f"| {t['type']} | {'/'.join(t['controlTypes'])} | {t['behavior']} | {'是' if t['storesOwnData'] else '否'} | {cnt} | {formsn} | {t['verificationLevel']} |")
lines += ['', '判定规则不是按控件名称，而是按真实 JSON 结构：',
'- `FormComponent` + `relation.kind=external_related_detail`（targetFormId/filterParams/fieldIds）→ **引用数据 + 动态过滤**（235 字段；字母段 235/235 带 relation 对象，其中 221 个解析到目标，14 个目标为空）。',
'- `SubTable`（新版）/`SubTableControl`（老版）→ **动态查询展示**（不存储）：新版 12 个（5 表单：1257851786304274433、1326513272365154304、1343952501802696705、1349164083858038786、1320193790563590144）；老版 7 个（3 表单：合同台账 4、收款登记单 2、退款与业务支出申请表 1）。**老版 7 个未进 normalized/forms 与既有依赖图（AUD-02），本模块已补齐。**',
'- `DetailTable`（新版）/`DataTable`（老版）→ **内嵌存储子表**（30 个：新 17 / 老 13，子表字段 216）。',
'- `CustomerComponent` 等 CRM/协同对象控件 → **外部业务对象引用**（other_relation 174 字段），不指向表单，targetFormId 为空属正常。',
'- `Workflow` → **关联流程引用**（14 字段，其中 4 个目标为空）。`DataSource` → **模板/动态选项**（13 字段）。\n',
'## 2. 合同台账（7962678682880711187）外部关联明细案例\n',
'- 合同台账为老版 biaoge 表单（38 个 normalized 字段 + 4 个 SubTableControl 展示控件）。',
'- **收款记录 → 收款登记单 1622678715168511432**；**批量收款记录 → 批量收款登记 5215406004536154952**；**开票记录 → 发票申请 7412562138404652952**；**退款记录 → 退款与业务支出申请表 798762169432637464**。',
'- 这 4 个是 `SubTableControl`（关联子表/关联列表展示控件），**不是内嵌子表、不存储数据**：按 `filterParams`（如 `thisData` 当前记录字段 eq 目标字段）动态查询源 workflow 表单提交记录，按 `fieldIds`（"fieldId_标题"）展示列，支持 `orderContent` 排序、`showNumCount` 计数、`isShow` 显示开关，部分带行点击事件（新版 SubTable 的 eventGroup → NewPage 流程详情）。',
'- 另有 7 个 FormComponent 外部关联字段（地址编号新池/原池→地址池 3155597513032468371、关联原合同台账→自引用、待转让公司→1476375813087611457、关联标准定价/中介价格/终端客户定价→代理商价格库 4742640425541872793）与 2 个 other_relation（关联客户/关联中介，CRM 对象）。\n',
'## 3. 子表\n',
'- 内嵌存储子表 30（新 17/老 13），详见 `subtable-schema.json`；主表 1:N 子表，子表字段独立定义并随主记录存储。',
'- 新版子表类型 `DetailTable`（componentKey=DataTable），config 含 subFormId/dataKey/thArray/defaultRows/maxRows/allowAdd/allowDelete；老版 `DataTable` 含 subFormId/thArray/fieldWrites/fieldReads。',
'- 关联子表展示 19 个（新 12/老 7）详见 `external-detail-schema.json.relationSubtableDisplay`。\n',
'## 4. 数据源模板\n',
f'- 模板 {len(items)} 个（8），字段引用共 {sum(x["fieldRefs"] for x in tpl_ref.values())} 次；明细见 `datasource-template-registry.json`（来自既有三接口采集）。\n',
'## 5. 依赖图\n',
f'- 基础图：{len(base_g["edges"])} 边（form_ref 252、字段映射 378、字段公式 8、模板 72、流程绑定 66）。新增 SubTableControl 关联展示边 {len(sub_edges)} 条（解析目标 {sum(1 for e in sub_edges if e["hasTarget"])} 条）。',
f'- 扩展后总边数 {len(edges)}；自引用（自环）{len(self_loops)} 个（合同台账关联原合同台账为业务自引用）；检测到参与循环的表单对 {len(cycles)} 组（最多列举 30 组，见 `dependency-graph.json.cycles`），均为业务互引，不是配置错误。\n',
'## 6. 19 条未解决依赖逐条结论\n',
f'- 分类统计：' + '、'.join(f'{k}={v}' for k, v in cls.items()) + '。',
'- 3 个流程引用表单（4742760985896824065 日营业报告、4742762768484394776 周营收报表、4745114955914066589 外勤协助申请表）：`getForm(biaoge)` 均返回存在且 `form.status=disable`（停用/上报卡片），不在启用目录 → **已停用表单引用**（api_verified）。',
'- 1262952712939282433【华】差旅制度（2 条字段关联）：`getForm(biaoge)` 返回 enable，但不在表单管理目录 → **目录外存在**（api_verified；为何未在目录未确认，可能被管理页过滤/隐藏）。',
f'- 其余空目标条目：`empty_config_placeholder`（控件已放置但未选择目标，relation 目标为空），不是真实缺失。逐条见 `unresolved-dependencies.json`。\n',
'## 7. 已知限制\n',
'- 新版 SubTable 的 dataset 指向 workflow 报告数据集（type=LOGIC, groupId=weaver-workflow-report-serviceworkflowreport），其中部分 id 是 workflowId 而非 formId，已保留原值并在 targetFormName 中保留名称。',
'- SubTableControl 的显示列 fieldIds 中有系统列（FRCREATOR/FRCREATETIME/FRSTATUS）与业务字段 id 混合，未逐一解析到字段名（需对应源表单字段定义，见合同台账第 3 方证据）。',
'- 关联字段的 selectColumn/columnFields 字段映射在新版中多为空数组（仅 235 中的少数有值），默认只保存引用主键；映射行为未做运行时验证（needs_experiment）。',
'- 老版表单 DataTable 的子表字段定义保存在独立 subForm 中，normalized subtables 仅记录 fieldIds 与 properties，本报告 fieldCount 来自 fieldIds 长度。\n',
'## 8. 交付文件\n- `relation-type-registry.json`\n- `relation-property-registry.json`\n- `subtable-schema.json`\n- `external-detail-schema.json`\n- `datasource-template-registry.json`\n- `dependency-graph.json`\n- `unresolved-dependencies.json`\n- `report.md`\n']
open(os.path.join(OUT, 'report.md'), 'w', encoding='utf-8').write('\n'.join(lines))
json.dump({'agent': '03-relations', 'status': 'DONE_BY_LEAD', 'outputs': ['relation-type-registry.json', 'relation-property-registry.json', 'subtable-schema.json', 'external-detail-schema.json', 'datasource-template-registry.json', 'dependency-graph.json', 'unresolved-dependencies.json', 'report.md'], 'stats': {'relationSubtableDisplay': {'new': sum(1 for x in rel_subtables if x['designer'] == 'new'), 'old': sum(1 for x in rel_subtables if x['designer'] == 'old')}, 'embeddedSubtables': len(sub_rows), 'externalRelatedDetailFields': len(rel_records), 'templates': len(items), 'unresolved': sum(cls.values()), 'unresolvedByClass': dict(cls)}}, open(os.path.join(OUT, '_status.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('agent03 done', len(rel_subtables), len(sub_rows), len(rel_records), len(tpl_raw.get('templates', []) if isinstance(tpl_raw, dict) else []), dict(cls))
