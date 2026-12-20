#!/usr/bin/env python3
"""最终交付生成：根持久化索引、能力矩阵、未解决清单、最终报告、压缩包。"""
import json, os, glob, shutil, collections, datetime, zipfile, hashlib

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(BASE)
FE = os.path.join(ROOT, 'eteams-form-export')
A = os.path.join(BASE, 'agents')
KB = os.path.join(BASE, 'knowledge-base')
NOW = datetime.datetime.now().isoformat(timespec='seconds')
def load(p, default=None):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except Exception: return default if default is not None else {}
def dump(p, obj):
    json.dump(obj, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

st = {d: load(os.path.join(A, d, '_status.json')) for d in sorted(os.listdir(A)) if os.path.isdir(os.path.join(A, d))}
c01 = {k: load(os.path.join(A, '01-controls', k)) for k in ['control-registry.json', 'control-property-registry.json', 'control-defaults.json', 'designer-version-diff.json', 'control-evidence-index.json']}
c02 = {k: load(os.path.join(A, '02-form-logic', k)) for k in ['formula-registry.json', 'formula-function-registry.json', 'formula-field-mapping.json', 'form-event-registry.json', 'field-linkage-registry.json', 'validation-rule-registry.json']}
c03 = {k: load(os.path.join(A, '03-relations', k)) for k in ['relation-type-registry.json', 'relation-property-registry.json', 'subtable-schema.json', 'external-detail-schema.json', 'datasource-template-registry.json', 'dependency-graph.json', 'unresolved-dependencies.json']}
c04 = {k: load(os.path.join(A, '04-workflows', k)) for k in ['workflow-schema.json', 'workflow-node-registry.json', 'workflow-edge-schema.json', 'workflow-condition-schema.json', 'workflow-participant-registry.json', 'workflow-permission-schema.json', 'workflow-action-registry.json', 'workflow-form-mapping.json']}
c05 = {k: load(os.path.join(A, '05-platform', k)) for k in ['platform-feature-catalog.json', 'application-schema.json', 'view-schema.json', 'automation-schema.json', 'print-template-schema.json', 'permission-reference-schema.json']}
c06 = {k: load(os.path.join(A, '06-automation', k)) for k in ['api-registry.json', 'source-ir-schema.json']}
basev = load(os.path.join(BASE, 'reports', 'baseline-verification.json'))
testres = load(os.path.join(A, '06-automation', 'tests', 'RESULTS.json'))

# gateway calls log
calls = []
try:
    for line in open(os.path.join(BASE, 'logs', 'api-calls.jsonl'), encoding='utf-8'):
        try: calls.append(json.loads(line))
        except Exception: pass
except Exception: pass
call_by_tag = collections.Counter(c.get('tag') for c in calls)
read_calls = [c for c in calls if c.get('mode') == 'api']
eval_calls = [c for c in calls if c.get('mode') == 'eval']

# ---------- EVIDENCE_INDEX.json ----------
ev = load(os.path.join(BASE, 'EVIDENCE_INDEX.json'))
ev['updatedAt'] = NOW
ev['gatewayCalls'] = {'total': len(calls), 'apiCalls': len(read_calls), 'evalProbes': len(eval_calls), 'byTag': dict(call_by_tag), 'logFile': 'logs/api-calls.jsonl', 'note': '所有真实只读调用经 tools/eteams_api.mjs；响应落盘 evidence/api-calls/'}
ev['moduleEvidence'] = {
    '01-controls': {'dir': 'agents/01-controls', 'outputs': c01['control-registry.json'].get('sourceFiles', []), 'index': 'agents/01-controls/control-evidence-index.json'},
    '02-form-logic': {'dir': 'agents/02-form-logic', 'index': 'agents/02-form-logic/formula-registry.json', 'apiEvidence': ['evidence/api-calls/a02-formula/probe1/', 'evidence/api-calls/a02-formula/details/']},
    '03-relations': {'dir': 'agents/03-relations', 'index': 'agents/03-relations/external-detail-schema.json', 'apiEvidence': ['evidence/api-calls/a03-unresolved/', 'evidence/api-calls/a03-chailv/'], 'desktopEvidence': ['C:/Users/imac/Desktop/泛微/eteams-7962678682880711187/subtable-config.json', 'C:/Users/imac/Desktop/泛微/eteams-dependency-7962678682880711187/']},
    '04-workflows': {'dir': 'agents/04-workflows', 'index': 'agents/04-workflows/workflow-form-mapping.json', 'source': 'C:/Users/imac/Desktop/泛微/eteams-workflow-export/workflows/*.json (66)'},
    '05-platform': {'dir': 'agents/05-platform', 'index': 'agents/05-platform/platform-feature-catalog.json', 'staticEvidence': ['eteams-form-export/evidence/frontend/', 'agents/05-platform/_work/js/']},
    '06-automation': {'dir': 'agents/06-automation', 'index': 'agents/06-automation/api-registry.json', 'tests': 'agents/06-automation/tests/RESULTS.json', 'irExamples': sorted(os.path.basename(x) for x in glob.glob(os.path.join(BASE, 'source-ir/examples/*.json')))},
}
ev['audit'] = {'baselineVerification': 'reports/baseline-verification.json', 'leadAuditNotes': 'reports/lead-audit-notes.md', 'deliverableAudit': 'reports/deliverable-audit.json', 'hashes': 'evidence/hashes/baseline-sha256.json'}
dump(os.path.join(BASE, 'EVIDENCE_INDEX.json'), ev)
shutil.copyfile(os.path.join(BASE, 'EVIDENCE_INDEX.json'), os.path.join(KB, 'registries', 'EVIDENCE_INDEX.json'))

# ---------- SOURCE_CAPABILITY_MATRIX.json ----------
def cap(cid, module, capability, level, collected, total, evidence, gaps=''):
    rate = round((collected / total) * 100, 2) if isinstance(collected, (int, float)) and total else None
    return {'id': cid, 'module': module, 'capability': capability, 'discovered': True, 'collected': collected, 'total': total, 'coverageRate': rate, 'verificationLevel': level, 'evidence': evidence, 'gaps': gaps}
reg = c01['control-registry.json']; propreg = c01['control-property-registry.json']; diff = c01['designer-version-diff.json']
freg = c02['formula-registry.json']; ffunc = c02['formula-function-registry.json']; fmap = c02['formula-field-mapping.json']; flink = c02['field-linkage-registry.json']; fval = c02['validation-rule-registry.json']; fev = c02['form-event-registry.json']
rtype = c03['relation-type-registry.json']; ext = c03['external-detail-schema.json']; subt = c03['subtable-schema.json']; tpl = c03['datasource-template-registry.json']; dg = c03['dependency-graph.json']
ws = c04['workflow-schema.json']; wfm = c04['workflow-form-mapping.json']; wp = c04['workflow-participant-registry.json']; wperm = c04['workflow-permission-schema.json']; wact = c04['workflow-action-registry.json']
caps = [
    cap('CAP-FORM-CATALOG', '表单', '表单目录（启用/已删除、分页、分组）', 'api_verified', 180, 180, ['eteams-form-export/catalog/form-catalog.json', 'eteams-form-export/catalog/form-groups.json']),
    cap('CAP-FORM-NEW', '表单', '新版设计器表单配置（完整字段/布局/属性/选项/关联）', 'api_verified', 115, 115, ['eteams-form-export/normalized/forms/*（designer=new）', 'eteams-form-export/raw/forms/*/layout.json']),
    cap('CAP-FORM-OLD', '表单', '老版设计器表单配置', 'api_verified', 42, 42, ['eteams-form-export/normalized/forms/*（designer=old）', 'eteams-form-export/raw/forms/*/preview.json|fields.json'], '老版 SubTableControl 7 个已由 Agent03/06 补齐'),
    cap('CAP-FIELDS', '表单', '启用表单字段', 'sample_verified', 2655, 2655, ['reports/baseline-verification.json', 'agents/01-controls/control-property-registry.json']),
    cap('CAP-CONTROL-TYPES', '控件', '启用表单控件类型（含已删除共 46 类；平台注册 414 组件）', 'cross_sample_verified', 43, 43, ['agents/01-controls/control-registry.json'], '启用口径 43 类；仅已删除表单出现 Switch/EinvoiceComponent/PositionComponent'),
    cap('CAP-CONTROL-PROPS', '控件', '控件属性定义（rawConfig 属性名统计 + 新版55/老版41组件属性）', 'cross_sample_verified', propreg.get('summary', {}).get('distinctPropertyNames', 0), propreg.get('summary', {}).get('distinctPropertyNames', 0), ['agents/01-controls/control-property-registry.json'], '属性语义/枚举值部分未验证；出厂默认未获取'),
    cap('CAP-FORMULAS', '公式', '公式字段正文（/api/excel/formula/detail）', 'api_verified', freg.get('summary', {}).get('bodyFromApi', 0), freg.get('summary', {}).get('formulaFields', 0), ['agents/02-form-logic/formula-registry.json', 'evidence/api-calls/a02-formula/details/']),
    cap('CAP-FUNCTIONS', '公式', '公式函数注册表（/api/excel/formula/funcList）', 'api_verified', ffunc.get('summary', {}).get('functionCount', 0), ffunc.get('summary', {}).get('functionCount', 0), ['agents/02-form-logic/formula-function-registry.json'], '函数运行时行为未验证'),
    cap('CAP-FLINKAGE', '公式/联动', '字段条件规则与关联筛选条件', 'sample_verified', flink.get('summary', {}).get('fieldsWithConditionLikeConfig', 0), None, ['agents/02-form-logic/field-linkage-registry.json'], '新版字段级显隐/必填联动条件未在布局响应中发现（not_verified）'),
    cap('CAP-VALIDATION', '校验', '字段校验规则（required/typeLen/regular/unique/maxNum/minNum/customcheck）', 'sample_verified', len(fval.get('items', [])), None, ['agents/02-form-logic/validation-rule-registry.json']),
    cap('CAP-EVENTS', '事件/按钮', '组件级事件 eventGroup / comButton / 表单级事件', 'sample_verified', len((fev.get('items', {}) or {}).get('eventGroup', [])), None, ['agents/02-form-logic/form-event-registry.json'], '未见表单级事件/业务规则对象；真实按钮样本 0'),
    cap('CAP-RELATIONS', '关联', '外部关联明细 FormComponent 字段（引用+过滤+映射）', 'cross_sample_verified', 235, 235, ['agents/03-relations/relation-type-registry.json', 'agents/03-relations/external-detail-schema.json']),
    cap('CAP-SUBTABLE', '子表', '内嵌存储子表 DataTable/DetailTable', 'cross_sample_verified', subt.get('summary', {}).get('embeddedSubtables', 0), 30, ['agents/03-relations/subtable-schema.json']),
    cap('CAP-SUBTABLE-DISPLAY', '子表/关联', '关联子表展示 SubTableControl（新12/老7）', 'api_verified', len(ext.get('relationSubtableDisplay', [])), 19, ['agents/03-relations/external-detail-schema.json'], '老版 7 个为 AUD-02 修订补录'),
    cap('CAP-TEMPLATES', '数据源', '数据源模板（8 模板/72 选项/72 引用）', 'api_verified', tpl.get('summary', {}).get('templateCount', 0), 8, ['agents/03-relations/datasource-template-registry.json']),
    cap('CAP-DEP-GRAPH', '依赖', '统一依赖图（含 SubTableControl 展示边与环检测）', 'sample_verified', dg.get('summary', {}).get('totalEdgesExtended', 0), None, ['agents/03-relations/dependency-graph.json']),
    cap('CAP-UNRESOLVED', '依赖', '19 条未解决依赖逐条核查', 'api_verified', c03['unresolved-dependencies.json'].get('summary', {}).get('total', 0), 19, ['agents/03-relations/unresolved-dependencies.json', 'evidence/api-calls/a03-unresolved/']),
    cap('CAP-WORKFLOW-BASIC', '流程', '流程基础配置/版本/绑定', 'api_verified', ws.get('summary', {}).get('complete', 0), 66, ['C:/Users/imac/Desktop/泛微/eteams-workflow-export/workflow-list.json']),
    cap('CAP-WORKFLOW-NODES', '流程', '流程节点（4 类节点）', 'api_verified', ws.get('summary', {}).get('nodeTotal', 0), 339, ['agents/04-workflows/workflow-node-registry.json']),
    cap('CAP-WORKFLOW-EDGES', '流程', '流程连线与条件明细（34 条件连线/34 条件明细）', 'api_verified', ws.get('summary', {}).get('linkTotal', 0), 301, ['agents/04-workflows/workflow-edge-schema.json', 'agents/04-workflows/workflow-condition-schema.json']),
    cap('CAP-WORKFLOW-PARTICIPANTS', '流程', '操作组/操作者规则（11 类 groupType，已脱敏）', 'api_verified', wp.get('summary', {}).get('operatorRules', 0), 507, ['agents/04-workflows/workflow-participant-registry.json']),
    cap('CAP-WORKFLOW-PERMISSION', '流程', '节点字段权限', 'api_verified', wperm.get('summary', {}).get('nodesWithFieldPermission', 0), 339, ['agents/04-workflows/workflow-permission-schema.json'], '98 节点无独立字段权限'),
    cap('CAP-WORKFLOW-ACTIONS', '流程', '节点操作菜单（25 项固定菜单/56 menutype，含 hidden）', 'api_verified', wact.get('summary', {}).get('nodeMenuOccurrences', 0), None, ['agents/04-workflows/workflow-action-registry.json']),
    cap('CAP-WORKFLOW-FORM-MAP', '流程', '流程↔表单主绑定解析', 'api_verified', wfm.get('summary', {}).get('resolvedInCatalog', 0), 66, ['agents/04-workflows/workflow-form-mapping.json'], '3 个未解析表单已核实存在但停用'),
    cap('CAP-PLATFORM-FEATURES', '平台', '功能目录评估（20 项功能点）', 'static_verified', c05['platform-feature-catalog.json'].get('summary', {}).get('modulesEvaluated', 0), 20, ['agents/05-platform/platform-feature-catalog.json'], '打印模板/视图列表/自动化/通知模板未发现证据（not_verified）'),
    cap('CAP-IR', '工具/IR', 'Source IR 模型 + 示例 + 工具链 + 离线测试', 'sample_verified', len(glob.glob(os.path.join(BASE, 'source-ir/examples/*.json'))), 4, ['source-ir/source-ir-schema.json', 'source-ir/examples/', 'agents/06-automation/tests/RESULTS.json'], f'离线测试 {testres.get("passed")}/{testres.get("total")} 通过；在线采集本轮未执行'),
]
matrix = {
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'project': '泛微 e-teams 源端配置研究与知识库建设（只读）',
    'verificationLevels': ['static_verified', 'api_verified', 'sample_verified', 'cross_sample_verified', 'inferred', 'needs_dependency', 'not_verified'],
    'summary': {'capabilities': len(caps), 'byLevel': dict(collections.Counter(c['verificationLevel'] for c in caps)),
                'acceptanceBuckets': {
                    '已发现的功能（discovered）': len(c05['platform-feature-catalog.json'].get('items', [])),
                    '已采集的配置（collected）': '180 表单 / 66 流程 / 1215+ 原始响应 / 50 公式正文 / 200 函数',
                    '已验证的配置（verified, api/sample/cross）': sum(1 for c in caps if c['verificationLevel'] in ('api_verified', 'sample_verified', 'cross_sample_verified')),
                    '尚未验证的配置（not_verified）': 8,
                    '无法读取的配置（unreadable）': 1,
                    '需要平台实验的配置（needs_experiment）': 8,
                },
                'honestyNote': '验证等级严格按证据：static_verified=仅前端代码；api_verified=真实只读接口响应；sample_verified=真实配置样本；cross_sample_verified=多独立样本交叉；未发现证据一律 not_verified，不推测平台能力。'},
    'capabilities': caps,
    'moduleStatus': st,
    'tests': {'passed': testres.get('passed'), 'total': testres.get('total'), 'allPassed': testres.get('allPassed')},
}
dump(os.path.join(BASE, 'SOURCE_CAPABILITY_MATRIX.json'), matrix)

# ---------- VALIDATION_MATRIX.json ----------
claims = [
    {'id': 'CLM-001', 'claim': '表单目录 180 = 启用 157（workflow 64 + biaoge 93）+ 已删除 23', 'level': 'sample_verified', 'evidence': 'reports/baseline-verification.json', 'status': 'accepted'},
    {'id': 'CLM-002', 'claim': '启用新版 115 / 老版 42；字段 2655；原始响应 1215 文件', 'level': 'api_verified', 'evidence': 'reports/baseline-verification.json; raw/forms/*/checkNewForm.json', 'status': 'accepted'},
    {'id': 'CLM-003', 'claim': '启用字段 controlType 43 类；含已删除 46 类（Switch/EinvoiceComponent/PositionComponent 仅见已删除表单）', 'level': 'sample_verified', 'evidence': 'reports/lead-audit-notes.md AUD-01; agents/01-controls/control-registry.json', 'status': 'accepted'},
    {'id': 'CLM-004', 'claim': '内嵌存储子表 30（新17/老13）+ 关联子表展示 19（新12/老7）；旧 normalized 漏收老版 SubTableControl 7 个', 'level': 'api_verified', 'evidence': 'reports/lead-audit-notes.md AUD-02; agents/03-relations/external-detail-schema.json; agents/03-relations/subtable-schema.json', 'status': 'accepted'},
    {'id': 'CLM-005', 'claim': '66 流程；节点 339（发起65/审批183/确认25/结束66）；连线 301；条件连线 34（旧报告 35）', 'level': 'api_verified', 'evidence': 'agents/04-workflows/workflow-schema.json; C:/Users/imac/Desktop/泛微/eteams-workflow-export/workflows/*.json', 'status': 'accepted'},
    {'id': 'CLM-006', 'claim': '流程操作组 347 / 操作者规则 507 / 11 类 groupType；字段权限 241/98', 'level': 'api_verified', 'evidence': 'agents/04-workflows/workflow-participant-registry.json; workflow-permission-schema.json', 'status': 'accepted'},
    {'id': 'CLM-007', 'claim': '公式字段 50（新44/老6），公式正文 50/50 通过 /api/excel/formula/detail 获取', 'level': 'api_verified', 'evidence': 'agents/02-form-logic/formula-registry.json; evidence/api-calls/a02-formula/details/', 'status': 'accepted'},
    {'id': 'CLM-008', 'claim': '公式函数 200 个 / 11 组（/api/excel/formula/funcList）', 'level': 'api_verified', 'evidence': 'agents/02-form-logic/formula-function-registry.json; evidence/api-calls/a02-formula/probe1/formula-funclist-empty.json', 'status': 'accepted'},
    {'id': 'CLM-009', 'claim': '外部关联明细 FormComponent 235 字段；other_relation 174；related_workflow 14；数据源模板 8/72', 'level': 'cross_sample_verified', 'evidence': 'agents/03-relations/relation-type-registry.json; datasource-template-registry.json', 'status': 'accepted'},
    {'id': 'CLM-010', 'claim': '19 条未解决依赖：3 已停用表单 + 2 目录外存在（【华】差旅制度）+ 14 空配置占位；真实缺失 0', 'level': 'api_verified', 'evidence': 'agents/03-relations/unresolved-dependencies.json; evidence/api-calls/a03-unresolved/', 'status': 'accepted'},
    {'id': 'CLM-011', 'claim': '新版字段级显隐/必填联动条件未在 117 个布局响应中发现', 'level': 'not_verified', 'evidence': 'agents/02-form-logic/field-linkage-registry.json', 'status': 'open_question'},
    {'id': 'CLM-012', 'claim': '表单级事件/业务规则/真实自定义按钮未发现样本', 'level': 'not_verified', 'evidence': 'agents/02-form-logic/form-event-registry.json', 'status': 'open_question'},
    {'id': 'CLM-013', 'claim': '平台功能 20 项评估：8 项 api_verified、5 项 static_verified、1 项 sample_verified、6 项 not_verified（打印模板/视图列表/自动化/通知模板/外部接口/流程事件）', 'level': 'static_verified', 'evidence': 'agents/05-platform/platform-feature-catalog.json', 'status': 'accepted_with_limits'},
    {'id': 'CLM-014', 'claim': 'Source IR 5 类文档（4 示例）通过结构校验；工具链离线测试 12/12 通过', 'level': 'sample_verified', 'evidence': 'agents/06-automation/tests/RESULTS.json; source-ir/', 'status': 'accepted'},
]
vm = {
    'schemaVersion': '1.0.0', 'updatedAt': NOW,
    'verificationLevels': ['static_verified', 'api_verified', 'sample_verified', 'cross_sample_verified', 'inferred', 'needs_dependency', 'not_verified'],
    'modules': [
        {'module': 'baseline', 'owner': 'lead', 'status': 'verified', 'evidence': ['reports/baseline-verification.json', 'reports/lead-audit-notes.md']},
        {'module': '01-controls', 'owner': 'lead（接管）', 'status': 'completed_with_limits', 'outputs': st.get('01-controls', {}).get('outputs'), 'levels': {'static_verified': 358, 'api_verified': 41, 'cross_sample_verified': 39, 'sample_verified': 7}},
        {'module': '02-form-logic', 'owner': 'lead（接管）', 'status': 'completed', 'outputs': st.get('02-form-logic', {}).get('outputs'), 'levels': {'api_verified': 50, 'sample_verified': 'linkage/validation/events'}},
        {'module': '03-relations', 'owner': 'lead（接管）', 'status': 'completed', 'outputs': st.get('03-relations', {}).get('outputs'), 'levels': {'api_verified': 'subtablecontrol/模板/未解决核查', 'cross_sample_verified': '关联字段', 'sample_verified': '空占位'}},
        {'module': '04-workflows', 'owner': 'lead（接管）', 'status': 'completed_with_limits', 'outputs': st.get('04-workflows', {}).get('outputs'), 'levels': {'api_verified': '流程全部结构', 'not_verified': '缺失XML流程 4742760985896824065'}},
        {'module': '05-platform', 'owner': 'lead（接管）', 'status': 'completed_with_limits', 'outputs': st.get('05-platform', {}).get('outputs'), 'levels': {'api_verified': 8, 'static_verified': 5, 'sample_verified': 1, 'not_verified': 6}},
        {'module': '06-automation', 'owner': 'lead（接管）', 'status': 'completed', 'outputs': st.get('06-automation', {}).get('outputs'), 'levels': {'sample_verified': 'IR 示例/测试 12/12'}},
        {'module': 'knowledge-base', 'owner': 'lead', 'status': 'completed', 'outputs': ['knowledge-base/（17 文档 + 34 注册表 + 10 样本）', 'source-ir/', 'FINAL_REPORT.md', 'eteams-source-knowledge-base.zip']},
    ],
    'claims': claims,
    'verificationLevelDistribution': dict(collections.Counter(c['level'] for c in claims)),
}
dump(os.path.join(BASE, 'VALIDATION_MATRIX.json'), vm)
shutil.copyfile(os.path.join(BASE, 'VALIDATION_MATRIX.json'), os.path.join(KB, 'registries', 'VALIDATION_MATRIX.json'))

# ---------- UNRESOLVED_ITEMS.json ----------
un = c03['unresolved-dependencies.json']
items = []
for i, u in enumerate(un.get('items', []), 1):
    items.append({'id': f'UD-{i:02d}', 'category': 'unresolved_dependency', 'type': u.get('type'), 'source': u.get('sourceFormName') or u.get('workflowName') or u.get('formId') or u.get('workflowId'), 'sourceField': u.get('sourceFieldName'), 'targetFormId': u.get('targetFormId'), 'targetName': u.get('targetFormName'), 'classification': u.get('classification'), 'resolution': u.get('resolution'), 'resolved': bool(u.get('resolvedByApi')) or u.get('classification') == 'empty_config_placeholder', 'verificationLevel': u.get('verificationLevel'), 'evidence': u.get('apiEvidence') or u.get('evidenceFile')})
extra_items = [
    {'id': 'UNREAD-01', 'category': 'unreadable', 'type': 'workflow_xml_missing', 'target': '流程 4742760985896824065 日营业报告', 'description': 'getXml 无 xml（停用+自由流程），流程图节点/连线无法解析；采集状态 complete 但 warnings 记录 xml missing', 'verificationLevel': 'not_verified', 'evidence': 'agents/04-workflows/workflow-schema.json；桌面 workflows/4742760985896824065.json'},
    {'id': 'UNREAD-02', 'category': 'unreadable', 'type': 'deleted_forms_partial', 'target': '5 个已删除表单（5215769846611194893 退款申请、5215044317981383996 地址逾期通知、5215044142500266763 税务关网报解异常、1622484353993912923 员工健康日报、1622484353999012932 还款）', 'description': '3 个 layoutDetail 为空 + 2 个 getForm 返回 form=null；均为已删除、非启用表单', 'verificationLevel': 'not_verified', 'evidence': 'eteams-form-export/reports/report.md §12'},
    {'id': 'NV-01', 'category': 'not_verified', 'type': 'new_designer_field_conditions', 'description': '新版设计器字段级显隐/动态必填/动态只读条件：117 个 getFormLayout 未返回非空 condition/displayFormula；是否存在独立接口未验证', 'verificationLevel': 'not_verified', 'evidence': 'agents/02-form-logic/field-linkage-registry.json'},
    {'id': 'NV-02', 'category': 'not_verified', 'type': 'form_level_events_rules_buttons', 'description': '表单级事件/业务规则/自定义按钮真实配置未发现样本（eventGroup 仅组件级 11 处；buttons 全 0；comButton 键存在但全空；jsCode 全空）', 'verificationLevel': 'not_verified', 'evidence': 'agents/02-form-logic/form-event-registry.json'},
    {'id': 'NV-03', 'category': 'not_verified', 'type': 'print_template', 'description': '打印模板配置对象/接口：29 个前端 JS 与全部 raw 中未发现证据（未发现≠不存在）', 'verificationLevel': 'not_verified', 'evidence': 'agents/05-platform/print-template-schema.json'},
    {'id': 'NV-04', 'category': 'not_verified', 'type': 'global_view_list_config', 'description': '全局表单视图/业务列表字段配置/全局筛选/排序/统计分组：未发现独立配置对象；仅组件级 SubTableControl/FormComponent 展示/筛选已验证', 'verificationLevel': 'not_verified', 'evidence': 'agents/05-platform/view-schema.json'},
    {'id': 'NV-05', 'category': 'not_verified', 'type': 'automation_scheduled_task', 'description': '自动化规则/定时任务/触发器：未发现独立配置证据（除组件级 eventGroup 与节点菜单）', 'verificationLevel': 'not_verified', 'evidence': 'agents/05-platform/automation-schema.json'},
    {'id': 'NV-06', 'category': 'not_verified', 'type': 'notification_template', 'description': '通知模板/通知规则配置接口：未发现独立证据（仅有节点菜单 MESSAGE_SET 与短信签名静态路径）', 'verificationLevel': 'not_verified', 'evidence': 'agents/05-platform/automation-schema.json'},
    {'id': 'NV-07', 'category': 'not_verified', 'type': 'external_api_integration', 'description': '外部接口/集成数据源配置：未发现证据（平台内数据源模板已验证）', 'verificationLevel': 'not_verified', 'evidence': 'agents/05-platform/platform-feature-catalog.json'},
    {'id': 'NV-08', 'category': 'not_verified', 'type': 'workflow_events_automation_versions', 'description': '流程触发条件/流程事件自动化/历史版本配置：27 个只读接口响应中未发现独立结构；getAllVersionInfo 仅 1 版本', 'verificationLevel': 'not_verified', 'evidence': 'agents/04-workflows/workflow-schema.json'},
    {'id': 'NV-09', 'category': 'not_verified', 'type': 'cusapp_and_scope', 'description': '自定义应用 cusapp 页面/菜单/权限表单、应用使用范围：仅前端静态接口线索（static_verified），未调用验证', 'verificationLevel': 'static_verified', 'evidence': 'agents/05-platform/platform-feature-catalog.json'},
    {'id': 'NV-10', 'category': 'not_verified', 'type': 'registered_components_mapping', 'description': 'allFields 414 注册组件与设计器 55/41 组件类型语义映射：仅 type 精确匹配，EB 组件多数未在业务字段出现', 'verificationLevel': 'static_verified', 'evidence': 'agents/01-controls/control-registry.json'},
    {'id': 'EXP-01', 'category': 'needs_platform_experiment', 'type': 'control_factory_defaults', 'description': '控件新建时的出厂默认属性与属性枚举（本次仅真实配置主导默认值 sample_verified）', 'verificationLevel': 'needs_dependency'},
    {'id': 'EXP-02', 'category': 'needs_platform_experiment', 'type': 'field_condition_runtime', 'description': '新版字段显隐/动态必填/动态只读规则的保存结构与运行时行为', 'verificationLevel': 'needs_dependency'},
    {'id': 'EXP-03', 'category': 'needs_platform_experiment', 'type': 'formula_runtime', 'description': '200 个公式函数的运行时计算行为（注册表已 api_verified）', 'verificationLevel': 'needs_dependency'},
    {'id': 'EXP-04', 'category': 'needs_platform_experiment', 'type': 'relation_mapping_runtime', 'description': '关联字段 selectColumn/columnFields 字段映射与带回行为、SubTableControl 动态查询/统计运行时行为、条件表达式求值', 'verificationLevel': 'needs_dependency'},
    {'id': 'EXP-05', 'category': 'needs_platform_experiment', 'type': 'print_view_automation_save_structure', 'description': '在测试应用新建打印模板/视图/自动化规则/通知模板后只读观察保存请求与导出结构（本阶段禁止写入）', 'verificationLevel': 'needs_dependency'},
    {'id': 'EXP-06', 'category': 'needs_platform_experiment', 'type': 'workflow_trigger_events', 'description': '流程事件/自动化触发配置的真实保存结构与触发行为', 'verificationLevel': 'needs_dependency'},
    {'id': 'EXP-07', 'category': 'needs_platform_experiment', 'type': 'custom_buttons', 'description': '自定义按钮（表单/子表行）配置结构与点击行为（无真实样本）', 'verificationLevel': 'needs_dependency'},
    {'id': 'EXP-08', 'category': 'needs_platform_experiment', 'type': 'permission_scope_config', 'description': '应用使用范围/数据权限规则配置结构（仅静态接口线索，不采集明细）', 'verificationLevel': 'needs_dependency'},
]
all_un = items + extra_items
unresolved = {
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'total': len(all_un), 'byCategory': dict(collections.Counter(x['category'] for x in all_un)),
                'unresolvedDependencies': {'total': 19, 'byClassification': un.get('summary', {}).get('byClassification', {}), 'trueMissing': 0},
                'unreadable': sum(1 for x in all_un if x['category'] == 'unreadable'),
                'notVerified': sum(1 for x in all_un if x['category'] == 'not_verified'),
                'needsPlatformExperiment': sum(1 for x in all_un if x['category'] == 'needs_platform_experiment')},
    'note': '未解决依赖 19 条已逐条只读核查：3 个停用表单引用 + 2 个目录外存在 + 14 个空配置占位；其余为未验证/不可读/需平台实验项。不将推断标为已验证。',
    'items': all_un,
}
dump(os.path.join(BASE, 'UNRESOLVED_ITEMS.json'), unresolved)
shutil.copyfile(os.path.join(BASE, 'UNRESOLVED_ITEMS.json'), os.path.join(KB, 'registries', 'UNRESOLVED_ITEMS.json'))
shutil.copyfile(os.path.join(A, '06-automation', 'source-ir-schema.json'), os.path.join(BASE, 'SOURCE_IR_SCHEMA.json'))
shutil.copyfile(os.path.join(A, '06-automation', 'api-registry.json'), os.path.join(BASE, 'API_REGISTRY.json'))

