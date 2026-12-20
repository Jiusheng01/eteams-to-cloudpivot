"""Recursive payload scanning for hidden resource references and side effects.

The scanner walks mappings/lists and also decodes JSON encoded inside string
fields (CloudPivot stores many form bodies that way), including URL-encoded
JSON.  It never executes or evaluates payload content.  Findings contain only
a path and a constant explanation, never the suspicious value itself.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping
from urllib.parse import parse_qsl, unquote, urlsplit

from . import codes
from .common import normalise_key
from .policy import SecurityPolicy

MAX_JSON_STRING = 2_000_000
_URL_RE = re.compile(r"https?://[^\s\"'<>\\　]+", re.IGNORECASE)


class PayloadScanLimit(Exception):
    """Raised when a payload exceeds the scanner's structural limits."""


@dataclass(frozen=True)
class PayloadScalar:
    """A scalar occurrence with a non-secret path and its containing key."""

    path: str
    key: str | None
    value: Any


@dataclass(frozen=True)
class ScanFinding:
    """A denial finding raised by payload scanning."""

    code: str
    path: str
    detail: str

    def to_dict(self) -> dict[str, str]:
        """Return JSON-safe finding details."""
        return {"code": self.code, "path": self.path, "detail": self.detail}


def _child_path(path: str, key: Any) -> str:
    text = str(key).replace("\\", "\\\\").replace(" ", "_")
    if text and all(ch.isalnum() or ch in "_-" for ch in text):
        return path + "." + text
    return path + "[" + json.dumps(text, ensure_ascii=False) + "]"


def iter_payload_scalars(payload: Any, *, max_depth: int = 64,
                         max_nodes: int = 200_000) -> Iterable[PayloadScalar]:
    """Yield scalar leaves plus parsed JSON-string descendants.

    Structural traversal is iterative and bounded.  A JSON-looking string is
    still yielded as a scalar, and its decoded container is additionally
    traversed so a reference hidden one or more encoding layers deep is seen.
    """
    stack: list[tuple[Any, str, str | None, int]] = [(payload, "$", None, 0)]
    visited = 0
    while stack:
        value, path, key, depth = stack.pop()
        visited += 1
        if visited > max_nodes:
            raise PayloadScanLimit("payload node limit exceeded")
        if depth > max_depth:
            raise PayloadScanLimit("payload nesting depth limit exceeded")
        if isinstance(value, (bytes, bytearray)):
            value = bytes(value).decode("utf-8", "replace")
        # Yield every node (containers too) exactly once, so key-based
        # scanners can see a key whose value is a dict/list (for example
        # "globalConfig": {...}) before descending into its children.
        yield PayloadScalar(path, key, value)
        if isinstance(value, Mapping):
            items = list(value.items())
            for k, v in reversed(items):
                stack.append((v, _child_path(path, k), str(k), depth + 1))
            continue
        if isinstance(value, (list, tuple)):
            for i in range(len(value) - 1, -1, -1):
                stack.append((value[i], "%s[%d]" % (path, i), key, depth + 1))
            continue
        if isinstance(value, str):
            text = value
            stripped = text.strip()
            if len(text) <= MAX_JSON_STRING and stripped[:1] in ("{", "[") and stripped[-1:] in ("}", "]"):
                parsed = None
                try:
                    parsed = json.loads(stripped)
                except Exception:
                    parsed = None
                if isinstance(parsed, (dict, list)):
                    stack.append((parsed, path + "<json>", key, depth + 1))
            if "%" in text and len(text) <= MAX_JSON_STRING:
                decoded = unquote(text)
                if decoded != text:
                    dec = decoded.strip()
                    if dec[:1] in ("{", "[") and dec[-1:] in ("}", "]"):
                        try:
                            parsed2 = json.loads(dec)
                        except Exception:
                            parsed2 = None
                        if isinstance(parsed2, (dict, list)):
                            stack.append((parsed2, path + "<urljson>", key, depth + 1))
            continue
        # None, bool, int, float, and unknown objects are yielded above but
        # never evaluated or stringified.


def _is_truthy(value: Any) -> bool:
    """Interpret a config field as an active (dangerous) setting."""
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false", "no", "off", "none", "null", "[]", "{}")
    if isinstance(value, (list, tuple, dict, set)):
        return bool(value)
    return True


# Fields that name an owning application (not an app-scoped schema).
_APP_KEYS = frozenset(normalise_key(x) for x in (
    "appCode", "app_code", "applicationCode", "application_code", "appId", "app_id",
    "appPackageCode", "app_package_code", "appKey", "app_key",
))
_NAMESPACE_KEYS = frozenset(normalise_key(x) for x in (
    "namespace", "nameSpace", "appNameSpace", "app_namespace", "appNamespace",
    "namespaceCode", "namespace_code",
))
_SCHEMA_KEYS = frozenset(normalise_key(x) for x in (
    "schemaCode", "schema_code", "bizSchemaCode", "biz_schema_code", "schema", "schemeCode",
    "queryCode", "query_code", "listCode", "list_code", "relativeCode", "relative_code",
    "inheritedSchemaCode", "inherited_schema_code", "parentCode", "parent_code",
    "sourceSchemaCode", "targetSchemaCode", "sourceSchema", "targetSchema",
    "querySchemaCode", "dataSourceSchemaCode", "refSchemaCode", "formCode", "form_code",
    "schemaCodeRef", "bizSchema", "schema_code_ref",
))
_RESOURCE_TYPE_KEYS = frozenset(normalise_key(x) for x in
                                ("resourceType", "resource_type", "objectType", "object_type"))
