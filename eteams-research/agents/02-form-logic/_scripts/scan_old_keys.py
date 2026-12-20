"""Scan old preview.json layoutDetail (JSON string) for express/condition/validation keys."""
import json, os, collections, re

RAW = r"D:/奥哲迁移/自动化/eteams-form-export/raw/forms"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_tmp")

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

keys = collections.Counter()
express_hits = []

def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            keys[k] += 1
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)

summary = {"oldForms": 0, "layoutDetailParsed": 0, "withExpress": 0, "expressCount": 0, "withCondition": 0, "withJsCode": 0}
js_samples = []
for module in ("workflow", "biaoge"):
    d = os.path.join(RAW, module)
    for fid in sorted(os.listdir(d)):
        p = os.path.join(d, fid, "preview.json")
        if not os.path.exists(p):
            continue
        summary["oldForms"] += 1
        j = load(p)
        ld = (j.get("formLayout") or {}).get("layoutDetail")
        if isinstance(ld, str) and ld.strip():
            try:
                ld = json.loads(ld)
                summary["layoutDetailParsed"] += 1
            except Exception as e:
                print("parse fail", fid, e)
                continue
        if not isinstance(ld, dict):
            continue
        has = False
        for path, k, v in walk(ld):
            pass
        kk = collections.Counter()
        for path, k, v in walk(ld):
            kk[k] += 1
        keys.update(kk)
        if kk.get("express"):
            summary["withExpress"] += 1
        if kk.get("condition") or kk.get("conditionOperate"):
            summary["withCondition"] += 1
        if ld.get("jsCode"):
            summary["withJsCode"] += 1
            js_samples.append({"formId": fid, "module": module, "jsLen": len(str(ld.get("jsCode"))), "head": str(ld.get("jsCode"))[:300]})

out = {"summary": summary, "keyCounter": dict(keys.most_common(120)), "jsSamples": js_samples}
with open(os.path.join(OUT, "scan_old_keys.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False))
for k, v in keys.most_common(70):
    print(v, k)
print("js samples", json.dumps(js_samples, ensure_ascii=False)[:1500])
