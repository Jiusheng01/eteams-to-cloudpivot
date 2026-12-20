"""Unified decision model for every migration security guard.

All guards return a GateDecision.  A denial is always fail-closed: allowed is
False and at least one stable code plus a human-readable reason is present.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

from .common import canonical_json, dedupe


def _as_tuple(value: Any) -> tuple[Any, ...]:
    """Accept a single string / tuple / list and return a tuple."""
    if value is None:
        return ()
    if isinstance(value, (str, bytes)):
        return (value.decode("utf-8", "replace") if isinstance(value, bytes) else value,)
    try:
        return tuple(value)
    except TypeError:
        return (value,)


@dataclass(frozen=True)
class CheckResult:
    """One named security check and its verdict."""

    name: str
    passed: bool
    code: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation."""
        return {
            "name": self.name,
            "passed": bool(self.passed),
            "code": self.code,
            "detail": self.detail,
        }

    @classmethod
    def from_obj(cls, obj: Any) -> "CheckResult":
        """Construct a check from another check or a plain mapping."""
        if isinstance(obj, cls):
            return obj
        if isinstance(obj, Mapping):
            return cls(
                name=str(obj.get("name", "unnamed")),
                passed=bool(obj.get("passed", False)),
                code=str(obj.get("code", "") or ""),
                detail=str(obj.get("detail", "") or ""),
            )
        raise TypeError("check must be CheckResult or mapping")


