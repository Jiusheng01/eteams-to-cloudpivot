#!/usr/bin/env python3
#!/usr/bin/env python3
"""Guarded app publish for EXP-COV-CTRL-001 after model/form creation."""
from __future__ import annotations
import json, os, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'src'))
from eteams_to_cloudpivot.core.jsonutil import plan_sha
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
from eteams_to_cloudpivot.executors.live_snapshot import capture_snapshot, save_snapshot
from eteams_to_cloudpivot.executors.plan_executor import PlanExecutor

APP='cplab_exp_01'
op={'id':'OP-COV01-APP-PUBLISH','title':'Publish lab app after generic control experiment','kind':'write.app.publish','api':'/api/api/app/apppackage/publish','method':'POST','dependsOn':[],'onFailure':'stop_and_preserve','requestBody':{'appCode':APP},'conflictCheck':{'key':'app:'+APP,'expect':'present'},'readback':[{'api':'/api/api/app/bizsheet/get?schemaCode=lab_cov_ctrl_01&sheetCode=lab_cov_ctrl_01','expect':[{'jsonPointer':'/data/published','equals':True}]}]}
plan={'schemaVersion':'1.0.0','planId':'EXP-COV-CTRL-001-APP-PUBLISH','experimentId':'EXP-COV-CTRL-001','appCode':APP,'operations':[op]}
plan['planSha256']=plan_sha(plan)
auth={'schemaVersion':'1.0.0','confirmed':True,'appCode':APP,'approvedPlanSha256':plan['planSha256'],'approvedOperationIds':[op['id']],'basis':'用户 v2 总纲 §2.1/§20.2 对 cplab_exp_01/lab0 内发布的长期授权；仅实验应用。'}
(HERE/'publish_app_plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
(HERE/'publish_app_authorization.json').write_text(json.dumps(auth,ensure_ascii=False,indent=2),encoding='utf-8')
ADMIN=os.environ.get('ADMIN_CDP_TARGET_ID','9D7F22F754D26EBB16B46328DD667D00')
tr=CdpTransport(target_id=ADMIN)
ls=capture_snapshot(tr,APP)
save_snapshot(ls,HERE/'publish_pre-run.json')
ex=PlanExecutor(plan,tr,HERE/'publish_run',authorized=True,authorization_ref='experiments/full-coverage/EXP-COV-CTRL-001/publish_app_authorization.json',allowed_operation_ids=auth['approvedOperationIds'])
errs=ex.preflight(ls.state())
if errs:
 result={'executed':False,'preflightErrors':errs}
else:
 result=ex.execute(ls.state())
(HERE/'publish_app_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:result.get(k) for k in ('executed','status','completed','total','stoppedAt','reason','httpCalls','preflightErrors')},ensure_ascii=False))
raise SystemExit(0 if result.get('status')=='completed' else 2)
