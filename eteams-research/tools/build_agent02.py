#!/usr/bin/env python3
"""Agent 02 交付物生成：公式、函数、字段映射、事件、联动、校验。"""
import json, os, glob, re, collections, datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(BASE)
FE = os.path.join(ROOT, 'eteams-form-export')
OUT = os.path.join(BASE, 'agents', '02-form-logic')
EV = os.path.join(BASE, 'evidence', 'api-calls', 'a02-formula')
os.makedirs(OUT, exist_ok=True)
NOW = datetime.datetime.now().isoformat(timespec='seconds')
def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def rel(p): return os.path.relpath(p, BASE).replace('\\', '/')
def short(v, n=300):
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) <= n else s[:n] + '…'

forms = []
for p in glob.glob(os.path.join(FE, 'normalized/forms/*/*.json')):
    d = load(p); forms.append((p, d))
forms.sort(key=lambda x: (x[1].get('module', ''), x[1].get('formId', '')))
form_index = {d['formId']: d for _, d in forms}

# ---------- formula details ----------
detail_dir = os.path.join(EV, 'details')
details = {}
for p in glob.glob(os.path.join(detail_dir, 'fd-*.json')):
    try:
        j = load(p)
    except Exception: continue
    rj = j.get('resultJson')
    if isinstance(rj, str):
        try: rj = json.loads(rj)
        except Exception: rj = None
    data = (rj or {}).get('data') or {}
    fid = data.get('id') or os.path.basename(p)[3:-5]
    details[str(fid)] = {'rawFile': rel(p), 'data': data, 'permission': j.get('permission')}

# formula fields from normalized
formula_fields = []
for p, d in forms:
    for f in d.get('fields', []):
        fm = f.get('formula')
        if isinstance(fm, dict) and fm:
            formula_fields.append({'formPath': rel(p), 'formId': d['formId'], 'formName': d['name'], 'module': d.get('module'), 'designer': d.get('designer'), 'deleted': bool(d.get('deleted')), 'fieldId': f.get('fieldId'), 'fieldName': f.get('name'), 'fieldCode': f.get('code'), 'formulaRef': fm})

# function registry
fl = load(os.path.join(EV, 'probe1', 'formula-funclist-empty.json'))
func_groups = []
func_by_name = {}
for g in fl.get('data', []) or []:
    children = g.get('children', []) or []
    func_groups.append({'group': g.get('name'), 'dataType': g.get('dataType'), 'action': g.get('action'), 'type': g.get('type'), 'count': len(children)})
    for c in children:
        if c.get('name'):
            func_by_name[c['name'].upper()] = {'name': c.get('name'), 'chineseName': c.get('chineseName'), 'group': g.get('name'), 'description': c.get('description'), 'example': c.get('example'), 'result': c.get('result'), 'formatString': c.get('formatString'), 'paramDescs': c.get('paramDescs'), 'paramCount': c.get('paramCount'), 'paramStatuses': c.get('paramStatuses'), 'returnType': c.get('returnType'), 'type': c.get('type'), 'validForm': c.get('validForm')}

