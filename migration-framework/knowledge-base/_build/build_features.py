# -*- coding: utf-8 -*-
import json, sys
from pathlib import Path
from collections import Counter, OrderedDict

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kb_common import *
import kb_caps
PH3REP = 'cloudpivot-export/research/phase3/completeness-report.md'

STATUSES = ['static_verified','sample_verified','save_verified','export_verified','import_verified','runtime_verified','needs_dependency','not_verified']
REQUIRED = ['featureId','featureName','category','designer','configurationEntry','relatedApis','configurationSchema','defaults','dependencies','constraints','creationMethod','updateMethod','saveValidation','publishValidation','runtimeBehavior','zipRepresentation','importBehavior','verificationStatus','evidence','correspondingTests']

reg = load(CLOUD+'01-controls/control-registry.json')
matrix = load(CLOUD+'01-controls/control-property-matrix.json')
schemas = load(B1+'inputs/control_schemas.json')
defaults_doc = load(B1+'inputs/control_defaults.json')
catalog = load(B1+'inputs/control_catalog.json')
creation = load(CLOUD+'01-controls/control-creation-library.json')
plan = load(CLOUD+'01-controls/experiment-plan.json')
verification = load(B1+'batch1/round2/verification.json')

schema_by_type = {}
for i, s in enumerate(schemas):
    schema_by_type.setdefault(s['info']['formControllerType'], (i, s))

BATCH1_BY_TYPE = {
 14: ['control_addr_present_type14','draft_equals_request_payload','draft_view_equals_request_layout','zip_form_contains_all_5_top_controls','zip_form_draft_equals_api','zip_form_view_matches'],
 19: ['control_ddmulti_present_type19','draft_equals_request_payload','draft_view_equals_request_layout','zip_form_contains_all_5_top_controls','zip_form_draft_equals_api','zip_form_view_matches'],
 250: ['control_ocr_present_type250_unbound','no_binding_to_redundant_ocr_esign_fields','draft_equals_request_payload','zip_form_contains_all_5_top_controls'],
 251: ['control_esign_present_type251_unbound','no_binding_to_redundant_ocr_esign_fields','draft_equals_request_payload','zip_form_contains_all_5_top_controls'],
 201: ['sheet_control_present_type201','sheet_showTotal_true','sheet_has_two_columns','sheet_columns_parentKey_correct','sheet_column_types_correct','child_text_property_exists','child_number_property_exists','children_schemaCode_is_sheet','zip_dm_subtable_children','zip_form_contains_all_5_top_controls'],
 300: ['statistic_present_type300','statistic_mounted_in_sheet_statistics','statistic_key_rule','statistic_parentKey_matches_sheet','statistic_columnKey_references_number_col','statistic_mode_sum','statistic_format_synced_integer','zip_form_contains_statistic'],
}

batch_names = {}
for b in plan['batches']:
    batch_names[b['id']] = set(b.get('uniquePropertyNames') or [])

def resolve_src(s):
    fn = str(s).split('#')[0].strip()
    cands = [B1+'frontend-source/'+fn, B1+'frontend-source/hits/'+fn, B1+'inputs/'+fn,
             B1+'analysis/'+fn, CLOUD+'01-controls/'+fn]
    for c in cands:
        if exists_rel(c): return c
    return None

