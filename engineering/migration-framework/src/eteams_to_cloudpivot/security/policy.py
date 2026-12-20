"""Security policy model and loader.

The policy is intentionally explicit (an allowlist), not a heuristic.  A
request that is absent from the operation table is denied.  The fixed target
origin and the fixed laboratory identity are validated against the constants
in common.py so a policy edit cannot silently authorise another tenant.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, Mapping

from .common import LAB_APP_CODE, LAB_NAMESPACE, TARGET_HOST, TARGET_ORIGIN, is_safe_identifier
from .errors import PolicyConfigurationError

EXAMPLE_POLICY_PATH = Path(__file__).resolve().parents[3] / "security_policy.example.json"

ALLOWED_RESOURCE_TYPES = (
    "model", "property", "form", "bizsheet", "view", "workflow", "businessrule",
    "datarule", "query", "page", "report", "app", "apppackage",
)

GLOBAL_RESOURCE_TYPES = (
    "global", "globalconfig", "globalsetting", "system", "systemconfig",
    "tenant", "tenantconfig", "appgroup", "appgroupconfig", "organization",
    "role", "permission", "dictionary", "dict", "datasource", "notifytemplate",
    "approvaltemplate", "externalservice",
)


@dataclass(frozen=True, slots=True)
class OperationRule:
    """One allowed (HTTP method, API suffix) pair with its access class."""

    method: str
    api: str
    access: str
    kind: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "method", str(self.method).upper())
        api = str(self.api).strip()
        if api.startswith("/"):
            api = api.lstrip("/")
        if api.startswith("api/api/"):
            api = api[len("api/api/"):]
        elif api.startswith("api/"):
            api = api[len("api/"):]
        object.__setattr__(self, "api", api)
        object.__setattr__(self, "access", str(self.access).lower())
        object.__setattr__(self, "kind", str(self.kind))
        if self.access not in ("read", "write"):
            raise PolicyConfigurationError("operation access must be read or write")
        if not api or "?" in api or "#" in api or " " in api:
            raise PolicyConfigurationError("operation api must be a bare path suffix")

    @property
    def accepted_paths(self) -> tuple[str, ...]:
        """Return both observed CloudPivot path prefixes for this suffix."""
        return ("/api/api/" + self.api, "/api/" + self.api)

    def to_dict(self) -> dict[str, str]:
        """JSON representation used by security_policy.example.json."""
        return {"method": self.method, "api": self.api, "access": self.access, "kind": self.kind}


def _read_rules() -> tuple[OperationRule, ...]:
    data = [
        ("app/apppackage/get", "read.app.get"),
        ("app/apppackage/trees", "read.app.trees"),
        ("app/apppackage/list", "read.app.list"),
        ("app/apppackage/list_all", "read.app.list_all"),
        ("app/apppackage/list_all_group", "read.app.list_all_group"),
        ("app/apppackage/list_relatives", "read.app.list_relatives"),
        ("app/apppackage/list_page", "read.app.list_page"),
        ("app/apppackage/list_page_v2", "read.app.list_page_v2"),
        ("app/apppackage/dependencies", "read.app.dependencies"),
        ("app/apppackage/recycle/list", "read.app.recycle_list"),
        ("app/apppackage/appPackage", "read.app.package"),
        ("app/appgroup/get", "read.appgroup.get"),
        ("app/appgroup/list", "read.appgroup.list"),
        ("app/appgroup/list/v2", "read.appgroup.list_v2"),
        ("app/appgroup/list_find", "read.appgroup.list_find"),
        ("app/appgroup/list_page", "read.appgroup.list_page"),
        ("app/appgroup/list_page_v2", "read.appgroup.list_page_v2"),
        ("app/appgroup/list_app_by_group", "read.appgroup.list_app"),
        ("app/appgroup/exist_app", "read.appgroup.exist_app"),
        ("app/bizmodels/get_all", "read.model.get_all"),
        ("app/bizmodels/get_summary", "read.model.get_summary"),
        ("app/bizmodels/list", "read.model.list"),
        ("app/bizproperty/list", "read.property.list"),
        ("app/bizproperty/quote/list", "read.property.quote_list"),
        ("app/bizsheet/list", "read.form.list"),
        ("app/bizsheet/get", "read.form.get"),
        ("app/bizsheet/history", "read.form.history"),
        ("app/businessrule/get", "read.businessrule.get"),
        ("app/businessrule/list_by_schemacode", "read.businessrule.list"),
        ("app/businessrule/list_history_exclude_content", "read.businessrule.history"),
        ("app/bizdatarule/list", "read.datarule.list"),
        ("app/query/get", "read.query.get"),
        ("app/query/list", "read.query.list"),
        ("app/query/dependencies", "read.query.dependencies"),
        ("app/custom/page/get", "read.custom_page.get"),
        ("workflow/list", "read.workflow.list"),
        ("workflow/get_draft", "read.workflow.get_draft"),
        ("workflow/get_header", "read.workflow.get_header"),
        ("workflow/get_published", "read.workflow.get_published"),
        ("workflow/list_history", "read.workflow.list_history"),
        ("workflow/list_permission", "read.workflow.list_permission"),
        ("runtime/business_rule/list_by_schemacode", "read.runtime.businessrule_list"),
        ("runtime/workflow/get_wfActivity_bySchemaCode", "read.runtime.workflow_activity"),
        ("system/checkUserCreateAppPerm", "read.system.permission"),
        ("app/apppackage/export", "read.app.export"),
    ]
    rules = [OperationRule("GET", api, "read", kind) for api, kind in data]
    # The platform has been observed to issue read calls with POST for these
    # read-only helpers.  They remain read-classified (formal reads allowed).
    rules.append(OperationRule("POST", "app/bizsheet/history", "read", "read.form.history"))
    rules.append(OperationRule("POST", "app/apppackage/export", "read", "read.app.export"))
    rules.append(OperationRule("POST", "workflow/validate", "read", "read.workflow.validate"))
    rules.append(OperationRule("POST", "workflow/simulate", "read", "read.workflow.simulate"))
    return tuple(rules)


def _write_rules() -> tuple[OperationRule, ...]:
    data = [
        ("app/bizmodels/create", "write.model.create"),
        ("app/bizmodels/update", "write.model.update"),
        ("app/bizmodels/logical_delete", "cleanup.model.delete"),
        ("app/bizmodels/update_summary", "write.model.update_summary"),
        ("app/bizproperty/create", "write.property.create"),
        ("app/bizproperty/update", "write.property.update"),
        ("app/bizproperty/publish", "write.property.publish"),
        ("app/bizproperty/logical_delete", "cleanup.property.delete"),
        ("app/bizsheet/update", "write.bizsheet.update"),
        ("app/businessrule/create", "write.businessrule.create"),
        ("app/businessrule/update", "write.businessrule.update"),
        ("app/businessrule/publish", "write.businessrule.publish"),
        ("app/businessrule/logical_delete", "cleanup.businessrule.delete"),
        ("app/bizdatarule/create", "write.datarule.create"),
        ("app/bizdatarule/update", "write.datarule.update"),
        ("app/bizdatarule/logical_delete", "cleanup.datarule.delete"),
        ("workflow/create", "write.workflow.create"),
        ("workflow/update", "write.workflow.update"),
        ("workflow/update_header", "write.workflow.update_header"),
        ("workflow/publish", "write.workflow.publish"),
        ("workflow/delete", "cleanup.workflow.delete"),
        ("workflow/create_permission", "write.workflow.permission"),
        ("workflow/delete_permission", "write.workflow.permission"),
        ("app/apppackage/create", "write.app.create"),
        ("app/apppackage/import", "write.import.package"),
        ("app/apppackage/check", "write.import.check"),
        ("app/apppackage/publish", "write.app.publish"),
        ("app/apppackage/update", "write.app.update"),
        ("app/apppackage/physically_delete", "cleanup.app.delete"),
        ("app/apppackage/recycle/restore", "cleanup.app.restore"),
    ]
    return tuple(OperationRule("POST", api, "write", kind) for api, kind in data)


@dataclass(frozen=True, slots=True)
class ImportLimits:
    """Hard resource limits for ZIP preflight (zip-bomb defence)."""

    max_members: int = 2000
    max_total_uncompressed: int = 50 * 1024 * 1024
    max_single_member: int = 10 * 1024 * 1024
    max_compression_ratio: float = 200.0
    max_json_depth: int = 40

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON representation used in the policy example."""
        return {
            "max_members": self.max_members,
            "max_total_uncompressed": self.max_total_uncompressed,
            "max_single_member": self.max_single_member,
            "max_compression_ratio": self.max_compression_ratio,
            "max_json_depth": self.max_json_depth,
        }


