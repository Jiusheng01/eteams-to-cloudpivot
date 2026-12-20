#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compose report.json and DEFECTS_AND_TESTS.md for R3-A1 from the generated JSON deliverables."""
import datetime
import hashlib
import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(r"D:\奥哲迁移\自动化")
OUT = ROOT / "migration-framework" / "closure" / "round3" / "agents" / "a1"
NOW = datetime.datetime.now().astimezone().isoformat()


def load(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(p):
    return pathlib.Path(p).resolve().relative_to(ROOT.resolve()).as_posix()


INV = load(OUT / "RAW_PROPERTY_INVENTORY.json")
DIFF = load(OUT / "CONTROL_INSTANCE_PROPERTY_DIFF.json")
FS = load(OUT / "FORM_SETTINGS_DIFF.json")
STATE = load(OUT / "_work" / "_state.json")
SNAP = load(ROOT / "migration-framework" / "closure" / "SOURCE_APPLICATION_SNAPSHOT.json")
S = DIFF["summary"]
INVS = INV["summary"]

CHECK_ROWS = [
    ("presence", "94 data controls present (91 fields + 3 subtables); 18 paragraphs absent", "exact_match 94 / missing 18"),
    ("code_binding", "source fieldId -> IR mapping -> target code; 91/91 resolve; no unmapped source/target data control", "exact_match 94"),
    ("name", "all 91 field/column names equal; 3 subtable names mismatch (invented)", "exact_match 91 / mismatch 3"),
    ("control_type", "all 91 match IR expected form type + propertyType; 25 transformed controls labeled equivalent (Money/Signature/Mobile/Employee/Department)", "exact_match 66 / equivalent 25 (+3 subtable equivalent)"),
    ("required", "26 true mapped (24 top + 2 regular columns); 3 subtables source required=false, target key absent -> equivalent default false", "exact_match 91 / equivalent 3"),
    ("read_only", "source readOnly=false for all 91; target false", "exact_match 91"),
    ("visible / hidden", "source hidden=false, display=true for all 91; target visible=true", "exact_match 91"),
    ("label_visible", "source isHideTitle=false for all 91; target labelVisible=true", "exact_match 91"),
    ("options", "13 option-bearing controls (11 top + 2 subtable columns): value/name/order equal; target option codes generated", "exact_match 13 / not_applicable 78"),
    ("default_value", "source isDefault=false, content=null for all 91; target defaultValue='' / attr defaultValue=''", "exact_match 91"),
    ("max_length", "Text 29: source raw maxlen=200, target 200 (27 top + 2 columns); TextArea 8: source 200, target 2000", "exact_match 29 / mismatch 8 / n/a 54"),
    ("format", "Date 15 (14 top + 1 column): yyyy-MM-dd / yyyy-MM normalized to target YYYY-MM-DD / YYYY-MM", "exact_match 15 / n/a 76"),
    ("placeholder", "49 empty->empty; 40 empty->platform default 请输入; 2 Select '请选择' stored as prop.options.emptyValue", "exact_match 49 / equivalent 42"),
    ("tooltip_describe", "3 transfer fields have describe='综合部负责人填写'; target attr tips null, prop tips '' -> missing; other 88 empty both", "exact_match 88 / missing 3"),
    ("validation_regexp", "Mobile mhr_handover_04: target adds /^1[3|4|5|6|7|8|9][0-9]{9}$/; source raw has no regular and validation.regular absent", "mismatch 1 / n/a 90"),
    ("field_linkage", "mhr_handover_02 部门 raw relateField references fieldId 1963478540712529221 (姓名/Employee); target dataLinkage='' -> missing", "missing 1 / n/a 90"),
    ("money_semantics", "7 Money fields: type=人民币, isMinus=true, isCapital=false not represented; target integer Number", "unsupported 7"),
    ("size_span / title_layout", "raw size non-empty 90; titleLayout field-hoz 70; target no span/labelAlign", "missing 90 / missing 70"),
    ("column_width", "handover thArray [235,235,235] x2, regular [351,351]; target column width 180, options.width 150", "mismatch 8"),
    ("subtable settings", "name mismatch 3; defaultRows 3 vs rows 2 x2; regular maxRows 5 missing; showSreial/requiredRows unknown x3", "mismatch / missing / unknown"),
]

D = [
    dict(id="A1-D01", severity="high", title="非数据 Paragraph 控件与布局容器全部未迁移（18 Paragraph + 108 ColumnPanel）",
         classification="missing", count="18 Paragraph controls + 108 containers across 5 forms; target draftHtmlJson/publishedHtmlJson = '[]' on all 5",
         affected="handover 11 Paragraph/52 containers; regular 3/11; resign 1/11; transfer 1/13; onboard 2/21. Source tree 102/28/24/26/40 = 220 nodes; target view rows 33/12/12/12/17 = 86 + 0 HTML nodes.",
         evidence=["CONTROL_INSTANCE_PROPERTY_DIFF.json summary.missingNonDataControls=18, summary.paragraphsMissing, forms[].controls[] controlClass=non_data_paragraph",
                   "RAW_PROPERTY_INVENTORY.json forms[].layoutTree + forms[].controls[] controlClass=non_data_paragraph; all 220 raw preview nodes enumerated",
                   "readback_snapshot forms[mhr_*].get.draftHtmlJson='[]' and publishedHtmlJson='[]' (all 5)",
                   "artifacts/source-ir/forms/workflow/<fid>.json coverage.gaps[layout_containers_not_enumerated]; controls=39/14/12/12/17 (91 fields + 3 subtables only)"],
         root_cause="Normalizer (src/eteams_to_cloudpivot/normalizers/source_ir.py) builds Source IR controls only from normalized fields + subtables and explicitly records gap layout_containers_not_enumerated; build_source_artifacts.py copies only snapshot fields/subtables; build_target_ir.py emits flat draftViewJson=[[code]...] and never emits draftHtmlJson/Paragraph/containers. 18 Paragraph controls (content HTML, title, style alert-*, position/order) and 108 ColumnPanel nodes never reach the target.",
         fix="Add generic raw-layout extraction for componentKey Paragraph/ColumnPanel and container tree (R3-A2 layouts module can own it): emit non-data controls + layout tree into Source IR with stable ids; compile to target draftHtmlJson/publishedHtmlJson or the platform's layout contract; preserve style class mapping (alert-danger/success/info/warning/e-default) and order. Do not derive counts from normalized pages.componentCount only.",
         tests=["Unit: parse raw preview layoutDetail + fields.json for each of the 5 forms -> expect paragraph count 11/3/1/1/2 and container count 52/11/11/13/21 (total 220 nodes = 112 leaf controls + 108 containers).",
                "Golden test: each Paragraph becomes a target non-data HTML node with identical text/title/style/order after conversion; missing count 0.",
                "Readback test after a future authorized write: draftHtmlJson/publishedHtmlJson length equals source paragraph count per form, texts include all 18 Paragraph texts and style classes survive.",
                "Regression: 91 data fields still bind to the same 91 target codes and view order unchanged."]),
    dict(id="A1-D02", severity="high", title="TextArea maxLength 由源 200 变为目标 2000（8 个字段）",
         classification="mismatch", count="8 TextArea fields: mhr_resign_09/10/11, mhr_transfer_07/08/09/11/12 (source raw maxlen=200; target attr.options.maxLength=2000 and prop.propertyLength=2000)",
         affected="handover 7 Text fields 200->200 OK; all 29 Text fields OK (27 top + 2 columns); 8 TextArea wrong.",
         evidence=["CONTROL_INSTANCE_PROPERTY_DIFF.json checks functional|max_length|mismatch=8; those 8 controls functionalClassification=mismatch only for max_length",
                   "RAW_PROPERTY_INVENTORY.json raw rows property=maxlen=200 for the 8 TextArea controls; snapshot fields maxLen=null for all 91 (build_source_artifacts.py:37 reads raw.get('maxLen') camelCase while raw uses 'maxlen')",
                   "normalized/forms/workflow/{7413...,8266...}.json fields maxLen=200 for all TextArea entries; validation.maxlen=200 / conditions.maxlen=200",
                   "readback_snapshot models[mc].properties[].propertyLength=2000 and forms[mc].get.draftAttributesJson#/.../options/maxLength=2000"],
         root_cause="Root cause is a raw-key case mismatch chain: (1) build_source_artifacts.py line 37 sets snapshot field.maxLen = raw.get('maxLen') (absent; raw uses 'maxlen') -> maxLen null for all 91 in SOURCE_APPLICATION_SNAPSHOT; (2) build_target_ir.py option_override reads raw.get('maxLen') or raw.get('maxLength') (both absent) then falls back to 200 for Text / 2000 for TextArea. Text coincidence: fallback 200 equals source 200. TextArea: fallback 2000 != source 200. normalized field.maxLen=200 is correct and was not used.",
         fix="Use one canonical accessor raw.get('maxlen') (lowercase) everywhere, or use normalized field.maxLen; change build_source_artifacts.py snapshot maxLen copy; change build_target_ir.py option_override maxLength source; propagate to propertyLength for propertyType 0. Add a contract field mapping table for raw->normalized->target to prevent key-case drift.",
         tests=["Unit: TextArea field rawConfig {maxlen:'200'} -> target attr.options.maxLength==200 and prop.propertyLength==200; snapshot field.maxLen=='200'.",
                "Golden: all 37 maxlen-bearing fields (29 Text + 8 TextArea) map 200 -> 200; assert max_length mismatch 0.",
                "Boundary runtime test (when authorized): 200-char value accepted, 201-char value rejected/accepted per platform maxLength semantics, for one Text and one TextArea."]),
    dict(id="A1-D03", severity="medium", title="128 条字段数据规则未编译为目标规则对象；仅 required/maxLength 部分由字段属性承载",
         classification="missing/partial", count="128 source dataRules = 91 field_validation + 37 field_condition. Target bizDataRuleModels=[] on all 5 models (form get bizDataRuleModels=null). Effective constraints 63: required true 26, maxlen 200 37 (29 exact, 8 mismatch per A1-D02). 65 validation records contain no constraint.",
         affected="all 5 forms; per-form rules: handover 44 (37+7), regular 17 (13+4), resign 17 (12+5), transfer 19 (12+7), onboard 31 (17+14). Formulas 0, relations 0, isMust/isUnique/customcheck/regular non-empty 0.",
         evidence=["CONTROL_INSTANCE_PROPERTY_DIFF.json summary.ruleCoverage + targetDataRuleObjects",
                   "SOURCE_APPLICATION_SNAPSHOT forms[].dataRules; forms[].fields[].validation/conditions; normalized configSummary validationFieldCount/conditionFieldCount",
                   "readback_snapshot models[mc].bizDataRuleModels=[] for all 5; models[mc].businessRuleEnable=true; forms[mc].get.bizDataRuleModels=null"],
         root_cause="build_target_ir.py carries sourceDataRules only as IR metadata (model.sourceDataRules) and never compiles any rule into target bizDataRuleModels/rules. Required is carried by field attr.required/requiredFormula (26/26 exact). maxLength is carried only through the maxLength fallback (29 exact, 8 wrong). The 37 'conditions' are legacy max-length constraints {maxlen:'200'} (not conditional logic); no formula or visibility/required-condition expression exists in source (formulaCount 0, formula objects 0, relation 0), so there is nothing else lost in that category. Target rule object count is 0, so equivalence of 128 rules as rules is not established.",
         fix="Define a rule compiler mapping each source dataRule to a target carrier: required->attr.required/requiredFormula; maxlen->maxLength; explicitly record unmapped/no-op rules. If target requires bizDataRuleModels for rule engine behaviour, create equivalent rule objects and read back; otherwise state that only field-level carriers are used. Keep the 8 TextArea fix from A1-D02.",
         tests=["Golden: every one of 128 source dataRules has a mapping row with carrier/status; no rule silently dropped; target bizDataRuleModels count matches plan.",
                "Unit: 37 condition rules all equal {'maxlen':'200'} -> all map to maxLength 200 after A1-D02 fix; TextArea 8 expected 200 not 2000.",
                "Runtime (when authorized): 26 required fields reject empty submit; non-required accept; maxLength boundary tests on Text and TextArea; customcheck/isMust/isUnique empty/no-op asserted."]),
    dict(id="A1-D04", severity="medium", title="3 个转岗字段的 describe（提示）未映射到目标 tips",
         classification="missing", count="3 fields: mhr_transfer_06 考核期限, mhr_transfer_11 管理评价及意见, mhr_transfer_12 新岗位考核标准; source describe='综合部负责人填写'",
         affected="only mhr_transfer; all other 88 fields have empty describe and target tips empty -> exact_match",
         evidence=["CONTROL_INSTANCE_PROPERTY_DIFF.json checks functional|tooltip_describe|missing=3; target attr.options.tips=null, prop.options.tips='' for the 3",
                   "RAW_PROPERTY_INVENTORY / normalized fields describe='综合部负责人填写'; readback attr keys for the 3 include no tips key"],
         root_cause="build_target_ir.py option_override never reads source_field.describe nor writes target options.tips (target tooltip property is 'tips'); option_override only sets name/visible/required/readOnly/labelVisible/default/options/maxLength/format/regexp.",
         fix="Map source describe -> options.tips when non-empty (both form attr options and model property options readback path); keep empty when source empty. Add the reverse check to the verifier: any non-empty source describe must appear as tips.",
         tests=["Unit: field with describe='综合部负责人填写' -> attr.options.tips/prop.options.tips==same string after target model normalization; empty describe -> tips empty.",
                "Readback: 3 transfer fields tips equal source; mismatch count 0."]),
    dict(id="A1-D05", severity="medium", title="源字段依赖 relateField（部门 ← 姓名）未映射到目标 dataLinkage",
         classification="missing", count="1 field: mhr_handover_02 部门 (fieldId 1963478540712529222) raw relateField={component:{key:'Department'},title:'部门',key:'department',fieldId:'1963478540712529221'} (姓名 Employee)",
         affected="only this field non-empty; other 90 fields have no relateField; all 12 Employee + 4 Department fields have isCurrentEmployee=false/allList=[]/componentList=[]/isCurrentDepartment=false/relateMultiple=false (unconstrained defaults)",
         evidence=["RAW_PROPERTY_INVENTORY raw rows /relateField/... for mhr_handover_02 (preview.json and fields.json identical)",
                   "CONTROL_INSTANCE_PROPERTY_DIFF checks functional|field_linkage|missing=1; target prop.options.dataLinkage='', attr.options.dataLinkage absent"],
         root_cause="Source IR normalizer records relation=null for all fields (coverage.relationCount=0) and never turns raw relateField into a field dependency; build_target_ir.py has no field-linkage step; target model property options.dataLinkage stays ''. The source-level relateField is a real field-to-field linkage/dependency that needs semantics confirmation.",
         fix="Add a first-class field linkage mapping (source fieldId -> target field code) for relateField; emit target data linkage configuration (e.g. dataLinkage/displayFormula) per platform contract, or record an explicit unsupported gap after semantic confirmation. Add a unit test that any raw relateField fieldId resolves to a target code in the same model.",
         tests=["Unit: raw relateField fieldId maps to existing target field code mhr_handover_01; emitted target linkage references it.",
                "Runtime (when authorized): selecting 姓名 auto-fills/limits 部门 per source semantics; readback dataLinkage non-empty."]),
    dict(id="A1-D06", severity="medium", title="Mobile 字段目标端新增源端不存在的手机号正则校验",
         classification="mismatch", count="1 field: mhr_handover_04 联系电话。target attr.options.regexp=/^1[3|4|5|6|7|8|9][0-9]{9}$/ + regexpText; source raw.regular absent, validation.regular absent (only required=false,isMust=false,unique=false,customcheck='')",
         affected="only Mobile field; other 90 have regexp n/a",
         evidence=["CONTROL_INSTANCE_PROPERTY_DIFF checks functional|validation_regexp|mismatch=1",
                   "raw fields.json mhr_handover_04 has no 'regular' key; snapshot validation {'required':'false','isMust':'false','unique':'false','customcheck':''}",
                   "readback forms[mhr_handover].get.draftAttributesJson#/mhr_handover_04/options/regexp"],
         root_cause="build_target_ir.py option_override lines 67-69 hardcode regexp + regexpText for every Mobile control without checking source validation.regular/customcheck. This adds a constraint that can reject values the source accepted (e.g. non-mainland numbers, +86 prefix, landline, 17x/19x variants are partly allowed but format is stricter).",
         fix="Do not inject a regexp unless source validation.regular/customcheck contains one; keep Mobile->Phone type mapping only; alternatively make the regexp an explicitly declared, approved equivalent transformation. Record target app-local validation drift in the diff.",
         tests=["Unit: Mobile field with empty source regular must produce no regexp/regexpText (or a recorded equivalent with approval).",
                "Runtime (when authorized): values accepted by source (e.g. a 199-prefixed 11-digit mobile, a landline-style string, a +86-prefixed mobile) behave consistently, or the deliberately stricter rule is documented and asserted."]),
    dict(id="A1-D07", severity="medium", title="Money（人民币）7 个字段的货币/符号/负数语义未保留，仅转为整数 Number",
         classification="unsupported", count="7 Money fields: mhr_handover_24/26/28/30 (top 扣款金额 x3 + 工资) and 3 subtable columns (handover s1_02, s2_02, regular s1_02 金额). Source raw type=人民币, isMinus=true, isCapital=false, maxNum='', minNum='', pointSize '0'/''.",
         affected="7 fields; all target attr.type=4, propertyType=2 (Number), prop.options.format=integer; no currency/isMinus/isCapital/maxNum/minNum keys in target readback options",
         evidence=["CONTROL_INSTANCE_PROPERTY_DIFF checks functional|money_semantics|unsupported=7",
                   "RAW_PROPERTY_INVENTORY raw rows type/isMinus/isCapital/...; TARGET_APPLICATION_IR controlTypeMapping.Money.classification=transformed notes='display currency/rounding unverified; integer format default retained'",
                   "readback models[mc].properties[].options format=integer; attr options have no currency"],
         root_cause="build_target_ir.py maps Money to Number(4/2, format integer) by design and option_override ignores raw currency metadata (type, isMinus, isCapital, maxNum/minNum, pointSize). No target option carries currency display or negative-allowance semantics.",
         fix="Decide and encode per-field money semantics: currency label/unit if target supports it, isMinus/negative policy, max/min; at minimum record an explicit unsupported/known-limitation mapping row per field and test source-accepted values (negative, decimal) against target. Do not claim Money equivalence from type mapping alone.",
         tests=["Golden: all 7 Money fields have explicit semantic mapping status (mapped/unsupported); target readback reflects currency/format choice.",
                "Runtime (when authorized): enter negative/zero/large integer and decimal amounts; compare target acceptance/display/rounding with source config."]),
    dict(id="A1-D08", severity="low", title="字段宽度/标题布局 hints（size、titleLayout）与子表列宽 thArray 未映射",
         classification="missing/mismatch", count="size non-empty 90 fields (80 medium, 10 large; 1 empty Signature); titleLayout 'field-hoz' 70 (21 empty); 8 subtable columns width mismatch (source thArray 235/235/235,235/235/235,351/351 vs target width=180, options.width=150)",
         affected="all 5 forms; layout-hint level only; does not change data type/required/binding",
         evidence=["CONTROL_INSTANCE_PROPERTY_DIFF checks functional|size_span|missing=90, functional|title_layout|missing=70, functional|column_width|mismatch=8; strictClassification missing 100 (vs functional missing 20/mismatch 12)",
                   "raw rows size/titleLayout/thArray; target attr has no span/labelAlign; prop.options.span='', labelAlign='' ; columns attr width=180/options.width=150"],
         root_cause="option_override has no mapping for source raw size/titleLayout; subtable_body hardcodes column width=180/options.width=150 (build_target_ir.py:126) without reading thArray. These are layout-contract fields owned by R3-A2 but are recorded here as control-instance gaps; hidden in functional-only view (29 exact/44 equivalent controls become strict missing/mismatch).",
         fix="Extend layout/control option compiler: size medium/large -> target span (per native control contract), titleLayout field-hoz -> labelAlign; thArray -> column width; verify via target readback. Include layout hints in strict classification.",
         tests=["Unit: raw size='large' -> non-empty target span per contract; titleLayout='field-hoz' -> target labelAlign non-default; thArray maps to column widths.",
                "Golden: strictClassification counts match functional except expected layout-hint controls; after fix strict missing/mismatch reduce to 12/0."]),
    dict(id="A1-D09", severity="medium", title="子表显示名由转换器臆造，defaultRows/maxRows/showSreial/requiredRows 等设置未完整映射",
         classification="mismatch/missing/unknown", count="3 subtables: name mismatch 3 (source raw title '' vs target 转正考核明细/未报销款项明细/其他未结财务款项明细); defaultRows mismatch 2 (handover s1/s2 source 3 vs target rows 2; regular source 2 -> 2 exact); maxRows missing 1 (regular 5 -> target no maxRows key); showSreial unknown 3 (source false/false/true); requiredRows unknown 3 (source 1); required equivalent 3 (source false, target key absent -> default false)",
         affected="mhr_regular_s1, mhr_handover_s1, mhr_handover_s2",
         evidence=["CONTROL_INSTANCE_PROPERTY_DIFF checks: subtable_name mismatch 3, default_rows mismatch 2/exact 1, max_rows missing 1, show_serial unknown 3, required_rows unknown 3; target subtable attrs options keys list has rows=2, no maxRows/showSreial/requiredRows",
                   "RAW_PROPERTY_INVENTORY subtable properties: title='', defaultRows, maxRows, showSreial, requiredRows, thArray; build_target_ir.py line 103 hardcodes subtable names and line 123-124 hardcodes rows:2, width:150, editable:true, etc."],
         root_cause="Subtable target options are hardcoded defaults in build_target_ir.py (subtable_body/subtable attrs), not derived from source rawConfig except columns; source title is empty for all 3 subtables but target invents Chinese names (not present in raw; the names do not equal adjacent paragraph text). defaultRows/maxRows/showSreial/requiredRows are ignored.",
         fix="Derive subtable target options from source rawConfig: title (empty -> empty or approved default with explicit mapping), defaultRows->rows, maxRows, serial display, requiredRows; record each source key -> target key mapping; do not hardcode business names. If platform requires non-empty name, record it as an explicit added-default transformation and test it.",
         tests=["Unit: subtable with raw title='' does not silently acquire a hardcoded name unless flagged; defaultRows 3/2 -> rows 3/2; maxRows 5 preserved.",
                "Readback: rows match source per subtable; maxRows/showSreial/requiredRows either present or marked unsupported/unknown explicitly."]),
    dict(id="A1-D10", severity="medium", title="转岗申请单表单说明“每人仅有一次机会”丢失",
         classification="missing", count="1 form (mhr_transfer, source formId 826679366552150016): preview.form.describe / formLayout.describe / normalized.basic.description='每人仅有一次机会'; 0 occurrences anywhere in target readback",
         affected="only transfer has non-empty description; other 4 source descriptions empty and target has no description -> exact_match",
         evidence=["FORM_SETTINGS_DIFF forms[transfer].settings[description] = missing; target model.remarks=null, form get has no describe/description key, app.appDescription=null, literal search in readback_snapshot.json = 0",
                   "RAW_PROPERTY_INVENTORY formLevelProperties preview.form.describe / formLayout.describe / normalized.basic.description"],
         root_cause="build_target_ir.py / target creation only carries model name; no description field is set on model remarks or form settings. Target readback has no form description.",
         fix="Carry source description to target form/model description/remarks (whatever native field is supported); read back and assert literal equality for all 5 forms (4 empty, 1 non-empty).",
         tests=["Unit: transfer description='每人仅有一次机会' -> target model remarks or form describe equals same text.",
                "Golden: all 5 forms description readback == source (4 empty, 1 non-empty)."]),
    dict(id="A1-D11", severity="low", title="离职交接清单表单样式 formStyle.styleConfig 未迁移（标题/说明对齐、背景主题）",
         classification="missing", count="1 form (mhr_handover): styleConfig length 163 = {head:{title:{text-align:center},background:{backgroundImage:'15'},describe:{text-align:center}},theme:{background:{backgroundImage:'15'}}}; target has no style config, draftHtmlJson='[]'",
         affected="only handover has non-empty styleConfig; other 4 source styleConfig empty",
         evidence=["FORM_SETTINGS_DIFF forms[handover].settings[form_style_config]=missing; RAW_PROPERTY_INVENTORY preview.formLayout.formStyle.parsed rows; readback has no style fields and empty HTML layout"],
         root_cause="Same layout/style omission as A1-D01: styleConfig is not parsed into Source IR layout or target form HTML/style. Target readback exposes no style key.",
         fix="Include styleConfig in layout compiler output (theme/background/head alignment) and verify target readback/visual; if not supported, record explicit unsupported gap instead of silent drop.",
         tests=["Unit: parsed styleConfig theme backgroundImage '15' and title/describe center are emitted into target layout/style structure.",
                "Readback: target form style or HTML reflects the handover head/theme settings."]),
    dict(id="A1-D12", severity="info", title="onboard raw fields.json 含 5 条旧布局残留字段项（非活跃字段，已显式排除）",
         classification="not_a_defect_raw_evidence_note", count="5 fieldLayoutList 'field' entries for form 8663713445274687204: 毕业院校, 紧急联系人, 紧急联系人电话, 实习岗位 (layoutId/parentId 5214146718002533975 x4) and 补助 (8665295014678022806 x1); active preview layout is 786537936630325250",
         affected="fields.json has 22 field + 2 panel + 0 subform entries for onboard; preview tree/normalized/Source IR have 17 fields + 2 Paragraph; the 5 stale entries use old layout ids and are absent from preview tree, normalized fields, snapshot 17 fields and IR mapping 91",
         evidence=["RAW_PROPERTY_INVENTORY forms[onboard].rawOnlyInactiveFieldLayoutEntries (5) with layoutId/parentId and properties; activePreviewLayoutId=786537936630325250",
                   "preview.json formLayout.id=786537936630325250; baseInfo.defaultLayoutId=8663713445275587206 (layoutMultipleId, not a field layoutId)"],
         root_cause="eteams fields.json returns all historical field-layout entries across layout versions, not only the active preview layout. Source IR correctly uses preview layout fields; the raw evidence still contains them. They are not counted in 91 and must not be added as active fields without confirming the active layout.",
         fix="Keep layout-version filter (entry.layoutId == active preview layout id) when extracting controls from fields.json; surface skipped historical entries in coverage/audit (done here). If a future raw export lacks preview layout, require layoutId filtering evidence.",
         tests=["Unit: onboard fields.json -> exactly 17 active data fields + 2 Paragraph; 5 entries with layoutId != active layout reported as rawOnlyInactiveFieldLayoutEntries.",
                "Regression: mapping count stays 91; a future form with multiple layouts behaves the same."]),
]
assert len(D) == 12

UNVERIFIED = [
    "No runtime/browser/CDP/network/platform call was made by R3-A1; all target facts come from the frozen read-only baseline RUN-20261220-HR-R3-BASELINE (captured 2026-12-20T16:26:25+08:00). No save/import/publish/runtime verification is claimed.",
    "Target forms are published=true, version=1, existDraft=false, and draft==published attrs/view for all 5 models (IR formDraft==readback). No post-audit write/readback was performed (read-only task).",
    "Paragraph/content/style rendering cannot be verified in target because the 18 Paragraphs and 108 containers are absent from readback (draftHtmlJson='[]'); visual equivalence is unknown until A1-D01/A1-D11 are fixed.",
    "Handover duplicate display names are source-inherent and preserved: 描述 x4, 交接人 x6, 办理人 x2, 扣款金额 x3, 金额 x2, 详述 x2 (19 fields, 6 groups). Target binds by unique codes (no technical collision found), but name-based workflow permissions/filters/reports/automation were not tested.",
    "Target option codes are generated (<code>_opt1..N); source selectionId values are not preserved in target options. Value/name/order match for all 13 option controls, but data-level references to source selectionId are untested (no business data migrated).",
    "Money currency/negative/rounding behavior (7 fields) is unsupported/unverified (A1-D07).",
    "Employee/Department selectors: source raw isCurrentEmployee=false, isCurrentDepartment=false, allList=[], componentList=[], relateMultiple=false for all 16 such fields -> no source query constraint lost in those keys; target property options are platform defaults (orgRoot=[], roles='', limitDeptSelectionRanges=[], selectMode=popup, displayType=tag). Actual selector UI/org behaviour remains unverified (earlier lab render-gap risk in SELECTED_APPLICATION.risks).",
    "relateField linkage semantics (A1-D05) need confirmation: target has no dataLinkage configured; runtime auto-fill/dependency behaviour untested.",
    "Mobile regexp addition (A1-D06) changes accepted input vs source; values accepted by eteams but rejected by target are not enumerated (no runtime tests allowed).",
    "Subtable platform flags not mapped or not visible in readback: isImport, isDran, frozenColumn, isNewVersion, totalLine, NOShow, fieldWrites, fieldReads, size, position, describe; showSreial and requiredRows are unknown because target attrs expose no such keys. Only rows/maxRows/name/column order/column count are comparable.",
    "Form-level permissions, list views and form-level business rules were not collected in source (raw gaps; Source IR gap records). R3-A5/R3-A3/R3-A4 own these; this report classifies them unknown and does not claim source-equivalence.",
    "Print template: target auto-created one default print template per form (printTemplateJson length 1) while source templates=[]; print behavior not verified.",
    "Form status mapping: source enable/deleted=false vs target published=true/version=1 is recorded equivalent by vocabulary, not by a live runtime open/submit test.",
    "Target auto-generated auxiliary properties (15: 11 <code>_key option-key helpers + 4 <code>_q department query-code helpers) and 13 system properties/model are platform bookkeeping, not source controls; their runtime behavior is outside this audit.",
    "Source stale old-layout entries (A1-D12) are excluded as inactive on the evidence of layoutId/parentId != active preview layout id; if they are actually live hidden fields on another layout, the 91-field scope would need re-baselining (not observed in preview/normalized/Source IR).",
]

# check matrix from state
checks = STATE["checks"]
func_counts = {k: 0 for k in ("exact_match", "equivalent", "missing", "mismatch", "unsupported", "unknown", "not_applicable")}
for k, v in DIFF["summary"]["functionalClassification"].items():
    func_counts[k] = v
byclass = DIFF["summary"]["functionalByClass"]


def md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in r) + " |")
    return "\n".join(out)


