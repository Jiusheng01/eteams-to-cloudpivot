import json
d = json.load(open("record_load.json", encoding="utf-8"))
j = json.loads(d["text"])
data = j["data"]
bo = data["bizObject"]
print("bizObject keys:", list(bo.keys()))
print("id:", bo.get("id"))
dd = bo.get("data") or {}
print("data keys count:", len(dd))
for k in sorted(dd.keys()):
    if k.startswith("lab_cov"):
        v = dd[k]
        s = json.dumps(v, ensure_ascii=False)
        if len(s) > 200: s = s[:200] + "..."
        print(f"  {k} = {s}")