fn_re = re.compile(r'\b([A-Z][A-Z0-9_]{1,})\s*\(')
field_re = re.compile(r'\{([^{}.()]+)\.([^{}.()]+)\}')
func_usage = collections.Counter()
formula_items = []
mapping_rows = []
for ff in formula_fields:
    fm = ff['formulaRef']
    fid = str(fm.get('id') or '')
    det = details.get(fid, {})
    data = det.get('data') or {}
    body = data.get('expressSql') or data.get('expressSqlOld') or fm.get('formula') or ''
    body_old = data.get('expressSqlOld') or ''
    funcs = sorted(set(m.upper() for m in fn_re.findall(body or '')))
    for fn in fn_re.findall(body or ''): func_usage[fn.upper()] += 1
    params = []
    for prm in (data.get('parameters') or fm.get('parameters') or []):
        params.append({'fieldId': prm.get('fieldId'), 'formId': prm.get('formId') or prm.get('sFormId'), 'title': prm.get('title') or prm.get('name'), 'properKey': prm.get('properKey') or prm.get('fieldType'), 'module': prm.get('module'), 'name': prm.get('name'), 'parent': prm.get('parent')})
    refs = []
    for fmn, fld in field_re.findall(body or ''):
        refs.append({'formName': fmn.strip(), 'fieldName': fld.strip()})
    level = 'api_verified' if body and data else ('sample_verified' if body else 'not_verified')
    formula_items.append({
        'formulaId': fid, 'formulaName': data.get('name') or fm.get('name'), 'designer': ff['designer'], 'module': ff['module'],
        'formId': ff['formId'], 'formName': ff['formName'], 'fieldId': ff['fieldId'], 'fieldName': ff['fieldName'], 'fieldCode': ff['fieldCode'],
        'deleted': ff['deleted'],
        'formulaBody': body, 'formulaBodyOld': body_old if body_old != body else None,
        'returnType': data.get('returnType'), 'formulaModule': data.get('module'), 'isDelete': data.get('isDelete'),
        'functions': funcs, 'parameters': params, 'fieldRefsInBody': refs,
        'hasBodyFromApi': bool(data), 'inlineFormulaTextAvailable': bool(fm.get('formula')),
        'apiSource': 'POST /api/excel/formula/detail {formulaId}' if data else None,
        'rawFile': det.get('rawFile'), 'evidenceFile': ff['formPath'],
        'verificationLevel': level,
        'knownLimits': [] if data else ['公式正文未通过 API 获取'],
    })
    # integrity check of params
    for prm in params:
        frm = form_index.get(str(prm['formId'])) if prm['formId'] else None
        exists = False
        if frm:
            exists = any(str(x.get('fieldId')) == str(prm['fieldId']) for x in frm.get('fields', []))
        mapping_rows.append({'formulaId': fid, 'formulaName': formula_items[-1]['formulaName'], 'formId': ff['formId'], 'formName': ff['formName'], 'fieldId': ff['fieldId'], 'fieldName': ff['fieldName'], 'paramFieldId': prm['fieldId'], 'paramFormId': prm['formId'], 'paramTitle': prm['title'], 'paramProperKey': prm['properKey'], 'paramTargetFormFound': bool(frm), 'paramTargetFieldExistsInNormalized': exists if frm else None})

