import json, pathlib, hashlib, datetime, re, collections
ROOT=pathlib.Path(r'D:\奥哲迁移\自动化\migration-framework'); OUT=ROOT/'closure'; NOW=datetime.datetime.now().astimezone().isoformat()
def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(name,o): (OUT/name).write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
sel=load(OUT/'SELECTED_APPLICATION.json'); idx=load(ROOT/'artifacts/source-ir/index.json'); forms={f['formId']:f for f in idx['forms']}; wfs={w['workflowId']:w for w in idx['workflows']}
FORM_IDS=[x['formId'] for x in sel['scope']['sourceForms']]; WF_IDS=[x['workflowId'] for x in sel['scope']['sourceWorkflows']]
GENERIC={'本人','所有人','审批发起人','发起人(所有上级)','部门负责人','上级逐级审批','操作组','发起人','全部','指定人'}
# stable pseudonyms for named individual operators
raw_names=[]
def collect_ops(ms):
    for m in ms or []:
        for g in m.get('operatorGroups') or []:
            for r in g.get('rules') or []:
                nm=r.get('itemName')
                if isinstance(nm,str) and nm and nm not in GENERIC and not nm.startswith('ROLE_PSEUDO_'):
                    raw_names.append(nm)
        collect_ops(m.get('nodes'))
for wid in WF_IDS:
    wd=load(ROOT/'artifacts/source-ir'/wfs[wid]['documentPath']); collect_ops(wd.get('nodes'))
uniq=sorted(set(raw_names)); PSEUDO={nm:f'SRC_NAMED_APPROVER_{i+1:02d}' for i,nm in enumerate(uniq)}
def san_rule(r):
    o={k:r.get(k) for k in ['groupId','itemName','objLevelTypeCN','includeTypeCN','orSignType','orSignNum','level','levelObj','conditionId','isExtendType','isBelong','coOperator','excludeSetCN'] if k in r}
    nm=o.get('itemName')
    if isinstance(nm,str) and nm not in GENERIC: o['itemNamePseudonym']=PSEUDO.get(nm,'SRC_NAMED_APPROVER_XX'); o['itemName']='[REDACTED_NAMED_OPERATOR]'
    return o
def san_node(n):
    rules=[san_rule(r) for g in n.get('operatorGroups') or [] for r in g.get('rules') or []]
    return {'nodeId':n['nodeId'],'nodeName':n['nodeName'],'nodeType':n['nodeType'],'nodeTypeName':n['nodeTypeName'],'nodeAttribute':n.get('nodeAttribute'),'operatorSummary':n.get('operatorSummary'),'operatorRules':rules,'flags':n.get('flags'),'nodeSettings':n.get('nodeSettings'),'layoutSettings':n.get('layoutSettings')}
def san_edge(e):
    return {'edgeId':e['edgeId'],'source':e['source'],'target':e['target'],'sourceName':e['sourceName'],'targetName':e['targetName'],'name':e.get('name'),'orderId':e.get('orderId'),'flags':e.get('flags'),'conditionCount':e.get('conditionCount'),'conditions':e.get('conditions'),'condition':e.get('condition')}
