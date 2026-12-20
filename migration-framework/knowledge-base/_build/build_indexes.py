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
def fid_by_prefix(pre):
    return [f['featureId'] for f in features if f['featureId'].startswith(pre)]

def base(doc_type, title, summary, **kw):
    d = OrderedDict([('schemaVersion','1.0.0'),('generatedAt',NOW),('documentType',doc_type),('applicableVersion',VERSION),
                     ('title',title),('summary',summary)])
    d.update(kw)
    return d

# ---------- api ----------
ar = load(CLOUD+'06-automation/api-registry.json')
ad = load(CLOUD+'08-api-discovery/api-discovery.json')
apis = [{'id':a.get('id'),'platform':a.get('platform'),'method':a.get('method'),'path':a.get('path'),
         'callStatus':a.get('callStatus'),'readOnly':a.get('readOnly'),'surfaces':a.get('surfaces'),
         'catalogs':a.get('catalogs'),'purpose':a.get('purpose') or ''} for a in ar['apis']]
ops = [{'id':o.get('id'),'topic':o.get('topic'),'title':o.get('title'),'api':o.get('api'),'method':o.get('method'),
        'status':o.get('status'),'executed':o.get('executed')} for o in ad['operations']]
dump('api/API_INDEX.json', base('cloudpivot-api-index','API 索引（只读注册表 + 写入候选）',
   {'totalApis':ar['summary'].get('totalApis'),'byPlatform':ar['summary'].get('byPlatform'),'byCallStatus':ar['summary'].get('byCallStatus'),
    'byMethod':ar['summary'].get('byMethod'),'writeEndpointsExcluded':len(ar.get('writeEndpointsExcluded',[])),
    'failedProbes':len(ar.get('failedProbes',[])),'apiDiscoveryOperations':len(ops)},
   sourceFiles=[B1 and (CLOUD+'06-automation/api-registry.json'), CLOUD+'08-api-discovery/api-discovery.json'],
   apis=apis,
   writeEndpointsExcluded=[{'platform':w.get('platform'),'method':w.get('method'),'path':w.get('path'),'reason':w.get('reason')} for w in ar.get('writeEndpointsExcluded',[])],
   failedProbes=[{'platform':w.get('platform'),'method':w.get('method'),'path':w.get('path'),'result':w.get('result'),'note':w.get('note')} for w in ar.get('failedProbes',[])],
   discoveryOperations=ops,
   notes=['api-registry 是既有只读目录的合并，未在本轮联网调用；callStatus 继承自原目录。',
          '写入候选（workflow update/create、businessrule create/update、form frontEndEvents）均未授权未执行；writeEndpointsExcluded 里的应用包 import/publish 也未调用。',
          'stage2 的 801 条 /api 路径提取仅静态发现，不是已验证 API。']))

# ---------- controls ----------
rg = load(CLOUD+'01-controls/control-registry.json')['items']
sc = load(B1+'inputs/control_schemas.json')
mx = load(CLOUD+'01-controls/control-property-matrix.json')['items']
cat = load(B1+'inputs/control_catalog.json')
cat_types = sorted(set(c.get('formControllerType', c.get('type')) for g in cat for c in g.get('controls',[])))
reg_types = sorted(i['controlType'] for i in rg)
ctrls = []
for i in rg:
    ctrls.append({'featureId':'CP-CTL-%03d' % i['controlType'],'controlType':i['controlType'],'controlKey':i['controlKey'],
      'controlName':i['controlName'],'group':i.get('group'),'schemaKey':i.get('schemaKey'),'inCatalog':i.get('inCatalog'),
      'controlCategory':i.get('controlCategory'),'propertyType':i.get('propertyType'),'requiresBizProperty':i.get('requiresBizProperty'),
      'isPlugin':i.get('isPlugin'),'mappedDataItemTypeName':i.get('mappedDataItemTypeName'),'schemaPropertyCount':i.get('schemaPropertyCount'),
      'defaultsOptionCount':i.get('defaultsOptionCount'),'validationStatus':i.get('validationStatus'),
      'creationMethod':i.get('creationMethod'),'requiredDependencies':i.get('requiredDependencies'),
      'saveValidation':i.get('saveValidation'),'publishValidation':i.get('publishValidation')})
