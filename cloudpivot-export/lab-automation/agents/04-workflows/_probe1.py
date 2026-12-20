import json, os, sys
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
wl = json.load(open(os.path.join(base,'workflow-list.json'), encoding='utf-8'))
print('TYPE', type(wl))
if isinstance(wl, dict):
    print('KEYS', list(wl.keys())[:30])
    for k,v in wl.items():
        print(' ', k, type(v).__name__, (len(v) if hasattr(v,'__len__') else v))
    for k in wl:
        if isinstance(wl[k], list) and wl[k]:
            print('SAMPLE', k, json.dumps(wl[k][0], ensure_ascii=False)[:2000])
elif isinstance(wl, list):
    print('LEN', len(wl)); print(json.dumps(wl[0], ensure_ascii=False)[:3000])