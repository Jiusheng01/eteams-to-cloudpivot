import json, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding='utf-8')
schemas = json.load(open('cloudpivot-export/batch1/inputs/control_schemas.json', encoding='utf-8'))
defaults = json.load(open('cloudpivot-export/batch1/inputs/control_defaults.json', encoding='utf-8'))
props_all=[]; uniq=set(); extra=[]; missing=[]
for s in schemas:
    ct=s['info'].get('formControllerType'); key=s['key']
    sp=s.get('schema',{}).get('properties',{}) or {}
    dop=(defaults.get(str(ct)) or {}).get('options',{}) or {}
    for p in sp:
        uniq.add(p); props_all.append((ct,key,p))
    for p in sp:
        if p not in dop: missing.append((ct,key,p))
    for p in dop:
        if p not in sp: extra.append((ct,key,p,repr(dop[p])[:80]))
print('total props:', len(props_all), 'unique names:', len(uniq))
print('missing in defaults:', len(missing)); print(missing[:60])
print('extra in defaults:', len(extra)); print(extra[:60])
# schema property keys used
keys=Counter()
for s in schemas:
    for p,d in (s.get('schema',{}).get('properties',{}) or {}).items():
        keys.update(d.keys() if isinstance(d,dict) else [])
print('property definition field freq:', keys)
# enum values
enumc=0; enums=[]
for s in schemas:
    for p,d in (s.get('schema',{}).get('properties',{}) or {}).items():
        if isinstance(d,dict) and ('enum' in d or 'options' in d and isinstance(d.get('options'),list)):
            enumc+=1; enums.append((s['info'].get('formControllerType'),p,json.dumps(d.get('enum') or d.get('options'),ensure_ascii=False)[:200]))
print('enums:', enumc); print(enums[:40])
# defaults vs schema default conflicts
conf=0; samples=[]
for s in schemas:
    ct=s['info'].get('formControllerType')
    dop=(defaults.get(str(ct)) or {}).get('options',{}) or {}
    for p,d in (s.get('schema',{}).get('properties',{}) or {}).items():
        if isinstance(d,dict) and 'default' in d and p in dop and d['default']!=dop[p]:
            conf+=1; samples.append((ct,p,d['default'],dop[p]))
print('schema default != defaults option count:', conf); print(samples[:40])