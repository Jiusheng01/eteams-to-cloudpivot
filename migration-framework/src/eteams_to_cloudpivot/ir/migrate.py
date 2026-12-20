"""Version migration for Source IR documents.

v1 (eteams-research/agents/06-automation collector: irVersion 1.0, formDocument /
workflowDocument) is migrated losslessly into a v3 legacy-adapter envelope: the
whole v1 document is preserved under extensions.legacyV1 and the standard v3
envelope fields are derived from the v1 identity/source/rawefs.
"""
from __future__ import annotations

import copy
from typing import Any

from .envelope import SCHEMA_VERSION, SOURCE_PLATFORM


def detect_version(doc: dict) -> str:
    if not isinstance(doc, dict):
        return "unknown"
    if doc.get("schemaVersion"):
        return str(doc["schemaVersion"])
    if doc.get("irVersion"):
        return str(doc["irVersion"])
    return "unknown"


def _v1_resource_id(doc: dict) -> str:
    identity = doc.get("identity") or {}
    doc_type = doc.get("documentType") or "form"
    rid = identity.get("id") or identity.get("name") or "unknown"
    return f"eteams:v1:{doc_type}:{rid}"


def migrate_v1_document(doc: dict, *, evidence_path: str | None = None) -> dict:
    """Convert a v1 Source IR document into a v3 legacy-adapter document.

    The transformation is lossless: the original v1 document is kept verbatim in
    extensions.legacyV1.  Body-level field shapes are intentionally not rewritten
    here; downstream adapters read the legacy body from the extension until a
    dedicated body migrator runs.
    """
    v1 = copy.deepcopy(doc)
    identity = v1.get("identity") or {}
    source = v1.get("source") or {}
    raw_refs = v1.get("rawRefs") or []
    if evidence_path is None:
        evidence_path = "eteams-research/source-ir/examples/" + (
            "workflow-" + str(identity.get("id", "unknown")) + ".json"
            if v1.get("documentType") == "workflow"
            else "form-" + str(identity.get("id", "unknown")) + ".json"
        )
    if not raw_refs:
        raw_refs = [evidence_path]
    first_ref = raw_refs[0]
    if isinstance(first_ref, dict):
        first_ref = first_ref.get("ref") or first_ref.get("path") or evidence_path
    if not isinstance(first_ref, str):
        first_ref = evidence_path
    return {
        "schemaVersion": SCHEMA_VERSION,
        "documentType": "source-ir.legacy-adapter",
        "generatedAt": v1.get("generatedAt") or "unknown",
        "generator": "eteams_to_cloudpivot.ir.migrate",
        "sourceDocumentType": v1.get("documentType"),
        "sourceIrVersion": v1.get("irVersion"),
        "envelope": {
            "schemaVersion": SCHEMA_VERSION,
            "sourcePlatform": source.get("platform") or SOURCE_PLATFORM,
            "sourceVersion": str(v1.get("irVersion") or "1.0"),
            "resourceId": _v1_resource_id(v1),
            "resourceCode": identity.get("tableName") or identity.get("id"),
            "name": identity.get("name"),
            "dependencies": [],
            "originalEvidence": [{"path": first_ref, "pointer": None, "kind": "legacy-v1"}],
            "normalizationStatus": "partial",
            "unsupportedProperties": [
                {"property": "v1Body", "reason": "v1 body carried verbatim under extensions.legacyV1; body-level v3 transform not applied"}
            ],
            "validationStatus": {
                "level": "not_verified",
                "isModelled": False,
                "basis": "v1 envelope migrated only; not revalidated against source evidence",
            },
            "extensions": {"legacyV1": v1},
        },
        "extensions": {"legacyV1": v1},
    }


def migrate_v2_document(doc: dict) -> dict:
    """v2 assumed a plain envelope already; upgrade schemaVersion only."""
    out = copy.deepcopy(doc)
    out["schemaVersion"] = SCHEMA_VERSION
    out.setdefault("extensions", {}).setdefault("migrationNote", {"from": "2.0.0", "to": SCHEMA_VERSION})
    return out


def migrate_document(doc: dict, *, evidence_path: str | None = None) -> dict:
    """Upgrade an older Source IR document to schemaVersion 3.0.0 (idempotent)."""
    if not isinstance(doc, dict):
        raise TypeError("document must be a dict")
    version = detect_version(doc)
    if version == SCHEMA_VERSION:
        return copy.deepcopy(doc)
    if version == "1.0" or ("irVersion" in doc and "schemaVersion" not in doc):
        return migrate_v1_document(doc, evidence_path=evidence_path)
    if version == "2.0.0":
        return migrate_v2_document(doc)
    raise ValueError("unsupported Source IR version: " + version)


MIGRATIONS = {"1.0": migrate_v1_document, "2.0.0": migrate_v2_document}
