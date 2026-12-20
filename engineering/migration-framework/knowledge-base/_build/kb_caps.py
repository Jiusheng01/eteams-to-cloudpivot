# -*- coding: utf-8 -*-
"""Capability-level cloudpivot 8.6.51 feature definitions (derived from local evidence only)."""

B = 'cloudpivot-export/batch1-result/'
L = 'cloudpivot-export/lab-automation/agents/'
P = 'cloudpivot-export/research/phase3/'
I = 'cloudpivot-export/lab-automation/integration/'
A = 'cloudpivot-export/research/source/all_001-8473a9be800d45e9bb7a9fc868599b56/'

SCHEMAS = B + 'inputs/control_schemas.json'
DEFAULTS = B + 'inputs/control_defaults.json'
CATALOG = B + 'inputs/control_catalog.json'
VERIF = B + 'batch1/round2/verification.json'
VREPORT = B + 'verification-report.md'
ZIP = B + 'after-batch1.zip'
FORM_LIB = L + '03-forms/form-config-library.json'
FORM_BEH = L + '03-forms/form-behavior-matrix.json'
FORMULA = L + '03-forms/formula-library.json'
VALIDATION = L + '03-forms/validation-library.json'
RELLIB = L + '02-relations/relation-config-library.json'
SUBLIB = L + '02-relations/subtable-config-library.json'
VIEWLIB = L + '05-rules-views/view-config-library.json'
BRULE = L + '05-rules-views/business-rule-library.json'
DRULE = L + '05-rules-views/data-rule-library.json'
CALCLIB = L + '05-rules-views/calculation-rule-library.json'
ACTIONLIB = L + '05-rules-views/actionflow-library.json'
AUTOLIB = L + '05-rules-views/automation-library.json'
WFLIB = L + '04-workflows/workflow-config-library.json'
WFNODE = L + '04-workflows/workflow-node-schema.json'
WFFULL = P + 'workflow-full.json'
FORMFULL = P + 'form-full.json'
DMFULL = P + 'data-model-full.json'
VIEWFULL = P + 'view-full.json'
BRFULL = P + 'business-rules-full.json'
DRFULL = P + 'data-rules-full.json'
ZIPCMP = P + 'zip-api-comparison.json'
PH3REP = P + 'completeness-report.md'
APIDISC = L + '08-api-discovery/api-discovery.json'
WORKFLOW_MAP = L + '04-workflows/eteams-workflow-mapping.json'
REL_MAP = L + '02-relations/eteams-relation-mapping.json'
ALLFORM = A + 'meta/form/all_001.form.json'
ALLDM = A + 'meta/dm/all_001.dm.json'

