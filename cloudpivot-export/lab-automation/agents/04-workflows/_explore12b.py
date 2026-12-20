import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for n in w['nodes']:
        d=n['config']['nodeMenu'].get('response',{}).get('data') or {}
        for kind in ['topmenu','moremenu','hidemenu']:
            v=d.get(kind)
            if v and not isinstance(v,list): print('nonlist',wid,n['nodeId'],kind,type(v),str(v)[:300])
            if isinstance(v,list):
                for x in v:
                    if not isinstance(x,dict): print('non-dict',wid,n['nodeId'],kind,type(x),str(x)[:200])