recount = {'schemas':len(sc),'schemaPropertySum':sum(len(x['schema']['properties']) for x in sc),
   'distinctPropertyNames':len(set(p for x in sc for p in x['schema']['properties'])),
   'registry':len(rg),'catalogEntries':sum(len(g.get('controls',[])) for g in cat),
   'registryNotInCatalog': sorted(set(reg_types)-set(cat_types)),'unregisteredSchemaTypes': sorted(set(x['info']['formControllerType'] for x in sc)-set(reg_types)),
   'matrixRows':len(mx),'matrixDistinctNames':len(set(m['property'] for m in mx)),
   'matrixControlTypes':len(set(m['controlType'] for m in mx))}
assert recount['schemas']==51 and recount['schemaPropertySum']==1163 and recount['distinctPropertyNames']==188
assert recount['registry']==50 and recount['catalogEntries']==47 and recount['matrixRows']==1163
assert recount['unregisteredSchemaTypes']==[0]
dump('controls/CONTROLS_INDEX.json', base('cloudpivot-controls-index','控件索引（50 注册控件 / 51 schema / 1163 属性）',
   {'registeredControls':50,'schemas':51,'propertyInstances':1163,'distinctPropertyNames':188,'catalogEntries':47,
    'registryNotInCatalog':recount['registryNotInCatalog'],'byGroup':dict(Counter(i.get('group') for i in rg)),
    'byValidationStatus':dict(Counter(i.get('validationStatus') for i in rg)),
    'requiresBizProperty':sum(1 for i in rg if i.get('requiresBizProperty')),'pluginControls':sum(1 for i in rg if i.get('isPlugin'))},
   recount=recount,
   disclaimer='51 个 schema 比 50 注册控件多出未注册 Label(0)（9 个属性，计入 1163）。所有验证状态来自 Agent01 control-registry.json；不得把 sample_verified 当保存验证。',
   controls=ctrls,
   sourceFiles=[CLOUD+'01-controls/control-registry.json',CLOUD+'01-controls/control-property-matrix.json',B1+'inputs/control_schemas.json',B1+'inputs/control_defaults.json',B1+'inputs/control_catalog.json']))

# ---------- properties ----------
by_name = OrderedDict()
for m in mx:
    n = m['property']
    r = by_name.setdefault(n, {'property':n,'occurrences':0,'controlTypes':set(),'categories':set(),'dataTypes':set(),'defaultValuesSeen':0})
    r['occurrences'] += 1; r['controlTypes'].add(m['controlType']); r['categories'].add(m.get('category')); r['dataTypes'].add(m.get('dataType'))
    if m.get('hasDefaultsEntry'): r['defaultValuesSeen'] += 1
byname = []
for n,r in sorted(by_name.items(), key=lambda kv:(-kv[1]['occurrences'], kv[0])):
    byname.append({'property':n,'occurrences':r['occurrences'],'controlTypeCount':len(r['controlTypes']),'controlTypes':sorted(r['controlTypes']),
                   'categories':sorted(r['categories']),'dataTypes':sorted(r['dataTypes'])})
bytype = [{'controlType':k,'occurrences':v} for k,v in sorted(Counter(m['controlType'] for m in mx).items())]
dump('properties/PROPERTIES_INDEX.json', base('cloudpivot-properties-index','属性索引（188 属性名 × 1163 实例）',
   {'instances':1163,'distinctNames':188,'byCategory':dict(Counter(m.get('category') for m in mx)),'byDataType':dict(Counter(m.get('dataType') for m in mx)),
    'withDefaultsEntry':sum(1 for m in mx if m.get('hasDefaultsEntry'))},
   byName=byname, byControlType=bytype,
   sourceFiles=[CLOUD+'01-controls/control-property-matrix.json',B1+'inputs/control_schemas.json',B1+'inputs/control_defaults.json'],
   notes=['byName 只做汇总；完整 1163 条实例（含 jsonPath/api/zipPath/evidence/validationStatus/unverified）请读 control-property-matrix.json。',
          'counts 为独立复算：1163 = matrix rows = schema properties sum；188 = distinct property names。']))

