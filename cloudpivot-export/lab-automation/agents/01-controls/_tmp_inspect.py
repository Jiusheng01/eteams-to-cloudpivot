import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
base = r'cloudpivot-export/batch1/inputs/'
for f in ['control_catalog','control_schemas','control_defaults']:
    d = json.load(open(base+f+'.json', encoding='utf-8'))
    print('===', f, type(d).__name__, len(d) if hasattr(d,'__len__') else '')
    if isinstance(d, dict):
        print('keys:', list(d.keys())[:20])
        k = list(d.keys())[0]
        print('sample key', k, '=>', json.dumps(d[k], ensure_ascii=False)[:1500])
    elif isinstance(d, list):
        print('first:', json.dumps(d[0], ensure_ascii=False)[:1500])
        print('second:', json.dumps(d[1], ensure_ascii=False)[:800] if len(d)>1 else '')