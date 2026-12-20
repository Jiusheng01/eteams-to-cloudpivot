"""Durable, idempotent execution of a hash-bound migration experiment plan.

Production migration commands default to dry-run. This executor is only instantiated for an
explicitly authorised lab plan. It rechecks application ownership, plan hash, conflicts and
readback after every write; the persisted ledger makes resume idempotent.

Security wiring (P0): every POST is evaluated by the SecurityGate on the FINAL body (after
hydration) immediately before the transport call.  The gate is constructed by default
(SecurityGate.from_policy_file) with a hash-chained AuditLogger in the run directory; a caller
may inject a gate instead.  An explicitly missing (``security_gate=None``) or unconstructible
gate, an operation kind without a reviewed descriptor mapping, or any gate exception denies the
write fail-closed and appends a redacted audit decision.  There is no bypass switch.
"""
from __future__ import annotations
import copy, datetime as dt, json, os, re, time, uuid
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import parse_qs, urlsplit
from ..core.jsonutil import canonical_json, diff_json, plan_sha, pointer_get, sha256_json
from ..security import AuditLogger, GateDecision, SecurityGate
from ..security.common import LAB_APP_CODE, LAB_NAMESPACE

LAB_APP="cplab_exp_01"
LAB_NS=LAB_NAMESPACE
ALLOWED_WRITE_APIS={
    "/api/api/app/bizmodels/create", "/api/api/app/bizproperty/create", "/api/api/app/bizsheet/update",
    "/api/api/app/bizproperty/publish", "/api/api/app/apppackage/publish", "/api/api/app/query/update", "/api/api/workflow/create", "/api/api/workflow/update",
    "/api/api/system/permission/update_function", "/api/api/app/apppackage/create",
    "/api/api/app/apppackage/check", "/api/api/app/apppackage/import",
}
FORBIDDEN=("publish","delete","remove","reset_all","clear_all")

# Stable codes for executor-level (pre-descriptor) denials.  The gate's own denial codes are
# passed through untouched in GateDecision.codes.
GATE_UNAVAILABLE="SECURITY_GATE_UNAVAILABLE"
GATE_EVALUATION_ERROR="SECURITY_GATE_EVALUATION_ERROR"
DESCRIPTOR_UNSUPPORTED="SECURITY_DESCRIPTOR_UNSUPPORTED"
DESCRIPTOR_INVALID="SECURITY_DESCRIPTOR_INVALID"
PREFLIGHT_REJECTED="SECURITY_PREFLIGHT_REJECTED"

# Legacy plan kind that names the same reviewed endpoint kind as the gate policy.
LEGACY_KIND_ALIASES={"write.bizmodel.publish":"write.property.publish"}

class PlanGateError(Exception): pass
class ExecutionStopped(Exception): pass

def utcnow(): return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00","Z")

def validate_plan_shape(plan: dict, app_code: str = LAB_APP) -> list[str]:
    errs=[]; ops=plan.get("operations")
    if not isinstance(ops,list) or not ops: return ["operations must be non-empty list"]
    ids=[o.get("id") for o in ops]
    if len(ids)!=len(set(ids)): errs.append("duplicate operation ids")
    idset=set(ids)
    for i,o in enumerate(ops):
        for k in ("id","api","method","dependsOn","readback","onFailure"):
            if k not in o: errs.append(f"operations[{i}] missing {k}")
        if "requestBody" not in o and not o.get("requestBodyHydration"): errs.append(f"operations[{i}] missing requestBody without hydration")
        if str(o.get("method","")).upper() not in ("GET","POST"): errs.append(f"{o.get('id')}: unsupported method")
        api=str(o.get("api",""))
        if not api.startswith("/api/"): errs.append(f"{o.get('id')}: invalid api")
        if str(o.get("method","")).upper()=="POST" and api.split("?")[0] not in ALLOWED_WRITE_APIS: errs.append(f"{o.get('id')}: unapproved write API")
        if any(w in api.lower() for w in FORBIDDEN) and api.split("?")[0] not in ALLOWED_WRITE_APIS: errs.append(f"{o.get('id')}: forbidden API keyword")
        for d in o.get("dependsOn",[]) or []:
            if d not in idset: errs.append(f"{o.get('id')}: missing dependency {d}")
        if o.get("onFailure") != "stop_and_preserve": errs.append(f"{o.get('id')}: onFailure must be stop_and_preserve")
        if not o.get("readback"): errs.append(f"{o.get('id')}: readback missing")
    # cycle by Kahn
    indeg={i:0 for i in ids}; out={i:[] for i in ids}
    for o in ops:
        for d in o.get("dependsOn",[]) or []:
            if d in ids: out[d].append(o["id"]); indeg[o["id"]]+=1
    q=sorted([i for i,d in indeg.items() if d==0]); seen=0
    while q:
        x=q.pop(0); seen+=1
        for y in out[x]:
            indeg[y]-=1
            if indeg[y]==0: q.append(y); q.sort()
    if seen!=len(ids): errs.append("dependency cycle")
    return errs

