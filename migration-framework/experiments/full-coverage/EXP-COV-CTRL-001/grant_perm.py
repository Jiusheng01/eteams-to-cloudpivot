import copy, json, os, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'src'))
from eteams_to_cloudpivot.core.jsonutil import plan_sha
from eteams_to_cloudpivot.permissions.builder import apply_full_target
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
from eteams_to_cloudpivot.executors.live_snapshot import capture_snapshot, save_snapshot
from eteams_to_cloudpivot.executors.plan_executor import PlanExecutor

APP='cplab_exp_01'; SCHEMA='lab_cov_ctrl_01'; GROUP='eb650d925885482dabd979c15be7509d'
raw=HERE/'verify_raw'
group=json.loads((raw/'group_wq.json').read_text(encoding='utf-8'))['body']['data']
node=next(n for n in group['dataPermissionGroups'] if n.get('schemaCode')==SCHEMA)
fields=json.loads((raw/'fields.json').read_text(encoding='utf-8'))['body']['data']
detail={
 'schemaCode':SCHEMA,'schemaName':node.get('schemaName') or SCHEMA,'functionCode':SCHEMA,
 'permissionGroupId':GROUP,'dataPermissionType':node.get('dataPermissionType'),
 'businessInvokePermissionList':[],
 'customButtonViewPerm':copy.deepcopy((node.get('permissionAttributeModel') or {}).get('customButtonViewPerm') or []),
 'customButtonFormPerm':copy.deepcopy((node.get('permissionAttributeModel') or {}).get('customButtonFormPerm') or []),
 'propertityPermissionGroups':[],'permissionInheritances':[],
 'visibleConfig':{'pcAble':True,'mobileAble':True},'conditions':[],
}
catalog={'fields':[{'schemaCode':SCHEMA,'propertyCode':f.get('code'),'name':f.get('name'),'propertyType':f.get('propertyType')} for f in fields if f.get('code')], 'subtables':{}}
dto=apply_full_target(detail,catalog)
dto['id']=node.get('id')
dto['permissionGroupId']=GROUP
op={'id':'OP-COV01-PERM-WQ','title':'Grant full runtime permission on new control model to wq','kind':'write.permission.function','api':'/api/api/system/permission/update_function','method':'POST','dependsOn':[],'onFailure':'stop_and_preserve','requestBody':[dto],'conflictCheck':{'key':'model:'+SCHEMA,'expect':'present'},'readback':[{'api':'/api/api/system/permission/get_group?id='+GROUP+'&appCode='+APP,'expect':[{'jsonPointer':'/data/dataPermissionGroups','anyItemField':'schemaCode','equals':SCHEMA}]}]}
plan={'schemaVersion':'1.0.0','planId':'EXP-COV-CTRL-001-PERM-WQ','experimentId':'EXP-COV-CTRL-001','appCode':APP,'operations':[op]}
plan['planSha256']=plan_sha(plan)
auth={'schemaVersion':'1.0.0','confirmed':True,'appCode':APP,'approvedPlanSha256':plan['planSha256'],'approvedOperationIds':[op['id']],'basis':'用户 §2.1/§20.3 授权在实验应用内自主补齐三个测试账号权限；本操作仅 wq 组和新实验模型。'}
(HERE/'perm_plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
(HERE/'perm_authorization.json').write_text(json.dumps(auth,ensure_ascii=False,indent=2),encoding='utf-8')
tr=CdpTransport(target_id=os.environ.get('ADMIN_CDP_TARGET_ID','9D7F22F754D26EBB16B46328DD667D00'))
ls=capture_snapshot(tr,APP); save_snapshot(ls,HERE/'perm_pre-run.json')
ex=PlanExecutor(plan,tr,HERE/'perm_run',authorized=True,authorization_ref='experiments/full-coverage/EXP-COV-CTRL-001/perm_authorization.json',allowed_operation_ids=auth['approvedOperationIds'])
errs=ex.preflight(ls.state())
if errs:
 result={'executed':False,'preflightErrors':errs}
else:
 result=ex.execute(ls.state())
(HERE/'perm_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:result.get(k) for k in ('executed','status','completed','total','stoppedAt','reason','httpCalls','preflightErrors')},ensure_ascii=False))
raise SystemExit(0 if result.get('status')=='completed' else 2)
