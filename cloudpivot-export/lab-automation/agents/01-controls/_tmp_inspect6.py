import json, sys
sys.stdout.reconfigure(encoding='utf-8')
cat = json.load(open('cloudpivot-export/batch1/inputs/control_catalog.json', encoding='utf-8'))
schemas = json.load(open('cloudpivot-export/batch1/inputs/control_schemas.json', encoding='utf-8'))
defaults = json.load(open('cloudpivot-export/batch1/inputs/control_defaults.json', encoding='utf-8'))
catctls = [c for g in cat for c in g['controls']]
print('catalog controls:', len(catctls))
cattypes = {c['type'] for c in catctls}
print('catalog types:', sorted(cattypes))
print('catalog groups:', [(g['name'], g['type'], len(g['controls'])) for g in cat])
sct = [(s['info'].get('formControllerType'), s['key'], s['info'].get('title'), len((s.get('schema') or {}).get('properties', {}) or {})) for s in schemas]
print('schema fct count:', len(sct), 'unique:', len({x[0] for x in sct}))
allprops = sum(x[3] for x in sct)
print('total props all 51 schemas:', allprops)
print('schemas whose fct not in catalog:', [(a,b,c,d) for a,b,c,d in sct if a not in cattypes])
print('catalog types not in schemas:', sorted(cattypes - {x[0] for x in sct}))
print('schema entries:')
for a,b,c,d in sct: print(' ', a, b, c, d)
print('defaults count:', len(defaults), 'sum option keys:', sum(len(v.get('options',{})) for v in defaults.values()))