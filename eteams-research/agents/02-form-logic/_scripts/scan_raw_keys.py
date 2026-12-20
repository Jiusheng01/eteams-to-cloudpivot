"""Scan raw layout.json (new designer) and preview.json (old designer) for formula/express/condition keys.
Read-only over eteams-form-export. Output: _tmp/scan_keys.json
"""
import json, os, sys, collections, re

RAW = r"D:/奥哲迁移/自动化/eteams-form-export/raw/forms"
NORM = r"D:/奥哲迁移/自动化/eteams-form-export/normalized/forms"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_tmp")

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

key_counter = collections.Counter()
express_samples = []
ffexpress_hits = []

def walk_keys(o, path, keys):
    if isinstance(o, dict):
        for k, v in o.items():
            keys[k] += 1
            yield from walk_keys(v, path + "/" + k, keys)
            yield (path + "/" + k, k, v)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from walk_keys(v, path + "[%d]" % i, keys)

INTEREST = re.compile(r"(express|formula|ExcelFormula|condition|display|valid|check|regular|maxLen|typeLen|linkage|rule|event|script|button)", re.I)

summary = {"new": {"forms": 0, "withFFExpress": 0}, "old": {"forms": 0, "withExpress": 0}}

for module in ("workflow", "biaoge"):
    d = os.path.join(RAW, module)
    for fid in sorted(os.listdir(d)):
        fd = os.path.join(d, fid)
        if not os.path.isdir(fd):
            continue
        layout = os.path.join(fd, "layout.json")
        preview = os.path.join(fd, "preview.json")
        if os.path.exists(layout):
            summary["new"]["forms"] += 1
            j = load(layout)
            data = j.get("data") or {}
            pls = ((data.get("formLayout") or {}).get("pageLayouts")) or []
            found = False
            for pi, pl in enumerate(pls):
                for ci, comp in enumerate(pl.get("comps") or []):
                    cfg = comp.get("config") or {}
                    for k, v in cfg.items():
                        if INTEREST.search(k):
                            key_counter["new.config." + k] += 1
                    fe = cfg.get("ffExpress")
                    if fe:
                        found = True
                        ffdict = fe if isinstance(fe, dict) else {"raw": fe}
                        ffdict = dict(ffdict)
                        ffdict.update({"formId": fid, "module": module, "compType": comp.get("type"), "compId": comp.get("id"), "title": cfg.get("title"), "fieldId": cfg.get("fieldId"), "dataKey": cfg.get("dataKey")})
                        ffexpress_hits.append(ffdict)
                    if cfg.get("ffExpress") is None and ("Express" in str(comp.get("type")) or "Formula" in str(comp.get("type"))):
                        ffexpress_hits.append({"formId": fid, "module": module, "compType": comp.get("type"), "compId": comp.get("id"), "title": cfg.get("title"), "fieldId": cfg.get("fieldId"), "note": "no ffExpress key", "cfgKeys": sorted(cfg.keys())})
            if found:
                summary["new"]["withFFExpress"] += 1
        elif os.path.exists(preview):
            summary["old"]["forms"] += 1
            j = load(preview)
            # count express
            cnt = 0
            for path, k, v in walk_keys(j, "", key_counter_old := collections.Counter()):
                pass
            keys_old = collections.Counter()
            for path, k, v in walk_keys(j, "", keys_old):
                if INTEREST.search(k):
                    key_counter["old." + k] += 1
                if k == "express" and isinstance(v, dict) and v:
                    cnt += 1
            if cnt:
                summary["old"]["withExpress"] += 1

out = {"summary": summary, "keyCounter": dict(key_counter.most_common()), "ffExpressHits": ffexpress_hits}
with open(os.path.join(OUT, "scan_keys.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(json.dumps(summary, ensure_ascii=False))
print("ffExpress hits:", len(ffexpress_hits))
for h in ffexpress_hits[:10]:
    print(h)
print("---- top keys")
for k, v in key_counter.most_common(80):
    print(v, k)
