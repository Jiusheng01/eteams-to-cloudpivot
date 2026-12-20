#!/usr/bin/env python3
"""
analyze_control_registry.py
Reusable static analyzer for CloudPivot 8.6.51 frontend control registration.

Inputs (defaults relative to this script's parent dir = cloudpivot-export):
  tools/probe/main.af392519.js            main admin bundle (FormControlType/DataItemType/widget registry/lists)
  tools/probe/hits/26569.226b218c.js      form designer chunk (isPlugin, publicCheck, save flow)
  tools/probe/hits/20156.091644cf.js      designer widget chunk (SheetStatistic mounting, buildControlOf)
  batch1/inputs/control_catalog.json
  batch1/inputs/control_schemas.json
  batch1/inputs/control_defaults.json
  batch1/existing-samples-inventory.json
  batch1/batch1/diagnosis/readback-raw.json (optional, for existing-properties-audit)

Outputs (default --out batch1/batch1/diagnosis):
  control-creation-matrix.json/.md, non-data-controls.json, plugin-controls.json,
  control-validation-rules.json, control-dependencies.json, existing-properties-audit.json,
  sheet-statistic-analysis.md

No network calls, no writes to platform. Read-only static analysis only.
"""
import argparse, json, re, sys, datetime
from pathlib import Path
from collections import OrderedDict

ROOT = Path(__file__).resolve().parent.parent

def read(p):
    return Path(p).read_text(encoding='utf-8', errors='ignore')

def now_iso():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec='seconds')

def parse_enums(main):
    # FormControlType enum (first enum block in module containing e[e.Rate=20])
    i = main.find('e[e.Rate=20]="Rate"')
    if i < 0:
        raise RuntimeError('FormControlType enum not found')
    j = main.find('}(o||(o={}))', i)
    seg = main[i:j]
    form = {int(v): n for n, v in re.findall(r'e\[e\.(\w+)=(\d+)\]="\1"', seg)}
    # DataItemType enum
    k = main.find('e[e.ShortText=0]="ShortText"')
    if k < 0:
        raise RuntimeError('DataItemType enum not found')
    end = main.find('}(i||(i={}))', k)
    seg2 = main[k:end]
    data = {n: int(v) for n, v in re.findall(r'e\[e\.(\w+)=(\d+)\]="\1"', seg2)}
    return form, data

def parse_registry(main, form_by_name):
    pairs = re.findall(
        r'o\.jM\.(\w+),\{title:"([^"]*)"(?:,placeholder:"([^"]*)")?(?:,describe:"([^"]*)")?',
        main
    )
    reg = OrderedDict()
    for key, title, ph, desc in pairs:
        rec = reg.setdefault(key, {'key': key, 'titles': [], 'descriptions': [], 'placeholders': []})
        rec['titles'].append(title)
        if desc: rec['descriptions'].append(desc)
        if ph: rec['placeholders'].append(ph)
    out = OrderedDict()
    for key, rec in reg.items():
        if key not in form_by_name:
            continue
        ctype = form_by_name[key]
        def pick_zh(vals):
            for v in vals:
                if re.search(r'[\u4e00-\u9fff]', v or ''):
                    return v
            return vals[0] if vals else ''
        out[ctype] = {
            'key': key,
            'controlType': ctype,
            'controlName': pick_zh(rec['titles']),
            'englishTitle': rec['titles'][0] if rec['titles'] else '',
            'description': pick_zh(rec['descriptions']),
            'placeholder': pick_zh(rec['placeholders']),
        }
    return out

def parse_export_array(main, export_name):
    m = re.search(re.escape(export_name) + r':\(\)=>(\w+)', main)
    if not m:
        return []
    var = m.group(1)
    # assignment e.g. ae=[te.jM.Group,...].concat((0,ee.Z)([])),ie=[...
    for am in re.finditer(r'(?<![A-Za-z0-9_$])' + re.escape(var) + r'=\[([^\]]*)\]', main):
        inner = am.group(1)
        if 'jM.' in inner:
            return re.findall(r'jM\.(\w+)', inner)
    return []

def parse_map_to_dataitem(main):
    i = main.find('key:"mapToDataItemType"')
    j = main.find('key:"getControlLabel"', i)
    seg = main[i:j] if i >= 0 and j > i else ''
    result = {}
    # blocks like: case n.FormControlType.X:case n.FormControlType.Y:t=n.DataItemType.Z;
    for cases, target in re.findall(r'((?:case n\.FormControlType\.\w+:\s*)+)t=n\.DataItemType\.(\w+)', seg):
        for name in re.findall(r'FormControlType\.(\w+)', cases):
            result[name] = target
    return result, seg

def parse_is_plugin(chunk):
    m = re.search(r'isPlugin",value:function\(e\)\{return\[([^\]]+)\]\.includes\(e\)', chunk)
    if not m:
        m = re.search(r'isPlugin[^{]*\{return\[([^\]]+)\]\.includes\(e\)', chunk)
    if not m:
        return []
    return re.findall(r'jM\.(\w+)', m.group(1))

def parse_public_check(chunk):
    p = chunk.find('key:"publicCheck"')
    q = chunk.find('key:"hasGroupTitleInContainer"', p)
    seg = chunk[p:q] if p >= 0 and q > p else ''
    cases = set(re.findall(r'case F\.jM\.(\w+):', seg))
    return seg, cases

