import os, sys, re
sys.stdout.reconfigure(encoding='utf-8')
f=r'D:\奥哲迁移\自动化\cloudpivot-export\tools\probe\72111.js'
s=open(f,encoding='utf-8',errors='ignore').read()
def ctx(kw, before=500, after=1800, maxn=4):
    ms=list(re.finditer(kw,s)); print('\n'+'#'*25,kw,len(ms))
    for m in ms[:maxn]:
        i=m.start(); print('-'*20,i); print(s[max(0,i-before):i+after])
for kw in ['SINGLE_PARTICIPANT','ruleConditionGroup','utilizeElse','permittedAction']:
    ctx(kw, 400, 1600, 3)