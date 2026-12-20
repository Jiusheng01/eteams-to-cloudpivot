import json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
p=r'D:\奥哲迁移\自动化\cloudpivot-export\collected\raw\phase3\zip_extracted\wef_3155597513032468371-c0ef188203574fe6ae928da6b22695c6\meta\workflow\wef_3155597513032468371.workflow.json'
z=json.load(open(p,encoding='utf-8'))
print('top keys', list(z.keys()))
for k,v in z.items(): print(' ', k, type(v).__name__, (len(v) if hasattr(v,'__len__') else v))
ptm=z.get('processTemplateMetadas') or z.get('processTemplateMetadata')
print('ptm', type(ptm), len(ptm) if ptm else 0)
if ptm:
    m=ptm[0]
    print('meta0 keys', list(m.keys()))
    for k,v in m.items():
        s=json.dumps(v,ensure_ascii=False)
        print('  ',k,type(v).__name__,len(s), s[:1200])