def extract_i18n(main, key):
    # pick first Chinese occurrence (simplified block precedes traditional in bundle)
    for m in re.finditer(re.escape(key) + r':"((?:[^"\\]|\\.)*)"', main):
        s = m.group(1)
        if re.search(r'[\u4e00-\u9fff]', s):
            return s.replace('\\"', '"')
    return ''

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=str(ROOT))
    ap.add_argument('--out', default=None)
    ap.add_argument('--readback', default=None)
    args = ap.parse_args()
    root = Path(args.root)
    probe = root / 'tools' / 'probe'
    outdir = Path(args.out) if args.out else root / 'batch1' / 'batch1' / 'diagnosis'
    outdir.mkdir(parents=True, exist_ok=True)

    main_js = read(probe / 'main.af392519.js')
    chunk_26569 = read(probe / 'hits' / '26569.226b218c.js')
    chunk_20156 = read(probe / 'hits' / '20156.091644cf.js')

    catalog_raw = json.loads(read(root / 'batch1' / 'inputs' / 'control_catalog.json'))
    schemas_raw = json.loads(read(root / 'batch1' / 'inputs' / 'control_schemas.json'))
    defaults_raw = json.loads(read(root / 'batch1' / 'inputs' / 'control_defaults.json'))
    inventory = json.loads(read(root / 'batch1' / 'existing-samples-inventory.json'))
    audit_old = json.loads(read(root / 'batch1' / 'control-schema-audit.json')) if (root / 'batch1' / 'control-schema-audit.json').exists() else {}

    form_by_name, dataitem_enum = parse_enums(main_js)
    form_by_val = form_by_name
    form_name_to_type = {v: k for k, v in form_by_name.items()}
    registry = parse_registry(main_js, form_name_to_type)

    # lists
    list_names = ['DataItemOfFormControlList', 'IsLayoutFormControlList', 'NoFirstCharLowerCaseList',
                  'NoKeyAttributeFormControlList', 'NoLabelFormControlList', 'NotDataItemOfFormControlList']
    lists = {}
    for n in list_names:
        arr = parse_export_array(main_js, n)
        lists[n] = [form_name_to_type[x] for x in arr if x in form_name_to_type]
    list_sets = {n: set(v) for n, v in lists.items()}

    is_plugin_names = parse_is_plugin(chunk_26569)
    is_plugin_types = {form_name_to_type[x] for x in is_plugin_names if x in form_name_to_type}

    public_check_seg, public_check_cases = parse_public_check(chunk_26569)
    mapped, map_seg = parse_map_to_dataitem(main_js)

    # catalog/schema maps
    cat_map = {}
    for g in catalog_raw:
        for c in g['controls']:
            cat_map[c['type']] = {**c, 'group': g['name']}
    schema_map = {s['info']['formControllerType']: s for s in schemas_raw}
    defaults_map = {int(k): v for k, v in defaults_raw.items()}

    # existing sample coverage
    all001 = next((a for a in inventory['apps'] if a['code'] == 'all_001'), {})
    all001_types = set(all001.get('uniqueTypes') or [])
    union_types = set(inventory.get('totalUniqueTypes') or [])

    # validation error messages
    msg_keys = ['ocrError1','ocrError2','ocrError3','ocrError4','ocrError5','ocrError6',
                'aiError1','aiError2','aiFillError1','aiFillError2','aiFillError3','aiFillError4',
                'approvalInfoError1','containerTableGroupTitleNotAllowed']
    messages = {k: extract_i18n(main_js, k) for k in msg_keys}

    # structured validation rules (derived from publicCheck source; cases presence verified against parsed cases)
    validation_rules = {
        'Button': {'requiredOptions': ['buttonActive'], 'rule': 'options.buttonActive must be truthy', 'errorBucket': 'ButtonError'},
        'Formula': {'requiredOptions': ['formulaConfig'], 'rule': 'options.formulaConfig must be truthy', 'errorBucket': 'FormulaError'},
        'RelevanceData': {'requiredOptions': ['relevanceField', 'referenceField'], 'rule': 'both options.relevanceField and options.referenceField required', 'errorBucket': 'referenceError'},
        'Ocr': {'requiredOptions': ['identificationType', 'fillingRules'], 'rule': 'both options.identificationType and options.fillingRules non-empty', 'errorBucket': 'OcrErrors', 'messageKeys': ['ocrError1', 'ocrError2'],
                'structuredRules': [{'field': 'identificationType', 'messageKey': 'ocrError1'}, {'field': 'fillingRules', 'messageKey': 'ocrError2'}]},
        'AI': {'requiredOptions': ['aiConfig', 'aiTriggerType'], 'rule': 'options.aiConfig and options.aiTriggerType non-empty', 'errorBucket': 'AiErrors', 'messageKeys': ['aiError1', 'aiError2']},
        'ElectronicSign': {
            'requiredOptions': ['signMethod'],
            'rule': 'signMethod required; signByTemplate => signTemplate + signPerson(non-empty list) + signContent(non-empty) + syncSignResult(non-empty); signByAttachment => signAttachment + signPerson(non-empty) + syncSignResult(non-empty)',
            'errorBucket': 'OcrErrors',
            'conditionalRules': [
                {'when': 'signMethod == signByTemplate', 'requires': ['signTemplate', 'signPerson', 'signContent', 'syncSignResult']},
                {'when': 'signMethod == signByAttachment', 'requires': ['signAttachment', 'signPerson', 'syncSignResult']}
            ],
            'literalErrorsObserved': ['签署方式不能为空', '签署模板不能为空', '签署人不能为空', '签署内容不能为空', '同步签署结果不能为空', '签署附件不能为空']
        },
        'Text': {'requiredOptions': ['maxLength'], 'rule': 'options.maxLength must be non-empty', 'errorBucket': 'MaxLengthError', 'alsoAppliesTo': ['Phone', 'Textarea']},
        'SequenceNo': {'requiredOptions': ['seqNoSetting'], 'rule': 'options.seqNoSetting required', 'errorBucket': 'sequenceNoError'},
        'RelevanceForm': {'requiredOptions': ['schemaCode', 'queryCode'], 'rule': 'options.schemaCode and options.queryCode required; if selectMode includes popup and mainTableCode set then showField auto-filled', 'errorBucket': 'RelevanceFormsError/DispalyModeListError', 'alsoAppliesTo': ['RelevanceFormEx']},
        'ReverseRelevance': {'requiredOptions': ['schemaCode'], 'rule': 'options.schemaCode required; if displayMode==List then listCode required', 'errorBucket': 'RelevanceFormsError/DispalyModeListError'},
        'Sheet': {'requiredOptions': [], 'rule': 'publicCheck(columns) recursively; column RelevanceForm/Ex requires schemaCode; column Text/Textarea/Phone requires maxLength', 'errorBucket': 'RelevanceFormsError/MaxLengthError'},
        'Tabs': {'requiredOptions': [], 'rule': 'publicCheck(panel.controls) for each panel', 'errorBucket': 'recursive'},
        'FormContainer': {'requiredOptions': [], 'rule': 'if containerType==table and contains Group title => TableContainerGroupTitleErrors; publicCheck(controls) recursive', 'errorBucket': 'TableContainerGroupTitleErrors'},
        'AIFill': {'requiredOptions': ['sourceDataItem', 'fillDataItems'], 'rule': 'options.sourceDataItem and options.fillDataItems non-empty', 'errorBucket': 'AIFillErrors', 'messageKeys': ['aiFillError3', 'aiFillError4']},
        'ApprovalInfo': {'requiredOptions': ['activityName'], 'rule': 'options.activityName must be non-empty', 'errorBucket': 'ApprovalInfoErrors', 'messageKeys': ['approvalInfoError1']},
    }
    validation_lookup = dict(validation_rules)
    for _k, _v in validation_rules.items():
        for _alias in _v.get('alsoAppliesTo', []):
            validation_lookup.setdefault(_alias, _v)
    # attach evidence case presence
    for k, v in validation_rules.items():
        v['caseFoundInPublicCheck'] = k in public_check_cases or any(a in public_check_cases for a in v.get('alsoAppliesTo', []))
        for mk in v.get('messageKeys', []):
            v.setdefault('messages', {})[mk] = messages.get(mk, '')

    # dependency specs by control key
    dep_spec = {
        'Ocr': [('external_service', 'platform OCR service / authorization', True), ('options', 'identificationType', True), ('options', 'fillingRules (target fields)', True)],
        'ElectronicSign': [('external_service', 'platform electronic signature service / template / signer authorization', True), ('options', 'signMethod', True), ('options', 'signTemplate or signAttachment', True), ('options', 'signPerson', True), ('options', 'signContent', True), ('options', 'syncSignResult', True)],
        'ApprovalInfo': [('context', 'workflowCode (bound workflow)', True), ('context', 'activityName (selected node code)', True), ('context', 'approval instances/logs', True)],
        'SheetStatistic': [('parent_control', 'Sheet(201) control', True), ('column_reference', 'Number(4) column via columnKey', True), ('option', 'Sheet.options.showTotal=true for visible totals', True)],
        'Sheet': [('child_properties', 'subSchema children (columns) created with Sheet data item', True)],
        'AI': [('external_service', 'AI model/service', True), ('options', 'aiConfig', True), ('options', 'aiTriggerType', True)],
        'AIFill': [('external_service', 'AI model/service', True), ('options', 'sourceDataItem', True), ('options', 'fillDataItems', True)],
        'Formula': [('references', 'formulaConfig referenced data items', True)],
        'RelevanceForm': [('target_model', 'schemaCode / queryCode / displayField', True)],
        'RelevanceFormEx': [('target_model', 'schemaCode / queryCode / displayField', True)],
        'RelevanceData': [('field_reference', 'relevanceField / referenceField', True)],
        'ReverseRelevance': [('target_model', 'schemaCode (and listCode when displayMode=list)', True)],
        'SequenceNo': [('options', 'seqNoSetting', True)],
        'Button': [('options', 'buttonActive', True)],
    }

    controls = []
    for ctype in sorted(registry.keys()):
        reg = registry[ctype]
        key = reg['key']
        cat = cat_map.get(ctype)
        sch = schema_map.get(ctype)
        prop_defaults = defaults_map.get(ctype, {})
        # declared propertyType: catalog dataItemType, else schema info dataItemType
        catalog_pt = cat.get('dataItemType') if cat else None
        schema_pt = sch['info'].get('dataItemType') if sch else None
        declared_pt = catalog_pt if catalog_pt is not None else schema_pt
        mapped_name = mapped.get(key)
        mapped_pt = dataitem_enum.get(mapped_name) if mapped_name else None
        in_not_data = ctype in list_sets['NotDataItemOfFormControlList']
        in_data_list = ctype in list_sets['DataItemOfFormControlList']
        in_nokey = ctype in list_sets['NoKeyAttributeFormControlList']
        in_nolabel = ctype in list_sets['NoLabelFormControlList']
        in_isplugin = ctype in is_plugin_types
        is_sheet_stat = (ctype == 300)
        is_system_field = key in ('CreateBy','CreateByParentId','ModifyBy','CreatedTime','ModifiedTime','OwnerId','OwnerParentId')
        # requiresBizProperty: designer logic: >90..600 & not DataItemOfFormControlList uses Tz (no data item); NotDataItem list + SheetStatistic require none.
        requires_bp = not (in_not_data or is_sheet_stat)
        # Note: types 91..600 not in dataItem list (e.g. ReverseRelevance=90 boundary handled by NotDataItem) -> check
        if ctype > 90 and ctype <= 600 and not in_data_list:
            # explicit designer branch -> no auto data item
            requires_bp = False
        # keyHandling
        if is_sheet_stat:
            key_handling = 'special: key="stat-"+columnKey; parentKey=Sheet.key; columnKey=number column key'
        elif in_nokey:
            key_handling = 'no_key_attribute (no data item key; control key generated independently)'
        else:
            key_handling = 'control.key = data item code (BizProperty code)'
        # creationMethod
        if is_sheet_stat:
            creation = 'nested in Sheet(201).statistics[] only; NO bizproperty/create; NO top-level control entry'
        elif requires_bp and ctype == 201:
            creation = 'bizproperty/create(propertyType=8, subSchema children) + form bizsheet/update (control in draftAttributesJson, columns array)'
        elif requires_bp:
            creation = 'bizproperty/create(propertyType=%s) + form bizsheet/update (control in draftAttributesJson)' % declared_pt
        elif ctype == 254:
            creation = 'form_control_only in draftAttributesJson (NO bizproperty/create); needs workflow binding (workflowCode/activityName); defer to workflow batch'
        elif ctype in (250, 251):
            creation = 'form_control_only in draftAttributesJson (NO bizproperty/create; designer buildControlOf uses Tz path for type>90 & not DataItemOfFormControlList); plugin control'
        else:
            creation = 'form_control_only (layout/display; NO bizproperty/create); control in draftAttributesJson'
        # deps
        deps = []
        for typ, target, req in dep_spec.get(key, []):
            deps.append({'type': typ, 'target': target, 'required': req})
        # validation
        vr = validation_lookup.get(key)
        if vr:
            publish_val = vr['rule']
        else:
            publish_val = 'none_observed_in_publicCheck'
        save_val = 'no publicCheck in draft save path (save() serializes controls to draftAttributesJson/draftViewJson then bizsheet/update)'
        # verification status
        if ctype == 14:
            vstatus = 'batch1_field_created_and_readback_verified (correct data item)'
        elif ctype == 19:
            vstatus = 'batch1_field_created_and_readback_verified (correct data item)'
        elif ctype in (250, 251):
            vstatus = 'batch1_field_created_but_designer_classifies_non_data_item_redundant_keep'
        elif ctype == 254:
            vstatus = 'source_verified_property_create_rejected_needs_workflow_context'
        elif ctype == 300:
            vstatus = 'source_verified_roundtrip_pending'
        elif ctype in union_types:
            vstatus = 'existing_sample_available (read-only)'
        else:
            vstatus = 'not_verified'
        # evidence
        ev = ['main.af392519.js#FormControlType enum', 'main.af392519.js#widgetRegistry(o.jM)',
              'control_catalog.json' if cat else 'control_schemas.json (catalog missing)',
              'control_schemas.json#properties', 'control_defaults.json#options']
        if in_not_data: ev.append('main.af392519.js#NotDataItemOfFormControlList')
        if in_nokey: ev.append('main.af392519.js#NoKeyAttributeFormControlList')
        if in_nolabel: ev.append('main.af392519.js#NoLabelFormControlList')
        if in_isplugin: ev.append('26569.226b218c.js#isPlugin')
        if key in public_check_cases or (vr and vr.get('caseFoundInPublicCheck')):
            ev.append('26569.226b218c.js#publicCheck')
        if key in ('Ocr', 'ElectronicSign', 'ApprovalInfo', 'Sheet', 'SequenceNo', 'AI'):
            ev.append('20156.091644cf.js#buildControlOf')
        if is_sheet_stat:
            ev.append('20156.091644cf.js#getStatistic')
            ev.append('20156.091644cf.js#canNotAddToSheet')
        if key == 'ApprovalInfo':
            ev.append('26569.226b218c.js#publicCheck(activityName)')
        if is_system_field:
            category = 'system_data_field'
        elif is_sheet_stat:
            category = 'subtable_statistic'
        elif in_isplugin:
            category = 'plugin_form_control' if not requires_bp else 'plugin_data_field'
        elif not requires_bp:
            category = 'form_display_or_layout'
        else:
            category = 'data_model_field'
        controls.append({
            'controlCategory': category,
            'isSystemField': is_system_field,
            'controlType': ctype,
            'controlKey': key,
            'controlName': reg['controlName'],
            'group': cat.get('group') if cat else '(catalog omitted; registered)',
            'inCatalog': bool(cat),
            'controlTypeEqualsPropertyType': (declared_pt == ctype),
            'propertyType': declared_pt,
            'propertyTypeSource': 'control_catalog.dataItemType' if cat else 'control_schemas.info.dataItemType',
            'mappedDataItemTypeFromJs': mapped_pt,
            'mappedDataItemTypeName': mapped_name,
            'requiresBizProperty': requires_bp,
            'isPlugin': in_isplugin,
            'inNotDataItemList': in_not_data,
            'inDataItemList': in_data_list,
            'inNoKeyAttributeList': in_nokey,
            'inNoLabelList': in_nolabel,
            'keyHandling': key_handling,
            'creationMethod': creation,
            'requiredDependencies': deps,
            'saveValidation': save_val,
            'publishValidation': publish_val,
            'schemaPropertyCount': len((sch['schema'].get('properties') if sch else {}) or {}),
            'defaultsOptionCount': len(prop_defaults.get('options') or {}),
            'description': reg.get('description', ''),
            'evidenceSource': ev,
            'verificationStatus': vstatus,
        })

    matrix_meta = {
        'generatedAt': now_iso(),
        'platform': 'CloudPivot 8.6.51',
        'generatedBy': 'tools/analyze_control_registry.py',
        'sourceFiles': {
            'main': 'tools/probe/main.af392519.js',
            'designerChunk': 'tools/probe/hits/26569.226b218c.js',
            'widgetChunk': 'tools/probe/hits/20156.091644cf.js',
            'inputs': ['batch1/inputs/control_catalog.json', 'batch1/inputs/control_schemas.json', 'batch1/inputs/control_defaults.json'],
            'samples': 'batch1/existing-samples-inventory.json'
        },
        'registeredControlCount': len(controls),
        'lists': {k: sorted(v) for k, v in lists.items()},
        'isPlugin': sorted(is_plugin_types),
        'publicCheckCases': sorted(form_by_val.get(n, n) for n in public_check_cases) if False else sorted(public_check_cases),
    }
    matrix = {'meta': matrix_meta, 'controls': controls}
    (outdir / 'control-creation-matrix.json').write_text(json.dumps(matrix, ensure_ascii=False, indent=2), encoding='utf-8')

    # Markdown matrix
    lines = [
        '# 50 原生控件创建方式分类矩阵（8.6.51 静态分析）', '',
        f"- 生成时间：{matrix_meta['generatedAt']}；由 `tools/analyze_control_registry.py` 自动生成",
        f"- 范围：实际注册 {len(controls)} 个控件；注册表来源 `main.af392519.js`",
        f"- 关键名单：NotDataItemOfFormControlList={len(lists['NotDataItemOfFormControlList'])} 个；NoKeyAttributeFormControlList={len(lists['NoKeyAttributeFormControlList'])} 个；isPlugin={len(is_plugin_types)} 个",
        '- 说明：`propertyType` 取目录/Schema 声明的 `dataItemType`；`mappedPropertyTypeFromJs` 为 `mapToDataItemType` 的显式 switch 结果（未命中返回 null，不采用其默认 ShortText 兜底）。',
        '',
        '| controlType | controlName | propertyType | mappedPropType | requiresBizProperty | isPlugin | keyHandling | creationMethod | publishValidation | verificationStatus |',
        '|---:|---|---:|---:|:---:|:---:|---|---|---|---|',
    ]
    for c in controls:
        dep_txt = c['publishValidation'].replace('|', '/')
        lines.append('| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |' % (
            c['controlType'], c['controlName'], c['propertyType'], c['mappedDataItemTypeFromJs'],
            'Y' if c['requiresBizProperty'] else 'N', 'Y' if c['isPlugin'] else 'N',
            c['keyHandling'].split(' (')[0].split(':')[0], c['creationMethod'], dep_txt, c['verificationStatus']))
    lines += ['', '## 统计', '',
              '- 数据模型字段（需 BizProperty）：%d 个' % sum(1 for c in controls if c['controlCategory'] in ('data_model_field','plugin_data_field')),
              '- 系统自动字段（无需创建 BizProperty）：%d 个' % sum(1 for c in controls if c['controlCategory']=='system_data_field'),
              '- 表单展示/布局/统计/插件非数据控件：%d 个' % sum(1 for c in controls if c['controlCategory'] in ('form_display_or_layout','plugin_form_control','subtable_statistic')),
              '- requiresBizProperty=True 总计：%d 个' % sum(1 for c in controls if c['requiresBizProperty']),
              '- 非数据控件（不建 BizProperty）：%d 个' % sum(1 for c in controls if not c['requiresBizProperty']),
              '- 插件控件 isPlugin：%d 个（%s）' % (len(is_plugin_types), '、'.join(f"{form_by_val.get(t,t)}{registry[t]['controlName']}" for t in sorted(is_plugin_types))),
              '- 完整字段（含 evidenceSource、requiredDependencies）见 `control-creation-matrix.json`。', '']
    (outdir / 'control-creation-matrix.md').write_text('\n'.join(lines), encoding='utf-8')

    # non-data-controls.json
    non_data = [c for c in controls if c['controlCategory'] in ('form_display_or_layout','plugin_form_control','subtable_statistic')]
    system_fields = [c for c in controls if c['controlCategory'] == 'system_data_field']
    nd = {
        'meta': {'generatedAt': now_iso(), 'description': '不创建 BizProperty 的表单展示/布局/插件控件（含设计师 NotDataItemOfFormControlList 与 SheetStatistic）', 'sourceLists': {k: sorted(v) for k, v in lists.items() if 'NotDataItem' in k}},
        'count': len(non_data),
        'controls': [{k: c[k] for k in ['controlCategory','controlType','controlKey','controlName','propertyType','requiresBizProperty','isPlugin','keyHandling','creationMethod','requiredDependencies','publishValidation','verificationStatus','evidenceSource']} for c in non_data]
    }
    (outdir / 'non-data-controls.json').write_text(json.dumps(nd, ensure_ascii=False, indent=2), encoding='utf-8')

    # plugin-controls.json
    plugins = [c for c in controls if c['isPlugin']]
    pj = {
        'meta': {'generatedAt': now_iso(), 'source': '26569.226b218c.js#isPlugin(e) -> [Ocr, ElectronicSign, AI, AIFill, ApprovalInfo]', 'description': 'isPlugin 列表控件；插件控件依赖外部服务/授权或流程上下文；Ocr/ElectronicSign 在 NotDataItem 名单内，设计师不自动建 BizProperty'},
        'count': len(plugins),
        'controls': [{**{k: c[k] for k in ['controlType','controlKey','controlName','propertyType','requiresBizProperty','isPlugin','inNotDataItemList','creationMethod','requiredDependencies','publishValidation','verificationStatus','evidenceSource']}} for c in plugins]
    }
    (outdir / 'plugin-controls.json').write_text(json.dumps(pj, ensure_ascii=False, indent=2), encoding='utf-8')

    # validation rules json
    rules_out = {
        'meta': {'generatedAt': now_iso(), 'sources': ['tools/probe/hits/26569.226b218c.js#publicCheck', 'tools/probe/main.af392519.js#i18n errorTips'], 'savePath': 'save() sets draftAttributesJson/draftViewJson/draftActionsJson/draftHtmlJson and calls updateForm(false) -> bizsheet/update; publicCheck is invoked in publishSheet() only (publish-time)', 'publicCheckCaseTypes': sorted(public_check_cases), 'publicCheckSnippetLength': len(public_check_seg)},
        'global': {
            'publishOnlyValidation': True,
            'maxLengthErrors': 'Text/Phone/Textarea require options.maxLength non-empty',
            'sheetRecursiveRule': 'Sheet columns recursively validated (RelevanceForm/Ex schemaCode; Text/Textarea/Phone maxLength)',
            'tabsRecursiveRule': 'Tabs panels controls recursively validated',
            'formContainerRule': 'containerType=table cannot contain Group title; controls recursively validated'
        },
        'messages': messages,
        'controls': {k: {**v, 'controlType': form_name_to_type.get(next((kk for kk in [k] if kk in form_name_to_type), k), None)} for k, v in validation_rules.items()},
        'controlsWithoutPublishCase': [c['controlKey'] for c in controls if c['controlKey'] not in validation_rules],
        'perControlValidation': [{'controlType': c['controlType'], 'controlKey': c['controlKey'], 'controlName': c['controlName'], 'saveValidation': c['saveValidation'], 'publishValidation': c['publishValidation'], 'hasExplicitPublicCheckCase': c['controlKey'] in public_check_cases or c['controlKey'] in validation_lookup} for c in controls]
    }
    (outdir / 'control-validation-rules.json').write_text(json.dumps(rules_out, ensure_ascii=False, indent=2), encoding='utf-8')

    # dependencies json
    edges = []
    for c in controls:
        for d in c['requiredDependencies']:
            edges.append({'fromControlType': c['controlType'], 'fromControlName': c['controlName'], 'to': d['target'], 'type': d['type'], 'required': d['required'], 'evidence': [e for e in c['evidenceSource'] if 'publicCheck' in e or 'getStatistic' in e or 'buildControlOf' in e or 'isPlugin' in e] or ['matrix']})
    # explicit edges
    edges += [
        {'fromControlType': 201, 'fromControlName': '子表', 'to': 'SheetStatistic(300)', 'type': 'contains_statistics', 'required': True, 'detail': 'Sheet.statistics[] array; key="stat-"+columnKey; parentKey=Sheet.key; columnKey references Number(4) column', 'evidence': ['20156.091644cf.js#getStatistic', '20156.091644cf.js#canNotAddToSheet']},
        {'fromControlType': 300, 'fromControlName': '子表汇总', 'to': 'Number(4) subtable column', 'type': 'columnKey_reference', 'required': True, 'detail': 'only isNumber(column) gets statistic; statisticMode supports none/sum/avg/min/max; options.format synced from column', 'evidence': ['20156.091644cf.js#getStatistic', '20156.091644cf.js#getStatistic.format']},
        {'fromControlType': 254, 'fromControlName': '审批信息', 'to': 'Workflow (workflowCode/activityName)', 'type': 'workflow_context', 'required': True, 'detail': 'publishCheck requires options.activityName; description: display approval comments in form', 'evidence': ['main.af392519.js#widgetRegistry(ApprovalInfo.describe)', '26569.226b218c.js#publicCheck']},
        {'fromControlType': 250, 'fromControlName': '文字识别', 'to': 'platform OCR service/authorization + filled fields', 'type': 'external_service', 'required': True, 'detail': 'designer plugin control; NotDataItem; publishCheck requires identificationType/fillingRules; do not auto-enable', 'evidence': ['26569.226b218c.js#isPlugin', 'main.af392519.js#NotDataItemOfFormControlList', '26569.226b218c.js#publicCheck']},
        {'fromControlType': 251, 'fromControlName': '电子签章', 'to': 'platform e-sign service/template/signer', 'type': 'external_service', 'required': True, 'detail': 'designer plugin control; NotDataItem; publishCheck requires signMethod and conditional fields; do not auto-enable', 'evidence': ['26569.226b218c.js#isPlugin', 'main.af392519.js#NotDataItemOfFormControlList', '26569.226b218c.js#publicCheck']}
    ]
    deps_out = {'meta': {'generatedAt': now_iso(), 'description': '控件级依赖关系（由本脚本从名单/模板/源码证据生成）'}, 'nodes': [{'controlType': c['controlType'], 'controlName': c['controlName'], 'requiresBizProperty': c['requiresBizProperty'], 'isPlugin': c['isPlugin']} for c in controls], 'edges': edges}
    (outdir / 'control-dependencies.json').write_text(json.dumps(deps_out, ensure_ascii=False, indent=2), encoding='utf-8')

    # existing-properties-audit.json (from readback raw if available)
    rb_path = Path(args.readback) if args.readback else (outdir / 'readback-raw.json')
    audit_out = {'meta': {'generatedAt': now_iso(), 'source': str(rb_path.name), 'readOnly': True, 'note': '本轮无写操作；字段来自 POST bizproperty/create 已成功响应与 GET 回读'}, 'fields': []}
    if rb_path.exists():
        rb = json.loads(read(rb_path))
        props = (rb.get('propertyList', {}).get('responseJson', {}) or {}).get('data') or []
        model = (rb.get('model', {}).get('responseJson', {}) or {}).get('data') or {}
        expected_info = {
            'lab_f_addr': {'expectedDataModelField': True, 'designerRequiresBizProperty': True, 'verdict': 'keep_valid_data_item', 'reason': 'Address(14) not in NotDataItemOfFormControlList; propertyType=10 matches catalog dataItemType; designer auto-creates data item for controls <90.'},
            'lab_f_ddmulti': {'expectedDataModelField': True, 'designerRequiresBizProperty': True, 'verdict': 'keep_valid_data_item', 'reason': 'DropdownMulti(19) not in NotDataItemOfFormControlList; propertyType=15 matches catalog dataItemType; designer auto-creates data item.'},
            'lab_f_ocr': {'expectedDataModelField': False, 'designerRequiresBizProperty': False, 'verdict': 'redundant_keep_pending_confirmation', 'reason': 'Ocr(250) in NotDataItemOfFormControlList, NoKeyAttributeFormControlList and isPlugin; designer buildControlOf uses Tz (no data item) for type>90<=600 not in DataItemOfFormControlList. Backend bizproperty/create accepted propertyType=250, so field exists but is not needed by the designer form-control path.'},
            'lab_f_esign': {'expectedDataModelField': False, 'designerRequiresBizProperty': False, 'verdict': 'redundant_keep_pending_confirmation', 'reason': 'ElectronicSign(251) in NotDataItemOfFormControlList, NoKeyAttributeFormControlList and isPlugin; designer buildControlOf uses Tz (no data item); plugin-only control. Field exists because backend accepted propertyType=251; redundant to form-control config.'}
        }
        for code in ['lab_f_addr','lab_f_ddmulti','lab_f_ocr','lab_f_esign']:
            p = next((x for x in props if x.get('code') == code), None)
            info = expected_info[code]
            rec = {'code': code, 'found': bool(p), **info}
            if p:
                opts = None
                try: opts = json.loads(p.get('options') or 'null')
                except Exception: pass
                rec['actual'] = {k: p.get(k) for k in ['id','name','name_i18n','code','schemaCode','propertyType','propertyTypeName','propertyLength','defaultValue','propertyIndex','propertyEmpty','virtualField','published','createdTime']}
                rec['actual']['optionsKeys'] = list(opts.keys()) if isinstance(opts, dict) else None
            rec['impact'] = {
                'form_save': 'no form has been saved yet; plugin controls (Ocr/ElectronicSign) should use form-only control keys and not bind to these extra fields. Extra model properties do not block draft save in normal circumstances (not round-trip tested).',
                'zip_import': 'extra properties are exported in meta/dm under bizSchema; propertyTypes 250/251 are known to list_type API. Could add unused fields to imported apps; exact import acceptance not verified this round.'
            }
            rec['recommendedAction'] = 'keep without deletion per instruction; do not bind as form data item for OCR/ ElectronicSign; evaluate cleanup only after explicit confirmation' if not info['expectedDataModelField'] else 'keep and use; already verified'
            audit_out['fields'].append(rec)
        audit_out['model'] = {'id': model.get('id'), 'code': model.get('code'), 'name': model.get('name'), 'published': model.get('published'), 'propertyCountInModel': len(model.get('properties') or []), 'systemDefaultPropertyCount': sum(1 for p in props if p.get('defaultProperty')), 'customPropertyCount': sum(1 for p in props if not p.get('defaultProperty')), 'customPropertyCodes': [p.get('code') for p in props if not p.get('defaultProperty')], 'totalPropertiesFromList': len(props)}
        audit_out['formStatus'] = {'note': '默认表单 lab_b1_missing (id cc2d7d095a86490999ad3b392934a65f) exists; published=false; draft/published attributes empty (from prior readback)'}
    else:
        audit_out['note'] = 'readback-raw.json not found; run with --readback'
    (outdir / 'existing-properties-audit.json').write_text(json.dumps(audit_out, ensure_ascii=False, indent=2), encoding='utf-8')

    # sheet-statistic-analysis.md
    sheet_md = f'''# SheetStatistic(300) 静态分析（自动生成）

- 生成时间：{now_iso()}
- 来源：`tools/analyze_control_registry.py`；前端 `main.af392519.js`、`26569.226b218c.js`、`20156.091644cf.js`；`control_schemas.json`/`control_defaults.json`
- 本轮无任何写操作。

## 结论（逐项回答）

| 问题 | 结论 | 证据 |
|---|---|---|
| 是否为独立控件 | **在 8.6.51 控件注册表中注册为 type=300 控件（catalog 漏收）**，但**落盘不是顶层独立控件**：它是 Sheet 控件 `statistics[]` 数组元素 | `main.af392519.js` FormControlType(`SheetStatistic=300`)；`20156` `getStatistic()` |
| 是否需要 BizProperty | **否**；不调用 `bizproperty/create`，不进入 `meta/dm` properties | `control_schemas` info `dataItemType=0`；`getStatistic` 源码只写 control.statistics |
| 是否挂载在 Sheet.statistics | **是**：`Sheet(201)` 控件的 `statistics` 数组（不在 columns、不在表单顶层 controls） | `20156`：`this.control.statistics.push(t)` |
| 统计字段类型限制 | **仅 Number(4) 数值列**：`if (!this.isNumber(e)) return` | `20156` `getStatistic(e)` |
| columnKey 真实引用规则 | `columnKey` = 该数值列 key；统计项 `key = "stat-" + columnKey`；`parentKey` = Sheet 控件 key；`options.format` 从列同步 | `20156` `getStatistic(e)` |
| 支持的统计方式 | `none`(不统计) / `sum` / `avg` / `min` / `max`（属性面板下拉）；`control_defaults[300].options.statisticMode` 默认 `sum` | `20156` type 300 属性面板定义；`control_defaults.json` |
| 保存/发布校验 | 草稿保存路径不调用 `publicCheck`；`publicCheck` 的 `case Sheet` 递归校验 `Sheet.columns`，**未发现对 SheetStatistic 的专属校验**；运行时仅当 `Sheet.options.showTotal && Sheet.statistics` 才显示合计 | `26569` `save()`/`publicCheck`；`19081` 运行时 |

## Schema / Defaults

- `control_schemas.json` SHEETSTATISTIC（8 属性）：`name`（显示名称）、`dataItemType`、`dataItemName`、`widgetType`、`statisticMode`（默认 `sum`）、`format`、`style`、`span`。
- `control_defaults.json[300].options`: `{{"name":"","dataItemType":"","dataItemName":"","widgetType":"","statisticMode":"sum","format":"","style":"","span":""}}`。
- 不在 `control_catalog.json` 的 47 项中（目录漏收但已注册）；现有 16 应用并集 44 种控件类型中也无 300 样本；`all_001` 43 控件无 300 样本。

## 正确挂载结构（源码推导；尚未在本轮保存回读）

```json
"lab_f_sheet": {{
  "key": "lab_f_sheet",
  "type": 201,
  "options": {{"showTotal": true, "...": "其余沿用 control_defaults[201]"}},
  "columns": [
    {{"key": "lab_f_stext", "type": 1, "parentKey": "lab_f_sheet", "options": {{"name": "LAB_明细文本", "...": "control_defaults[1]"}}, "width": 180}},
    {{"key": "lab_f_snum", "type": 4, "parentKey": "lab_f_sheet", "options": {{"name": "LAB_明细数值", "format": "integer", "...": "control_defaults[4]"}}, "width": 180}}
  ],
  "statistics": [
    {{
      "key": "stat-lab_f_snum",
      "type": 300,
      "parentKey": "lab_f_sheet",
      "columnKey": "lab_f_snum",
      "options": {{
        "name": "LAB_子表汇总",
        "dataItemType": "",
        "dataItemName": "",
        "widgetType": "",
        "statisticMode": "sum",
        "format": "integer",
        "style": "",
        "span": ""
      }}
    }}
  ]
}}
```

## API / ZIP JSON 路径

- API：`GET /api/api/app/bizsheet/get?schemaCode=lab_b1_missing&sheetCode=lab_b1_missing` → `data.draftAttributesJson` 解析后 `/lab_f_sheet/statistics/0`
- ZIP：`meta/form/lab_b1_missing.form.json` → 解析 `bizSheets[0].publishedAttributesJson`（发布）或 `draftAttributesJson`（草稿）后 `/lab_f_sheet/statistics/0`
- 数据模型 dm：`meta/dm/lab_b1_missing.dm.json#/bizSchema/0/properties` 仅包含 `lab_f_sheet`（含 `subSchema.properties` 的 `lab_f_stext`/`lab_f_snum`），**不含 SheetStatistic**

## 迁移注意

- 迁移时统计项必须依附 Sheet 并指向同表 Number 列；不能单独创建属性或顶层控件。
- 草稿保存后若导出 ZIP 仅含 `publishedAttributesJson`，则未发布的草稿 `statistics` 不会进入 ZIP；遇到时只报告缺失、不自行发布。
'''
    (outdir / 'sheet-statistic-analysis.md').write_text(sheet_md, encoding='utf-8')

    print('Generated outputs in', outdir)
    print('Registered controls:', len(controls), 'requiresBizProperty:', sum(1 for c in controls if c['requiresBizProperty']), 'system_fields:', len(system_fields), 'non-data:', len(non_data), 'plugin:', len(plugins))
    for c in controls:
        if c['controlType'] in (14,19,250,251,254,300):
            print(' ', c['controlType'], c['controlName'], 'pt', c['propertyType'], 'reqBP', c['requiresBizProperty'], 'plugin', c['isPlugin'], 'keyHandling', c['keyHandling'][:30], '|', c['creationMethod'][:70], '|', c['verificationStatus'])

if __name__ == '__main__':
    main()
