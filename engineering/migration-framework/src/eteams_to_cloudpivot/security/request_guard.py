"""API/method allowlist, payload scanning, hydration and overwrite protection.

RequestGuard is the main per-request gate.  It composes:

* ScopeGuard for target URL + laboratory scope;
* the explicit operation allowlist in SecurityPolicy;
* recursive payload scanning (including JSON-encoded strings);
* ResourceGuard exact-ledger ownership proof;
* a hydration / stale-state / protected-field check; and
* an optional caller-supplied schema validator hook.

All failures are returned as a denial GateDecision; callers must not proceed.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Iterable, Mapping
from urllib.parse import parse_qsl, urlsplit

from . import codes
from .common import (canonical_json, dedupe, is_safe_identifier, normalise_key,
                     redact_for_reason, stable_fingerprint)
from .models import CheckResult, DecisionBuilder, GateDecision
from .payload_scan import ScanContext, scan_payload
from .policy import OperationRule, SecurityPolicy
from .resource_guard import ResourceGuard, ResourceLedger, ResourceRecord
from .scope_guard import ScopeGuard, normalise_access

_IMMUTABLE_REQUEST_KEYS = {
    "method", "api", "url", "app_code", "namespace", "operation", "kind", "body", "query",
    "resource", "ledger", "snapshot", "dry_run", "lab_only", "current_state",
    "expected_revision", "revision_field", "preserve_fields", "required_fields",
    "schema_validator", "allowed_schema_codes", "schema_code", "request_id",
    "caller_meta", "target_resource",
}

_ALIASES = {
    "method": "method", "httpmethod": "method",
    "api": "api", "apipath": "api", "endpoint": "api",
    "url": "url", "targeturl": "url",
    "appcode": "app_code", "applicationcode": "app_code", "app": "app_code",
    "namespace": "namespace", "appnamespace": "namespace", "namespacecode": "namespace",
    "operation": "operation", "operationtype": "operation", "access": "operation",
    "kind": "kind", "operationkind": "kind", "opkind": "kind",
    "body": "body", "requestbody": "body", "payload": "body",
    "query": "query", "queryparams": "query",
    "resource": "resource", "targetresource": "resource", "resourcemapping": "resource",
    "ledger": "ledger", "snapshot": "ledger", "resourcesnapshot": "ledger",
    "dryrun": "dry_run", "labonly": "lab_only",
    "currentstate": "current_state", "existingstate": "current_state",
    "expectedrevision": "expected_revision", "expectedversion": "expected_revision",
    "revisionfield": "revision_field",
    "preservefields": "preserve_fields", "preservedfields": "preserve_fields",
    "requiredfields": "required_fields",
    "schemavalidator": "schema_validator",
    "allowedschemacodes": "allowed_schema_codes", "extraschemacodes": "allowed_schema_codes",
    "schemacode": "schema_code",
    "requestid": "request_id",
}


def normalize_request_descriptor(request: Mapping[str, Any] | None = None,
                                 extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Merge a request mapping and keyword overrides into canonical snake_case keys."""
    merged: dict[str, Any] = {}
    if request is not None:
        if not isinstance(request, Mapping):
            raise TypeError("request descriptor must be a mapping")
        merged.update(request)
    if extra:
        merged.update(extra)
    out: dict[str, Any] = {}
    for key, value in merged.items():
        nk = normalise_key(key)
        out[_ALIASES.get(nk, nk)] = value
    return out


def fingerprint_request(*, method: Any, api: Any, url: Any = None, query: Any = None,
                        body: Any = None, app_code: Any = None, namespace: Any = None,
                        operation: Any = None, kind: Any = None) -> str:
    """Return a stable SHA-256 fingerprint for a request (no secrets stored)."""
    return stable_fingerprint({
        "method": method, "api": api, "url": url, "query": query, "body": body,
        "appCode": app_code, "namespace": namespace, "operation": operation, "kind": kind,
    })


