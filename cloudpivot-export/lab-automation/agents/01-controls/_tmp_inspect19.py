import json, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base='cloudpivot-export/research/source/all_001-8473a9be800d45e9bb7a9fc868599b56/'
dm=json.load(open(base+'meta/dm/all_001.dm.json',encoding='utf-8'))
props=dm['bizSchema'][0]['properties']
seen={}
for p in props:
    seen.setdefault(p.get('propertyType'), []).append((p.get('code'), p.get('name'), p.get('propertyTypeName')))
for k,v in seen.items(): print(k, '->', v[:3])
# subSchema props
print('subSchema properties:')
for p in props:
    ss=p.get('subSchema')
    if ss:
        print(' parent',p.get('code'),'subSchema keys',list(ss.keys())[:20] if isinstance(ss,dict) else type(ss))
        if isinstance(ss,dict):
            for q in ss.get('properties',[]): print('   ',q.get('code'),q.get('propertyType'),q.get('propertyTypeName'))