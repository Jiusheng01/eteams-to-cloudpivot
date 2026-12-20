"""Typed errors for the deterministic eteams -> CloudPivot layout pipeline.

Both errors subclass :class:`ValueError` so callers that already treat invalid
source documents as value errors keep working.  ``errors`` carries structured
machine-readable entries (``{"code", "message", ...}``) so a failed run still
explains exactly which source node / target control broke the contract.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping


class LayoutError(ValueError):
    """Base class for all layout extraction / compilation failures."""

    def __init__(
        self,
        message: str,
        *,
        errors: Iterable[Mapping[str, Any]] | None = None,
        warnings: Iterable[Mapping[str, Any]] | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.errors: list[dict[str, Any]] = [dict(e) for e in (errors or [])]
        self.warnings: list[dict[str, Any]] = [dict(w) for w in (warnings or [])]
        self.code = code


class LayoutExtractionError(LayoutError):
    """The source document cannot be parsed as a layout tree at all."""


class LayoutCompileError(LayoutError):
    """The source tree cannot be represented losslessly in the target layout."""


def make_issue(
    code: str,
    message: str,
    *,
    severity: str = "error",
    node_id: str | None = None,
    path: str | None = None,
    source_resource_id: str | None = None,
    detail: Mapping[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    """Build one deterministic validation issue record.

    Extra keyword arguments (e.g. ``targetCode``) are copied onto the issue
    record as-is so diagnostics can carry the failing code/source id.
    """
    issue: dict[str, Any] = {"code": code, "severity": severity, "message": message}
    if node_id is not None:
        issue["nodeId"] = node_id
    if path is not None:
        issue["path"] = path
    if source_resource_id is not None:
        issue["sourceResourceId"] = source_resource_id
    if detail:
        issue["detail"] = dict(detail)
    for key, value in extra.items():
        issue[key] = value
    return issue
