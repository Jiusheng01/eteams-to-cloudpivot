import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
base = r'D:\奥哲迁移\自动化\cloudpivot-export'
wf=json.load(open(os.path.join(base,'research','phase3','workflow-full.json'),encoding='utf-8'))
for k in ['meta','header','draft','summary','notifications','advancedSettings','originatePermission','workflowAdmin','runtimeActivityCrossCheck','zipDiff','sources','completeness']:
    print('='*10,k); print(json.dumps(wf[k], ensure_ascii=False)[:5000])
print('='*10,'nodes'); print(json.dumps(wf['nodes'], ensure_ascii=False)[:7000])
print('='*10,'nodeConfigSummary'); print(json.dumps(wf['nodeConfigSummary'], ensure_ascii=False)[:7000])
print('='*10,'edges'); print(json.dumps(wf['edges'], ensure_ascii=False)[:4000])