lines = []
A = lines.append
A("# R3-A1 控件与采集审计：DEFECTS_AND_TESTS")
A("")
A(f"- 轮次：ROUND3-LAYOUT-FULL-CLOSURE ｜ 任务：R3-A1 ｜ agent：a1-controls ｜ 生成：{NOW}")
A("- 范围：源应用 入职/转正/转岗（sourceApplicationId 3027567793048849510）5 个 HR 表单、91 个字段控件（83 顶层 + 8 子表列）、3 个子表、18 个 Paragraph 非数据控件、108 个 ColumnPanel 布局容器；目标应用 hr_flow_mig_01（hrv1）冻结只读基线 RUN-20261220-HR-R3-BASELINE。")
A("- 性质：只读审计。未进行任何平台/CDP/网络写入或调用；不声称 source runtime、save/import/runtime verified。所有计数来自本次脚本对冻结证据的实际重算。")
A("")
A("## 1. 交付物与证据绑定")
A("")
A(md_table(["文件", "内容", "字节", "sha256"], [
    ["RAW_PROPERTY_INVENTORY.json", "5 表单全部 220 个 layout 节点/91 字段/18 Paragraph/3 子表的原始属性（含 absent 探针、类型、空值、指针、证据路径）", (OUT / "RAW_PROPERTY_INVENTORY.json").stat().st_size, sha(OUT / "RAW_PROPERTY_INVENTORY.json")[:16] + "…"],
    ["CONTROL_INSTANCE_PROPERTY_DIFF.json", "逐控件实例的源→目标实时回读差异与分类（91 字段/8 列/3 子表/18 Paragraph = 112 实例；功能级 + 严格级）", (OUT / "CONTROL_INSTANCE_PROPERTY_DIFF.json").stat().st_size, sha(OUT / "CONTROL_INSTANCE_PROPERTY_DIFF.json")[:16] + "…"],
    ["FORM_SETTINGS_DIFF.json", "5 表单 105 项表单级设置对照 + 应用级上下文 + 全局 gaps", (OUT / "FORM_SETTINGS_DIFF.json").stat().st_size, sha(OUT / "FORM_SETTINGS_DIFF.json")[:16] + "…"],
    ["report.json", "机器可读报告（计数、缺陷、测试建议、未验证缺口）", "-", "-"],
]))
A("")
A("证据哈希（完整）：")
A("")
A(f"- SOURCE_APPLICATION_SNAPSHOT.json sha256 `{sha(ROOT / 'migration-framework/closure/SOURCE_APPLICATION_SNAPSHOT.json')}`")
A(f"- TARGET_APPLICATION_IR.json sha256 `{sha(ROOT / 'migration-framework/closure/TARGET_APPLICATION_IR.json')}`")
A(f"- RUN-20261220-HR-R3-BASELINE/readback_snapshot.json sha256 `{sha(ROOT / 'migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json')}`")
A("")
A("## 2. 盘点口径（重要更正）")
A("")
A("- **91 字段 = 83 顶层字段 + 8 个子表列**（离职交接 6 列 + 转正 2 列）。任务简报中的“6 个子表列”只是离职交接的子表列数；实际子表列为 8。另有 3 个子表控件（DataTable）不计入 91。")
A("- **18 个 Paragraph 非数据控件**：离职交接 11、转正 3、离职 1、转岗 1、实习/入职 2。全部存在于 raw preview 布局树与 raw fields.json（fieldType=panel, componentKey=Paragraph），但不在 normalized fields、Source IR controls、TARGET_APPLICATION_IR、目标回读中。")
A("- **108 个 ColumnPanel 容器**：使 raw preview 节点总数 = 112 个叶子控件（91 字段 + 3 子表 + 18 Paragraph）+ 108 容器 = **220** 节点；与 normalized pages.componentCount（102/28/24/26/40）一致。Source IR 仅有 39/14/12/12/17 = **94** 个 controls（91 字段 + 3 子表），并自报 gap `layout_containers_not_enumerated`；其余 18 Paragraph + 108 容器 = 126 个节点未入 Source IR controls。")
A("- **onboard raw 残留**：8663713445274687204 的 raw fields.json 有 22 个 field 条目，其中 5 个（毕业院校、紧急联系人、紧急联系人电话、实习岗位、补助）属于旧 layoutId（5214146718002533975 ×4、8665295014678022806 ×1），不在 active preview 布局 786537936630325250、不在 normalized 17 字段、不在 Source IR、不在 91 映射中。RAW_PROPERTY_INVENTORY 将其单列为 `rawOnlyInactiveFieldLayoutEntries`（5 条，含 layoutId/parentId 证据），不当作活跃字段，也不计入目标遗漏。")
A("- 源快照 `maxLen` 对 91 字段全为 null（build_source_artifacts.py 读取 raw.get('maxLen') 大小写错误）；raw `maxlen` 与 normalized field.maxLen 才是权威值（37 个 Text/TextArea 字段均为 200）。")
A("")
A("## 3. 总计数（真实重算）")
A("")
A(md_table(["维度", "结果"], [
    ["RAW 盘点属性行（present）", f"{INVS['rawPresentRows']}（controls raw present {INVS['rawPresentRows'] - INVS['formLevelPresentRows']} / 其中含容器与旧布局残留；form-level {INVS['formLevelPresentRows']}）"],
    ["RAW 显式 absent 探针", f"{INVS['rawAbsentRows']}（29 个探针 × 112 叶控件，空值 vs 缺失 vs false/0 明确区分）"],
    ["normalized 字段层属性行", f"{INVS['normalizedPresentRows']}（91 字段/列；normalized 不含 Paragraph/容器）"],
    ["目标控件实例对照", "112 = 91 字段/列 + 3 子表 + 18 Paragraph（内嵌 8 列另计在 91 内）"],
    ["功能级分类（112 实例）", f"exact_match {func_counts['exact_match']} / equivalent {func_counts['equivalent']} / missing {func_counts['missing']} / mismatch {func_counts['mismatch']} / unsupported {func_counts['unsupported']} / unknown {func_counts['unknown']} / not_applicable {func_counts['not_applicable']}"],
    ["严格级分类（含布局 hint）", f"missing {DIFF['summary']['strictClassification'].get('missing', 0)} / mismatch {DIFF['summary']['strictClassification'].get('mismatch', 0)}（其余 0；功能等价控件因 size/titleLayout 缺失变为 missing）"],
    ["表单设置 105 项", f"exact_match {FS['summary']['classificationCounts'].get('exact_match', 0)} / equivalent {FS['summary']['classificationCounts'].get('equivalent', 0)} / missing {FS['summary']['classificationCounts'].get('missing', 0)} / mismatch {FS['summary']['classificationCounts'].get('mismatch', 0)} / unknown {FS['summary']['classificationCounts'].get('unknown', 0)} / not_applicable {FS['summary']['classificationCounts'].get('not_applicable', 0)}"],
    ["源数据规则", "128 = 91 field_validation + 37 field_condition；target bizDataRuleModels=[] ×5；公式 0；关系 0"],
    ["代码绑定", "91/91 mapping 解析成功；target 94 数据控件（91 字段 + 3 子表）全部命中；target attrs 86 + 8 子表列 = 94；target model properties 166"],
    ["重复名称", "仅离职交接：6 组重复（描述×4、交接人×6、办理人×2、扣款金额×3、金额×2、详述×2），源=目标；目标按唯一 code 绑定"],
    ["目标端额外属性", "15 个平台自动 _key/_q + 65 个系统属性（13/模型）；非源控件"],
]))
A("")
A("> 说明：target model properties 166 = 83 顶层字段 + 3 子表 + 15 自动辅助 + 65 系统属性（13×5）；8 个子表列属性位于子表 subSchema/attrs[subtable].columns，不在 bizproperty/list 扁平列表。")
A("")
A("### 3.1 逐属性检查矩阵（全部 112 实例；功能级 functionalChecks）")
A("")
crows = []
for key, n in checks.items():
    g, prop, cls = key.split("|")
    crows.append([g, prop, cls, n])
