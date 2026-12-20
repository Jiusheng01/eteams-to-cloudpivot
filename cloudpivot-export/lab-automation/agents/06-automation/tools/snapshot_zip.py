"""Pre-write snapshots, post-write readback helpers and native ZIP diff (local/transport injected)."""
from __future__ import annotations
import hashlib, json, os
from pathlib import Path
from . import jsonnorm, zip_reader, zip_validator

def take_snapshots(transport, snapshot_specs: list) -> dict:
    """snapshot_specs: [{id, api, method?:GET}] -> capture JSON responses before writes."""
    snaps={}
    for s in snapshot_specs:
        r=transport.request_json("GET", s["api"], None)
        if r.get("status") != 200: raise RuntimeError("snapshot failed: "+s["id"]+" status="+str(r.get("status")))
        snaps[s["id"]]={"api":s["api"],"response":r.get("body")}
    return snaps

def export_zip(transport, spec: dict, out_path) -> dict:
    """Call the explicitly authorized export API and save native ZIP bytes."""
    if not str(spec.get("api","")).endswith("/apppackage/export") or str(spec.get("method","")).upper() != "POST":
        raise ValueError("only explicit apppackage/export POST spec accepted")
    r=transport.request_bytes("POST", spec["api"], spec.get("requestBody",{}))
    if r.get("status") != 200: raise RuntimeError("zip export HTTP failure: "+str(r.get("status")))
    raw=r.get("body",b"")
    if isinstance(raw,str): raw=raw.encode("utf-8")
    p=Path(out_path); p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(raw)
    v=zip_validator.validate_native_zip(str(p))
    return {"path":str(p),"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"valid":v.get("passed"),"validationChecks":len(v.get("checks",[]))}

def compare_zips(before_path, after_path, max_changes=200) -> dict:
    """Compare JSON docs in two native application ZIPs; uses normalized doc names."""
    a=zip_reader.read_zip_documents(str(before_path)); b=zip_reader.read_zip_documents(str(after_path))
    da={k.replace("\\","/"):v for k,v in a["documents"].items()}; db={k.replace("\\","/"):v for k,v in b["documents"].items()}
    changes=[]; docs=[]
    for k in sorted(set(da)|set(db)):
        if k not in da: changes.append({"doc":k,"kind":"doc_added"}); continue
        if k not in db: changes.append({"doc":k,"kind":"doc_removed"}); continue
        ch=jsonnorm.diff_json(da[k],db[k])
        if ch:
            docs.append({"doc":k,"changes":len(ch)}); changes.extend({"doc":k,"pointer":x.get("pointer"),"change":x.get("change")} for x in ch[:max_changes])
    return {"equal":not changes,"documentsCompared":len(set(da)|set(db)),"changedDocuments":docs,"changeCount":sum(d["changes"] for d in docs),"changes":changes[:max_changes],"beforeSha256":a["summary"]["sha256"],"afterSha256":b["summary"]["sha256"],"afterZipValid":b["summary"].get("zipValid")}
