"""Target-origin, laboratory scope, and CLI dry-run helpers.

Only https://cloudpivot.example.invalid is a valid target.  The single long-lived
authorised laboratory is appCode=cplab_exp_01 with namespace=lab0.  All other
applications are classified formal (read-only).  CLI execution stays dry-run
by default; --lab-only is a narrowing flag and does not by itself enable a
write.  A write needs both explicit execution (dry_run=False) and lab_only.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from typing import Any, Sequence
from urllib.parse import urlsplit, urlunsplit

from . import codes
from .common import is_safe_identifier
from .models import DecisionBuilder, GateDecision
from .policy import SecurityPolicy

_SAFE_PATH_RE = re.compile(r"^[A-Za-z0-9_.\-/]+$")
_CONTROL_RE = re.compile(r"[\x00-\x20\x7f]")

_READ_ALIASES = frozenset({"read", "get", "list", "query", "view", "download", "export"})
_WRITE_ALIASES = frozenset({
    "write", "create", "update", "save", "import", "publish", "delete", "cleanup",
    "apply", "submit", "restore", "execute",
})


def normalise_access(value: Any) -> str | None:
    """Map caller vocabulary to the policy's read/write access class.

    Returns None for empty/invalid values so callers can fail closed.
    """
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in _READ_ALIASES:
        return "read"
    if text in _WRITE_ALIASES:
        return "write"
    return None


@dataclass(frozen=True)
class ScopeInfo:
    """Classification of an (appCode, namespace) pair.

    scope is "lab", "formal" (any syntactically valid non-lab pair), or
    "unknown" (invalid/missing).  writable is True only for the laboratory.
    """

    app_code: str | None
    namespace: str | None
    scope: str
    writable: bool


class ScopeGuard:
    """Validate target URLs and decide whether a scope may be written."""

    def __init__(self, policy: SecurityPolicy | None = None) -> None:
        self.policy = policy or SecurityPolicy.default()

    # ------------------------------------------------------------------ URLs
    def validate_url(self, url: Any, *, require_api_path: bool = True,
                     allow_fragment: bool = False) -> GateDecision:
        """Validate an absolute URL against the fixed target origin.

        Rejects non-https schemes, subdomains, lookalike hosts, userinfo,
        unexpected ports, fragments, backslashes, whitespace/control chars,
        path traversal/dot segments, encoded path separators and non-/api/
        paths.  Query strings are allowed but are scanned separately by the
        request guard.
        """
        b = DecisionBuilder(operation="scope.validate_url")
        if not isinstance(url, str) or not url:
            b.fail("url_shape", codes.URL_INVALID, "target URL is missing or not a string")
            return b.build()
        if _CONTROL_RE.search(url) or url != url.strip():
            b.fail("url_characters", codes.URL_UNSAFE_CHARACTERS,
                   "target URL contains whitespace, control characters, or surrounding space")
            return b.build()
        if "\\" in url:
            b.fail("url_backslash", codes.URL_UNSAFE_CHARACTERS,
                   "target URL must not contain backslashes")
            return b.build()
        try:
            parsed = urlsplit(url)
        except Exception:
            b.fail("url_parse", codes.URL_INVALID, "target URL cannot be parsed")
            return b.build()
        scheme = (parsed.scheme or "").lower()
        if scheme not in tuple(self.policy.allowed_schemes):
            b.fail("url_scheme", codes.URL_SCHEME_FORBIDDEN,
                   "target URL must use an allowed scheme (https)")
            return b.build()
        if not parsed.netloc:
            b.fail("url_host_missing", codes.URL_INVALID, "target URL has no host")
            return b.build()
        if "@" in parsed.netloc or parsed.username is not None or parsed.password is not None:
            b.fail("url_credentials", codes.URL_CREDENTIALS_FORBIDDEN,
                   "target URL must not carry userinfo or credentials")
            return b.build()
        if "%" in parsed.netloc:
            b.fail("url_host_encoding", codes.URL_HOST_NOT_ALLOWED,
                   "percent-encoded host names are not accepted")
            return b.build()
        try:
            host = (parsed.hostname or "").lower()
            port = parsed.port
        except ValueError:
            b.fail("url_port", codes.URL_PORT_FORBIDDEN, "target URL has an invalid port")
            return b.build()
        if host not in tuple(self.policy.allowed_hosts):
            b.fail("url_host", codes.URL_HOST_NOT_ALLOWED,
                   "target URL host is not the allowlisted CloudPivot host")
            return b.build()
        if port is not None and (not self.policy.allow_non_default_port or port != 443):
            b.fail("url_port", codes.URL_PORT_FORBIDDEN,
                   "target URL must use the default https port")
            return b.build()
        if parsed.fragment and not allow_fragment:
            b.fail("url_fragment", codes.URL_FRAGMENT_FORBIDDEN,
                   "target URL fragments are not allowed")
            return b.build()
        path = parsed.path or ""
        if require_api_path and not path.startswith("/api/"):
            b.fail("url_api_path", codes.URL_API_PATH_REQUIRED,
                   "target URL path must start with /api/")
            return b.build()
        if not path.startswith("/") or "//" in path or len(path) < 2:
            b.fail("url_path", codes.URL_PATH_INVALID, "target URL path is malformed")
            return b.build()
        if not _SAFE_PATH_RE.fullmatch(path) or "%" in path:
            b.fail("url_path", codes.URL_PATH_INVALID,
                   "target URL path contains unsafe or encoded characters")
            return b.build()
        segments = path.split("/")[1:]
        if any(seg in (".", "..") for seg in segments):
            b.fail("url_path", codes.URL_PATH_INVALID,
                   "target URL path must not contain dot segments")
            return b.build()
        normalized = urlunsplit((scheme, host, path, parsed.query, ""))
        b.meta("normalised_url", normalized)
        b.meta("host", host)
        b.meta("path", path)
        b.ok("url_target", "target URL matches the allowlisted origin and API path policy")
        return b.build(success_reason="target URL is the allowlisted CloudPivot origin")

    # Alias used by callers that prefer the explicit name.
    validate_target_url = validate_url

    def is_allowed_url(self, url: Any, *, require_api_path: bool = True) -> bool:
        """Boolean convenience wrapper for validate_url()."""
        return self.validate_url(url, require_api_path=require_api_path).allowed

    # ----------------------------------------------------------------- scope
    def classify_scope(self, app_code: Any, namespace: Any) -> ScopeInfo:
        """Classify an app/namespace pair; invalid or partial input is unknown."""
        app_ok = is_safe_identifier(app_code)
        ns_ok = is_safe_identifier(namespace)
        if not app_ok or not ns_ok:
            return ScopeInfo(app_code if app_ok else None, namespace if ns_ok else None,
                             "unknown", False)
        if self.policy.is_authorized_scope(app_code, namespace):
            return ScopeInfo(app_code, namespace, "lab", True)
        return ScopeInfo(app_code, namespace, "formal", False)

    def check_scope(self, app_code: Any, namespace: Any, access: str = "write", *,
                    dry_run: bool | None = None, lab_only: bool = False) -> GateDecision:
        """Allow reads on formal apps; allow writes only in the authorised lab.

        Args:
            app_code: target application code from the request/app mapping.
            namespace: target application namespace.
            access: "read"-like or "write"-like operation vocabulary.
            dry_run: None uses policy default_dry_run (fail-safe true).
            lab_only: must be True for a lab write (CLI --lab-only / explicit).
        """
        b = DecisionBuilder(operation="scope." + (normalise_access(access) or "invalid"))
        cls = normalise_access(access)
        if cls is None:
            b.fail("operation_class", codes.OPERATION_INVALID,
                   "operation access is not a recognised read or write value")
            return b.build()
        b.meta("scope", self.classify_scope(app_code, namespace).scope)
        if not is_safe_identifier(app_code):
            b.fail("app_code", codes.INVALID_APP_CODE, "appCode is missing or not a safe identifier")
            return b.build()
        if not is_safe_identifier(namespace):
            b.fail("namespace", codes.INVALID_NAMESPACE, "namespace is missing or not a safe identifier")
            return b.build()

        info = self.classify_scope(app_code, namespace)
        if info.scope == "lab":
            b.ok("lab_scope", "target is the authorised laboratory application/namespace")
            if cls == "write":
                if self.policy.require_lab_only_for_write and not lab_only:
                    b.fail("lab_only", codes.LAB_ONLY_REQUIRED,
                           "writes require explicit --lab-only / lab_only=True")
                effective_dry_run = self.policy.default_dry_run if dry_run is None else bool(dry_run)
                if effective_dry_run:
                    b.fail("dry_run", codes.DRY_RUN_WRITE_BLOCKED,
                           "dry-run is active; a write requires explicit dry_run=False execution mode")
            return b.build(success_reason="operation is within the authorised laboratory scope")

        if cls == "read":
            b.ok("formal_read_only", "non-laboratory application is readable (formal apps are read-only)")
            return b.build(success_reason="read is allowed on a known non-laboratory application")

        # Any write outside the single laboratory is denied.
        if info.scope == "formal":
            if app_code in self.policy.authorized_app_codes or namespace in self.policy.authorized_namespaces:
                b.fail("scope_pair", codes.SCOPE_NAMESPACE_MISMATCH,
                       "appCode and namespace do not form an exactly authorised pair")
            b.fail("formal_read_only", codes.FORMAL_SCOPE_READ_ONLY,
                   "non-laboratory applications are read-only; write is denied")
            # This is also a cross-application write attempt (even if the
            # caller labelled it as a lab write).
            b.fail("cross_app", codes.CROSS_APP_DENIED,
                   "write target is outside the single authorised application")
            return b.build()
        b.fail("scope_unknown", codes.SCOPE_UNKNOWN,
               "application ownership scope is unknown; default deny")
        return b.build()

    def check_scope_for_cli(self, argv: Sequence[str] | None, app_code: Any,
                            namespace: Any, access: str = "write") -> GateDecision:
        """Convenience: derive dry-run/lab-only from argv then call check_scope."""
        opts = parse_cli_scope(argv, default_dry_run=self.policy.default_dry_run)
        if opts.errors:
            return GateDecision.deny(list(opts.errors), [codes.OPERATION_INVALID],
                                     operation="scope.cli")
        return self.check_scope(app_code, namespace, access,
                                dry_run=opts.dry_run, lab_only=opts.lab_only)


@dataclass(frozen=True)
class CliScopeOptions:
    """Result of parsing the security-relevant CLI flags."""

    dry_run: bool
    lab_only: bool
    errors: tuple[str, ...] = ()
    explicit_dry_run: bool = False
    explicit_execute: bool = False
    lab_only_from_cli: bool = False

    def as_kwargs(self) -> dict[str, bool]:
        """Keyword arguments accepted by ScopeGuard.check_scope / RequestGuard."""
        return {"dry_run": self.dry_run, "lab_only": self.lab_only}


def parse_cli_scope(argv: Sequence[str] | None = None, *,
                    default_dry_run: bool = True) -> CliScopeOptions:
    """Parse --dry-run / --execute / --lab-only without argparse side effects.

    Default is dry-run.  --lab-only is a narrowing restriction and never by
    itself enables execution: use --execute --lab-only to request a permitted
    laboratory write.  --dry-run and --execute together is an error (fail
    closed to dry-run).  Unknown flags are ignored (other CLI parsers own them).
    """
    tokens = list(sys.argv[1:] if argv is None else argv)
    wants_dry = "--dry-run" in tokens
    wants_exec = any(t in tokens for t in ("--execute", "--apply", "--no-dry-run"))
    lab_only = "--lab-only" in tokens
    errors: list[str] = []
    if wants_dry and wants_exec:
        errors.append("--dry-run and --execute are mutually exclusive; refusing execution")
    if wants_exec and not lab_only:
        # Not an error: reads are still allowed; a write decision will encode
        # this via LAB_ONLY_REQUIRED from ScopeGuard.  Record an explicit hint.
        pass
    if wants_dry or (not wants_exec and default_dry_run):
        dry_run = True
    else:
        dry_run = False
    return CliScopeOptions(dry_run=dry_run, lab_only=lab_only, errors=tuple(errors),
                           explicit_dry_run=wants_dry, explicit_execute=wants_exec,
                           lab_only_from_cli=lab_only)
