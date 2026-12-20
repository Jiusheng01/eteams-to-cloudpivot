import json, pathlib, hashlib, datetime, re
ROOT=pathlib.Path(r'D:\奥哲迁移\自动化\migration-framework')
OUT=ROOT/'closure'; OUT.mkdir(exist_ok=True)
NOW=datetime.datetime.now().astimezone().isoformat()
def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(p,o): pathlib.Path(p).write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
sidx=load(ROOT/'artifacts/source-ir/index.json'); sforms={f['formId']:f for f in sidx['forms']}; swfs={w['workflowId']:w for w in sidx['workflows']}
# ---------------- CloudPivot inventory ----------------
invdir=OUT/'artifacts/cloudpivot/inventory'; apps=load(invdir/'apps_compact.json')['apps']; summ=load(invdir/'apps_summary.json')['apps']
cp_apps=[]
for a,s in zip(apps,summ):
    cp_apps.append({**{k:a.get(k) for k in ['id','code','name','appNameSpace','groupId','enabled','publish','deleted','createdTime','modifiedTime']},'models':s['models'],'workflows':s['workflows'],'queries':s['queries'],'otherResources':s['other'],'evidence':'closure/artifacts/cloudpivot/inventory/trees_'+hashlib.sha256(a['code'].encode()).hexdigest()[:10]+'.json'})
cp={'schemaVersion':'1.0.0','kind':'cloudpivot.application.inventory','capturedAt':NOW,'source':'live read-only GET /api/api/app/apppackage/list_all + apppackage/trees?expandAll=true + appgroup/list/v2 via existing admin CDP page','appCount':len(cp_apps),'apps':cp_apps,'notes':['CloudPivot 8.6.51; 17 existing apps observed; 33 BizModel nodes across apps.','No formal app was modified; all calls were read-only GET.']}
write(OUT/'CLOUDPIVOT_APPLICATION_INVENTORY.json',cp)
# ---------------- eteams inventory ----------------
base=OUT/'runs/CLOSURE-BASELINE/eteams'
menu_files=list((base/'candidate-menus').glob('menus_*.json'))+[base/'app-inventory/cusapp_allMenus_shiwu.json',base/'app-inventory/cusapp_allMenus_zhuxian.json']
et_apps=[]; app_objects={}
for p in menu_files:
    d=load(p)['data']; app_objects[d['id']]=d
# appInfo names & status from app-inventory captured where available
for aid in ['1257520330771177473','1300918175082012673']:
    ip=base/'app-inventory'/('cusapp_appInfo_'+('shiwu' if aid=='1257520330771177473' else 'zhuxian')+'.json')
    if ip.exists(): app_objects[aid].update({k:load(ip)['data'].get(k) for k in ['enabled','publish','appComment','appAngle','classificationId']})
