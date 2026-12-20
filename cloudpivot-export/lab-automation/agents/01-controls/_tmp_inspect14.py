import json, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base='cloudpivot-export/research/source/all_001-8473a9be800d45e9bb7a9fc868599b56/'
schemas=json.load(open('cloudpivot-export/batch1/inputs/control_schemas.json',encoding='utf-8'))
defaults=json.load(open('cloudpivot-export/batch1/inputs/control_defaults.json',encoding='utf-8'))
schmap={s['info']['formControllerType']:s for s in schemas}
fm=json.load(open(base+'meta/form/all_001.form.json',encoding='utf-8'))
bs=fm['bizSheets'][0]
a=json.loads(bs['publishedAttributesJson'])
print('top controls', len(a))
bytype={v['type']:(k,v) for k,v in a.items()}
allcov=collections.Counter(); totalopt=0; totalpresent=0; samples={}
for ct,(k,v) in sorted(bytype.items()):
    opts=v.get('options') or {}
    sp=schmap.get(ct,{}).get('schema',{}).get('properties',{}) or {}
    dop=(defaults.get(str(ct)) or {}).get('options',{}) or {}
    present=set(opts.keys())
    expected=set(sp.keys())|set(dop.keys())
    extra=present-expected; miss=expected-present
    totalopt+=len(expected); totalpresent+=len(expected & present)
    allcov[ct]=(len(expected), len(expected & present), sorted(extra), sorted(miss))
print('total expected (schema|defaults) over all_001 types:', totalopt, 'present:', totalpresent)
for ct,(e,p,ex,mi) in allcov.items():
    if ex or mi: print(' ',ct,'expected',e,'present',p,'extra',ex,'missing',mi[:10])
# non-default values in all_001
nondef=collections.Counter(); ndetails={}
for ct,(k,v) in bytype.items():
    opts=v.get('options') or {}; dop=(defaults.get(str(ct)) or {}).get('options',{}) or {}
    n=0
    for p,val in opts.items():
        if p in dop and val!=dop[p] and val not in ('',None,False,0,[],{}): n+=1
    nondef[ct]=n
print('non-default count per type:', dict(nondef))