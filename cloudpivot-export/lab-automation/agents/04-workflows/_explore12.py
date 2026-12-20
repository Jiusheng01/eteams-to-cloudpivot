import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
menus=collections.Counter(); usable=collections.Counter(); bytype=collections.Counter()
hide=collections.Counter(); hide_str=0; nodes_with_top=0; nodes_with_more=0; nodes_with_hide=0
sample_menu={}
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for n in w['nodes']:
        d=n['config']['nodeMenu'].get('response',{}).get('data') or {}
        if d.get('topmenu'): nodes_with_top+=1
        if d.get('moremenu'): nodes_with_more+=1
        hm=d.get('hidemenu')
        if hm: nodes_with_hide+=1
        if isinstance(hm,list):
            for x in hm:
                if isinstance(x,str): hide[x]+=1; hide_str+=1
        for kind in ['topmenu','moremenu']:
            for m in d.get(kind) or []:
                mt=m.get('menutype'); menus[(kind,mt)]+=1; usable[(kind,mt,str(m.get('useable')))]+=1
                bytype[(n['nodeType'],kind,mt,str(m.get('useable')))]+=1
                if (kind,mt) not in sample_menu: sample_menu[(kind,mt)]=m.get('defaultName')
print('nodes with top/more/hide',nodes_with_top,nodes_with_more,nodes_with_hide, 'hide strings',hide_str)
print('\nMENUS by kind/type:')
for (k,mt),c in menus.most_common(80): print(' ',k,mt,c, 'useable:', {u:usable[(k,mt,u)] for u in ['0','1']}, 'name=',sample_menu[(k,mt)])
print('\nhide string top:', hide.most_common(30))
print('\nBY nodeType (selected):')
for k,c in sorted(bytype.items(), key=lambda x:(x[0][0],x[0][1],x[0][2],x[0][3])): print(' ',k,c)