A(md_table(["group", "property", "classification", "count"], crows))
A("")
A("## 4. 缺陷清单（按严重度）")
A("")
A(md_table(["ID", "严重度", "分类", "缺陷", "影响计数"], [[d["id"], d["severity"], d["classification"], d["title"], str(d["count"])[:160]] for d in D]))
A("")
for d in D:
    A(f"### {d['id']} [{d['severity'].upper()}] {d['title']}")
    A("")
    A(f"- 分类：`{d['classification']}` ｜ 计数：{d['count']}")
    A(f"- 影响：{d['affected']}")
    A("- 证据：")
    for e in d["evidence"]:
        A(f"  - {e}")
    A(f"- 根因：{d['root_cause']}")
    A(f"- 通用修复：{d['fix']}")
    A("- 建议测试：")
    for t in d["tests"]:
        A(f"  - [ ] {t}")
    A("")
A("## 5. 已验证一致 / 非缺陷项")
A("")
A("- 91 个字段/列的 `required`（26 true）、`readOnly`（0 true）、`visible`（91 true）、`labelVisible`（91 true）全部与源一致；target 同时在 attr.required 与 options.requiredFormula / readonlyFormula 中一致编码。")
A("- 91 个字段/列的 `name` 一致（含 8 个子表列名），`controlType` 映射全部命中 IR 预期 form type + propertyType；其中 25 个变换型控件标为 equivalent（Money 7、Signature 1、Mobile 1、Employee 12、Department 4）。")
A("- 13 个选项控件的值/名称/顺序 13/13 一致（target codes 为 `<code>_optN` 生成；源 selectionId 未保留，见未验证缺口）。")
A("- 91 个默认值均为空（源 isDefault=false/content=null；target attr/prop defaultValue=''），非“丢失默认值”。")
A("- Date 格式 15/15 等价（yyyy-MM-dd→YYYY-MM-DD、yyyy-MM→YYYY-MM）；Text maxLength 29/29 一致（但这是回退默认值碰巧等于源 200，见 A1-D02）。")
A("- Placeholder：49 个空→空 exact；40 个空源→目标平台默认 '请输入' equivalent（平台默认，不是源配置）；2 个 Select '请选择' 保留在 prop.options.emptyValue → equivalent。")
A("- 顶层显示顺序：target draftViewJson 顶层顺序与源字段顺序 5/5 一致；子表按源位置插入（交接 s1,s2 在第 30 字段后、第 31 字段前；转正 s1 在第 06 字段后）；8 个子表列在 attrs[subtable].columns 内。")
A("- 代码绑定：91 个 source fieldId → 91 个唯一 target code → target attr/prop 全部解析；无未映射源数据控件、无未映射目标数据控件；IR formDraft（attrs/view）与 readback 5/5 完全一致，draft==published 5/5（existDraft=false，version=1，published=true）。")
A("- 非缺陷观察：目标 15 个自动 `_key`/`_q` 属性（11 个选项字段 + 4 个部门字段的平台辅助属性）；65 个系统属性；来源 mapping sourceResourceName 均与源字段名一致。")
A("- 非缺陷观察：onboard 的 layout 标题 '实习申请表' 与表单名 '实习/入职申请表'（源内部不一致）；目标使用表单名 → FORM_SETTINGS_DIFF layout_title mismatch 1，低风险，见 report.observations。")
A("")
A("## 6. 未验证缺口 / 诚实边界")
A("")
for u in UNVERIFIED:
    A(f"- {u}")