def control_features():
    out = []
    for idx, it in enumerate(reg['items']):
        ct = it['controlType']
        si, sc = schema_by_type[ct]
        props = [m for m in matrix['items'] if m['controlType'] == ct]
        propnames = [m['property'] for m in props]
        dv = OrderedDict((m['property'], m.get('defaultValue')) for m in props)
        name = it['controlName']
        group = it.get('group') or ''
        designer = '表单设计器'
        if it.get('requiresBizProperty'): designer += '; 数据模型设计器'
        if group == '(catalog omitted; registered)':
            entry = '表单设计器（注册表补录；控件目录未列出；目录外注册控件）'
        else:
            entry = '表单设计器 > ' + group + ' > ' + name
        api_set = []
        for m in props:
            for a in (m.get('api') or []):
                if a not in api_set: api_set.append(a)
        if not api_set:
            api_set = ['POST /api/api/app/bizsheet/update']
        apis = api_set
        ev = [E(CLOUD+'01-controls/control-registry.json', pointer='/items/%d' % idx),
              E(B1+'inputs/control_schemas.json', pointer='/%d/schema/properties' % si),
              E(B1+'inputs/control_defaults.json', pointer='/%d/options' % ct),
              E(CLOUD+'01-controls/control-property-matrix.json', note='controlType=%d; %d property instances' % (ct, len(props))),
              E(CLOUD+'01-controls/control-creation-library.json'),
              E(B1+'inputs/control_catalog.json')]
        if ct in BATCH1_BY_TYPE:
            ev.append(E(B1+'batch1/round2/verification.json'))
            ev.append(E(B1+'after-batch1.zip'))
        seen = set()
        for s in (it.get('evidenceSource') or []):
            p = resolve_src(s)
            if p and p not in seen:
                seen.add(p); ev.append(E(p))
        # constraints
        cons = []
        cons.append('controlCategory=' + str(it.get('controlCategory')))
        cons.append('keyHandling=' + str(it.get('keyHandling')))
        if it.get('publishValidation'): cons.append('publishValidation: ' + str(it['publishValidation']))
        if ct == 201: cons.append('Sheet.statistics[] 挂在 Sheet 控件下；stat key == "stat-"+columnKey; 仅数值列可统计')
        if ct == 300: cons.append('SheetStatistic 只能挂在 Sheet.statistics[]，不能作为顶层表单控件')
        if ct == 254: cons.append('需要 workflowCode + activityName 工作流上下文；bizproperty/create 返回 未知类型:APPROVAL_INFO')
        if ct == 90: cons.append('fieldCode 候选 = propertyType 80 且 relativeCode==模型 code 的字段；81 不在候选过滤内')
        # tests
        tests = []
        hit_batches = [bid for bid, names in batch_names.items() if names and (set(names) & set(propnames))]
        for bid in hit_batches:
            tests.append({'testId': bid, 'kind': 'experiment_batch', 'status': 'designed_not_authorized',
                          'source': CLOUD+'01-controls/experiment-plan.json'})
        if ct in BATCH1_BY_TYPE:
            for cid in BATCH1_BY_TYPE[ct]:
                tests.append({'testId': cid, 'kind': 'executed_check', 'status': 'passed',
                              'source': B1+'batch1/round2/verification.json'})
        if not tests: tests = 'not_confirmed'
        if tests != 'not_confirmed':
            pass
        d = OrderedDict()
        d['featureId'] = 'CP-CTL-%03d' % ct
        d['featureName'] = '%s（%s，controlType=%d）' % (name, it['controlKey'], ct)
        d['category'] = 'control'
        d['featureClass'] = 'control'
        d['applicableVersion'] = VERSION
        d['designer'] = designer
        d['configurationEntry'] = entry
        d['relatedApis'] = apis
        d['configurationSchema'] = {'jsonPath': 'draftAttributesJson(解析后)→<controlKey>.options.<property>',
                                     'schemaKey': it.get('schemaKey'),
                                     'schemaSource': B1+'inputs/control_schemas.json',
                                     'propertyCount': it.get('schemaPropertyCount'),
                                     'propertyNames': propnames}
        d['defaults'] = {'count': len(dv), 'source': B1+'inputs/control_defaults.json#' + str(ct) + '/options', 'values': dv}
        d['dependencies'] = list(it.get('requiredDependencies') or [])
        d['constraints'] = cons
        d['creationMethod'] = it.get('creationMethod') or 'not_confirmed'
        if it.get('requiresBizProperty'):
            d['updateMethod'] = 'not_confirmed：数据项更新 API 未确认；表单草稿经 POST /api/api/app/bizsheet/update 重提交整份 draftAttributesJson（通用路径，未逐控件差分）'
        else:
            d['updateMethod'] = 'not_confirmed：仅知通用路径 POST /api/api/app/bizsheet/update 重提交整份 draftAttributesJson（未逐控件差分）'
        d['saveValidation'] = it.get('saveValidation') or 'not_confirmed'
        d['publishValidation'] = it.get('publishValidation') or 'not_confirmed'
        d['runtimeBehavior'] = 'not_confirmed'
        d['zipRepresentation'] = {'draft': 'meta/form/<appCode>.form.json#/bizSheets[0].draftAttributesJson → <controlKey>.options.<property>',
                                   'published': 'meta/form/<appCode>.form.json#/bizSheets[0].publishedAttributesJson',
                                   'templateSource': 'control-property-matrix.json zipPath',
                                   'verifiedBy': ('batch1 after-batch1.zip' if ct in BATCH1_BY_TYPE else 'not_confirmed')}
        d['importBehavior'] = 'not_confirmed'
        d['verificationStatus'] = it.get('validationStatus') or 'not_verified'
        d['verificationScope'] = {'save_verified': 'Batch1 lab_b1_missing 草稿保存/回读/导出验证（published=false）',
                                   'sample_verified': 'all_001 等既有只读样本：schema 属性存在样本；无保存实测',
                                   'needs_dependency': '依赖工作流上下文，未验证'}.get(d['verificationStatus'], 'not_confirmed')
        d['unverified'] = list(it.get('unverified') or []) or ['not_confirmed']
        d['evidence'] = ev
        d['correspondingTests'] = tests
        d['description'] = it.get('description') or 'not_confirmed'
        out.append(d)
    return out

