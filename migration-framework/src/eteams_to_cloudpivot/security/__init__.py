"""Security gate public API for the eteams-to-CloudPivot migration framework.

Stable entry points:
  SecurityGate          composite facade (check_request, check_import,
                        check_dependencies, check_scope, audit_decision)
  ScopeGuard            target URL + laboratory/formal read-write scope
  ResourceGuard         exact ledger ownership proof
  RequestGuard          API allowlist, payload scan, hydration, schema hook
  DependencyGuard       closure/topology/cycle/conflict/preconditions
  ImportGuard           isolated ZIP/app-package preflight
  SecretRedactor        recursive credential redaction
  AuditLogger           append-only hash-chained JSONL audit trail
  GateDecision          unified allowed/reasons/codes/checks result

All guards return GateDecision and fail closed.  No network call is made by
any module in this package.
"""

from .audit_logger import AuditLogger, AuditVerifyResult, GENESIS_HASH, verify_audit_chain
from .dependency_guard import DependencyGuard
from .errors import (AuditLogError, GateDeniedError, ImportPackageError,
                     InvalidRequestError, PolicyConfigurationError, SecurityGateError)
from .gate import SecurityGate
from .import_guard import ImportGuard
from .models import CheckResult, DecisionBuilder, GateDecision
from .policy import OperationRule, SecurityPolicy
from .request_guard import RequestGuard, fingerprint_request, normalize_request_descriptor
from .resource_guard import ResourceGuard, ResourceLedger, ResourceRecord
from .scope_guard import CliScopeOptions, ScopeGuard, ScopeInfo, parse_cli_scope
from .secret_redactor import SecretRedactor, redact, redact_payload, redact_text
from . import codes

__all__ = [
    "SecurityGate", "SecurityPolicy", "OperationRule", "GateDecision", "CheckResult",
    "DecisionBuilder", "ScopeGuard", "ScopeInfo", "CliScopeOptions", "parse_cli_scope",
    "ResourceGuard", "ResourceRecord", "ResourceLedger", "RequestGuard",
    "fingerprint_request", "normalize_request_descriptor", "DependencyGuard", "ImportGuard",
    "SecretRedactor", "redact", "redact_text", "redact_payload", "AuditLogger",
    "AuditVerifyResult", "verify_audit_chain", "GENESIS_HASH", "codes",
    "SecurityGateError", "PolicyConfigurationError", "InvalidRequestError", "AuditLogError",
    "ImportPackageError", "GateDeniedError",
]
