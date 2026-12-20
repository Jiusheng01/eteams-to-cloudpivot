import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
print('ids',len(ids))
config_keys=collections.Counter(); item_keys=collections.Counter(); node_keys=collections.Counter(); link_keys=collections.Counter(); linkconfig_keys=collections.Counter()
ns_items_keys=collections.Counter(); ns_layout_labels=collections.Counter()
node_set_items=collections.Counter()
first=True
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for n in w['nodes']:
        for k in n: node_keys[k]+=1
        for k,v in n['config'].items():
            config_keys[k]+=1
        ns=n['config'].get('nodeSet',{})
        if ns.get('ok'):
            d=ns['response'].get('data') or {}
            for k in d: item_keys['data.'+k]+=1
            for it in (d.get('items') or {}): ns_items_keys[it]+=1
            for row in (d.get('layout') or []):
                for cell in row:
                    ns_layout_labels[cell.get('label') or cell.get('id')]+=1
    for l in w['links']:
        for k in l: link_keys[k]+=1
        for k,v in (l.get('config') or {}).items(): linkconfig_keys[k]+=1
print('NODE KEYS',node_keys)
print('CONFIG KEYS',config_keys)
print('nodeSet data keys',item_keys)
print('nodeSet items keys',ns_items_keys)
print('nodeSet layout labels',ns_layout_labels.most_common(80))
print('LINK KEYS',link_keys)
print('LINK CONFIG KEYS',linkconfig_keys)