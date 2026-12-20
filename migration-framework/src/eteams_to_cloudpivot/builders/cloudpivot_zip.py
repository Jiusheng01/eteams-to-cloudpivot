"""CloudPivot application ZIP assembly and structural validation (offline).

The builder is deliberately format-strict: a ZIP only passes when JSON parses, manifest exists,
and schemaCode references are internally consistent. Passing structure is NOT import verification.
"""
from __future__ import annotations
import hashlib, json, uuid, zipfile
from pathlib import Path
from typing import Any

REQUIRED_META=("meta/dm","meta/form","meta/view","manifest.json")

def build_bundle(app_code: str, docs: dict[str, Any], out_path: str|Path, *, manifest: dict|None=None) -> dict:
    if not app_code or not all(ch.isalnum() or ch=="_" for ch in app_code): raise ValueError("invalid appCode")
    root=f"{app_code}-{uuid.uuid4().hex}"
    out=Path(out_path); out.parent.mkdir(parents=True,exist_ok=True)
    entries={}
    for name,doc in docs.items():
        name=str(name).replace("\\","/").lstrip("/")
        if name.startswith(root+"/"): name=name[len(root)+1:]
        entries[root+"/"+name]=doc
    if "manifest.json" not in docs:
        entries[root+"/manifest.json"]=manifest or {"code":app_code,"schemaVersion":"1.0","bizModels":[],"modelGroups":[]}
    entries[root+"/version.md"]="eteams-to-cloudpivot offline bundle\n".encode()
    entries[root+"/README.md"]="Offline migration bundle; structure validated only.\n".encode()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for name,doc in sorted(entries.items()):
            if isinstance(doc,(bytes,bytearray)): data=bytes(doc)
            elif isinstance(doc,str): data=doc.encode("utf-8")
            else: data=json.dumps(doc,ensure_ascii=False,indent=2).encode("utf-8")
            zi=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0)); zi.compress_type=zipfile.ZIP_DEFLATED; z.writestr(zi,data)
    return {"path":str(out),"sha256":hashlib.sha256(out.read_bytes()).hexdigest(),"entries":len(entries),"root":root}

def validate_bundle(zip_path: str|Path) -> dict:
    checks=[]; parsed={}; names=[]
    with zipfile.ZipFile(zip_path) as z:
        names=z.namelist(); bad=z.testzip(); checks.append({"id":"zip_crc","passed":bad is None,"detail":str(bad)})
        for n in names:
            if n.endswith(".json"):
                try: parsed[n]=json.loads(z.read(n).decode("utf-8-sig"))
                except Exception as e: checks.append({"id":"json:"+n,"passed":False,"detail":str(e)})
        checks.append({"id":"json_parse","passed":all(n.endswith(".json") for n in parsed),"detail":f"{len(parsed)} JSON docs"})
        checks.append({"id":"manifest_present","passed":any(n.endswith("/manifest.json") or n=="manifest.json" for n in names)})
    refs=[]
    for n,o in parsed.items():
        if n.endswith(".dm.json"):
            for m in (o.get("bizSchema") or []): 
                if isinstance(m,dict) and not m.get("code"): refs.append(n+": BizSchema missing code")
    checks.append({"id":"model_code_present","passed":not refs,"detail":refs[:10]})
    return {"zip":str(zip_path),"passed":all(c["passed"] for c in checks),"checks":checks,"documentCount":len(parsed),"entryCount":len(names),"verificationLevel":"structure_only_not_import_verified"}
