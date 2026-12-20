import json, sys, collections, zipfile, io
sys.stdout.reconfigure(encoding='utf-8')
base='cloudpivot-export/research/source/all_001-8473a9be800d45e9bb7a9fc868599b56/'
fm=json.load(open(base+'meta/form/all_001.form.json',encoding='utf-8'))
for i,bs in enumerate(fm['bizSheets']):
    print('sheet',i,bs.get('code'),bs.get('name'),'published',bs.get('published'),'draftAttr len',len(bs.get('draftAttributesJson') or ''),'pubAttr len',len(bs.get('publishedAttributesJson') or ''))
    for field in ('draftAttributesJson','publishedAttributesJson'):
        s=bs.get(field)
        if not s: continue
        a=json.loads(s)
        print('  ',field,'parsed type',type(a).__name__,'len',len(a))
        types=collections.Counter(v.get('type') for v in a.values() if isinstance(v,dict))
        print('   types:',dict(types))
        k=list(a.keys())[0]; print('   first key',k,'=>',json.dumps(a[k],ensure_ascii=False)[:600])
        break
    break
# count all controls across both sheets
alltypes=collections.Counter(); keys=collections.Counter()
for bs in fm['bizSheets']:
    for field in ('draftAttributesJson','publishedAttributesJson'):
        s=bs.get(field)
        if s:
            a=json.loads(s)
            for k,v in a.items(): alltypes[v.get('type')]+=1; keys[k]+=1
print('all controls occurrences by type (both sheets & both attrs):', dict(alltypes))
# check all_001 dm property types
dm=json.load(open(base+'meta/dm/all_001.dm.json',encoding='utf-8'))
print('dm bizSchema count', len(dm['bizSchema']))
for s in dm['bizSchema']:
    print(' schema',s.get('code'),s.get('name'),'props',len(s.get('properties',[])))
    print('  subschemas:', [(ss.get('code'),len(ss.get('properties',[]))) for ss in (s.get('subSchema') or [])][:5] if isinstance(s.get('subSchema'),list) else type(s.get('subSchema')).__name__)