import json, pathlib, sys
ROOT=pathlib.Path(r'D:\奥哲迁移\自动化\migration-framework')
idx=json.loads((ROOT/'artifacts/source-ir/index.json').read_text(encoding='utf-8'))
forms={f['formId']:f for f in idx['forms']}
for fid in sys.argv[1:]:
    f=forms[fid]; d=json.loads((ROOT/'artifacts/source-ir'/f['documentPath']).read_text(encoding='utf-8'))
    print('\n=== FORM',fid,f['name'],'designer',f['designer'],'keys',list(d.keys()))
    for k in ['controls','layout','views','relations','relatedPanels','subtables','formulas','businessRules','dataRules','permissions','dependencies','coverage']:
        v=d.get(k)
        if isinstance(v,list): print(' ',k,len(v))
    print('--- fields/controls')
    for c in d.get('controls',[]):
        print(' ',c.get('controlId') or c.get('resourceId'),'|',c.get('name'),'| type',c.get('controlType'),'| field',c.get('fieldName') or c.get('propertyCode') or c.get('dataItemCode'),'| keys',[x for x in ['required','defaultValue','options','formula','validation','visible','editable','props'] if c.get(x) not in (None,'',[],{},False)])
    print('--- relation summaries')
    for r in d.get('relations',[]): print(' ',json.dumps({k:r.get(k) for k in ['name','relationType','sourceControlName','targetFormName','targetFormId','targetFieldName','targetFieldId','showFields','conditions','mapping','autoFill']},ensure_ascii=False)[:600])
    print('--- formula summaries')
    for x in d.get('formulas',[]): print(' ',json.dumps({k:x.get(k) for k in ['name','formulaId','formulaName','expression','formulaExpression','status','fields']},ensure_ascii=False)[:600])
    print('--- dataRule summaries')
    for x in d.get('dataRules',[])[:60]: print(' ',json.dumps({k:x.get(k) for k in ['name','ruleName','ruleType','triggerType','eventType','expression','condition','actions']},ensure_ascii=False)[:500])
