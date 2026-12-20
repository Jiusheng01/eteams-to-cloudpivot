import json, sys
sys.stdout.reconfigure(encoding='utf-8')
schemas = json.load(open('cloudpivot-export/batch1/inputs/control_schemas.json', encoding='utf-8'))
sl = [s for s in schemas if s['key']=='SINGLE-LINE'][0]
print(json.dumps(sl['schema']['properties'], ensure_ascii=False, indent=1)[:9000])
print('===== classification occurrence sample =====')
cl = json.load(open('cloudpivot-export/batch1-result/analysis/schema-property-classification.json', encoding='utf-8'))
print(json.dumps(cl['occurrences'][:3], ensure_ascii=False, indent=1))
print('perControl[0]:', json.dumps(cl['perControl'][0], ensure_ascii=False)[:800])