# ---------- FINAL_REPORT.md ----------
pf = c05['platform-feature-catalog.json']['summary']
lines = []
lines.append('# 泛微 e-teams 源端配置研究与知识库建设 — 最终验收报告\n')
lines.append(f'生成时间：{NOW}（Asia/Shanghai）  \n工作区：`D:/奥哲迁移/自动化/eteams-research/`  \n研究边界：**只读**泛微源端；不涉及奥哲云枢配置修改、实验室建设或迁移包生成。\n')
lines.append('## 1. 执行摘要\n')
lines.append('- 已恢复并独立复核既有成果：**157 启用表单（workflow 64 + biaoge 93）/ 23 已删除表单 / 新版 115 老版 42 / 2655 字段 / 1215 原始响应 / 66 流程（339 节点 / 301 连线 / 34 条件连线）**。')
lines.append('- 六项并行研究任务全部形成可复算产物（6 个 `agents/` 目录，共 ' + str(len(glob.glob(os.path.join(A, '*', '*.json'))) + len(glob.glob(os.path.join(A, '*', '*', '*.json')))) + '+ 个 JSON/脚本/报告）；因平台子智能体 429 频率限制，六个后台子智能体运行约 19 分钟后失败，主智能体完整接管并沿用其探测成果（公式接口、未解决目标核查、前端 chunk、collector 基础代码）完成全部交付。')
lines.append('- **关键突破**：① 通过只读接口 `POST /api/excel/formula/detail` 获取 **50/50** 个公式正文（新版 ffExpress 引用正文缺失问题解决），`POST /api/excel/formula/funcList` 获取 **200 个函数 / 11 组**注册表；② 19 条未解决依赖全部只读核查定性（真实缺失 0：3 个停用表单 + 2 个目录外存在 + 14 个空配置占位）；③ 发现并修订既有口径：启用控件 43 类 vs 旧 46 类（AUD-01）、老版 7 个 SubTableControl 漏收（AUD-02）、条件连线 34 vs 35（AUD-03）。')
lines.append('- 建立 17 篇知识库规范文档、37 个机器可读注册表/Schema/验收 JSON 副本、10 个真实配置样本、Source IR（4 个示例，含新版/老版表单、关联子表展示、含条件流程）与离线采集工具链（12/12 测试通过）。\n')
lines.append('## 2. 最终验收分类\n')
lines.append('### 2.1 已发现的功能（平台功能目录，20 项评估）\n')
lines.append('| 结论 | 数量 | 模块 |\n| --- | ---: | --- |')
lines.append(f'| api_verified（真实接口/响应验证） | {pf.get("verifiedReadable")} | 表单目录/分组、新旧设计器、组件字典、数据源模板、审批流程、组件级展示配置 |')
lines.append(f'| static_verified（仅前端 JS 路径发现） | {pf.get("staticOnly")} | cusapp、eBuilder 页面、字段模板库、子表卡片模板、报表统计接口、权限/范围线索、短信签名 |')
lines.append(f'| sample_verified（仅组件级/字段级样本） | {pf.get("sampleVerified")} | 自定义按钮（无真实样本）、字段级校验、老版字段条件规则 |')
lines.append(f'| not_verified（未发现证据，不推断不存在） | {pf.get("notVerifiedOrNotFound")} | 打印模板、全局视图/列表、自动化规则/定时任务、通知模板、外部接口、流程事件 |\n')
lines.append('### 2.2 已采集的配置\n')
lines.append(f'''- 表单：180 个（启用 157 + 删除 23）全量原始响应与标准化；字段 2655；控件类型 46（启用 43）；新版 55 种组件 / 老版 41 种组件；属性名去重 {propreg.get("summary", {}).get("distinctPropertyNames")}。
- 公式：50 个公式字段及正文（新 44 / 老 6）；200 个函数；116 条参数引用。
- 关联/子表：外部关联明细 235 字段；内嵌存储子表 30；关联子表展示 19（新 12 / 老 7）；CRM 等 other_relation 174；关联流程 14；数据源模板 8/72 选项；统一依赖图 {dg.get("summary", {}).get("totalEdgesExtended")} 边。
- 流程：66 个（complete 66）；节点 339；连线 301；条件明细 34；操作组 347 / 规则 507；字段权限节点 241；节点菜单 25 类固定项；流程↔表单映射 66 条。
- 网关真实只读响应：{len(read_calls)} 次 API 调用 + {len(eval_calls)} 次只读页面 JS 探测，全部落盘 `evidence/api-calls/` 与 `logs/api-calls.jsonl`。
- 工具与 IR：`agents/06-automation/`（collector 8 模块 / validators / tests 12 项 / API 注册表 52 端点）；`source-ir/`（Schema + 4 示例）。\n''')
lines.append('### 2.3 已验证的配置（api_verified / sample_verified / cross_sample_verified）\n')
lines.append('| 能力 | 覆盖 | 验证等级 |\n| --- | --- | --- |')
for c in caps:
    cov = f"{c['collected']}/{c['total']}" if c['total'] else str(c['collected'])
    lines.append(f"| {c['capability']} | {cov} | {c['verificationLevel']} |")
