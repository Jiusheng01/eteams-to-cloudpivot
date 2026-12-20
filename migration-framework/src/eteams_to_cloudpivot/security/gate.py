"""SecurityGate facade: one stable entry point for executor integration."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .audit_logger import AuditLogger
from .dependency_guard import DependencyGuard
from .import_guard import ImportGuard
from .models import GateDecision
from .policy import SecurityPolicy
from .request_guard import RequestGuard
from .resource_guard import ResourceGuard, ResourceLedger
from .scope_guard import ScopeGuard


class SecurityGate:
    """Composite facade over scope, resource, request, dependency, import guards.

    Typical use::

        gate = SecurityGate.from_policy_file()
        d = gate.check_request(
            method="POST", api="/api/api/app/bizmodels/create",
            app_code="cplab_exp_01", namespace="lab0",
            operation="write", kind="write.model.create",
            body={...}, resource={...}, ledger=ledger,
            dry_run=False, lab_only=True,
        )
        assert d.allowed

    The request descriptor may instead be one mapping; camelCase keys are
    accepted (appCode, dryRun, labOnly, currentState, ...).  For updates,
    supply currentState (fresh GET state), optional expectedRevision,
    requiredFields and preserveFields.
    """

    def __init__(self, policy: SecurityPolicy | None = None, ledger: Any = None,
                 audit_logger: AuditLogger | None = None) -> None:
        self.policy = policy or SecurityPolicy.default()
        self.scope_guard = ScopeGuard(self.policy)
        self.resource_guard = ResourceGuard(self.policy, ledger)
        self.request_guard = RequestGuard(self.policy, resource_guard=self.resource_guard,
                                          scope_guard=self.scope_guard)
        self.dependency_guard = DependencyGuard(self.policy)
        self.import_guard = ImportGuard(self.policy, resource_guard=self.resource_guard,
                                        scope_guard=self.scope_guard)
        self.audit_logger = audit_logger

    @classmethod
    def default(cls) -> "SecurityGate":
        """Return a gate using the built-in reviewed policy."""
        return cls(SecurityPolicy.default())

    @classmethod
    def from_policy_file(cls, path: str | Path | None = None, *, ledger: Any = None,
                         audit_logger: AuditLogger | None = None) -> "SecurityGate":
        """Load the (allowlist) policy JSON and return a configured gate."""
        return cls(SecurityPolicy.from_file(path), ledger=ledger, audit_logger=audit_logger)

    # --------------------------------------------------------------- delegates
    def check_scope(self, app_code: Any, namespace: Any, access: str = "write", *,
                    dry_run: bool | None = None, lab_only: bool = False) -> GateDecision:
        """Delegate to ScopeGuard.check_scope."""
        return self.scope_guard.check_scope(app_code, namespace, access,
                                             dry_run=dry_run, lab_only=lab_only)

    def validate_url(self, url: Any, **kwargs: Any) -> GateDecision:
        """Delegate to ScopeGuard.validate_url."""
        return self.scope_guard.validate_url(url, **kwargs)

    def check_resource(self, *args: Any, **kwargs: Any) -> GateDecision:
        """Delegate to ResourceGuard.check_resource."""
        return self.resource_guard.check_resource(*args, **kwargs)

    def check_request(self, request: Mapping[str, Any] | None = None,
                      **kwargs: Any) -> GateDecision:
        """Evaluate one request with all request-level checks (see RequestGuard)."""
        return self.request_guard.check_request(request, **kwargs)

    # Common alias used by executor code
    evaluate = check_request

    def check_dependencies(self, nodes: Any, **kwargs: Any) -> GateDecision:
        """Evaluate dependency graph/topology/conflicts/preconditions."""
        return self.dependency_guard.check_plan(nodes, **kwargs)

    def check_import(self, package: Any, **kwargs: Any) -> GateDecision:
        """Run isolated ZIP import preflight (see ImportGuard.check_import)."""
        return self.import_guard.check_import(package, **kwargs)

    # ------------------------------------------------------------------ audit
    def audit_decision(self, decision: GateDecision, *, caller: str,
                       request_fingerprint: str | None = None,
                       action: str | None = None,
                       extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Append a redacted decision record to the configured AuditLogger."""
        if self.audit_logger is None:
            raise RuntimeError("no AuditLogger configured for this SecurityGate")
        return self.audit_logger.append_decision(
            decision, caller=caller, request_fingerprint=request_fingerprint,
            action=action, extra=extra)

    def check_request_audited(self, request: Mapping[str, Any] | None = None,
                              *, caller: str, **kwargs: Any) -> GateDecision:
        """Evaluate a request and append its decision to the audit log."""
        decision = self.check_request(request, **kwargs)
        self.audit_decision(decision, caller=caller)
        return decision
