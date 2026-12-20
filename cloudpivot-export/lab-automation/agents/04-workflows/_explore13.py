import json, os, sys, collections, re
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
sign_nodes=[]; add_nodes=[]; sub_nodes=[]
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for n in w['nodes']:
        d=n['config']['nodeSet'].get('response',{}).get('data',{}).get('data') or {}
        if d.get('nodeSignSet'): sign_nodes.append((wid,w['workflowName'],n))
        if d.get('addAction'): add_nodes.append((wid,w['workflowName'],n))
        if d.get('subWfSet'): sub_nodes.append((wid,w['workflowName'],n))
print('sign nodes',len(sign_nodes),'addAction nodes',len(add_nodes),'subwf nodes',len(sub_nodes))
wid,wn,n=sign_nodes[0]
print('SIGN SAMPLE', wid, wn, n['nodeId'], n['nodeName'], n['nodeType'])
def find_keys(o, pat, path=''):
    if isinstance(o,dict):
        for k,v in o.items():
            p=path+'/'+k
            if re.search(pat,k,re.I): print('KEY',p, str(v)[:300])
            find_keys(v,pat,p)
    elif isinstance(o,list):
        for i,x in enumerate(o[:5]): find_keys(x,pat,path+'[]')
find_keys(n['config'],'sign|opinion|comment|postil', '')
print('--- node sign-related raw nodeSet data:', json.dumps({k:v for k,v in (n['config']['nodeSet']['response']['data']['data'] or {}).items() if 'sign' in k.lower() or 'action' in k.lower()},ensure_ascii=False)[:1000])
wid,wn,n=add_nodes[0]
print('ADDACTION SAMPLE', wid, wn, n['nodeId'], n['nodeName'], n['nodeType'])
find_keys(n['config'],'addAction|addaction', '')
print('sub', [(x[0],x[1],x[2]['nodeName']) for x in sub_nodes])