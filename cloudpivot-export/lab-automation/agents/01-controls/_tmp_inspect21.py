import json, sys, re
sys.stdout.reconfigure(encoding='utf-8')
schemas=json.load(open('cloudpivot-export/batch1/inputs/control_schemas.json',encoding='utf-8'))
hits=[]
for s in schemas:
    ct=s['info']['formControllerType']
    for p,d in (s.get('schema',{}).get('properties',{}) or {}).items():
        if isinstance(d,dict):
            tip=d.get('tip')
            txt=''
            if isinstance(tip,dict): txt=tip.get('content','') or ''
            elif isinstance(tip,str): txt=tip
            txt=re.sub('<[^>]+>',' ',txt); txt=re.sub('\s+',' ',txt).strip()
            if txt: hits.append((ct,p,d.get('title'),txt[:220]))
print('tips count', len(hits))
for h in hits: print(h[0], '|', h[1], '|', h[2], '|', h[3])