import json
d = json.load(open("record_load.json", encoding="utf-8"))
txt = d["text"]
j = json.loads(txt)
data = j.get("data", {})
print("top keys:", list(data.keys())[:40])
for k in ("bizObject", "bizData", "bizDataMap", "data", "bizSchema"):
    if k in data:
        print("FOUND", k, type(data[k]).__name__)