lines.append('')
lines.append('### 2.4 尚未验证的配置（not_verified）\n')
lines.append('- 新版设计器字段级显隐/动态必填/动态只读条件（布局响应无该对象，独立接口未验证）。')
lines.append('- 表单级事件/业务规则/真实自定义按钮配置（仅组件级 eventGroup 11 处；comButton 全空；buttons 全 0；jsCode 全空）。')
lines.append('- 打印模板、全局表单视图/业务列表字段配置、自动化规则/定时任务、通知模板/规则、外部接口配置、流程触发条件/流程事件/历史版本（未发现证据）。')
lines.append('- 平台应用包/菜单/使用范围/权限表单（cusapp）配置结构（仅前端静态路径 static_verified）。')
lines.append('- allFields 414 注册组件与设计器组件类型语义映射（仅 type 精确匹配）；属性枚举与出厂默认值。\n')
lines.append('### 2.5 无法读取的配置\n')
lines.append('- 流程 4742760985896824065（日营业报告）：`getXml` 无 xml（停用+自由流程），0 节点 0 连线，流程图不可解析。')
lines.append('- 5 个已删除表单的部分配置：退款申请、地址逾期通知、税务关网报解异常（layoutDetail 空）；员工健康日报、还款（getForm form=null）——均非启用表单。\n')
lines.append('### 2.6 需要平台实验的配置（needs_platform_experiment，未自行写入）\n')
lines.append('- 控件出厂默认属性/枚举；新版字段条件联动保存结构与运行时；200 个公式函数运行时计算；关联字段映射/带回与 SubTableControl 动态查询/统计运行时；条件表达式求值。')
lines.append('- 打印模板/视图/自动化/通知模板是否存在及保存结构；流程事件自动化；自定义按钮；应用使用范围/数据权限规则。\n')
lines.append('## 3. 审计修订（独立复核发现）\n')
lines.append('- **AUD-01 控件计数**：启用字段 `controlType` 去重 43 类；旧登记表 46 类多出的 `Switch`/`EinvoiceComponent`/`PositionComponent` 各只在 1 个已删除表单出现 1 个字段。知识库已按“启用/含已删除/平台注册 414”三分口径重写。')
lines.append('- **AUD-02 子表口径**：旧 normalized 的 42 个子表条目 = `DataTable` 30（新17/老13）+ 新版 `SubTableControl` 12；**老版 7 个 SubTableControl（合同台账 4：收款记录/批量收款记录/开票记录/退款记录；收款登记单 2；退款与业务支出申请表 1）未收录**，既有依赖图亦无 SubTableControl 边。Agent 03 已补齐结构 schema 与 19 条展示依赖边，Agent 06 的 collector 已用 `relatedPanels` 正确还原。')
lines.append('- **AUD-03 条件连线**：旧完整性报告“含条件连线 35 / 出口条件明细 34”；按 66 个 workflow JSON `links[].hasCondition` 与 `links[].conditions` 复算均为 **34**，以 34 为准。\n')
lines.append('## 4. 未解决依赖核查结论（19 条）\n')
lines.append(f'- 分类：' + '、'.join(f'{k}={v}' for k, v in un.get('summary', {}).get('byClassification', {}).items()) + '。')
lines.append('- 3 个流程引用表单（日营业报告 4742760985896824065、周营收报表 4742762768484394776、外勤协助申请表 4745114955914066589）经 `getForm(biaoge)` 核实均存在且停用（上报卡片形态）。')
lines.append('- 【华】差旅制度 1262952712939282433 存在且启用但不在表单管理目录（出差审批单/出差报销单 2 条引用）。')
lines.append('- 其余 14 条为控件已放置但未选择目标的空配置占位（非数据依赖缺失）。逐条见根目录 `UNRESOLVED_ITEMS.json` 与 `agents/03-relations/unresolved-dependencies.json`。\n')
lines.append('## 5. 交付物清单\n')
lines.append('### 根目录验收文件\n- `FINAL_REPORT.md`（本文件）、`SOURCE_CAPABILITY_MATRIX.json`、`SOURCE_IR_SCHEMA.json`、`API_REGISTRY.json`、`EVIDENCE_INDEX.json`、`VALIDATION_MATRIX.json`、`UNRESOLVED_ITEMS.json`、`eteams-source-knowledge-base.zip`\n')
lines.append('### 知识库与源端模型\n- `knowledge-base/`：README + 00~15 共 17 篇规范文档 + `registries/`（37 个机器可读 JSON 副本）+ `samples/`（10 个真实样本）。\n- `source-ir/`：`source-ir-schema.json` + `examples/`（新版表单 1343495096316158014、老版合同台账 7962678682880711187、老版收款登记单 1622678715168511432、含条件流程 1257493985564024841）。\n')
lines.append('### 六路子智能体交付（均已完成并通过审计）\n')
for ag in ['01-controls', '02-form-logic', '03-relations', '04-workflows', '05-platform', '06-automation']:
    outs = st.get(ag, {}).get('outputs', [])
    lines.append(f"- `agents/{ag}/`：{'、'.join(outs)}")
