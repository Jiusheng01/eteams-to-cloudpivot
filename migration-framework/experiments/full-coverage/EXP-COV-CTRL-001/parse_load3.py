import json, io, sys
d = json.load(open("record_load.json", encoding="utf-8"))
j = json.loads(d["text"])
data = j["data"]; bo = data["bizObject"]; dd = bo["data"]
out = {"recordId": bo["id"], "schemaCode": bo.get("schemaCode"), "createdTime": bo.get("createdTime"), "modifiedTime": bo.get("modifiedTime"), "sequenceStatus": bo.get("sequenceStatus"), "hasPermission": bo.get("hasPermission"), "enableEdit": bo.get("enableEdit"), "fields": {k: dd.get(k) for k in sorted(dd.keys()) if k.startswith("lab_cov") and not k.endswith("_key")}}
io.open("record_values_utf8.txt","w",encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=2))
print("WROTE record_values_utf8.txt")