json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'formulaFields': len(formula_items), 'byDesigner': dict(collections.Counter(x['designer'] for x in formula_items)), 'deletedFormFormulaFields': sum(1 for x in formula_items if x['deleted']), 'uniqueFormulaIds': len(set(x['formulaId'] for x in formula_items)), 'bodyFromApi': sum(1 for x in formula_items if x['hasBodyFromApi']), 'inlineBodyOld': sum(1 for x in formula_items if x['inlineFormulaTextAvailable']), 'discovery': '新版布局仅返回 ffExpress/express={name,id} 引用；公式正文通过只读接口 POST /api/excel/formula/detail {formulaId} 获取（响应 resultJson.data.expressSql / expressSqlOld / parameters / returnType）。老版 express 部分内联 formula 正文（4/6），其余同样由该接口补全。'},
    'api': {'path': '/api/excel/formula/detail', 'method': 'POST', 'request': {'formulaId': '<id>'}, 'responsePaths': ['resultJson.data.id', 'resultJson.data.name', 'resultJson.data.expressSql', 'resultJson.data.expressSqlOld', 'resultJson.data.parameters[]', 'resultJson.data.returnType', 'resultJson.data.module', 'resultJson.data.dataSources'], 'evidence': rel(os.path.join(EV, 'probe1', 'formula-detail-*.json')) if False else 'evidence/api-calls/a02-formula/probe1/ + details/'},
    'items': formula_items,
}, open(os.path.join(OUT, 'formula-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

func_items = []
for name, fn in sorted(func_by_name.items()):
    func_items.append({**fn, 'usageCountInCollectedFormulas': func_usage.get(name, 0), 'verificationLevel': 'api_verified' if fn.get('formatString') or fn.get('description') else 'sample_verified'})
unknown_funcs = sorted(set(func_usage) - set(func_by_name))
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'functionCount': len(func_items), 'groups': func_groups, 'usedFunctionNames': len(func_usage), 'usedFunctionsNotInRegistry': unknown_funcs, 'source': 'POST /api/excel/formula/funcList {} -> data[].children[]', 'evidence': rel(os.path.join(EV, 'probe1', 'formula-funclist-empty.json'))},
    'usageRanking': [{'name': k, 'count': v, 'inRegistry': k in func_by_name} for k, v in func_usage.most_common()],
    'items': func_items,
}, open(os.path.join(OUT, 'formula-function-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'formulaFieldMappings': len(formula_items), 'parameterRefs': len(mapping_rows), 'paramRefsResolvedInNormalized': sum(1 for r in mapping_rows if r['paramTargetFieldExistsInNormalized']), 'paramRefsUnresolved': sum(1 for r in mapping_rows if r['paramTargetFieldExistsInNormalized'] is False), 'paramRefsNoForm': sum(1 for r in mapping_rows if r['paramTargetFieldExistsInNormalized'] is None)},
    'syntax': {'newDesignerFieldRef': '{{dataKey}} 与 {表单名.字段标题}（expressSql 正文中同时存在）', 'oldDesignerFieldRef': '{当前数据.字段标题} / {流程表单名.字段标题}（expressSqlOld 与 express.parameters[] 给出 fieldId 映射）', 'note': '公式正文由平台在保存时规范化为 expressSql/expressSqlOld，字段引用以 {表单标题.字段标题} 表达，parameters[] 给出 fieldId/formId/properKey 精确映射。'},
    'formulaFieldIndex': [{'formulaId': x['formulaId'], 'formulaName': x['formulaName'], 'formId': x['formId'], 'formName': x['formName'], 'fieldId': x['fieldId'], 'fieldName': x['fieldName'], 'designer': x['designer'], 'module': x['module']} for x in formula_items],
    'items': mapping_rows,
}, open(os.path.join(OUT, 'formula-field-mapping.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- events / buttons ----------
event_group_items = []; combutton_items = []; combutton_key_present = 0; combutton_nonempty = 0; eventgroup_key_present = 0
for p in glob.glob(os.path.join(FE, 'raw/forms/*/*/layout.json')):
    try: d = load(p)
    except Exception: continue
    if not isinstance(d, dict) or not d.get('data'): continue
    formId = os.path.basename(os.path.dirname(p))
    fobj = form_index.get(formId, {})
    for pg in (d['data'].get('formLayout') or {}).get('pageLayouts') or []:
        for c in pg.get('comps') or []:
            cfg = c.get('config') or {}
            if 'eventGroup' in cfg:
                eventgroup_key_present += 1
            if cfg.get('eventGroup'):
                eg = cfg.get('eventGroup')
                try: parsed = json.loads(eg) if isinstance(eg, str) else eg
                except Exception: parsed = eg
                cnt = 0
                def count_events(o):
                    n = 0
                    if isinstance(o, dict):
                        if o.get('events'): n += len(o['events'])
                        for v in o.values(): n += count_events(v)
                    elif isinstance(o, list):
                        for v in o: n += count_events(v)
                    return n
                cnt = count_events(parsed)
                event_group_items.append({'formId': formId, 'formName': fobj.get('name'), 'designer': 'new', 'componentType': c.get('type'), 'fieldId': cfg.get('fieldId'), 'title': cfg.get('title') or cfg.get('name'), 'eventCount': cnt, 'eventGroup': parsed, 'evidenceFile': rel(p), 'verificationLevel': 'sample_verified'})
            if 'comButton' in cfg:
                combutton_key_present += 1
                if cfg.get('comButton') not in (None, '', '[]', []): combutton_nonempty += 1
            if cfg.get('comButton') not in (None, '', '[]', []):
                cb = cfg.get('comButton')
                try: parsed_cb = json.loads(cb) if isinstance(cb, str) else cb
                except Exception: parsed_cb = cb
                n = 0
                if isinstance(parsed_cb, list):
                    for row in parsed_cb:
                        if isinstance(row, list):
                            for b in row:
                                if isinstance(b, dict) and b.get('name'): n += 1
                combutton_items.append({'formId': formId, 'formName': fobj.get('name'), 'designer': 'new', 'componentType': c.get('type'), 'fieldId': cfg.get('fieldId'), 'title': cfg.get('title') or cfg.get('name'), 'buttonCount': n, 'comButton': parsed_cb, 'evidenceFile': rel(p), 'verificationLevel': 'sample_verified'})

# old jsCode non-empty check
old_js = 0
for p in glob.glob(os.path.join(FE, 'raw/forms/*/*/preview.json')):
    try: d = load(p)
    except Exception: continue
    ld = (d.get('formLayout') or {}).get('layoutDetail')
    if isinstance(ld, str):
        try: ld = json.loads(ld)
        except Exception: continue
    if isinstance(ld, dict) and ld.get('jsCode') and str(ld.get('jsCode')).strip(): old_js += 1

json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'newFieldOrComponentEventConfigs': len(event_group_items), 'newEventConfigForms': len(set(x['formId'] for x in event_group_items)), 'newRowButtonConfigs': len(combutton_items), 'newRowButtonForms': len(set(x['formId'] for x in combutton_items)), 'comButtonKeyPresentComps': combutton_key_present, 'comButtonNonEmptyComps': combutton_nonempty, 'eventGroupKeyPresentComps': eventgroup_key_present, 'oldJsCodeNonEmptyForms': old_js, 'normalizedFormLevelButtons': 0,
                'formLevelEvents': '未在任何布局响应中发现表单级事件/规则对象（getFormLayout 的 data.formLayout 无 events/rules 键；老版 layoutDetail.jsCode 全部为空；normalized events/buttons 均为空）',
                'finding': '事件配置仅存在于新版设计器的组件级 eventGroup（如点击子表行打开流程详情 NewPage）与子表行自定义按钮 comButton；未见表单级事件配置与后端独立业务规则接口。'},
    'frontendEvidence': ['eteams-form-export/evidence/frontend/newdesigner/form_button_config.js', 'eteams-form-export/evidence/frontend/newdesigner/form_config.js', 'eteams-form-export/evidence/frontend/newdesigner/form_builder.js', 'eteams-form-export/evidence/frontend/newdesigner/lib_formbuilder.js'],
    'unverified': ['表单级业务规则/事件是否存在独立配置接口（仅确认布局响应未返回；前端 JS 中未见调用样式的真实响应，列为 needs_dependency / not_verified）', '工作流节点事件/自动化配置见 Agent 04 流程规范'],
    'items': {'eventGroup': event_group_items, 'comButton': combutton_items},
}, open(os.path.join(OUT, 'form-event-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- linkage conditions ----------
cond_items = []; cond_by = collections.Counter(); op_counter = collections.Counter(); term_counter = collections.Counter()
for p, d in forms:
    if d.get('deleted'): continue
    for f in d.get('fields', []):
        c = f.get('conditions')
        if not isinstance(c, dict) or not c: continue
        cats = []
        # old-style display/required condition
        if isinstance(c.get('condition'), dict) and c['condition'].get('fields'):
            cats.append('field_condition_rule')
            for rule in c['condition']['fields']:
                if isinstance(rule, dict):
                    op_counter[str(rule.get('operate'))] += 1
            cond_items.append({'formId': d['formId'], 'formName': d['name'], 'designer': d['designer'], 'fieldId': f.get('fieldId'), 'fieldName': f.get('name'), 'category': 'field_condition_rule', 'rule': c.get('condition'), 'evidenceFile': rel(p), 'verificationLevel': 'sample_verified'})
        fp = c.get('filterParams'); fq = c.get('filterQueryParams')
        def nonempty(v):
            if isinstance(v, str): return v.strip() not in ('', '{}', '[]', 'null')
            if isinstance(v, (dict, list)): return bool(v)
            return False
        if nonempty(fp) or nonempty(fq):
            cats.append('relation_filter_condition')
            for key in ('filterParams', 'filterQueryParams'):
                v = c.get(key)
                if isinstance(v, str):
                    try: v = json.loads(v)
                    except Exception: v = None
                if isinstance(v, dict):
                    for arr_key in ('filterFormDatas', 'types', 'filters'):
                        for rule in v.get(arr_key) or []:
                            if isinstance(rule, dict) and rule.get('term'): term_counter[str(rule.get('term'))] += 1
            cond_items.append({'formId': d['formId'], 'formName': d['name'], 'designer': d['designer'], 'fieldId': f.get('fieldId'), 'fieldName': f.get('name'), 'category': 'relation_filter_condition', 'conditionOperate': c.get('conditionOperate'), 'filterParams': fp, 'filterQueryParams': fq, 'evidenceFile': rel(p), 'verificationLevel': 'sample_verified'})
        for cat in cats: cond_by[(d['designer'], cat)] += 1

json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'fieldsWithConditionLikeConfig': len({(x['formId'], x['fieldId'], x['category']) for x in cond_items}), 'byDesignerAndCategory': {f'{k[0]}:{k[1]}': v for k, v in cond_by.items()}, 'ruleOperators': dict(op_counter.most_common(20)), 'filterTerms': dict(term_counter.most_common(20)),
                'finding': '老版设计器存在字段级条件规则（conditions.condition: {ruleValue, operate, fields[{fieldId, operate, values/select}]}，用于字段显隐/必填等联动，样本见 items）；两版均存在关联筛选条件 filterParams/filterQueryParams（作用于关联字段目标数据过滤）。新版 getFormLayout 的组件 config 中未发现字段级显隐条件对象（无 condition/displayFormula 非空配置），新版是否存在通过其它接口保存的条件规则未验证。',
                'newDesignerDisplayFormula': 'not_found_in_layout_responses'},
    'structureSchemas': {
        'old_field_condition_rule': {'path': 'normalized fields[].conditions.condition', 'fields': ['ruleValue (retain 等)', 'operate (and/or)', 'fields[].fieldId', 'fields[].operate (in/eq/...)', 'fields[].values[]', 'fields[].select']},
        'relation_filter': {'path': 'normalized fields[].conditions.filterParams / filterQueryParams（JSON 字符串）', 'fields': ['filterFormDatas[].sourceType (variable/constant)', 'filterFormDatas[].term (eq/in/...)', 'filterFormDatas[].sourceFile (fieldId)', 'filterFormDatas[].fieldId', 'filterFormDatas[].com_key', 'filterQueryParams.formId', 'filterQueryParams.filterFormDatas[].freezeComponentKey']},
    },
    'items': cond_items,
}, open(os.path.join(OUT, 'field-linkage-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- validation rules ----------
val_items = []; val_counts = collections.defaultdict(collections.Counter); val_samples = collections.defaultdict(list); val_total = collections.Counter()
for p, d in forms:
    if d.get('deleted'): continue
    for f in d.get('fields', []):
        v = f.get('validation')
        if not isinstance(v, dict): continue
        val_total[d['designer']] += 1
        for k, vv in v.items():
            active = vv not in (None, '', False, 0, 'false', 'False', '0')
            if isinstance(vv, (list, dict)): active = bool(vv)
            if active:
                val_counts[d['designer']][k] += 1
                if len(val_samples[(d['designer'], k)]) < 3 and k not in ('typeLen', 'required', 'maxLen'):
                    val_samples[(d['designer'], k)].append({'formId': d['formId'], 'formName': d['name'], 'fieldName': f.get('name'), 'value': short(vv, 160)})
# long text lengths distribution for typeLen/maxLen
len_stats = collections.defaultdict(collections.Counter)
for p, d in forms:
    if d.get('deleted'): continue
    for f in d.get('fields', []):
        v = f.get('validation') or {}
        for k in ('typeLen', 'maxLen', 'maxlen'):
            if v.get(k) not in (None, '', 0, '0'):
                try: len_stats[(d['designer'], k)][str(v.get(k))] += 1
                except Exception: pass
for dsign in ('new', 'old'):
    for k, c in val_counts[dsign].items():
        val_items.append({'designer': dsign, 'rule': k, 'activeFieldCount': c, 'samples': val_samples.get((dsign, k), []), 'lengthDistribution': dict(collections.Counter(len_stats.get((dsign, k), {})).most_common(12)), 'verificationLevel': 'cross_sample_verified' if c >= 3 else 'sample_verified'})

json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'totalFieldsScanned': dict(val_total), 'activeRuleCountsByDesigner': {k: dict(v.most_common()) for k, v in val_counts.items()}, 'note': '校验规则来自 normalized fields[].validation（由 rawConfig 归一化：required/isMust/typeLen/maxLen/maxlen/regular/regx/customcheck/isUnique/unique/maxNum/minNum）。旧版布尔为字符串 true/false，已按真值过滤。'},
    'ruleTypes': [
        {'name': 'required / isMust', 'meaning': '必填', 'designers': ['new', 'old'], 'verificationLevel': 'cross_sample_verified'},
        {'name': 'typeLen / maxLen / maxlen', 'meaning': '字段最大长度/数据长度', 'designers': ['new', 'old'], 'verificationLevel': 'cross_sample_verified'},
        {'name': 'regular / regx', 'meaning': '正则校验表达式', 'designers': ['new', 'old'], 'verificationLevel': 'sample_verified'},
        {'name': 'customcheck', 'meaning': '自定义校验（业务脚本/规则串，旧版常见）', 'designers': ['old'], 'verificationLevel': 'sample_verified'},
        {'name': 'isUnique / unique', 'meaning': '唯一性校验', 'designers': ['new', 'old'], 'verificationLevel': 'cross_sample_verified'},
        {'name': 'maxNum / minNum', 'meaning': '数值上下限', 'designers': ['new', 'old'], 'verificationLevel': 'sample_verified'},
    ],
    'items': sorted(val_items, key=lambda x: (x['designer'], -x['activeFieldCount'])),
}, open(os.path.join(OUT, 'validation-rule-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- report ----------
evc = collections.Counter(x['verificationLevel'] for x in formula_items)
lines = ['# Agent 02 报告 — 公式、联动及表单业务逻辑\n', f'生成时间：{NOW}  \n工作目录：`agents/02-form-logic/`\n',
'## 1. 关键突破：公式正文获取方式\n',
'- 新版设计器 `getFormLayout` 中公式字段只返回 `ffExpress`（或 `express`）`={name,id}` 引用；直接读布局拿不到正文。',
'- **只读接口**：`POST /api/excel/formula/detail`，请求体 `{"formulaId":"<id>"}`，响应 `resultJson.data` 含 `expressSql`（新版规范化公式）、`expressSqlOld`（旧版兼容式）、`parameters[]`（fieldId/formId/properKey/title 精确映射）、`returnType`、`dataSources[]`、`module`、`name`。',
f'- 对全部 **{len(formula_items)}** 个公式字段（去重公式 ID **{len(set(x["formulaId"] for x in formula_items))}** 个）逐一调用该只读接口：**{sum(1 for x in formula_items if x["hasBodyFromApi"])}/{len(formula_items)} 获取到正文**（原始响应 `evidence/api-calls/a02-formula/details/fd-<id>.json`，首个探测 `evidence/api-calls/a02-formula/probe1/`）。',
'- 老版设计器 `express` 中 4/6 内联 `formula` 正文（如合同流转 `DATEFORMAT({当前数据.起始日期},\'yyyy年MM月dd日\')`），其余 2 个仅含 `parameters`，同样由 `formula/detail` 补齐。',
f'- 公式字段分布：新版 {sum(1 for x in formula_items if x["designer"]=="new")}、老版 {sum(1 for x in formula_items if x["designer"]=="old")}，其中已删除表单 {sum(1 for x in formula_items if x["deleted"])}。\n',
'## 2. 函数注册表\n',
f'- 只读接口 `POST /api/excel/formula/funcList`（空 body）返回 **{len(func_items)}** 个函数，分 **{len(func_groups)}** 组：' + '、'.join(f'{g["group"]}({g["count"]})' for g in func_groups) + '。',
f'- 每条函数含 name / chineseName / description / example / result / formatString / paramDescs / paramCount / paramStatuses / returnType / type / validForm（见 `formula-function-registry.json`，验证等级 api_verified）。',
f'- 50 个已采集公式正文中共出现 {len(func_usage)} 个函数名，Top：' + '、'.join(f'{k}×{v}' for k, v in func_usage.most_common(12)) + (f'；未在注册表中的函数：{unknown_funcs}' if unknown_funcs else '；全部命中注册表。') + '\n',
'## 3. 字段引用语法与映射\n',
'- 正文规范化为 `{表单名.字段标题}` 引用（新版 `expressSql` 与旧版 `expressSqlOld` 各一份，后者使用「当前数据」或流程表单标题）；同时 `parameters[]` 给出每个引用对应的 `fieldId`/`formId`/`properKey`。',
f'- 共解析参数引用 **{len(mapping_rows)}** 条：在 normalized 目标表单中找到字段 **{sum(1 for r in mapping_rows if r["paramTargetFieldExistsInNormalized"])}** 条；目标字段未在目录/已删除 **{sum(1 for r in mapping_rows if r["paramTargetFieldExistsInNormalized"] is False)}** 条；参数无 formId **{sum(1 for r in mapping_rows if r["paramTargetFieldExistsInNormalized"] is None)}** 条（多为「当前数据」）。逐条见 `formula-field-mapping.json`。',
'- 跨表引用：公式参数 `formId` 可指向其它表单（含 biaoge/workflow 跨模块），公式正文以 `{目标表单名.字段标题}` 形式引用，支持子表/跨表数据引用；字段级公式依赖共 8 条已记入既有 `form-dependency-graph.json`（field_formula_dependency）。\n',
'## 4. 表单业务逻辑（条件/联动/校验/按钮/事件）\n',
f'- **字段条件与联动**：老版存在字段级条件规则 `conditions.condition = {{ruleValue, operate, fields[{{fieldId, operate, values/select}}]}}`；两版均有大量关联筛选条件 `filterParams/filterQueryParams`（按变量/常量过滤关联目标数据）。统计：' + '、'.join(f'{k}={v}' for k, v in cond_by.items()) + f'；明细见 `field-linkage-registry.json`（{len(cond_items)} 条规则样本）。',
'- **新版字段显隐/必填联动**：117 个新版表单的 `getFormLayout` 组件 config 中未发现非空 `condition`/`displayFormula`/`displayFormulaHiddenEmpty` 配置（仅见关联筛选与 conditionOperate）；新版是否存在独立条件配置接口标 `not_verified`，不臆造。',
'- **数据校验**：见 `validation-rule-registry.json`；启用字段中校验键活跃计数（新版/旧版）包括 typeLen、maxLen/maxlen、required/isMust、regular、isUnique/unique、customcheck、maxNum/minNum；老版布尔为字符串。',
f'- **自定义按钮**：normalized `buttons` 全量为 0；新版布局中组件 `config.comButton` 键存在 {combutton_key_present} 处但全部为空数组（非空 {combutton_nonempty} 处，见 `form-event-registry.json`）；normalized `buttons` 为 0；老版 `jsCode` 非空表单 0 个。',
f'- **表单事件**：新版布局组件 `config.eventGroup` 共 {len(event_group_items)} 处（{len(set(x["formId"] for x in event_group_items))} 个表单），均为组件级事件（如子表行 CLICKDATA → NewPage 打开流程详情）；未见表单级事件/业务规则对象。前端静态证据：`evidence/frontend/newdesigner/form_button_config.js`、`form_config.js`、`form_builder.js`、`lib_formbuilder.js`（static_verified 仅限 UI 存在）。',
'- **表单级数据联动/业务规则接口**：未发现可验证的独立只读接口；现有 raw 响应与前端抓包中无此类列表响应 → `not_verified / needs_dependency`。\n',
'## 5. 验证等级分布（公式注册表）\n', ', '.join(f'`{k}`={v}' for k, v in evc.items()) + '\n',
'## 6. 已知限制与待验证清单\n',
'- 新版字段级显隐/动态必填/动态只读规则是否通过其他接口（非 getFormLayout）保存，未验证；建议后续在测试租户做只读抓包或平台实验。',
'- `customcheck` 自定义校验串语义未逐个解析（需前端校验引擎或实验验证）。',
'- 公式函数注册表为平台当前租户返回的函数全集（api_verified），各函数运行时行为未做真实计算验证（needs_experiment）。',
'- 公式正文接口只在已登录会话下验证为只读 POST（不改数据）；`permission` 字段存在但未用于判断。\n',
'## 7. 交付文件\n- `formula-registry.json`（50 公式，含 API 正文与参数）\n- `formula-function-registry.json`（200 函数 + 使用频次）\n- `formula-field-mapping.json`（参数引用与完整性检查）\n- `form-event-registry.json`（eventGroup/comButton/无表单级事件结论）\n- `field-linkage-registry.json`（条件与关联筛选规则）\n- `validation-rule-registry.json`（校验规则统计）\n- `report.md`\n']
open(os.path.join(OUT, 'report.md'), 'w', encoding='utf-8').write('\n'.join(lines))
json.dump({'agent': '02-form-logic', 'status': 'DONE_BY_LEAD', 'outputs': ['formula-registry.json', 'formula-function-registry.json', 'formula-field-mapping.json', 'form-event-registry.json', 'field-linkage-registry.json', 'validation-rule-registry.json', 'report.md'], 'stats': {'formulaFields': len(formula_items), 'formulaBodiesFromApi': sum(1 for x in formula_items if x['hasBodyFromApi']), 'functions': len(func_items), 'usedFunctions': len(func_usage), 'conditionItems': len(cond_items), 'eventGroupConfigs': len(event_group_items), 'comButtonConfigs': len(combutton_items)}}, open(os.path.join(OUT, '_status.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('agent02 done', len(formula_items), len(func_items), len(cond_items), len(event_group_items), len(combutton_items), len(mapping_rows))