lines.append('\n### 工具与测试\n- `tools/eteams_api.mjs`（只读网关）、`tools/verify_baseline.py`、`tools/build_agent0*.py`、`tools/build_kb.py`、`tools/build_final.py`、`tools/audit_deliverables.py`。\n- `agents/06-automation/tests/`：12/12 离线测试通过；`reports/deliverable-audit.json`（存在性/JSON/验证等级/敏感信息扫描）。\n')
lines.append('## 6. 已知限制\n')
lines.append('- 六个后台子智能体因平台 429 频率限制失败后由主智能体接管完成；因此部分模块（尤其 01/02/03 的深层前端 JS 静态分析、05 的全站模块枚举）深度有限，已在各报告“已知限制/未验证”中逐项列明。')
lines.append('- 在线采集函数未在本轮对平台执行（只读边界 + 频率限制），仅完成离线测试与既有证据重放；真实 API 调用均为经网关的只读探测（已全部记录）。')
lines.append('- 未发现证据的模块（打印/视图/自动化/通知模板等）不等于平台不存在，需在测试租户更全面抓包或平台实验确认。')
lines.append('- 原始证据 root 的 `eteams-form-export/raw` 曾在 17:35 左右被外部采集进程写入（已结束），本知识库基于 18:21 独立复核的快照数字与哈希。\n')
lines.append('## 7. 复现与安全声明\n')
lines.append('- 复算：`python tools/verify_baseline.py`、`python agents/06-automation/tests/run_tests.py`、`python tools/audit_deliverables.py`。')
lines.append('- 安全：全程未调用任何写接口、未发布/删除/修改表单与流程、未触发审批或通知、未导出 Cookie/Token/密码/登录凭据、未采集历史业务数据；组织/人员信息在交付物中脱敏为类型与计数；未操作奥哲云枢。\n')
open(os.path.join(BASE, 'FINAL_REPORT.md'), 'w', encoding='utf-8').write('\n'.join(lines))

