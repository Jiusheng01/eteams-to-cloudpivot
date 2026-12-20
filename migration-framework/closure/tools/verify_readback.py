#!/usr/bin/env python3
"""Independent post-publish readback and Target IR <-> live consistency check."""
import datetime,hashlib,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT/'src'))
from eteams_to_cloudpivot.adapters.cloudpivot.cdp_transport import CdpTransport
OUT=ROOT/'closure'; RUN=OUT/'runs/RUN-20261220-HR-VERIFY'; RAW=RUN/'raw'; RAW.mkdir(parents=True,exist_ok=True); NOW=datetime.datetime.now().astimezone().isoformat()
def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def write(p,o): pathlib.Path(p).write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding='utf-8')
tir=load(OUT/'TARGET_APPLICATION_IR.json'); scope=load(OUT/'MIGRATION_TARGET_SCOPE.json'); APP=tir['targetApplication']['appCode']; NS=tir['targetApplication']['namespace']
tr=CdpTransport(target_id='1E69701F615F9047C202A6BA8EB84D93'); calls=[]
def get(name,api):
    r=tr.request_json('GET',api); doc={'capturedAt':datetime.datetime.now().astimezone().isoformat(),'api':api,'status':r.status,'body':r.body}; write(RAW/(name+'.json'),doc); calls.append({'name':name,'api':api,'status':r.status,'errcode':(r.body or {}).get('errcode') if isinstance(r.body,dict) else None})
    if r.status!=200 or not isinstance(r.body,dict) or r.body.get('errcode') not in (0,None): raise SystemExit(f'GET failed {name} {r.status}')
    return r.body.get('data')
app=get('app_get',f'/api/api/app/apppackage/get?appCode={APP}'); trees=get('trees',f'/api/api/app/apppackage/trees?appCode={APP}&expandAll=true')
live={'capturedAt':NOW,'app':app,'trees':trees,'models':{},'forms':{},'workflows':{}}
def flat(ns):
    out=[]
    for n in ns or []: out.append(n); out+=flat(n.get('children'))
    return out
nodes=flat(trees)
for n in nodes:
    if n.get('type')=='BizModel' and n.get('code'):
        mc=n['code']; live['models'][mc]=get('model_'+mc,f'/api/api/app/bizmodels/get_all?schemaCode={mc}')
        live['models'][mc+':properties']=get('properties_'+mc,f'/api/api/app/bizproperty/list?schemaCode={mc}&formCode={mc}&sortType=')
        sl=get('sheetlist_'+mc,f'/api/api/app/bizsheet/list?schemaCode={mc}'); live['forms'][mc]={'list':sl,'get':get('sheet_'+mc,f'/api/api/app/bizsheet/get?schemaCode={mc}&sheetCode={mc}')}
    if n.get('type')=='Page' or n.get('type')=='CustomPage': pass
for w in tir['workflows']:
    wc=w['workflowCode']; mc=w['targetModelCode']; live['workflows'][wc]={'list':get('workflowlist_'+wc,f'/api/api/app/workflow/list?schemaCode={mc}'),'draft':get('workflowdraft_'+wc,f'/api/api/workflow/get_draft?workflowCode={wc}')}
write(RAW/'readback_snapshot.json',live); write(RUN/'readback_manifest.json',{'capturedAt':NOW,'calls':calls,'callCount':len(calls),'appCode':APP,'namespace':NS,'appId':scope['actualIdentity']['appId']})
# -------- Target IR vs live checks --------
checks=[]
def ck(id,passed,detail='',severity='critical'):
    checks.append({'id':id,'passed':bool(passed),'severity':severity,'detail':str(detail)[:1000]})
def jload(v,default):
    if isinstance(v,(dict,list)): return v
    if isinstance(v,str):
        try: return json.loads(v)
        except Exception: return default
    return default