def make_caps(E):
    C = []
    def add(fid, name, cat, status, ev, **kw):
        C.append(dict(fid=fid, name=name, cat=cat, status=status, ev=ev, kw=kw))

    add('CP-FORM-01', '表单草稿保存（bizsheet/update）', 'form', 'save_verified',
        [E(VERIF), E(VREPORT), E(B + 'batch1/round2/request-form-update.json'), E(L + '03-forms/form-config-library.json')],
        designer='表单设计器', entry='表单设计器 → 保存（草稿）',
        apis=['POST /api/api/app/bizsheet/update'],
        schema={'jsonPath': 'bizsheet/update 请求体 = GET bizsheet/get data + 覆盖 draftAttributesJson/draftViewJson/draftActionsJson/draftHtmlJson'},
        saveval='Batch1 1 次 bizsheet/update HTTP200 errcode0；draft=请求=回读=ZIP 的 39/39 检查通过',
        pubval='not_confirmed',
        runtime='not_verified（表单 published=false；未渲染未提交）',
        ziprep='meta/form/<appCode>.form.json#/bizSheets[0].draftAttributesJson + draftViewJson（草稿）',
        imp='not_confirmed', scope='lab_b1_missing 草稿保存（1 次写）；不代表其他表单/发布态',
        unverified=['发布态 publishedAttributesJson 为空', '未做导入与运行时验证'],
        tests=[{'testId':'batch1.verification.checks','status':'passed_39_of_39'},
               {'testId':'FORM-0','status':'designed_not_authorized'}])
    add('CP-FORM-02', '表单读取（bizsheet/get）', 'form', 'sample_verified',
        [E(FORMFULL), E(FORM_LIB), E(B + 'batch1/round2/form-after-save.json')],
        designer='表单设计器', entry='表单设计器 → 表单加载',
        apis=['GET /api/api/app/bizsheet/get'],
        schema={'jsonPath': 'meta/form/<appCode>.form.json#/bizSheets[0]'},
        runtime='not_verified', scope='地址池 phase3 与 Batch1 草稿回读')
    add('CP-FORM-03', '表单发布（bizsheet/publish）', 'form', 'static_verified',
        [E(L + '03-forms/form-config-library.json'), E(VERIF)],
        designer='表单设计器', entry='表单设计器 → 发布',
        apis=['POST /api/api/app/bizsheet/publish'],
        schema='not_confirmed', runtime='not_verified',
        pubval='not_confirmed（本轮未调用，未取得发布前校验规则）',
        scope='仅在报告中出现端点名；本轮没有调用也未读取其完整定义，未发布',
        unverified=['发布前校验规则', '发布后的 publishedAttributesJson 数据形态', '发布是否要求应用级发布'])
    add('CP-FORM-04', '表单布局 draftViewJson（24 栅格行）', 'form', 'save_verified',
        [E(FORMFULL), E(FORM_LIB), E(VERIF), E(B + 'batch1/round2/request-form-update.json')],
        designer='表单设计器', entry='表单设计器 → 拖拽布局',
        apis=['POST /api/api/app/bizsheet/update'],
        schema={'jsonPath': 'bizSheets[0].draftViewJson (JSON string) → 行数组，每行控件 key 数组', 'gridColumns': 24},
        defaults={'gridColumns': 24, 'addressPool': {'rows': 7, 'controls': 12}},
        deps=['控件 key 必须存在于 draftAttributesJson'],
        constraints=['draftViewJson 是 JSON 字符串，元素为行，行内为控件 key'],
        saveval='Batch1 draftViewJson 与请求一致（save_verified）；地址池 7 行/24 栅格为 sample',
        runtime='not_verified', ziprep='meta/form/<appCode>.form.json#/bizSheets[0].draftViewJson',
        scope='地址池 form-full layout + Batch1 一次草稿保存', unverified=['移动端布局渲染未验证'])
    add('CP-FORM-05', '字段显隐（displayFormula / visible）', 'form', 'static_verified',
        [E(FORM_BEH), E(SCHEMAS), E(DEFAULTS)],
        designer='表单设计器', entry='控件属性 → 显示条件 / 可见',
        apis=['POST /api/api/app/bizsheet/update'], schema={'jsonPath': 'draftAttributesJson→<key>.options.displayFormula / visible'},
        defaults={'visible': True, 'displayFormula': ''},
        constraints=['displayFormula 默认空串；空串不是有效表达式', '表达式引用字段语法未验证'],
        runtime='not_verified', scope='28 个行为属性中的 displayFormula=39 occurrences；无非空真实表达式样本',
        unverified=['显隐运算、字段引用、隐藏清空行为均未验证'], tests=[{'testId':'B2-2','status':'designed_not_authorized'}])
    add('CP-FORM-06', '必填校验（requiredFormula）', 'form', 'static_verified',
        [E(VALIDATION), E(SCHEMAS)], designer='表单设计器', entry='控件属性 → 必填',
        apis=['POST /api/api/app/bizsheet/update'], defaults={'requiredFormula': ''},
        constraints=['requiredFormula 默认空串；所有样本均为空', '未取得非空表达式样本'],
        runtime='not_verified', scope='28 occurrences，无非空 all_001 样本')
    add('CP-FORM-07', '只读条件（readonlyCondition / readonlyFormula）', 'form', 'static_verified',
        [E(VALIDATION), E(FORM_BEH)], designer='表单设计器', entry='控件属性 → 只读条件',
        apis=['POST /api/api/app/bizsheet/update'], defaults={'readonlyCondition': '', 'readonlyFormula': False},
        runtime='not_verified', scope='readonlyCondition 26 occurrences / readonlyFormula 29 occurrences')
    add('CP-FORM-08', '字段默认值（defaultValue）', 'form', 'sample_verified',
        [E(FORM_BEH), E(ALLFORM), E(SCHEMAS)], designer='表单设计器', entry='控件属性 → 默认值',
        apis=['POST /api/api/app/bizsheet/update'], defaults={'defaultValue': 'depends on property'},
        runtime='not_verified', scope='all_001 中有非空 defaultValue 样本；地址池无非空；不证明运行时默认填充')
    add('CP-FORM-09', '计算公式控件 formulaConfig（type 89）', 'form', 'sample_verified',
        [E(FORMULA), E(ALLFORM), E(FORM_BEH)], designer='表单设计器', entry='表单设计器 → 计算公式控件',
        apis=['POST /api/api/app/bizsheet/update'],
        schema={'jsonPath': 'draftAttributesJson→<key>.options.formulaConfig', 'sample': {'formulaType': 'EXPRESSION', 'formula': 'ABS(8)', 'resultType': 0}},
        defaults={'formulaConfig': ''},
        constraints=['只观察到一个 formulaType=EXPRESSION 样本；其他 formulaType 未验证', '函数求值未验证'],
        runtime='not_verified', scope='all_001 单一样本 ABS(8)', unverified=['公式动态求值/依赖/错误提示未验证'])
    add('CP-FORM-10', '数据填充 fillDataItems', 'form', 'sample_verified',
        [E(FORMULA), E(FORM_BEH)], designer='表单设计器', entry='控件属性 → 数据填充/自动带出',
        apis=['POST /api/api/app/bizsheet/update'], defaults={'fillDataItems': ''},
        runtime='not_verified', scope='all_001 中 1 个非空 fillDataItems 样本（controlType 253）')
    add('CP-FORM-11', '表单前端事件 frontEndEvents', 'form', 'needs_dependency',
        [E(APIDISC), E(L + '08-api-discovery/FORM-5.md'), E(L + '08-api-discovery/report.md')],
        designer='表单设计器', entry='表单 options JSON → frontEndEvents / customButtonJson[].actionConfig.frontEndEvents',
        apis=['POST /api/api/app/bizsheet/update'], schema='candidate only (not_confirmed)',
        constraints=['地址池、all_001、Batch1 的事件样本均为空', '候选事件对象见 08-api-discovery/form5-candidate-event.json（未写入）'],
        runtime='not_verified', scope='无任何非空真实事件样本'
        , unverified=['事件字段/触发/服务调用结构未在保存验证'])
    add('CP-FORM-12', '表单 PC/移动/打印标志（mobileIsPc, printIsPc）', 'form', 'sample_verified',
        [E(FORM_LIB), E(FORMFULL)],
        designer='表单设计器', entry='表单设置 → PC/移动/打印',
        apis=['GET /api/api/app/bizsheet/get'], defaults={'mobileIsPc': True, 'printIsPc': True},
        runtime='not_verified', scope='地址池 mobileIsPc=true、printIsPc=true（同一配置）；PC/APP 视图另存')

    # ---------- data model ----------
    add('CP-DM-01', '业务模型创建（bizmodels/create）', 'data-model', 'save_verified',
        [E(B + 'batch1/round1-responses/01-model-create.json'), E(VREPORT)],
        designer='数据模型设计器', entry='数据模型设计器 → 新建业务模型',
        apis=['POST /api/api/app/bizmodels/create'],
        schema={'requestBodyKeys': ['appCode','name','parentId','bizSchemaCode','icon','name_i18n','pcAble','mobileAble','options']},
        scope='Batch1 round1 创建 lab_b1_missing 成功；不证明所有模型选项',
        unverified=['模型删除/重命名/发布', 'options 内部语义'])
    add('CP-DM-02', '数据项创建（bizproperty/create）', 'data-model', 'save_verified',
        [E(B + 'batch1/round1-responses/03-prop-create-lab_f_addr.json'), E(B + 'batch1/round1-responses/04-prop-create-lab_f_ddmulti.json'), E(VREPORT), E(VERIF)],
        designer='数据模型设计器', entry='数据模型设计器 → 添加字段',
        apis=['POST /api/api/app/bizproperty/create'],
        schema={'requestBodyKeys': ['schemaCode','code','name','name_i18n','propertyType','propertyLength','defaultValue','propertyIndex','propertyEmpty','relativeCode','virtualField','options']},
        scope='Batch1 round1 成功创建 propertyType=10/15/250/251；round2 propertyType=8 子表；propertyType=254 失败',
        unverified=['各 propertyType 的默认 options 未逐一验证'])
    add('CP-DM-03', '数据模型读取 API（bizmodels/get_all, bizproperty/list）', 'data-model', 'sample_verified',
        [E(DMFULL), E(ALLDM), E(L + '06-automation/api-registry.json')],
        designer='数据模型设计器', entry='数据模型设计器 → 模型字段',
        apis=['GET /api/api/app/bizmodels/get_all', 'GET /api/api/app/bizproperty/list', 'GET /api/api/app/bizproperty/list_page', 'GET /api/api/app/bizproperty/list_type', 'GET /api/api/app/bizmodels/get_summary'],
        scope='地址池 phase3 与 Batch1 回读；三套统计口径 24/27/28 已记录')
    add('CP-DM-04', '子表数据项 subSchema.properties（内嵌列）', 'data-model', 'save_verified',
        [E(VREPORT), E(VERIF), E(B + 'batch1/round2/request-sheet-property.json')],
        designer='数据模型设计器', entry='数据模型设计器 → 子表字段 → 子列',
        apis=['POST /api/api/app/bizproperty/create'],
        schema={'jsonPath': 'data model property(propertyType=8).subSchema.properties → 子列 code/propertyType'},
        deps=['父模型/表单 Sheet(201) 控件 key 与 dataItemName 需一致'],
        constraints=['子表列在 subSchema.properties 内，不在 bizproperty/list 顶层 data 数组中'],
        scope='Batch1 lab_f_sheet 含 lab_f_stext(type 0)、lab_f_snum(type 2)')
    add('CP-DM-05', '数据模型系统默认字段与字段统计口径', 'data-model', 'sample_verified',
        [E(DMFULL), E(B + 'batch1/round2/verification.json')],
        designer='数据模型设计器', entry='数据模型设计器 → 系统字段',
        apis=['GET /api/api/app/bizmodels/get_all'],
        scope='地址池 UI 24 / get_all 27（含3个 _key 伴生）/ ZIP 28（含 version 存储字段）；Batch1 18 顶层属性（13系统+5自定义）')
    add('CP-DM-06', 'ApprovalInfo(254) 数据项创建', 'data-model', 'needs_dependency',
        [E(B + 'batch1/round1-responses/07-prop-create-lab_f_appinfo.json'), E(VREPORT), E(B + 'analysis/approval-info-analysis.md')],
        designer='表单设计器（流程插件）', entry='表单设计器 → 审批信息控件',
        apis=['POST /api/api/app/bizproperty/create'],
        constraints=['bizproperty/create(propertyType=254) 返回「未知类型:APPROVAL_INFO」', '设计器识别为非数据插件控件；需 workflowCode + activityName 上下文'],
        runtime='not_verified', scope='Batch1 尝试失败后未重试；未创建成功',
        unverified=['正确创建/绑定方式未确认'])

    # ---------- relations ----------
    add('CP-REL-01', '关联控件样本与属性（80/81/82/90）', 'relation', 'sample_verified',
        [E(RELLIB), E(ALLFORM), E(ALLDM)], designer='表单设计器', entry='表单设计器 → 关联控件',
        apis=['POST /api/api/app/bizproperty/create', 'POST /api/api/app/bizsheet/update'],
        scope='4 个关联控件 125 属性实例；all_001 有 80/81/82/90 样本；无保存实测',
        unverified=['关联保存/查询/回填/跨应用权限未验证'])
    add('CP-REL-02', '关联查询过滤条件 conditions/mobileConditions/searchFormula', 'relation', 'needs_dependency',
        [E(RELLIB), E(L + '02-relations/relation-filter-schema.json'), E(L + '07-relation-experiment/report.md')],
        designer='表单设计器', entry='关联控件 → 查询条件/数据限定范围',
        constraints=['所有样本 conditions/mobileConditions/searchFormula/queryDataRange 均为空串', '空串不能当有效表达式'],
        scope='非空真实样本 0 → 不猜测语法')
    add('CP-REL-03', '关联字段映射与数据范围（mappings / mapFieldsWhenAdding）', 'relation', 'needs_dependency',
        [E(RELLIB), E(L + '02-relations/relation-field-mapping.json')],
        designer='表单设计器', entry='关联控件 → 映射字段',
        constraints=['样本 mappings/mapFieldsWhenAdding 均为空'], scope='无非空样本')
    add('CP-REL-04', '子表统计 SheetStatistic 挂载（stat-<columnKey>）', 'relation', 'save_verified',
        [E(VERIF), E(VREPORT), E(SUBLIB)],
        designer='表单设计器', entry='子表控件 → 统计项',
        apis=['POST /api/api/app/bizsheet/update'],
        schema={'jsonPath': 'Sheet(201).statistics[] → {key,type:300,parentKey,columnKey,path,options:{statisticMode,format}}'},
        defaults={'statisticMode': 'sum', 'format': 'integer'},
        constraints=['仅挂在 Sheet.statistics[]，不是顶层控件', 'key == "stat-" + columnKey；parentKey 为 Sheet key；columnKey 指向数值列'],
        scope='Batch1 lab_f_sheet.statistics[0]=stat-lab_f_snum，sum/integer，showTotal=true', runtime='not_verified')
    add('CP-REL-05', '泛微四类外部明细的云枢等价（非普通子表 201）', 'relation', 'needs_dependency',
        [E(REL_MAP), E(L + '02-relations/report.md')],
        designer='not_confirmed', entry='not_confirmed',
        constraints=['泛微 SubTableControl 引用其他 workflow 表单记录，按 thisData.FormComponent eq 过滤，各有 6 显示列', '不能直接建 201 子表冒充等价'],
        scope='四类：收款记录→收款登记单；批量收款记录→批量收款登记；开票记录→发票申请；退款记录→退款与业务支出申请表',
        unverified=['跨表关联查询/关联列表候选方案的保存/导出/运行时尚无证据'])

    # ---------- workflow ----------
    add('CP-WF-01', '流程创建（workflow/create）', 'workflow', 'static_verified',
        [E(APIDISC), E(L + '08-api-discovery/WF-0.md'), E(L + '08-api-discovery/report.md')],
        designer='流程设计器', entry='流程设计器 → 新建流程',
        apis=['POST /api/api/workflow/create'],
        schema={'requestBodyKeys': ['schemaCode','workflowName','workflowCode','icon']},
        constraints=['create 请求体四字段来自前端 JS 字面量；未调用', 'workflowCode 由 prefix_<hex> 生成截断 26 字符'],
        scope='端点+请求体 static_verified；未执行')
    add('CP-WF-02', '流程草稿保存（workflow/update）', 'workflow', 'needs_dependency',
        [E(APIDISC), E(L + '08-api-discovery/wf0-candidate-update.json'), E(L + '08-api-discovery/WF-0.md')],
        designer='流程设计器', entry='流程设计器 → 保存',
        apis=['POST /api/api/workflow/update'], schema='candidate body only: wf0-candidate-update.json (3 nodes/2 edges)',
        constraints=['update 调用入参原样作为 body；该调用点 chunk 95383 未捕获', '候选体来自 get_draft.data，含 8 个占位符，not_verified'],
        scope='未确认请求体 → 未授权未写入')
    add('CP-WF-03', '流程草稿读取（workflow/get_draft）', 'workflow', 'sample_verified',
        [E(WFFULL), E(WFLIB)], designer='流程设计器', entry='流程设计器 → 打开流程',
        apis=['GET /api/api/workflow/get_draft'], scope='地址池 workflowCode=address_pool 草稿样本')
    add('CP-WF-04', '流程列表 / 头（workflow/list, get_header）', 'workflow', 'sample_verified',
        [E(WFFULL), E(WFLIB), E(L + '06-automation/api-registry.json')],
        designer='流程设计器', entry='流程管理列表', apis=['GET /api/api/workflow/list', 'GET /api/api/workflow/get_header'],
        scope='地址池 header 与 list/get_header 样本')
    add('CP-WF-05', '流程 validate / publish 端点', 'workflow', 'static_verified',
        [E(APIDISC), E(L + '08-api-discovery/WF-0.md')], designer='流程设计器', entry='流程设计器 → 校验/发布',
        apis=['POST /api/api/workflow/validate', 'POST /api/api/workflow/publish'],
        runtime='not_verified', scope='仅静态端点存在；未调用未发布')
    add('CP-WF-06', '流程节点（START/PARTICIPANT/CIRCULATE/END）', 'workflow', 'sample_verified',
        [E(WFFULL), E(WFNODE)], designer='流程设计器', entry='流程设计器 → 节点',
        distinct='5 节点/4 连线；nodeTypeCounts START1 PARTICIPANT2 CIRCULATE1 END1',
        schema={'nodeFieldCount': 76}, scope='地址池 flow 样本；未做节点写入')
    add('CP-WF-07', '审批节点按钮与 permittedAction', 'workflow', 'sample_verified',
        [E(WFFULL), E(WFLIB)], designer='流程设计器', entry='流程设计器 → 节点 → 操作按钮',
        scope='节点 Activity2/3 的 buttonsEnabled 14 项；启用 submit/agree/rejects', runtime='not_verified')
    add('CP-WF-08', '审批参与者配置（expression / specifiedUsers）', 'workflow', 'sample_verified',
        [E(WFFULL), E(L + '04-workflows/participant-mapping.json')], designer='流程设计器', entry='流程设计器 → 节点 → 审批人',
        constraints=['expression {Originator} 与 specifiedUsers 各 1 个样本', '部门/岗位/群组/上级逐级等未验证'],
        scope='地址池 Activity2 expression、Activity3 specifiedUsers')
    add('CP-WF-09', '条件分支 / 流转条件 ruleConditionGroup', 'workflow', 'needs_dependency',
        [E(WFFULL), E(L + '04-workflows/condition-mapping.json')], designer='流程设计器', entry='流程设计器 → 连线 → 条件',
        constraints=['地址池 0 条件分支、4 条连线 ruleConditionGroup=[]，formula/text 为空', '无云枢非空条件样本'],
        runtime='not_verified', scope='条件表达式语法未验证')
    add('CP-WF-10', '流程通知与超时设置', 'workflow', 'sample_verified',
        [E(WFFULL), E(WFLIB), E(AUTOLIB)], designer='流程设计器', entry='流程设计器 → 通知/超时',
        scope='地址池 notifications 7 类、timeout 配置存在；未发送真实通知', runtime='not_verified')
    add('CP-WF-11', '流程生命周期事件（beforeActivate/afterActivate bizActions）', 'workflow', 'needs_dependency',
        [E(WFFULL), E(WFLIB), E(ACTIONLIB)], designer='流程设计器', entry='流程设计器 → 事件设置',
        constraints=['地址池 advancedSettings startEventHandler/afterActivate 等均 null；bizActions 全空'], scope='无非空事件样本')
    add('CP-WF-12', '流程原生 ZIP 表示（processTemplateMetadas）', 'workflow', 'sample_verified',
        [E(ZIPCMP), E(WFFULL)], designer='not_confirmed', entry='not_confirmed',
        ziprep='meta/workflow/<appCode>.workflow.json#/processTemplateMetadas/0',
        scope='地址池 11 条目 ZIP 的 workflow 与 API get_draft 对应（枚举字符串化差异）')
    add('CP-WF-13', 'Workflow 高级设置 / 管理员 / 运行时活动读取', 'workflow', 'sample_verified',
        [E(WFFULL), E(L + '06-automation/api-registry.json')],
        apis=['GET /api/api/workflow/list_workflow_admin', 'GET /api/api/runtime/workflow/get_wfActivity_bySchemaCode'],
        scope='地址池 workflowAdmin=0、runtime activities 5 与草稿节点匹配；sample only')
    add('CP-WF-14', '流程发起范围（workflow/list_permission）', 'workflow', 'sample_verified',
        [E(WFFULL), E(WFLIB)], apis=['GET /api/api/workflow/list_permission'],
        designer='流程设计器', entry='流程设计器 → 发起权限',
        scope='地址池 1 条组织范围（部门）；pcOriginate/mobileOriginate 均 true')
    add('CP-WF-15', '审批动作扩展（加签/转办/撤回/驳回/并行）', 'workflow', 'needs_dependency',
        [E(WFFULL), E(WFLIB), E(L + '04-workflows/condition-mapping.json')],
        designer='流程设计器', entry='流程设计器 → 节点 → 审批动作',
        constraints=['地址池节点 permittedAction 中有 forward/retrieve/cancel 等布尔配置，多数为 false', '没有执行真实审批', '无并行分支样本'],
        scope='仅有只读配置；运行时行为未验证')

    # ---------- view ----------
    add('CP-VIEW-01', 'PC 视图配置（app/query/get?clientType=PC）', 'view', 'sample_verified',
        [E(VIEWLIB), E(VIEWFULL), E(L + '05-rules-views/view-config-library.json')],
        designer='视图设计器', entry='视图设计器 → PC 视图',
        apis=['GET /api/api/app/query/get', 'GET /api/api/app/query/list', 'GET /api/api/app/query/get_header'],
        scope='地址池 PC 视图 10 列、11 查询动作、published=true')
    add('CP-VIEW-02', 'APP 视图配置（clientType=APP）', 'view', 'sample_verified',
        [E(VIEWLIB), E(VIEWFULL)],
        designer='视图设计器', entry='视图设计器 → APP 视图',
        apis=['GET /api/api/app/query/get'], scope='地址池 APP 视图 1 列、11 查询动作（与 PC 分开配置）')
    add('CP-VIEW-03', '视图列配置（columns）', 'view', 'sample_verified',
        [E(VIEWLIB), E(VIEWFULL)], designer='视图设计器', entry='视图设计器 → 显示字段',
        constraints=['列配置含 propertyCode/name/width/visible/displayFormat；10 列 PC 全部 visible=true',
                     '未取得修改列的保存 API 证据'], scope='地址池只读样本')
    add('CP-VIEW-04', '视图查询动作（11 个 action）', 'view', 'sample_verified',
        [E(VIEWLIB), E(VIEWFULL)], designer='视图设计器', entry='视图设计器 → 操作按钮',
        scope='PC/APP 各 11 queryActions：add/delete/batch_update/batch_submit/import/export/batch_print/qr_code/editowner/import_attachment/export_attachment')
    add('CP-VIEW-05', '视图查询条件/排序/查询层/自定义按钮', 'view', 'not_verified',
        [E(VIEWLIB), E(VIEWFULL)], designer='视图设计器', entry='视图设计器 → 查询条件/排序',
        constraints=['地址池 conditions=0、sorts=null、queryLayers=0、customButtons=0', '无非空样本'],
        scope='未发现非空实例 → 不猜测结构')
    add('CP-VIEW-06', '列表权限（listPermissions）', 'view', 'not_verified',
        [E(VIEWLIB), E(ZIPCMP)], designer='not_confirmed', entry='not_confirmed',
        constraints=['query.get(PC/APP) 与 ZIP 均未暴露 listPermissions；manifest.permissions=null 且无 ACL 文件', '未发现可验证只读接口 → 不编造'],
        scope='not_exposed → not_verified')

    # ---------- rules ----------
    add('CP-RULE-01', '业务规则 7 条系统默认（Available/Cancel/Create/Delete/GetList/Load/Update）', 'rule', 'sample_verified',
        [E(BRULE), E(BRFULL)], designer='业务规则设计器', entry='业务规则 → 系统默认规则',
        apis=['GET /api/api/app/businessrule/list_by_schemacode', 'GET /api/api/app/businessrule/get'],
        scope='地址池 7 设计态 + 7 运行态，按 schemaCode+code 配对，逻辑一致/id 不同；全部默认启用')
    add('CP-RULE-02', '业务规则写 API（businessrule create/update/publish）', 'rule', 'static_verified',
        [E(L + '08-api-discovery/RV-3.md'), E(APIDISC), E(L + '06-automation/api-registry.json')],
        designer='业务规则设计器', entry='业务规则 → 新建/编辑',
        apis=['POST /api/api/app/businessrule/create', 'POST /api/api/app/businessrule/update', 'POST /api/api/app/businessrule/publish'],
        scope='端点静态确认；请求体未确认；未调用')
    add('CP-RULE-03', '业务规则自定义动作 / 条件路由 / 字段映射', 'rule', 'not_verified',
        [E(BRULE), E(BRFULL)], designer='业务规则设计器', entry='业务规则 → 节点/路由',
        constraints=['地址池 customActions=0、条件路由=0、字段映射=0、fieldDependencies=0'], scope='无非空样本')
    add('CP-RULE-04', '数据规则 CHECK_RULE（checkType=4, maxLength=200）', 'rule', 'sample_verified',
        [E(DRULE), E(DRFULL)], designer='数据规则', entry='数据规则 → 字段校验',
        apis=['GET /api/api/app/bizdatarule/list'],
        scope='地址池 8 条，全部 dataRuleType=1(CHECK_RULE)、checkType=4、{maxLength:200}，绑定 8 个文本字段均存在',
        unverified=['checkType=4 语义平台未声明，不猜测'])
    add('CP-RULE-05', '计算规则 CALCULATE_RULE', 'rule', 'needs_dependency',
        [E(CALCLIB), E(L + '08-api-discovery/RV-3.md')], designer='not_confirmed', entry='not_confirmed',
        constraints=['dataRuleType=CALCULATE_RULE(2) 枚举在 ZIP dm bizDataRuleModels 中；地址池 8 条全为 CHECK_RULE',
                     '写端点未在已加载 JS 确认'], scope='没有真实计算规则样本；公式控件 89 不等同独立计算规则')
    add('CP-RULE-06', '数据规则写 API（bizdatarule write）', 'rule', 'needs_dependency',
        [E(L + '08-api-discovery/RV-3.md'), E(APIDISC)], designer='not_confirmed', entry='not_confirmed',
        constraints=['已确认只读 list/sortkeys/check/calculate/calculate_all/execute_mapping，写端点未在已加载 JS 中发现'],
        scope='needs_dependency / needs_api_discovery')
    add('CP-RULE-07', '业务规则调度 / 定时任务 scheduler', 'rule', 'needs_dependency',
        [E(AUTOLIB), E(L + '08-api-discovery/RV-3.md'), E(BRFULL)],
        designer='业务规则设计器', entry='业务规则 → 定时设置',
        constraints=['bizRuleType=2(RegularOperation) → node.nodeType=Scheduler + schedulerSetting（ZIP businessRule[]）',
                     '地址池 cycleOn=false、schedulerSetting=null，无非空样本'], scope='未验证')
    add('CP-RULE-08', '规则运行时执行（业务/数据规则）', 'rule', 'not_verified',
        [E(BRULE), E(DRULE)], designer='not_confirmed', entry='not_confirmed',
        scope='只有配置样本；未发布、未运行时执行', runtime='not_verified')

    # ---------- actions ----------
    add('CP-ACT-01', '独立动作流（actionflow）', 'action', 'not_verified',
        [E(ACTIONLIB), E(P + 'actionflow-research.json')], designer='not_confirmed', entry='not_confirmed',
        constraints=['地址池范围内未发现：44 JS/17530025 字符、801 API 路径、ZIP 11 entries 均无独立动作流配置',
                     '平台级存在性无法确认，不能断言不存在'], scope='not_verified（不等于不存在）')
    add('CP-ACT-02', '平台 AI 编排（/api/ai/workflow/*）', 'action', 'static_verified',
        [E(P + 'actionflow-research.json'), E(PH3REP)], designer='not_confirmed', entry='/ai-workflow-designer/:skillCode',
        apis=['/api/ai/workflow/*'], constraints=['平台 AI 模块，不是应用动作流；未调用'], scope='仅静态发现')
    add('CP-ACT-03', '自动化任务 / 触发器', 'action', 'not_verified',
        [E(AUTOLIB), E(ACTIONLIB)], designer='not_confirmed', entry='not_confirmed',
        constraints=['现有表单/流程/ZIP 未见独立自动化任务或触发器配置；唯一相关是 workflow 通知配置与业务规则调度'],
        scope='未发现证据不等于平台不存在')

    # ---------- permissions ----------
    add('CP-PERM-01', '流程节点字段权限（propertyPermissions）', 'permission', 'sample_verified',
        [E(WFFULL), E(L + '04-workflows/field-permission-mapping.json')], designer='流程设计器', entry='流程设计器 → 节点 → 字段权限',
        scope='地址池每节点 11 字段；Activity2 visible 11/editable 11/required 0；Activity3 editable 0',
        constraints=['readFieldIds→visible、writeFieldIds→editable 为候选映射；required/只读/disabledWrite 待验证'],
        runtime='not_verified')
    add('CP-PERM-02', '流程管理员（list_workflow_admin）', 'permission', 'sample_verified',
        [E(WFFULL), E(WFLIB)], designer='流程设计器', entry='流程设计器 → 流程管理员',
        apis=['GET /api/api/workflow/list_workflow_admin'], scope='地址池 workflowAdmin=0')
    add('CP-PERM-03', '应用包 manifest 权限（manifest.permissions）', 'permission', 'not_verified',
        [E(ZIPCMP), E(VIEWLIB)], designer='not_confirmed', entry='not_confirmed',
        constraints=['ZIP manifest.permissions=null 且无 ACL 文件；与 listPermissions 同样未暴露'], scope='not_exposed')
    add('CP-PERM-04', '表单/数据权限配置', 'permission', 'not_verified',
        [E(VIEWLIB), E(PH3REP)], designer='not_confirmed', entry='not_confirmed',
        scope='未取得可验证的表单级/数据级权限配置样本或接口')

    # ---------- zip ----------
    add('CP-ZIP-01', '应用包导出（apppackage/export）', 'zip', 'export_verified',
        [E(VERIF), E(VREPORT), E(ZIP), E(ZIPCMP)],
        designer='应用管理', entry='应用 → 导出应用包',
        apis=['POST /api/api/app/apppackage/export'], schema={'requestBody': {'appCode': '<appCode>'}},
        scope='Batch1 1 次只读导出 after-batch1.zip（14541 bytes, sha256 7eb1cf0a…）；地址池另有 1 次 phase3 导出')
    add('CP-ZIP-02', '原生 ZIP 结构（10 条目）与草稿表示', 'zip', 'export_verified',
        [E(VERIF), E(VREPORT), E(ZIP)],
        designer='not_confirmed', entry='not_confirmed',
        ziprep='manifest.json; version.md; README.md; dependencies/platform/environment/environment.json; meta/dm|form|view|workflow|report; meta/form/PageRefFile/PageRefFile.json',
        constraints=['Batch1 ZIP: draftAttributesJson 完整含 5 控件+2 子列+1 统计；publishedAttributesJson/publishedViewJson 为 null',
                     'ZIP 枚举字符串 vs API 数字；ZIP 时间 UTC(-8h)；包装结构 bizSheets/bizQuery/processTemplateMetadas'],
        scope='Batch1 export_verified；地址池 ZIP 11 entries sample')
    add('CP-ZIP-03', '应用包导入（apppackage/import）', 'zip', 'not_verified',
        [E(L + '06-automation/api-registry.json'), E(VREPORT), E(L + '06-automation/report.md')],
        designer='应用管理', entry='not_confirmed',
        constraints=['apppackage/import 在 writeEndpointsExcluded 中，未调用', '没有 import_verified 结论'],
        scope='未执行；幂等/往返保真未知')
    add('CP-ZIP-04', '应用读取（apppackage/get, trees, folders, dependencies）', 'zip', 'sample_verified',
        [E(P + 'application-config.json'), E(ZIPCMP), E(L + '06-automation/api-registry.json')],
        designer='应用管理', entry='应用管理 → 应用信息/目录树',
        apis=['GET /api/api/app/apppackage/get', 'GET /api/api/app/apppackage/trees', 'GET /api/api/app/apppackage/folders', 'GET /api/api/app/apppackage/dependencies'],
        scope='地址池 phase3：应用 id d7636dc3…、appCode/schemaCode 一致')
    add('CP-ZIP-05', 'ZIP↔API 语义对应与表示差异', 'zip', 'sample_verified',
        [E(ZIPCMP), E(PH3REP)], designer='not_confirmed', entry='not_confirmed',
        scope='1模型/1表单/1视图/1流程/7业务规则/8数据规则逐项对应；未解决差异：bindWorkflow trees true vs manifest false；visibleType 1/4 vs 2/5；草稿/头 id 不同；模型树 id 不等 get_all id')
    add('CP-ZIP-06', 'ZIP version.md 版本标记 8.6.51', 'zip', 'sample_verified',
        [E(ZIPCMP), E(VREPORT)], designer='not_confirmed', entry='not_confirmed',
        scope='地址池 ZIP version.md=8.6.51；Batch1 verification-report 声明平台版本 8.6.51')

    return C
