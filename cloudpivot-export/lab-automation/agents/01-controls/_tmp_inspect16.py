import json, sys
sys.stdout.reconfigure(encoding='utf-8')
cat=json.load(open('cloudpivot-export/batch1/inputs/control_catalog.json',encoding='utf-8'))
for g in cat:
    print('##', g['name'], g['type'], len(g['controls']))
    for c in g['controls']:
        print(' ', c['type'], c.get('name'), c.get('title'), 'dataItemType=',c.get('dataItemType'),'formControllerType=',c.get('formControllerType'), 'keys=',sorted(c.keys()))