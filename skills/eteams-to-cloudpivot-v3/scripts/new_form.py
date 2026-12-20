"""Validate the V5/V6 API bundle for inspection and candidate packaging without fabricating WEF metadata."""
import json


def as_obj(raw):
    return json.loads(raw) if isinstance(raw,str) else raw


def envelope(raw):
    d=as_obj(raw)
    if d.get('code') != 200 or d.get('status') is not True or d.get('fail') is True:
        raise ValueError('新版配置接口响应不成功')
    return d['data']


def check(condition,message):
    if not condition: raise ValueError(message)


def read_new(bundle):
    module=bundle.get('module')
    check(bundle.get('source')=='eteams-new-form' and module in ('workflow','biaoge'),'未确认的新版表单模块')
    d=envelope(bundle['layout']); layout=d['formLayout']; fid=bundle['formId']; lid=bundle['activeLayoutId']; mid=bundle['layoutMultiId']
    check(d['form']['id']==fid and d['form']['module']==module and layout['id']==lid
          and layout['multipleLayoutId']==mid and d['formLayoutMultiple']['id']==mid
          and d['formLayoutMultiple'].get('isDefault') is True,
          '新版表单/布局 ID 不一致')
    if module=='workflow':
        b=envelope(bundle['baseInfo'])
        check(b.get('newDesigner') is True and b.get('defaultLayoutId')==mid and b.get('defaultLayout') is True,
              '新版审批初始化与布局不一致')
    else:
        check(bundle.get('baseInfo') is None and d['formLayoutMultiple'].get('terminalType')=='PC',
              '新版业务台账默认 PC 布局不一致')
    page_module='WORKFLOW' if module=='workflow' else 'FORMDATAREPORT'
    pages=[]; ids=set(); referenced=set(); count=0
    def scan(n):
        if isinstance(n,dict):
            if n.get('templateId'): referenced.add(str(n['templateId']))
            for v in n.values():scan(v)
        elif isinstance(n,list):
            for v in n:scan(v)
    for page in layout['pageLayouts']:
        check(page['pageId']==lid and page['module']==page_module and (module=='workflow' or page.get('terminalType')=='PC'),'新版页面 ID 或模块不一致')
        rows=[]
        for c in page['comps']:
            count+=1; cid=str(c['id'])
            check(cid not in ids,'新版组件 ID 重复');ids.add(cid)
            cfg=c['config']
            check(isinstance(cfg,dict) and cfg.get('type')==c['type'],'新版组件配置/类型不一致')
            if c.get('deleteType',0) or cfg.get('isDelete'):continue
            rows.append(cfg);scan(cfg)
        pages.append((page,rows))
    check(count==bundle['componentCount'],'新版组件数量不一致')
    issues=list(bundle.get('issues',[])); templates={}
    for tid in sorted(referenced):
        try:
            t=as_obj(bundle['templates'][tid])['formDataTemplate']
            check(t['id']==tid and isinstance(t['detailsList'],list),'数据源 ID 不一致')
            raw=t['detailsList']
            check(all(x['templateId']==tid for x in raw),'选项数据源不一致')
            if str(t.get('dropDownLevel'))!='1' or t.get('hasRelate') is True or any(x.get('hasSubs') in (True,'true') for x in raw):
                issues.append({'kind':'complex_template_pending','templateId':tid})
            rows=[x for x in raw if not any(x.get(k) in (True,'true') for k in ('delete','isDelete','archive'))]
            check(all(isinstance(x.get('valueKey'),str) for x in rows),'选项值不是字符串')
            check(len({x['valueKey'] for x in rows})==len(rows),'选项值重复')
            templates[tid]={'name':t['name'],'options':[{'label':x['name'],'value':x['valueKey'],'order':x['order'],'default':x.get('defOption') in (True,'true')} for x in sorted(rows,key=lambda x:int(x['order']))]}
        except (KeyError,ValueError,TypeError) as e:
            issues.append({'kind':'missing_or_invalid_template','templateId':tid,'detail':str(e)})
    counts={}
    for key,raw in bundle.get('dictionaries',{}).items():
        cat=envelope(raw)
        if key=='formComponent':counts[key]=sum(len(g['items']) for g in cat['data'])
        elif key=='designerComponentList':counts[key]=sum(len(g.get('comps',[])) for p in cat for g in p.get('childs',[]))
        else:counts[key]=len(cat)
    return layout,pages,{'sourceFormat':'eteams-new-form','module':module,'formId':fid,'layoutId':lid,'layoutMultiId':mid,
          'componentCount':count,'sourceTemplates':templates,'dictionaryCounts':counts,'pending':issues,
          'packaging':'candidate_packaging_supported_native_base_required'}
