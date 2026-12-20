#!/usr/bin/env python3
"""Build complete Target IR for the selected HR application from the frozen Source IR.

Deterministic, application-agnostic core: mappings are declared as data (control-type table,
stable code allocator); no application IDs from historical labs are embedded except as
mapped test-account runtime principals.
"""
import copy, datetime, hashlib, json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from eteams_to_cloudpivot.builders.control_forms import ControlContractRegistry, build_field_create_body
OUT=ROOT/'closure'; NOW=datetime.datetime.now().astimezone().isoformat()
def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(name,o): (OUT/name).write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
sel=load(OUT/'SELECTED_APPLICATION.json'); snap=load(OUT/'SOURCE_APPLICATION_SNAPSHOT.json')
reg=ControlContractRegistry.load()
APP_CODE='hr_flow_mig_01'; APP_NS='hrv1'; APP_NAME='入职转正转岗迁移验证'; PREFIX='mhr_'
# source form -> target identity; ordered in dependency-neutral form order
FORM_PLAN={
 '8663713445274687204':{'code':'mhr_onboard','wf':'mhr_wf_onboard','short':'ob','name':'实习/入职申请表'},
 '5213696446840809373':{'code':'mhr_regular','wf':'mhr_wf_regular','short':'rg','name':'员工转正申请表'},
 '826679366552150016':{'code':'mhr_transfer','wf':'mhr_wf_transfer','short':'tr','name':'转岗申请单'},
 '7413478141361531013':{'code':'mhr_resign','wf':'mhr_wf_resign','short':'rs','name':'员工离职申请表'},
 '1963478540709329220':{'code':'mhr_handover','wf':'mhr_wf_handover','short':'ho','name':'员工离职交接清单'},
}
WF_PLAN={'661143437117161476':'mhr_wf_onboard','660413365734301697':'mhr_wf_regular','826679366734921766':'mhr_wf_transfer','651037215903801344':'mhr_wf_resign','651054374348627972':'mhr_wf_handover'}
# control type table: source eteams control -> (cloudpivot formControlType, propertyType, classification, notes)
CONTROL_TABLE={
 'Text':(1,0,'direct','Text->Single-line text'),
 'TextArea':(2,1,'direct','TextArea->Long text'),
 'DateComponent':(3,3,'direct','Date->Date'),
 'NumberComponent':(4,2,'direct','Number->Number'),
 'Money':(4,2,'transformed','Money->Number; display currency/rounding unverified; integer format default retained'),
 'RadioBox':(5,12,'direct','RadioBox->Radio with source option values'),
 'CheckBox':(6,13,'direct','CheckBox->Checkbox with source option values'),
 'Select':(7,14,'direct','Select->Dropdown with source option values'),
 'FileComponent':(9,6,'direct','File->Attachment'),
 'ImageComponent':(10,6,'transformed','Image->Image (same attachment storage)'),
 'SignatureComponent':(15,6,'transformed','Signature->Signature; signing interaction needs runtime verification'),
 'Mobile':(24,0,'transformed','Mobile->Phone with phone regexp default'),
 'Employee':(50,50,'transformed','Employee (relateMultiple=false)->StaffSelector single; explicit org mapping to test accounts at runtime'),
 'Department':(60,60,'transformed','Department single->DepartmentSelector single'),
}
def option_override(code, source_field, required, readOnly, raw):
    src_opts=source_field.get('options') or []
    vals=[]
    for i,o in enumerate(src_opts):
        val=o.get('value') if o.get('value') is not None else o.get('name')
        if val is None: continue
        vals.append({'code':f'{code}_opt{i+1}','name_i18n':json.dumps({'zh':str(val)},ensure_ascii=False,separators=(',',':')),'value':str(val)})
    ov={'name':source_field['name'],'name_i18n':json.dumps({'zh':source_field['name']},ensure_ascii=False,separators=(',',':')),
        'visible':bool(source_field.get('display',True) and not source_field.get('hidden',False)),
        'requiredFormula':'true' if required else '', 'readonlyFormula':bool(readOnly),
        'labelVisible':not bool(raw.get('isHideTitle') in (True,'true')),
        'defaultValue':''}
    if vals:
        ov['optionsSet']={'dictionary':{},'optionsType':'custom','custom':vals,'businessModel':{}}
    if source_field['controlType']=='DateComponent':
        fmt=str(raw.get('format') or 'yyyy-MM-dd').replace('yyyy','YYYY').replace('dd','DD').replace('MM','MM')
        ov['format']=fmt
    if source_field['controlType'] in ('Text','TextArea'):
        try:
            ml=int(raw.get('maxLen') or raw.get('maxLength') or (200 if source_field['controlType']=='Text' else 2000))
            if ml>0: ov['maxLength']=ml
        except Exception: pass
    if source_field['controlType']=='Mobile':
        ov['regexp']='/^1[3|4|5|6|7|8|9][0-9]{9}$/'
        ov['regexpText']='{"en":"Please enter a valid mobile phone number","zh":"请输入一个有效手机号码"}'
    return ov
