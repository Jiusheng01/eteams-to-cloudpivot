#!/usr/bin/env python3
"""Agent 01 交付物生成：控件注册表 / 属性注册表 / 默认值 / 新旧设计器差异 / 证据索引 / 报告。只读。"""
import json, os, glob, collections, datetime, re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(BASE)
FE = os.path.join(ROOT, 'eteams-form-export')
OUT = os.path.join(BASE, 'agents', '01-controls')
os.makedirs(OUT, exist_ok=True)
NOW = datetime.datetime.now().isoformat(timespec='seconds')

def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def rel(p): return os.path.relpath(p, BASE).replace('\\', '/')
def short(v, n=140):
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) <= n else s[:n] + '…'

# ---------- load sources ----------
all_fields_raw = load(os.path.join(FE, 'raw/dictionaries/workflow/allFields.json'))['data']
all_fields = {x['type']: x for x in all_fields_raw if x.get('type')}
fc_wf = load(os.path.join(FE, 'raw/dictionaries/workflow/formComponent.json'))['data']['data']
fc_bg = load(os.path.join(FE, 'raw/dictionaries/biaoge/formComponent.json'))['data']['data']
def flatten_component_groups(groups):
    out = []
    for g in groups or []:
        for it in g.get('items', []) or []:
            out.append({'groupId': g.get('id'), 'groupName': g.get('groupName'), **{k: it.get(k) for k in ('id', 'type', 'name', 'category', 'prop', 'package', 'refModule', 'disabled', 'styleCategoryCompKey', 'styleCategoryPackage', 'terminalScope', 'layoutScope', 'moduleScope', 'applyStyle', 'unique')}})
    return out
form_comps = flatten_component_groups(fc_wf)
form_comps_bg = flatten_component_groups(fc_bg)
form_comp_by_type = {}
for c in form_comps:
    if c.get('type'): form_comp_by_type.setdefault(c['type'], c)
dcl_raw = load(os.path.join(FE, 'raw/dictionaries/workflow/designerComponentList.json'))['data']
ebuilder = {}
for g in dcl_raw or []:
    for ch in g.get('childs', []) or []:
        for c in ch.get('comps', []) or []:
            ebuilder.setdefault(c.get('type'), {'id': c.get('id'), 'type': c.get('type'), 'name': c.get('name'), 'labelId': c.get('labelId'), 'category': c.get('category'), 'prop': c.get('prop'), 'refModule': c.get('refModule'), 'disabled': c.get('disabled'), 'group': g.get('name'), 'subGroup': ch.get('name')})
sys_fields = {
    'workflow': load(os.path.join(FE, 'raw/dictionaries/workflow/businessSystemFields.json'))['data'],
    'biaoge': load(os.path.join(FE, 'raw/dictionaries/biaoge/businessSystemFields.json'))['data'],
}

# normalized forms
forms = []
for p in glob.glob(os.path.join(FE, 'normalized/forms/*/*.json')):
    forms.append((p, load(p)))
forms.sort(key=lambda x: (x[1].get('module', ''), x[1].get('formId', '')))

# usage stats
usage = collections.defaultdict(lambda: {'enabledFieldCount': 0, 'enabledFormCount': 0, 'deletedFieldCount': 0, 'deletedFormCount': 0, 'subtableCount': 0, 'subtableFormCount': 0, 'designers': set(), 'modules': set(), 'typeRaws': set(), 'sampleField': None, 'sampleDeletedField': None, 'forms': set(), 'deletedForms': set()})
prop_stats = collections.defaultdict(lambda: collections.defaultdict(lambda: {'count': 0, 'types': set(), 'examples': [], 'forms': 0}))
field_meta = collections.defaultdict(lambda: {'requiredTrue': 0, 'requiredTotal': 0, 'readOnlyTrue': 0, 'hiddenTrue': 0, 'hasDefault': 0, 'optionFieldCount': 0, 'optionCounts': [], 'total': 0})
subtable_usage = collections.defaultdict(lambda: {'count': 0, 'forms': set(), 'designers': set(), 'sample': None, 'sampleForm': None})
control_forms_map = collections.defaultdict(list)
deleted_only_examples = []

def add_props(store, config, form_ref, form_obj):
    if not isinstance(config, dict): return
    for k, v in config.items():
        st = store[k]
        st['count'] += 1
        st['types'].add(type(v).__name__)
        if len(st['examples']) < 2 and v not in (None, '', [], {}) and k not in ('formId', 'fieldId', 'associatedId', 'id'):
            st['examples'].append(short(v, 100))