# ---------- layouts ----------
ff = load(FORMFULL)
sm = ff.get('summary',{})
lay = ff.get('layout',{})
rows = []
for r in lay.get('rows',[]):
    rows.append({'rowIndex':r.get('rowIndex'),'controlCount':len(r.get('controls',[])),
                 'controls':[{'name':c.get('name'),'type':c.get('type'),'span':c.get('span'),'isDataField':c.get('isDataField')} for c in r.get('controls',[])]})
dump('layouts/LAYOUTS_INDEX.json', base('cloudpivot-layouts-index','布局索引（表单布局 / 24 栅格）',
   {'addressPoolControls':sm.get('controls'),'addressPoolRows':sm.get('layoutRows'),'gridColumns':sm.get('gridColumns'),
    'batch1DraftViewJson':'[[lab_f_addr],[lab_f_ddmulti],[lab_ctl_ocr],[lab_ctl_esign],[lab_f_sheet]]',
    'batch1TopControls':5},
   addressPool={'rows':rows,'rawGrid':lay.get('rawGrid')},
   batch1={'draftViewJson':['lab_f_addr','lab_f_ddmulti','lab_ctl_ocr','lab_ctl_esign','lab_f_sheet'],
           'draftViewJsonIsRowArray':True,'note':'Batch1 draftViewJson=[[lab_f_addr],[lab_f_ddmulti],[lab_ctl_ocr],[lab_ctl_esign],[lab_f_sheet]]'},
   jsonPath='bizSheets[0].draftViewJson (JSON string) → rows → control keys; 控件 options.span 控制 24 栅格宽度',
   relatedFeatures=['CP-FORM-04','CP-CTL-201','CP-CTL-500'],
   sourceFiles=[FORMFULL,CLOUD+'03-forms/form-config-library.json',B1+'batch1/round2/verification.json']))

# ---------- relations ----------
rl = load(RELLIB); subl = load(SUBLIB); rm = load(REL_MAP)
rc = [{'controlType':i.get('controlType'),'controlKey':i.get('controlKey'),'controlName':i.get('controlName'),
       'propertyCount':i.get('propertyCount'),'validationStatus':i.get('validationStatus')} for i in rl.get('items',[])]
sub = [{'controlType':i.get('controlType'),'controlName':i.get('controlName'),'validationStatus':i.get('validationStatus'),
        'schemaPropertyCount':len(i.get('schemaProperties',{}))} for i in subl.get('items',[])]
dump('relations/RELATIONS_INDEX.json', base('cloudpivot-relations-index','关联 / 子表 / 统计索引',
   {'relationControls':[80,81,82,90],'relationPropertyInstances':rl.get('summary',{}).get('relationProperties'),
    'subtableControls':[201,300],'eternal': '...'}, evidenceMap={'relations':CLOUD+'02-relations/report.md'},
   relationControls=rc, subtableControls=sub,
   subtableFacts={'statisticMount':'Sheet.statistics[]','statKeyRule':'stat-<columnKey>','defaults':'rows=2, editable=true, showTotal=false, defaultPageSize=50, statisticMode=sum'},
   eteamsMapping={'file':REL_MAP},
   gaps=['conditions/mobileConditions/searchFormula/queryDataRange/mappings 无非空样本',
         'sheetFiters/defaultSort/headGroup 无非空样本',
         '90.fieldCode 对子表列的可用性未确认 (GAP-06)',
         '四类 eteams SubTableControl 外部明细无云枢等价证据',
         '所有关联运行时查询/回填/跨应用权限 not_verified'],
   relatedFeatures=['CP-REL-01','CP-REL-02','CP-REL-03','CP-REL-04','CP-REL-05']))