def topo_order(ops: list[dict]) -> list[dict]:
    by={o["id"]:o for o in ops}; indeg={i:0 for i in by}; out={i:[] for i in by}
    for o in ops:
        for d in o.get("dependsOn",[]) or []:
            out[d].append(o["id"]); indeg[o["id"]]+=1
    q=sorted([i for i,d in indeg.items() if d==0]); ans=[]
    while q:
        x=q.pop(0); ans.append(by[x])
        for y in out[x]:
            indeg[y]-=1
            if indeg[y]==0: q.append(y); q.sort()
    if len(ans)!=len(by): raise PlanGateError("dependency cycle or missing dependency")
    return ans

def _scan_payload(value: Any, path: str="", app_code: str = LAB_APP) -> list[str]:
    bad=[]
    if isinstance(value,dict):
        for k,v in value.items():
            low=str(k).lower()
            if low in ("appcode",) and v not in (None, "", app_code): bad.append(path+"/"+k+"="+repr(v))
            bad += _scan_payload(v,path+"/"+str(k),app_code)
    elif isinstance(value,list):
        for i,v in enumerate(value): bad += _scan_payload(v,path+"/"+str(i),app_code)
    elif isinstance(value,str):
        if any(w in value.lower() for w in ["http://","https://","webhook","sendmessage","send_message","notification","企业微信","短信","e-mail"]):
            bad.append(path+"="+value[:120])
    return bad

def preflight(plan: dict, state: dict, allowed_operation_ids: list[str]|None=None,
              app_code: str = LAB_APP, namespace: str = LAB_NS,
              resource_prefix: str = "lab_") -> list[str]:
    errs=validate_plan_shape(plan, app_code)
    if plan.get("appCode") != app_code: errs.append("appCode is not the authorised target")
    if plan.get("planSha256") and plan["planSha256"] != plan_sha(plan): errs.append("stored planSha256 != canonical hash")
    have=set(state.get("resourceKeys",[])); created=set(); ids={o["id"] for o in plan["operations"]}
    if allowed_operation_ids is not None and set(allowed_operation_ids)!=ids: errs.append("authorization operation set mismatch")
    planned_models={str(o.get("requestBody",{}).get("bizSchemaCode"))
                    for o in plan["operations"]
                    if o.get("kind")=="write.model.create" and isinstance(o.get("requestBody"),dict)
                    and o.get("requestBody",{}).get("bizSchemaCode")}
    owned_models=set(state.get("models",[])) | planned_models
    for o in plan["operations"]:
        cc=o.get("conflictCheck")
        if cc:
            key=cc.get("key"); expect=cc.get("expect")
            if expect=="absent" and key in have: errs.append(f"{o['id']}: conflict exists {key}")
            if expect=="absent" and key in created: errs.append(f"{o['id']}: duplicate planned creation {key}")
            if expect=="present" and key not in have: errs.append(f"{o['id']}: required resource missing {key}")
            if expect=="absent": created.add(key)
        if o.get("method")=="POST":
            b=o.get("requestBody") or {}
            hits=_scan_payload(b, app_code=app_code)
            for h in hits: errs.append(f"{o['id']}: payload guard: {h}")
            # schema must be a planned lab model or existing lab model.
            # Batch DTO APIs (permission update) carry a JSON array.
            bodies = b if isinstance(b, list) else [b]
            for bb in bodies:
                if not isinstance(bb, dict): continue
                if any(k in bb for k in ("appCode","applicationCode")) and bb.get("appCode") not in (app_code,None): errs.append(f"{o['id']}: foreign appCode in payload")
                sch=bb.get("schemaCode")
                if sch and not str(sch).startswith(resource_prefix) and sch not in owned_models:
                    errs.append(f"{o['id']}: schema is not owned by the authorised target: {sch}")
                biz=bb.get("bizSchemaCode")
                if biz and o.get("kind") in {"write.property.publish","write.workflow.create","write.workflow.update"} and biz not in owned_models:
                    errs.append(f"{o['id']}: model is not owned by the authorised target: {biz}")
                if isinstance(bb.get("subSchema"),dict):
                    for child in bb["subSchema"].get("properties") or []:
                        cs=child.get("schemaCode") if isinstance(child,dict) else None
                        if cs and not str(cs).startswith(resource_prefix):
                            errs.append(f"{o['id']}: subtable child schema is outside target prefix: {cs}")
    return errs

def hydrate(op: dict, get_body: dict) -> dict:
    hs=op.get("requestBodyHydration") or {}
    if not hs: return copy.deepcopy(op.get("requestBody"))
    data = pointer_get(get_body, hs.get("dataPointer","/data"))
    if not isinstance(data,dict): raise PlanGateError("hydration data is not object")
    if hs.get("mode")=="template_with_get_data":
        template=hs.get("template") or {}
        def subst(v):
            if isinstance(v,str):
                m=re.fullmatch(r"<get_draft\.data\.([A-Za-z0-9_]+)>",v)
                if m: return copy.deepcopy(data.get(m.group(1)))
            if isinstance(v,dict): return {k:subst(x) for k,x in v.items()}
            if isinstance(v,list): return [subst(x) for x in v]
            return v
        return subst(template)
    body=copy.deepcopy(data); body.update(copy.deepcopy(hs.get("overrides") or {})); return body

# ---------------------------------------------------------------------------
# SecurityGate request-descriptor mapping (P0 pre-write gate)
# ---------------------------------------------------------------------------

class SecurityDescriptorError(Exception):
    """No reviewed gate descriptor can be built for this operation (fail closed)."""
    def __init__(self, code: str, reason: str):
        super().__init__(reason)
        self.code=code; self.reason=reason