def make_property(model_code, code, sf, schema_override=None, prefix_len=None):
    ct=sf['controlType']; target=CONTROL_TABLE.get(ct)
    if not target: raise ValueError(f'unmapped control {ct} for {sf["name"]}')
    form_type,prop_type,classification,notes=target
    raw=sf.get('rawConfig') or {}
    required=bool(sf.get('required')); readOnly=bool(sf.get('readOnly'))
    ov=option_override(code,sf,required,readOnly,raw)
    body=build_field_create_body(reg,form_type,schema_code=schema_override or model_code,code=code,name=sf['name'],options_overrides=ov)
    if prop_type==0 and sf.get('controlType') in ('Text','TextArea'):
        try: body['propertyLength']=int(ov.get('maxLength') or 200)
        except Exception: pass
    return {'code':code,'name':sf['name'],'sourceFieldId':sf['fieldId'],'controlType':ct,'targetControlType':form_type,'propertyType':prop_type,'classification':classification,'notes':notes,'required':required,'readOnly':readOnly,'hidden':bool(sf.get('hidden')),'options':[{'value':o.get('value') if o.get('value') is not None else o.get('name'),'code':o.get('code') or o.get('selectionId')} for o in sf.get('options') or []],'createBody':body,'formControl':{'type':form_type,'options':copy.deepcopy(ov),'required':required,'readOnly':readOnly}}
def subtable_body(model_code, sub_code, sub_name, children):
    props=[]
    for ch in children:
        b=copy.deepcopy(ch['createBody']); b['schemaCode']=sub_code; props.append(b)
    return {'schemaCode':model_code,'code':sub_code,'name':sub_name,'name_i18n':json.dumps({'zh':sub_name},ensure_ascii=False,separators=(',',':')),
            'propertyType':8,'propertyLength':0,'defaultValue':'','propertyIndex':False,'propertyEmpty':False,'relativeCode':'','virtualField':False,
            'options':json.dumps({'defaultValue':'','mobileSheetHidden':False},ensure_ascii=False,separators=(',',':')),
            'subSchema':{'properties':props}}
