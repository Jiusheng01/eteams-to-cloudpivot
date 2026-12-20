import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
cnt=collections.Counter(); samples=[]
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for l in w['links']:
        if l.get('hasCondition') or l.get('conditions'):
            cnt['hasCondition']+=1
            samples.append((wid,w['workflowName'],l))
print('conditional links', len(samples))
wid,nm,l=samples[0]
print('SAMPLE', wid, nm, json.dumps({k:v for k,v in l.items() if k not in ('config',)},ensure_ascii=False)[:3000])
print('conditionSet keys:', list(l['config']['conditionSet'].keys()))
print('conditionSet:', json.dumps(l['config']['conditionSet'],ensure_ascii=False)[:5000])
print('conditionList:', json.dumps(l['config']['conditionList'],ensure_ascii=False)[:5000])
print('linkMore:', json.dumps(l['config']['linkMore'],ensure_ascii=False)[:3000])
print('linkSet data:', json.dumps(l['config']['linkSet'].get('response',{}).get('data',{}).get('data'),ensure_ascii=False)[:2000])