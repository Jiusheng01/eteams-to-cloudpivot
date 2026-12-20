import json, pathlib, re
ROOT = pathlib.Path(r'D:\奥哲迁移\自动化\migration-framework')
idx = json.loads((ROOT/'artifacts/source-ir/index.json').read_text(encoding='utf-8'))
forms = idx['forms']; wfs = idx['workflows']
by_form = {str(x['formId']):x for x in forms}; by_wf = {str(x['workflowId']):x for x in wfs}
base = ROOT/'closure/runs/CLOSURE-BASELINE/eteams/candidate-menus'
allmenu_files = list(base.glob('menus_*.json')) + [ROOT/'closure/runs/CLOSURE-BASELINE/eteams/app-inventory/cusapp_allMenus_shiwu.json', ROOT/'closure/runs/CLOSURE-BASELINE/eteams/app-inventory/cusapp_allMenus_zhuxian.json']
for p in allmenu_files:
    d = json.loads(p.read_text(encoding='utf-8'))['data']
    rows=[]; seen=set()
    def walk(ms):
        for m in ms:
            t=m.get('pageType'); pid=str(m.get('pageId') or '')
            if t=='formdatareport': kind='form-report'
            elif t and t.startswith('workflow/'): kind='workflow-menu'
            elif t=='dir': kind='dir'
            else: kind='other'
            if t in ('formdatareport',) or (t and t.startswith('workflow/')):
                key=(t,pid)
                if key not in seen:
                    seen.add(key); rows.append((m.get('menuName'),t,pid))
            for c in m.get('children') or []: walk([c])
    walk(d.get('cusAppMenus',[]))
    print('\n===', d.get('appName'), d.get('id'), 'items', len(rows))
    for name,t,pid in rows:
        match=[]
        if pid in by_form: match.append('FORM:'+by_form[pid]['name'])
        if pid in by_wf: match.append('WF:'+by_wf[pid]['name']+' nodes='+str(by_wf[pid]['nodeCount']))
        if not match and t=='formdatareport':
            # report id may differ: try matching name contains
            for f in forms:
                if f['name']==name: match.append('FORMbyname:'+f['formId']+' fields='+str(f['fieldCount'])+' subtables='+str(f['subtableCount'])+' rel='+str(f['relationCount'])+' formula='+str(f['formulaCount']))
            for w in wfs:
                if w['name']==name: match.append('WFbyname:'+w['workflowId']+' nodes='+str(w['nodeCount']))
        print(' ',name,'|',t,'|',pid,'|',' ; '.join(match)[:240])