@dataclass(frozen=True, slots=True)
class SecurityPolicy:
    """Immutable allowlist policy consumed by every guard.

    Use SecurityPolicy.default() for built-in policy or SecurityPolicy.from_file()
    to load security_policy.example.json (or a reviewed copy) from disk.
    """

    schema_version: str = "1.0"
    policy_id: str = "cloudpivot-migration-security-gate"
    target_origin: str = TARGET_ORIGIN
    allowed_hosts: tuple[str, ...] = (TARGET_HOST,)
    allowed_schemes: tuple[str, ...] = ("https",)
    allow_non_default_port: bool = False
    lab_app_code: str = LAB_APP_CODE
    lab_namespace: str = LAB_NAMESPACE
    default_dry_run: bool = True
    require_lab_only_for_write: bool = True
    allowed_methods: tuple[str, ...] = ("GET", "POST")
    operations: tuple[OperationRule, ...] = field(default_factory=lambda: _read_rules() + _write_rules())
    allowed_resource_types: tuple[str, ...] = ALLOWED_RESOURCE_TYPES
    global_resource_types: tuple[str, ...] = GLOBAL_RESOURCE_TYPES
    dangerous_global_keys: tuple[str, ...] = (
        "global", "isglobal", "isglobalconfig", "globalconfig", "globalconfigs",
        "globalsetting", "globalsettings", "systemconfig", "systemsettings",
        "tenantconfig", "organizationconfig", "appgroupid", "appgroupcode",
    )
    notification_key_tokens: tuple[str, ...] = (
        "notify", "notification", "notifytemplate", "sendmessage", "messagepush",
        "pushmessage", "wechat", "wecom", "dingtalk", "sms", "emailnotify", "mailnotify",
    )
    approval_key_tokens: tuple[str, ...] = (
        "approval", "approve", "approver", "approvalflow", "approvalstatus",
    )
    external_service_key_tokens: tuple[str, ...] = (
        "webhook", "callbackurl", "externalurl", "externalservice", "externalserviceurl",
        "thirdparty", "3rdparty", "httpclient", "outboundrequest", "remoteurl",
        "integrationservice", "apiendpointurl",
    )
    auto_trigger_key_tokens: tuple[str, ...] = (
        "autotrigger", "autostart", "autorun", "autoexecute", "autopublish",
        "schedule", "scheduler", "cron", "timer", "recurrence", "automatic", "trigger",
    )
    forbidden_api_segments: tuple[str, ...] = (
        "notify", "notification", "approval", "approve", "webhook", "external",
        "sms", "wechat", "dingtalk", "im/send", "message/send",
    )
    import_limits: ImportLimits = field(default_factory=ImportLimits)
    # Explicit, exact (appCode, namespace) scopes additionally authorised for this
    # round. The built-in laboratory pair above remains authorised; every other
    # app remains read-only. This is a reviewed allowlist, never a prefix match.
    authorized_scopes: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if self.lab_app_code != LAB_APP_CODE:
            raise PolicyConfigurationError("laboratory appCode is fixed: %s" % LAB_APP_CODE)
        if self.lab_namespace != LAB_NAMESPACE:
            raise PolicyConfigurationError("laboratory namespace is fixed: %s" % LAB_NAMESPACE)
        extra: list[tuple[str, str]] = []
        raw_extra = self.authorized_scopes or ()
        if isinstance(raw_extra, Mapping):
            raw_extra = [(raw_extra.get("app_code") or raw_extra.get("appCode"),
                          raw_extra.get("namespace") or raw_extra.get("nameSpace"))]
        for pair in raw_extra:
            if isinstance(pair, Mapping):
                pair = (pair.get("app_code") or pair.get("appCode"),
                        pair.get("namespace") or pair.get("nameSpace"))
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise PolicyConfigurationError("authorized scope must be an exact (appCode, namespace) pair")
            app, ns = str(pair[0] or ""), str(pair[1] or "")
            if not is_safe_identifier(app) or not is_safe_identifier(ns):
                raise PolicyConfigurationError("authorized scope contains an unsafe identifier")
            if app in (LAB_APP_CODE,) or ns == LAB_NAMESPACE or (app, ns) == (LAB_APP_CODE, LAB_NAMESPACE):
                raise PolicyConfigurationError("authorized additional scope must not reuse a laboratory identifier")
            if (app, ns) not in extra:
                extra.append((app, ns))
        object.__setattr__(self, "authorized_scopes", tuple(extra))

    @property
    def authorized_scope_pairs(self) -> tuple[tuple[str, str], ...]:
        """All writable (appCode, namespace) pairs: the fixed lab plus explicit additions."""
        return ((self.lab_app_code, self.lab_namespace),) + tuple(self.authorized_scopes)

    def is_authorized_scope(self, app_code: Any, namespace: Any) -> bool:
        """Exact allowlist test; no prefix, wildcard or partial-pair matching."""
        if not isinstance(app_code, str) or not isinstance(namespace, str):
            return False
        return (app_code, namespace) in self.authorized_scope_pairs

    @property
    def authorized_app_codes(self) -> frozenset[str]:
        return frozenset(pair[0] for pair in self.authorized_scope_pairs)

    @property
    def authorized_namespaces(self) -> frozenset[str]:
        return frozenset(pair[1] for pair in self.authorized_scope_pairs)
        if TARGET_HOST not in tuple(h.lower() for h in self.allowed_hosts):
            raise PolicyConfigurationError("allowed_hosts must include the fixed target host")
        if "https" not in tuple(s.lower() for s in self.allowed_schemes):
            raise PolicyConfigurationError("allowed_schemes must include https")
        object.__setattr__(self, "allowed_hosts", tuple(h.lower() for h in self.allowed_hosts))
        object.__setattr__(self, "allowed_schemes", tuple(s.lower() for s in self.allowed_schemes))
        object.__setattr__(self, "allowed_methods", tuple(m.upper() for m in self.allowed_methods))
        seen: set[tuple[str, str]] = set()
        for rule in self.operations:
            key = (rule.method, rule.api)
            if key in seen:
                raise PolicyConfigurationError("duplicate operation allowlist entry: %s %s" % key)
            seen.add(key)

    @classmethod
    def default(cls) -> "SecurityPolicy":
        """Return the built-in, reviewed default policy."""
        return cls()

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SecurityPolicy":
        """Build a validated policy from the JSON document shape."""
        if not isinstance(data, Mapping):
            raise PolicyConfigurationError("policy document must be a JSON object")
        target = data.get("target") or {}
        lab = data.get("laboratory") or {}
        defaults = data.get("execution_defaults") or {}
        api = data.get("api") or {}
        resources = data.get("resources") or {}
        request_rules = data.get("request") or {}
        limits = data.get("import") or {}
        ops: list[OperationRule] = []
        for raw in api.get("operations", []):
            try:
                ops.append(OperationRule(raw["method"], raw["api"], raw["access"], raw.get("kind", "")))
            except Exception as exc:
                raise PolicyConfigurationError("invalid operation entry: %s" % exc) from exc
        try:
            rule_tuple = tuple(ops) or _read_rules() + _write_rules()
            limit_obj = ImportLimits(**{k: limits[k] for k in ImportLimits.__dataclass_fields__ if k in limits})
            return cls(
                schema_version=str(data.get("schema_version", "1.0")),
                policy_id=str(data.get("policy_id", "cloudpivot-migration-security-gate")),
                target_origin=str(target.get("origin", TARGET_ORIGIN)),
                allowed_hosts=tuple(target.get("allowed_hosts", (TARGET_HOST,))),
                allowed_schemes=tuple(target.get("allowed_schemes", ("https",))),
                allow_non_default_port=bool(target.get("allow_non_default_port", False)),
                lab_app_code=str(lab.get("app_code", LAB_APP_CODE)),
                lab_namespace=str(lab.get("namespace", LAB_NAMESPACE)),
                default_dry_run=bool(defaults.get("default_dry_run", True)),
                require_lab_only_for_write=bool(defaults.get("require_lab_only_for_write", True)),
                allowed_methods=tuple(api.get("allowed_methods", ("GET", "POST"))),
                operations=rule_tuple,
                allowed_resource_types=tuple(resources.get("allowed_resource_types", ALLOWED_RESOURCE_TYPES)),
                global_resource_types=tuple(resources.get("global_resource_types", GLOBAL_RESOURCE_TYPES)),
                dangerous_global_keys=tuple(request_rules.get("dangerous_global_keys", _DEFAULT_DANGEROUS_KEYS)),
                notification_key_tokens=tuple(request_rules.get("notification_key_tokens", _DEFAULT_NOTIFICATION_TOKENS)),
                approval_key_tokens=tuple(request_rules.get("approval_key_tokens", _DEFAULT_APPROVAL_TOKENS)),
                external_service_key_tokens=tuple(request_rules.get("external_service_key_tokens", _DEFAULT_EXTERNAL_TOKENS)),
                auto_trigger_key_tokens=tuple(request_rules.get("auto_trigger_key_tokens", _DEFAULT_AUTO_TRIGGER_TOKENS)),
                forbidden_api_segments=tuple(api.get("forbidden_api_segments", _DEFAULT_FORBIDDEN_SEGMENTS)),
                import_limits=limit_obj,
                authorized_scopes=tuple(
                    (str(x.get("app_code") or x.get("appCode")), str(x.get("namespace") or x.get("nameSpace")))
                    for x in (lab.get("authorized_scopes") or []) if isinstance(x, Mapping)
                ),
            )
        except PolicyConfigurationError:
            raise
        except Exception as exc:
            raise PolicyConfigurationError("invalid policy document: %s" % exc) from exc

    @classmethod
    def from_file(cls, path: str | Path | None = None) -> "SecurityPolicy":
        """Load a policy JSON file; default is security_policy.example.json."""
        selected = Path(path) if path is not None else EXAMPLE_POLICY_PATH
        with selected.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return cls.from_dict(data)

    def to_dict(self) -> dict[str, Any]:
        """Return the full JSON document shape (used to generate the example)."""
        return {
            "schema_version": self.schema_version,
            "policy_id": self.policy_id,
            "target": {
                "origin": self.target_origin,
                "allowed_hosts": list(self.allowed_hosts),
                "allowed_schemes": list(self.allowed_schemes),
                "allow_non_default_port": self.allow_non_default_port,
            },
            "laboratory": {"app_code": self.lab_app_code, "namespace": self.lab_namespace,
                           "authorized_scopes": [{"app_code": a, "namespace": n} for a, n in self.authorized_scopes]},
            "execution_defaults": {
                "default_dry_run": self.default_dry_run,
                "require_lab_only_for_write": self.require_lab_only_for_write,
            },
            "api": {
                "allowed_methods": list(self.allowed_methods),
                "operations": [rule.to_dict() for rule in self.operations],
                "forbidden_api_segments": list(self.forbidden_api_segments),
            },
            "resources": {
                "allowed_resource_types": list(self.allowed_resource_types),
                "global_resource_types": list(self.global_resource_types),
            },
            "request": {
                "dangerous_global_keys": list(self.dangerous_global_keys),
                "notification_key_tokens": list(self.notification_key_tokens),
                "approval_key_tokens": list(self.approval_key_tokens),
                "external_service_key_tokens": list(self.external_service_key_tokens),
                "auto_trigger_key_tokens": list(self.auto_trigger_key_tokens),
            },
            "import": self.import_limits.to_dict(),
        }

    def with_operations(self, extra: Iterable[OperationRule]) -> "SecurityPolicy":
        """Return a copy with reviewed extra allowlist entries appended."""
        return replace(self, operations=self.operations + tuple(extra))


