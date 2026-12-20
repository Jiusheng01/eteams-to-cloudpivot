import os, sys, re
sys.stdout.reconfigure(encoding='utf-8')
f=r'D:\奥哲迁移\自动化\cloudpivot-export\tools\probe\72111.js'
s=open(f,encoding='utf-8',errors='ignore').read()
idx=[m.start() for m in re.finditer('compareType',s)]
print('compareType',len(idx),idx[:30])
print(s[796000:801000])