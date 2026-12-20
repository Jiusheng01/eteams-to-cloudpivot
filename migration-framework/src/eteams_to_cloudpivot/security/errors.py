"""Exception types for the migration security gate.

The gate normally returns GateDecision values; exceptions are reserved for
broken configuration and broken audit-log invariants (fail closed).
"""

from __future__ import annotations


class SecurityGateError(Exception):
    """Base class for errors raised by the security gate."""


class PolicyConfigurationError(SecurityGateError, ValueError):
    """A security policy is missing a mandatory control or is malformed."""


class InvalidRequestError(SecurityGateError, ValueError):
    """A request descriptor cannot be interpreted by a guard."""


class AuditLogError(SecurityGateError):
    """The audit log is missing, malformed, or its hash chain is broken."""


class ImportPackageError(SecurityGateError):
    """A ZIP/import package cannot be read safely."""


class GateDeniedError(SecurityGateError):
    """Optional exception raised by require_allowed() for a denied decision."""

    def __init__(self, decision: object):
        self.decision = decision
        codes = getattr(decision, "codes", ())
        reasons = getattr(decision, "reasons", ())
        message = "security gate denied request: %s | %s" % (
            ",".join(str(c) for c in codes) or "DENIED",
            "; ".join(str(r) for r in reasons) or "no reason recorded",
        )
        super().__init__(message)
