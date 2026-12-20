"""Recursive secret redaction for logs, decisions and evidence.

Key-based redaction covers Authorization/Cookie/token/password/secret and
Chinese equivalents; free-text patterns cover bearer tokens, JWTs, credential
assignments, phone numbers, Chinese ID numbers and email addresses.  The
structure (mapping keys, list lengths, scalar presence) is preserved.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

from .common import normalise_key

DEFAULT_PLACEHOLDER = "[REDACTED]"

_SECRET_KEY_TOKENS = (
    "authorization", "cookie", "setcookie", "token", "accesstoken", "refreshtoken",
    "idtoken", "authtoken", "bearertoken", "password", "passwd", "passphrase",
    "secret", "clientsecret", "apikey", "accesskey", "secretkey", "privatekey",
    "credential", "credentials", "sessionid", "sessionkey", "jwt", "bearer",
    "密码", "口令", "令牌", "凭据", "密钥",
)
_PHONE_KEY_ENDINGS = ("phone", "phonenumber", "mobile", "mobilephone", "mobilenumber",
                      "telephone", "tel", "telno", "手机号", "手机号码", "手机", "电话")
_ID_KEY_TOKENS = ("idcard", "idcardnumber", "idnumber", "identitycard", "identitynumber",
                  "nationalid", "nationalidnumber", "citizenid", "idno", "身份证", "身份证号", "证件号")
_EMAIL_KEY_ENDINGS = ("email", "emailaddress", "mail")

_BEARER_RE = re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{4,}")
_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}")
_ASSIGN_RE = re.compile(
    r"(?i)([\"']?(?:authorization|cookie|set-cookie|access_token|refresh_token|id_token|"
    r"token|password|passwd|pwd|secret|api[_-]?key|session[_-]?id|credential)[\"']?"
    r"\s*[:=]\s*)([\"']?)([^\s,;'\"}\]]+)\2"
)
_QUERY_SECRET_RE = re.compile(
    r"(?i)([?&](?:access_token|refresh_token|id_token|token|password|passwd|secret|api[_-]?key)=)"
    r"([^&#\s]+)"
)
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
_ID18_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
_EMAIL_RE = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?![A-Za-z0-9._%+-])")


def is_sensitive_key(key: Any) -> bool:
    """Return True when a field name conventionally carries a secret."""
    if key is None:
        return False
    norm = normalise_key(key)
    if not norm:
        return False
    if norm in ("author", "authors", "tokenizer"):
        return False
    if any(tok in norm for tok in _SECRET_KEY_TOKENS):
        return True
    if norm in _PHONE_KEY_ENDINGS or norm.endswith(_PHONE_KEY_ENDINGS):
        return True
    if any(tok in norm for tok in _ID_KEY_TOKENS):
        return True
    if norm in _EMAIL_KEY_ENDINGS or norm.endswith(_EMAIL_KEY_ENDINGS):
        return True
    return False


class SecretRedactor:
    """Configurable recursive redactor; the default placeholder is safe for logs."""

    def __init__(self, placeholder: str = DEFAULT_PLACEHOLDER) -> None:
        self.placeholder = placeholder

    def redact_text(self, text: str) -> str:
        """Redact credential patterns embedded in free-form text."""
        if not isinstance(text, str) or not text:
            return text
        text = _BEARER_RE.sub(lambda m: m.group(1) + " " + self.placeholder, text)
        text = _JWT_RE.sub(self.placeholder, text)
        text = _ASSIGN_RE.sub(lambda m: m.group(1) + m.group(2) + self.placeholder + m.group(2), text)
        text = _QUERY_SECRET_RE.sub(lambda m: m.group(1) + self.placeholder, text)
        text = _PHONE_RE.sub("[REDACTED_PHONE]", text)
        text = _ID18_RE.sub("[REDACTED_ID]", text)
        text = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
        return text

    def redact(self, value: Any, *, key: Any = None, _depth: int = 0) -> Any:
        """Recursively return a redacted copy of value, preserving structure."""
        if _depth > 120:
            return self.placeholder
        if is_sensitive_key(key):
            if value is None:
                return None
            return self.placeholder
        if isinstance(value, Mapping):
            return {k: self.redact(v, key=k, _depth=_depth + 1) for k, v in value.items()}
        if isinstance(value, list):
            return [self.redact(v, key=key, _depth=_depth + 1) for v in value]
        if isinstance(value, tuple):
            return tuple(self.redact(v, key=key, _depth=_depth + 1) for v in value)
        if isinstance(value, (bytes, bytearray, memoryview)):
            return self.placeholder
        if isinstance(value, str):
            return self.redact_text(value)
        return value


_DEFAULT_REDACTOR = SecretRedactor()


def redact(value: Any, *, key: Any = None) -> Any:
    """Module-level convenience: recursively redact a JSON-like value."""
    return _DEFAULT_REDACTOR.redact(value, key=key)


def redact_text(text: str) -> str:
    """Module-level convenience: redact credential patterns in text."""
    return _DEFAULT_REDACTOR.redact_text(text)


def redact_payload(value: Any) -> Any:
    """Alias for redact used by evidence writers."""
    return _DEFAULT_REDACTOR.redact(value)
