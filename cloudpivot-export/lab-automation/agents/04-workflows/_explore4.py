import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
w=json.load(open(os.path.join(base,'workflows','749911202781421569.json'),encoding='utf-8'))
n=w['nodes'][1]
for k in ['nodeMenu','nodeLayout','nodeItems','nodeLinks','nodeFlowFields']:
    v=n['config'][k]
    print('='*20,k, type(v).__name__, list(v.keys()) if isinstance(v,dict) else len(v))
    s=json.dumps(v,ensure_ascii=False)
    print('len',len(s)); print(s[:4000])
print('='*20,'OPERATOR GROUPS')
og=n['operatorGroups']
print('count',len(og))
for g in og:
    print('GROUP', g.get('groupId'), g.get('groupName'), 'ruleCount', g.get('ruleCount'), 'keys', list(g.keys()))
    det=g.get('detail',{})
    print(' detail keys', list(det.keys()))
    if det.get('ok'):
        arr=det['response']['data']
        print(' rules', len(arr))
        for r in arr:
            print('  RULE KEYS', list(r.keys()))
            print('  ', json.dumps({k:r[k] for k in r if k not in ('hrmBrowserDataDtos','avatar','coOperatorDto')},ensure_ascii=False)[:3000])