A("")
A("## 7. 复现")
A("")
A("在 `D:\\奥哲迁移\\自动化` 下运行（只读共享文件，只写 `migration-framework/closure/round3/agents/a1/`）：")
A("")
A("```")
A("python migration-framework/closure/round3/agents/a1/build_a1_audit.py   # RAW_PROPERTY_INVENTORY.json")
A("python migration-framework/closure/round3/agents/a1/build_a1_diff.py    # CONTROL_INSTANCE_PROPERTY_DIFF.json + _work/_state.json")
A("python migration-framework/closure/round3/agents/a1/build_a1_report.py  # FORM_SETTINGS_DIFF.json")
A("python migration-framework/closure/round3/agents/a1/build_a1_final.py   # report.json + DEFECTS_AND_TESTS.md")
A("```")
A("")
A("脚本不调用网络、CDP、平台 API，不写共享文件；目标侧唯一输入是 `RUN-20261220-HR-R3-BASELINE/readback_snapshot.json`。")
A("")
MD = "\n".join(lines) + "\n"
(OUT / "DEFECTS_AND_TESTS.md").write_text(MD, encoding="utf-8")
md_meta = {"path": rel(OUT / "DEFECTS_AND_TESTS.md"), "bytes": (OUT / "DEFECTS_AND_TESTS.md").stat().st_size, "sha256": sha(OUT / "DEFECTS_AND_TESTS.md")}