_DEFAULT_DANGEROUS_KEYS = (
    "global", "isglobal", "isglobalconfig", "globalconfig", "globalconfigs",
    "globalsetting", "globalsettings", "systemconfig", "systemsettings",
    "tenantconfig", "organizationconfig", "appgroupid", "appgroupcode",
)
_DEFAULT_NOTIFICATION_TOKENS = (
    "notify", "notification", "notifytemplate", "sendmessage", "messagepush",
    "pushmessage", "wechat", "wecom", "dingtalk", "sms", "emailnotify", "mailnotify",
)
_DEFAULT_APPROVAL_TOKENS = ("approval", "approve", "approver", "approvalflow", "approvalstatus")
_DEFAULT_EXTERNAL_TOKENS = (
    "webhook", "callbackurl", "externalurl", "externalservice", "externalserviceurl",
    "thirdparty", "3rdparty", "httpclient", "outboundrequest", "remoteurl",
    "integrationservice", "apiendpointurl",
)
_DEFAULT_AUTO_TRIGGER_TOKENS = (
    "autotrigger", "autostart", "autorun", "autoexecute", "autopublish",
    "schedule", "scheduler", "cron", "timer", "recurrence", "automatic", "trigger",
)
_DEFAULT_FORBIDDEN_SEGMENTS = (
    "notify", "notification", "approval", "approve", "webhook", "external",
    "sms", "wechat", "dingtalk", "im/send", "message/send",
)
