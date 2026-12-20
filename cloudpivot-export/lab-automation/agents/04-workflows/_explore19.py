import os, sys, re
sys.stdout.reconfigure(encoding='utf-8')
f=r'D:\奥哲迁移\自动化\cloudpivot-export\tools\probe\72111.js'
s=open(f,encoding='utf-8',errors='ignore').read()
for kw in ['workflowName:{type','activities:{type','propertyPermissions:{type','$schema','workflowSchemaVersion','permittedAction:{type','btnConfigList']:
    idx=[m.start() for m in re.finditer(re.escape(kw),s)]
    print(kw, idx[:10])
i=s.find('permittedAction:{type:"object"')
print('idx permittedAction schema', i)
print(s[i-30000:i-22000])