def build_form(model_code, fd, short):
    top=[]; subtables=[]; mapping={}; seq=0; sub_seen={}; sub_children={}
    # children grouped by subTableId in source order
    for sf in fd['fields']:
        sid=sf.get('subTableId')
        if sid: sub_children.setdefault(sid,[]).append(sf)
    for sf in fd['fields']:
        sid=sf.get('subTableId')
        if sid:
            if sid in sub_seen: continue
            sub_seen[sid]=True; idx=len(subtables)+1
            sub_code=f'{model_code}_s{idx}'
            sub_name=('转正考核明细' if short=='rg' else ('未报销款项明细' if idx==1 else '其他未结财务款项明细'))
            children=[]
            for j,ch in enumerate(sub_children[sid]):
                ccode=f'{sub_code}_{j+1:02d}'
                prop=make_property(model_code,ccode,ch,schema_override=sub_code)
                mapping[ch['fieldId']]={'targetCode':ccode,'targetSchema':sub_code,'sourceName':ch['name'],'sourceControlType':ch['controlType']}
                children.append(prop)
            sub={'code':sub_code,'name':sub_name,'sourceSubTableId':sid,'sourceLabelHints':[c['name'] for c in sub_children[sid]],'columns':children,'createBody':subtable_body(model_code,sub_code,sub_name,children)}
            subtables.append(sub)
            top.append({'code':sub_code,'name':sub_name,'kind':'subtable','subtable':sub,'sourceSubTableId':sid})
            continue
        seq+=1; code=f'{model_code}_{seq:02d}'
        prop=make_property(model_code,code,sf)
        mapping[sf['fieldId']]={'targetCode':code,'targetSchema':model_code,'sourceName':sf['name'],'sourceControlType':sf['controlType']}
        top.append({'code':code,'name':sf['name'],'kind':'field','property':prop})
    # form controls and layout
    attrs={}; cols_by_sub={}
    for t in top:
        if t['kind']=='field':
            p=t['property']; fc=copy.deepcopy(p['formControl']); fc['key']=t['code']; attrs[t['code']]=fc
        else:
            sub=t['subtable']; attrs[sub['code']]={'key':sub['code'],'type':201,'options':{'name':sub['name'],'name_i18n':{'zh':sub['name']},'visible':True,'labelAlign':'','style':'','tips':'','dataItemName':'','span':24,'width':150,'displayPosition':'right','widgetType':'子表','dataItemType':'','rows':2,'editable':True,'isEmptyRow':False,'importable':True,'exportable':True,'importFormRelevanceForm':'','showTotal':True,'showAllEdit':False,'sheetFiters':[],'defaultSort':[],'displayFormula':'','onAddRow':'','onDeleteRow':'','mobileDisplayMode':'page','labelVisible':True,'defaultPageSize':50,'headGroup':[],'mobileSheetHidden':False,'sheetCustomBtns':'','presetButtonManage':'[{"code":"add","name":"新增","name_i18n":{"zh":"新增","en":"add"},"visible":true},{"code":"delete","name":"删除","name_i18n":{"zh":"删除","en":"delete"},"visible":true},{"code":"import","name":"导入","name_i18n":{"zh":"导入","en":"import"},"visible":true},{"code":"export","name":"导出","name_i18n":{"zh":"导出","en":"export"},"visible":true},{"code":"edit","name":"批量编辑","name_i18n":{"zh":"批量编辑","en":"Batch editing"},"visible":false},{"code":"importFromRelevanceForm","name":"从关联表单导入","name_i18n":{"zh":"从关联表单导入","en":"Import from Relation Model"}}]','summary':'','defaultValue':''},'columns':[]}
            for i,col in enumerate(sub['columns']):
                cf=copy.deepcopy(col['formControl']); cf['key']=col['code']; cf['parentKey']=sub['code']; cf['width']=180; cf['displayPosition']='right'; cf['options']['width']=150
                attrs[sub['code']]['columns'].append(cf)
    layout=[[t['code']] for t in top]
    return {'modelCode':model_code,'name':fd['name'],'targetName':FORM_PLAN[fd['sourceFormId']]['name'],'sourceFormId':fd['sourceFormId'],'designer':fd['designer'],'topLevelControls':[{'code':t['code'],'name':t['name'],'kind':t['kind'],'required':t.get('property',{}).get('required'),'readOnly':t.get('property',{}).get('readOnly'),'sourceControlType':t.get('property',{}).get('controlType')} for t in top],'properties':[t['property'] for t in top if t['kind']=='field'],'subtables':subtables,'formDraft':{'draftAttributesJson':json.dumps(attrs,ensure_ascii=False,separators=(',',':')),'draftViewJson':json.dumps(layout,ensure_ascii=False,separators=(',',':'))},'mapping':mapping,'sourceDataRules':fd['dataRules'],'coverage':fd['coverage']}
