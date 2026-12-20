import json, io
d = json.load(open("record2_load.json", encoding="utf-8"))
j = json.loads(d["text"])
bo = j["data"]["bizObject"]
dd = bo["data"]
out = {"recordId": bo["id"], "createdTime": bo.get("createdTime"), "sequenceStatus": bo.get("sequenceStatus"), "fields": {k: dd.get(k) for k in sorted(dd.keys()) if k.startswith("lab_cov") and not k.endswith("_key")}}
io.open("record2_values_utf8.txt","w",encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=2))
print("OK")