snap={'schemaVersion':'1.0.0','kind':'source.application.snapshot','capturedAt':NOW,'sourceEvidenceCapturedAt':'2026-12-18 (eteams-config raw/normalized exports; Source IR snapshot)','liveMenuRecheckAt':NOW,'sourcePlatform':'eteams','sourceApplication':{'sourceApplicationId':sel['sourceApplicationId'],'name':sel['sourceApplicationName'],'url':'https://weapp.eteams.cn/cusapp/'+sel['sourceApplicationId'],'menuSource':'closure/runs/CLOSURE-BASELINE/eteams/candidate-menus'},'fingerprint':{'method':'sha256 of sorted (doc sha256 + path) for 5 forms + 5 workflows','sha256':load(OUT/'MIGRATION_CLOSURE_BASELINE.json')['selectedSourceApplication']['fingerprintSha256'],'documents':load(OUT/'MIGRATION_CLOSURE_BASELINE.json')['selectedSourceApplication']['documents']},'privacy':{'personalNames':'Named approvers are replaced by stable pseudonyms (SRC_NAMED_APPROVER_nn); real names are not written into this snapshot or delivery.','policy':'Only employee names in workflow operator itemName are pseudonymized; form field labels and generic role names retained.'},'forms':[],'workflows':[]}
for fid in FORM_IDS:
    fd=load(ROOT/'artifacts/source-ir'/forms[fid]['documentPath']); fields=[]
    for x in fd['fields']:
        ext=x.get('extensions',{}).get('eteams',{}); raw=ext.get('rawConfig') or {}
        fields.append({'fieldId':x['fieldId'],'name':x['name'],'controlType':x['controlType'],'required':x.get('required'),'readOnly':x.get('readOnly'),'hidden':x.get('hidden'),'display':x.get('display'),'defaultValue':x.get('defaultValue'),'options':[{'name':o.get('name') or o.get('value'),'value':o.get('value') if o.get('value') is not None else o.get('name'),'code':o.get('code') or o.get('key') or o.get('selectionId')} for o in (x.get('options') or [])],'subTableId':x.get('subTableId'),'order':x.get('order'),'formula':x.get('formula'),'validation':x.get('validation'),'conditions':x.get('conditions'),'relation':x.get('relation'),'format':raw.get('format'),'maxLen':raw.get('maxLen'),'placeholder':raw.get('placeholder'),'describe':raw.get('describe'),'rawConfig':raw})
    subs=[{'subTableId':s['subTableId'],'controlType':s.get('controlType'),'typeRaw':s.get('typeRaw'),'fieldIds':s.get('fieldIds'),'fieldCount':s.get('fieldCount'),'rawLabelHints':[ld.get('title') for ld in (s.get('extensions',{}).get('eteams',{}).get('rawConfig',{}).get('layoutDetail') or [])],'rawConfig':s.get('extensions',{}).get('eteams',{}).get('rawConfig')} for s in fd.get('subtables',[])]
    snap['forms'].append({'sourceFormId':fid,'name':forms[fid]['name'],'module':forms[fid]['module'],'designer':forms[fid]['designer'],'description':fd['form'].get('extensions',{}).get('eteams',{}).get('basic',{}).get('description'),'fieldCount':len(fields),'fields':fields,'subtables':subs,'relations':fd.get('relations',[]),'formulas':fd.get('formulas',[]),'dataRules':fd.get('dataRules',[]),'permissions':fd.get('permissions',[]),'views':fd.get('views',[]),'coverage':fd.get('coverage',{}),'sourceDocSha256':sha(ROOT/'artifacts/source-ir'/forms[fid]['documentPath'])})
for wid in WF_IDS:
    wd=load(ROOT/'artifacts/source-ir'/wfs[wid]['documentPath']); wf=wd['workflow']
    snap['workflows'].append({'sourceWorkflowId':wid,'name':wfs[wid]['name'],'mainFormId':wfs[wid].get('mainFormId'),'designerVersion':wf.get('designerVersion'),'categoryName':wfs[wid].get('categoryName'),'basic':wf.get('basic'),'formBinding':wf.get('formBinding'),'nodeCount':len(wd.get('nodes',[])),'edgeCount':len(wd.get('edges',[])),'conditionCount':wfs[wid].get('conditionCount'),'nodes':[san_node(n) for n in wd.get('nodes',[])],'edges':[san_edge(e) for e in wd.get('edges',[])],'permissions':wd.get('permissions',[]),'businessRules':wd.get('businessRules',[]),'actions':wd.get('actions',[]),'dataRules':wd.get('dataRules',[]),'sourceDocSha256':sha(ROOT/'artifacts/source-ir'/wfs[wid]['documentPath'])})
write('SOURCE_APPLICATION_SNAPSHOT.json',snap)
# inventory
full_inv={'schemaVersion':'1.0.0','generatedAt':NOW,'sourceApplicationId':sel['sourceApplicationId'],'sourceApplicationName':sel['sourceApplicationName'],'forms':[{'formId':f['sourceFormId'],'name':f['name'],'controlCount':f['fieldCount'],'subtableCount':len(f['subtables']),'formulaCount':len(f['formulas']),'validationRuleCount':sum(1 for r in f['dataRules'] if r.get('kind')=='field_validation'),'conditionRuleCount':sum(1 for r in f['dataRules'] if r.get('kind')=='field_condition'),'relationCount':len(f['relations']),'designer':f['designer']} for f in snap['forms']],'workflows':[{'workflowId':w['sourceWorkflowId'],'name':w['name'],'mainFormId':w['mainFormId'],'nodeCount':w['nodeCount'],'edgeCount':w['edgeCount'],'conditionCount':w['conditionCount']} for w in snap['workflows']],'totals':{'forms':len(snap['forms']),'workflows':len(snap['workflows']),'fields':sum(f['fieldCount'] for f in snap['forms']),'subtables':sum(len(f['subtables']) for f in snap['forms']),'fieldValidationRules':sum(sum(1 for r in f['dataRules'] if r.get('kind')=='field_validation') for f in snap['forms']),'fieldConditionRules':sum(sum(1 for r in f['dataRules'] if r.get('kind')=='field_condition') for f in snap['forms']),'workflowNodes':sum(w['nodeCount'] for w in snap['workflows']),'workflowEdges':sum(w['edgeCount'] for w in snap['workflows']),'workflowConditions':sum(w['conditionCount'] for w in snap['workflows'])}}
write('SOURCE_APPLICATION_INVENTORY.json',full_inv)
# dependencies
deps=[]; unresolved=[]
for f in snap['forms']:
    deps.append({'from':f['sourceFormId'],'fromType':'form','to':f['name']+':'+f['sourceFormId'],'toType':'form','relationType':'application_menu_owns_form','resolutionStatus':'resolved'})
    for s in f['subtables']: deps.append({'from':f['sourceFormId'],'to':'subtable:'+s['subTableId'],'relationType':'form_contains_subtable','resolutionStatus':'resolved'})
    for r in f['relations']:
        deps.append({'from':f['sourceFormId'],'to':str(r.get('targetFormId') or r.get('targetFormName') or r.get('name')),'relationType':'form_relation','resolutionStatus':'resolved' if r.get('targetFormId') else 'unresolved'})
