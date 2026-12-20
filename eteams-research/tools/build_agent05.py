#!/usr/bin/env python3
"""Agent 05 交付物生成：其他平台配置模块功能目录与结构定义（只读、只写实证）。"""
import json, os, glob, re, collections, datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(BASE)
FE = os.path.join(ROOT, 'eteams-form-export')
OUT = os.path.join(BASE, 'agents', '05-platform')
os.makedirs(OUT, exist_ok=True)
NOW = datetime.datetime.now().isoformat(timespec='seconds')
def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)

# scan frontend JS for endpoints & keywords
js_files = glob.glob(os.path.join(FE, 'evidence/frontend/**/*.js'), recursive=True) + glob.glob(os.path.join(BASE, 'agents/05-platform/_work/js/*.js'))
api_re = re.compile(r'["\'](/api/[A-Za-z0-9_/\-\.\{\}]+)["\']')
api_hits = collections.defaultdict(lambda: {'count': 0, 'files': set()})
kw_map = {'打印': 'print', '视图': 'view', '列表字段': 'list', '筛选': 'filter', '排序': 'sort', '统计': 'stat', '仪表盘': 'dashboard', '报表': 'report', '自动化': 'automation', '定时任务': 'scheduled', '通知': 'notify', '消息': 'notify', '数据权限': 'permission', '使用范围': 'scope', '自定义按钮': 'button'}
kw_hits = collections.Counter()
for f in js_files:
    try: t = open(f, encoding='utf-8', errors='ignore').read()
    except Exception: continue
    for m in api_re.findall(t):
        api_hits[m]['count'] += 1; api_hits[m]['files'].add(os.path.relpath(f, BASE).replace('\\', '/'))
    for w, k in kw_map.items():
        c = t.count(w)
        if c: kw_hits[k] += c
apis = [{'path': k, 'occurrences': v['count'], 'files': sorted(v['files'])[:4]} for k, v in sorted(api_hits.items(), key=lambda kv: -kv[1]['count']) if k != '/api/bs/']
def find_api(sub):
    return [a for a in apis if sub in a['path']]

fe_js = [os.path.relpath(p, BASE).replace('\\', '/') for p in js_files]

