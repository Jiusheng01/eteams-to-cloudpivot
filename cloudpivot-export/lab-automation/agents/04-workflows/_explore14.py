import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for l in w['links']:
        for c in (l.get('conditions') or []):
            print(w['workflowName'],'|',l['linkName'],'|',l['linkId'],'|',c.get('conditionId'),'|',c.get('conditionName'),'|',c.get('conditionCn'),'|',c.get('source'),'|sql:',c.get('sqlwhere'))