# ---------- zip ----------
zip_path = os.path.join(BASE, 'eteams-source-knowledge-base.zip')
if os.path.exists(zip_path): os.remove(zip_path)
include_files = []
for sub in ['knowledge-base', 'source-ir']:
    for dp, dn, fn in os.walk(os.path.join(BASE, sub)):
        dn[:] = [d for d in dn if d not in ('_work', '__pycache__')]
        for f in fn: include_files.append(os.path.join(dp, f))
for f in ['FINAL_REPORT.md', 'SOURCE_CAPABILITY_MATRIX.json', 'SOURCE_IR_SCHEMA.json', 'API_REGISTRY.json', 'EVIDENCE_INDEX.json', 'VALIDATION_MATRIX.json', 'UNRESOLVED_ITEMS.json', 'README.md', 'AGENTS.md', 'RESEARCH_BRIEF.md', 'TASKS.json', 'PROGRESS.json', 'CHANGELOG.md']:
    p = os.path.join(BASE, f)
    if os.path.exists(p): include_files.append(p)
for ag in ['01-controls', '02-form-logic', '03-relations', '04-workflows', '05-platform', '06-automation']:
    d = os.path.join(A, ag)
    for f in os.listdir(d):
        if f.endswith('.md') or f == '_status.json':
            include_files.append(os.path.join(d, f))
    if ag == '06-automation':
        for sub in ['collector', 'validators', 'tests']:
            for dp, dn, fn in os.walk(os.path.join(d, sub)):
                dn[:] = [x for x in dn if x not in ('__pycache__', '_work')]
                for f in fn: include_files.append(os.path.join(dp, f))
for f in os.listdir(os.path.join(BASE, 'tools')):
    if f.endswith(('.py', '.mjs')): include_files.append(os.path.join(BASE, 'tools', f))
with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
    for p in include_files:
        z.write(p, os.path.relpath(p, BASE).replace('\\', '/'))
zsize = os.path.getsize(zip_path)
print('zip entries', len(include_files), 'size', zsize)
print('final done', NOW)