ck('app-identity',app.get('code')==APP and app.get('appNameSpace')==NS and app.get('id')==scope['actualIdentity']['appId'],app.get('code'))
# models + properties + form
for m in tir['models']:
    mc=m['modelCode']; lm=live['models'].get(mc); lp=live['models'].get(mc+':properties') or []
    ck('model:'+mc,'isinstance' if False else isinstance(lm,dict) and lm.get('code')==mc and lm.get('name')==m['targetName'],{'live':lm.get('name') if isinstance(lm,dict) else None,'target':m['targetName']})
    ck('model-published:'+mc,isinstance(lm,dict) and lm.get('published') is True,lm.get('published') if isinstance(lm,dict) else None)
    top=next((n for n in nodes if n.get('type')=='BizModel' and n.get('code')==mc),{})
    ck('menu-tree:'+mc,top.get('appCode')==APP and top.get('published') is True,{'appCode':top.get('appCode'),'published':top.get('published')})
    # property catalog: top-level fields + subtable nested
    bycode={p.get('code'):p for p in lp if isinstance(p,dict)}
    for p in m['properties']:
        got=bycode.get(p['code'])
        ck('field-exists:'+p['code'],got is not None and got.get('name')==p['name'] and got.get('propertyType')==p['propertyType'],{'want':{'name':p['name'],'propertyType':p['propertyType']},'got':{k:got.get(k) for k in ['name','propertyType','propertyLength','published']} if got else None})
        if got:
            ck('field-published:'+p['code'],got.get('published') is True,got.get('published'))
            if p['options']:
                oo={o.get('value') for o in jload(got.get('options'),{}).get('optionsSet',{}).get('custom',[]) if isinstance(o,dict)}
                ck('field-options:'+p['code'],oo=={str(x['value']) for x in p['options']},{'want':[str(x['value']) for x in p['options']],'got':sorted(oo)})
    for s in m['subtables']:
        got=bycode.get(s['code'])
        ck('subtable-exists:'+s['code'],got is not None and got.get('propertyType')==8,{'got':got.get('propertyType') if got else None})
        if got:
            sub=jload(got.get('subSchema'),{}); kids={c.get('code'):c for c in (sub.get('properties') or []) if isinstance(c,dict)}
            for c in s['columns']:
                k=kids.get(c['code']); ck('subcol:'+c['code'],k is not None and k.get('name')==c['name'] and k.get('propertyType')==c['propertyType'],{'got':{kk:k.get(kk) for kk in ['name','propertyType']} if k else None})
    # form draft
    fg=live['forms'].get(mc,{}).get('get') or {}; attrs=jload(fg.get('draftAttributesJson'),{}); view=jload(fg.get('draftViewJson'),[])
    ck('form-exists:'+mc,fg.get('code')==mc and fg.get('schemaCode')==mc,{'code':fg.get('code'),'schemaCode':fg.get('schemaCode')})
    ck('form-published:'+mc,fg.get('published') is True,fg.get('published'))
    want_attrs=jload(m['formDraft']['draftAttributesJson'],{}); want_view=jload(m['formDraft']['draftViewJson'],[])
    ck('form-control-count:'+mc,len(attrs)==len(want_attrs),{'live':len(attrs),'target':len(want_attrs)})
    ck('form-layout-order:'+mc,view==want_view,{'liveKeys':[x[0] if x else None for x in view][:60]})
    for k in want_attrs:
        wa=want_attrs[k]; ga=attrs.get(k)
        if ga is None: ck('form-control:'+k,False,'missing'); continue
        ck('form-control-type:'+k,ga.get('type')==wa.get('type'),{'live':ga.get('type'),'want':wa.get('type')})
        wopt=wa.get('options',{}); gopt=ga.get('options',{})
        ck('form-control-name:'+k,gopt.get('name')==wopt.get('name'),{'live':gopt.get('name'),'want':wopt.get('name')})
        for flag in ['requiredFormula','readonlyFormula','visible']:
            if flag in wopt: ck(f'form-{flag}:{k}',str(gopt.get(flag))==str(wopt.get(flag)),{'live':gopt.get(flag),'want':wopt.get(flag)})
        if wopt.get('optionsSet'):
            gv=[o.get('value') for o in (gopt.get('optionsSet') or {}).get('custom',[]) if isinstance(o,dict)]; wv=[o.get('value') for o in wopt['optionsSet']['custom']]
            ck('form-options:'+k,gv==wv,{'live':gv,'want':wv})
        if wa.get('type')==201:
            gcols=[c.get('key') for c in ga.get('columns') or []]; wcols=[c.get('key') for c in wa.get('columns') or []]
            ck('form-subtable-columns:'+k,gcols==wcols,{'live':gcols,'want':wcols})
    # published snapshot exists?
    pa=jload(fg.get('publishedAttributesJson'),{}); pv=jload(fg.get('publishedViewJson'),[])
    ck('form-published-attrs:'+mc,len(pa)==len(want_attrs) and len(pa)>0,{'publishedControls':len(pa)})
    ck('form-published-view:'+mc,pv==want_view,{'publishedRows':len(pv) if isinstance(pv,list) else None})