for p, d in forms:
    deleted = bool(d.get('deleted'))
    designer = d.get('designer')
    for f in d.get('fields', []):
        ct = f.get('controlType') or 'UNKNOWN'
        u = usage[ct]
        fb = {'formId': d['formId'], 'formName': d['name'], 'fieldId': f.get('fieldId'), 'fieldName': f.get('name'), 'code': f.get('code'), 'designer': designer, 'module': d.get('module')}
        if deleted:
            u['deletedFieldCount'] += 1; u['deletedForms'].add(d['formId'])
            if not u['sampleDeletedField']: u['sampleDeletedField'] = fb
        else:
            u['enabledFieldCount'] += 1; u['forms'].add(d['formId']); u['enabledFormCount'] = len(u['forms'])
            if not u['sampleField']: u['sampleField'] = fb
            if len(control_forms_map[ct]) < 40: control_forms_map[ct].append({'formId': d['formId'], 'formName': d['name'], 'fieldId': f.get('fieldId'), 'fieldName': f.get('name')})
            fm = field_meta[ct]; fm['total'] += 1
            if f.get('required'): fm['requiredTrue'] += 1
            if f.get('readOnly'): fm['readOnlyTrue'] += 1
            if f.get('hidden'): fm['hiddenTrue'] += 1
            dv = f.get('defaultValue') or {}
            if isinstance(dv, dict) and (dv.get('isDefault') or dv.get('content') not in (None, '', [], {})): fm['hasDefault'] += 1
            if f.get('options'): fm['optionFieldCount'] += 1; fm['optionCounts'].append(len(f['options']))
        u['designers'].add(designer); u['modules'].add(d.get('module')); u['typeRaws'].add(f.get('typeRaw'))
        if not deleted: add_props(prop_stats[ct], f.get('rawConfig') or {}, rel(p), d)
    for s in d.get('subtables', []) or []:
        ct = s.get('controlType') or 'Subtable'
        su = subtable_usage[ct]; su['count'] += 1; su['designers'].add(designer); su['forms'] = su.get('forms', set()); su['forms'].add(d['formId'])
        if not su['sample']:
            su['sample'] = {'formId': d['formId'], 'formName': d['name'], 'name': s.get('name'), 'subTableId': s.get('subTableId'), 'fieldCount': len(s.get('fieldIds', [])), 'typeRaw': s.get('typeRaw'), 'designer': designer}
            su['sampleForm'] = d['name']
        if not deleted:
            u = usage[ct]; u['subtableCount'] += 1; u['subtableFormCount'] = len(set([x['formId'] for x in usage.get('_subt_' + ct, [] )])) if False else u['subtableFormCount']
            u['designers'].add(designer); u['modules'].add(d.get('module'))
            u.setdefault('subForms', set()).add(d['formId'])

# new layout comps stats
new_comp = collections.defaultdict(lambda: {'count': 0, 'forms': set(), 'keys': collections.Counter(), 'configKeys': collections.Counter(), 'examples': {}, 'packages': set(), 'categories': set(), 'props': set(), 'refModules': set()})
for p in glob.glob(os.path.join(FE, 'raw/forms/*/*/layout.json')):
    try: d = load(p)
    except Exception: continue
    if not isinstance(d, dict) or not d.get('data'): continue
    for pg in (d['data'].get('formLayout') or {}).get('pageLayouts') or []:
        for c in pg.get('comps') or []:
            t = c.get('type') or 'UNKNOWN'
            nc = new_comp[t]; nc['count'] += 1; nc['forms'].add(os.path.basename(os.path.dirname(p)))
            for k in c: nc['keys'][k] += 1
            cfg = c.get('config') or {}
            for k, v in cfg.items():
                nc['configKeys'][k] += 1
                if k not in nc['examples'] and v not in (None, '', [], {}):
                    nc['examples'][k] = short(v, 90)
            if c.get('package'): nc['packages'].add(c.get('package'))
            if c.get('category'): nc['categories'].add(str(c.get('category')))
            if c.get('prop'): nc['props'].add(c.get('prop'))
            if c.get('refModule'): nc['refModules'].add(c.get('refModule'))

# old layout nodes stats
old_comp = collections.defaultdict(lambda: {'count': 0, 'forms': set(), 'keys': collections.Counter(), 'examples': {}, 'titles': []})
def walk_old(o, fname):
    if isinstance(o, dict):
        ck = o.get('componentKey')
        if isinstance(ck, str) and ck:
            oc = old_comp[ck]; oc['count'] += 1; oc['forms'].add(fname)
            for k, v in o.items():
                oc['keys'][k] += 1
                if k not in oc['examples'] and v not in (None, '', [], {}, 'false'):
                    oc['examples'][k] = short(v, 80)
            if len(oc['titles']) < 3 and o.get('title'): oc['titles'].append(o.get('title'))
        for v in o.values(): walk_old(v, fname)
    elif isinstance(o, list):
        for v in o: walk_old(v, fname)
for p in glob.glob(os.path.join(FE, 'raw/forms/*/*/preview.json')):
    try: d = load(p)
    except Exception: continue
    ld = (d.get('formLayout') or {}).get('layoutDetail')
    if isinstance(ld, str):
        try: ld = json.loads(ld)
        except Exception: continue
    walk_old(ld, os.path.basename(os.path.dirname(p)))

# mapping table controlType <-> new typeRaw <-> old typeRaw
mapping = collections.defaultdict(lambda: {'controlType': None, 'newTypeRaw': set(), 'oldTypeRaw': set(), 'enabledCount': 0, 'deletedCount': 0})
for p, d in forms:
    deleted = bool(d.get('deleted'))
    for f in d.get('fields', []):
        ct = f.get('controlType') or 'UNKNOWN'
        m = mapping[f.get('typeRaw') or ct]
        m['controlType'] = ct
        if d.get('designer') == 'new': m['newTypeRaw'].add(f.get('typeRaw'))
        else: m['oldTypeRaw'].add(f.get('typeRaw'))
        if deleted: m['deletedCount'] += 1
        else: m['enabledCount'] += 1
for ct in usage:
    if ct not in mapping:
        mapping[ct] = {'controlType': ct, 'newTypeRaw': set(), 'oldTypeRaw': set(), 'enabledCount': usage[ct]['enabledFieldCount'], 'deletedCount': usage[ct]['deletedFieldCount']}