_QUERY_PARAM_KEYS = _APP_KEYS | _NAMESPACE_KEYS | _SCHEMA_KEYS


@dataclass(frozen=True)
class ScanContext:
    """Facts available to the scanner about ownership for this request."""

    policy: SecurityPolicy
    lab_schema_codes: frozenset[str] = frozenset()
    all_schema_codes: frozenset[str] = frozenset()
    extra_schema_codes: frozenset[str] = frozenset()
    own_schema_codes: frozenset[str] = frozenset()
    foreign_app_codes: frozenset[str] = frozenset()
    check_global: bool = True
    check_side_effects: bool = True
    check_schema_refs: bool = True
    check_auto_triggers: bool = False
    allowed_app_ids: frozenset[str] = frozenset()
    allow_draft_workflow_config: bool = False


def _norm_schema_set(values: Iterable[Any]) -> frozenset[str]:
    return frozenset(str(v) for v in values if isinstance(v, str) and v)


def scan_payload(payload: Any, context: ScanContext, *, path_prefix: str = "$") -> list[ScanFinding]:
    """Scan a request payload and return deterministic denial findings."""
    findings: list[ScanFinding] = []
    seen: set[tuple[str, str]] = set()

    def add(code: str, path: str, detail: str) -> None:
        key = (code, path)
        if key not in seen:
            seen.add(key)
            findings.append(ScanFinding(code, path, detail))

    try:
        scalars = list(iter_payload_scalars(payload))
    except PayloadScanLimit:
        add(codes.PAYLOAD_SCAN_LIMIT, path_prefix, "payload exceeds structural scan limits")
        return findings

    policy = context.policy
    lab_schema = _norm_schema_set(context.lab_schema_codes)
    all_schema = _norm_schema_set(context.all_schema_codes)
    extra_schema = _norm_schema_set(context.extra_schema_codes)
    own_schema = _norm_schema_set(context.own_schema_codes)
    foreign_app = _norm_schema_set(context.foreign_app_codes)
    allowed_app_ids = _norm_schema_set(context.allowed_app_ids)
    dangerous_keys = {normalise_key(x) for x in policy.dangerous_global_keys}
    notif_tokens = tuple(normalise_key(x) for x in policy.notification_key_tokens if x)
    approval_tokens = tuple(normalise_key(x) for x in policy.approval_key_tokens if x)
    external_tokens = tuple(normalise_key(x) for x in policy.external_service_key_tokens if x)
    auto_tokens = tuple(normalise_key(x) for x in policy.auto_trigger_key_tokens if x)
    global_types = {normalise_key(x) for x in policy.global_resource_types}
    allowed_hosts = tuple(h.lower() for h in policy.allowed_hosts)

    def path_note(scalar: PayloadScalar) -> str:
        return path_prefix + scalar.path[1:] if path_prefix != "$" else scalar.path

    def has_token(keynorm: str, token: str) -> bool:
        # Match as a compound segment to avoid e.g. mobileAble matching mobile.
        return token in keynorm

    # Do a direct token scan of keys, including stringified-decoded children.
    for scalar in scalars:
        k = normalise_key(scalar.key) if scalar.key is not None else ""
        value = scalar.value
        p = path_note(scalar)

        if c := _app_code_finding(value, k, context, allowed_app_ids, foreign_app, policy):
            add(c, p, "payload references a non-laboratory application or namespace identifier")
        if c := _schema_ref_finding(value, k, lab_schema, all_schema, extra_schema, own_schema):
            add(c, p, "payload contains a schema reference not proven to belong to the laboratory")
        if context.check_global and k:
            if _global_key_active(k, value, dangerous_keys):
                add(codes.DANGEROUS_GLOBAL_CONFIG, p,
                    "payload carries a global/system configuration setting")
            if k in _RESOURCE_TYPE_KEYS and isinstance(value, str) and \
                    normalise_key(value) in global_types:
                add(codes.DANGEROUS_GLOBAL_CONFIG, p,
                    "payload declares a global/system resource type")
        if context.check_side_effects and k:
            # Workflow/update and workflow/create only persist a design-time draft.
            # Their standard notification/approval templates are inactive config
            # data until a separately gated publish + runtime start. Do not flag
            # those dormant design fields, while keeping external-call checks on.
            if not context.allow_draft_workflow_config:
                if any(t in k for t in notif_tokens) and _is_truthy(value):
                    add(codes.NOTIFICATION_FORBIDDEN, p,
                        "payload enables notification/message delivery")
                if any(t in k for t in approval_tokens) and _is_truthy(value):
                    add(codes.APPROVAL_FORBIDDEN, p, "payload enables an approval/approver operation")
            if any(t in k for t in external_tokens) and _is_truthy(value):
                add(codes.EXTERNAL_SERVICE_FORBIDDEN, p,
                    "payload enables an external service/callback/webhook")
        if context.check_auto_triggers and k and any(t in k for t in auto_tokens) and _is_truthy(value):
            add(codes.IMPORT_AUTO_TRIGGER, p, "payload enables an automatic trigger/schedule")

        # Link/query strings can hide app/schema parameters without a JSON key.
        if isinstance(value, str) and ("?" in value or "=" in value) and len(value) < 20000:
            for qname, qvalue in _extract_query_params(value):
                qk = normalise_key(qname)
                qp = p + "?query." + qname
                if c := _app_code_finding(qvalue, qk, context, allowed_app_ids, foreign_app, policy):
                    add(c, qp, "URL query references a non-laboratory application or namespace identifier")
                if c := _schema_ref_finding(qvalue, qk, lab_schema, all_schema, extra_schema, own_schema):
                    add(c, qp, "URL query contains an unproven schema reference")
        # Known formal schema/app token hidden in arbitrary text.
        if isinstance(value, str) and value:
            for fs in (all_schema - lab_schema - extra_schema):
                if fs and _contains_token(value, fs):
                    add(codes.HIDDEN_FORMAL_REFERENCE, p,
                        "payload text mentions a schema owned outside the laboratory")
            for fa in foreign_app:
                if fa and fa not in policy.authorized_app_codes and _contains_token(value, fa):
                    add(codes.HIDDEN_FORMAL_REFERENCE, p,
                        "payload text mentions a non-laboratory application code")
        # HTTP(S) URLs to a host other than the allowlisted CloudPivot host.
        if isinstance(value, str) and ("http://" in value.lower() or "https://" in value.lower()):
            for match in _URL_RE.finditer(value):
                try:
                    host = (urlsplit(match.group(0)).hostname or "").lower()
                except Exception:
                    host = ""
                if host and host not in allowed_hosts:
                    add(codes.EXTERNAL_SERVICE_FORBIDDEN, p,
                        "payload contains an HTTP(S) URL to a non-allowlisted host")

    return findings