for w in snap['workflows']:
    deps.append({'from':w['sourceWorkflowId'],'fromType':'workflow','to':w['mainFormId'],'toType':'form','relationType':'workflow_main_form_binding','resolutionStatus':'resolved' if w['mainFormId'] in FORM_IDS else 'unresolved'})
    for n in w['nodes']:
        for r in n.get('operatorRules',[]):
            if r.get('itemNamePseudonym') or r.get('includeTypeCN') in ('本人','审批发起人') or r.get('itemName') in ('本人','审批发起人','所有人'):
                deps.append({'from':w['sourceWorkflowId']+'/'+n['nodeId'],'to':'org_or_operator:'+str(r.get('itemNamePseudonym') or r.get('includeTypeCN') or r.get('itemName')),'relationType':'workflow_operator_rule','resolutionStatus':'mapped_to_test_account'})
write('SOURCE_APPLICATION_DEPENDENCIES.json',{'schemaVersion':'1.0.0','generatedAt':NOW,'dependencies':deps,'summary':{'total':len(deps),'resolved':sum(1 for d in deps if d['resolutionStatus']=='resolved'),'mappedToTestAccounts':sum(1 for d in deps if d['resolutionStatus']=='mapped_to_test_account'),'unresolved':sum(1 for d in deps if d['resolutionStatus']=='unresolved')},'policy':'All cross-resource dependencies of selected app are internal forms, subtables, workflows and test-account operator mappings. No external app/CRM relation exists. Org hierarchy semantics are explicitly mapped, not silently equated.'})
coverage={'schemaVersion':'1.0.0','generatedAt':NOW,'applicationId':sel['sourceApplicationId'],'fingerprintSha256':snap['fingerprint']['sha256'],'forms':[],'gaps':[],'summary':{}}
for f in snap['forms']:
    cov=f['coverage']; coverage['forms'].append({'formId':f['sourceFormId'],'name':f['name'],'fieldCount':f['fieldCount'],'subtableCount':len(f['subtables']),'sourceFieldsCaptured':cov.get('sourceFieldCount'),'validationRuleCount':sum(1 for r in f['dataRules'] if r.get('kind')=='field_validation'),'conditionRuleCount':sum(1 for r in f['dataRules'] if r.get('kind')=='field_condition'),'permissionsCollected':cov.get('permissionsCollected',False),'viewsCollected':cov.get('viewsCollected',False),'gaps':cov.get('gaps',[])})
    for g in cov.get('gaps',[]): coverage['gaps'].append({'scope':f['name'],**g})