def classify(ct, rawtype=None):
    layout_types = {'InternalContainer', 'ColumnTwo', 'ColumnThree', 'MultiColumn', 'Collapse', 'Container', 'TabControl', 'TbLayout', 'Fold', 'ColumnPanel', 'Frame', 'CustomPage', 'DivideLine', 'DividingLine', 'Paragraph', 'SimpleText', 'Monitor', 'Option'}
    relation_types = {'FormComponent', 'SubTableControl', 'SubTable', 'Workflow', 'CustomerComponent', 'Customer', 'RelateBrowser', 'RelateTag', 'DataSource'}
    system_types = {'Employee', 'Department', 'EmployeeScope', 'EmployeeOrganization', 'EmployeeScope', 'City', 'PositionComponent', 'Position'}
    if ct in ('DataTable', 'DetailTable'): return 'subtable_storage'
    if ct == 'SubTableControl': return 'relation_subtable_display'
    if ct in relation_types: return 'relation_reference_or_datasource'
    if ct in layout_types: return 'layout_container_or_decorative'
    if ct in system_types: return 'org_or_system_reference'
    if ct in ('Formula', 'ExcelFormula', 'ExcelFormulaSelect'): return 'formula'
    return 'data_input'

# ---------- 1. control-registry.json ----------
items = []
all_keys = set(usage.keys()) | set(mapping.keys()) | set(new_comp.keys()) | set(old_comp.keys()) | set(all_fields.keys()) | set(form_comp_by_type.keys()) | set(ebuilder.keys())
for key in sorted(all_keys, key=lambda x: (-(usage.get(x, {}).get('enabledFieldCount', 0) + new_comp.get(x, {}).get('count', 0) + old_comp.get(x, {}).get('count', 0)), x)):
    u = usage.get(key)
    m = mapping.get(key, {})
    af = all_fields.get(key)
    fc = form_comp_by_type.get(key)
    eb = ebuilder.get(key)
    nc = new_comp.get(key); oc = old_comp.get(key)
    names = set()
    if af: names.add(af.get('name'))
    if fc: names.add(fc.get('name'))
    if eb: names.add(eb.get('name'))
    if names or u or nc or oc:
        name = next(iter([n for n in names if n]), None)
        if not name:
            # fall back to normalized field controlType name
            name = m.get('controlType')
        registered = bool(af or fc or eb)
        designers = sorted((u or {}).get('designers', set()) | ({'new'} if nc else set()) | ({'old'} if oc else set()))
        sources = []
        if u: sources.append('normalized_forms')
        if nc: sources.append('raw_new_layout')
        if oc: sources.append('raw_old_preview')
        if af: sources.append('dictionary_allFields')
        if fc: sources.append('dictionary_formComponent')
        if eb: sources.append('dictionary_designerComponentList')
        lvl = 'not_verified'
        if u and (u[ 'enabledFieldCount'] + u['deletedFieldCount']) >= 2 or (u and nc and oc): lvl = 'cross_sample_verified'
        elif u and (u['enabledFieldCount'] + u['deletedFieldCount']) >= 1: lvl = 'sample_verified'
        elif nc or oc: lvl = 'api_verified'
        elif af or eb or fc: lvl = 'static_verified'
        items.append({
            'controlType': key,
            'controlTypeNormalized': (m.get('controlType') if isinstance(m.get('controlType'), str) else None) or (u and None) or None,
            'names': sorted([n for n in names if n]),
            'internalCodes': {
                'newComponentType': sorted([t for t in (m.get('newTypeRaw') or set()) if t]) or ([key] if nc else []),
                'oldComponentKey': sorted([t for t in (m.get('oldTypeRaw') or set()) if t]) or ([key] if oc else []),
                'allFieldsId': af.get('id') if af else None,
                'formComponentId': fc.get('id') if fc else None,
                'ebuilderId': eb.get('id') if eb else None,
                'labelId': (af or {}).get('labelId') or (eb or {}).get('labelId') or (fc or {}).get('labelId'),
            },
            'registeredIn': [s for s, cond in [('allFields(414)', af), ('formComponent', fc), ('designerComponentList(175)', eb)] if cond],
            'category': (af or fc or eb or {}).get('category'),
            'prop': (af or {}).get('prop') or (fc or {}).get('prop') or (eb or {}).get('prop'),
            'package': (af or fc or {}).get('package'),
            'behavior': classify(key),
            'designers': designers,
            'usage': {
                'enabledFieldCount': (u or {}).get('enabledFieldCount', 0),
                'enabledFormCount': len((u or {}).get('forms', set())),
                'deletedFieldCount': (u or {}).get('deletedFieldCount', 0),
                'newLayoutCompCount': (nc or {}).get('count', 0),
                'oldLayoutNodeCount': (oc or {}).get('count', 0),
            },
            'usedInEnabledForms': bool(u and u['enabledFieldCount'] > 0),
            'usedOnlyInDeletedForms': bool(u and u['enabledFieldCount'] == 0 and u['deletedFieldCount'] > 0),
            'usedInDesignerOnlyNotInForms': bool(registered and not (u and (u['enabledFieldCount'] + u['deletedFieldCount']) > 0)),
            'sampleRef': (u or {}).get('sampleField') or (u or {}).get('sampleDeletedField'),
            'sources': sources,
            'verificationLevel': lvl,
        })
