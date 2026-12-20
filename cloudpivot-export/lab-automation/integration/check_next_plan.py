import sys,json,hashlib
sys.path.insert(0, r'D:\奥哲迁移\自动化\cloudpivot-export\lab-automation\agents\06-automation')
from tools import authorized_executor as ax
from pathlib import Path
base=Path(r'D:\奥哲迁移\自动化\cloudpivot-export\lab-automation\integration')
plan=json.loads((base/'NEXT_EXECUTION_PLAN.json').read_text(encoding='utf-8'))
state=json.loads((base/'next-execution'/'state-resource-keys.json').read_text(encoding='utf-8'))
errs=ax.validate_operations(plan)
order=[o['id'] for o in ax.topological_sort(plan['operations'])]
conf=ax.resource_conflicts(plan,state)
sha=ax.canonical_plan_sha(plan)
fake={'confirmed':True,'appCode':'cplab_exp_01','approvedPlanSha256':sha,'approvedOperationIds':plan['authorizationScope']['allowedOperationIds']}
pf=ax.preflight(plan,state,fake)
out={'schemaVersion':'1.0.0','validationOnly':True,'note':'in-memory fake authorization used only to check structural preflight; no authorization file created and no network call made','planSha256':sha,'storedPlanSha256':plan.get('planSha256'),'operationCount':len(plan['operations']),'errors':errs,'topologicalOrderCount':len(order),'topologicalOrderTail':order[-4:],'conflicts':conf,'preflightWithoutAuthValid':ax.preflight(plan,state,None)['valid'],'preflightWithShapeValid':pf['valid'],'counts':ax.request_count_summary(plan['operations']),'planCallBudget':plan['callBudget'],'status':plan['status'],'executed':plan['executed']}
print(json.dumps(out,ensure_ascii=False,indent=2))