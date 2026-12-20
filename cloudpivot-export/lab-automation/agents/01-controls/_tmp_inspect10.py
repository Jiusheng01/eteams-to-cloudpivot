import json, sys
sys.stdout.reconfigure(encoding='utf-8')
dm=json.load(open('cloudpivot-export/research/phase3/data-model-full.json',encoding='utf-8'))
print('typeEnumeration:', json.dumps(dm['typeEnumeration'],ensure_ascii=False,indent=1))
print('zipDiff:', json.dumps(dm['zipDiff'],ensure_ascii=False,indent=1)[:3000])
fm=json.load(open('cloudpivot-export/research/phase3/form-full.json',encoding='utf-8'))
print('control[0]:', json.dumps(fm['controls'][0],ensure_ascii=False)[:2000])
zc=json.load(open('cloudpivot-export/research/phase3/zip-api-comparison.json',encoding='utf-8'))
for dom in zc['domains']:
    print('DOMAIN', dom.get('domain'), '| keys', list(dom.keys()))
    if dom.get('domain') in ('dataModel','form','data-model','forms'):
        print(json.dumps(dom,ensure_ascii=False)[:2500])