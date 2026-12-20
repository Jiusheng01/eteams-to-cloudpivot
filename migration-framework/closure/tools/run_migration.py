#!/usr/bin/env python3
"""Run the hash-bound, SecurityGate-guarded migration plan against the new isolated app."""
import datetime, json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT/'src'))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
from eteams_to_cloudpivot.executors.plan_executor import PlanExecutor
from eteams_to_cloudpivot.core.jsonutil import plan_sha
OUT=ROOT/'closure'; RUNID=sys.argv[1] if len(sys.argv)>1 else 'RUN-20261220-HR-MIGRATE-01'; RUN=OUT/'runs'/RUNID; RUN.mkdir(parents=True,exist_ok=True)
PLAN_PATH=OUT/(sys.argv[2] if len(sys.argv)>2 else 'EXECUTION_PLAN.json')
AUTH_PATH=OUT/(sys.argv[3] if len(sys.argv)>3 else 'EXECUTION_AUTHORIZATION.json')
def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(p,o): pathlib.Path(p).write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8')
def now(): return datetime.datetime.now().astimezone().isoformat()
plan=load(PLAN_PATH); auth=load(AUTH_PATH); scope=load(OUT/'MIGRATION_TARGET_SCOPE.json'); tir=load(OUT/'TARGET_APPLICATION_IR.json')
assert plan_sha(plan)==plan['planSha256']==auth['planSha256'], 'plan hash mismatch'
assert auth['allowedOperationIds']==[o['id'] for o in plan['operations']], 'authorized operation set mismatch'
assert auth['allowedTarget']['appCode']==plan['appCode']==tir['targetApplication']['appCode'] and auth['allowedTarget']['namespace']==tir['targetApplication']['namespace']
APP=plan['appCode']; NS=plan['namespace']; tr=CdpTransport(target_id='1E69701F615F9047C202A6BA8EB84D93')
def get(name,api):
    r=tr.request_json('GET',api); write(RUN/(name+'.json'),{'capturedAt':now(),'api':api,'status':r.status,'body':r.body});
    if r.status!=200 or not isinstance(r.body,dict) or r.body.get('errcode') not in (0,None): raise SystemExit(f'GET failed {name} {r.status} {(r.body or {}).get("errcode") if isinstance(r.body,dict) else ""}')
    return r.body.get('data')
# fresh read-only state / ownership check
app=get('fresh_app_get','/api/api/app/apppackage/get?appCode='+APP); assert app.get('code')==APP and app.get('appNameSpace')==NS and app.get('id')==scope['actualIdentity']['appId']
trees=get('fresh_trees','/api/api/app/apppackage/trees?appCode='+APP+'&expandAll=true')
def flat(ns):
    out=[]
    for n in ns or []:
        out.append(n); out+=flat(n.get('children'))
    return out
nodes=flat(trees); models=sorted({n.get('code') for n in nodes if n.get('type')=='BizModel' and n.get('code')})
# properties/forms/workflows read only
properties={}; sheets={}; workflows=[]
for mc in models:
    properties[mc]=get('fresh_props_'+mc,f'/api/api/app/bizproperty/list?schemaCode={mc}&formCode={mc}&sortType=') or []
    sl=get('fresh_sheets_'+mc,f'/api/api/app/bizsheet/list?schemaCode={mc}') or []
    sheets[mc]=sl
    workflows+=get('fresh_wf_'+mc,f'/api/api/workflow/list?schemaCode={mc}') or []
resource_keys=['app:'+APP]
for n in nodes:
    if n.get('type')=='BizModel': resource_keys+=['model:'+n['code'],'form:'+n['code']]
    elif n.get('type')=='Folder' and n.get('code'): resource_keys.append('folder:'+n['code'])
for mc,props in properties.items():
    for p in props:
        resource_keys.append(f'field:{mc}.{p.get("code")}')
for w in workflows:
    if w.get('workflowCode'): resource_keys.append('workflow:'+w['workflowCode'])
state={'resourceKeys':sorted(set(resource_keys)),'models':models,'forms':sorted(sheets),'workflows':[{'workflowCode':w.get('workflowCode'),'schemaCode':w.get('schemaCode') or APP} for w in workflows]}
write(RUN/'pre_execution_state.json',{'capturedAt':now(),'state':state,'app':app,'trees':trees,'properties':properties,'sheets':sheets,'workflows':workflows})
ledger=[{'appCode':APP,'namespace':NS,'schemaCode':APP,'resourceType':'app','resourceId':APP}]
# check model ownership rows from actual state if resuming
for mc in models: ledger.append({'appCode':APP,'namespace':NS,'schemaCode':mc,'resourceType':'model','resourceId':mc}); ledger.append({'appCode':APP,'namespace':NS,'schemaCode':mc,'resourceType':'form','resourceId':'form:'+mc})
for mc,props in properties.items():
    for p in props:
        ledger.append({'appCode':APP,'namespace':NS,'schemaCode':mc,'resourceType':'property','resourceId':p.get('code')})
        sub=p.get('subSchema')
        if isinstance(sub,str):
            try: sub=json.loads(sub)
            except Exception: sub=None
        if isinstance(sub,dict):
            for child in sub.get('properties') or []:
                if child.get('code'): ledger.append({'appCode':APP,'namespace':NS,'schemaCode':child.get('schemaCode') or mc,'resourceType':'property','resourceId':child['code']})
for w in workflows:
    if w.get('workflowCode'): ledger.append({'appCode':APP,'namespace':NS,'schemaCode':w.get('schemaCode') or APP,'resourceType':'workflow','resourceId':'workflow:'+w['workflowCode']})
ex=PlanExecutor(plan,tr,RUN,authorized=True,authorization_ref='closure/'+AUTH_PATH.name,allowed_operation_ids=auth['allowedOperationIds'],resource_ledger=ledger,policy_path=OUT/'policy_round12.json')
ex._ensure_ledger(state); errs=ex.preflight(state)
write(RUN/'preflight.json',{'checkedAt':now(),'errors':errs,'operationCount':len(plan['operations']),'planSha256':plan['planSha256'],'ledgerRows':len(ledger),'stateSummary':{'models':models,'forms':sorted(sheets),'workflows':len(workflows)}})
if errs:
    print('PREFLIGHT_ERRORS',errs[:20]); write(RUN/'RESULT.json',{'status':'preflight_rejected','errors':errs}); raise SystemExit(2)
res=ex.execute(state); write(RUN/'execution_result.json',res); print('EXECUTION',{k:v for k,v in res.items() if k!='state'}); print('httpCalls',tr.call_count)
# final base reads always (even on stop) for diagnosis
try:
    models2=sorted({n.get('code') for n in flat(get('post_trees','/api/api/app/apppackage/trees?appCode='+APP+'&expandAll=true')) if n.get('type')=='BizModel' and n.get('code')})
    write(RUN/'post_summary.json',{'capturedAt':now(),'models':models2,'executionResult':{k:v for k,v in res.items() if k!='state'}})
except Exception as e: print('post read failed',e)
write(RUN/'RESULT.json',{'runId':RUNID,'status':'completed' if res.get('status')=='completed' else 'stopped_or_failed','executionResult':{k:v for k,v in res.items() if k!='state'},'planSha256':plan['planSha256']})
sys.exit(0 if res.get('status')=='completed' else 1)
