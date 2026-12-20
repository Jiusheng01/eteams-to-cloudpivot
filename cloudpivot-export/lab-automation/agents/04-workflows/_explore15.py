import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
keys=collections.Counter(); samples={}; sums=collections.Counter(); okc=0; present=0
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for n in w['nodes']:
        fp=n.get('fieldPermission') or {}
        if fp.get('present'): present+=1
        if fp.get('ok'):
            okc+=1
            d=fp['response'].get('data') or {}
            for k,v in d.items(): keys[k]+=1; samples.setdefault(k, v)
            s=n.get('fieldPermissionSummary') or {}
            for k,v in s.items():
                if isinstance(v,(int,float)): sums[k]+=v
print('fp present',present,'ok',okc)
print('data keys', keys)
print('sums', sums)
for k,v in samples.items():
    print('\n##',k, type(v).__name__, (len(v) if hasattr(v,'__len__') else ''), json.dumps(v,ensure_ascii=False)[:600])
# summary key distribution / nulls
import collections as C
for k in ['allowModify','permissionId','formId']:
    print(k, C.Counter(str((n.get('fieldPermissionSummary') or {}).get(k)) for w in [json.load(open(os.path.join(base,'workflows',i+'.json'),encoding='utf-8')) for i in ids] for n in w['nodes']).most_common(10))