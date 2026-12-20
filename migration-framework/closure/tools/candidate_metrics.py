import json, pathlib, re
ROOT=pathlib.Path(r'D:\奥哲迁移\自动化\migration-framework')
idx=json.loads((ROOT/'artifacts/source-ir/index.json').read_text(encoding='utf-8'))
forms={f['formId']:f for f in idx['forms']}; wfs={w['workflowId']:w for w in idx['workflows']}
# load full docs lazily
def load_form(fid): return json.loads((ROOT/'artifacts/source-ir'/forms[fid]['documentPath']).read_text(encoding='utf-8'))
def load_wf(wid): return json.loads((ROOT/'artifacts/source-ir'/wfs[wid]['documentPath']).read_text(encoding='utf-8'))
base=ROOT/'closure/runs/CLOSURE-BASELINE/eteams'
files=list((base/'candidate-menus').glob('menus_*.json'))+[base/'app-inventory/cusapp_allMenus_shiwu.json',base/'app-inventory/cusapp_allMenus_zhuxian.json']
name2form={f['name']:fid for fid,f in forms.items() if f['name'] not in ('','【华】业务台账')}
for p in files:
    d=json.loads(p.read_text(encoding='utf-8'))['data']; app=d['appName']; fid_set=set(); wf_set=set(); menunames=[]
    def walk(ms):
        for m in ms:
            t=m.get('pageType') or ''; pid=str(m.get('pageId') or ''); name=m.get('menuName')
            if t=='formdatareport':
                if pid in forms: fid_set.add(pid)
                elif name in name2form: fid_set.add(name2form[name])
            if t.startswith('workflow/') and pid in wfs:
                wf_set.add(pid)
            for c in m.get('children') or []: walk([c])
    walk(d.get('cusAppMenus',[]))
    for wid in list(wf_set):
        mfid=str(wfs[wid].get('mainFormId') or '')
        if mfid in forms: fid_set.add(mfid)
    total={'fields':0,'subtables':0,'relations':0,'formulas':0,'dataRules':0}
    for fid in fid_set:
        f=forms[fid]
        for k in ['fields','subtables','relations','formulas','dataRules']:
            key={'fields':'fieldCount','subtables':'subtableCount','relations':'relationCount','formulas':'formulaCount','dataRules':'dataRuleCount'}[k]
            total[k]+=f.get(key,0) or 0
    wstats=[]
    for wid in sorted(wf_set):
        w=wfs[wid]; wstats.append((w['name'],w['nodeCount'],w['edgeCount'],w['conditionCount']))
    print(f"\n=== {app} ({d['id']}) forms={len(fid_set)} wfs={len(wf_set)} totals={total}")
    for fid in sorted(fid_set):
        f=forms[fid]; print('  F',fid,f['name'],'fields',f['fieldCount'],'sub',f['subtableCount'],'rel',f['relationCount'],'formula',f['formulaCount'],'rules',f['dataRuleCount'],'designer',f['designer'])
    for w in wstats: print('  W',*w)
