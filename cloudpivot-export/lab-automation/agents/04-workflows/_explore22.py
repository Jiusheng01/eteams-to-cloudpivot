import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
p=r'D:\奥哲迁移\自动化\cloudpivot-export\collected\raw\phase3\workflow-get_draft.json'
d=json.load(open(p,encoding='utf-8'))
print('top keys', list(d.keys()))
data=d.get('data', d)
print('data keys', list(data.keys()) if isinstance(data,dict) else type(data))
for k,v in data.items():
    if isinstance(v,(list,dict)): print(' ',k,type(v).__name__,len(v))
    else: print(' ',k,repr(v)[:120])
acts=data.get('activities') or []
print('acts',len(acts))
for a in acts:
    print('ACT', a.get('activityCode'), a.get('activityType'), a.get('activityName'), list(a.keys())[:20])
print('RULES sample', json.dumps((data.get('rules') or [])[:2],ensure_ascii=False)[:1500])
print('EVENT fields nonnull:', {k:data.get(k) for k in ['startEventHandler','endEventHandler','cancelEventHandler','activateEventHandler']})