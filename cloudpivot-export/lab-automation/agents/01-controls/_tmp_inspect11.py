import json, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base='cloudpivot-export/research/source/all_001-8473a9be800d45e9bb7a9fc868599b56/'
dm=json.load(open(base+'meta/dm/all_001.dm.json',encoding='utf-8'))
print('dm keys:', list(dm.keys()))
print('dm top sample:', json.dumps({k:(v if not isinstance(v,(list,dict)) else type(v).__name__+':'+str(len(v))) for k,v in dm.items()},ensure_ascii=False)[:1000])
bs=dm.get('bizSchema') or dm.get('bizSchemas')
print('bizSchema type', type(bs).__name__, len(bs) if bs else 0)
sch=bs[0] if isinstance(bs,list) else bs
print('schema keys:', list(sch.keys()))
props=sch.get('properties',[])
print('properties', len(props), 'type', type(props).__name__)
print('prop[0]:', json.dumps(props[0],ensure_ascii=False)[:1200])
print('propertyType values:', collections.Counter(p.get('propertyType') for p in props))
# names
print('sample propertyType names pairs:')
seen={}
for p in props:
    seen.setdefault(p.get('propertyType'), (p.get('code'),p.get('name')))
for k,v in seen.items(): print(' ',k,v)
fm=json.load(open(base+'meta/form/all_001.form.json',encoding='utf-8'))
print('form keys:', list(fm.keys()))
print('form keys detail:', {k:(type(v).__name__, len(v) if hasattr(v,'__len__') else '') for k,v in fm.items()})
bsh=fm.get('bizSheets',[{}])[0]
print('bizSheet keys:', list(bsh.keys())[:50])
for k in ('draftAttributesJson','publishedAttributesJson'):
    s=bsh.get(k); print(k, type(s).__name__, len(s) if s else 0)