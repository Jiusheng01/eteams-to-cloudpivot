import json, sys
sys.stdout.reconfigure(encoding='utf-8')
files = ['control-creation-matrix.json','control-dependencies.json','control-validation-rules.json','schema-property-classification.json','control-coverage-matrix.json','successful-properties.json','existing-properties-audit.json','non-data-controls.json','plugin-controls.json','readback-raw.json']
for f in files:
    d = json.load(open('cloudpivot-export/batch1-result/analysis/'+f, encoding='utf-8'))
    print('='*20, f, '='*20)
    print('type', type(d).__name__, 'len', len(d))
    if isinstance(d, dict):
        for k,v in d.items():
            s = json.dumps(v, ensure_ascii=False)
            print('  -', k, ':', type(v).__name__, (len(v) if hasattr(v,'__len__') else ''), s[:500].replace('\n',' '))
    else:
        print(' first:', json.dumps(d[0], ensure_ascii=False)[:1000])
        print(' last:', json.dumps(d[-1], ensure_ascii=False)[:1000])