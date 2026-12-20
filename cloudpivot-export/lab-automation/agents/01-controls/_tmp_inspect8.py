import json, sys
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding='utf-8')
schemas = json.load(open('cloudpivot-export/batch1/inputs/control_schemas.json', encoding='utf-8'))
def walkprops():
    for s in schemas:
        for p,d in (s.get('schema',{}).get('properties',{}) or {}).items():
            yield s,p,d
# inspect 'options' shapes
opt_shapes=Counter(); opt_samples={}
for s,p,d in walkprops():
    if isinstance(d,dict) and 'options' in d:
        o=d['options']; t=type(o).__name__
        if isinstance(o,dict): t='dict:'+','.join(sorted(o.keys())[:8])
        opt_shapes[t]+=1; opt_samples.setdefault(t,(s['info'].get('formControllerType'),p,json.dumps(o,ensure_ascii=False)[:300]))
print('OPTIONS shapes:')
for k,v in opt_shapes.most_common(): print(' ', v, k, '|', opt_samples[k])
print()
print('required:')
for s,p,d in walkprops():
    if isinstance(d,dict) and d.get('required'): print(' ', s['info'].get('formControllerType'), p, d.get('type'), json.dumps(d,ensure_ascii=False)[:200])
print()
print('maximum:')
for s,p,d in walkprops():
    if isinstance(d,dict) and 'maximum' in d: print(' ', s['info'].get('formControllerType'), p, json.dumps(d,ensure_ascii=False)[:200])
print()
print('dom:')
for s,p,d in walkprops():
    if isinstance(d,dict) and 'dom' in d: print(' ', s['info'].get('formControllerType'), p, json.dumps(d,ensure_ascii=False)[:200])
print()
print('types freq:')
print(Counter(d.get('type') for _,_,d in walkprops() if isinstance(d,dict)))