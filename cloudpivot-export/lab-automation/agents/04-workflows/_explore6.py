import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
keys=collections.Counter(); cp_keys=collections.Counter(); cps={}
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    d=w['basic']['baseSet'].get('response',{}).get('data',{})
    for k in d: keys[k]+=1
    cp=d.get('customParameters')
    if isinstance(cp,dict):
        for k,v in cp.items(): cp_keys[k]+=1; cps.setdefault(k,collections.Counter())[json.dumps(v,ensure_ascii=False)[:200]]+=1
print('baseSet data keys:',keys)
print('customParameters keys:',cp_keys)
for k,v in cps.items():
    print('\n##',k); [print('  ',c,s[:300]) for s,c in v.most_common(10)]
print('\n=== sample baseSet data without items/layout ===')
w=json.load(open(os.path.join(base,'workflows','749911202781421569.json'),encoding='utf-8'))
d=w['basic']['baseSet']['response']['data']
print(json.dumps({k:v for k,v in d.items() if k not in ('layout','items')},ensure_ascii=False)[:4000])
print('\n=== basic other keys ===')
for k in ['versions','judgeHasHistory','refInfo','orgControl','relateForm']:
    v=w['basic'][k]
    print('##',k, json.dumps(v,ensure_ascii=False)[:1500])