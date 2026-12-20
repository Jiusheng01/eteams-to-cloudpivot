import os, sys, re
sys.stdout.reconfigure(encoding='utf-8')
f=r'D:\奥哲迁移\自动化\cloudpivot-export\tools\probe\72111.js'
s=open(f,encoding='utf-8',errors='ignore').read()
for kw in ['等于','不等于','包含','属于','为空','大于','小于','ruleConditionGroup','conditionGroups','rightValue','leftValue','conditionType']:
    idx=[m.start() for m in re.finditer(re.escape(kw),s)]
    print(kw,len(idx),idx[:12])
print('==== around 830200')
print(s[829000:834000])