def _ledger_row(app_code: str, namespace: str, schema_code: str, resource_type: str,
                resource_id: str) -> dict:
    return {"appCode": app_code, "namespace": namespace, "schemaCode": schema_code,
            "resourceType": resource_type, "resourceId": resource_id}

def _append_unique(rows: list, row: dict) -> None:
    if row not in rows: rows.append(row)

def ledger_from_snapshot(snapshot: Mapping[str, Any], app_code: str = LAB_APP_CODE,
                         namespace: str = LAB_NAMESPACE) -> list[dict]:
    """Build five-field ownership rows from a recorded live snapshot (read-only evidence).

    Mirrors the historical replay builder: models, (sub-schema) properties, forms and
    workflows.  Only identifiers observed in the snapshot are recorded; a ``lab_`` name
    prefix is never used as ownership evidence.
    """
    if isinstance(snapshot, Mapping) and isinstance(snapshot.get("snapshot"), Mapping):
        snapshot = snapshot["snapshot"]
    rows: list[dict] = []
    for code in (snapshot.get("models") or {}):
        _append_unique(rows, _ledger_row(app_code, namespace, str(code), "model", str(code)))

    def walk_prop(schema_code: str, prop: Any) -> None:
        if not isinstance(prop, Mapping): return
        if prop.get("code"):
            _append_unique(rows, _ledger_row(app_code, namespace, schema_code, "property", str(prop["code"])))
        sub = prop.get("subSchema")
        if isinstance(sub, str):
            try: sub = json.loads(sub)
            except Exception: sub = None
        if isinstance(sub, Mapping):
            for child in sub.get("properties") or []:
                if not isinstance(child, Mapping): continue
                # Subtable child columns are stored under their own sub-schema code when the
                # snapshot carries one (lab_f_sheet in the baseline); otherwise the parent.
                child_schema = child.get("schemaCode")
                walk_prop(child_schema if isinstance(child_schema, str) and child_schema else schema_code, child)

    for schema_code, props in (snapshot.get("properties") or {}).items():
        for prop in props or []:
            walk_prop(str(schema_code), prop)
    for schema_code in (snapshot.get("sheets") or {}):
        _append_unique(rows, _ledger_row(app_code, namespace, str(schema_code), "form",
                                         "form:" + str(schema_code)))
    for wf in ((snapshot.get("workflows") or {}).get("all") or []):
        if not isinstance(wf, Mapping): continue
        code = wf.get("workflowCode") or wf.get("code")
        schema_code = wf.get("schemaCode") or ""
        if code and schema_code:
            _append_unique(rows, _ledger_row(app_code, namespace, str(schema_code), "workflow",
                                             "workflow:" + str(code)))
    return rows

def ledger_from_state(state: Mapping[str, Any], app_code: str = LAB_APP_CODE,
                      namespace: str = LAB_NAMESPACE) -> list[dict]:
    """Derive ownership rows from the read-only snapshot state passed to ``execute``.

    ``resourceKeys`` carries model/form/field entries from the live snapshot.  Workflow
    ownership needs an explicit schemaCode: entries in ``state["workflows"]`` that are plain
    workflow codes cannot prove ownership and are therefore not turned into ledger rows
    (the gate will deny those updates fail-closed).
    """
    st = state if isinstance(state, Mapping) else {}
    rows: list[dict] = []
    for key in st.get("resourceKeys") or []:
        if not isinstance(key, str) or ":" not in key: continue
        kind, rest = key.split(":", 1)
        if kind == "model" and rest:
            _append_unique(rows, _ledger_row(app_code, namespace, rest, "model", rest))
        elif kind == "form" and rest:
            _append_unique(rows, _ledger_row(app_code, namespace, rest, "form", "form:" + rest))
        elif kind == "field" and "." in rest:
            schema_code, code = rest.split(".", 1)
            if schema_code and code:
                _append_unique(rows, _ledger_row(app_code, namespace, schema_code, "property", code))
    for code in st.get("models") or []:
        if isinstance(code, str) and code:
            _append_unique(rows, _ledger_row(app_code, namespace, code, "model", code))
    for code in st.get("forms") or []:
        if isinstance(code, str) and code:
            _append_unique(rows, _ledger_row(app_code, namespace, code, "form", "form:" + code))
    for wf in st.get("workflows") or []:
        if isinstance(wf, Mapping):
            code = wf.get("workflowCode") or wf.get("code")
            schema_code = wf.get("schemaCode")
            if code and schema_code:
                _append_unique(rows, _ledger_row(app_code, namespace, str(schema_code), "workflow",
                                                 "workflow:" + str(code)))
    return rows

def _api_query_param(api: Any, name: str) -> str:
    if not isinstance(api, str): return ""
    try:
        values = parse_qs(urlsplit(api).query).get(name) or []
        return values[0] if values else ""
    except Exception:
        return ""

def _required_text(body: Mapping[str, Any], *names: str) -> str:
    for name in names:
        value = body.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise SecurityDescriptorError(DESCRIPTOR_INVALID,
                                  "missing required descriptor field: " + "/".join(names))