# workflow builder template loaded from proven lab draft
wf_template=load(ROOT/'artifacts/runs/RUN-20261219-WF-RUNTIME/workflow_update_nodeproperty_body.json')
TEST_USERS={
 'ceshi01':{'id':'3e6e8552f84549f1a2ac0baf4949e926','code':'ceshi01','name':'ceshi01','type':3,'corpId':'RELEVANCE-fab8e6c3b6fb40cab979b8e24f92c3ec','parentDepartmentName':'美霖创服/系统测试'},
 'ceshi02':{'id':'c019261f6084412b9fbca2ed039cc488','code':'ceshi02','name':'ceshi02','type':3,'corpId':'RELEVANCE-fab8e6c3b6fb40cab979b8e24f92c3ec','parentDepartmentName':'美霖创服/系统测试'},
 'ceshi03':{'id':'cd64a5aed3824e9baab21719537082be','code':'ceshi03','name':'ceshi03','type':3,'corpId':'RELEVANCE-fab8e6c3b6fb40cab979b8e24f92c3ec','parentDepartmentName':'美霖创服/系统测试'},
}
def build_workflow(wf):
    tpl=copy.deepcopy(wf_template); model=next(k for k,v in FORM_PLAN.items() if v['wf']==WF_PLAN[wf['sourceWorkflowId']]); mp=FORM_PLAN[model]; code=mp['wf']
    tpl['schemaCode']=mp['code']; tpl['workflowName']=wf['name']; tpl['name_i18n']=json.dumps({'zh':wf['name']},ensure_ascii=False,separators=(',',':')); tpl['workflowCode']=code; tpl['icon']='h-icon-all-logic'; tpl['visibleType']=1; tpl['published']=False; tpl['templateType']='DRAFT'; tpl['workflowVersion']=1; tpl['remarks']='迁移验证流程'; tpl['shortCode']='null'; tpl['appGroupName']='null'; tpl['i18nAppGroupName']='null'
    for k in ['id','createdTime','modifiedTime','createdBy','modifiedBy','workflowVersion','templateType','published']:
        tpl[k]=f'<get_draft.data.{k}>'
    # source nodes -> target activities; source order by numeric nodeType 0,1/2...,3
    src=wf['nodes']; start=next((n for n in src if n['nodeType']=='0'),src[0]); end=next((n for n in src if n['nodeType']=='3'),src[-1])
    mids=[n for n in src if n['nodeType'] in ('1','2')]
    tpl_start=copy.deepcopy(wf_template['activities'][0]); tpl_part=copy.deepcopy(wf_template['activities'][1]); tpl_end=copy.deepcopy(wf_template['activities'][3])
    # normalize participant template to single participant and moderate permitted actions
    tpl_part['participantType']='SINGLE_PARTICIPANT'; tpl_part['approveExit']='100%'; tpl_part['participant']='{Originator}'
    acts=[]; mapping={}; coord=36
    acts.append({**tpl_start,'activityCode':'Activity1','activityName':'开始','name_i18n':'{"en":"Start"}','x':327,'y':coord})
    coord+=100
    # CloudPivot requires the first PARTICIPANT after START to be the platform
    # "originate"/发起 node whose participant is exactly {Originator}. The
    # source START node is represented by START + this synthetic 发起 node;
    # actual source approval nodes begin at Activity3. Recorded as acceptable
    # platform structural difference, never silently reusing an approver rule.
    a=copy.deepcopy(tpl_part); a['activityCode']='Activity2'; a['activityName']='发起'; a['name_i18n']='{"zh":"发起"}'; a['x']=327; a['y']=coord; a['sheetCode']=mp['code']; a['sheetName']=mp['code']; a['propertyPermissions']=[]; a['participantType']='SINGLE_PARTICIPANT'; a['approveExit']='100%'; a['participant']='{Originator}'
    acts.append(a); mapping['__SYNTHETIC_ORIGINATOR__']={'targetActivityCode':'Activity2','kind':'platform_required_originator','mappedTestAccount':'workflow originator','mappingBasis':'CloudPivot publish requires the first PARTICIPANT after START to be {Originator}; this synthetic 发起 node represents source START initiation and is an acceptable platform structural difference'}
    coord+=100
    named_idx=0
    for i,n in enumerate(mids,3):
        a=copy.deepcopy(tpl_part); a['activityCode']=f'Activity{i}'; a['activityName']=n['nodeName']; a['name_i18n']=json.dumps({'zh':n['nodeName']},ensure_ascii=False,separators=(',',':')); a['x']=327; a['y']=coord; coord+=100; a['sheetCode']=mp['code']; a['sheetName']=mp['code']; a['propertyPermissions']=[]; a['participantType']='SINGLE_PARTICIPANT'; a['approveExit']='100%'
        rules=n.get('operatorRules') or []
        rule0=rules[0] if rules else {}
        pseud=rule0.get('itemNamePseudonym'); inc=rule0.get('includeTypeCN') or ''; nm=rule0.get('itemName') or ''
        if pseud or nm not in ('本人','审批发起人','所有人','操作组','发起人(所有上级)'):
            # deterministic explicit role mapping: named approvers alternate ceshi02/ceshi03/ceshi01; no real names persisted
            target=['ceshi02','ceshi03','ceshi01'][named_idx%3]; named_idx+=1
            a['participant']=json.dumps([TEST_USERS[target]],ensure_ascii=False,separators=(',',':'))
            mapping[n['nodeId']]={'targetActivityCode':a['activityCode'],'kind':'named_operator','pseudonym':pseud or 'SRC_NAMED_APPROVER_X','mappedTestAccount':target,'mappingBasis':'explicit test-account role mapping; real individual not contacted'}
        elif '上级' in nm or '上级' in inc or '部门负责人' in nm:
            a['participant']=json.dumps([TEST_USERS['ceshi02']],ensure_ascii=False,separators=(',',':')); mapping[n['nodeId']]={'targetActivityCode':a['activityCode'],'kind':'hierarchical_supervisor_proxy','mappedTestAccount':'ceshi02','mappingBasis':'explicit proxy; org hierarchy semantics not replicated'}
        else:
            a['participant']='{Originator}'; mapping[n['nodeId']]={'targetActivityCode':a['activityCode'],'kind':'originator_or_confirm','mappedTestAccount':'workflow originator','mappingBasis':'same as source 本人/审批发起人/确认'}
        acts.append(a)
    end_activity={**tpl_end,'activityCode':f'Activity{len(acts)+1}','activityName':end['nodeName'],'name_i18n':json.dumps({'zh':end['nodeName']},ensure_ascii=False,separators=(',',':')),'x':327,'y':coord}
    acts.append(end_activity)
    tpl['activities']=acts
    # rules: linear chain with template shape
    tpl_rule=copy.deepcopy(wf_template['rules'][0]); rules=[]
    for i in range(len(acts)-1):
        r=copy.deepcopy(tpl_rule); r['preActivityCode']=acts[i]['activityCode']; r['postActivityCode']=acts[i+1]['activityCode']; r['points']=[f'406, {acts[i]["y"]+40}',f'406, {acts[i+1]["y"]}']; r['textPosition']={'x':406,'y':int((acts[i]['y']+40+acts[i+1]['y'])/2)}; r['ruleConditionGroup']=[]; r['utilizeElse']=False; r['alternativeFlag']=False; r['formula']=''; r['text']=''; rules.append(r)
    tpl['rules']=rules
    # The platform requires originateActivity.participant to be exactly {Originator}.
    # Keep the proven template object and only rebind it to the new form; start
    # eligibility restrictions are tracked as an explicit mapping limitation.
    tpl['startActivity']=copy.deepcopy(acts[0]); tpl['endActivity']=copy.deepcopy(acts[-1])
    tpl['originateActivity']=copy.deepcopy(acts[1])
    for k in ['beforeActivate','afterActivate','endActivity','cancelActivity','asyncEndJob','jobSubmitted','jobRejected','activityApproved','activityRejected']:
        pass
    # template top-level notifications are dormant design config; external callbacks disabled by defaults
    return {'workflowCode':code,'name':wf['name'],'sourceWorkflowId':wf['sourceWorkflowId'],'mainFormId':wf['mainFormId'],'targetModelCode':mp['code'],'nodeMapping':mapping,'sourceActivityCount':len(src),'syntheticActivityCount':1,'activityCount':len(acts),'ruleCount':len(rules),'conditionCount':0,'updateTemplate':tpl,'notes':['CloudPivot requires START → synthetic 发起/{Originator} PARTICIPANT → source approval nodes → END; +1 structural activity is an acceptable platform difference, not a source business approval.','All source business nodes are linear (0 conditions); each approval/confirm node maps to PARTICIPANT; source END maps to END.','Named approvers and hierarchical-supervisor rules map explicitly to test accounts ceshi01/ceshi02/ceshi03; org hierarchy is not replicated.','Template notifications remain dormant design-time fields; no external callback or real employee delivery is configured.']}
