import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
for rel in ['research/api-catalog.json','research/phase2/api-catalog.json','research/phase3/completeness-report.md']:
    p=os.path.join(r'D:\奥哲迁移\自动化\cloudpivot-export', rel)
    print('='*30, rel, os.path.getsize(p))
    if p.endswith('.json'):
        d=json.load(open(p,encoding='utf-8'))
        print(type(d), list(d.keys())[:30] if isinstance(d,dict) else len(d))
        s=json.dumps(d,ensure_ascii=False)
        import re
        for m in re.finditer('workflow', s, re.I):
            i=m.start(); print(s[max(0,i-300):i+400].replace('\\n',' ')[:700]); print('---')
            if m.start()>200000: break
    else:
        txt=open(p,encoding='utf-8').read()
        print(txt[:7000])