def build_security_descriptor(op: Mapping[str, Any], body: Any, *,
                              hydration_state: Mapping[str, Any] | None = None,
                              ledger_rows: list[Mapping[str, Any]] | None = None,
                              app_code: str = LAB_APP_CODE,
                              namespace: str = LAB_NAMESPACE,
                              resource_prefix: str = "lab_") -> tuple[dict, list[dict]]:
    """Map one plan POST operation to the SecurityGate request descriptor.

    ``body`` must be the FINAL body after hydration.  Returns ``(descriptor, created)``
    where ``created`` are the ownership rows that a successful write establishes for
    subsequent operations (only added by the executor after a verified success).

    Operation classes without a reviewed mapping raise SecurityDescriptorError; the
    executor turns that into an audited denial and never sends the request.
    """
    if not isinstance(op, Mapping):
        raise SecurityDescriptorError(DESCRIPTOR_INVALID, "operation is not a mapping")
    method = str(op.get("method") or "").upper()
    api = str(op.get("api") or "")
    raw_kind = str(op.get("kind") or "")
    kind = LEGACY_KIND_ALIASES.get(raw_kind, raw_kind)
    if not isinstance(body, Mapping) and not (kind == "write.permission.function" and isinstance(body, list)):
        raise SecurityDescriptorError(DESCRIPTOR_INVALID, "final request body is not a JSON object")
    if method != "POST":
        raise SecurityDescriptorError(DESCRIPTOR_UNSUPPORTED,
                                      "security descriptors exist for POST writes only")
    ledger = [dict(r) for r in (ledger_rows or []) if isinstance(r, Mapping)]
    schema_set = {r.get("schemaCode") for r in ledger
                  if r.get("appCode") == app_code and r.get("namespace") == namespace
                  and r.get("schemaCode")}

    def finish(resource: dict, *, allowed_schema: list, created: list,
               extra: dict | None = None,
               ledger_rows: list[dict] | None = None) -> tuple[dict, list[dict]]:
        descriptor = {
            "method": method, "api": api, "appCode": app_code, "namespace": namespace,
            "operation": "write", "kind": kind, "body": body,
            "resource": resource, "ledger": ledger if ledger_rows is None else ledger_rows,
            "dryRun": False, "labOnly": True,
            "allowedSchemaCodes": sorted({str(x) for x in allowed_schema if x}),
        }
        if extra: descriptor.update(extra)
        return descriptor, created

    if kind == "write.model.create":
        schema = _required_text(body, "bizSchemaCode")
        resource = _ledger_row(app_code, namespace, schema, "model", schema)
        # Creating a lab model also materialises its default form (observed live and used
        # by the historical replay ledger).
        created = [resource, _ledger_row(app_code, namespace, schema, "form", "form:" + schema)]
        return finish(resource, allowed_schema=[schema], created=created)

    if kind == "write.property.create":
        schema = _required_text(body, "schemaCode")
        code = _required_text(body, "code")
        if schema not in schema_set:
            raise SecurityDescriptorError(DESCRIPTOR_INVALID,
                                          "property.create target schema is not proven lab-owned in the ledger")
        resource = _ledger_row(app_code, namespace, schema, "property", code)
        allowed = [schema]
        sub = body.get("subSchema")
        if isinstance(sub, str):
            try: sub = json.loads(sub)
            except Exception: sub = None
        if isinstance(sub, Mapping):
            # Historical replay allowance: server readback proved these subtable child
            # schema codes belong to the lab-owned subtable created by this request.
            for child in sub.get("properties") or []:
                child_schema = child.get("schemaCode") if isinstance(child, Mapping) else None
                if isinstance(child_schema, str) and child_schema.startswith(resource_prefix):
                    allowed.append(child_schema)
        return finish(resource, allowed_schema=allowed, created=[resource])

    if kind == "write.app.create":
        app = _required_text(body, "code")
        ns = _required_text(body, "appNameSpace")
        if app != app_code or ns != namespace:
            raise SecurityDescriptorError(DESCRIPTOR_INVALID,
                                          "app.create identity does not match the authorised target")
        _required_text(body, "groupId", "name")
        resource = _ledger_row(app, ns, app, "app", app)
        return finish(resource, allowed_schema=[], created=[resource])

    if kind == "write.bizsheet.update":
        get_api = ((op.get("requestBodyHydration") or {}).get("getApi") or "")
        schema = _api_query_param(get_api, "schemaCode") or str(body.get("schemaCode") or body.get("code") or "")
        if not schema:
            raise SecurityDescriptorError(DESCRIPTOR_INVALID, "bizsheet.update has no resolvable schemaCode")
        resource = _ledger_row(app_code, namespace, schema, "form", "form:" + schema)
        extra = {"currentState": hydration_state,
                 "requiredFields": ["draftAttributesJson", "draftViewJson"],
                 "preserveFields": ["id"]}
        return finish(resource, allowed_schema=[schema], created=[resource], extra=extra)

    if kind == "write.workflow.create":
        schema = _required_text(body, "schemaCode")
        workflow_code = _required_text(body, "workflowCode")
        if schema not in schema_set:
            raise SecurityDescriptorError(DESCRIPTOR_INVALID,
                                          "workflow.create target schema is not proven lab-owned in the ledger")
        resource = _ledger_row(app_code, namespace, schema, "workflow", "workflow:" + workflow_code)
        return finish(resource, allowed_schema=[schema], created=[resource])

    if kind == "write.workflow.update":
        get_api = ((op.get("requestBodyHydration") or {}).get("getApi") or "")
        schema = str(body.get("schemaCode") or _api_query_param(get_api, "schemaCode") or "")
        workflow_code = _required_text(body, "workflowCode")
        if not schema:
            raise SecurityDescriptorError(DESCRIPTOR_INVALID, "workflow.update has no resolvable schemaCode")
        resource = _ledger_row(app_code, namespace, schema, "workflow", "workflow:" + workflow_code)
        return finish(resource, allowed_schema=[schema], created=[resource],
                      extra={"currentState": hydration_state})

    if kind == "write.property.publish":
        schema = _required_text(body, "bizSchemaCode", "schemaCode")
        resource = _ledger_row(app_code, namespace, schema, "model", schema)
        return finish(resource, allowed_schema=[schema], created=[])

    if kind == "write.app.publish":
        target_app = _required_text(body, "appCode")
        if target_app != app_code:
            raise SecurityDescriptorError(DESCRIPTOR_INVALID,
                                          "app publish target is not the authorised laboratory app")
        # The fresh snapshot proved this exact app/namespace; add the app row to
        # the per-request ledger so ResourceGuard can verify ownership without
        # trusting a lab_ prefix or a caller-supplied global config.
        resource = _ledger_row(app_code, namespace, app_code, "app", app_code)
        rows = [dict(r) for r in ledger]
        if resource not in rows:
            rows.append(resource)
        return finish(resource, allowed_schema=[], created=[], ledger_rows=rows)

    if kind == "write.permission.function":
        if not isinstance(body, list) or not body:
            raise SecurityDescriptorError(DESCRIPTOR_INVALID,
                                          "permission update body must be a non-empty DTO array")
        schemas = []
        for dto in body:
            if not isinstance(dto, Mapping):
                raise SecurityDescriptorError(DESCRIPTOR_INVALID, "permission DTO is not an object")
            schema = _required_text(dto, "schemaCode")
            if schema not in schema_set:
                raise SecurityDescriptorError(DESCRIPTOR_INVALID,
                                              "permission target schema is not proven lab-owned in the ledger")
            schemas.append(schema)
        if len(set(schemas)) != 1:
            raise SecurityDescriptorError(DESCRIPTOR_INVALID,
                                          "one permission request must target exactly one lab schema")
        schema = schemas[0]
        resource = _ledger_row(app_code, namespace, schema, "model", schema)
        return finish(resource, allowed_schema=[schema], created=[])

    raise SecurityDescriptorError(DESCRIPTOR_UNSUPPORTED,
                                  "no reviewed security descriptor for operation kind: " + (raw_kind or "<missing>"))

