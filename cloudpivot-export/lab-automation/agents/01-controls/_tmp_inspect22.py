import json, sys
sys.stdout.reconfigure(encoding='utf-8')
cl=json.load(open('cloudpivot-export/batch1-result/analysis/schema-property-classification.json',encoding='utf-8'))
print(list(cl.keys()))
print('categoryUniqueNames:', json.dumps(cl['categoryUniqueNames'],ensure_ascii=False)[:3000])
print('perControl[1]:', json.dumps(cl['perControl'][1],ensure_ascii=False)[:800])
print('total perControl:', len(cl['perControl']))
# are categories derivable? list property->category map
m={}
for o in cl['occurrences']: m.setdefault(o['property'], set()).add(o['category'])
multi={k:v for k,v in m.items() if len(v)>1}
print('props with multiple categories:', multi)
print('num props', len(m))