# nested menu helper
for aid,d in sorted(app_objects.items(), key=lambda kv:kv[1].get('appName','')):
    flat=[]; forms=set(); wfs=set()
    def walk(ms,path=[]):
        for m in ms or []:
            t=m.get('pageType') or ''; nm=m.get('menuName') or m.get('showName'); pid=str(m.get('pageId') or '')
            row={'menuId':m.get('id'),'name':nm,'type':t,'pageId':pid,'sort':m.get('sort'),'path':' / '.join([*path,nm or '']) if nm else '/'.join(path)}
            flat.append(row)
            if t=='formdatareport':
                if pid in sforms: forms.add(pid)
                else:
                    for f in sidx['forms']:
                        if f['name']==nm: forms.add(f['formId'])
            if t.startswith('workflow/') and pid in swfs: wfs.add(pid)
            walk(m.get('children') or [], [*path,nm] if nm else path)
    walk(d.get('cusAppMenus') or [])
    for wid in list(wfs):
        mf=str(swfs[wid].get('mainFormId') or '')
        if mf in sforms: forms.add(mf)
    pages=[x for x in flat if x['type'] not in ('dir','line','setting') and not x['type'].startswith('settings')]
    et_apps.append({'sourceApplicationId':aid,'name':d.get('appName'),'menuAlias':d.get('refferName'),'url':'https://weapp.eteams.cn/cusapp/'+aid,'enabled':d.get('enabled',1),'publishFlag':d.get('publish'),'menuItemCount':len(flat),'topLevelMenus':[m.get('menuName') for m in d.get('cusAppMenus') or [] if m.get('pageType') not in ('line',)],'pages':pages,'sourceFormIds':sorted(forms),'sourceForms':[{'formId':fid,'name':sforms[fid]['name'],'fieldCount':sforms[fid]['fieldCount'],'subtableCount':sforms[fid]['subtableCount'],'relationCount':sforms[fid]['relationCount'],'formulaCount':sforms[fid]['formulaCount'],'dataRuleCount':sforms[fid]['dataRuleCount']} for fid in sorted(forms)],'sourceWorkflowIds':sorted(wfs),'sourceWorkflows':[{'workflowId':wid,'name':swfs[wid]['name'],'nodeCount':swfs[wid]['nodeCount'],'edgeCount':swfs[wid]['edgeCount'],'conditionCount':swfs[wid]['conditionCount']} for wid in sorted(wfs)],'menuTree':flat})
et={'schemaVersion':'1.0.0','kind':'eteams.application.inventory','capturedAt':NOW,'source':'live read-only GET /api/cusapp/app/allMenus (appId) and /api/cusapp/app/appInfo, cross-checked to Source IR built from captured eteams-config exports (2026-12-18)','appCount':len(et_apps),'applications':et_apps,'captureLimits':['Application-level eteams permission/usage scope APIs were not collected; menu tree and form/workflow config are captured.','Source IR field-level snapshot is from captured 2026-12-18 raw export; live recheck on 2026-12-20 confirms the menu/form/workflow bindings, not a full field-by-field drift diff.']}
write(OUT/'ETEAMS_APPLICATION_INVENTORY.json',et)
# ---------------- status classification ----------------
status={'schemaVersion':'1.0.0','generatedAt':NOW,'method':'Compare eteams app menu->Source IR resources against 17 CloudPivot apps/models read live; name, resource, and id evidence; no prefix-only inference.','applications':[]}
for a in et_apps:
    aid=a['sourceApplicationId']; fn={f['name'] for f in a['sourceForms']}; wn={w['name'] for w in a['sourceWorkflows']}
    cp_matches=[]; cp_wf=[]
    for c in cp_apps:
        for m in c['models']:
            if m['name'] in fn: cp_matches.append({'cpApp':c['code'],'modelCode':m['code'],'name':m['name']})
        for w in c['workflows']:
            if w['name'] in wn: cp_wf.append({'cpApp':c['code'],'workflowCode':w['code'],'name':w['name']})
        # Also check model code equal source form id (historical migration convention)
        for m in c['models']:
            if m['code'] in {f['formId'] for f in a['sourceForms']}: cp_matches.append({'cpApp':c['code'],'modelCode':m['code'],'name':m['name'],'match':'sourceFormId'})
    total=len(fn)+len(wn); matched=len({x['name'] for x in cp_matches})+len({x['name'] for x in cp_wf})
    if a['menuItemCount']==0 or (not a['sourceForms'] and not a['sourceWorkflows']):
        st='uncertain'; reason='No mappable form/workflow pages in current menu response; cannot prove migrated or unmigrated.'
    elif matched==0:
        st='not_migrated'; reason='No matching formal CloudPivot model/form/workflow name or source form ID was found in current target inventory.'
    elif matched>=total:
        st='migrated'; reason='All identified source resources have matching names in CloudPivot apps; still requires field-level proof.'
    else:
        st='partially_migrated'; reason=f'{matched}/{total} source resources have name matches in existing CloudPivot apps.'
    status['applications'].append({'sourceApplicationId':aid,'name':a['name'],'classification':st,'reason':reason,'sourceFormCount':len(fn),'sourceWorkflowCount':len(wn),'sourceResourceCount':total,'matchedResourceCount':matched,'cpNameMatches':cp_matches,'cpWorkflowMatches':cp_wf,'candidateEligible':st=='not_migrated','evidence':['ETEAMS_APPLICATION_INVENTORY.json','CLOUDPIVOT_APPLICATION_INVENTORY.json','closure/artifacts/cloudpivot/inventory/apps_summary.json']})
