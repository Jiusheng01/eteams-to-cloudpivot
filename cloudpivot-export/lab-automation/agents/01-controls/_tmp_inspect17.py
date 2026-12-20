import json, sys
sys.stdout.reconfigure(encoding='utf-8')
v=json.load(open('cloudpivot-export/batch1-result/batch1/round2/verification.json',encoding='utf-8'))
print('keys', list(v.keys()))
for k,val in v.items():
    if k!='checks': print(k, ':', json.dumps(val,ensure_ascii=False)[:800])
print('checks:', len(v.get('checks',[])))
for c in v.get('checks',[]): print(' ', json.dumps(c,ensure_ascii=False)[:400])