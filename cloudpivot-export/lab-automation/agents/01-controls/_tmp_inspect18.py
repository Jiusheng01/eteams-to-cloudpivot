import json, sys, zipfile, collections, glob
sys.stdout.reconfigure(encoding='utf-8')
dm=json.load(open('cloudpivot-export/research/phase3/data-model-full.json',encoding='utf-8'))
print('fields sample keys:', list(dm['fields'][0].keys()))
print('fields propertyType -> name:')
seen={}
for f in dm['fields']:
    seen.setdefault((f.get('propertyType'), f.get('propertyTypeName')), 0); seen[(f.get('propertyType'),f.get('propertyTypeName'))]+=1
print(seen)
# zip from collected phase3
zp=glob.glob('cloudpivot-export/collected/raw/phase3/zip_extracted/*/meta/dm/*.dm.json')
print('zip dm paths', zp)
zd=json.load(open(zp[0],encoding='utf-8'))
zprops=zd['bizSchema'][0]['properties']
print('zip propertyType strings:', collections.Counter(p.get('propertyType') for p in zprops))
for p in zprops[:4]: print(' ', p.get('code'), p.get('propertyType'), p.get('propertyTypeName'), p.get('name'))
# map via code
api_by_code={f['code']:f for f in dm['fields']}
m={}
for p in zprops:
    f=api_by_code.get(p.get('code'))
    if f: m.setdefault((f.get('propertyType'),f.get('propertyTypeName')), set()).add(p.get('propertyType'))
print('api numeric -> zip string candidates:', m)
# after-batch1 dm
z=zipfile.ZipFile('cloudpivot-export/batch1-result/after-batch1.zip')
for n in z.namelist():
    if n.endswith('.dm.json'):
        d=json.loads(z.read(n)); print('batch1 dm schema keys', list(d.keys()))
        s=d['bizSchema'][0]; print('schema code',s.get('code'),'props',len(s.get('properties',[])))
        for p in s.get('properties',[]): print('  ',p.get('code'),p.get('propertyType'),p.get('propertyTypeName'),p.get('name'),'sub?',bool(p.get('subSchema')))