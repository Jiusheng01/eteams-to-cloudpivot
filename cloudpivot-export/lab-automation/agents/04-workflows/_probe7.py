import os, sys, re, glob
sys.stdout.reconfigure(encoding='utf-8')
root=r'D:\奥哲迁移\自动化\cloudpivot-export\batch1-result\frontend-source'
files=glob.glob(root+'\\*.js')+glob.glob(root+'\\hits\\*.js')
kws=['propertyPermissions','participantType','SINGLE_PARTICIPANT','ruleConditionGroup','CIRCULATE','activityType','workflowCode']
for f in files:
    s=open(f,encoding='utf-8',errors='ignore').read()
    print('FILE',os.path.basename(f),len(s))
    for kw in kws:
        idxs=[m.start() for m in re.finditer(kw,s)]
        print('  ',kw,len(idxs), idxs[:5])