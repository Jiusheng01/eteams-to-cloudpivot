import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
agg=collections.Counter(); flkeys=collections.Counter(); flsample=None; comp=collections.Counter(); reqcount=collections.Counter()
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for n in w['nodes']:
        fp=n.get('fieldPermission') or {}
        if not fp.get('ok'): continue
        d=fp['response']['data']
        details=d.get('initPermissionDetails')
        if details is None: agg['no_details_nodes']+=1; continue
        agg['detail_nodes']+=1
        for x in details:
            agg['details']+=1
            for k in ['fieldRead','fieldWrite','delete','required','disableEdit']:
                if x.get(k): agg[k]+=1
            agg['read_false']+= (not x.get('fieldRead'))
            agg['write_false']+= (not x.get('fieldWrite'))
        for f in d.get('fieldList') or []:
            if flsample is None: flsample=f
            for k in f: flkeys[k]+=1
            comp[f.get('componentKey')]+=1
            if f.get('required'): reqcount[f.get('componentKey')]+=1
print('agg',agg)
print('fieldList keys',flkeys)
print('sample field',json.dumps(flsample,ensure_ascii=False)[:1500])
print('components',comp.most_common(20))
print('required comps', reqcount.most_common(20))