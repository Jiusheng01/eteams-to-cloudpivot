import json
d = json.load(open("record_load.json", encoding="utf-8"))
j = json.loads(d["text"])
data = j["data"]
bs = data["bizSchema"]
props = bs.get("properties") or []
want = ["lab_cov_c028","lab_cov_c050","lab_cov_c051","lab_cov_c060","lab_cov_c061","lab_cov_c062"]
for p in props:
    if p.get("code") in want:
        opts = p.get("options") or ""
        print(p["code"], "ptype=",p.get("propertyType"), "name=",p.get("name"), "published=",p.get("published"))
        print("   optsHead:", opts[:300])
# formPermission fields
fp = data.get("formPermission") or {}
print("formPermission keys:", list(fp.keys())[:40])
# properties at top level (data['properties']) is the form layout
tp = data.get("properties") or []
print("top properties count:", len(tp))
for t in tp[:40]:
    print("  layout:", (t.get("code") or t.get("name") or str(t))[:60])