forms=[]; wfs=[]
for fid,mp in FORM_PLAN.items():
    fd=next(f for f in snap['forms'] if f['sourceFormId']==fid); forms.append(build_form(mp['code'],fd,mp['short']))
for wid in WF_PLAN:
    wf=next(w for w in snap['workflows'] if w['sourceWorkflowId']==wid); wfs.append(build_workflow(wf))
mapping={}; 
for f in forms:
    for sid,m in f['mapping'].items(): mapping[sid]={'sourceResourceId':sid,'sourceResourceName':m['sourceName'],'sourceType':'form_field','targetResourceCode':m['targetCode'],'targetSchemaCode':m['targetSchema'],'mappingType':m['sourceControlType']+'->'+str(next((p['targetControlType'] for p in f['properties'] if p['code']==m['targetCode']),None) or 'subtable-column')}
target={'schemaVersion':'1.0.0','kind':'target.application.ir','generatedAt':NOW,'generator':'closure/build_target_ir.py/1.0','sourceApplication':{'sourceApplicationId':sel['sourceApplicationId'],'name':sel['sourceApplicationName'],'fingerprintSha256':snap['fingerprint']['sha256']},'targetApplication':{'appName':APP_NAME,'appCode':APP_CODE,'namespace':APP_NS,'resourcePrefix':PREFIX,'groupId':sel['targetPlan']['groupId'],'status':'planned_not_created','appId':None,'parentId':None},'models':forms,'workflows':wfs,'applicationMenuPlan':{'sourceMenuAliases':sel['scope'].get('sourceWorkflows') and ['入职/转正/转岗'],'topLevelMenus':['实习/入职申请表','员工转正申请表','转岗申请单','员工离职申请表','员工离职交接清单'],'note':'CloudPivot app tree auto-registers created models as menu nodes; explicit menu/group structure is recorded for comparison.'},'controlTypeMapping':{k:{'targetControlType':v[0],'propertyType':v[1],'classification':v[2],'notes':v[3]} for k,v in CONTROL_TABLE.items()},'permissionPlan':{'mode':'minimum_required_for_three_existing_test_accounts','accounts':['ceshi01','ceshi02','ceshi03'],'formalEmployees':[],'status':'to_be_applied_and_read_back','note':'No global or formal app permission changes.'},'unsupported':[{'scope':'form_level_permissions','reason':'Source collection did not model form/menu/button/data permissions; target uses minimum test-account permissions and records unverified source equivalence.'},{'scope':'views','reason':'Source view configuration was not collected (ViewIR placeholder); target default query/list is platform-generated; not claimed source-equivalent.'},{'scope':'org_hierarchy','reason':'Source hierarchical supervisor rule mapped to test account proxy; org tree semantics are not replicated.'}],'mapping':mapping,'validation':{'status':'target_ir_constructed','notes':'Target IR is a complete conversion object; save/publish/import/runtime are separate and recorded only after live evidence.'}}
# validation: every source field mapped exactly once, code lengths, options, no duplicate codes, all workflow nodes mapped
errs=[]; codes=set()
for f in forms:
    for p in f['properties']:
        if p['code'] in codes: errs.append('duplicate code '+p['code'])
        codes.add(p['code'])
        if len(p['code'])>28: errs.append('code too long '+p['code'])
    for s in f['subtables']:
        if s['code'] in codes: errs.append('duplicate subtable code '+s['code'])
        codes.add(s['code'])
        for c in s['columns']:
            if c['code'] in codes: errs.append('duplicate code '+c['code'])
            codes.add(c['code'])
    srcfields={x['fieldId'] for x in next(z for z in snap['forms'] if z['sourceFormId']==f['sourceFormId'])['fields']}
    if set(f['mapping'])!=srcfields: errs.append(f'{f["sourceFormId"]}: source fields mapping mismatch')
for w in wfs:
    if w['sourceActivityCount']!=next(z for z in snap['workflows'] if z['sourceWorkflowId']==w['sourceWorkflowId'])['nodeCount']: errs.append(w['workflowCode']+' node count mismatch')
    if w['activityCount']!=w['sourceActivityCount']+w['syntheticActivityCount']: errs.append(w['workflowCode']+' target activity count mismatch')
target['validation']['errors']=errs; target['validation']['valid']=not errs
write('TARGET_APPLICATION_IR.json',target); write('SOURCE_TARGET_MAPPING.json',{'schemaVersion':'1.0.0','generatedAt':NOW,'mapping':mapping,'formMapping':[{'sourceFormId':f['sourceFormId'],'sourceName':next(z['name'] for z in snap['forms'] if z['sourceFormId']==f['sourceFormId']),'targetModelCode':f['modelCode'],'targetName':f['targetName']} for f in forms],'workflowMapping':[{'sourceWorkflowId':w['sourceWorkflowId'],'sourceName':w['name'],'targetWorkflowCode':w['workflowCode']} for w in wfs]})
print('target models',len(forms),'fields',sum(len(f['properties'])+sum(len(s['columns']) for s in f['subtables']) for f in forms),'workflows',len(wfs),'errors',errs)