# ---------- formulas ----------
fl = load(FORMULA); vlib = load(VALIDATION); fbeh = load(FORM_BEH)
dump('formulas/FORMULAS_INDEX.json', base('cloudpivot-formulas-index','公式 / 校验 / 联动索引',
   {'formulaControlType':89,'formulaTypeObserved':['EXPRESSION'],'observedFormula':'ABS(8)',
    'formulaLibraryValidationStatus':fl.get('validationStatus'),
    'behaviorProperties':fbeh.get('summary',{}).get('behaviorProperties'),
    'validationProperties':vlib.get('summary',{}).get('properties'),
    'validationOccurrences':vlib.get('summary',{}).get('totalOccurrences')},
   formula=fl, formulaBehavior=fbeh.get('summary',{}),
   validationSummary=vlib.get('summary',{}),
   validationProps=[{'property':v.get('property'),'occurrenceCount':v.get('occurrenceCount'),'defaults':v.get('defaults'),'validationStatus':v.get('validationStatus')} for v in vlib.get('validations',[])],
   notes=['公式控件 89 的 formulaConfig 只有一个 ABS(8) EXPRESSION 样本；不证明其他 formulaType/函数。',
          '校验/显隐/必填/只读的 schemas 存在但非空表达式样本 0；运行时未验证。',
          'relatedDynamicAssignmentFields: ' + ', '.join(fl.get('relatedDynamicAssignmentFields',[]))],
   relatedFeatures=['CP-FORM-05','CP-FORM-06','CP-FORM-07','CP-FORM-09','CP-FORM-10','CP-CTL-089']))

# ---------- workflows ----------
wf = load(WFLIB); wff = load(WFFULL); wn = load(WFNODE)
wsum = wf.get('summary',{}); wfsum = wff.get('summary',{})
nodes = [{'activityCode':n.get('activityCode'),'activityName':n.get('activityName'),'activityType':n.get('activityType'),'activityOrder':n.get('activityOrder')} for n in wff.get('nodes',[])]
edges = wff.get('edges',[])
dump('workflows/WORKFLOWS_INDEX.json', base('cloudpivot-workflows-index','审批流程索引（云枢地址池样本 + 泛微 66 流程统计）',
   {'cloudpivotWorkflowCode':'address_pool','cloudpivotNodeCount':wsum.get('cloudpivotNodeCount'),'cloudpivotEdgeCount':wsum.get('cloudpivotEdgeCount'),
    'cloudpivotConditionalBranches':wsum.get('cloudpivotConditionalBranches'),'eteamsWorkflowCount':wsum.get('eteamsWorkflowCount'),
    'eteamsNodeCount':wsum.get('eteamsNodeCount'),'eteamsStatus':wsum.get('eteamsStatus'),
    'nodeTypesObserved':wn.get('nodeTypesObserved'),'nodeFieldCount':wn.get('cloudpivotNodeFieldCount')},
   cloudpivotSample={'header':wff.get('header',{}).get('workflowCode') and {'workflowCode':wff.get('header',{}).get('workflowCode'),'workflowName':wff.get('header',{}).get('workflowName'),'published':wff.get('header',{}).get('published'),'schemaCode':wff.get('header',{}).get('schemaCode')},
                     'nodes':nodes,'edgeCount':len(edges),'summary':wfsum,
                     'workflowAdmin':wff.get('workflowAdmin',{}).get('count') if isinstance(wff.get('workflowAdmin'),dict) else None,
                     'originatorPermissionCount':wff.get('summary',{}).get('originatorPermissionCount')},
   eteamsWorkflowStats={k:wsum.get(k) for k in ('eteamsWorkflowCount','eteamsStatus','eteamsCategories','eteamsNodeTypeCounts','eteamsLinkCount','eteamsConditionLinkCount','eteamsConditionDetailCount','eteamsOperatorGroupCount','eteamsOperatorRuleCount','eteamsFieldPermissionNodesWithData','eteamsFieldPermissionEntries','eteamsPermissionEmptyNodes') if k in wsum},
   workflowApis=['POST /api/api/workflow/create','POST /api/api/workflow/update','GET /api/api/workflow/get_draft','GET /api/api/workflow/get_header','GET /api/api/workflow/list','POST /api/api/workflow/validate','POST /api/api/workflow/publish','GET /api/api/workflow/list_permission','GET /api/api/workflow/list_workflow_admin'],
   relatedFeatures=fid_by_prefix('CP-WF-') + ['CP-PERM-01','CP-PERM-02','CP-PERM-03'],
   sourceFiles=[WFLIB,WFFULL,WFNODE]))

