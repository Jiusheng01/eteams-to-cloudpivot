import json, io
v = json.load(open("verification.json", encoding="utf-8"))
print(type(v), list(v.keys())[:20] if isinstance(v, dict) else len(v))
s = json.dumps(v, ensure_ascii=False)
print("len", len(s))
# print checks summary
if isinstance(v, dict):
    for k in v:
        if k != "checks":
            print(k, ":", json.dumps(v[k], ensure_ascii=False)[:300])
    ch = v.get("checks") or []
    print("checks", len(ch), "passed", sum(1 for c in ch if c.get("passed") or c.get("ok")))
    for c in ch[:40]:
        print(" ", json.dumps(c, ensure_ascii=False)[:200])
