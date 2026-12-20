import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
keys=collections.Counter(); vals=collections.defaultdict(collections.Counter)
def norm(v):
    s=json.dumps(v,ensure_ascii=False,sort_keys=True)
    return s if len(s)<200 else s[:197]+'...'
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for n in w['nodes']:
        d=n['config']['nodeSet'].get('response',{}).get('data',{}).get('data')
        if not isinstance(d,dict): continue
        for k,v in d.items():
            keys[k]+=1; vals[k][norm(v)]+=1
print('data.data keys', keys)
for k in keys:
    print('\n###',k, keys[k], 'distinct', len(vals[k]))
    for v,c in vals[k].most_common(25): print('   ',c,v[:300])