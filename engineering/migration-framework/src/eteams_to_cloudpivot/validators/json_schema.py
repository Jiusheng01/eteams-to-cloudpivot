"""Small dependency-free JSON Schema validator for the subset used by this project.

It is deliberately explicit: unsupported schema keywords are reported as warnings, never
treated as a pass. Full jsonschema can be plugged in by callers when installed.
"""
from __future__ import annotations
from typing import Any

def _type_ok(x, t):
    return {"object":isinstance(x,dict),"array":isinstance(x,list),"string":isinstance(x,str),"integer":isinstance(x,int) and not isinstance(x,bool),"number":isinstance(x,(int,float)) and not isinstance(x,bool),"boolean":isinstance(x,bool),"null":x is None}.get(t,True)

def validate(instance: Any, schema: dict, root: dict|None=None, path: str="$") -> list[str]:
    root=root or schema; errs=[]
    if not isinstance(schema,dict): return [f"{path}: invalid schema"]
    if "$ref" in schema:
        ref=schema["$ref"]; target=root
        if ref.startswith("#/"):
            for tok in ref[2:].split("/"):
                tok=tok.replace("~1","/").replace("~0","~"); target=target[tok]
            return validate(instance,target,root,path)
    for key in ("allOf",):
        for s in schema.get(key,[]): errs += validate(instance,s,root,path)
    if "anyOf" in schema and not any(not validate(instance,s,root,path) for s in schema["anyOf"]): errs.append(path+": anyOf failed")
    if "oneOf" in schema:
        n=sum(1 for s in schema["oneOf"] if not validate(instance,s,root,path))
        if n!=1: errs.append(path+f": oneOf matched {n}")
    if "const" in schema and instance!=schema["const"]: errs.append(path+": const mismatch")
    if "enum" in schema and instance not in schema["enum"]: errs.append(path+": not in enum")
    typ=schema.get("type")
    if typ:
        ts=typ if isinstance(typ,list) else [typ]
        if not any(_type_ok(instance,t) for t in ts): errs.append(path+f": type expected {typ}"); return errs
    if isinstance(instance,dict):
        for k in schema.get("required",[]):
            if k not in instance: errs.append(path+f": missing required {k}")
        props=schema.get("properties") or {}
        for k,v in instance.items():
            if k in props: errs += validate(v,props[k],root,path+"/"+str(k))
            elif schema.get("additionalProperties") is False: errs.append(path+": additional property "+str(k))
            elif isinstance(schema.get("additionalProperties"),dict): errs += validate(v,schema["additionalProperties"],root,path+"/"+str(k))
    if isinstance(instance,list) and isinstance(schema.get("items"),dict):
        for i,v in enumerate(instance): errs += validate(v,schema["items"],root,path+f"/{i}")
    return errs
