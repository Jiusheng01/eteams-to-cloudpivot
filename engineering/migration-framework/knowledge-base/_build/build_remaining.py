# -*- coding: utf-8 -*-
import json, sys
from pathlib import Path
from collections import Counter, OrderedDict
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kb_common import *
import kb_caps as _kc
for _n in dir(_kc):
    if _n.isupper(): globals()[_n] = getattr(_kc, _n)

inv = load('migration-framework/knowledge-base/platforms/cloudpivot/FEATURE_INVENTORY.json')
features = inv['features']

def base(doc_type, title, summary, **kw):
    d = OrderedDict([('schemaVersion','1.0.0'),('generatedAt',NOW),('documentType',doc_type),('applicableVersion',VERSION),('title',title),('summary',summary)])
    d.update(kw); return d

# ---------- experiments ----------
mods = ['01-controls','02-relations','03-forms','04-workflows','05-rules-views']
batches = []
for m in mods:
    p = load(CLOUD+m+'/experiment-plan.json')
    for b in p.get('batches',[]):
        batches.append({'module':m.split('-',1)[1] if False else m,'batchId':b.get('id'),'title':b.get('title'),
                        'status':b.get('status') or p.get('status'),'executed':b.get('executed', p.get('executed', False)),
                        'estimatedWriteCalls':b.get('estimatedWriteCalls'),'estimatedExportCalls':b.get('estimatedExportCalls'),
                        'goal':b.get('goal')})
master = load(INTEG+'BATCH_EXPERIMENT_MASTER_PLAN.json')
nxt = load(INTEG+'NEXT_EXECUTION_PLAN.json')
nv = load(INTEG+'NEXT_EXECUTION_PLAN_VALIDATION.json')
mplan = load(INTEG+'MASTER_PLAN_VALIDATION.json')
ops = nxt.get('operations',[])
bykind = Counter(o.get('kind') for o in ops)
dump('experiments/EXPERIMENTS_INDEX.json', base('cloudpivot-experiments-index','实验索引（仅设计，未授权未执行）',
   {'masterBatchCount':master.get('summary',{}).get('sourceBatchCount'),'batchesWithWrites':master.get('summary',{}).get('batchesWithWrites'),
    'masterStatus':master.get('status'),'masterExecuted':master.get('executed'),
    'nextPlanStatus':nxt.get('status'),'nextPlanExecuted':nxt.get('executed'),'nextPlanSha256':nxt.get('planSha256'),
    'nextPlanOperations':len(ops),'nextPlanOperationKinds':dict(bykind),
    'nextPlanCallBudget':nxt.get('callBudget'),'nextPlanValidation':{'operationCount':nv.get('operationCount'),
      'preflightWithoutAuthValid':nv.get('preflightWithoutAuthValid'),'preflightWithShapeValid':nv.get('preflightWithShapeValid'),'status':nv.get('status')},
    'preparationActualCalls':nxt.get('preparationActualCalls'),
    'executedBatches': sum(1 for b in batches if b.get('executed'))},
   batches=batches,
   masterPlan={'planId':master.get('planId'),'status':master.get('status'),'authorizationStatus':master.get('authorizationStatus'),
               'appCode':master.get('appCode'),'evidence':[INTEG+'BATCH_EXPERIMENT_MASTER_PLAN.json',INTEG+'BATCH_EXPERIMENT_MASTER_PLAN.md']},
   nextExecutionPlan={'planId':nxt.get('planId'),'title':nxt.get('title'),'objective':nxt.get('objective'),'status':nxt.get('status'),
                      'authorizationStatus':nxt.get('authorizationStatus'),'planSha256':nxt.get('planSha256'),
                      'callBudget':nxt.get('callBudget'),'operations':[{'id':o.get('id'),'experimentId':o.get('experimentId'),'batchId':o.get('batchId'),
                        'kind':o.get('kind'),'api':o.get('api'),'method':o.get('method'),'title':o.get('title')} for o in ops],
                      'excludedFromCurrentAuthorization':nxt.get('excludedFromCurrentAuthorization'),
                      'validation':nv.get('operationCount') and {'operationCount':nv.get('operationCount'),'status':nv.get('status'),'executed':nv.get('executed')}},
   authorizationStatus='designed_not_authorized（所有写入等待用户一次批量授权，仅 cplab_exp_01）',
   executed=False,
   evidenceBoundary='所有 batch 的 executed 必须为 false；任何 status=designed_not_authorized 不能当已执行。'))