# ---------- permissions ----------
per = [f for f in features if f['category']=='permission']
dump('permissions/PERMISSIONS_INDEX.json', base('cloudpivot-permissions-index','权限索引（字段权限 / 发起范围 / 管理员 / 列表权限）',
   {'permissionFeatures':len(per),'byStatus':dict(Counter(f['verificationStatus'] for f in per))},
   permissionFeatures=[{'featureId':f['featureId'],'featureName':f['featureName'],'verificationStatus':f['verificationStatus']} for f in per],
   workflowFieldPermission={'sample':'address_pool 每节点 11 字段; Activity2 visible 11/editable 11/required 0; Activity3 editable 0',
                           'path':'workflow get_draft → nodes[].propertyPermissions[] / enforcePermissions? (见 workflow-full.json)'},
   originatePermission={'sample':'1 条组织范围：部门 美霖创服；pcOriginate/mobileOriginate=true'},
   workflowAdmin={'sample':'0'},
   listPermissions={'status':'not_exposed','reason':'query.get(PC/APP) 与 ZIP 均未暴露; manifest.permissions=null 且无 ACL 文件'},
   unverified=['列表权限', '表单/数据级权限', '权限运行时生效未验证']))

# ---------- views ----------
vl = load(VIEWLIB); vf = load(VIEWFULL)
vit = [{'clientType':i.get('clientType'),'viewId':i.get('viewId'),'name':i.get('name'),'queryPresentationType':i.get('queryPresentationType'),
        'publish':i.get('publish'),'columnCount':i.get('columnCount'),'queryActionCount':len(i.get('queryActions',[]) or []) } for i in vl.get('items',[])]
dump('views/VIEWS_INDEX.json', base('cloudpivot-views-index','视图索引（PC/APP 视图）',
   {'totalViews':vl.get('summary',{}).get('totalViews'),'PCColumns':vl.get('summary',{}).get('PCColumns'),'APPColumns':vl.get('summary',{}).get('APPColumns'),
    'queryActionsPerClient':vl.get('summary',{}).get('queryActionsPerClient'),'conditions':vl.get('summary',{}).get('conditions'),
    'sorts':vl.get('summary',{}).get('sorts'),'queryLayers':vl.get('summary',{}).get('queryLayers'),
    'customButtons':vl.get('summary',{}).get('customButtons'),'listPermissions':vl.get('summary',{}).get('listPermissions')},
   views=vit, sourceFiles=[VIEWLIB,VIEWFULL],
   unverified=vl.get('unverified',[]), relatedFeatures=fid_by_prefix('CP-VIEW-')))

# ---------- rules ----------
bl = load(BRULE); dl = load(DRULE); cl = load(CALCLIB); al = load(AUTOLIB)
dump('rules/RULES_INDEX.json', base('cloudpivot-rules-index','业务规则 / 数据规则 / 计算规则索引',
   {'businessRules':bl.get('summary',{}).get('total'),'businessRuleCodes':bl.get('summary',{}).get('codes'),
    'dataRules':dl.get('summary',{}).get('total'),'checkTypeDistribution':dl.get('summary',{}).get('checkTypeDistribution'),
    'allHaveMaxLength200':dl.get('summary',{}).get('allHaveMaxLength200'),'calculationRuleSamples':cl.get('summary',{}).get('independentCalculationRuleSample'),
    'automationTimedTask':al.get('summary',{}).get('timedTask')},
   businessRules=[{'code':i.get('code'),'name':i.get('name'),'bizRuleType':i.get('bizRuleType'),'bizRuleTypeDecoded':i.get('bizRuleTypeDecoded'),
                   'defaultRule':i.get('defaultRule'),'enabled':i.get('enabled'),'designId':i.get('designId'),'runtimeId':i.get('runtimeId'),
                   'validationStatus':i.get('validationStatus')} for i in bl.get('items',[])],
   dataRuleSample=(dl.get('items') or [{}])[0] if dl.get('items') else None,
   calculationRule={'validationStatus':cl.get('validationStatus'),'summary':cl.get('summary'),'unresolved':cl.get('unresolved')},
   notes=['地址池 7 业务规则全部系统默认、启用；customActions=0、条件路由=0、字段映射=0。',
          '地址池 8 数据规则全部 CHECK_RULE / checkType=4 / maxLength=200；checkType=4 语义未声明，不猜测。',
          '独立计算规则、动作流、定时任务无真实样本 → needs_dependency / not_verified。'],
   relatedFeatures=fid_by_prefix('CP-RULE-')))

