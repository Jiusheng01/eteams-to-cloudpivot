import json, pathlib, hashlib
ROOT=pathlib.Path(r'D:\奥哲迁移\自动化\migration-framework')
inv=ROOT/'closure/artifacts/cloudpivot/inventory'
apps=json.loads((inv/'apps_compact.json').read_text(encoding='utf-8'))['apps']
types={}; result=[]
for a in apps:
    code=a['code']; h=hashlib.sha256(code.encode()).hexdigest()[:10]
    p=inv/f'trees_{h}.json'
    if not p.exists(): continue
    d=json.loads(p.read_text(encoding='utf-8'))['body'].get('data') or []
    rows=[]; cur={'app':code,'name':a['name'],'ns':a['appNameSpace'],'models':[],'queries':[],'workflows':[],'other':[]}
    def walk(ns):
        for n in ns or []:
            t=n.get('type'); types[t]=types.get(t,0)+1
            if t=='BizModel': cur['models'].append({'name':n.get('name'),'code':n.get('code'),'published':n.get('published'),'bindWorkflow':n.get('bindWorkflow'),'children':len(n.get('children') or [])})
            elif t in ('Workflow','Process','WorkflowModel') or 'orkflow' in str(t): cur['workflows'].append({'name':n.get('name'),'code':n.get('code'),'type':t,'published':n.get('published')})
            elif t in ('Query','ListView','BizQuery'): cur['queries'].append(n.get('name'))
            elif t!='Folder': cur['other'].append({'type':t,'name':n.get('name'),'code':n.get('code')})
            walk(n.get('children'))
    walk(d); result.append(cur)
out={'types':types,'apps':result}
(ROOT/'closure/artifacts/cloudpivot/inventory/apps_summary.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('TYPES',types)
for a in result:
    print('\n',a['app'],a['name'],'ns',a['ns'],'models',len(a['models']),'queries',len(a['queries']),'wf',len(a['workflows']))
    for m in a['models']: print('  M',m['code'],'|',m['name'],'| pub',m['published'])
    for w in a['workflows']: print('  W',w.get('code'),'|',w.get('name'),'| pub',w.get('published'))
    if a['other'][:5]: print('  OTHER',a['other'][:8])
