"""Isolated ZIP/app-package import preflight.

Guards appCode/namespace, manifest/model codes, internal and cross-app
references, conflict and overwrite policy, and automatic triggers.  It never
extracts to disk and never calls the network.  If completeness of the ownership
ledger is not asserted, or a formal resource collision cannot be ruled out,
the import is denied.
"""

from __future__ import annotations

import io
import json
import posixpath
import stat
import zipfile
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import codes
from .models import DecisionBuilder, GateDecision
from .payload_scan import ScanContext, scan_payload
from .policy import SecurityPolicy
from .resource_guard import ResourceGuard, ResourceLedger
from .scope_guard import ScopeGuard

_UNSAFE_SUFFIXES = (".exe", ".dll", ".ps1", ".bat", ".cmd", ".vbs", ".js", ".jar")


class ImportGuard:
    """Preflight guard for app-package ZIP files restricted to the lab."""

    def __init__(self, policy: SecurityPolicy | None = None,
                 resource_guard: ResourceGuard | None = None,
                 scope_guard: ScopeGuard | None = None) -> None:
        self.policy = policy or SecurityPolicy.default()
        self.resource_guard = resource_guard or ResourceGuard(self.policy)
        self.scope_guard = scope_guard or ScopeGuard(self.policy)

    # ------------------------------------------------------------------ zip
    def _open_zip(self, package: Any) -> tuple[zipfile.ZipFile | None, Any]:
        """Open a path/bytes/stream as ZIP without extracting anything."""
        if isinstance(package, zipfile.ZipFile):
            return package, None
        if isinstance(package, (bytes, bytearray, memoryview)):
            return zipfile.ZipFile(io.BytesIO(bytes(package))), None
        if isinstance(package, (str, Path)):
            return zipfile.ZipFile(str(package)), None
        reader = getattr(package, "read", None)
        if callable(reader):
            data = reader()
            if not isinstance(data, (bytes, bytearray)):
                raise ValueError("package stream did not return bytes")
            return zipfile.ZipFile(io.BytesIO(bytes(data))), None
        raise ValueError("unsupported import package input")

    def _check_members(self, zf: zipfile.ZipFile, b: DecisionBuilder) -> list[zipfile.ZipInfo]:
        limits = self.policy.import_limits
        try:
            infos = zf.infolist()
        except Exception:
            b.fail("zip_members", codes.IMPORT_INVALID_PACKAGE, "ZIP member directory cannot be read")
            return []
        if not infos:
            b.fail("zip_empty", codes.IMPORT_EMPTY_PACKAGE, "ZIP package contains no members")
            return []
        if len(infos) > limits.max_members:
            b.fail("zip_member_limit", codes.IMPORT_LIMIT_EXCEEDED,
                   "ZIP member count exceeds the policy limit")
        total = 0
        seen: set[str] = set()
        for info in infos:
            name = info.filename
            size = int(info.file_size or 0)
            csize = int(info.compress_size or 0)
            total += size
            if info.flag_bits & 0x1:
                b.fail("zip_encrypted:" + name, codes.IMPORT_UNSAFE_MEMBER,
                       "encrypted ZIP members are not allowed")
            if "\\" in name or "\x00" in name or name.startswith("/") or ".." in name.split("/"):
                b.fail("zip_path:" + name, codes.IMPORT_UNSAFE_MEMBER,
                       "ZIP member has an absolute, backslash, NUL or traversing path")
            if len(name) >= 2 and name[1] == ":":
                b.fail("zip_drive:" + name, codes.IMPORT_UNSAFE_MEMBER,
                       "ZIP member contains a drive-letter path")
            if name in seen:
                b.fail("zip_duplicate:" + name, codes.IMPORT_UNSAFE_MEMBER,
                       "ZIP contains duplicate member names")
            seen.add(name)
            if size > limits.max_single_member:
                b.fail("zip_member_size:" + name, codes.IMPORT_LIMIT_EXCEEDED,
                       "ZIP member exceeds max_single_member")
            if csize > 0 and (size / csize) > limits.max_compression_ratio and size > 1024:
                b.fail("zip_ratio:" + name, codes.IMPORT_LIMIT_EXCEEDED,
                       "ZIP member exceeds max_compression_ratio (zip bomb defence)")
            mode = (info.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                b.fail("zip_symlink:" + name, codes.IMPORT_UNSAFE_MEMBER,
                       "ZIP symlink members are not allowed")
            if name.lower().endswith(_UNSAFE_SUFFIXES) and not name.endswith("/"):
                b.fail("zip_unsafe_suffix:" + name, codes.IMPORT_UNSAFE_MEMBER,
                       "ZIP contains a disallowed executable/script member")
        if total > limits.max_total_uncompressed:
            b.fail("zip_total_limit", codes.IMPORT_LIMIT_EXCEEDED,
                   "ZIP total uncompressed size exceeds the policy limit")
        if b.checks and any(not c.passed for c in b.checks):
            return []
        b.ok("zip_members", "ZIP member paths, sizes, ratios and types passed preflight")
        return [i for i in infos if not i.is_dir()]

    # ------------------------------------------------------------- manifest
    @staticmethod
    def _model_codes(manifest: Mapping[str, Any], docs: Mapping[str, Any]) -> set[str]:
        found: set[str] = set()
        models = manifest.get("bizModels") if isinstance(manifest, Mapping) else None
        if isinstance(models, list):
            for item in models:
                if isinstance(item, Mapping) and isinstance(item.get("code"), str):
                    found.add(item["code"])
        for _name, doc in docs.items():
            if isinstance(doc, Mapping) and isinstance(doc.get("bizSchema"), list):
                for item in doc["bizSchema"]:
                    if isinstance(item, Mapping) and isinstance(item.get("code"), str):
                        found.add(item["code"])
        return found

    def _read_docs(self, zf: zipfile.ZipFile, infos: list[zipfile.ZipInfo],
                   b: DecisionBuilder) -> dict[str, Any]:
        docs: dict[str, Any] = {}
        for info in infos:
            if not info.filename.lower().endswith(".json"):
                continue
            try:
                raw = zf.read(info)
                if len(raw) > self.policy.import_limits.max_single_member:
                    continue
                docs[info.filename] = json.loads(raw.decode("utf-8-sig"))
            except Exception:
                b.fail("json_parse:" + info.filename, codes.IMPORT_MANIFEST_INVALID,
                       "a JSON member cannot be parsed: " + info.filename)
        return docs

    def _ledger_complete(self, ledger_raw: Any, ledger_complete: Any) -> bool:
        if ledger_complete is True:
            return True
        if isinstance(ledger_raw, Mapping):
            for key in ("complete", "ledger_complete", "snapshot_complete", "isComplete"):
                if ledger_raw.get(key) is True:
                    return True
        return False

    def check_import(self, package: Any, *, target_app_code: Any, target_namespace: Any,
                     ledger: Any = None, ledger_complete: bool | None = None,
                     conflict_policy: str | None = "fail_on_conflict",
                     overwrite_policy: str = "deny",
                     target_isolated: bool = True,
                     dry_run: bool | None = None,
                     lab_only: bool = True) -> GateDecision:
        """Preflight a ZIP import; allowed only for the isolated lab target.

        Args:
            package: path, bytes, stream or ZipFile (never extracted).
            target_app_code / target_namespace: must be cplab_exp_01 / lab0.
            ledger: resource snapshot; required and must be explicitly complete
                via ledger_complete=True (or snapshot key isComplete/complete).
            conflict_policy: fail_on_conflict | skip_existing | overwrite_lab_only.
            overwrite_policy: deny (default) or lab_only.  A formal collision
                is denied regardless of overwrite policy.
            target_isolated: must be True: imports are confined to the lab.
            dry_run: passed to ScopeGuard; use False for an executable decision.
            lab_only: passed to ScopeGuard; true by default for import preflight.

        Returns a GateDecision.  It is a preflight, not a network action.
        """
        b = DecisionBuilder(operation="import.preflight")
        b.meta("target_app_code", target_app_code)

        # --- isolated scope (scope guard enforces the fixed lab pair)
        b.check("target_isolated", bool(target_isolated), code=codes.IMPORT_TARGET_NOT_ISOLATED,
                detail="imports are restricted to the isolated laboratory target")
        scope = self.scope_guard.check_scope(target_app_code, target_namespace, "write",
                                              dry_run=dry_run, lab_only=lab_only)
        if scope.allowed:
            b.ok("import_scope", "import target is the isolated laboratory")
        else:
            for code in scope.codes:
                if code == codes.FORMAL_SCOPE_READ_ONLY or code == codes.CROSS_APP_DENIED:
                    b.fail("import_scope", codes.IMPORT_TARGET_NOT_ISOLATED,
                           "import target is not the isolated laboratory application")
                else:
                    b.fail("import_scope", code, "import target failed write-scope checks")

        # --- conflict/overwrite policy validity
        valid_conflict = ("fail_on_conflict", "skip_existing", "overwrite_lab_only")
        if conflict_policy not in valid_conflict:
            b.fail("conflict_policy", codes.IMPORT_CONFLICT_POLICY,
                   "conflict_policy must be explicitly one of the safe values")
        if overwrite_policy not in ("deny", "lab_only"):
            b.fail("overwrite_policy", codes.IMPORT_CONFLICT_POLICY,
                   "overwrite_policy must be deny or lab_only")

        # --- open ZIP safely
        zf: zipfile.ZipFile | None = None
        try:
            zf, _closer = self._open_zip(package)
        except Exception:
            b.fail("zip_open", codes.IMPORT_INVALID_PACKAGE, "import package is not a readable ZIP archive")
            return b.build()
        try:
            infos = self._check_members(zf, b)
            if any(not c.passed for c in b.checks):
                return b.build()
            docs = self._read_docs(zf, infos, b)
            manifest_names = [n for n in docs if posixpath.basename(n) == "manifest.json"]
            if len(manifest_names) != 1:
                b.fail("manifest", codes.IMPORT_MANIFEST_MISSING if not manifest_names else codes.IMPORT_MANIFEST_INVALID,
                       "ZIP must contain exactly one manifest.json")
                return b.build()
            manifest = docs[manifest_names[0]]
            if not isinstance(manifest, Mapping):
                b.fail("manifest_shape", codes.IMPORT_MANIFEST_INVALID, "manifest.json is not an object")
                return b.build()
            m_app = manifest.get("code")
            m_ns = manifest.get("appNameSpace")
            b.check("manifest_app", m_app == target_app_code,
                    code=codes.IMPORT_APP_MISMATCH,
                    detail="manifest appCode/code must equal the explicitly authorised import target")
            b.check("manifest_namespace", m_ns == target_namespace,
                    code=codes.IMPORT_NAMESPACE_MISMATCH,
                    detail="manifest appNameSpace must equal the explicitly authorised import target namespace")

            package_codes = self._model_codes(manifest, docs)
            b.meta("package_model_codes_count", len(package_codes))
            workflow_codes: set[str] = set()
            for _doc in docs.values():
                if isinstance(_doc, Mapping):
                    for _wm in (_doc.get("processTemplateMetadas") or []):
                        if isinstance(_wm, Mapping):
                            _hdr = _wm.get("headerInfo") if isinstance(_wm.get("headerInfo"), Mapping) else _wm
                            _wc = _hdr.get("workflowCode") if isinstance(_hdr, Mapping) else None
                            if isinstance(_wc, str) and _wc:
                                workflow_codes.add(_wc)

            # --- ledger completeness: absence of formal collision must be provable
            ledger_raw = ledger if ledger is not None else self.resource_guard.ledger
            if ledger_raw is None or (isinstance(ledger_raw, ResourceLedger) and len(ledger_raw) == 0):
                # An explicitly supplied empty complete ledger is allowed to mean
                # "there are no existing resources".
                if ledger is None:
                    b.fail("ledger", codes.IMPORT_LEDGER_REQUIRED,
                           "an ownership resource ledger is required for import conflict proof")
                    return b.build()
            lv = ledger_raw if isinstance(ledger_raw, ResourceLedger) else ResourceLedger.from_snapshot(ledger_raw)
            if not self._ledger_complete(ledger if ledger is not None else None, ledger_complete):
                b.fail("ledger_complete", codes.IMPORT_LEDGER_INCOMPLETE,
                       "ledger completeness is not asserted; cannot prove absence of formal collisions")
            if lv.invalid_rows:
                b.fail("ledger_invalid", codes.IMPORT_LEDGER_INCOMPLETE,
                       "ledger contains malformed ownership rows; completeness cannot be proven")

            # --- collisions per package model code
            conflict_codes: list[str] = []
            formal_codes: list[str] = []
            for code in sorted(package_codes):
                conflicts = [r for r in lv.records if r.schema_code == code or r.resource_id == code]
                if not conflicts:
                    continue
                conflict_codes.append(code)
                if any(r.app_code != target_app_code or r.namespace != target_namespace
                       for r in conflicts):
                    formal_codes.append(code)
            b.meta("conflict_codes", conflict_codes)
            b.meta("formal_conflict_codes", formal_codes)
            if formal_codes:
                b.fail("formal_collision", codes.IMPORT_FORMAL_COLLISION,
                       "package resource codes collide with resources outside the laboratory; overwrite is unprovable")
            elif conflict_codes:
                if overwrite_policy == "lab_only" and conflict_policy == "overwrite_lab_only":
                    b.ok("conflicts", "existing colliding resources are laboratory-owned and explicit lab overwrite was requested")
                elif conflict_policy == "skip_existing":
                    b.ok("conflicts", "existing colliding laboratory resources will be skipped; no overwrite")
                elif conflict_policy == "fail_on_conflict":
                    b.fail("conflict", codes.IMPORT_CONFLICT_DETECTED,
                           "package resource codes collide with existing laboratory resources under fail_on_conflict")
                else:
                    b.fail("conflict", codes.IMPORT_OVERWRITE_DENIED,
                           "conflict/overwrite policy does not permit the colliding laboratory resources")
            else:
                b.ok("conflicts", "no package resource code collides with the complete ledger")

            # --- payload/reference scan on manifest and all JSON docs
            lab_schemas = frozenset(r.schema_code for r in lv.records
                                    if r.app_code == target_app_code and
                                    r.namespace == target_namespace)
            all_schemas = frozenset(r.schema_code for r in lv.records)
            foreign_apps = frozenset(r.app_code for r in lv.records
                                     if r.app_code != target_app_code)
            ctx = ScanContext(policy=self.policy,
                              lab_schema_codes=lab_schemas,
                              all_schema_codes=all_schemas,
                              extra_schema_codes=frozenset(package_codes) | frozenset(workflow_codes),
                              own_schema_codes=frozenset(package_codes),
                              foreign_app_codes=foreign_apps,
                              check_global=True,
                              check_side_effects=True,
                              check_auto_triggers=True,
                              allow_draft_workflow_config=True)
            findings = []
            for name, doc in docs.items():
                for f in scan_payload(doc, ctx, path_prefix="$" + name):
                    findings.append(f)
            for f in findings:
                code_to_use = f.code
                if f.code in (codes.FOREIGN_APP_REFERENCE, codes.NAMESPACE_REFERENCE_MISMATCH,
                              codes.HIDDEN_FORMAL_REFERENCE, codes.UNKNOWN_SCHEMA_REFERENCE):
                    code_to_use = codes.IMPORT_CROSS_APP_REFERENCE if f.code in (
                        codes.FOREIGN_APP_REFERENCE, codes.NAMESPACE_REFERENCE_MISMATCH) else (
                        codes.IMPORT_FORMAL_COLLISION if f.code == codes.HIDDEN_FORMAL_REFERENCE else
                        codes.IMPORT_UNKNOWN_REFERENCE)
                b.fail("reference:" + f.code.lower(), code_to_use,
                       f.detail + " [" + f.path + "]")
            if not findings:
                b.ok("references", "all import references are laboratory-scoped and internally resolvable")
            b.meta("reference_findings", [f.to_dict() for f in findings])

            # --- automatic triggers, notification/approval/external settings
            auto = [f for f in findings if f.code == codes.IMPORT_AUTO_TRIGGER]
            if auto:
                # already failed above through generic mapping (code is IMPORT_AUTO_TRIGGER)
                pass
            if not any(c.code == codes.IMPORT_AUTO_TRIGGER for c in b.checks if not c.passed):
                b.ok("auto_triggers", "no automatic trigger or scheduled execution was found")

            if not b.checks:
                b.ok("manifest", "manifest and package structure passed")
            return b.build(success_reason="import preflight passed for the isolated laboratory target")
        finally:
            if zf is not None:
                try:
                    zf.close()
                except Exception:
                    pass
