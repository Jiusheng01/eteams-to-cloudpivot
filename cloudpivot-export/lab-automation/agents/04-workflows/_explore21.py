import os, sys, re
sys.stdout.reconfigure(encoding='utf-8')
f=r'D:\奥哲迁移\自动化\cloudpivot-export\tools\probe\72111.js'
s=open(f,encoding='utf-8',errors='ignore').read()
for kw in ['activities:{','conditionGroups','conditionGroup','ruleConditionGroup:{','expression:{','formula:{','childMatchType:{','workflowCode:{','workflowName:{']:
    idx=[m.start() for m in re.finditer(re.escape(kw),s)]
    print(kw, idx[:15])
print('==== 630000-638000')
print(s[630000:638000])