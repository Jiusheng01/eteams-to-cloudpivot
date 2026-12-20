"""Recognize specific automatically generated 8.6.51 scaffold metadata.
Only exact normalized structures observed in native exports are accepted.
"""
import json
import hashlib

VOLATILE={'id','createdBy','modifiedBy','createdTime','modifiedTime','queryId'}

def fingerprint(value,code):
    def normalize(v):
        if isinstance(v,dict):
            return {k:normalize(x) for k,x in v.items() if k not in VOLATILE}
        if isinstance(v,list): return [normalize(x) for x in v]
        if v==code:return '@schema'
        return v
    return hashlib.sha256(json.dumps(normalize(value),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

# Replace with fingerprints verified from independent blank and control-test native exports.
RULES_HASHES={'ba534a31447c80c36f7161fba6d4cc7fcd11333404be81009703ee4ee71e3975'}
QUERY_HASHES={'c368cb50a66f2da814a415612b957592ed63ee63b71f363cfc7ccfa27127f83a','ee2c4418bfe59cb9547186b10000000000af5927e20334d9c44e7f1d90ec887e','b35bebb45d1d7af36a1086774b566989e7b9001b82c3181111533cec4936b89f','381766a3b2baa8be60a7f1c30ebfc68c3e9e8a6c6526352e452e5873a4d4c591'}
CHECK_HASHES={'489df09c27845fe14ad76aed2276fdea2a2e32066317bbdf9d9c6264e122118c'}

def native_rules(dm,code):
    rules=dm.get('businessRule')
    return isinstance(rules,list) and fingerprint(rules,code) in RULES_HASHES

def native_length_checks(dm,code):
    checks=dm.get('bizDataRuleModels') or []
    props={p['code']:p for p in dm['bizSchema'][0]['properties']}
    for row in checks:
        p=props.get(row.get('propertyCode'))
        if not p or p.get('defaultProperty') or json.loads(row.get('options') or 'null')!={'maxLength':p.get('propertyLength')}:
            return False
        x=dict(row,propertyCode='@field',options='@length')
        if fingerprint(x,code) not in CHECK_HASHES:return False
    return True

def native_query(q,code):
    return fingerprint(q.get('queryConditions'),code) in QUERY_HASHES and all(
        c.get('queryId')==q.get('id') and c.get('schemaCode')==code for c in q['queryConditions'])

def empty_print(form,code):
    sheets=form['bizSheets']
    if len(sheets)!=2:return False
    s,pr=sheets
    try:
        config=json.loads(s['printTemplateJson'])
        if config!=[{'sheetCode':code+'_print','name_i18n':s['name_i18n'],'name':s['name']}]:return False
    except (KeyError,TypeError,ValueError):return False
    return pr.get('code')==code+'_print' and pr.get('formType')=='PRINT_TEMPLATE' and not pr.get('published') and all(
        not json.loads(pr.get(k) or 'null') for k in ('draftAttributesJson','publishedAttributesJson','draftViewJson','publishedViewJson','draftActionsJson','publishedActionsJson','draftHtmlJson','publishedHtmlJson'))

def equivalent_draft(sheet,dm):
    if not sheet.get('existDraft'):return True
    for k in ('ViewJson','ActionsJson','HtmlJson'):
        if sheet.get('draft'+k)!=sheet.get('published'+k):return False
    a=json.loads(sheet['publishedAttributesJson']);b=json.loads(sheet['draftAttributesJson'])
    if a.keys()!=b.keys():return False
    props={p['code']:p for p in dm['bizSchema'][0]['properties']}
    for k in a:
        x,y=a[k],b[k]
        if x==y:continue
        if {i:v for i,v in x.items() if i!='options'}!={i:v for i,v in y.items() if i!='options'}:return False
        xo,yo=x['options'],y['options']
        if x['type'] not in (1,7,19):return False
        for field in xo.keys()|yo.keys():
            if xo.get(field)==yo.get(field):continue
            if field in ('labels','dictionariesData') and xo.get(field) in (None,'') and yo.get(field) in (None,''):continue
            if field=='maxLength' and xo.get(field) in (None,'') and yo.get(field)==props.get(k,{}).get('propertyLength'):continue
            return False
    return sheet.get('draftSchemaOptionsJson') in (None,'','[]','{}')
