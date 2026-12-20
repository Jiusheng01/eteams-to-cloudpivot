import json, os, sys, re, collections
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
w=json.load(open(os.path.join(base,'workflows','749911202781421569.json'),encoding='utf-8'))
paths=collections.Counter()
def walk(o, path='', d=0):
    if d>9: return
    if isinstance(o, dict):
        for k,v in o.items():
            p=path+'/'+k
            paths[p]+=1
            walk(v,p,d+1)
    elif isinstance(o, list):
        for i,v in enumerate(o[:3]):
            walk(v,path+'[]',d+1)
walk(w)
print('total paths',len(paths))
pat=re.compile('event|notify|sign|circulate|reject|forward|withdraw|retrieve|addAction|action|button|menu|password|opinion|comment|attach|timeout|overTime|remind|urge',re.I)
for p,c in sorted(paths.items()):
    if pat.search(p): print(c,p)