coverage['summary']={'forms':len(snap['forms']),'formsWithCompleteCapturedFieldScope':sum(1 for f in snap['forms'] if f['coverage'].get('isCompleteForEnabledScope')),'fields':sum(f['fieldCount'] for f in snap['forms']),'subtables':sum(len(f['subtables']) for f in snap['forms']),'formLevelBusinessRulesCaptured':0,'formPermissionsCaptured':0,'viewsCaptured':0,'notes':['字段级配置（控件、必填、只读、显示、选项、子表、校验/条件原文）已从真实采集导出载入 Source IR 并冻结。','平台表单权限与列表视图未在原始采集中建模：保留 explicit gap，不臆造；目标端采用最小权限默认并单列验证状态。','19 条条件为字段级条件/校验计数（旧版逻辑），未发现独立表单级业务规则对象；全部 128 条 validation/condition 原文保留。']}
write('SOURCE_APPLICATION_COVERAGE.json',coverage)
# behavior expectations (source_config_expected only, no source runtime)
beh=['# SOURCE APPLICATION BEHAVIOR — 入职/转正/转岗（源配置预期）','',f'- 生成时间：{NOW}',f'- 源指纹：`{snap["fingerprint"]["sha256"]}`','- 证据等级：`source_config_expected` / `static_verified` only。未在泛微源端执行任何写入、审批或业务记录；不得声称 source_runtime_verified 或双端运行时等价。','','## 1. 表单与字段预期','']
for f in snap['forms']:
    req=sum(1 for x in f['fields'] if x['required']); ro=sum(1 for x in f['fields'] if x['readOnly'])
    beh+= [f"### {f['name']}（{f['sourceFormId']}）",'',f"- 控件 {f['fieldCount']}；必填 {req}；只读 {ro}；子表 {len(f['subtables'])}；公式 {len(f['formulas'])}；字段级校验/条件 {len(f['dataRules'])}。",'- 选项与默认值：']
    for x in f['fields']:
        if x['options']: beh.append(f"  - {x['name']}：{', '.join(str(o['value']) for o in x['options'])}")
    for s in f['subtables']: beh.append(f"- 子表：{s['rawLabelHints']}（{s['fieldCount']} 列）")
    beh.append('')
beh+=['## 2. 流程预期（源配置推导）','']
for w in snap['workflows']:
    beh.append(f"### {w['name']}（{w['sourceWorkflowId']}）")
    beh.append(f"- 主表单 `{w['mainFormId']}`；{w['nodeCount']} 节点、{w['edgeCount']} 边、{w['conditionCount']} 条件。")
    for n in w['nodes']:
        ops='; '.join(sorted({str(r.get('itemNamePseudonym') or r.get('includeTypeCN') or r.get('itemName') or '所有可发起人') for r in n.get('operatorRules',[])}))
        beh.append(f"- {n['nodeName']} [{n['nodeTypeName']}] 参与者：{ops or '无（结束）'}")
    beh.append('- 线性边：'+'；'.join(f"{e['sourceName']}→{e['targetName']}" for e in w['edges']))
    beh.append('')
beh+=['## 3. 业务验收预期（以虚构数据在目标端验证）','','| 场景 | 源配置证据 | 预期 |','|---|---|---|','| 表单必填校验 | 各字段 validation.required | 缺少必填字段提交被拒；补齐后可提交 |','| 单选/下拉/复选选项 | 字段 options 原文 | 目标选项 key/value 与源一一对应，按源值提交并回读 |','| 日期/数字/金额/电话/附件/签名类型 | 字段 controlType + rawConfig | 目标控件类型与格式语义等价；非法值按平台等价校验处理 |','| 子表（转正考核、离职交接两子表） | subtables 2+1 | 可录入多行子表；字段值独立回读 |','| 实习/入职审批 | 4 节点 START→风控→内控→END；指定审批人 | 按显式角色映射，测试账号逐级审批到 COMPLETED |','| 转岗审批 | 5 节点 START→管理→王总→潘总→END | 按映射账号逐级审批到 COMPLETED |','| 转正审批 | 6 节点，含 1 级“上级逐级审批” | 上级代理映射到测试审批账号；逐级审批到 COMPLETED |','| 离职申请 | 6 节点，含 1 级“上级逐级审批” | 逐级审批到 COMPLETED |','| 离职交接 | 8 节点 + 2 子表 + 签名 | 审批到 COMPLETED；子表、签名回读 |','| 权限/字段只读 | 字段 readOnly 与最小权限策略 | 默认不向正式员工开放；测试账号可用；越权/未授权写被拒 |','','## 4. 限制','- 源字段级 conditions/validation 为真实原文，但部分为旧版字段事件配置，不自动等价于目标端复杂 DSL；目标端仅对可证明的部分映射，未证明部分标记 unsupported/unverified。','- 组织架构与“上级逐级审批”语义不在目标端复刻：采用显式测试账号代理映射，跨部门隔离标记不适用/未验证。','- 真实员工通知/待办、真实审批、真实业务数据均禁止。']
(OUT/'SOURCE_APPLICATION_BEHAVIOR.md').write_text('\n'.join(beh)+'\n',encoding='utf-8')
print('source artifacts written; forms',len(snap['forms']),'wfs',len(snap['workflows']),'named operators pseudonymized',len(PSEUDO))
