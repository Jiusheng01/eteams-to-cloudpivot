import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
w=json.load(open(os.path.join(base,'workflows','769530677744697345.json'),encoding='utf-8'))
print(w['workflowName'])
for l in w['links']:
    if l['linkId']=='770270838134702090':
        print(json.dumps({k:v for k,v in l.items() if k!='config'},ensure_ascii=False)[:2000])
        cs=l['config']['conditionSet']['response'].get('data') or {}
        print('conditionSet keys', list(cs.keys()), 'haveData', cs.get('haveData'), 'mapBaseId', cs.get('mapBaseId'), 'conditionKey', cs.get('conditionKey'))
        cl=l['config']['conditionList']['response'].get('data') or {}
        print('conditionList total', cl.get('total'), 'data', json.dumps(cl.get('data'),ensure_ascii=False)[:500])
        print('linkSet data', json.dumps(l['config']['linkSet']['response']['data'].get('data'),ensure_ascii=False)[:1000])
        print('linkMore', json.dumps(l['config']['linkMore']['response']['data'].get('data'),ensure_ascii=False)[:500])
for l in w['links']:
    print(l['linkId'], l['linkName'], 'hc',l['hasCondition'], 'key', l['conditionKey'], 'conds',len(l.get('conditions') or []), 'isDefault',l['isDefault'],'isReject',l['isReject'])