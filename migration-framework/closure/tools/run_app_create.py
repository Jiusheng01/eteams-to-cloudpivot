#!/usr/bin/env python3
"""Execute the hash-bound, SecurityGate-guarded single app-create plan; independently verify."""
import datetime, hashlib, json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT/'src'))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
from eteams_to_cloudpivot.executors.plan_executor import PlanExecutor
from eteams_to_cloudpivot.core.jsonutil import plan_sha
OUT=ROOT/'closure'; RUN=OUT/'runs/RUN-20261220-HR-APP-CREATE'; RUN.mkdir(parents=True,exist_ok=True); NOW=datetime.datetime.now().astimezone().isoformat()
def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(p,o): pathlib.Path(p).write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8')
plan=load(OUT/'APP_CREATE_PLAN.json'); auth=load(OUT/'EXECUTION_AUTHORIZATION.json'); policy=OUT/'policy_round12.json'
assert plan_sha(plan)==plan['planSha256']==auth['planSha256'], 'hash mismatch'
assert auth['allowedOperationIds']==[o['id'] for o in plan['operations']], 'operation authorization mismatch'
tr=CdpTransport(target_id='1E69701F615F9047C202A6BA8EB84D93')
def call(name,api):
    r=tr.request_json('GET',api); write(RUN/(name+'.json'),{'capturedAt':datetime.datetime.now().astimezone().isoformat(),'api':api,'status':r.status,'body':r.body}); return r
lst=call('pre_list_all','/api/api/app/apppackage/list_all'); assert lst.status==200 and isinstance(lst.body,dict) and lst.body.get('errcode')==0
apps=lst.body.get('data') or []
target=plan['target']; bad=[a for a in apps if a.get('code') in (target['appCode'],) or a.get('appNameSpace')==target['namespace'] or a.get('name')==target['appName']]
state={'resourceKeys':['app:'+str(a.get('code')) for a in apps], 'models':[], 'forms':[], 'workflows':[]}
if bad:
    write(RUN/'RESULT.json',{'status':'blocked_conflict','conflicts':[{'code':a.get('code'),'namespace':a.get('appNameSpace'),'name':a.get('name')} for a in bad]}); print('CONFLICT'); raise SystemExit(2)
ex=PlanExecutor(plan,tr,RUN,authorized=True,authorization_ref='closure/EXECUTION_AUTHORIZATION.json',allowed_operation_ids=auth['allowedOperationIds'],resource_ledger=[],policy_path=policy)
res=ex.execute(state); write(RUN/'execution_result.json',res); print('execution',res)
# independent readbacks
lst2=call('post_list_all','/api/api/app/apppackage/list_all')
got=next((a for a in (lst2.body or {}).get('data') or [] if a.get('code')==target['appCode']),None)
got2=call('post_app_get','/api/api/app/apppackage/get?appCode='+target['appCode'])
gapp=(got2.body or {}).get('data') if isinstance(got2.body,dict) else None
trees=call('post_trees','/api/api/app/apppackage/trees?appCode='+target['appCode']+'&expandAll=true')
ok=bool(res.get('executed') and got and gapp and str(gapp.get('code'))==target['appCode'] and str(gapp.get('appNameSpace'))==target['namespace'])
scope={'schemaVersion':'1.0.0','generatedAt':datetime.datetime.now().astimezone().isoformat(),'status':'created_and_verified' if ok else 'creation_unverified','planId':plan['planId'],'planSha256':plan['planSha256'],'authorizedIdentity':{'appCode':target['appCode'],'namespace':target['namespace'],'appName':target['appName']},'actualIdentity':{'appCode':got.get('code') if got else None,'appName':got.get('name') if got else None,'appId':got.get('id') if got else None,'namespace':got.get('appNameSpace') if got else None,'groupId':got.get('groupId') if got else None,'enabled':got.get('enabled') if got else None,'builtInApp':got.get('builtInApp') if got else None,'createdTime':got.get('createdTime') if got else None,'createdBy':got.get('createdBy') if got else None},'ownershipEvidence':['closure/runs/RUN-20261220-HR-APP-CREATE/post_list_all.json','closure/runs/RUN-20261220-HR-APP-CREATE/post_app_get.json','closure/runs/RUN-20261220-HR-APP-CREATE/post_trees.json'],'trees':trees.body,'resourcePrefix':target['resourcePrefix'],'writeBoundary':{'allowed':[{'appCode':target['appCode'],'namespace':target['namespace'],'appId':got.get('id') if got else None,'basis':'user-authorized new migration app'}],'existingFormalApps':'read-only','cplab_exp_01':'not used for this round writes'}}
write(OUT/'MIGRATION_TARGET_SCOPE.json',scope)
# before/after formal unchanged compare
before=load(OUT/'TARGET_CREATION_BEFORE_SNAPSHOT.json')
after_apps=[{'id':a.get('id'),'code':a.get('code'),'name':a.get('name'),'namespace':a.get('appNameSpace'),'models':[]} for a in (lst2.body or {}).get('data') or []]
before_map={a['id']:(a['code'],a['name'],a['namespace']) for a in before['apps']}
after_map={a['id']:(a['code'],a['name'],a['namespace']) for a in after_apps if a['code']!=target['appCode']}
unchanged=before_map==after_map
report={'schemaVersion':'1.0.0','generatedAt':datetime.datetime.now().astimezone().isoformat(),'existingAppsBefore':len(before_map),'existingAppsAfterExcludingNew':len(after_map),'missingExistingIds':sorted(set(before_map)-set(after_map)),'newIds':sorted(set(after_map)-set(before_map)),'identityChangedIds':[i for i in set(before_map)&set(after_map) if before_map[i]!=after_map[i]],'existingAppsUnchanged':unchanged,'newTarget':{'id':got.get('id') if got else None,'code':got.get('code') if got else None,'namespace':got.get('appNameSpace') if got else None},'evidence':['closure/runs/RUN-20261220-HR-APP-CREATE/pre_list_all.json','closure/runs/RUN-20261220-HR-APP-CREATE/post_list_all.json'],'readOnly':True}
write(OUT/'FORMAL_APPS_UNCHANGED_REPORT.json',report)
# update authorization record with actual identity but keep same hash & operation scope
auth['createdTargetIdentity']=scope['actualIdentity']; auth['execution']={'runId':'RUN-20261220-HR-APP-CREATE','status':scope['status'],'planSha256':plan['planSha256'],'completedAt':datetime.datetime.now().astimezone().isoformat()}; write(OUT/'EXECUTION_AUTHORIZATION.json',auth)
print('verified',ok,'appId',got.get('id') if got else None,'unchanged',unchanged,'calls',tr.call_count)
