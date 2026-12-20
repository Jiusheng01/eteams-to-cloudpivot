import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
base = r'D:\奥哲迁移\自动化\cloudpivot-export'
wf=json.load(open(os.path.join(base,'research','phase3','workflow-full.json'),encoding='utf-8'))
print('workflow-full type', type(wf).__name__)
if isinstance(wf,dict):
    print('keys', list(wf.keys()))
    for k,v in wf.items():
        print(' ', k, type(v).__name__, (len(v) if hasattr(v,'__len__') else v))
    for k in wf:
        if isinstance(wf[k], list) and wf[k]:
            print('SAMPLE', k, json.dumps(wf[k][0], ensure_ascii=False)[:4000])
elif isinstance(wf,list):
    print('len', len(wf)); print(json.dumps(wf[0],ensure_ascii=False)[:4000])
print()
dm=json.load(open(os.path.join(base,'research','phase3','data-model-full.json'),encoding='utf-8'))
print('data-model keys', list(dm.keys()) if isinstance(dm,dict) else type(dm))
for k,v in (dm.items() if isinstance(dm,dict) else []):
    print(' ', k, type(v).__name__, (len(v) if hasattr(v,'__len__') else v))
form=json.load(open(os.path.join(base,'research','phase3','form-full.json'),encoding='utf-8'))
print('form keys', list(form.keys()) if isinstance(form,dict) else type(form))
for k,v in (form.items() if isinstance(form,dict) else []):
    print(' ', k, type(v).__name__, (len(v) if hasattr(v,'__len__') else v))