# ---------- actions ----------
ac = load(ACTIONLIB)
dump('actions/ACTIONS_INDEX.json', base('cloudpivot-actions-index','动作 / 事件 / 自动化索引',
   {'appLevelIndependentActionFlowConfig':ac.get('summary',{}).get('appLevelIndependentActionFlowConfig'),
    'platformLevelExistence':ac.get('summary',{}).get('platformLevelExistence'),
    'jsResourcesScanned':ac.get('summary',{}).get('jsResourcesScanned'),'apiPathsFromPhase2':ac.get('summary',{}).get('apiPathsFromPhase2'),
    'actionFlowLikePaths':ac.get('summary',{}).get('actionFlowLikePaths'),
    'automationTimedTask':al.get('summary',{}).get('timedTask')},
   actionflow={k:ac.get(k) for k in ('summary','conclusion','items','unverified')},
   automation={k:al.get(k) for k in ('summary','items','unverified')},
   workflowEvents={'note':'address_pool advancedSettings startEventHandler/afterActivate 等为 null；bizActions 全空'},
   formEvents={'note':'地址池/all_001/Batch1 frontEndEvents 均为空；候选事件对象 08-api-discovery/form5-candidate-event.json 未写入',
               'candidate':CLOUD+'08-api-discovery/form5-candidate-event.json'},
   relatedFeatures=fid_by_prefix('CP-ACT-') + ['CP-FORM-11','CP-WF-11']))

# ---------- zip-format ----------
zc = load(ZIPCMP)
z = load(B1+'batch1/round2/verification.json').get('zip',{})
entries = [e.get('name') or e for e in z.get('entries',[])]
dump('zip-format/ZIP_FORMAT.json', base('cloudpivot-zip-format','原生应用包 ZIP 格式索引（8.6.51）',
   {'batch1ZipBytes':z.get('bytes'),'batch1ZipSha256':z.get('sha256'),'batch1ZipEntries':len(entries),
    'addressPoolZipBytes':zc.get('meta',{}).get('zipSource',{}).get('zipBytes'),'addressPoolZipSha256':zc.get('meta',{}).get('zipSource',{}).get('zipSha256'),
    'versionMd':'8.6.51'},
   batch1Entries=entries,
   topLevelDocs=['manifest.json','version.md','README.md','dependencies/platform/environment/environment.json','meta/dm/<appCode>.dm.json','meta/form/<appCode>.form.json','meta/form/PageRefFile/PageRefFile.json','meta/view/<appCode>.view.json','meta/workflow/<appCode>.workflow.json','meta/report/<appCode>.report.json'],
   zipApiComparison=zc.get('overall',{}),
   zipApiDifferences=['enumeration strings in ZIP vs numbers in API','ZIP timestamps are UTC (8 hours earlier than API local time)','ZIP wrappers bizSheets/bizQuery/processTemplateMetadas; formType vs sheetType','bindWorkflow: trees true vs manifest/folders false','visibleType: apppackage/folders 1/4 vs apppackage/get 2/5','draft template id vs header/list id differ','model tree node id != get_all id'],
   draftVsPublished={'draftAttributesJson':'full draft payload present in ZIP','publishedAttributesJson':'null/empty','publishedViewJson':'null/empty','published':False},
   importStatus='not_verified（apppackage/import 未调用）',
   relatedFeatures=fid_by_prefix('CP-ZIP-') + ['CP-DM-04','CP-FORM-04']))

print('indexes 1-13 written')
