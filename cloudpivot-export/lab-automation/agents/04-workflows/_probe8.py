import os, sys, re, glob
sys.stdout.reconfigure(encoding='utf-8')
root=r'D:\奥哲迁移\自动化\cloudpivot-export\batch1-result\frontend-source'
def ctx(f, kw, before=800, after=2500, maxn=3):
    s=open(f,encoding='utf-8',errors='ignore').read()
    for m in list(re.finditer(kw,s))[:maxn]:
        i=m.start(); print('='*20, os.path.basename(f), kw, i); print(s[max(0,i-before):i+after])
ctx(root+r'\main.af392519.js','participantType',1000,3000,1)
ctx(root+r'\hits\26569.226b218c.js','activityType',1500,3000,1)
ctx(root+r'\main.af392519.js','CIRCULATE',600,1500,1)