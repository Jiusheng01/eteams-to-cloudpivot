import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
w=json.load(open(os.path.join(base,'workflows','749911202781421569.json'),encoding='utf-8'))
print('== basic.baseSet.response')
print(json.dumps(w['basic']['baseSet']['response'], ensure_ascii=False)[:6000])
print('== structure nodes[0]')
print(json.dumps(w['structure']['nodes'][0], ensure_ascii=False)[:2000])
print('== structure links[0]')
print(json.dumps(w['structure']['links'][0], ensure_ascii=False)[:2000])
print('== node[1] keys & shape')
n=w['nodes'][1]
for k,v in n.items():
    s=json.dumps(v,ensure_ascii=False)
    print('--',k, type(v).__name__, len(s)); print(s[:2500])