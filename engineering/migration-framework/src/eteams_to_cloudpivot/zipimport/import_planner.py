"""Offline import planner: parse + plan only, never perform a platform write.

The planner combines:
  * NativeZipInspector (CRC/manifest/references/codeMap candidates), and
  * the existing fail-closed ImportGuard preconditions (scope, manifest,
    ledger completeness, collision, cross-app reference, auto-trigger).

It returns an ImportPlan that explicitly states ``import_executed=False``.
No HTTP client, no CDP, no upload, no checkApp/importApp call is made here.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from ..security.gate import GateDecision
from ..security.import_guard import ImportGuard
from ..security.policy import SecurityPolicy
from .native_zip import NativeZipInspector, ZipInspection
from .protocol import (
    CONFLICT_POLICIES,
    ERROR_TYPE_MAP,
    IMPORT_ENDPOINTS,
    IMPORT_STATUS_STATES,
    ISOLATION_PROOF_CONDITIONS,
    PAYLOAD_FIELDS,
    TARGET_APP_CODE,
    TARGET_NAMESPACE,
    UPLOAD_ENDPOINTS,
)


@dataclass
class ImportPlan:
    """A complete, offline, human-reviewable import plan."""

    inspection: ZipInspection
    target_app_code: str
    target_namespace: str
    group_id: str
    conflict_policy: str
    overwrite_policy: str
    guard_decision: GateDecision
    plan_allowed: bool
    payload_draft: dict[str, Any] = field(default_factory=dict)
    code_map_draft: dict[str, Any] = field(default_factory=dict)
    sequence: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    import_executed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": "1.0.0",
            "import_executed": self.import_executed,
            "plan_allowed": self.plan_allowed,
            "target_app_code": self.target_app_code,
            "target_namespace": self.target_namespace,
            "group_id": self.group_id,
            "conflict_policy": self.conflict_policy,
            "overwrite_policy": self.overwrite_policy,
            "guard_decision": self.guard_decision.to_dict(),
            "inspection": self.inspection.to_dict(),
            "payload_draft": self.payload_draft,
            "code_map_draft": self.code_map_draft,
            "sequence": self.sequence,
            "notes": self.notes,
            "protocol": {
                "endpoints": IMPORT_ENDPOINTS,
                "payload_fields": PAYLOAD_FIELDS,
                "status_states": IMPORT_STATUS_STATES,
                "error_type_map": ERROR_TYPE_MAP,
                "isolation_proof_conditions": ISOLATION_PROOF_CONDITIONS,
            },
        }

    def write_json(self, path: str | Path) -> None:
        """Persist the plan for review.  This is the only side effect."""
        Path(path).write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )


class ImportPlanner:
    """Build fail-closed import plans from a local native ZIP package."""

    def __init__(self, *, policy: SecurityPolicy | None = None,
                 guard: ImportGuard | None = None,
                 inspector: NativeZipInspector | None = None) -> None:
        self.policy = policy or SecurityPolicy.default()
        self.guard = guard or ImportGuard(self.policy)
        self.inspector = inspector or NativeZipInspector()

    # ------------------------------------------------------------------ plan
    def plan(
        self,
        package: Any,
        *,
        target_app_code: str = TARGET_APP_CODE,
        target_namespace: str = TARGET_NAMESPACE,
        group_id: str = "",
        ledger: Any = None,
        ledger_complete: bool | None = None,
        conflict_policy: str = "fail_on_conflict",
        overwrite_policy: str = "deny",
        target_isolated: bool = True,
        file_name: str = "",
        lab_only: bool = True,
        source: str = "",
    ) -> ImportPlan:
        """Inspect the ZIP and build a plan; deny on any fail-closed condition.

        Args mirror ImportGuard plus a few planning-only values.  The guard is
        authoritative for the allow/deny decision; the planner additionally
        denies on CRC failure, unsafe members and invalid conflict policy, and
        attaches the payload/codeMap *drafts* (never executed).
        """
        inspection = self.inspector.inspect(package, source=source)
        notes: list[str] = []

        decision = self.guard.check_import(
            package,
            target_app_code=target_app_code,
            target_namespace=target_namespace,
            ledger=ledger,
            ledger_complete=ledger_complete,
            conflict_policy=conflict_policy,
            overwrite_policy=overwrite_policy,
            target_isolated=target_isolated,
            dry_run=False,  # planner never executes; mirror an executable decision
            lab_only=lab_only,
        )

        # Planner-level fail-closed checks layered on the guard decision.
        if not inspection.crc_all_ok:
            decision = self._deny(decision, "crc_verify",
                                  "IMPORT_INVALID_PACKAGE",
                                  "one or more ZIP members failed CRC verification")
        if inspection.unsafe_members:
            decision = self._deny(decision, "zip_unsafe_path",
                                  "IMPORT_UNSAFE_MEMBER",
                                  "ZIP contains unsafe member paths")
        if inspection.duplicate_members:
            decision = self._deny(decision, "zip_duplicate",
                                  "IMPORT_UNSAFE_MEMBER",
                                  "ZIP contains duplicate member names")
        if conflict_policy not in CONFLICT_POLICIES:
            decision = self._deny(decision, "conflict_policy_value",
                                  "IMPORT_CONFLICT_POLICY",
                                  "conflict_policy must be one of %s" % (CONFLICT_POLICIES,))
        if overwrite_policy not in ("deny", "lab_only"):
            decision = self._deny(decision, "overwrite_policy_value",
                                  "IMPORT_CONFLICT_POLICY",
                                  "overwrite_policy must be deny or lab_only")

        payload = self._payload_draft(inspection, file_name, group_id)
        code_map = dict(inspection.code_candidates)
        code_map["appCodeList"] = [
            {"code": TARGET_APP_CODE, "newCode": TARGET_APP_CODE,
             "status": "draft_no_server_check"}
        ] if inspection.manifest.get("code") == TARGET_APP_CODE else []

        sequence = [
            {"step": 1, "action": "upload", "endpoint": UPLOAD_ENDPOINTS["fileUploadUrl2"]["path"],
             "confidence": "inferred", "executed": False},
            {"step": 2, "action": "check", "endpoint": IMPORT_ENDPOINTS["checkApp"]["path"],
             "confidence": "inferred", "executed": False},
            {"step": 3, "action": "import", "endpoint": IMPORT_ENDPOINTS["importApp"]["path"],
             "confidence": "inferred", "executed": False},
            {"step": 4, "action": "status_query", "endpoint": "client-side status machine",
             "states": IMPORT_STATUS_STATES, "executed": False},
            {"step": 5, "action": "readback", "endpoint": "read-only GET (not yet performed)",
             "executed": False},
        ]

        notes.append("Offline plan only: no checkApp/importApp/upload request was sent.")
        notes.append("L5 native import is NOT executed; guard allow is a precondition, not a result.")
        notes.append("codeMap newCode values are drafts; the server check response is authoritative.")
        notes.append("skip_existing alone is not proof of reconstruction; read back created resources.")

        return ImportPlan(
            inspection=inspection,
            target_app_code=target_app_code,
            target_namespace=target_namespace,
            group_id=group_id,
            conflict_policy=conflict_policy,
            overwrite_policy=overwrite_policy,
            guard_decision=decision,
            plan_allowed=bool(decision.allowed),
            payload_draft=payload,
            code_map_draft=code_map,
            sequence=sequence,
            notes=notes,
            import_executed=False,
        )

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _deny(decision: GateDecision, name: str, code: str, detail: str) -> GateDecision:
        from ..security.models import CheckResult

        checks = list(decision.checks) + [CheckResult(name, False, code, detail)]
        reasons = list(decision.reasons) + [detail]
        codes = list(decision.codes) + [code]
        return GateDecision(
            False, tuple(dict.fromkeys(reasons)), tuple(dict.fromkeys(codes)),
            tuple(checks), decision.operation, decision.request_fingerprint,
            decision.metadata,
        )

    @staticmethod
    def _payload_draft(inspection: ZipInspection, file_name: str, group_id: str) -> dict[str, Any]:
        return {
            "fileName": file_name or "<set-from-upload-response:data.refId>",
            "groupId": group_id or "<set-from-folder-tree-selection>",
            "codeMap": dict(inspection.code_candidates),
            "dependencies": [],
            "override": False,
            "permissionOverride": {"appPermissionGroup": "ignore", "workflow": "ignore"},
            "referenceList": [],
            "_confidence": "draft_from_static_js; not sent",
        }
