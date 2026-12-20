"""Live, read-only CloudPivot application snapshot and resource ownership index."""
from __future__ import annotations
import datetime as _dt, json, re
from pathlib import Path
from typing import Any
from ..adapters.base import TransportResponse

ALLOWED_LAB_APP = "cplab_exp_01"

def utcnow() -> str: return _dt.datetime.now(_dt.timezone.utc).isoformat().replace("+00:00", "Z")

def _body(resp: TransportResponse) -> Any:
    if not resp.ok(): raise RuntimeError(f"GET failed status={resp.status} err={getattr(resp, 'error', None) or (resp.body or {}).get('errmsg') if isinstance(resp.body, dict) else None}")
    return resp.body.get("data") if isinstance(resp.body, dict) else None

def _walk_models(nodes: Any) -> list[dict]:
    out=[]
    if isinstance(nodes, list):
        for n in nodes: out += _walk_models(n)
    elif isinstance(nodes, dict):
        if nodes.get("type") == "BizModel" and nodes.get("code"): out.append(nodes)
        if nodes.get("children"): out += _walk_models(nodes["children"])
    return out

def _flatten_props(props: list | None) -> list[dict]:
    out=[]
    for p in props or []:
        out.append(p)
        sub=p.get("subSchema")
        if sub:
            subprops = sub.get("properties") if isinstance(sub, dict) else None
            if isinstance(subprops, list): out.extend(_flatten_props(subprops))
    return out

class LiveSnapshot:
    def __init__(self, app_code: str, captured_at: str, snapshot: dict, calls: list[dict]):
        self.app_code=app_code; self.captured_at=captured_at; self.snapshot=snapshot; self.calls=calls
    def resource_keys(self) -> list[str]:
        out=set()
        out.add("app:"+self.app_code)
        for m in self.snapshot.get("models", {}):
            out.add("model:"+m)
        for code, arr in self.snapshot.get("properties", {}).items():
            for p in _flatten_props(arr):
                if p.get("code"): out.add("field:"+code+"."+p["code"])
        for code in self.snapshot.get("sheets", {}): out.add("form:"+code)
        for wf in self.snapshot.get("workflows", {}).get("all", []):
            c=wf.get("workflowCode") or wf.get("code")
            if c: out.add("workflow:"+c)
        return sorted(out)
    def state(self) -> dict:
        models=sorted(self.snapshot.get("models", {}))
        return {"schemaVersion":"1.0.0","capturedAt":self.captured_at,"appCode":self.app_code,"resourceKeys":self.resource_keys(),"models":models,"forms":sorted(self.snapshot.get("sheets", {})),"workflows":[x.get("workflowCode") for x in self.snapshot.get("workflows",{}).get("all",[]) if x.get("workflowCode")]}

def capture_snapshot(transport, app_code: str = ALLOWED_LAB_APP, *, include_workflows: bool = True) -> LiveSnapshot:
    if not re.fullmatch(r"[A-Za-z0-9_]+", app_code): raise ValueError("invalid appCode")
    calls=[]; snaps={}
    def get(name, api):
        r=transport.request_json("GET", api, None)
        calls.append({"name":name,"api":api,"status":r.status,"errcode":(r.body or {}).get("errcode") if isinstance(r.body,dict) else None})
        return _body(r)
    snaps["app"]=get("app", f"/api/api/app/apppackage/get?appCode={app_code}")
    tree=get("trees", f"/api/api/app/apppackage/trees?appCode={app_code}&expandAll=true")
    snaps["tree"]=tree; snaps["models"]={}; snaps["properties"]={}; snaps["sheets"]={}; snaps["workflows"]={"all":[]}; snaps["model_meta"]={}
    for node in _walk_models(tree):
        code=node["code"]; snaps["models"][code]=node
        meta = get("model:"+code, f"/api/api/app/bizmodels/get_all?schemaCode={code}")
        snaps["model_meta"][code]=meta
        props = get("properties:"+code, f"/api/api/app/bizproperty/list?schemaCode={code}&formCode={code}&sortType=")
        snaps["properties"][code]=props or []
        sheets = get("sheets:"+code, f"/api/api/app/bizsheet/list?schemaCode={code}")
        snaps["sheets"][code]=sheets or []
        if include_workflows:
            wl = get("workflows:"+code, f"/api/api/workflow/list?schemaCode={code}")
            items = wl.get("data") if isinstance(wl,dict) else wl
            if isinstance(items,list): snaps["workflows"]["all"].extend([dict(x, schemaCode=x.get("schemaCode") or code) for x in items if isinstance(x,dict)])
            elif isinstance(wl,list): snaps["workflows"]["all"].extend(wl)
    return LiveSnapshot(app_code, utcnow(), snaps, calls)

def save_snapshot(ls: LiveSnapshot, path: str | Path) -> None:
    p=Path(path); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"capturedAt":ls.captured_at,"appCode":ls.app_code,"snapshot":ls.snapshot,"calls":ls.calls},ensure_ascii=False,indent=2), encoding="utf-8")
    Path(str(p)+".state.json").write_text(json.dumps(ls.state(),ensure_ascii=False,indent=2), encoding="utf-8")

def load_snapshot(path: str | Path) -> LiveSnapshot:
    j=json.loads(Path(path).read_text(encoding="utf-8"))
    return LiveSnapshot(j["appCode"], j["capturedAt"], j["snapshot"], j.get("calls",[]))
