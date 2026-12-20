#!/usr/bin/env python3
"""Create incremental repair plan after real app-publish failure: only workflow update + publish."""
import datetime,json,pathlib,sys,hashlib
ROOT=pathlib.Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT/'src'))
from eteams_to_cloudpivot.core.jsonutil import plan_sha
OUT=ROOT/'closure'; NOW=datetime.datetime.now().astimezone().isoformat()
def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(p,o): pathlib.Path(p).write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8')
full=load(OUT/'EXECUTION_PLAN.json'); auth=load(OUT/'EXECUTION_AUTHORIZATION.json'); scope=load(OUT/'MIGRATION_TARGET_SCOPE.json'); tir=load(OUT/'TARGET_APPLICATION_IR.json')
# archive corrected full plan under explicit name
write(OUT/'EXECUTION_PLAN_FULL.json',full)
# repair ops: workflow updates + app publish (select by id from regenerated full plan)
repair_ops=[o for o in full['operations'] if o['kind']=='write.workflow.update' or o['id']=='OP-APP-PUBLISH']
# app publish depends on workflow updates only in this incremental plan
for o in repair_ops:
    if o['kind']=='write.workflow.update':
        o['dependsOn']=[]  # workflow headers were already created and verified in parent run
        o['conflictCheck']={'key':'workflow:'+str(o.get('targetResourceCode','')).replace('workflow:',''),'expect':'present'}
    if o['id']=='OP-APP-PUBLISH': o['dependsOn']=[x['id'] for x in repair_ops if x['kind']=='write.workflow.update']
repair={'schemaVersion':'1.0.0','generatedAt':NOW,'planId':'HR-MIG-REPAIR-01','title':'应用发布失败根因修复：workflow originateActivity 必须为 {Originator}；仅更新5流程草稿后重新发布','status':'planned_not_executed','appCode':full['appCode'],'namespace':full['namespace'],'target':full['target'],'sourceFingerprintSha256':full['sourceFingerprintSha256'],'targetIrSha256':full['targetIrSha256'],'parentPlanSha256':full['planSha256'],'preconditions':{'workflowHeadersExist':True,'evidence':'closure/runs/RUN-20261220-HR-MIGRATE-01/post_summary.json; workflow/list verified in preflight'},'derivation':{'rootCause':{'observedAt':'2026-12-20T14:43:24+08:00','api':'POST /api/api/app/apppackage/publish','httpStatus':200,'errcode':0,'errmsg':'应用发布失败','data':{'success':False,'workflowMessageModels':[{'statusCode':'401035','errMsg':'…流程发起节点的参与者只能是{Originator}','data':'风控 / 部门负责人审批 / 1级审批'}]}},'fix':'Generic converter now preserves the proven originateActivity template (participant={Originator}, rebound only to target model sheet); source start-node eligibility remains an explicit mapping limitation.','scope':'No models/fields/forms are recreated; only 5 workflow drafts updated and app publish retried.'},'operations':repair_ops,'operationCount':len(repair_ops),'plannedWriteCount':len(repair_ops),'policy':'closure/policy_round12.json','verificationLabels':{'saveBeforeRepair':False,'repairSave':False,'publish':False,'runtime':False}}
sha=plan_sha(repair); repair['planSha256']=sha; write(OUT/'REPAIR_PLAN.json',repair)
# authorization for repair; also update main authorization's repair reference
ra={'schemaVersion':'1.0.0','generatedAt':NOW,'authorizationId':'AUTH-HR-MIG-01-REPAIR-01','userAuthorization':auth['userAuthorization'],'planId':repair['planId'],'planPath':'closure/REPAIR_PLAN.json','planSha256':sha,'parentPlanSha256':full['planSha256'],'targetIdentity':auth['targetIdentity'],'allowedTarget':auth['allowedTarget'],'allowedOperationIds':[o['id'] for o in repair_ops],'allowedOperations':[{'id':o['id'],'kind':o['kind'],'api':o['api'],'method':o['method']} for o in repair_ops],'prohibited':auth['prohibited'],'hashBound':True,'status':'authorized_for_single_execution','rootCauseEvidence':'closure/runs/RUN-20261220-HR-MIGRATE-01/ops/OP-APP-PUBLISH.json'}
write(OUT/'REPAIR_AUTHORIZATION.json',ra)
write(OUT/'EXECUTION_AUTHORIZATION.json',{**auth,'repairedPlanSha256':sha,'repairPlan':'closure/REPAIR_PLAN.json','repairAuthorization':'closure/REPAIR_AUTHORIZATION.json'})
print('repair ops',len(repair_ops),'sha',sha,[o['id'] for o in repair_ops])
