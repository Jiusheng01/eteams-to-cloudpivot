import json, os, sys, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl=json.load(open(os.path.join(base,'workflow-list.json'),encoding='utf-8'))
ids=[w['workflowId'] for w in wl['workflows']]
fields=['groupType','groupTypeId','bigTypeId','signOrder','signOrderCN','orSignType','orSignNum','isLastCycle','isLastCycleCN','objLevelType','objLevelTypeCN','includeType','includeTypeCN','isBelong','isBelongCN','coIsOpen','coOperatorType','coSignOrder','competeSignOrder','competeOtherView','virtualId','virtualIdCN','level','levelObj','conditionId','customSqlSource','customActionName','customActionClazz','isExtendType','isOpen','excludeSet','coOperator','coOperatorCN','itemName']
vals={f:collections.Counter() for f in fields}
rules=0; groups=0; bygroup=collections.Counter(); rule_by_wf=collections.Counter()
for wid in ids:
    w=json.load(open(os.path.join(base,'workflows',wid+'.json'),encoding='utf-8'))
    for n in w['nodes']:
        for g in n.get('operatorGroups') or []:
            groups+=1; bygroup[g.get('groupName')]+=1
            arr=(g.get('detail',{}).get('response',{}).get('data') or [])
            for r in arr:
                rules+=1; rule_by_wf[wid]+=1
                for f in fields:
                    v=r.get(f,'<MISSING>')
                    s=json.dumps(v,ensure_ascii=False,sort_keys=True) if not isinstance(v,str) else v
                    if len(s)>120: s=s[:117]+'...'
                    vals[f][s]+=1
print('groups',groups,'rules',rules)
print('by groupName', bygroup.most_common(30))
for f in fields:
    c=vals[f]; print('\n###',f,'distinct',len(c)); [print('   ',n,repr(k)[:200]) for k,n in c.most_common(30)]