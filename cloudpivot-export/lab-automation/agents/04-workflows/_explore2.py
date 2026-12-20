import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
w=json.load(open(os.path.join(base,'workflows','749911202781421569.json'),encoding='utf-8'))
for idx in [1,2]:
    n=w['nodes'][idx]
    print('='*25, 'NODE', idx, n['nodeName'], n['nodeType'], n['operatorNameStr'])
    d=n['config']['nodeSet']['response']['data']
    print('data.data:', json.dumps(d.get('data'),ensure_ascii=False)[:2000])
    print('customParameters:', json.dumps(d.get('customParameters'),ensure_ascii=False)[:1000])
    for k,v in d['items'].items():
        s=json.dumps(v,ensure_ascii=False)
        print('  ITEM', k, len(s), s[:1200])