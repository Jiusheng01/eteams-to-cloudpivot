"""v3 Source IR envelope primitives (single source of truth for common fields).

Every Source IR core object, regardless of type, carries the same eleven-field
envelope: schemaVersion, sourcePlatform, sourceVersion, resourceId, resourceCode,
name, dependencies, originalEvidence, normalizationStatus, unsupportedProperties
and validationStatus (plus an open extensions object and an objectType discriminator).

The envelope is intentionally source-neutral for the migration layer: it never
assumes CloudPivot field types. Target mapping lives outside this package.
"""
from __future__ import annotations

import copy
from typing import Any

SCHEMA_VERSION = "3.0.0"
SOURCE_PLATFORM = "eteams"
DEFAULT_SOURCE_VERSION = "1.0"

VALIDATION_LEVELS = (
    "static_verified",
    "sample_verified",
    "save_verified",
    "export_verified",
    "import_verified",
    "runtime_verified",
    "needs_dependency",
    "not_verified",
)

# This module only ever emits levels justified by captured source evidence.
SOURCE_VALIDATION_LEVELS = ("sample_verified", "static_verified", "needs_dependency", "not_verified")

NORMALIZATION_STATUSES = ("normalized", "partial", "not_modelled", "excluded")

OBJECT_TYPES = (
    "ApplicationIR",
    "DataModelIR",
    "FieldIR",
    "FormIR",
    "ControlIR",
    "ControlPropertyIR",
    "LayoutIR",
    "SubtableIR",
    "RelatedPanelIR",
    "RelationIR",
    "FormulaIR",
    "WorkflowIR",
    "WorkflowNodeIR",
    "WorkflowEdgeIR",
    "PermissionIR",
    "ViewIR",
    "BusinessRuleIR",
    "DataRuleIR",
    "ActionIR",
    "DependencyIR",
    "MigrationPlanIR",
)

RESOLUTION_STATUSES = ("resolved", "unresolved", "deleted_excluded", "not_applicable", "external")

BASIS_DEFAULT = (
    "Derived deterministically from captured read-only eteams source evidence; "
    "source-structure level only, not target-platform save/export/import/runtime verified."
)


def evidence(path: str, pointer: str | None = None, kind: str = "normalized", note: str | None = None) -> dict:
    """Build an EvidenceRef object. Paths are workspace-relative or absolute."""
    out: dict[str, Any] = {"path": path, "pointer": pointer, "kind": kind}
    if note:
        out["note"] = note
    return out


def dependency_ref(
    target_resource_id: str,
    relation_type: str,
    resolution_status: str = "resolved",
    *,
    target_name: str | None = None,
    target_resource_type: str | None = None,
    evidence_path: str | None = None,
    detail: dict | None = None,
) -> dict:
    """Build a DependencyRef used inside an object's dependencies array."""
    out: dict[str, Any] = {
        "targetResourceId": target_resource_id,
        "relationType": relation_type,
        "resolutionStatus": resolution_status,
    }
    if target_name is not None:
        out["targetName"] = target_name
    if target_resource_type is not None:
        out["targetResourceType"] = target_resource_type
    if evidence_path is not None:
        out["evidencePath"] = evidence_path
    if detail:
        out["detail"] = detail
    return out


def validation_status(
    level: str = "sample_verified",
    *,
    is_modelled: bool = True,
    basis: str | None = None,
    checks: list[dict] | None = None,
) -> dict:
    out: dict[str, Any] = {
        "level": level,
        "isModelled": bool(is_modelled),
        "basis": basis or BASIS_DEFAULT,
    }
    if checks:
        out["checks"] = checks
    return out


def unspecified(prop: str, reason: str, **extra: Any) -> dict:
    out = {"property": prop, "reason": reason}
    out.update(extra)
    return out


def envelope(
    object_type: str,
    *,
    resource_id: str,
    resource_code: str | None = None,
    name: str | None = None,
    dependencies: list[dict] | None = None,
    original_evidence: list[dict],
    normalization_status: str = "normalized",
    unsupported_properties: list[dict] | None = None,
    validation_level: str = "sample_verified",
    is_modelled: bool = True,
    basis: str | None = None,
    source_version: str = DEFAULT_SOURCE_VERSION,
    extensions: dict | None = None,
) -> dict:
    """Create a v3 core object envelope (all eleven required fields + open extensions)."""
    if object_type not in OBJECT_TYPES:
        raise ValueError(f"unknown Source IR object type: {object_type}")
    if normalization_status not in NORMALIZATION_STATUSES:
        raise ValueError(f"invalid normalizationStatus: {normalization_status}")
    if validation_level not in VALIDATION_LEVELS:
        raise ValueError(f"invalid validation level: {validation_level}")
    if not original_evidence:
        raise ValueError(f"{object_type} {resource_id} requires at least one originalEvidence entry")
    return {
        "schemaVersion": SCHEMA_VERSION,
        "objectType": object_type,
        "sourcePlatform": SOURCE_PLATFORM,
        "sourceVersion": source_version,
        "resourceId": resource_id,
        "resourceCode": resource_code,
        "name": name,
        "dependencies": dependencies or [],
        "originalEvidence": original_evidence,
        "normalizationStatus": normalization_status,
        "unsupportedProperties": unsupported_properties or [],
        "validationStatus": validation_status(validation_level, is_modelled=is_modelled, basis=basis),
        "extensions": extensions or {},
    }


def deep_copy(value: Any) -> Any:
    return copy.deepcopy(value)