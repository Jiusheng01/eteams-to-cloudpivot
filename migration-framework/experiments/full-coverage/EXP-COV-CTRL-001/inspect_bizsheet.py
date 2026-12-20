import json
d = json.load(open("record_load.json", encoding="utf-8"))
j = json.loads(d["text"])
data = j["data"]
bs = data.get("bizSheet") or {}
print("bizSheet keys:", list(bs.keys()) if isinstance(bs,dict) else type(bs))
for k in ("draftViewJson","draftAttributesJson","viewJson","attributesJson","sheets","schemaCode","formControls","fields"):
    if k in bs:
        v = bs[k]
        s = json.dumps(v, ensure_ascii=False)
        print(k, "len=", len(s))
        print(s[:800])
# check 'properties' elsewhere
for k in data:
    if isinstance(data[k], list) and k!="properties":
        pass
# Find any key containing 'control' or the field layout
import re
def walk(o, path=""):
    if isinstance(o, dict):
        for k,v in o.items():
            if isinstance(v,(dict,list)) and len(json.dumps(v,ensure_ascii=False))<4000 and ('control' in k.lower() or 'field' in k.lower() or k in ('layout','view','attributes')):
                s=json.dumps(v,ensure_ascii=False)
                print("PATH", path+"/"+k, "len=", len(s))
walk(data,"data")