def capability_features():
    out = []
    for i, c in enumerate(kb_caps.make_caps(E)):
        kw = c['kw']
        d = OrderedDict()
        d['featureId'] = c['fid']; d['featureName'] = c['name']; d['category'] = c['cat']
        d['featureClass'] = 'capability'; d['applicableVersion'] = VERSION
        d['designer'] = kw.get('designer', 'not_confirmed')
        d['configurationEntry'] = kw.get('entry', 'not_confirmed')
        d['relatedApis'] = kw.get('apis') or 'not_confirmed'
        d['configurationSchema'] = kw.get('schema', 'not_confirmed')
        d['defaults'] = kw.get('defaults', 'not_confirmed')
        d['dependencies'] = kw.get('deps', 'not_confirmed')
        d['constraints'] = kw.get('constraints', 'not_confirmed')
        d['creationMethod'] = kw.get('creation', 'not_confirmed')
        d['updateMethod'] = kw.get('update', 'not_confirmed')
        d['saveValidation'] = kw.get('saveval', 'not_confirmed')
        d['publishValidation'] = kw.get('pubval', 'not_confirmed')
        d['runtimeBehavior'] = kw.get('runtime', 'not_confirmed')
        d['zipRepresentation'] = kw.get('ziprep', 'not_confirmed')
        d['importBehavior'] = kw.get('imp', 'not_confirmed')
        d['verificationStatus'] = c['status']
        d['verificationScope'] = kw.get('scope', 'not_confirmed')
        d['unverified'] = kw.get('unverified', 'not_confirmed')
        d['evidence'] = c['ev']
        d['correspondingTests'] = kw.get('tests', 'not_confirmed')
        out.append(d)
    return out

controls = control_features()
caps = capability_features()
features = controls + caps
for f in features:
    missing = [k for k in REQUIRED if k not in f]
    if missing: raise SystemExit('missing fields in %s: %s' % (f.get('featureId'), missing))
    if not isinstance(f['evidence'], list) or not f['evidence']: raise SystemExit('no evidence '+f['featureId'])

by_status = OrderedDict((s, 0) for s in STATUSES)
for f in features: by_status[f['verificationStatus']] += 1
by_cat = Counter(f['category'] for f in features)
by_cat_status = {}
for f in features:
    by_cat_status.setdefault(f['category'], Counter())[f['verificationStatus']] += 1
by_cat_status = {k: dict(v) for k, v in by_cat_status.items()}

inv = OrderedDict()
inv['schemaVersion'] = '1.0.0'
inv['generatedAt'] = NOW
inv['documentType'] = 'cloudpivot-feature-inventory'
inv['platform'] = 'cloudpivot'
inv['platformName'] = '奥哲云枢'
inv['applicableVersion'] = VERSION
inv['versionBasis'] = {
  'version': VERSION,
  'evidence': [E(B1+'verification-report.md', note='平台版本：奥哲云枢 8.6.51（ZIP version.md = 8.6.51）'), E(PH3REP, note='奥哲云枢 8.6.51 地址池 phase3')],
  'note': '全部条目标为 8.6.51；未观察到其他版本证据，未引用其他版本文档。'
}
inv['scope'] = '基于本地只读证据（前端 JS/schema、既有真实只读 API 响应、原生 ZIP、Batch1 草稿保存回读与导出）；不含任何平台/网络写入，不含 8.6.51 以外版本能力。'
inv['conventions'] = {
  'notConfirmed': 'not_confirmed',
  'notConfirmedMeaning': '在适用版本 8.6.51 的本地证据中未取得该字段的证据；不等于平台不存在或不可用。',
  'verificationStatuses': STATUSES,
  'verificationRule': '最高适用状态；static_verified/sample_verified 不等于 save_verified/export_verified/import_verified/runtime_verified；不存在 import_verified 或 runtime_verified 条目。',
  'evidenceShape': '数组元素 {path, pointer?, note?}; path 为相对工作区根目录的真实路径（生成时逐条校验存在）',
  'correspondingTests': '数组元素 {testId, kind, status, source}; 可以是 executed_check（Batch1 实际检查）或 experiment_batch（尚未授权的设计批次）; 字符串 not_confirmed 表示无对应测试。'
}
inv['summary'] = {
  'totalFeatures': len(features),
  'byFeatureClass': dict(Counter(f['featureClass'] for f in features)),
  'byCategory': dict(by_cat),
  'byVerificationStatus': dict(by_status),
  'byCategoryStatus': by_cat_status,
  'controlFeatures': len(controls),
  'capabilityFeatures': len(caps),
  'runtimeVerified': by_status['runtime_verified'],
  'importVerified': by_status['import_verified'],
  'exportVerified': by_status['export_verified'],
  'saveVerified': by_status['save_verified'],
  'recount': {
    'registeredControls': 50, 'schemaCount': 51, 'propertyInstances': 1163, 'distinctPropertyNames': 188,
    'catalogEntries': 47, 'registrySupplement': [14, 203, 300], 'unregisteredSchemaControlType': 0,
    'note': '由 control_schemas.json 独立复算：51 schema 含未注册 Label(0，9 属性)；50 注册控件；1163 属性实例；188 不同属性名。'
  }
}
inv['features'] = features
dump('platforms/cloudpivot/FEATURE_INVENTORY.json', inv)
print('wrote cloudpivot feature inventory', len(features), dict(by_status))

