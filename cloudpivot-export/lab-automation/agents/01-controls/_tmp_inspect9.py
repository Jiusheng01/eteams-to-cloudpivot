import json, sys
sys.stdout.reconfigure(encoding='utf-8')
for f in ['data-model-full','form-full','application-config','zip-api-comparison','completeness-report']:
    p='cloudpivot-export/research/phase3/'+f+'.json'
    try: d=json.load(open(p,encoding='utf-8'))
    except Exception as e: print(f, 'ERR', e); continue
    print('='*20, f, type(d).__name__, list(d.keys())[:30] if isinstance(d,dict) else len(d))
    if isinstance(d,dict):
        for k,v in list(d.items())[:25]:
            print('  -', k, ':', type(v).__name__, (len(v) if hasattr(v,'__len__') else ''), json.dumps(v,ensure_ascii=False)[:300])