def _append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a",encoding="utf-8") as f: f.write(json.dumps(row,ensure_ascii=False)+"\n"); f.flush(); os.fsync(f.fileno())

def _atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True,exist_ok=True); tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding="utf-8"); os.replace(tmp,path)

_AUTO_GATE=object()

class PlanExecutor:
    """Execute a plan only after lab authorization, preflight and the pre-write SecurityGate.

    ``security_gate``:
      * omitted (default) -> a SecurityGate is constructed from the reviewed policy file with
        the run-directory audit logger; construction failure denies every write;
      * an injected gate object -> used as-is (an explicit ``resource_ledger`` still wins for
        the per-request ledger, otherwise a non-empty gate ledger is used as the seed);
      * explicit ``None`` -> no gate: every write is denied fail-closed and audited.

    ``resource_ledger`` is an optional ownership ledger (list of five-field rows or a snapshot
    mapping).  When omitted, the ledger is seeded from the injected gate's ledger if non-empty,
    otherwise derived from the read-only snapshot ``state`` passed to ``execute``.
    """
    def __init__(self, plan: dict, transport, run_dir: str|Path, *, authorized: bool=False,
                 authorization_ref: str="", allowed_operation_ids: list[str]|None=None,
                 security_gate: Any=_AUTO_GATE, resource_ledger: Any=None,
                 policy_path: str|Path|None=None, audit_logger: AuditLogger|None=None):
        self.plan=plan; self.transport=transport; self.run_dir=Path(run_dir); self.authorized=authorized; self.authorization_ref=authorization_ref
        target=plan.get("target") if isinstance(plan.get("target"),Mapping) else {}
        self.app_code=str(plan.get("appCode") or target.get("appCode") or LAB_APP)
        self.namespace=str(target.get("namespace") or plan.get("namespace") or LAB_NS)
        self.resource_prefix=str(target.get("resourcePrefix") or plan.get("resourcePrefix") or "lab_")
        self.allowed_operation_ids=allowed_operation_ids; self.ops=topo_order(plan.get("operations", [])); self.by={o["id"]:o for o in self.ops}
        self.state_path=self.run_dir/"state.json"; self.ledger_path=self.run_dir/"ledger.jsonl"; self.call_count=0
        self.run_dir.mkdir(parents=True,exist_ok=True)
        (self.run_dir/"ops").mkdir(parents=True,exist_ok=True)
        self.audit_logger=audit_logger or AuditLogger(self.run_dir/"security-audit.jsonl")
        self.resource_ledger=resource_ledger
        self._ledger_rows: list[dict]=[]; self._ledger_initialized=False
        self.gate_init_error: str|None=None
        self._injected_gate=security_gate is not _AUTO_GATE and security_gate is not None
        if security_gate is _AUTO_GATE:
            try:
                self.security_gate=SecurityGate.from_policy_file(policy_path, ledger=None, audit_logger=self.audit_logger)
            except Exception as exc:
                self.security_gate=None; self.gate_init_error=type(exc).__name__+": "+str(exc)[:200]
        else:
            self.security_gate=security_gate
            if security_gate is None: self.gate_init_error="security gate explicitly disabled (security_gate=None)"
        self._gate_ledger_seed: list[dict]=[]
        if self._injected_gate:
            try:
                view=getattr(getattr(self.security_gate,"resource_guard",None),"ledger",None)
                if view is not None: self._gate_ledger_seed=[r.to_dict() for r in view]
            except Exception:
                self._gate_ledger_seed=[]
    def _read_state(self):
        if self.state_path.exists(): return json.loads(self.state_path.read_text(encoding="utf-8"))
        return {"runId":self.run_dir.name,"planSha256":plan_sha(self.plan),"completed":[],"status":"initialized","startedAt":utcnow()}
    def _write_state(self,s): _atomic_json(self.state_path,s)
    def _log(self,row): _append_jsonl(self.ledger_path,dict(row,ts=utcnow()))
    def _get(self, api: str, phase: str, op_id: str):
        self.call_count+=1; r=self.transport.request_json("GET",api,None)
        self._log({"op":op_id,"phase":phase,"method":"GET","api":api,"status":r.status,"errcode":(r.body or {}).get("errcode") if isinstance(r.body,dict) else None})
        return r
    def acquire_lock(self):
        lock=self.run_dir/"executor.lock"
        try: fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY); os.write(fd,str(os.getpid()).encode()); os.close(fd)
        except FileExistsError: raise PlanGateError("another executor appears active (lock exists): "+str(lock))
        self._lock=lock
    def release_lock(self):
        p=getattr(self,"_lock",None)
        if p and Path(p).exists(): Path(p).unlink()
    def _app_identity(self) -> tuple[str,str]:
        target=self.plan.get("target") if isinstance(self.plan.get("target"),Mapping) else {}
        app_code=self.plan.get("appCode") or target.get("appCode") or LAB_APP_CODE
        namespace=target.get("namespace") or self.plan.get("namespace") or LAB_NS
        return str(app_code),str(namespace)
    def _ensure_ledger(self, state: Mapping[str,Any]|None=None) -> None:
        """Seed the runtime ownership ledger once (explicit > injected gate > snapshot state)."""
        if self._ledger_initialized: return
        app_code,namespace=self._app_identity()
        rows: list[dict]=[]
        if self.resource_ledger is not None:
            try:
                from ..security.resource_guard import ResourceLedger
                source=self.resource_ledger
                if isinstance(source,Mapping) and isinstance(source.get("snapshot"),Mapping):
                    source=source["snapshot"]
                rows=[r.to_dict() for r in ResourceLedger.from_snapshot(source).records]
            except Exception:
                rows=[]
        elif self._gate_ledger_seed:
            rows=[dict(r) for r in self._gate_ledger_seed]
        else:
            rows=ledger_from_state(state or {},app_code,namespace)
        deduped: list[dict]=[]
        for row in rows:
            if row not in deduped: deduped.append(row)
        self._ledger_rows=deduped; self._ledger_initialized=True
    def _add_ledger_rows(self, rows: list[dict]) -> int:
        before=len(self._ledger_rows)
        for row in rows or []:
            if isinstance(row,dict) and row not in self._ledger_rows: self._ledger_rows.append(dict(row))
        return len(self._ledger_rows)-before
    def _record_gate_decision(self, decision: GateDecision, *, oid: Any, op: Mapping[str,Any], body: Any) -> None:
        """Persist a redacted, hash-chained audit record for one pre-write decision."""
        fp=getattr(decision,"request_fingerprint","") or ""
        extra={"op":oid,"phase":"pre-write-gate",
               "kind":op.get("kind") if isinstance(op,Mapping) else None,
               "api":op.get("api") if isinstance(op,Mapping) else None,
               "method":op.get("method") if isinstance(op,Mapping) else None,
               "bodySha256":sha256_json(body) if body is not None else None,
               "ledgerEntries":len(self._ledger_rows)}
        gate=self.security_gate
        try:
            gate_logger=getattr(gate,"audit_logger",None) if gate is not None else None
            if gate_logger is not None and gate_logger is not self.audit_logger:
                gate_logger.append_decision(decision,caller="PlanExecutor",request_fingerprint=fp or None,action=str(oid),extra=extra)
            self.audit_logger.append_decision(decision,caller="PlanExecutor",request_fingerprint=fp or None,action=str(oid),extra=extra)
        except Exception as exc:
            self._log({"op":oid,"phase":"security-audit-error","error":type(exc).__name__})
            raise ExecutionStopped("security audit write failed: "+type(exc).__name__)
        self._log({"op":oid,"phase":"security-gate","allowed":bool(getattr(decision,"allowed",False)),
                   "codes":list(getattr(decision,"codes",()) or ()),"requestFingerprint":fp,
                   "bodySha256":extra["bodySha256"],"ledgerEntries":len(self._ledger_rows)})
    def _evaluate_write(self, op: Mapping[str,Any], body: Any, hydration_used: Any) -> tuple[GateDecision,list[dict]]:
        """Build the descriptor for the final body, call the gate, audit exactly one decision."""
        oid=op.get("id"); kind=str(op.get("kind") or "unknown")
        gate=self.security_gate
        if gate is None:
            decision=GateDecision.deny(["security gate is not configured; refusing write: "+str(self.gate_init_error or "missing gate")],[GATE_UNAVAILABLE],operation=kind)
            self._record_gate_decision(decision,oid=oid,op=op,body=body)
            return decision,[]
        app_code,namespace=self._app_identity()
        hydration_state=hydration_used.get("data") if isinstance(hydration_used,Mapping) else None
        try:
            descriptor,created=build_security_descriptor(op,body,hydration_state=hydration_state,
                ledger_rows=self._ledger_rows,app_code=app_code,namespace=namespace,
                resource_prefix=self.resource_prefix)
        except SecurityDescriptorError as exc:
            decision=GateDecision.deny([exc.reason],[exc.code],operation=kind)
            self._record_gate_decision(decision,oid=oid,op=op,body=body)
            return decision,[]
        except Exception as exc:
            decision=GateDecision.deny(["security descriptor construction failed: "+type(exc).__name__],[GATE_EVALUATION_ERROR],operation=kind)
            self._record_gate_decision(decision,oid=oid,op=op,body=body)
            return decision,[]
        try:
            decision=gate.check_request(descriptor)
        except Exception as exc:
            decision=GateDecision.deny(["security gate evaluation raised "+type(exc).__name__],[GATE_EVALUATION_ERROR],operation=kind)
        if not isinstance(decision,GateDecision):
            if bool(getattr(decision,"allowed",False)):
                decision=GateDecision.allow(["security gate allowed"],operation=kind)
            else:
                decision=GateDecision.deny(["security gate returned a non-GateDecision value"],[GATE_EVALUATION_ERROR],operation=kind)
        self._record_gate_decision(decision,oid=oid,op=op,body=body)
        return decision,created
    def preflight(self, state: dict) -> list[str]:
        errs=[]
        if not self.authorized: errs.append("lab authorization not confirmed")
        else: errs=preflight(self.plan,state,self.allowed_operation_ids,
                             app_code=self.app_code,namespace=self.namespace,
                             resource_prefix=self.resource_prefix)
        gate=self.security_gate
        if gate is None:
            errs.append("security gate unavailable: "+str(self.gate_init_error or "missing gate"))
        else:
            # DependencyGuard: acyclic, complete, authorized and conflict-free operation graph.
            checker=getattr(gate,"check_dependencies",None)
            if callable(checker):
                try:
                    deps=checker(self.plan.get("operations",[]),authorized_ids=self.allowed_operation_ids)
                    if not getattr(deps,"allowed",False):
                        errs.extend("dependency guard: "+str(r) for r in list(getattr(deps,"reasons",[]))[:10])
                except Exception as exc:
                    errs.append("dependency guard evaluation failed: "+type(exc).__name__)
        return errs
    def execute(self, state: dict, *, max_ops: int | None=None) -> dict:
        self.acquire_lock()
        try:
            st=self._read_state(); st.setdefault("completed",[]); st["status"]="running"; st["authorizationRef"]=self.authorization_ref; st.setdefault("startedAt",utcnow()); self._write_state(st)
            done=set(st["completed"]); ran=0
            self._ensure_ledger(state)
            # Resume-safe preflight: completed creates already put their conflict keys in
            # live state, so mask exactly those keys after confirming they still exist.
            state_pf=copy.deepcopy(state); have=set(state_pf.get("resourceKeys", []))
            missing_completed=[]
            for oid in done:
                cc=self.by.get(oid,{}).get("conflictCheck") or {}
                if cc.get("expect")=="absent" and cc.get("key") not in have: missing_completed.append(oid+":"+str(cc.get("key")))
            if missing_completed:
                st["status"]="stopped"; st["stopReason"]="completed operations missing in live state: "+", ".join(missing_completed); self._write_state(st)
                return {"executed":False,"status":"stopped","reason":st["stopReason"]}
            for oid in done:
                cc=self.by.get(oid,{}).get("conflictCheck") or {}
                if cc.get("expect")=="absent": have.discard(cc.get("key"))
            state_pf["resourceKeys"]=sorted(have)
            errs=self.preflight(state_pf)
            if errs:
                code=GATE_UNAVAILABLE if self.security_gate is None else PREFLIGHT_REJECTED
                try:
                    d=GateDecision.deny(["; ".join(errs)],[code],operation="executor.preflight")
                    self.audit_logger.append_decision(d,caller="PlanExecutor",action="preflight",
                                                       extra={"phase":"preflight","ledgerEntries":len(self._ledger_rows)})
                except Exception as exc:
                    errs=list(errs)+["security audit write failed: "+type(exc).__name__]
                return {"executed":False,"preflightErrors":errs,"status":"rejected"}
            for op in self.ops:
                oid=op["id"]
                if oid in done: continue
                if max_ops is not None and ran>=max_ops: break
                ran+=1; res=self._execute_one(op,st,done)
                if not res["ok"]:
                    st["status"]="stopped"; st["stoppedAt"]=oid; st["stopReason"]=res.get("reason"); st["updatedAt"]=utcnow(); self._write_state(st)
                    return {"executed":False,"status":"stopped","stoppedAt":oid,"reason":res.get("reason"),"state":st}
                done.add(oid); st["completed"]=sorted(done); st["status"]="running"; st["updatedAt"]=utcnow(); self._write_state(st)
                if max_ops is not None and ran>=max_ops: break
            st["status"]="completed" if len(done)==len(self.ops) else "partial"; st["updatedAt"]=utcnow(); self._write_state(st)
            return {"executed":True,"status":st["status"],"completed":len(done),"total":len(self.ops),"httpCalls":self.call_count}
        finally: self.release_lock()
    def _execute_one(self, op: dict, st: dict, done: set) -> dict:
        oid=op["id"]; evidence=self.run_dir/"ops"/(oid+".json")
        record={"id":oid,"title":op.get("title"),"kind":op.get("kind"),"api":op.get("api"),"startedAt":utcnow()}
        body=op.get("requestBody"); hydration_used=None
        try:
            if op.get("requestBodyHydration"):
                hr=self._get(op["requestBodyHydration"]["getApi"],"hydration-read",oid)
                if not hr.ok(): raise ExecutionStopped(f"hydration GET failed: {hr.status}/{(hr.body or {}).get('errcode') if isinstance(hr.body,dict) else None}")
                hydration_used=hr.body; body=hydrate(op,hr.body)
            # Mandatory SecurityGate on the FINAL (hydrated) body, before any POST.
            decision,created=self._evaluate_write(op,body,hydration_used)
            record["securityGate"]={"allowed":bool(decision.allowed),"codes":list(decision.codes),
                                    "requestFingerprint":decision.request_fingerprint}
            if not decision.allowed:
                raise ExecutionStopped("security gate denied: "+", ".join(list(decision.codes)[:8])+" | "+"; ".join(list(decision.reasons)[:3]))
            # Legacy defense-in-depth checks (the gate already scanned the same final body).
            hits=_scan_payload(body, app_code=self.app_code)
            if hits: raise ExecutionStopped("hydrated payload guard: "+"; ".join(hits[:5]))
            # ownership recheck where explicit appCode exists
            if isinstance(body,dict) and body.get("appCode") not in (None,self.app_code): raise ExecutionStopped("hydrated appCode is not the authorised target")
            self.call_count+=1; resp=self.transport.request_json("POST",op["api"],body)
            record["response"]=resp.body; record["httpStatus"]=resp.status
            errc=(resp.body or {}).get("errcode") if isinstance(resp.body,dict) else None
            self._log({"op":oid,"phase":"write","method":"POST","api":op["api"],"status":resp.status,"errcode":errc,"requestSha256":sha256_json(body)})
            if resp.status!=200 or errc not in (0,None): raise ExecutionStopped(f"write failed HTTP {resp.status} errcode {errc}; {(resp.body or {}).get('errmsg') if isinstance(resp.body,dict) else ''}")
            # Readback each declared URL and evaluate explicit JSON pointer expectations.
            rb_fail=[]; rbs=[]
            for rb in op.get("readback",[]):
                rr=self._get(rb["api"],"readback",oid); rbs.append({"api":rb["api"],"status":rr.status,"body":rr.body})
                if rr.status!=200 or (isinstance(rr.body,dict) and rr.body.get("errcode") not in (0,None)): rb_fail.append("readback failed: "+rb["api"]); continue
                for ex in rb.get("expect",[]) or []:
                    try: got=pointer_get(rr.body, ex.get("jsonPointer",""))
                    except Exception as e: rb_fail.append(str(e)); continue
                    if "anyItemField" in ex:
                        field=ex["anyItemField"]; want=ex.get("equals")
                        items=got if isinstance(got,list) else []
                        if not any(isinstance(it,dict) and it.get(field)==want for it in items):
                            rb_fail.append(f"{ex.get('jsonPointer','')} has no item with {field}=={want!r}")
                        continue
                    if "lengthEquals" in ex:
                        if not isinstance(got,list) or len(got)!=ex["lengthEquals"]:
                            rb_fail.append(f"{ex.get('jsonPointer','')} length != {ex['lengthEquals']} (got {len(got) if isinstance(got,list) else type(got).__name__})")
                        continue
                    if "equals" in ex and got != ex["equals"]: rb_fail.append(f"{ex['jsonPointer']} != {ex['equals']!r} (got {got!r})")
                    if "contains" in ex and (not isinstance(got,list) or ex["contains"] not in got): rb_fail.append(f"{ex['jsonPointer']} missing {ex['contains']!r}")
            record["readback"]=rbs; record["readbackFailures"]=rb_fail
            if rb_fail: raise ExecutionStopped("; ".join(rb_fail))
            record["ledgerRowsAdded"]=self._add_ledger_rows(created)
            if hydration_used is not None:
                (self.run_dir/"ops"/(oid+".hydration.json")).write_text(json.dumps(hydration_used,ensure_ascii=False),encoding="utf-8")
            record["ok"]=True; record["finishedAt"]=utcnow()
            evidence.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
            return {"ok":True}
        except Exception as e:
            record["ok"]=False; record["error"]=str(e); record["finishedAt"]=utcnow()
            try: evidence.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding="utf-8")
            except Exception: pass
            self._log({"op":oid,"phase":"exception","error":str(e)[:1000]})
            return {"ok":False,"reason":str(e)}