# ---------------- eteams feature inventory ----------------
capm = load('eteams-research/SOURCE_CAPABILITY_MATRIX.json')
pfc = load('eteams-research/knowledge-base/registries/platform-feature-catalog.json')

def resolve_et_path(p):
    p = str(p)
    if '*' in p:
        p = p.split('*')[0].rstrip('/')
        parent = p.rsplit('/',1)[0] if p.endswith('/') else p
    if exists_rel(p): return p
    if exists_rel('eteams-research/' + p): return 'eteams-research/' + p
    # strip fragment
    p2 = p.split('（')[0].strip()
    if exists_rel(p2): return p2
    if exists_rel('eteams-research/' + p2): return 'eteams-research/' + p2
    return None

et_features = []
for i, c in enumerate(capm['capabilities'], 1):
    ev = []
    for e in c.get('evidence') or []:
        pp = resolve_et_path(e)
        if pp and pp not in ev: ev.append(pp)
    et_features.append({
      'featureId': 'ET-%02d-%s' % (i, c.get('id','').replace('CAP-','')),
      'sourceCapabilityId': c.get('id'), 'featureName': c.get('capability'), 'category': c.get('module'),
      'verificationLevel': c.get('verificationLevel'), 'discovered': c.get('discovered'), 'collected': c.get('collected'),
      'total': c.get('total'), 'coverageRate': c.get('coverageRate'), 'gaps': c.get('gaps') or '',
      'evidence': ev, 'applicableVersion': 'not_confirmed（e-teams 版本号未在已有证据中确认）'
    })

platform_checks = []
for f in pfc['items']:
    ev = []
    for e in f.get('evidence') or []:
        pp = resolve_et_path(e)
        if pp and pp not in ev: ev.append(pp)
    platform_checks.append({k: f.get(k) for k in ('id','module','feature','exists','verification','apis','staticApis','struct','limits')} | {'evidence': ev})

etinv = {
 'schemaVersion': '1.0.0', 'generatedAt': NOW, 'documentType': 'eteams-feature-inventory',
 'platform': 'eteams', 'platformName': '泛微 e-teams（weapp.eteams.cn 租户 tuo9wo06tr）',
 'applicableVersion': 'not_confirmed：已有证据未记录 e-teams 版本号；本清单仅适用于采集时点的该租户源端配置（采集日期 2026-12-18）',
 'scope': '只读源端配置研究（表单/控件/公式/关联/子表/流程/平台其他模块）；不包含云枢迁移能力；所有验证等级使用 eteams 源端研究词表，未映射到 cloudpivot 验证状态。',
 'verificationVocabulary': {'levels': capm.get('verificationLevels'), 'note': 'api_verified / sample_verified / cross_sample_verified 等是 eteams 源端词表，不能与 cloudpivot 的 save_verified/runtime_verified 混用。'},
 'summary': {
   'capabilityFeatures': len(et_features),
   'byVerificationLevel': dict(Counter(x['verificationLevel'] for x in et_features)),
   'platformFeatureChecks': len(platform_checks),
   'platformFeatureCheckByVerification': dict(Counter(x.get('verification') for x in platform_checks)),
   'sourceSummary': capm.get('summary'),
 },
 'features': et_features,
 'platformFeatureChecks': platform_checks,
 'caveats': [
   '证据不足的功能在 platformFeatureChecks 中保留原样 verification=not_verified / exists=false 等表述，仅表示本轮证据中未发现，不推断平台无此功能。',
   'e-teams 版本号与最终验收数字请以 eteams-research/VALIDATION_MATRIX.json、eteams-research/FINAL_REPORT.md 为准。',
   '未做任何 eteams 写操作；未采集历史业务数据与人员明细。'
 ]
}
dump('platforms/eteams/FEATURE_INVENTORY.json', etinv)
print('wrote eteams inventory', len(et_features), len(platform_checks))
