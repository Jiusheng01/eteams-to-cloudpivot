import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
base = r'C:\Users\imac\Desktop\泛微\eteams-workflow-export'
def shape(o, d=0, maxd=4, key=''):
    pad='  '*d
    if isinstance(o, dict):
        print(f'{pad}{key} dict[{len(o)}] keys={list(o.keys())[:40]}')
        if d < maxd:
            for k,v in list(o.items())[:40]:
                shape(v, d+1, maxd, k)
    elif isinstance(o, list):
        print(f'{pad}{key} list[{len(o)}]')
        if o and d < maxd:
            shape(o[0], d+1, maxd, '[0]')
    else:
        s = str(o).replace('\n',' ')[:120]
        print(f'{pad}{key} {type(o).__name__}: {s}')
for wid in ['1324185404399026279','749911202781421569']:
    p=os.path.join(base,'workflows',wid+'.json')
    w=json.load(open(p,encoding='utf-8'))
    print('='*20, wid, os.path.getsize(p))
    print('TOP KEYS', list(w.keys()))
    shape(w, 0, 2)