# ---------- compatibility ----------
wm = load(WORKFLOW_MAP)
mapping = wm.get('mapping',[])
try:
    rm = load(REL_MAP); rmk = list(rm.keys())[:20] if isinstance(rm,dict) else len(rm)
except Exception: rm, rmk = None, None
dump('compatibility/COMPATIBILITY_INDEX.json', base('cloudpivot-eteams-compatibility-index','兼容性 / 泛微→云枢映射索引（8.6.51）',
   {'mappingEntries':len(mapping),'byStatus':dict(Counter(m.get('status') for m in mapping)),
    'sourceWorkflows':66,'eteamsWfSymbolAllEmpty':True,'externalDetails':4,'externalDetailEditableSubtable':False},
   version={'cloudpivot':'8.6.51','eteams':'not_confirmed（证据未记录版本号）'},
   workflowMapping=mapping,
   relationMappingFile=REL_MAP,
   gaps=[x for x in wm.get('unverified',[]) if isinstance(x,str)],
   compatibilityNotes=[
     '泛微 wfSymbol 66 流程全为空 → 不能直接映射为云枢 workflowCode，需生成/确认。',
     '泛微四类 SubTableControl 为跨表外部明细，不是内嵌可编辑子表 201 → needs_dependency。',
     '泛微条件语法 conditionCn/sqlwhere → 云枢 ruleConditionGroup/formula 无真实非空云枢样本，不猜测。',
     '泛微新旧设计器、已删除表单控件类型统计差异见 eteams-research 15-UNRESOLVED-AND-LIMITS.md。'],
   supportedMappings=[m.get('concept') for m in mapping if m.get('status')=='sample_verified'],
   evidence=[CLOUD+'04-workflows/eteams-workflow-mapping.json', CLOUD+'02-relations/eteams-relation-mapping.json', CLOUD+'02-relations/report.md']))

# ---------- known issues ----------
def K(kid,title,area,severity,status,desc,impact,ev,rel):
    return {'id':kid,'title':title,'area':area,'severity':severity,'status':status,'description':desc,'impact':impact,
            'evidence':ev,'relatedFeatures':rel}
