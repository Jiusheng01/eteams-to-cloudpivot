import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
a=b=c=d=0
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for l in w['links']:
        a+=bool(l.get('hasCondition')); b+=bool(l.get('conditionKey')); c+=bool(l.get('conditions')); d+=bool(l.get('config',{}).get('conditionList',{}).get('response',{}).get('data',{}).get('total'))
    for l in w['structure']['links']:
        if l.get('hasCondition') and not any(x['linkId']==l['linkId'] and x.get('hasCondition') for x in w['links']): print('struct only', wid, l['linkId'])
print('hasCondition',a,'conditionKey',b,'conditions',c,'conditionList total',d)
# inspect any link with conditionKey but no hasCondition
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for l in w['links']:
        if bool(l.get('conditionKey'))!=bool(l.get('hasCondition')): print('mismatch', wid, l['linkId'], l.get('hasCondition'), l.get('conditionKey'))