@dataclass(frozen=True)
class GateDecision:
    """The single decision type returned by all security gates.

    Attributes:
        allowed: True only when every required check passed.
        reasons: Deduplicated human-readable explanations (denial first).
        codes: Stable machine-readable denial codes.
        checks: Ordered individual check results.
        operation: Optional action label (for example write.model.create).
        request_fingerprint: SHA-256 of the canonical request descriptor.
        metadata: Optional JSON-safe supplementary data (topological order,
            conflict lists, import report, and so on).  Never put credentials
            in metadata; use SecretRedactor before persisting anything.
    """

    allowed: bool
    reasons: tuple[str, ...] = ()
    codes: tuple[str, ...] = ()
    checks: tuple[CheckResult, ...] = ()
    operation: str = ""
    request_fingerprint: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "allowed", bool(self.allowed))
        object.__setattr__(self, "reasons", tuple(str(x) for x in _as_tuple(self.reasons)))
        object.__setattr__(self, "codes", tuple(str(x) for x in _as_tuple(self.codes)))
        object.__setattr__(self, "checks", tuple(CheckResult.from_obj(c) for c in _as_tuple(self.checks)))
        object.__setattr__(self, "operation", str(self.operation or ""))
        object.__setattr__(self, "request_fingerprint", str(self.request_fingerprint or ""))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    def __bool__(self) -> bool:
        """Allow if decision: as a terse allow check."""
        return self.allowed

    @property
    def denied(self) -> bool:
        """Inverse of allowed, for readability at call sites."""
        return not self.allowed

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe dictionary suitable for reports or audit records."""
        import json

        # Round-tripping through canonical_json turns tuples and mapping
        # subclasses into ordinary JSON values while proving serialisability.
        metadata = json.loads(canonical_json(self.metadata))
        return {
            "allowed": bool(self.allowed),
            "reasons": list(self.reasons),
            "codes": list(self.codes),
            "checks": [c.to_dict() for c in self.checks],
            "operation": self.operation,
            "request_fingerprint": self.request_fingerprint,
            "metadata": metadata,
        }

    @classmethod
    def allow(
        cls,
        reasons: Iterable[str] = (),
        *,
        codes: Iterable[str] = (),
        checks: Iterable[Any] = (),
        operation: str = "",
        request_fingerprint: str = "",
        metadata: Mapping[str, Any] | None = None,
    ) -> "GateDecision":
        """Create an allow decision (an explicit reason is filled in if empty)."""
        reasons_t = tuple(str(x) for x in _as_tuple(reasons))
        if not reasons_t:
            reasons_t = ("all required security checks passed",)
        return cls(True, reasons_t, codes, tuple(CheckResult.from_obj(c) for c in _as_tuple(checks)),
                   operation, request_fingerprint, dict(metadata or {}))

    @classmethod
    def deny(
        cls,
        reasons: Iterable[str] | str | None = None,
        codes: Iterable[str] | str | None = None,
        checks: Iterable[Any] = (),
        *,
        operation: str = "",
        request_fingerprint: str = "",
        metadata: Mapping[str, Any] | None = None,
    ) -> "GateDecision":
        """Create a denial decision.  A default reason is added when absent."""
        reasons_t = tuple(str(x) for x in _as_tuple(reasons))
        codes_t = tuple(str(x) for x in _as_tuple(codes))
        if not codes_t:
            codes_t = ("DENIED",)
        if not reasons_t:
            reasons_t = ("security gate denied the operation",)
        return cls(False, reasons_t, codes_t, tuple(CheckResult.from_obj(c) for c in _as_tuple(checks)),
                   operation, request_fingerprint, dict(metadata or {}))

    def require_allowed(self) -> "GateDecision":
        """Raise GateDeniedError when denied, otherwise return self."""
        if not self.allowed:
            from .errors import GateDeniedError

            raise GateDeniedError(self)
        return self

    @classmethod
    def combine(
        cls,
        decisions: Iterable["GateDecision"],
        *,
        operation: str = "",
        request_fingerprint: str = "",
        metadata: Mapping[str, Any] | None = None,
    ) -> "GateDecision":
        """AND several decisions into one, preserving all checks and reasons."""
        decisions_l = list(decisions)
        if not decisions_l:
            return cls.deny(["no security checks were executed"], ["NO_CHECKS_EXECUTED"],
                            operation=operation, request_fingerprint=request_fingerprint)
        checks: list[CheckResult] = []
        reasons: list[str] = []
        codes: list[str] = []
        for index, decision in enumerate(decisions_l):
            if not isinstance(decision, GateDecision):
                raise TypeError("combine expects GateDecision values")
            checks.extend(decision.checks)
            reasons.extend(decision.reasons)
            codes.extend(decision.codes)
            if not decision.allowed and not decision.checks:
                # Keep a synthetic check so a denial can never be silently lost
                # when consumers only look at check results.
                checks.append(CheckResult("decision_%d" % index, False,
                                           decision.codes[0] if decision.codes else "DENIED",
                                           decision.reasons[0] if decision.reasons else "denied"))
        allowed = all(d.allowed for d in decisions_l)
        reasons_t = dedupe(reasons)
        codes_t = dedupe(codes)
        if allowed and not reasons_t:
            reasons_t = ("all component decisions allowed",)
        if not allowed and not reasons_t:
            reasons_t = ("security gate denied the operation",)
        merged_meta = dict(metadata or {})
        merged_meta.setdefault("component_decisions", len(decisions_l))
        return cls(allowed, reasons_t, codes_t, checks,
                   operation or next((d.operation for d in decisions_l if d.operation), ""),
                   request_fingerprint or next((d.request_fingerprint for d in decisions_l if d.request_fingerprint), ""),
                   merged_meta)


class DecisionBuilder:
    """Small mutable accumulator that turns named checks into a GateDecision."""

    def __init__(self, operation: str = "", request_fingerprint: str = "") -> None:
        self.operation = operation
        self.request_fingerprint = request_fingerprint
        self.checks: list[CheckResult] = []
        self.metadata: dict[str, Any] = {}

    def check(self, name: str, passed: bool, *, code: str = "", detail: str = "") -> bool:
        """Append a check result and return its boolean verdict."""
        passed = bool(passed)
        self.checks.append(CheckResult(name=str(name), passed=passed,
                                       code=("" if passed else str(code or "DENIED")),
                                       detail=str(detail)))
        return passed

    def fail(self, name: str, code: str, detail: str) -> None:
        """Append a failed check."""
        self.check(name, False, code=code, detail=detail)

    def ok(self, name: str, detail: str = "") -> None:
        """Append a passed check."""
        self.check(name, True, detail=detail)

    def meta(self, key: str, value: Any) -> None:
        """Store JSON-safe supplementary information on the final decision."""
        self.metadata[key] = value

    def build(self, *, success_reason: str | None = None) -> GateDecision:
        """Return an immutable GateDecision reflecting collected checks."""
        failed = [c for c in self.checks if not c.passed]
        codes = dedupe(c.code for c in failed if c.code)
        reasons = dedupe(c.detail for c in failed if c.detail)
        if failed and not reasons:
            reasons = ("security check failed: " + ", ".join(c.name for c in failed),)
        if not failed:
            reasons = (success_reason or ("all %d security checks passed" % len(self.checks)),)
        allowed = not failed
        return GateDecision(allowed, reasons, tuple(codes), tuple(self.checks),
                            self.operation, self.request_fingerprint, dict(self.metadata))