def _lookup_path(mapping: Any, path: str) -> tuple[bool, Any]:
    """Resolve a dotted path (or a direct key) inside nested mappings/lists."""
    if not isinstance(path, str):
        return False, None
    if isinstance(mapping, Mapping) and path in mapping:
        return True, mapping[path]
    current = mapping
    for part in path.split("."):
        if isinstance(current, Mapping):
            if part not in current:
                return False, None
            current = current[part]
        elif isinstance(current, (list, tuple)) and part.isdigit():
            try:
                current = current[int(part)]
            except Exception:
                return False, None
        else:
            return False, None
    return True, current


def _listify(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, (str, bytes)):
        return [value]
    try:
        return list(value)
    except TypeError:
        return [value]


class RequestGuard:
    """The allowlisted API and request-body security guard."""

    def __init__(self, policy: SecurityPolicy | None = None, *,
                 resource_guard: ResourceGuard | None = None,
                 scope_guard: ScopeGuard | None = None) -> None:
        self.policy = policy or SecurityPolicy.default()
        self.scope_guard = scope_guard or ScopeGuard(self.policy)
        self.resource_guard = resource_guard or ResourceGuard(self.policy)

    # --------------------------------------------------------------- helpers
    def match_operation(self, method: str, api_path: str) -> OperationRule | None:
        """Return the exact allowlist rule for (method, path), if any."""
        method = str(method).upper()
        for rule in self.policy.operations:
            if rule.method == method and api_path in rule.accepted_paths:
                return rule
        return None

    @staticmethod
    def _is_forbidden_api_path(api_path: str, policy: SecurityPolicy) -> bool:
        lower = api_path.lower()
        return any(segment and segment in lower for segment in policy.forbidden_api_segments)

    # ---------------------------------------------------------- full request
    def check_request(self, request: Mapping[str, Any] | None = None,
                      **kwargs: Any) -> GateDecision:
        """Evaluate one API request and return a fail-closed GateDecision.

        Accepted descriptor keys (camelCase or snake_case; mapping or kwargs):
            method, api, url, appCode, namespace, operation, kind, body, query,
            resource, ledger, dryRun, labOnly, currentState, expectedRevision,
            revisionField, preserveFields, requiredFields, schemaValidator,
            allowedSchemaCodes, schemaCode.

        Defaults are deliberately restrictive: a write requires dry_run=False
        and lab_only=True; an update requires current_state (hydration input).
            dry_run defaults to policy.default_dry_run (true), per CLI safety.
        """
        try:
            ctx = normalize_request_descriptor(request, kwargs)
        except Exception as exc:
            return GateDecision.deny(["request descriptor is not a mapping: %s" % type(exc).__name__],
                                     [codes.OPERATION_INVALID])

        method_raw = ctx.get("method")
        api_raw = ctx.get("api")
        url_raw = ctx.get("url")
        app_code = ctx.get("app_code")
        namespace = ctx.get("namespace")
        operation_raw = ctx.get("operation")
        kind_raw = ctx.get("kind")
        body = ctx.get("body")
        query = ctx.get("query")
        resource_raw = ctx.get("resource")
        ledger_raw = ctx.get("ledger")
        dry_run = ctx.get("dry_run")
        lab_only = bool(ctx.get("lab_only", False))

        # Fingerprint before any conversion; stable for auditing.
        fp = fingerprint_request(method=method_raw, api=api_raw, url=url_raw, query=query,
                                 body=body, app_code=app_code, namespace=namespace,
                                 operation=operation_raw, kind=kind_raw)
        b = DecisionBuilder(operation=str(kind_raw or operation_raw or "request"), request_fingerprint=fp)

        # --- method allowlist
        if not isinstance(method_raw, str) or not method_raw.strip():
            b.fail("method", codes.METHOD_NOT_ALLOWED, "HTTP method is missing")
            return b.build()
        method = method_raw.strip().upper()
        if method not in self.policy.allowed_methods:
            b.fail("method", codes.METHOD_NOT_ALLOWED,
                   "HTTP method is not in the policy allowlist")
            return b.build()

        # --- derive api path / url + validate target
        api_path: str | None = None
        inline_query = ""
        if isinstance(api_raw, str) and api_raw.strip():
            raw_api = api_raw.strip()
            if any(ch.isspace() for ch in raw_api) or "\\" in raw_api:
                b.fail("api", codes.URL_API_PATH_REQUIRED, "API path contains whitespace or backslashes")
                return b.build()
            # Accept a full URL in api only if it is the validated target host.
            if "://" in raw_api or raw_api.startswith("//"):
                if url_raw is None:
                    url_raw = raw_api
                try:
                    sp_api = urlsplit(raw_api)
                    api_path = sp_api.path
                    inline_query = sp_api.query
                except Exception:
                    b.fail("api", codes.URL_INVALID, "API input cannot be parsed")
                    return b.build()
            else:
                try:
                    sp_api = urlsplit(raw_api)
                except Exception:
                    b.fail("api", codes.URL_INVALID, "API input cannot be parsed")
                    return b.build()
                if sp_api.scheme or sp_api.netloc or sp_api.fragment:
                    b.fail("api", codes.URL_API_PATH_REQUIRED, "API input must be an /api/ path or target URL")
                    return b.build()
                api_path = sp_api.path
                inline_query = sp_api.query
        elif url_raw is not None:
            if not isinstance(url_raw, str):
                b.fail("url", codes.URL_INVALID, "target URL is not a string")
                return b.build()
            try:
                sp_url = urlsplit(url_raw)
                api_path = sp_url.path
                inline_query = sp_url.query
            except Exception:
                b.fail("url", codes.URL_INVALID, "target URL cannot be parsed")
                return b.build()
        else:
            b.fail("api", codes.API_NOT_ALLOWED, "API path or URL is missing")
            return b.build()

        # Validate URL via ScopeGuard.  Construct an absolute URL when only a
        # path was supplied so scheme/host/port/path checks are always exercised.
        if url_raw is None:
            effective_url = self.policy.target_origin + (api_path or "") + (("?" + inline_query) if inline_query else "")
        else:
            effective_url = url_raw
            try:
                sp = urlsplit(url_raw)
            except Exception:
                sp = None
            if sp is not None and api_path is not None and sp.path != api_path:
                b.fail("url_api_match", codes.URL_API_MISMATCH,
                       "the URL path does not match the declared API path")
        url_decision = self.scope_guard.validate_url(effective_url)
        self._absorb(b, url_decision)
        if not url_decision.allowed:
            return b.build()
        url_path = urlsplit(effective_url).path

        # --- API + operation allowlist
        if self._is_forbidden_api_path(url_path, self.policy):
            b.fail("api_forbidden", codes.API_NOT_ALLOWED,
                   "API path contains a forbidden notification/approval/external segment")
            return b.build()
        rule = self.match_operation(method, url_path)
        if rule is None:
            b.fail("api_allowlist", codes.API_NOT_ALLOWED,
                   "API path and method are not in the operation allowlist")
            return b.build()
        b.meta("api", url_path)
        b.meta("operation_kind", rule.kind)
        b.meta("access", rule.access)

        requested_access = normalise_access(operation_raw) if operation_raw is not None else rule.access
        if operation_raw is not None and requested_access is None:
            b.fail("operation", codes.OPERATION_INVALID,
                   "operation/access is not a recognised read or write value")
        elif requested_access is not None and requested_access != rule.access:
            b.fail("operation_class", codes.OPERATION_MISMATCH,
                   "declared operation access does not match the endpoint's allowlist class")
        if kind_raw is not None and str(kind_raw) != rule.kind:
            b.fail("kind", codes.KIND_MISMATCH,
                   "declared operation kind does not match the allowlisted endpoint kind")

        # --- scope
        scope_decision = self.scope_guard.check_scope(
            app_code, namespace, rule.access, dry_run=dry_run, lab_only=lab_only)
        self._absorb(b, scope_decision)

        # --- effective ledger view for payload reference proof
        ledger_obj = self._effective_ledger(ledger_raw)
        ledger_records = ledger_obj.records

        # --- payload scan (writes only; formal reads remain allowed)
        if rule.access == "write":
            if method == "GET" and body not in (None, "", {}, []):
                b.fail("body_on_get", codes.BODY_ON_GET_FORBIDDEN,
                       "a body on a GET request is not allowed")
            own_schema_codes: set[str] = set()
            if isinstance(resource_raw, Mapping):
                rr = ResourceRecord.from_mapping(resource_raw)
                if rr is not None:
                    own_schema_codes.add(rr.schema_code)
            if isinstance(ctx.get("schema_code"), str) and ctx.get("schema_code"):
                own_schema_codes.add(ctx["schema_code"])
            extra_schema = ctx.get("allowed_schema_codes") or ()
            scan_context = ScanContext(
                policy=self.policy,
                lab_schema_codes=frozenset(self.resource_guard.lab_schema_codes(ledger_obj)),
                all_schema_codes=frozenset(self.resource_guard.all_owned_schemas(ledger_obj)),
                extra_schema_codes=frozenset(str(x) for x in _listify(extra_schema) if isinstance(x, str)),
                own_schema_codes=frozenset(own_schema_codes),
                foreign_app_codes=frozenset(r.app_code for r in ledger_records
                                             if r.app_code not in self.policy.authorized_app_codes),
                check_global=True, check_side_effects=True,
                check_schema_refs=True, check_auto_triggers=False,
                allow_draft_workflow_config=(rule.kind.startswith("write.workflow.") and url_path in (
                    "/api/api/workflow/create", "/api/api/workflow/update")),
            )
            scan_query: Any = query
            query_payload: dict[str, Any] = {}
            if scan_query is not None:
                query_payload["explicit"] = scan_query
            if inline_query:
                query_payload["inline"] = inline_query
            # Also include the URL query exactly as sent (without fragment).
            if effective_url and "?" in effective_url:
                query_payload["url"] = effective_url.split("?", 1)[1]
            scan_payload_input: dict[str, Any] = {"body": body}
            if query_payload:
                scan_payload_input["query"] = query_payload
            findings = scan_payload(scan_payload_input, scan_context)
            if findings:
                for finding in findings:
                    detail = "%s [%s]" % (finding.detail, redact_for_reason(finding.path, 200))
                    b.fail("payload:" + finding.code.lower(), finding.code, detail)
            else:
                b.ok("payload_scan", "payload contains no hidden ownership reference or prohibited side effect")
            b.meta("scan_findings", [f.to_dict() for f in findings])

            # --- resource ownership
            if rule.kind == "write.import.package":
                b.fail("import_requires_preflight", codes.RESOURCE_REQUIRED,
                       "package import must be evaluated with ImportGuard/SecurityGate.check_import")
            elif resource_raw is None:
                b.fail("resource_required", codes.RESOURCE_REQUIRED,
                       "a write requires an explicit five-field resource descriptor")
            elif not isinstance(resource_raw, (Mapping, ResourceRecord)):
                b.fail("resource_descriptor", codes.RESOURCE_DESCRIPTOR_INVALID,
                       "resource descriptor must be a mapping with the five ownership fields")
            else:
                rec = resource_raw if isinstance(resource_raw, ResourceRecord) else ResourceRecord.from_mapping(resource_raw)
                if rec is None:
                    b.fail("resource_descriptor", codes.RESOURCE_DESCRIPTOR_INVALID,
                           "resource descriptor is missing one of the five ownership fields")
                else:
                    if rec.app_code != app_code:
                        b.fail("resource_app_match", codes.RESOURCE_APP_MISMATCH,
                               "resource appCode does not match the request application")
                    if rec.namespace != namespace:
                        b.fail("resource_namespace_match", codes.RESOURCE_NAMESPACE_MISMATCH,
                               "resource namespace does not match the request namespace")
                    creating = rule.kind.endswith(".create") or (
                        isinstance(operation_raw, str) and
                        operation_raw.strip().lower() in ("create", "write.create"))
                    rdec = self.resource_guard.verify_record(
                        rec, operation="write", ledger=ledger_obj, allow_new_create=creating)
                    self._absorb(b, rdec)

            # --- hydration / overwrite protection
            hydration_requested = any(k in ctx for k in
                                      ("current_state", "expected_revision", "preserve_fields", "required_fields"))
            needs_hydration = ("update" in rule.kind.lower() or "save" in rule.kind.lower())
            if needs_hydration or hydration_requested:
                hdec = self.check_hydration(
                    body,
                    current_state=ctx.get("current_state"),
                    required_fields=_listify(ctx.get("required_fields")),
                    preserve_fields=_listify(ctx.get("preserve_fields")),
                    expected_revision=ctx.get("expected_revision"),
                    revision_field=str(ctx.get("revision_field", "version")),
                    require_current_state=needs_hydration,
                )
                self._absorb(b, hdec)

            # --- schema validator hook
            validator = ctx.get("schema_validator")
            if validator is not None:
                sdec = self.run_schema_validator(validator, body)
                self._absorb(b, sdec)
            else:
                b.ok("schema_hook", "no schema validator supplied; hook not invoked")

        if not b.checks:
            b.ok("request", "request passed the configured checks")
        return b.build(success_reason="request allowed by API allowlist, scope and payload checks")

    # ----------------------------------------------------------- sub-guards
    def _effective_ledger(self, ledger_raw: Any) -> ResourceLedger:
        if ledger_raw is None:
            return self.resource_guard.ledger
        if isinstance(ledger_raw, ResourceLedger):
            return ledger_raw
        return ResourceLedger.from_snapshot(ledger_raw)

    @staticmethod
    def _absorb(builder: DecisionBuilder, decision: GateDecision) -> None:
        """Copy a sub-decision's checks into the builder.

        A denied sub-decision with no checks is converted to a synthetic failed
        check so its denial cannot disappear.
        """
        if not isinstance(decision, GateDecision):
            raise TypeError("sub-decision must be GateDecision")
        if decision.checks:
            builder.checks.extend(decision.checks)
        elif not decision.allowed:
            builder.fail("subdecision", decision.codes[0] if decision.codes else "DENIED",
                         decision.reasons[0] if decision.reasons else "sub-decision denied")
        if decision.metadata:
            # Sub-decision metadata is kept where possible without overwriting
            # already established request-level facts.
            for key, value in decision.metadata.items():
                if key in ("normalised_url", "host"):
                    builder.metadata.setdefault(key, value)

    def check_hydration(self, body: Any, *, current_state: Mapping[str, Any] | None = None,
                        required_fields: Iterable[str] = (),
                        preserve_fields: Iterable[str] = (),
                        expected_revision: Any = None,
                        revision_field: str = "version",
                        require_current_state: bool = True) -> GateDecision:
        """Check that a write is hydrated from live state and does not clobber it.

        * current_state must be the GET/readback state observed before write;
        * required_fields must exist in the new body;
        * preserved fields must keep their current-state values exactly;
        * expected_revision must equal state[revision_field] (stale-state guard).
        """
        b = DecisionBuilder(operation="request.hydration")
        if not isinstance(body, Mapping):
            b.fail("hydration_body", codes.HYDRATION_INCOMPLETE,
                   "write body must be a mapping for hydration validation")
            return b.build()
        if current_state is None:
            if require_current_state:
                b.fail("hydration_state", codes.HYDRATION_REQUIRED,
                       "current server state is required for update hydration; perform a fresh GET first")
            else:
                b.ok("hydration_state", "hydration state was not required for this operation")
        elif not isinstance(current_state, Mapping):
            b.fail("hydration_state", codes.HYDRATION_REQUIRED,
                   "current_state must be a mapping from a fresh server readback")
        else:
            b.ok("hydration_state", "current server state supplied for hydration")

        for field in required_fields:
            if not isinstance(field, str) or not field:
                b.fail("required_field", codes.HYDRATION_INCOMPLETE,
                       "required hydration field name is invalid")
                continue
            found, _ = _lookup_path(body, field)
            b.check("required:" + field, found, code=codes.HYDRATION_INCOMPLETE,
                    detail=("required hydrated field is missing: " + redact_for_reason(field, 120)))

        if current_state is not None and isinstance(current_state, Mapping):
            for field in preserve_fields:
                if not isinstance(field, str) or not field:
                    b.fail("preserve_field", codes.HYDRATION_INCOMPLETE,
                           "preserved hydration field name is invalid")
                    continue
                curr_found, curr_value = _lookup_path(current_state, field)
                new_found, new_value = _lookup_path(body, field)
                if not curr_found:
                    b.fail("preserve_current:" + field, codes.HYDRATION_INCOMPLETE,
                           "preserved field is absent from current server state")
                elif not new_found:
                    b.fail("preserve_new:" + field, codes.HYDRATION_INCOMPLETE,
                           "preserved field is missing from the write body")
                elif curr_value != new_value:
                    b.fail("preserve_equal:" + field, codes.OVERWRITE_PROTECTED_FIELD,
                           "write would overwrite a protected field: " + redact_for_reason(field, 120))
                else:
                    b.ok("preserve:" + field, "protected field is preserved")
        elif preserve_fields:
            b.fail("preserve_state", codes.HYDRATION_REQUIRED,
                   "protected fields require current_state for comparison")

        if expected_revision is not None:
            if not isinstance(current_state, Mapping):
                b.fail("revision_state", codes.HYDRATION_REQUIRED,
                       "expectedRevision requires a current_state mapping")
            else:
                found, actual = _lookup_path(current_state, revision_field)
                if not found:
                    b.fail("revision_field", codes.HYDRATION_INCOMPLETE,
                           "revision field is absent from current state")
                elif actual != expected_revision:
                    b.fail("revision", codes.REVISION_CONFLICT,
                           "current state revision differs from expected revision (stale state)")
                else:
                    b.ok("revision", "current state revision matches expected revision")

        if not b.checks:
            b.ok("hydration", "no hydration constraints were supplied")
        return b.build(success_reason="hydration and overwrite protection checks passed")

    def run_schema_validator(self, validator: Callable[..., Any], body: Any) -> GateDecision:
        """Invoke a caller-supplied schema validation hook.

        Accepted return values: True / None -> pass; False -> deny;
        string -> deny with that message; mapping with ok/valid/passed bool
        and optional errors; iterable of errors -> non-empty denies; raising
        an exception denies.  The hook is a policy extension point; it does
        not replace the built-in allowlist or ownership checks.
        """
        b = DecisionBuilder(operation="request.schema_validation")
        try:
            result = validator(body)
        except Exception as exc:
            b.fail("schema_validator", codes.SCHEMA_VALIDATION_FAILED,
                   "schema validator raised %s" % type(exc).__name__)
            return b.build()
        ok = True
        detail = "schema validator accepted the body"
        if result is None or result is True:
            ok = True
        elif result is False:
            ok = False
            detail = "schema validator rejected the body"
        elif isinstance(result, str):
            ok = False
            detail = "schema validator reported: " + redact_for_reason(result, 200)
        elif isinstance(result, Mapping):
            flag = result.get("ok", result.get("valid", result.get("passed")))
            if flag is None:
                # A mapping with errors but no flag is interpreted as errors.
                errs = result.get("errors")
                ok = not bool(errs)
            else:
                ok = bool(flag)
            errs = result.get("errors") or result.get("messages") or []
            if not ok:
                detail = "schema validator rejected the body: " + redact_for_reason(errs, 200)
        elif isinstance(result, (list, tuple, set)):
            ok = not bool(result)
            if not ok:
                detail = "schema validator reported errors: " + redact_for_reason(result, 200)
        else:
            ok = bool(result)
            if not ok:
                detail = "schema validator returned a false value"
        b.check("schema_hook", ok, code=codes.SCHEMA_VALIDATION_FAILED, detail=detail)
        return b.build()
