import json, hashlib, datetime
from pathlib import Path
here=Path(__file__).parent
raw=here/'verify_raw'
plan=json.loads((here/'plan.json').read_text(encoding='utf-8'))
expected={f['controlType']:f for f in plan['fields']}
def load(n): return json.loads((raw/(n+'.json')).read_text(encoding='utf-8'))
def body(n): return load(n)['body']
model=body('model')['data']; fields=body('fields')['data']; form=body('form')['data']
attrs=json.loads(form.get('draftAttributesJson') or '{}')
pubattrs=json.loads(form.get('publishedAttributesJson') or '{}')
view=json.loads(form.get('draftViewJson') or '[]')
field_by={f['code']:f for f in fields}
checks=[]
def check(name, ok, detail): checks.append({'name':name,'ok':bool(ok),'detail':detail})
check('model_code',model.get('code')=='lab_cov_ctrl_01',model.get('code'))
check('model_published',model.get('published') is True,model.get('published'))
custom_codes={m['fieldCode'] for m in expected.values()}
custom_fields=[f for f in fields if f.get('code') in custom_codes]
check('fields_count',len(custom_fields)==22,{'custom':len(custom_fields),'all':len(fields)})
check('all_custom_fields_published',sum(1 for f in custom_fields if f.get('published'))==22,sum(1 for f in custom_fields if f.get('published')))
check('form_present',form.get('code')=='lab_cov_ctrl_01',form.get('code'))
check('form_published',form.get('published') is True,form.get('published'))
check('draft_attrs_count',len(attrs)==22,len(attrs))
check('draft_view_count',sum(len(r) for r in view)==22,view[:2])
check('published_attrs_count',len(pubattrs)==22,len(pubattrs))
type_map={}
for t,meta in expected.items():
 code=meta['fieldCode']
 c=attrs.get(code)
 f=field_by.get(code)
 ok=bool(c and f and f.get('propertyType')==meta['propertyType'] and c.get('type')==t)
 type_map[str(t)]={'expectedControlType':t,'fieldCode':code,'fieldPropertyType':f.get('propertyType') if f else None,'formControlType':c.get('type') if c else None,'ok':ok,'published':f.get('published') if f else None}
 check('control_'+str(t),ok,type_map[str(t)])
check('all_22_control_types',all(v['ok'] for v in type_map.values()),sum(1 for v in type_map.values() if v['ok']))
out={'schemaVersion':'1.0.0','generatedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'experimentId':'EXP-COV-CTRL-001','runId':'RUN-20261219-COV-CTRL-001','method':'read-only GET via pinned admin CDP target','planSha256':plan['planSha256'],'checks':checks,'controlTypes':type_map,'summary':{'total':len(checks),'passed':sum(1 for c in checks if c['ok']),'failed':[c['name'] for c in checks if not c['ok']]},'evidenceDir':'experiments/full-coverage/EXP-COV-CTRL-001/verify_raw'}
(here/'verification.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(out['summary'],ensure_ascii=False))
for c in checks:
 if not c['ok']: print('FAIL',c['name'],c['detail'])
