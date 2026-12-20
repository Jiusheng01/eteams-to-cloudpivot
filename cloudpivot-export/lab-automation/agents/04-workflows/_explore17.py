import os, sys, re, glob
sys.stdout.reconfigure(encoding='utf-8')
root=r'D:\奥哲迁移\自动化\cloudpivot-export\tools\probe'
files=glob.glob(root+'\\*.js')+glob.glob(root+'\\hits\\*.js')
kws=['propertyPermissions','participantType','activityType','ruleConditionGroup','permittedAction','rejectToStart','timeoutStrategy','utilizeElse','SINGLE_PARTICIPANT','CIRCULATE','PARTICIPANT']
for f in files:
    s=open(f,encoding='utf-8',errors='ignore').read()
    hits={kw:len(re.findall(kw,s)) for kw in kws}
    tot=sum(hits.values())
    if tot: print(os.path.basename(f), len(s), {k:v for k,v in hits.items() if v})