# ---------- feature catalog ----------
features = [
    {'id': 'F-APP-GROUP', 'module': '应用及分组', 'feature': '表单管理模块划分（workflow / biaoge）与表单分组', 'exists': True, 'verification': 'api_verified', 'apis': ['POST /api/workflow/core/form/formmanage/getFormCategories', 'POST /api/formdatareport/form/formmanage/getFormCategories'], 'evidence': ['eteams-form-export/catalog/form-groups.json', 'eteams-form-export/raw/catalog/*_form_categories.json'], 'struct': 'groups: {workflow: 3 分组（另有未分组），biaoge: 4 分组（另有未分组）；groupId/name/sort/formCount', 'limits': '应用包/应用菜单级配置（如 cusapp）未读取，仅验证表单模块级分组'},
    {'id': 'F-FORM-CATALOG', 'module': '表单目录', 'feature': '启用/已删除表单全量目录与分页', 'exists': True, 'verification': 'api_verified', 'apis': ['POST /api/{module}/form/formmanage/getFormPage'], 'evidence': ['eteams-form-export/catalog/form-catalog.json'], 'struct': '180 条（启用157+删除23）；pageNo/pageSize/formSearchEntity.module',
     'limits': '分页参数 pageSize=200 可一次取全'},
    {'id': 'F-FORM-DESIGNER', 'module': '表单设计器', 'feature': '新旧版设计器配置（字段/布局/控件属性/公式引用/关联/子表）', 'exists': True, 'verification': 'api_verified', 'apis': ['POST /api/{module}/form/core/checkNewForm', 'GET /api/{workflow|formdatareport}/form/builder/getFormLayout', 'POST /api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner', 'POST /api/{module}/form/old/findPreviewFrom', 'POST /api/{module}/form/old/findFieldLayoutList'], 'evidence': ['eteams-form-export/normalized/forms/', 'eteams-form-export/raw/forms/'], 'struct': '见 03-DESIGNER-SPEC / 04-CONTROL-SPEC', 'limits': '新版字段级显隐条件未在布局响应中发现'},
    {'id': 'F-FORM-DICT', 'module': '表单设计器', 'feature': '组件/字段字典与系统字段', 'exists': True, 'verification': 'api_verified', 'apis': ['POST /api/form/local/formComponent', 'POST /api/{module}/form/field/manage/list/all/fields', 'POST /api/{module}/business/listBusinessField', 'GET /api/ebuilder/coms/component/list?pageId=&module={WORKFLOW|FORMDATAREPORT}&returnCompTmpl=1'], 'evidence': ['eteams-form-export/raw/dictionaries/'], 'struct': 'formComponent 设计器组件池；allFields 414 注册组件；businessSystemFields workflow 15 / biaoge 1', 'limits': '语义映射仅精确 type 匹配'},
    {'id': 'F-DATASOURCE-TEMPLATE', 'module': '数据源', 'feature': '数据源模板（选项模板）定义与引用', 'exists': True, 'verification': 'api_verified', 'apis': ['POST /api/form/datasources/queryDataSourcesByTemplateId/{templateId}', 'POST /api/form/datasources/queryDataTemplateById', 'POST /api/formdatareport/biaoge/queryDateDetailsByDetails'], 'evidence': ['eteams-form-export/normalized/data-source-templates.json', 'eteams-form-export/raw/forms/*/templates/'], 'struct': '8 模板 / 72 选项 / 72 引用边；dropDownLevel/hasRelate/multiLevel', 'limits': '模板保存/编辑/导入导出接口仅见前端静态（saveTemplate/editTemplate/importDataTemplate 等，写接口未调用）'},
    {'id': 'F-WORKFLOW', 'module': '审批流程', 'feature': '流程定义、流程图、节点、连线/条件、参与者、字段权限、节点菜单', 'exists': True, 'verification': 'api_verified', 'apis': ['POST /api/bs/workflow/pathdef/baseSet/getBaseInfoListTree', 'POST /api/bs/workflow/pathdef/baseSet/getEditForm', '... 共 27 个已验证只读接口，见 workflow api-catalog.json'], 'evidence': ['agents/04-workflows/', 'C:/Users/imac/Desktop/泛微/eteams-workflow-export/api-catalog.json'], 'struct': '66 流程 / 339 节点 / 301 连线 / 34 条件连线 / 347 操作组 / 507 规则', 'limits': '流程级事件自动化、通知模板未发现独立配置接口'},
    {'id': 'F-FIELD-TEMPLATE', 'module': '字段模板', 'feature': '字段模板库（设计器可复用字段模板）', 'exists': 'static_only', 'verification': 'static_verified', 'apis': [], 'staticApis': ['/api/form/field/template/get/field/template/page', '/api/form/field/template/get/field/template', '/api/form/field/template/getFormFieldTemplateBuilder', '/api/form/field/template/save/field/template', '/api/form/field/template/batch/delete/field/template', '/api/form/field/template/set/field/template/enable'], 'evidence': ['eteams-form-export/evidence/frontend/newdesigner/'], 'struct': '未探测；仅在前端 JS 出现接口路径', 'limits': '未调用真实接口，参数/响应未验证（not_verified）；保存/删除为写接口'},
    {'id': 'F-SUBFORM-CARD', 'module': '子表卡片模板', 'feature': '子表卡片展示模板', 'exists': 'static_only', 'verification': 'static_verified', 'apis': [], 'staticApis': ['/api/form/subform/card/template/listTemplatePage', '/api/form/subform/card/template/getByTemplateId', '/api/form/subform/card/template/saveTemplate', '/api/form/subform/card/template/deleteTemplate'], 'evidence': ['eteams-form-export/evidence/frontend/newdesigner/detail_table_config.js'], 'struct': '未探测', 'limits': '仅静态接口路径；未调用'},
    {'id': 'F-CUSAPP', 'module': '自定义应用（cusapp）', 'feature': '自定义应用页面/菜单/应用权限表单', 'exists': 'static_only', 'verification': 'static_verified', 'apis': [], 'staticApis': ['/api/cusapp/app/listClassification', '/api/cusapp/permissionForm/table/info', '/api/cusapp/permissionForm/table/add|update|sort|deletePermission', '/api/bs/cusapp/multilangset/getdata'], 'evidence': ['agents/05-platform/_work/js/'], 'struct': '未探测；前端显示应用页面、菜单、权限表单相关接口', 'limits': '未调用真实接口，响应结构未验证（not_verified）'},
    {'id': 'F-EBUILDER', 'module': 'eBuilder 页面/模型', 'feature': 'eBuilder 页面/视图与组件', 'exists': 'static_only', 'verification': 'static_verified', 'apis': [], 'staticApis': ['/api/ebuilder/app/view/info', '/api/bs/ebuilder/page/list', '/api/ebuilder/designer/page/tmpl/datasetUsage', '/api/ebuilder/coms/component/list'], 'evidence': ['agents/05-platform/_work/js/', 'eteams-form-export/raw/dictionaries/'], 'struct': '组件列表已验证（175 组件）；页面/视图配置接口仅静态', 'limits': '页面/视图配置未调用验证'},
    {'id': 'F-STAT', 'module': '统计/分组', 'feature': '报表/流程数据统计（数字字段统计、子表统计）', 'exists': 'static_only', 'verification': 'static_verified', 'apis': [], 'staticApis': ['/api/formdatareport/formreportdatastat/queryNumberFieldStats', '/api/formdatareport/formreportdatastat/findRowListStatForSubTableControl', '/api/workflow/flowdatastat/findRowListStatForSubTableControl', '/api/workflow/report/appformstat/listWorkFlowStatData', '/api/formdatareport/formreportdatastat/queryScanFormDatas'], 'evidence': ['agents/05-platform/_work/js/'], 'struct': '未探测；表单布局中未见统计配置对象（SubTableControl 有 showNumCount 计数开关）', 'limits': '统计配置的持久化结构未验证（not_verified）'},
    {'id': 'F-AUTH-REF', 'module': '权限引用', 'feature': '表单权限/菜单权限/权限表单配置接口', 'exists': 'static_only', 'verification': 'static_verified', 'apis': [], 'staticApis': ['/api/formdatareport/biaoge/queryFormAllAuth', '/api/form/menu/check-permission', '/api/workflow/pathdef/frame/getUserPathPermission', '/api/bs/workflow/pathdef/authResp', '/api/cusapp/permissionForm/table/info'], 'evidence': ['eteams-form-export/evidence/frontend/form_manage.js', 'agents/05-platform/_work/js/'], 'struct': '仅静态接口路径；配置引用结构：formId/roleId/deptId/userId（未采集明细）', 'limits': '未调用权限接口；不采集组织/人员/权限明细（安全边界）'},
    {'id': 'F-NOTIFY', 'module': '消息通知', 'feature': '节点消息接收设置/短信签名', 'exists': 'partial_static', 'verification': 'static_verified', 'apis': [], 'staticApis': ['/api/bs/sms/getDefaultSignForNotice'], 'evidence': ['agents/04-workflows/workflow-action-registry.json（nodeMenu MESSAGE_SET）', 'agents/05-platform/_work/js/'], 'struct': '节点菜单 MESSAGE_SET（消息接收设置）已验证存在于 nodeMenu；独立通知模板/规则配置接口未发现', 'limits': '通知模板配置未发现证据（not_verified）'},
    {'id': 'F-PRINT', 'module': '打印模板', 'feature': '打印模板配置', 'exists': False, 'verification': 'not_verified', 'apis': [], 'staticApis': [], 'evidence': ['前端 JS/现有 raw 响应中未发现“打印模板”关键词或对应只读接口'], 'struct': None, 'limits': '仅表示本轮证据中未发现，不推断平台无此功能（可能位于未采集模块）'},
    {'id': 'F-VIEW-LIST', 'module': '视图/列表', 'feature': '业务台账/表单数据列表字段配置、筛选、排序、视图', 'exists': 'partial_static', 'verification': 'not_verified', 'apis': [], 'staticApis': ['getFormPage 支持 formSearchEntity 搜索（表单目录级分页过滤，非业务数据列表视图）'], 'evidence': ['eteams-form-export/normalized/forms/*（表单配置中未见视图对象）', '前端 JS 未见列表视图配置接口'], 'struct': '未发现独立“表单视图”配置对象/接口；SubTableControl 有 fieldIds 显示列 + orderContent 排序 + filterParams 筛选 + showNumCount 计数（组件级展示配置，已 api_verified）', 'limits': '业务列表视图/全局列表配置 not_verified'},
    {'id': 'F-AUTOMATION', 'module': '自动化规则/定时任务', 'feature': '自动化规则、定时任务、触发器', 'exists': False, 'verification': 'not_verified', 'apis': [], 'staticApis': [], 'evidence': ['现有表单/流程 raw 响应与前端 JS 中未发现自动化规则/定时任务配置接口或对象'], 'struct': '仅有：新版组件级 eventGroup（11 处，sample_verified）与流程节点菜单；无独立自动化/定时任务配置', 'limits': '未发现证据，不推断不存在'},
    {'id': 'F-EXTERNAL-API', 'module': '外部接口/数据源', 'feature': '外部 API 数据源/集成配置', 'exists': False, 'verification': 'not_verified', 'apis': [], 'staticApis': [], 'evidence': ['未发现证据'], 'struct': '平台内数据源模板（F-DATASOURCE-TEMPLATE）已验证；外部接口配置未发现', 'limits': 'not_verified'},
    {'id': 'F-DASHBOARD', 'module': '仪表盘/报表', 'feature': '仪表盘页面与报表设计', 'exists': 'static_only', 'verification': 'static_verified', 'apis': [], 'staticApis': ['/api/workflow/report/appformstat/listWorkFlowStatData', '/api/bs/ebuilder/page/list'], 'evidence': ['agents/05-platform/_work/js/', 'eteams-form-export/evidence/frontend/'], 'struct': '仅前端静态接口线索，未探测', 'limits': '仪表盘/报表配置结构 not_verified'},
    {'id': 'F-BUTTON', 'module': '自定义操作按钮', 'feature': '表单/列表自定义操作按钮', 'exists': 'partial_static', 'verification': 'sample_verified', 'apis': [], 'staticApis': ['frontend/newdesigner/form_button_config.js（按钮配置 UI）'], 'evidence': ['agents/02-form-logic/form-event-registry.json'], 'struct': '业务表单中 normalized buttons 全为 0；新版布局 comButton 键存在 11 处但全为空数组；无实际自定义按钮样本', 'limits': '未发现真实按钮配置样本，配置结构未验证（not_verified）'},
    {'id': 'F-DATA-RULE', 'module': '数据规则/校验规则集', 'feature': '表单级数据校验规则集/业务规则', 'exists': 'partial_static', 'verification': 'sample_verified', 'apis': [], 'staticApis': [], 'evidence': ['agents/02-form-logic/field-linkage-registry.json', 'agents/02-form-logic/validation-rule-registry.json'], 'struct': '字段级校验（required/typeLen/maxLen/regular/unique/maxNum/minNum）已验证；字段级条件规则仅老版 73 字段；表单级规则集未发现', 'limits': '表单级业务规则/规则集 not_verified'},
]
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'modulesEvaluated': len(features), 'verifiedReadable': sum(1 for f in features if f['verification'] == 'api_verified'), 'staticOnly': sum(1 for f in features if f['verification'] == 'static_verified'), 'sampleVerified': sum(1 for f in features if f['verification'] == 'sample_verified'), 'notVerifiedOrNotFound': sum(1 for f in features if f['verification'] == 'not_verified'), 'keywordsInFrontendJs': dict(kw_hits.most_common()), 'frontendJsFilesScanned': len(js_files),
                'honestyNote': '本模块只把“已在真实响应/原始配置中验证”的功能标为 api_verified/sample_verified；仅在前端 JS 出现接口路径的标 static_verified；“未发现证据”如实标 not_verified，不根据其他低代码平台功能推测泛微存在该功能。未调用任何写接口，未采集组织/人员/权限明细。'},
    'scannedJsFiles': fe_js,
    'frontendStaticApiPaths': apis,
    'items': features,
}, open(os.path.join(OUT, 'platform-feature-catalog.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- application-schema.json ----------
groups = load(os.path.join(FE, 'catalog/form-groups.json'))
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'formModules': 2, 'workflowGroups': groups['groups']['workflow'].get('categoryCount'), 'biaogeGroups': groups['groups']['biaoge'].get('categoryCount'), 'source': 'getFormCategories + getFormPage.formCategory（api_verified）'},
    'schema': {'module': '表单所属模块：workflow（工作流/流程表单）| biaoge（业务台账/表单报表）', 'formCategory': {'groupId': 'string', 'name': 'string', 'sort': 'number', 'module': 'workflow|biaoge', 'formCount': 'number'}, 'formRef': {'formId': 'string', 'name': 'string', 'designer': 'new|old'}},
    'modules': [{'module': 'workflow', 'moduleName': '工作流（流程表单）', 'formTotal': 87, 'enabled': 64, 'deleted': 23}, {'module': 'biaoge', 'moduleName': '业务台账（表单报表）', 'formTotal': 93, 'enabled': 93, 'deleted': 0}],
    'categories': {'workflow': groups['groups']['workflow'], 'biaoge': groups['groups']['biaoge']},
    'workflowCategories': load(os.path.join(ROOT, 'eteams-form-export/catalog/form-groups.json')).get('source'),
    'workflowCategoryList': [{'categoryId': '1622504540165181589', 'name': '【业务申请】', 'count': 8}, {'categoryId': '7413063353624676516', 'name': '【财务相关】', 'count': 10}, {'categoryId': '1623063354268580148', 'name': '【行政办公】', 'count': 11}, {'categoryId': '1255613429741289489', 'name': '华菁业务', 'count': 17}, {'categoryId': '1344220700896133205', 'name': '测试', 'count': 6}, {'categoryId': '-1', 'name': '其它', 'count': 14}],
    'limits': ['应用包/应用菜单（cusapp/appManage）级结构未验证（static_verified 仅见 /api/cusapp/app/listClassification 等路径）', '使用范围/可见范围配置未采集'],
}, open(os.path.join(OUT, 'application-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- view-schema.json ----------
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'status': 'partially_verified_component_level_only',
    'summary': {'globalFormViewConfigFound': False, 'componentLevelDisplayConfig': ['SubTableControl.displayColumns(fieldIds)', 'SubTableControl.orderContent（排序）', 'SubTableControl.showNumCount（计数）', 'SubTableControl.filterParams（筛选）', 'FormComponent 关联筛选 filterParams/filterQueryParams', '新版 SubTable config filter/dataset/field/columns'], 'staticApiHints': find_api('report') + find_api('list')[:10]},
    'finding': '未在表单配置/流程配置/现有抓包中发现“表单视图/列表字段/筛选/排序/统计分组”的独立持久化配置对象与只读列表接口；业务台账列表（数据列表）的列配置可能位于报表/应用页面模块（对应前端静态路径 /api/formdatareport/formreportdatastat/*、/api/bs/ebuilder/page/list 等），本轮未探测。已 api_verified 的仅有关联/子表控件级的显示列、排序、筛选、计数配置。',
    'schema_componentLevel': {'SubTableControl': {'displayColumns': 'fieldIds string[]（"fieldId_标题"或系统列）', 'orderContent': '排序配置（样本见 agents/03-relations/external-detail-schema.json）', 'showNumCount': '是否显示条数', 'filterParams/filterQueryParams': '动态查询筛选条件', 'isShow': '是否显示'}, 'FormComponent': {'filterParams': '关联目标过滤条件', 'selectColumn/columnFields': '带回列（样本中多为空）'}},
    'staticInterfaceCandidates': [a for a in apis if any(x in a['path'] for x in ('stat', 'report', 'page/list', 'query'))][:20],
    'verificationLevel': 'sample_verified', 'verificationNotes': '组件级展示配置 sample_verified；全局视图/列表配置 not_verified',
}, open(os.path.join(OUT, 'view-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- automation-schema.json ----------
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'status': 'not_found_except_component_events',
    'summary': {'automationRulesConfigFound': False, 'scheduledTaskConfigFound': False, 'notificationTemplateConfigFound': False, 'componentEventConfigs': 11, 'nodeMenuNotificationItem': 'MESSAGE_SET（消息接收设置）', 'workflowTriggerConditionFound': False},
    'finding': '本轮在 157 启用表单 + 23 删除表单的 raw 配置、66 流程 raw 响应、29 个前端 JS 中均未发现独立“自动化规则 / 定时任务 / 触发器 / 通知模板”配置对象或只读接口。已证实的仅有：(1) 新版设计器组件级 eventGroup（11 处，4 表单，事件类型如 CLICKDATA→NewPage）；(2) 流程节点菜单 MESSAGE_SET/REMIND/SUPERVISE 等操作项；(3) 字段级公式、条件、校验（见 Agent 02）。',
    'componentEventSchema': {'path': 'new layout comps[].config.eventGroup', 'shape': '[[{type:"CLICKDATA", name:"单击每一条数据", id, disableDelete, events:[{type:"NewPage", id, linkInfo:{page:{pageId,pageName,pageType,openMode}, openMode, params:[{name,type,value}]}}], actionDesc:{}}]]', 'observedEventTypes': ['CLICKDATA', 'NewPage'], 'evidence': 'agents/02-form-logic/form-event-registry.json'},
    'notificationReference': {'nodeMenuItems': ['MESSAGE_SET(消息接收设置)', 'REMIND(催办)', 'SUPERVISE(督办)'], 'smsApiStatic': '/api/bs/sms/getDefaultSignForNotice（仅前端静态路径）'},
    'unverified': ['是否存在独立的自动化规则/定时任务/通知模板配置模块未验证（not_verified），不得据此断言平台没有该功能', '流程触发条件/流程事件配置未在 27 个已采集流程接口响应中发现'],
}, open(os.path.join(OUT, 'automation-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- print-template-schema.json ----------
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'status': 'not_found_in_current_evidence',
    'summary': {'printTemplateConfigFound': False, 'printApiHintsInFrontendJs': 0},
    'finding': '在 29 个前端 JS（表单管理/新版设计器/工作台二开页面 chunk）与 180 个表单 raw 响应、66 个流程 raw 响应中均未发现“打印模板/print template”配置对象或接口证据。既有表单配置中“打印状态/待回执/归档状态”等字段为业务字段，与打印模板配置无关。',
    'limits': ['未发现不等于平台不存在：可能位于业务台账数据列表/应用页面等未采集模块', '列为 not_verified / needs_dependency；如需结论须在测试租户只读抓包或平台实验'],
    'schema': None,
}, open(os.path.join(OUT, 'print-template-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- permission-reference-schema.json ----------
fp_summary = load(os.path.join(OUT, '..', '04-workflows', 'workflow-permission-schema.json')).get('summary', {})
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'principle': '仅研究配置引用结构，不采集组织/人员/权限明细（不写姓名、不写完整部门树、不写用户列表）', 'workflowFieldPermissionVerified': fp_summary.get('nodesWithFieldPermission'), 'operatorRuleTypesVerified': 11},
    'referenceStructures': {
        'workflowNodeFieldPermission': {'api': 'POST /api/bs/workflow/pathdef/bridgeform/getFieldPermissionViewDataById', 'refs': ['formId', 'permissionId', 'allFieldIds[]', 'writeFieldIds[]', 'readFieldIds[]', 'disabledWriteFieldIds[]', 'defaultPropFieldIds[]'], 'verification': 'api_verified', 'note': '仅字段 ID 引用；不涉及人员明细'},
        'workflowParticipantRefs': {'api': 'getGroupList / getOperatorGroupList(paramGroupId)', 'refs': ['groupType（指定人/指定部门(属于)/指定群组(属于)/指定岗位/指定职级/流程发起人/上级逐级审批/表单字段(人员)/所有人）', '部门/群组/岗位/职级以 ID 引用', 'orSignType/orSignNum'], 'verification': 'api_verified', 'note': '交付物已脱敏个人姓名/人员ID，仅保留类型与计数'},
        'workflowLaunchPermission': {'evidence': 'api-catalog.json getPathListFrameInfo/getUserPathPermission', 'verification': 'static_verified', 'note': '流程列表权限接口路径见前端静态；未采集明细'},
        'formAuthStatic': {'staticApis': ['/api/formdatareport/biaoge/queryFormAllAuth', '/api/form/menu/check-permission', '/api/bs/workflow/pathdef/authResp', '/api/cusapp/permissionForm/table/info'], 'verification': 'static_verified', 'note': '仅前端静态接口线索，未调用；权限配置明细未采集'},
        'systemFields': {'evidence': 'raw/dictionaries/workflow/businessSystemFields.json', 'refs': ['REQUEST_ID/申请人/部门等系统字段作为数据联动/查询引用'], 'verification': 'api_verified'},
    },
    'schema': {'principalRef': {'type': 'string ID only', 'kinds': ['user', 'department', 'group/role', 'position', 'level']}, 'scopeRef': {'type': 'object', 'note': '应用使用范围/可见范围未验证（not_verified）'}, 'fieldPermissionRef': {'formId': 'string', 'fieldIds': 'string[]', 'rights': ['read', 'write', 'disabledWrite', 'defaultProp']}},
    'notCollected': ['组织架构树明细', '人员姓名/手机号/邮箱', '角色成员清单', '权限分配明细'],
    'unverified': ['表单级数据权限规则、应用使用范围配置接口未验证（static_only/not_verified）'],
}, open(os.path.join(OUT, 'permission-reference-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- report.md ----------
lines = ['# Agent 05 报告 — 其他平台配置模块研究\n', f'生成时间：{NOW}  \n工作目录：`agents/05-platform/`  \n证据：既有 raw/标准化/前端 JS（29 个文件，含主智能体补充下载的 16 个前端 chunk）+ 只读网关记录；本轮未对静态线索接口发起写/未验证调用。\n',
'## 1. 功能目录结论\n', '| 功能模块 | 是否存在/可验证 | 验证等级 | 关键依据 |', '| --- | --- | --- | --- |']
for f in features:
    lines.append(f"| {f['module']} · {f['feature']} | {f['exists']} | {f['verification']} | {f['limits']} |")
lines += ['', '## 2. 已 api_verified 的模块\n',
'- **表单目录与分组**：getFormPage/getFormCategories；workflow 3 个具名分组（另有未分组 56）、biaoge 4 个分组（另有未分组 6）；180 表单。',
'- **表单设计器**：新旧版布局/字段/组件/属性/公式引用/关联/子表（详见 01/02/03）。',
'- **组件与字段字典**：formComponent / allFields(414) / businessSystemFields(workflow 15, biaoge 1) / designerComponentList(175)。',
'- **数据源模板**：8 模板、72 选项、72 引用边。',
'- **审批流程**：66 流程、339 节点、301 连线、34 条件连线、347 操作组、507 规则、241 字段权限节点、25 类节点菜单操作（详见 04）。',
'- **组件级展示配置**：SubTableControl 的显示列/排序/计数/筛选；FormComponent 的关联筛选（唯一可验证的“列表/筛选/统计”类配置，仅组件级）。\n',
'## 3. 仅静态发现（static_verified，未调用真实接口）\n',
'- 自定义应用 cusapp：`/api/cusapp/app/listClassification`、`/api/cusapp/permissionForm/table/{info,add,update,sort,deletePermission}`（应用页面/菜单/权限表单，路径来自前端 chunk）。',
'- eBuilder 页面/视图：`/api/ebuilder/app/view/info`、`/api/bs/ebuilder/page/list`、`/api/ebuilder/designer/page/tmpl/datasetUsage`。',
'- 字段模板库：`/api/form/field/template/*`（模板分页/保存/删除/启用）。',
'- 子表卡片模板：`/api/form/subform/card/template/*`。',
'- 统计接口：`/api/formdatareport/formreportdatastat/queryNumberFieldStats`、`findRowListStatForSubTableControl`、`/api/workflow/flowdatastat/findRowListStatForSubTableControl`、`/api/workflow/report/appformstat/listWorkFlowStatData`（报表/流程统计，持久化配置结构未验证）。',
'- 权限与范围线索：`queryFormAllAuth`、`check-permission`、`getUserPathPermission`、`authResp`（未调用，且不采集明细）。',
'- 通知相关：`/api/bs/sms/getDefaultSignForNotice`（短信签名，静态）；节点菜单 MESSAGE_SET 已验证。\n',
'## 4. 未发现证据（not_verified，不推断不存在）\n',
'- **打印模板**：29 个前端 JS 与全部 raw 响应中未发现打印模板配置对象/接口证据（print-template-schema.json 标 not_found_in_current_evidence）。',
'- **全局表单视图/业务列表字段配置/全局筛选/排序**：未发现独立配置对象；仅 SubTableControl/FormComponent 组件级配置已验证（view-schema.json）。',
'- **自动化规则/定时任务/触发器**：除新版组件级 eventGroup（11 处）与流程节点菜单外未发现（automation-schema.json）。',
'- **通知模板/通知规则**：未发现独立配置接口证据。',
'- **外部接口/集成数据源**：未发现证据。',
'- **仪表盘/报表配置结构**：仅前端静态统计路径线索，未验证。\n',
'## 5. 已知限制\n',
'- 前端 JS 仅覆盖表单管理页、新版设计器及少量工作台/应用页 chunk（29 个），未遍历平台全部模块 JS；未发现证据的模块需要更全面的前端路由/网络抓包才能定论。',
'- 静态接口路径仅代表前端代码引用，参数/响应/权限均未验证（static_verified）。',
'- 按安全边界，未调用权限/组织/人员接口，不采集明细；权限引用仅覆盖流程字段权限与参与者类型（api_verified）与静态路径。\n',
'## 6. 交付文件\n- `platform-feature-catalog.json`\n- `application-schema.json`\n- `view-schema.json`\n- `automation-schema.json`\n- `print-template-schema.json`\n- `permission-reference-schema.json`\n- `report.md`\n']
open(os.path.join(OUT, 'report.md'), 'w', encoding='utf-8').write('\n'.join(lines))
json.dump({'agent': '05-platform', 'status': 'DONE_BY_LEAD', 'outputs': ['platform-feature-catalog.json', 'application-schema.json', 'view-schema.json', 'automation-schema.json', 'print-template-schema.json', 'permission-reference-schema.json', 'report.md'], 'stats': {'features': len(features), 'apiVerified': sum(1 for f in features if f['verification'] == 'api_verified'), 'staticVerified': sum(1 for f in features if f['verification'] == 'static_verified'), 'notVerified': sum(1 for f in features if f['verification'] == 'not_verified'), 'staticApiPaths': len(apis)}}, open(os.path.join(OUT, '_status.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('agent05 done', len(features), len(apis), dict(kw_hits.most_common()))