write(OUT/'APPLICATION_MIGRATION_STATUS.json',status)
# markdown status
md=['# 泛微 → 云枢 应用迁移状态盘点','',f'- 生成时间：{NOW}',f'- 泛微自定义应用：{len(et_apps)}；云枢现有应用：{len(cp_apps)}',f'- 方法：{status["method"]}','','| 泛微应用 | 源表单 | 源流程 | 匹配资源 | 分类 | 理由 |','|---|---:|---:|---:|---|---|']
for x in status['applications']: md.append(f"| {x['name']} | {x['sourceFormCount']} | {x['sourceWorkflowCount']} | {x['matchedResourceCount']}/{x['sourceResourceCount']} | {x['classification']} | {x['reason']} |")
md+=['','## 说明','- `partially_migrated` 的应用不作为本轮完整迁移候选；仅使用其已迁移资源作为只读回归对照。','- `uncertain` 应用不凭空认定为未迁移，不进入候选池。','- 匹配仅用于迁移状态筛选；不代表字段级等价。']
(OUT/'APPLICATION_MIGRATION_STATUS.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
unm=[x for x in status['applications'] if x['candidateEligible']]
write(OUT/'UNMIGRATED_APPLICATIONS.json',{'schemaVersion':'1.0.0','generatedAt':NOW,'count':len(unm),'applications':unm})
# ---------------- score candidates ----------------
# transparent deterministic scoring over eligible apps; feasibility penalises unresolved external relations/CRM and HR staff controls are solvable via native mapping with explicit org mapping.
scores={
 '入职/转正/转岗':{'certainty':25,'completeness':19,'representativeness':23,'businessValue':14,'feasibility':13,'reason':'5 real forms, 3 subtables, 5 approval workflows, 128 field data rules; no external form/CRM relations; supports multi-form + subtable + approval acceptance. Native staff/dept controls and hierarchical approver semantics are explicit mapping risks.'},
 '刻章申请':{'certainty':25,'completeness':19,'representativeness':16,'businessValue':13,'feasibility':8,'reason':'1 form + 5-node workflow + 2 branch conditions; 3 CRM contact/customer relations, 1 external 合同台账 relation and 1 deleted/outside dependency 转让公司 block full closure.'},
 '退款申请':{'certainty':25,'completeness':19,'representativeness':16,'businessValue':14,'feasibility':8,'reason':'1 form + 7-node linear workflow + 1 formula; 3 CRM components and external 月提成/合同台账 dependencies block full closure.'},
 '合同流转':{'certainty':25,'completeness':19,'representativeness':22,'businessValue':14,'feasibility':6,'reason':'Rich 49-field form + 10-node/9-condition workflow, but 4 CRM controls and multiple cross-app dependencies (合同台账, 地址池, 签约公司) expand scope substantially.'},
 '业务管理':{'certainty':25,'completeness':18,'representativeness':18,'businessValue':11,'feasibility':7,'reason':'9 forms/1 subtable/26 relations, but many CRM/employee and cross-app address-pool/contract-ledger dependencies; no approval flow.'},
}
rows=[]
for u in unm:
    s=scores.get(u['name'])
    if not s: continue
    total=sum(s[k] for k in ['certainty','completeness','representativeness','businessValue','feasibility'])
    rows.append({'sourceApplicationId':u['sourceApplicationId'],'name':u['name'],'scores':s,'total':total,'eligible':True})
rows.sort(key=lambda x:-x['total'])
write(OUT/'MIGRATION_CANDIDATES.json',{'schemaVersion':'1.0.0','generatedAt':NOW,'scoring':{'未迁移状态确定性':25,'源配置完整度':20,'代表性及功能覆盖':25,'业务价值':15,'实现和测试可行性':15},'candidates':rows,'excluded':[{'name':x['name'],'classification':x['classification'],'reason':x['reason']} for x in status['applications'] if not x['candidateEligible']]})
md=['# 未迁移应用候选评分','', '| 排名 | 应用 | 确定性/25 | 完整度/20 | 代表性/25 | 业务价值/15 | 可行性/15 | 总分 |','|---:|---|---:|---:|---:|---:|---:|---:|']
for i,x in enumerate(rows,1):
    s=x['scores']; md.append(f"| {i} | {x['name']} | {s['certainty']} | {s['completeness']} | {s['representativeness']} | {s['businessValue']} | {s['feasibility']} | **{x['total']}** |")
md+=['','## 评分依据']
for x in rows: md.append(f"- **{x['name']}**：{x['scores']['reason']}")
md+=['','## 排除项','- 已迁移/部分迁移/不确定应用不进入候选或仅作只读对照；详见 APPLICATION_MIGRATION_STATUS.md。']
(OUT/'MIGRATION_CANDIDATES.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
# ---------------- selected app ----------------
sel=next((x for x in rows if x['name']=='入职/转正/转岗'),rows[0]); a=next(x for x in et_apps if x['sourceApplicationId']==sel['sourceApplicationId'])
# deterministic code plan
codes={'mhr_onboard':'实习/入职申请表','mhr_regular':'员工转正申请表','mhr_transfer':'转岗申请单','mhr_resign':'员工离职申请表','mhr_handover':'员工离职交接清单'}
wf_codes={'661143437117161476':'mhr_wf_onboard','660413365734301697':'mhr_wf_regular','826679366734921766':'mhr_wf_transfer','651037215903801344':'mhr_wf_resign','651054374348627972':'mhr_wf_handover'}
seldoc={'schemaVersion':'1.0.0','generatedAt':NOW,'selectionStatus':'selected_not_yet_created','sourceApplicationId':sel['sourceApplicationId'],'sourceApplicationName':'入职/转正/转岗','sourceAppReferenceName':'入职/转正/转岗','reason':'唯一进入候选的已证实未迁移应用；5 表单 + 3 子表 + 5 审批流程 + 128 字段数据规则；无跨应用表单/CRM 关联；相较刻章/退款/合同流转/业务管理，外部依赖风险最低且覆盖多表单与审批。','score':sel['total'],'scores':sel['scores'],'scope':{'sourceForms':a['sourceForms'],'sourceWorkflows':a['sourceWorkflows'],'subtables':3,'sourceFieldCount':sum(f['fieldCount'] for f in a['sourceForms'])},'targetPlan':{'suggestedAppName':'入职转正转岗迁移验证','suggestedAppCode':'hr_flow_mig_01','suggestedNamespace':'hrv1','groupId':'3b7f290bb2884995949f6426e0998b73','groupIdBasis':'existing default group; no globals modified; resolved from read-only appgroup/list/v2','resourcePrefix':'mhr_','modelCodes':codes,'workflowCodes':wf_codes},'risks':['Native CloudPivot Staff/Department controls must be validated at runtime; earlier 6-control lab render gap is directly relevant.','Source approver rules include named individuals and hierarchical supervisors; mapped explicitly to existing test accounts only, never to real employees.','Source field-level snapshot is from 2026-12-18 captured export; live menu bindings rechecked 2026-12-20.'],'evidence':['ETEAMS_APPLICATION_INVENTORY.json','CLOUDPIVOT_APPLICATION_INVENTORY.json','APPLICATION_MIGRATION_STATUS.json','UNMIGRATED_APPLICATIONS.json','MIGRATION_CANDIDATES.json']}
write(OUT/'SELECTED_APPLICATION.json',seldoc)
print('WROTE inventory/status/candidates/selected; candidates',[(x['name'],x['total']) for x in rows]); print('selected',sel['name'],sel['total'])