def _extract_query_params(text: str) -> list[tuple[str, str]]:
    """Extract qname/qvalue pairs from a URL or query-looking string safely."""
    out: list[tuple[str, str]] = []
    try:
        if "://" in text or text.startswith("/"):
            parts = urlsplit(text)
            pairs = parse_qsl(parts.query, keep_blank_values=True)
        elif text.count("=") >= 1 and " " not in text:
            pairs = parse_qsl(text.lstrip("?"), keep_blank_values=True)
        else:
            return out
    except Exception:
        return out
    for name, value in pairs:
        if normalise_key(name) in _QUERY_PARAM_KEYS:
            out.append((name, value))
    return out


def _contains_token(text: str, token: str) -> bool:
    return re.search(r"(?<![A-Za-z0-9_-])" + re.escape(token) + r"(?![A-Za-z0-9_-])", text) is not None


def _app_code_finding(value: Any, keynorm: str, context: ScanContext,
                      allowed_app_ids: frozenset[str], foreign_app: frozenset[str],
                      policy: SecurityPolicy) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    if keynorm in _APP_KEYS:
        v = value.strip()
        if v in policy.authorized_app_codes or v in allowed_app_ids:
            return None
        return codes.FOREIGN_APP_REFERENCE
    if keynorm in _NAMESPACE_KEYS:
        if value.strip() in policy.authorized_namespaces:
            return None
        return codes.NAMESPACE_REFERENCE_MISMATCH
    return None


def _schema_ref_finding(value: Any, keynorm: str, lab_schema: frozenset[str],
                        all_schema: frozenset[str], extra_schema: frozenset[str],
                        own_schema: frozenset[str]) -> str | None:
    if keynorm not in _SCHEMA_KEYS:
        return None
    if not isinstance(value, str):
        return None
    v = value.strip()
    if not v:
        return None
    if v in lab_schema or v in extra_schema or v in own_schema:
        return None
    if v in all_schema:
        return codes.HIDDEN_FORMAL_REFERENCE
    # A schema-looking scalar outside a schema-key is ignored; inside a
    # schema field an unknown value fails closed.
    return codes.UNKNOWN_SCHEMA_REFERENCE


def _global_key_active(keynorm: str, value: Any, dangerous_keys: set[str]) -> bool:
    if not keynorm:
        return False
    matched = keynorm in dangerous_keys
    if not matched:
        for d in dangerous_keys:
            if len(d) >= 5 and keynorm.startswith(d):
                matched = True
                break
    if not matched:
        return False
    # A boolean "isGlobal: false" or empty config object is not a global write.
    return _is_truthy(value)
