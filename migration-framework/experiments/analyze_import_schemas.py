import json,zipfile,collections
z=zipfile.ZipFile("migration-framework/artifacts/runs/RUN-20261219-APP-PUBLISH/after-app-publish.zip")
vals=collections.Counter(); fields=collections.Counter()
def walk(o):
 if isinstance(o,dict):
  for k,v in o.items():
   if 'schema' in k.lower() and isinstance(v,str) and v: vals[v]+=1; fields[k]+=1
   walk(v)
 elif isinstance(o,list):
  for x in o: walk(x)
for n in z.namelist():
 if n.endswith('.json'):
  try: walk(json.loads(z.read(n)))
  except: pass
print('distinct schema-like values',len(vals)); print(vals.most_common(100)); print(fields)