# workflows
for w in tir['workflows']:
    wc=w['workflowCode']; mc=w['targetModelCode']; got=live['workflows'].get(wc,{}); d=got.get('draft') or {}; wl=got.get('list') or []
    ck('workflow-published:'+wc,d.get('published') is True,{'draftPublished':d.get('published'),'listCount':len(wl)})
    ck('workflow-schema:'+wc,d.get('schemaCode')==mc and d.get('workflowCode')==wc,{'schema':d.get('schemaCode'),'code':d.get('workflowCode')})
    acts=d.get('activities') or []; tpl=w['updateTemplate']; tacts=tpl['activities']
    ck('workflow-activity-count:'+wc,len(acts)==len(tacts),{'live':len(acts),'target':len(tacts),'source':w['sourceActivityCount']})
    ck('workflow-activity-order:'+wc,[(a.get('activityCode'),a.get('activityType'),a.get('activityName')) for a in acts]==[(a.get('activityCode'),a.get('activityType'),a.get('activityName')) for a in tacts],{'live':[(a.get('activityCode'),a.get('activityName')) for a in acts]})
    for a in acts:
        if a.get('activityType')=='PARTICIPANT':
            ta=next((x for x in tacts if x.get('activityCode')==a.get('activityCode')),{})
            ck('workflow-participant:'+wc+':'+str(a.get('activityCode')),a.get('participant')==ta.get('participant') and a.get('participantType')==ta.get('participantType'),{'live':a.get('participant'),'want':ta.get('participant')})
    ck('workflow-rules:'+wc,len(d.get('rules') or [])==len(tpl['rules']),{'live':len(d.get('rules') or []),'target':len(tpl['rules'])})
    ck('workflow-originator:'+wc,(d.get('originateActivity') or {}).get('participant')=='{Originator}',{'participant':(d.get('originateActivity') or {}).get('participant')})
    ck('workflow-node-extra-recorded:'+wc,len(acts)==w['sourceActivityCount']+1,{'source':w['sourceActivityCount'],'target':len(acts),'reason':'synthetic 发起/{Originator} platform requirement'})
summary={'total':len(checks),'passed':sum(1 for c in checks if c['passed']),'failed':sum(1 for c in checks if not c['passed']),'failures':[c for c in checks if not c['passed']]}
ver={'schemaVersion':'1.0.0','generatedAt':NOW,'kind':'target-ir-vs-live-readback','appCode':APP,'appId':scope['actualIdentity']['appId'],'namespace':NS,'checks':checks,'summary':summary,'readbackManifest':'readback_manifest.json'}
write(RUN/'TARGET_IR_VS_READBACK.json',ver)
print('checks',summary['total'],'passed',summary['passed'],'failed',summary['failed'])
for f in summary['failures'][:25]: print('FAIL',f['id'],f['detail'][:250])
