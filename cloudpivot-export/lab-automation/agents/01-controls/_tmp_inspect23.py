import json, sys, re
sys.stdout.reconfigure(encoding='utf-8')
defaults=json.load(open('cloudpivot-export/batch1/inputs/control_defaults.json',encoding='utf-8'))
print('defaults 300:', json.dumps(defaults['300'],ensure_ascii=False))
print('defaults 14:', json.dumps(defaults['14'],ensure_ascii=False)[:800])
print('defaults 250:', json.dumps(defaults['250'],ensure_ascii=False)[:800])
print('defaults 201:', json.dumps(defaults['201'],ensure_ascii=False)[:1500])
r=json.load(open('cloudpivot-export/batch1-result/batch1/round2/request-form-update.json',encoding='utf-8'))
da=json.loads(r['draftAttributesJson'])
sh=da['lab_f_sheet']
print('sheet keys:', list(sh.keys()))
print('sheet columns count', len(sh.get('columns',[])), 'statistics', len(sh.get('statistics',[])))
for c in sh.get('columns',[]): print(' col', c.get('key'), c.get('type'), 'optkeys', len(c.get('options',{})), sorted(c.get('options',{}).keys())[:50])
for st in sh.get('statistics',[]): print(' stat', json.dumps(st,ensure_ascii=False)[:800])
# search source for statisticMode values
for fn in ['cloudpivot-export/tools/probe/hits/20156.091644cf.js','cloudpivot-export/tools/probe/hits/26569.226b218c.js','cloudpivot-export/tools/probe/main.af392519.js']:
    t=open(fn,encoding='utf-8',errors='ignore').read()
    for m in re.finditer('statisticMode', t):
        print(fn.split('/')[-1], m.start(), t[max(0,m.start()-200):m.start()+200].replace('\n',' ')[:400]); break