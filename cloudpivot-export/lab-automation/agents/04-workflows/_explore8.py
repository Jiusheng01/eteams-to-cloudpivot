import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
print('list total', wl['total'], 'workflows len', len(wl['workflows']))
print('statusSummary', wl['statusSummary'], 'collectionSummary', wl['collectionSummary'])
ids=[w['workflowId'] for w in wl['workflows']]
agg=collections.Counter(); hc=0; cond=0; condlinks=0; perwf=[]
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    agg['nodes']+=len(w['nodes']); agg['links']+=len(w['links'])
    agg['nodes_structure']+=len(w['structure']['nodes']); agg['links_structure']+=len(w['structure']['links'])
    ncond=sum(1 for l in w['links'] if l.get('hasCondition')); hc+=ncond
    c=sum(len(l.get('conditions') or []) for l in w['links']); cond+=c
    cl=sum(1 for l in w['links'] if l.get('conditions')); condlinks+=cl
    agg['opgroups']+=sum(len(n.get('operatorGroups') or []) for n in w['nodes'])
    rules=sum(len(g.get('detail',{}).get('response',{}).get('data') or []) for n in w['nodes'] for g in (n.get('operatorGroups') or []))
    agg['rules']+=rules
    fp=sum(1 for n in w['nodes'] if n.get('fieldPermission',{}).get('ok'))
    agg['fp_ok']+=fp
    agg['fp_nonempty']+=sum(1 for n in w['nodes'] if n.get('fieldPermissionSummary'))
    agg['nodes_with_perm']+=sum(1 for n in w['nodes'] if (n.get('fieldPermissionSummary') or {}).get('permissionId'))
    if ncond or c: perwf.append((w['workflowName'],wid,ncond,c,len(w['nodes']),len(w['links'])))
print('agg',agg,'hasCondition',hc,'condition entries',cond,'links with conditions',condlinks)
print('workflow-list sums:', sum(x['counts']['nodes'] for x in wl['workflows']), sum(x['counts']['links'] for x in wl['workflows']), sum(x['counts']['conditionLinks'] for x in wl['workflows']), sum(x['counts']['operatorGroups'] for x in wl['workflows']))
print('workflows with conditions:', len(perwf)); [print(' ',p) for p in perwf]