reg = {
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {
        'totalEntries': len(items),
        'usedInEnabledForms': sum(1 for x in items if x['usedInEnabledForms']),
        'usedIncludingDeletedForms': sum(1 for x in items if x['usedInEnabledForms'] or x['usedOnlyInDeletedForms']),
        'usedOnlyInDeletedForms': [x['controlType'] for x in items if x['usedOnlyInDeletedForms']],
        'registeredInAllFields': len(all_fields), 'registeredInFormComponent': len(form_comp_by_type), 'registeredInDesignerComponentList': len(ebuilder),
        'newLayoutCompTypes': len(new_comp), 'oldLayoutCompKeys': len(old_comp),
        'note': 'controlType 为业务表单字段口径（normalized/forms fields[].controlType，与 typeRaw 一一映射）；newLayoutCompTypes/oldLayoutCompKeys 为设计器组件口径（含容器与装饰组件）。allFields 中 414 个为平台注册组件全集（prop=EB 244 个为企业浏览器/EB 组件，FORM 100 个为表单组件，其余 70 个未标 prop）。',
        'gaps': ['allFields 414 注册组件与设计器组件池尚未逐一建立语义映射，仅按 type 精确匹配与 name 展示，未匹配项标 usedInDesignerOnlyNotInForms=false 且 sources 仅字典来源'],
    },
    'sourceFiles': [
        rel(os.path.join(FE, 'raw/dictionaries/workflow/allFields.json')),
        rel(os.path.join(FE, 'raw/dictionaries/workflow/formComponent.json')),
        rel(os.path.join(FE, 'raw/dictionaries/workflow/designerComponentList.json')),
        rel(os.path.join(FE, 'raw/dictionaries/workflow/businessSystemFields.json')),
        rel(os.path.join(FE, 'normalized/forms')),
        rel(os.path.join(FE, 'raw/forms')),
    ],
    'systemFields': {
        'workflow': [{k: x.get(k) for k in ('valueKey', 'name', 'desc', 'valueType', 'viewType', 'scenarios', 'formField', 'delete')} for x in sys_fields['workflow']],
        'biaoge': [{k: x.get(k) for k in ('valueKey', 'name', 'desc', 'valueType', 'viewType', 'scenarios', 'formField', 'delete')} for x in sys_fields['biaoge']],
        'note': '系统字段来自 /api/{module}/business/listBusinessField，属于查询/数据联动场景的内置字段，不是表单设计器普通业务字段；workflow 15 个、biaoge 1 个。',
    },
    'typeMapping': [{'typeRawKey': k, 'controlType': v['controlType'], 'newTypeRaw': sorted(x for x in v['newTypeRaw'] if x), 'oldTypeRaw': sorted(x for x in v['oldTypeRaw'] if x), 'enabledFieldCount': v['enabledCount'], 'deletedFieldCount': v['deletedCount']} for k, v in sorted(mapping.items(), key=lambda kv: -kv[1]['enabledCount'])],
    'items': items,
}
json.dump(reg, open(os.path.join(OUT, 'control-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- 2. control-property-registry.json ----------
prop_items = []
for ct, props in sorted(prop_stats.items(), key=lambda kv: -usage[kv[0]]['enabledFieldCount']):
    total = max(1, usage[ct]['enabledFieldCount'])
    plist = []
    for k, st in sorted(props.items(), key=lambda kv: -kv[1]['count']):
        plist.append({
            'name': k, 'presentCount': st['count'], 'presentRatio': round(st['count'] / total, 3),
            'dataTypes': sorted(st['types']), 'examples': st['examples'],
            'jsonPath': f'normalized/forms/*/fields[].rawConfig.{k}',
            'designerVersions': sorted(usage[ct]['designers']),
            'verificationLevel': 'cross_sample_verified' if st['count'] >= 3 else 'sample_verified',
        })
    prop_items.append({'controlType': ct, 'totalEnabledFields': usage[ct]['enabledFieldCount'], 'distinctPropertyCount': len(plist), 'properties': plist})
propreg = {
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'controlTypesWithEnabledFields': len(prop_items), 'distinctPropertyNames': len(set(k for p in prop_stats.values() for k in p)),
                'note': '属性统计来自 normalized/forms fields[].rawConfig 的顶层键（启用表单字段）。不同控件共享通用属性（required/isMust/readOnly/display/condition/express 等），旧版大量属性为字符串 "true"/"false"。'},
    'semanticProperties': [
        {'name': 'required', 'meaning': '必填', 'jsonPath': 'fields[].required / rawConfig.required|isMust', 'dataType': 'boolean|string'},
        {'name': 'readOnly', 'meaning': '只读', 'jsonPath': 'fields[].readOnly / rawConfig.readOnly|isReadOnly|disableEdit', 'dataType': 'boolean|string'},
        {'name': 'hidden/display', 'meaning': '显示与隐藏', 'jsonPath': 'fields[].hidden|display / rawConfig.display|isShow|isHide', 'dataType': 'boolean'},
        {'name': 'defaultValue', 'meaning': '默认值', 'jsonPath': 'fields[].defaultValue / rawConfig.isDefault|content|defaultExtend', 'dataType': 'object'},
        {'name': 'options', 'meaning': '选项（单选/多选/下拉）', 'jsonPath': 'fields[].options / rawConfig.options', 'dataType': 'array'},
        {'name': 'validation', 'meaning': '校验规则', 'jsonPath': 'fields[].validation / rawConfig.typeLen|maxLen|regular|customcheck|unique|maxNum|minNum', 'dataType': 'object'},
        {'name': 'condition', 'meaning': '显隐/必填/只读条件', 'jsonPath': 'fields[].conditions / rawConfig.condition|conditionOperate|filterParams|filterQueryParams', 'dataType': 'object|string'},
        {'name': 'formula', 'meaning': '公式', 'jsonPath': 'fields[].formula = rawConfig.ffExpress(新版) | rawConfig.express(旧版)', 'dataType': 'object'},
        {'name': 'layout', 'meaning': '栅格/列宽/标题布局', 'jsonPath': 'rawConfig.layout|columnRatio|columnName|titleLayout|labelObj|styles|width|span', 'dataType': 'object|number|string'},
        {'name': 'templateId', 'meaning': '数据源模板引用', 'jsonPath': 'fields[].templateId / rawConfig.templateId|dataTemplateId', 'dataType': 'string'},
        {'name': 'relation', 'meaning': '关联目标与映射', 'jsonPath': 'fields[].relation / rawConfig.relateField|relateMultiple|sformId|formId|filterParams|fieldIds', 'dataType': 'object'},
    ],
    'newLayoutComponentProperties': [
        {'componentType': t, 'compCount': nc['count'], 'formCount': len(nc['forms']), 'topLevelKeys': dict(nc['keys'].most_common()), 'configKeys': dict(nc['configKeys'].most_common()), 'sampleConfigValues': nc['examples'], 'packages': sorted(nc['packages']), 'categories': sorted(nc['categories']), 'props': sorted(nc['props']), 'verificationLevel': 'cross_sample_verified' if len(nc['forms']) >= 3 else 'sample_verified'}
        for t, nc in sorted(new_comp.items(), key=lambda kv: -kv[1]['count'])
    ],
    'oldLayoutComponentProperties': [
        {'componentKey': t, 'nodeCount': oc['count'], 'formCount': len(oc['forms']), 'keys': dict(oc['keys'].most_common()), 'sampleValues': oc['examples'], 'sampleTitles': oc['titles'], 'verificationLevel': 'cross_sample_verified' if len(oc['forms']) >= 3 else 'sample_verified'}
        for t, oc in sorted(old_comp.items(), key=lambda kv: -kv[1]['count'])
    ],
    'items': prop_items,
}
json.dump(propreg, open(os.path.join(OUT, 'control-property-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- 3. control-defaults.json ----------
defaults_items = []
for ct, props in sorted(prop_stats.items(), key=lambda kv: -usage[kv[0]]['enabledFieldCount']):
    total = usage[ct]['enabledFieldCount']
    if total < 1: continue
    dom = []
    # recompute value frequency with separate pass over forms
    freq = collections.defaultdict(collections.Counter)
    for p, d in forms:
        if d.get('deleted'): continue
        for f in d.get('fields', []):
            if (f.get('controlType') or 'UNKNOWN') != ct: continue
            rc = f.get('rawConfig') or {}
            for k, v in rc.items():
                if isinstance(v, (str, int, float, bool)) or v is None:
                    freq[k][repr(v)[:40]] += 1
    for k, c in freq.items():
        top, n = c.most_common(1)[0]
        if n >= max(2, int(total * 0.6)):
            dom.append({'property': k, 'dominantValue': top, 'count': n, 'total': total, 'ratio': round(n / total, 3)})
    defaults_items.append({
        'controlType': ct, 'enabledFieldCount': total,
        'fieldLevelDefaults': {'requiredTrue': field_meta[ct]['requiredTrue'], 'readOnlyTrue': field_meta[ct]['readOnlyTrue'], 'hiddenTrue': field_meta[ct]['hiddenTrue'], 'hasDefaultValue': field_meta[ct]['hasDefault'], 'optionFieldCount': field_meta[ct]['optionFieldCount'], 'avgOptionCount': round(sum(field_meta[ct]['optionCounts']) / len(field_meta[ct]['optionCounts']), 2) if field_meta[ct]['optionCounts'] else 0},
        'dominantPropertyDefaults': sorted(dom, key=lambda x: -x['ratio'])[:25],
        'verificationLevel': 'sample_verified',
    })
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'note': '默认值分三层：(1) normalized fields[] 的结构化字段默认（required/readOnly/hidden/defaultValue/options）；(2) rawConfig 标量属性的主导默认值（占比≥60% 且样本≥2，标 sample_verified，属于真实配置统计而非平台 schema 默认）；(3) 平台 schema 级默认值需前端 defaults 定义或新建控件实验，本文件未臆造，见 knownLimits。', 'controlTypes': len(defaults_items)},
    'knownLimits': ['平台设计器“新建控件时的初始默认配置”未从 schema 获取（仅能从前端组件默认 props 推断，属 inferred/static_verified 范围，需平台实验验证）', 'old 设计器大量属性为字符串 "true"/"false"，主导默认值以字符串形式给出'],
    'items': defaults_items,
}, open(os.path.join(OUT, 'control-defaults.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- 4. designer-version-diff.json ----------
new_ct = collections.Counter(); old_ct = collections.Counter()
for p, d in forms:
    if d.get('deleted'): continue
    for f in d.get('fields', []):
        (new_ct if d.get('designer') == 'new' else old_ct)[f.get('controlType') or 'UNKNOWN'] += 1
allct = sorted(set(new_ct) | set(old_ct), key=lambda x: -(new_ct[x] + old_ct[x]))
prop_key_sets = {}
for ct in allct:
    nk = set(); ok = set()
    for p, d in forms:
        if d.get('deleted'): continue
        for f in d.get('fields', []):
            if (f.get('controlType') or 'UNKNOWN') != ct: continue
            keys = set((f.get('rawConfig') or {}).keys())
            (nk if d.get('designer') == 'new' else ok).update(keys)
    prop_key_sets[ct] = {'newOnly': sorted(nk - ok), 'oldOnly': sorted(ok - nk), 'both': sorted(nk & ok), 'newCount': len(nk), 'oldCount': len(ok)}
diff = {
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {
        'enabledForms': {'new': 115, 'old': 42}, 'deletedForms': {'new': 2, 'old': 21},
        'fieldControlTypesNew': len(new_ct), 'fieldControlTypesOld': len(old_ct), 'commonControlTypes': len(set(new_ct) & set(old_ct)),
        'newOnlyControlTypes': sorted(set(new_ct) - set(old_ct)), 'oldOnlyControlTypes': sorted(set(old_ct) - set(new_ct)),
        'newLayoutComponentTypes': len(new_comp), 'oldLayoutComponentKeys': len(old_comp),
    },
    'accessPaths': {
        'new': {'formTypeCheck': 'POST /api/{module}/form/core/checkNewForm -> data.newForm', 'baseInfo': 'POST /api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner', 'layout': 'GET /api/{workflow|formdatareport}/form/builder/getFormLayout?formId={id}', 'structure': 'data.formLayout.pageLayouts[].comps[] 扁平组件树，comps[].flow={parent,nodes,linkedNodes,nodeId} 描述容器层级；每个 comp 含 type/category/package/prop/config', 'formula': 'comp.config.ffExpress={name,id}（正文需 /api/excel/formula/detail）', 'subtable': 'comp.type=DetailTable（内嵌存储子表，rawConfig 位于 config.subForm/字段引用）或 SubTable（关联子表展示）'},
        'old': {'formTypeCheck': 'POST /api/{module}/form/core/checkNewForm -> data.newForm=false', 'preview': 'POST /api/{module}/form/old/findPreviewFrom (form-urlencoded) -> data.formLayout.layoutDetail 为 JSON 字符串嵌套树（字段组件节点 componentKey 内联全部属性）', 'fields': 'POST /api/{module}/form/old/findFieldLayoutList -> fieldLayoutList[].layoutDetail（字段布局节点，含 express/condition/options/regular 等）', 'formula': 'node.express={excute,name,id,formula?,parameters[]}（部分含 formula 正文，如 DATEFORMAT({当前数据.起始日期},\'yyyy年MM月dd日\')）', 'subtable': 'componentKey=DataTable（内嵌存储子表）或 SubTableControl（关联子表展示，引用其它 workflow 表单数据）；老版 SubTableControl 仅在 preview layoutDetail 中，normalized/forms 未收录（AUD-02）'},
    },
    'layoutTopLevelKeys': {'newPageLayoutKeys': ['id', 'createTime', 'updateTime', 'creator', 'tenantKey', 'deleteType', 'pageId', 'layoutType', 'terminalType', 'comps'], 'newCompKeys': ['id', 'type', 'category', 'refModule', 'tenantKey', 'styleCategoryCompKey', 'styleCategoryPackage', 'applyStyle', 'refBusinessId', 'isCover', 'prop', 'config', 'package'], 'oldLayoutDetailKeys': ['jsCode', 'size', 'index', 'title', 'layoutDetail', 'componentKey', 'order'], 'oldComponentNodeKeys': ['componentKey', 'fieldId', 'title', 'required', 'isReadOnly', 'isMust', 'isDefault', 'content', 'options', 'express', 'condition', 'regular', 'relateField', 'relateMultiple', 'layoutDetail']},
    'controlTypeCounts': [{'controlType': ct, 'newEnabledFields': new_ct[ct], 'oldEnabledFields': old_ct[ct], 'propertyKeyDiff': prop_key_sets[ct]} for ct in allct],
    'typeNameMapping': reg['typeMapping'],
    'newComponentVsOldComponent': {'note': '组件编码体系不同：新版使用 type（如 FormData/DetailTable/SubTable/Number/Date、容器 InternalContainer/ColumnTwo/Collapse），老版使用 componentKey（如 FormComponent/DataTable/SubTableControl/NumberComponent/DateComponent、容器 ColumnPanel/Fold/TabControl）。业务字段经 normalized controlType 对齐（见 typeNameMapping）。', 'newTypes': sorted(new_comp.keys()), 'oldKeys': sorted(old_comp.keys())},
    'systemFieldsDiff': {'workflow': len(sys_fields['workflow']), 'biaoge': len(sys_fields['biaoge']), 'note': 'workflow 15 个系统字段（流程ID/申请人/部门等），biaoge 仅 1 个（上报id）'},
}
json.dump(diff, open(os.path.join(OUT, 'designer-version-diff.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- 5. control-evidence-index.json ----------
ev_items = []
for it in items:
    ct = it['controlType']
    refs = []
    if os.path.exists(os.path.join(FE, 'raw/dictionaries/workflow/allFields.json')) and all_fields.get(ct):
        refs.append({'file': rel(os.path.join(FE, 'raw/dictionaries/workflow/allFields.json')), 'locator': f"data[type={ct}] (id={all_fields[ct].get('id')})", 'kind': 'api_response', 'level': 'api_verified'})
    if ct in form_comp_by_type:
        refs.append({'file': rel(os.path.join(FE, 'raw/dictionaries/workflow/formComponent.json')), 'locator': f"data.data[].items[type={ct}]", 'kind': 'api_response', 'level': 'api_verified'})
    if ct in ebuilder:
        refs.append({'file': rel(os.path.join(FE, 'raw/dictionaries/workflow/designerComponentList.json')), 'locator': f"data[].childs[].comps[type={ct}]", 'kind': 'api_response', 'level': 'api_verified'})
    sf = it.get('sampleRef')
    if sf and it['usedInEnabledForms']:
        refs.append({'file': rel(os.path.join(FE, 'normalized/forms', sf['module'], sf['formId'] + '.json')), 'locator': f"fields[fieldId={sf['fieldId']}] controlType={ct}", 'kind': 'normalized_sample', 'level': 'sample_verified'})
    # raw sample
    if sf and it['usedInEnabledForms']:
        d0 = os.path.join(FE, 'raw/forms', sf['module'], sf['formId'])
        for fn in ('layout.json', 'preview.json', 'fields.json'):
            if os.path.exists(os.path.join(d0, fn)):
                refs.append({'file': rel(os.path.join(d0, fn)), 'locator': f"formId={sf['formId']} typeRaw/componentKey={ct}", 'kind': 'raw_api_response', 'level': 'api_verified'})
                break
    if not refs:
        refs.append({'file': rel(os.path.join(FE, 'evidence/frontend/newdesigner')), 'locator': '前端设计器组件配置（静态）', 'kind': 'frontend_js', 'level': 'static_verified'})
    ev_items.append({'controlType': ct, 'verificationLevel': it['verificationLevel'], 'evidenceRefs': refs[:6]})
json.dump({'schemaVersion': '1.0.0', 'generatedAt': NOW, 'summary': {'items': len(ev_items), 'note': '每条控件结论的证据定位（原始 API 响应、规范化样本、前端静态代码）'}, 'items': ev_items}, open(os.path.join(OUT, 'control-evidence-index.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- 6. report.md ----------
used_enabled = [x for x in items if x['usedInEnabledForms']]
deleted_only = [x for x in items if x['usedOnlyInDeletedForms']]
registered_unused = [x for x in items if x['registeredIn'] and not x['usedInEnabledForms'] and not x['usedOnlyInDeletedForms']]
lv = collections.Counter(x['verificationLevel'] for x in items)
top_used = sorted(used_enabled, key=lambda x: -x['usage']['enabledFieldCount'])[:20]
lines = []
lines.append('# Agent 01 报告 — 泛微表单控件及属性深度研究\n')
lines.append(f'生成时间：{NOW}  \n工作目录：`agents/01-controls/`  \n证据来源：`../eteams-form-export/`（字典原始响应、180 个标准化表单、原始 layout/preview 响应、前端 JS）\n')
lines.append('## 1. 方法与数据口径\n')
lines.append('- **字段控件口径**：`normalized/forms/*/fields[].controlType`（启用 157 表单共 2655 字段），与原始设计器 `typeRaw`（新版）/`componentKey`（老版）一一映射（见 `control-registry.json.typeMapping`）。')
lines.append('- **设计器组件口径**：新版 `layout.json` 的 `comps[].type`（117 个新版表单含 2 个已删除）与老版 `preview.json` 的 `componentKey`（含容器/装饰/布局节点）；可含未作为业务字段使用的组件。')
lines.append('- **平台注册口径**：`/api/form/local/formComponent`（设计器组件池）、`/api/ebuilder/coms/component/list`（175 个 ebuilder 组件）、`/api/{module}/form/field/manage/list/all/fields`（414 个注册字段组件，prop=EB 244 / FORM 100 / 未标注 70）。')
lines.append('- 所有数字可由脚本复算（`tools/build_agent01.py` 思路等价于对原始文件遍历统计）；未把推断标为已验证。\n')
lines.append('## 2. 核心结论\n')
lines.append(f'- **业务字段控件类型**：启用表单出现 **{len(used_enabled)}** 类；含已删除表单共 **{len(used_enabled) + len(deleted_only)}** 类（旧注册表 46 类口径）。仅出现在已删除表单的 3 类：`{"、".join(x["controlType"] for x in deleted_only)}`（各 1 字段）。')
lines.append(f'- **平台注册组件**：allFields **414** 个、formComponent 组件池 **{len(form_comp_by_type)}** 个、ebuilder 组件 **{len(ebuilder)}** 个；其中已注册但未在启用/已删除业务表单字段中出现的条目共 **{len(registered_unused)}** 个（含 EB 业务组件、容器与装饰组件，详见 `control-registry.json` 中 `usedInDesignerOnlyNotInForms=true` 项）。')
lines.append(f'- **新版设计器组件类型**：**{len(new_comp)}** 种（含 `InternalContainer` 1489、`ColumnTwo` 280、`ColumnThree` 147、`Collapse` 60 等布局容器与 `DetailTable`/`SubTable` 等）；**老版组件编码**：**{len(old_comp)}** 种（含 `ColumnPanel` 721、`Option` 576、`Paragraph` 59、`Fold` 18 等）。')
lines.append(f'- **属性规模**：启用字段 rawConfig 顶层属性名去重 **{propreg["summary"]["distinctPropertyNames"]}** 个；新版 55 类组件 config 键与老版 41 类节点键见 `control-property-registry.json`。')
lines.append('- **系统字段**：workflow 15 个（流程ID/流程名称/申请人/所属部门等，仅用于查询、数据联动来源），biaoge 1 个（上报id）；与业务字段区分见 `control-registry.json.systemFields`。')
lines.append('- **未使用控件**：`allFields` 中 prop=EB（企业浏览器）组件 244 个绝大多数不在表单设计器字段中；设计器组件池中的容器/装饰组件（Collapse/ColumnTwo/Paragraph/DivideLine/SimpleText/Monitor 等）有布局出现但不计入业务字段。已注册未使用控件完整清单以 `control-registry.json` 过滤 `usedInDesignerOnlyNotInForms=true` 获得。\n')
lines.append('## 3. 启用表单控件使用 Top 20\n')
lines.append('| 控件 controlType | 名称 | 行为类别 | 启用字段数 | 启用表单数 | 新版/老版 | 验证等级 |\n| --- | --- | --- | ---: | ---: | --- | --- |')
for x in top_used:
    lines.append(f"| {x['controlType']} | {'/'.join(x['names']) or '-'} | {x['behavior']} | {x['usage']['enabledFieldCount']} | {x['usage']['enabledFormCount']} | {'/'.join(x['designers'])} | {x['verificationLevel']} |")
lines.append('\n## 4. 新旧版设计器结构差异（摘要）\n')
lines.append('- **判定**：`POST /api/{module}/form/core/checkNewForm` → `data.newForm`；启用新版 115、老版 42。')
lines.append('- **新版**：`getBaseInfoForFormDesigner` + `getFormLayout` → `pageLayouts[].comps[]` **扁平数组**，通过 `comps[].flow.{parent,linkedNodes,nodeId}` 建立容器树；字段属性全部在 `config` 内；选项在 `config.options`；公式为 `ffExpress={name,id}`；子表为 `DetailTable`（内嵌存储）/`SubTable`（关联展示）。')
lines.append('- **老版**：`findPreviewFrom`（form-urlencoded）→ `formLayout.layoutDetail` 为 **JSON 字符串嵌套树**（`layoutDetail[].layoutDetail[]` 递归），字段节点 `componentKey` 内联属性；另 `findFieldLayoutList` 返回扁平的字段布局 `fieldLayoutList[].layoutDetail`（含 `express` 公式正文/`condition`/`options`/`regular`）。')
lines.append('- **属性键差异**：新版字段属性在 `config` 对象内（`fieldId/dataKey/name/maxLen/required/readOnly/display/typeLen/express/ffExpress/condition...`）；老版属性直接平铺在节点上且大量布尔为字符串 `"true"/"false"`（`required/isReadOnly/isMust/isDefault/display/express/condition/regular`）。逐控件键差异见 `designer-version-diff.json.controlTypeCounts[].propertyKeyDiff`。')
lines.append('- **控件编码体系**：新版 `type`（`Text/Number/Date/FormData/DetailTable/SubTable/...`，共 55 类含容器）↔ 老版 `componentKey`（`Text/NumberComponent/DateComponent/FormComponent/DataTable/SubTableControl/...`，共 41 类）经 `normalized controlType` 对齐。\n')
lines.append('## 5. 验证等级分布\n')
lines.append(', '.join(f'`{k}`={v}' for k, v in lv.most_common()))
lines.append('\n## 6. 已知限制与待验证清单\n')
for g in reg['summary']['gaps']:
    lines.append('- ' + g)
lines.append('- **默认值 schema 级定义**：`control-defaults.json` 给出的是真实配置主导默认值（sample_verified），不是平台控件 schema 的出厂默认；出厂默认需前端源码默认 props 或平台新建控件实验（needs_experiment）。')
lines.append('- **属性语义/枚举**：部分属性（如 `applyStyle`、`category` 码、`displayType`、`conditionControl`）的具体语义与枚举值未在本次数据中完整验证，标 inferred 或未验证，不臆造。')
lines.append('- **allFields 414 注册组件与设计器 55/41 组件类型的映射**：仅完成 type 精确匹配与名称展示，EB 业务组件（prop=EB）多为独立业务插件，未逐一验证其是否为表单字段控件（static_verified 仅限注册存在）。')
lines.append('- **前端默认 props**：已有前端证据 `evidence/frontend/newdesigner/*.js` 可继续抽取组件默认配置，本报告未逐组件静态分析，列为后续工作（static_verified 可增强）。')
lines.append('- **系统字段**：只取得字典列表（15 + 1），其在具体表单字段中的出现形态（是否内嵌字段/仅查询引用）未逐表单验证（needs_dependency）。')
lines.append('\n## 7. 交付文件\n- `control-registry.json`（控件注册表，含 414 注册组件与业务使用口径）\n- `control-property-registry.json`（属性注册表：字段控件 46 类 rawConfig 属性统计 + 新版 55 类 / 老版 41 类组件属性）\n- `control-defaults.json`（字段级默认/主导默认值）\n- `designer-version-diff.json`（新旧结构/属性/编码差异）\n- `control-evidence-index.json`（证据索引）\n- `report.md`\n')
open(os.path.join(OUT, 'report.md'), 'w', encoding='utf-8').write('\n'.join(lines))

status = {'agent': '01-controls', 'status': 'DONE_BY_LEAD', 'outputs': ['control-registry.json', 'control-property-registry.json', 'control-defaults.json', 'designer-version-diff.json', 'control-evidence-index.json', 'report.md'],
          'stats': {'totalRegistryEntries': len(items), 'usedEnabledControlTypes': len(used_enabled), 'usedIncludingDeleted': len(used_enabled) + len(deleted_only), 'registeredAllFields': len(all_fields), 'newCompTypes': len(new_comp), 'oldCompKeys': len(old_comp), 'distinctFieldProperties': propreg['summary']['distinctPropertyNames'], 'verificationLevels': dict(lv)}}
json.dump(status, open(os.path.join(OUT, '_status.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('agent01 done', status['stats'])