# ----- report.json -----
deliverables = {}
for fn in ["RAW_PROPERTY_INVENTORY.json", "CONTROL_INSTANCE_PROPERTY_DIFF.json", "FORM_SETTINGS_DIFF.json", "DEFECTS_AND_TESTS.md"]:
    deliverables[fn] = {"path": rel(OUT / fn), "bytes": (OUT / fn).stat().st_size, "sha256": sha(OUT / fn)}

report = {
    "schemaVersion": "1.0.0", "kind": "a1.controls.audit.report", "task": "R3-A1", "round": "ROUND3-LAYOUT-FULL-CLOSURE",
    "generatedAt": NOW, "agent": "a1-controls", "status": "complete", "readOnly": True,
    "scope": {"sourceApplicationId": SNAP["sourceApplication"]["sourceApplicationId"], "sourceApplicationName": SNAP["sourceApplication"]["name"],
              "sourceForms": 5, "sourceFields": 91, "topLevelFields": 83, "subtableColumns": 8, "subtables": 3,
              "paragraphControls": 18, "layoutContainers": 108, "previewTreeNodes": 220, "rawFieldLayoutEntries": 117,
              "rawOnlyInactiveFieldEntries": 5, "targetApplication": "hr_flow_mig_01 (hrv1)", "targetReadbackRun": "RUN-20261220-HR-R3-BASELINE"},
    "deliverables": deliverables,
    "evidence": {"sourceSnapshot": {"path": INV["evidence"]["sourceSnapshot"]["path"], "sha256": INV["evidence"]["sourceSnapshot"]["sha256"]},
                 "targetIr": {"path": INV["evidence"]["targetIr"]["path"], "sha256": INV["evidence"]["targetIr"]["sha256"]},
                 "targetReadback": {"path": INV["evidence"]["targetReadback"]["path"], "sha256": INV["evidence"]["targetReadback"]["sha256"], "capturedAt": DIFF["evidence"]["targetReadback"]["capturedAt"]},
                 "rawPerForm": "eteams-form-export/raw/forms/workflow/<formId>/{preview.json,fields.json,detail.json,baseInfo.json,_meta.json,checkNewForm.json}",
                 "normalizedPerForm": "eteams-form-export/normalized/forms/workflow/<formId>.json",
                 "sourceIrPerForm": "migration-framework/artifacts/source-ir/forms/workflow/<formId>.json",
                 "generatorScripts": ["build_a1_audit.py", "build_a1_diff.py", "build_a1_report.py", "build_a1_final.py"]},
    "inventory": INVS,
    "controlDiff": {"summary": {k: v for k, v in S.items() if k not in ("paragraphsMissing",)},
                    "functionalByClass": byclass,
                    "checks": checks,
                    "functionalCounts": func_counts,
                    "strictCounts": DIFF["summary"]["strictClassification"]},
    "formSettings": FS["summary"],
    "defects": [{"id": d["id"], "severity": d["severity"], "classification": d["classification"], "title": d["title"], "count": d["count"],
                 "rootCause": d["root_cause"], "fix": d["fix"], "tests": d["tests"], "evidence": d["evidence"]} for d in D],
    "defectCounts": {"total": len(D), "high": sum(1 for d in D if d["severity"] == "high"), "medium": sum(1 for d in D if d["severity"] == "medium"),
                     "low": sum(1 for d in D if d["severity"] == "low"), "info": sum(1 for d in D if d["severity"] == "info")},
    "topDefects": [d["id"] + " " + d["title"] for d in D if d["severity"] in ("high", "medium")],
    "observations": [
        {"id": "OBS-01", "note": "onboard layout title 实习申请表 (preview.formLayout.name) vs form name 实习/入职申请表 (preview.form.name, normalized.name, target name) — source-internal inconsistency; target follows form name; FORM_SETTINGS_DIFF layout_title mismatch 1."},
        {"id": "OBS-02", "note": "Target adds platform default placeholder '请输入' to 40 fields where source placeholder is empty; classified equivalent (not a source-config loss). 2 Selects '请选择' preserved as prop.options.emptyValue."},
        {"id": "OBS-03", "note": "Target generates 15 auxiliary properties (11 option <code>_key + 4 department <code>_q) not present in source or IR mapping; platform derived, not source controls."},
        {"id": "OBS-04", "note": "Target auto-creates one default print template per form while source templates=[]; classified equivalent platform default."},
        {"id": "OBS-05", "note": "Source option selectionId values are not persisted; target generated <code>_optN codes; value/name/order match."},
        {"id": "OBS-06", "note": "Stale onboard fields.json entries (5) belong to old layout ids; excluded from 91 active fields and reported explicitly."},
    ],
    "unverifiedGaps": UNVERIFIED,
    "method": {"classificationOrder": "mismatch>missing>unsupported>unknown>equivalent>exact_match>not_applicable",
               "binding": "source fieldId -> TARGET_APPLICATION_IR.mapping[sourceFieldId].targetResourceCode; subtable sourceSubTableId -> IR subtables[].code; never display name",
               "functional": "worst classification across data-contract checks", "strict": "worst incl layout-hint checks (size/titleLayout/column width)",
               "evidence": "frozen raw JSON + normalized form + SOURCE_APPLICATION_SNAPSHOT + TARGET_APPLICATION_IR + RUN-20261220-HR-R3-BASELINE readback (no live calls)"},
    "deliverableHashes": {"md": md_meta},
}
rp = OUT / "report.json"
rp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("report written", {"path": rel(rp), "bytes": rp.stat().st_size, "sha256": sha(rp)})
print("MD written", md_meta)
print("defectCounts", report["defectCounts"])
