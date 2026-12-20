import json, pathlib, sys
ROOT=pathlib.Path(r'D:\奥哲迁移\自动化\migration-framework')
idx=json.loads((ROOT/'artifacts/source-ir/index.json').read_text(encoding='utf-8'))
wfs={w['workflowId']:w for w in idx['workflows']}
for wid in sys.argv[1:]:
    w=wfs[wid]; d=json.loads((ROOT/'artifacts/source-ir'/w['documentPath']).read_text(encoding='utf-8'))
    print('\n===',w['name'],wid,'nodes',len(d.get('nodes',[])),'edges',len(d.get('edges',[])))
    wf=d.get('workflow',{})
    for k in ['workflowId','workflowName','workflowType','designerVersion','formBinding','basic','orgControl','extensions']:
        v=wf.get(k)
        print(' WF',k,':',json.dumps(v,ensure_ascii=False)[:900] if not isinstance(v,str) else v[:300])
    print('--- nodes')
    for n in d.get('nodes',[]):
        print(' ',n.get('activityCode') or n.get('nodeId'),'|',n.get('activityType') or n.get('nodeType'),'|',n.get('activityName') or n.get('name'),'| keys',list(n.keys())[:20])
        val=n.get('raw') or n.get('original') or n.get('native')
        if isinstance(val,dict):
            keep={k:val.get(k) for k in ['participant','participantType','approvalType','approveExit','rejectToStart','reject','permittedAction','propertyPermissions','popupType','preCondition'] if k in val}
            if any(v not in (None,'',[],{}) for v in keep.values()): print('   ',json.dumps(keep,ensure_ascii=False)[:1400])
        elif n.get('raw') is None:
            keep={k:n.get(k) for k in n if k not in ['originalEvidence','dependencies','extensions','validationStatus']}
            print('   ',json.dumps(keep,ensure_ascii=False)[:1100])
    print('--- edges')
    for e in d.get('edges',[]):
        keep={k:e.get(k) for k in e if k not in ['originalEvidence','dependencies','extensions','validationStatus','raw']}
        print(' ',json.dumps(keep,ensure_ascii=False)[:900])
