"""Extract express samples from old preview.json layoutDetail (JSON string). Read-only."""
import json, os, collections

RAW = r"D:/奥哲迁移/自动化/eteams-form-export/raw/forms"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_tmp")

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def count_keys(o, c):
    if isinstance(o, dict):
        for k, v in o.items():
            c[k] += 1
            count_keys(v, c)
    elif isinstance(o, list):
        for v in o:
            count_keys(v, c)

def find_express(o, path, out):
    """find dict nodes that have 'express' key"""
    if isinstance(o, dict):
        if "express" in o:
            out.append((path, o.get("express"), {k: o.get(k) for k in ("title", "fieldId", "componentKey", "component", "type", "widgetType", "name", "key") if k in o}))
        for k, v in o.items():
            find_express(v, path + "." + str(k), out)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            find_express(v, path + "[%d]" % i, out)

summary = {"oldForms": 0, "layoutDetailParsed": 0, "withNonEmptyExpress": 0, "nonEmptyExpressCount": 0, "withCondition": 0, "withRuleList": 0, "formLevelKeys": collections.Counter()}
samples = []
nonempty = []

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
        for k in ld.keys():
            summary["formLevelKeys"][k] += 1
        c = collections.Counter()
        count_keys(ld, c)
        if c.get("condition"):
            summary["withCondition"] += 1
        exp = []
        find_express(ld, "", exp)
        has = False
        for path, e, meta in exp:
            if isinstance(e, dict) and len(e) > 0:
                has = True
                summary["nonEmptyExpressCount"] += 1
                if len(nonempty) < 60:
                    nonempty.append({"formId": fid, "module": module, "path": path, "express": e, "meta": meta})
        if has:
            summary["withNonEmptyExpress"] += 1

out = {"summary": summary, "nonEmptyExpressSamples": nonempty}
with open(os.path.join(OUT, "scan_old_express.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(json.dumps({k: (v if not isinstance(v, collections.Counter) else dict(v)) for k, v in summary.items()}, ensure_ascii=False, indent=1))
print("non-empty samples:", len(nonempty))
for s in nonempty[:8]:
    print(s["formId"], s["path"], s["meta"], json.dumps(s["express"], ensure_ascii=False)[:600])
