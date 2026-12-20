import json, sys, zipfile, io, collections
sys.stdout.reconfigure(encoding='utf-8')
r=json.load(open('cloudpivot-export/batch1-result/batch1/round2/request-form-update.json',encoding='utf-8'))
print('request keys:', list(r.keys())[:20])
print({k:(type(v).__name__, (len(v) if hasattr(v,'__len__') else '')) for k,v in r.items() if k in ('draftAttributesJson','draftViewJson','draftActionsJson','draftHtmlJson')})
da=json.loads(r['draftAttributesJson']) if isinstance(r.get('draftAttributesJson'),str) else r.get('draftAttributesJson')
print('controls:', list(da.keys()))
for k,v in da.items():
    print(' ',k,'type',v.get('type'),'option keys',len(v.get('options') or {}), 'keys=', sorted((v.get('options') or {}).keys()))
print('zip:')
z=zipfile.ZipFile('cloudpivot-export/batch1-result/after-batch1.zip')
print(z.namelist())
for n in z.namelist():
    if n.endswith('.form.json'):
        fm=json.loads(z.read(n)); print('form json keys', list(fm.keys())); print('bizSheets', len(fm.get('bizSheets',[])))
        b=fm['bizSheets'][0]; print('sheet keys', list(b.keys())); print('draft len', len(b.get('draftAttributesJson') or ''), 'pub', b.get('publishedAttributesJson'))
        a=json.loads(b['draftAttributesJson']); print('zip controls:', list(a.keys()))
        print('equal to request:', a==da)
        print('draftViewJson:', b.get('draftViewJson'))