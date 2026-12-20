import json, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
schemas=json.load(open('cloudpivot-export/batch1/inputs/control_schemas.json',encoding='utf-8'))
defaults=json.load(open('cloudpivot-export/batch1/inputs/control_defaults.json',encoding='utf-8'))
schmap={s['info']['formControllerType']:s for s in schemas}
fm=json.load(open('cloudpivot-export/research/phase3/form-full.json',encoding='utf-8'))
print('controls', len(fm['controls']))
cov={}
for c in fm['controls']:
    ct=c['type']; raw=c.get('raw',{}); opts=raw.get('options') or {}
    sp=set((schmap.get(ct,{}).get('schema',{}).get('properties',{}) or {}).keys())
    dop=set((defaults.get(str(ct)) or {}).get('options',{}).keys())
    exp=sp|dop
    present=set(opts.keys())
    print(ct, c.get('name'), 'expected',len(exp),'present',len(present & exp),'missing',sorted(exp-present)[:15],'extra',sorted(present-exp)[:15])