issues = [
 K('KI-01','Batch1 表单 published=false：只有 draft，运行态未验证','form','high','open',
   'Batch1 只做 1 次 bizsheet/update 草稿保存；ZIP 中 publishedAttributesJson / publishedViewJson 为 null；39/39 检查全部基于草稿与导出，不含发布与运行时。',
   '不能把 draft_saved 当 publish/runtime；导入若读 published 字段则看不到草稿控件。',
   [B1+'verification-report.md', B1+'batch1/round2/verification.json', B1+'after-batch1.zip'], ['CP-FORM-01','CP-FORM-03']),
 K('KI-02','ApprovalInfo(254) 不能按普通数据项创建','data-model','high','open',
   'bizproperty/create(propertyType=254) 返回「未知类型:APPROVAL_INFO」；设计器识别为非数据插件控件；需 workflowCode + activityName。',
   'Batch1 未创建 ApprovalInfo；AppleInfo 系工作流依赖。', [B1+'batch1/round1-responses/07-prop-create-lab_f_appinfo.json',B1+'verification-report.md'], ['CP-DM-06','CP-CTL-254']),
 K('KI-03','90.fieldCode 只过滤 propertyType 80 的字段，子表列可能不可选','relation','medium','open',
   '前端 JS 过滤 propertyType===RelevanceForm(80) 且 relativeCode===当前模型 code 的字段；81 不在过滤内；bizproperty/list 只返回顶层 data（子表列在 subSchema.properties 内）。',
   'C2 子表字段 80 反向关联可能无法设计；需 GAP-06 探针或改方案。', [CLOUD+'07-relation-experiment/report.md', CLOUD+'08-api-discovery/report.md'], ['CP-REL-05','CP-CTL-090']),
 K('KI-04','81 selectMode 类型歧义：schema default=string，all_001 样本=array','relation','medium','open',
   'control_defaults[81].selectMode="popup"（string），但 all_001 81 样本为 ["popup"]（array）。',
   'Save 时应取哪一形态未确认；已设计回读判定。', [B1+'inputs/control_defaults.json',ALL001+'meta/form/all_001.form.json'], ['CP-CTL-081','CP-REL-01']),
 K('KI-05','schema 与 defaults 7 处键差异：defaults 多 optionsSet 等','controls','medium','open',
   '5/6/7/19 的 defaults 多 optionsSet；80/81 多 mainTableCode、relativeMainPropertyMatchCode；82 多 referenceFieldPropertyType、referenceFieldControlType。',
   '这 7 个键是否可保存进 options 未确认；B2-0 计划以单变量差分确认。', [B1+'inputs/control_schemas.json',B1+'inputs/control_defaults.json'], ['CP-CTL-005','CP-CTL-081','CP-CTL-082']),
 K('KI-06','空字符串/空数组默认值不是有效规则：条件/映射/过滤/校验无非空样本','relation','high','open',
   'conditions/mobileConditions/searchFormula/queryDataRange/mappings/sheetFiters/defaultSort/headGroup 在所有可读样本均为空；requiredFormula/displayFormula/verifyFormula 等非空样本为 0。',
   '不能把空默认当有效过滤表达式；不能宣称语法已实现。', [CLOUD+'02-relations/report.md',CLOUD+'03-forms/report.md',CLOUD+'03-forms/validation-library.json'], ['CP-REL-02','CP-REL-03','CP-FORM-05']),
 K('KI-07','控件计数口径：51 schema 比 50 注册控件多 Label(0)','controls','info','documented',
   '51 schema 含未注册 Label(0)（9 属性）；50 注册控件；1163 属性实例含 Label 9；188 不同属性名。catalog 47 项 → registry 补 3（14,203,300）。',
   '引用数字时必须带口径；不能把 50 与 51 混用。', [B1+'inputs/control_schemas.json',CLOUD+'01-controls/control-registry.json'], []),
 K('KI-08','ZIP 与 API 表示差异和未解决不一致','zip','medium','open',
   '枚举 ZIP 字符串 vs API 数字；UTC -8h；包装字段名不同；bindWorkflow trees true vs manifest/folders false；visibleType 1/4 vs 2/5；draft id 与 header id 不同；模型树节点 id != get_all id；app version=null。',
   'ZIP 与 API 语义一致但表示层不完全一致；导入/比对不能字面相等。', [PH3+'zip-api-comparison.json',PH3+'completeness-report.md'], ['CP-ZIP-05']),
 K('KI-09','动作流：地址池和 44 JS/801 API 路径未发现，但平台级存在性无法确认','action','high','open',
   '未发现应用级独立动作流配置（ZIP无文件、业务规则仅系统节点、workflow bizActions 全空）；发现平台 AI 编排 /api/ai/workflow/* 属另一模块。',
   '不能断言平台不存在；独立动作流模板/写接口 not_verified。', [PH3+'actionflow-research.json',CLOUD+'05-rules-views/actionflow-library.json'], ['CP-ACT-01','CP-ACT-02']),
 K('KI-10','列表权限 listPermissions 无任何只读接口或 ZIP 暴露','view','high','open',
   'query.get(PC/APP) 不返回列表权限；ZIP manifest.permissions=null 且无 ACL 文件；未发现可验证接口。',
   '列表权限无法配置验证；not_exposed → not_verified。', [CLOUD+'05-rules-views/view-config-library.json',PH3+'zip-api-comparison.json'], ['CP-VIEW-06','CP-PERM-03']),
 K('KI-11','Workflow update 请求体未确认（WF-0）','workflow','high','open',
   'workflow/create、list、get_draft、validate、publish 等端点静态确认；workflow/update 仅确认入参原样作为 body，workflowDesign chunk 95383 未捕获。候选体 wf0-candidate-update.json 含 8 个占位符，not_verified。',
   '不能凭候选体写入；WF-1 需先确认 body。', [CLOUD+'08-api-discovery/WF-0.md',CLOUD+'08-api-discovery/api-discovery.json'], ['CP-WF-02']),
 K('KI-12','表单事件 frontEndEvents 无非空样本','form','high','open',
   '真正事件在 bizsheet options JSON 的 frontEndEvents[]，由 customButtonJson[].bindAction=FRONT_EVENT + actionConfig.frontEndEvents 引用；地址池/all_001/Batch1 均空。',
   '无事件结构/触发/服务调用验证；FORM-5 被排除在授权外。', [CLOUD+'08-api-discovery/FORM-5.md',CLOUD+'08-api-discovery/report.md'], ['CP-FORM-11']),
 K('KI-13','计算规则 write API 与定时任务 scheduler 结构未确认','rule','high','open',
   '计算规则=dataRuleType CALCULATE_RULE(2) 的 bizDataRuleModels；写端点未在已加载 JS 确认；Scheduler=业务规则 bizRuleType=2 的 nodeType=Scheduler + schedulerSetting；无非空样本。',
   '不能证明计算规则/定时任务的保存与运行。', [CLOUD+'08-api-discovery/RV-3.md',CLOUD+'05-rules-views/calculation-rule-library.json'], ['CP-RULE-05','CP-RULE-06','CP-RULE-07']),
 K('KI-14','泛微 wfSymbol 66 流程全部为空，不能直接映射 workflowCode','compatibility','medium','open',
   '泛微 66 流程 wfSymbol 全部为空；云枢 workflowCode 例 address_pool。需生成唯一 workflowCode。',
   '流程迁移需人工/规则生成编码。', [CLOUD+'04-workflows/eteams-workflow-mapping.json',CLOUD+'04-workflows/report.md'], ['CP-WF-01']),
 K('KI-15','泛微四类外部明细不是可编辑子表 201，云枢等价未验证','compatibility','high','open',
   '四类 SubTableControl（收款记录/批量收款记录/开票记录/退款记录）引用其他 workflow 表单记录，按 thisData FormComponent eq 过滤，各有 6 显示列。',
   '不能直接建 201 冒充；C1/C3 主表 80 反向，C2 needs_api_discovery，C4 needs_dependency。', [CLOUD+'02-relations/eteams-relation-mapping.json',CLOUD+'02-relations/report.md'], ['CP-REL-05']),
 K('KI-16','e-teams 统计口径修订 AUD-01/02/03 与 19 未解决依赖已核查','eteams','info','documented',
   '启用控件类型 43 类（含已删除 46）；旧 normalized 漏收老版 7 个 SubTableControl，已补录；条件连线按 links[].hasCondition 复算 34（旧报告 35）为准；19 未解决 → 14 empty placeholder + 2 目录外 + 3 已停用；真实缺失 0。',
   '引用泛微数字必须用修订值。', ['eteams-research/knowledge-base/15-UNRESOLVED-AND-LIMITS.md','eteams-research/knowledge-base/00-OVERVIEW.md'], []),
 K('KI-17','checkType=4 语义未声明，不猜测','rule','info','documented',
   '地址池 8 条数据规则 dataRuleType=1 CHECK_RULE、checkType=4、{maxLength:200}；API 无枚举说明。',
   '只能记录原值，不能推断校验子类型。', [CLOUD+'05-rules-views/data-rule-library.json',PH3+'data-rules-full.json'], ['CP-RULE-04']),
 K('KI-18','工具/环境：Chrome DevTools MCP list_pages 超时；state_store 自测挂起未计入通过','tooling','medium','open',
   '本轮无在线采集；experiment-runner self-test 仅本地校验；state_store 持久化因沙箱超时已停止，不算通过。',
   '本轮证据全部来自既有文件；未做在线核验。', ['VALIDATION_MATRIX.json',CLOUD+'06-automation/report.md'], []),
 K('KI-19','无 import_verified / runtime_verified 结论','verification','high','open',
   '所有功能清单条目的 verificationStatus 分布中 import_verified=0、runtime_verified=0；Batch1 只有 save_verified(12)/export_verified(2) 的个别对象。',
   '不得将静态/sample/save 状态泛化为运行时通过。', [B1+'verification-report.md','VALIDATION_MATRIX.json'], [])
]
dump('known-issues/KNOWN_ISSUES.json', base('cloudpivot-known-issues-index','已知问题与证据缺口索引',
   {'total':len(issues),'bySeverity':dict(Counter(i['severity'] for i in issues)),'byStatus':dict(Counter(i['status'] for i in issues))},
   issues=issues))
print('remaining indexes written', len(batches), len(issues))
