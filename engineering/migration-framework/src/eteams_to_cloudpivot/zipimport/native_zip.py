"""Offline native application-package ZIP inspector.

Reads CloudPivot native export ZIPs (local path / bytes / stream / ZipFile)
without extracting to disk and without any network access.  It verifies each
member's CRC, parses manifest.json, inventories meta resources, collects
cross-references and derives codeMap remapping candidates.  All conclusions
are returned as structured, JSON-serialisable records; nothing is uploaded.
"""

from __future__ import annotations

import hashlib
import io
import json
import posixpath
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

_REFERENCE_KEYS = (
    "schemaCode", "code", "actionCode", "propertyCode", "relativeCode",
    "appCode", "workflowCode", "relativePropertyCode", "relativeQueryCode",
    "parentCode", "inheritedSchemaCode", "sheetCode", "containerCode",
)


@dataclass(frozen=True)
class MemberInfo:
    """One ZIP member as observed from the central directory."""

    name: str
    size: int
    crc: str
    compress_size: int
    flag_bits: int
    compress_type: int
    is_dir: bool
    crc_verified: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "size": self.size,
            "crc": self.crc,
            "compress_size": self.compress_size,
            "flag_bits": "0x%04x" % self.flag_bits,
            "compress_type": self.compress_type,
            "is_dir": self.is_dir,
            "crc_verified": self.crc_verified,
        }


@dataclass
class ZipInspection:
    """Complete offline inspection result for one native package."""

    source: str
    package_sha256: str
    package_bytes: int
    member_count: int
    members: list[MemberInfo] = field(default_factory=list)
    crc_all_ok: bool = False
    unsafe_members: list[str] = field(default_factory=list)
    duplicate_members: list[str] = field(default_factory=list)
    manifest: dict[str, Any] = field(default_factory=dict)
    manifest_path: str = ""
    resource_inventory: list[dict[str, Any]] = field(default_factory=list)
    references: dict[str, dict[str, Any]] = field(default_factory=dict)
    code_candidates: dict[str, Any] = field(default_factory=dict)
    json_members: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "package_sha256": self.package_sha256,
            "package_bytes": self.package_bytes,
            "member_count": self.member_count,
            "crc_all_ok": self.crc_all_ok,
            "unsafe_members": list(self.unsafe_members),
            "duplicate_members": list(self.duplicate_members),
            "manifest_path": self.manifest_path,
            "manifest": self.manifest,
            "members": [m.to_dict() for m in self.members],
            "resource_inventory": self.resource_inventory,
            "references": self.references,
            "code_candidates": self.code_candidates,
            "json_members": self.json_members,
        }


class NativeZipInspector:
    """Parse and verify native CloudPivot ZIP packages entirely offline."""

    def __init__(self, *, verify_crc: bool = True, max_json_bytes: int = 32 * 1024 * 1024) -> None:
        self.verify_crc = verify_crc
        self.max_json_bytes = max_json_bytes

    # ------------------------------------------------------------------ input
    @staticmethod
    def _open(package: Any) -> tuple[zipfile.ZipFile, Any, bytes | None]:
        if isinstance(package, zipfile.ZipFile):
            return package, None, None
        if isinstance(package, (bytes, bytearray, memoryview)):
            raw = bytes(package)
            return zipfile.ZipFile(io.BytesIO(raw)), None, raw
        if isinstance(package, (str, Path)):
            raw = Path(package).read_bytes()
            return zipfile.ZipFile(io.BytesIO(raw)), None, raw
        reader = getattr(package, "read", None)
        if callable(reader):
            raw = reader()
            if not isinstance(raw, (bytes, bytearray)):
                raise ValueError("package stream did not return bytes")
            raw = bytes(raw)
            return zipfile.ZipFile(io.BytesIO(raw)), None, raw
        raise ValueError("unsupported package input")

    # ----------------------------------------------------------------- inspect
    def inspect(self, package: Any, *, source: str = "") -> ZipInspection:
        zf, _closer, raw = self._open(package)
        try:
            raw_bytes = raw if raw is not None else b""
            if not raw_bytes and isinstance(package, (str, Path)):
                raw_bytes = Path(package).read_bytes()
            digest = hashlib.sha256(raw_bytes).hexdigest()
            infos = zf.infolist()
            members: list[MemberInfo] = []
            unsafe: list[str] = []
            seen: dict[str, int] = {}
            duplicate: list[str] = []
            crc_ok = True

            for info in infos:
                name = info.filename
                seen[name] = seen.get(name, 0) + 1
                if seen[name] == 2:
                    duplicate.append(name)
                if ("\\" in name or "\x00" in name or name.startswith("/")
                        or ".." in name.split("/")):
                    unsafe.append(name)
                verified: bool | None = None
                if self.verify_crc and not info.is_dir():
                    try:
                        payload = zf.read(info)
                        verified = (len(payload) == info.file_size
                                    and (zipfile.crc32(payload) & 0xFFFFFFFF) == (info.CRC & 0xFFFFFFFF))
                    except Exception:
                        verified = False
                    crc_ok = crc_ok and bool(verified)
                members.append(MemberInfo(
                    name=name,
                    size=int(info.file_size or 0),
                    crc="%08x" % (info.CRC & 0xFFFFFFFF),
                    compress_size=int(info.compress_size or 0),
                    flag_bits=int(info.flag_bits or 0),
                    compress_type=int(info.compress_type or 0),
                    is_dir=bool(info.is_dir()),
                    crc_verified=verified,
                ))

            docs: dict[str, Any] = {}
            json_members: list[str] = []
            for info in infos:
                if info.is_dir() or not info.filename.lower().endswith(".json"):
                    continue
                if info.file_size > self.max_json_bytes:
                    continue
                try:
                    raw_doc = zf.read(info)
                    docs[info.filename] = json.loads(raw_doc.decode("utf-8-sig"))
                    json_members.append(info.filename)
                except (ValueError, UnicodeDecodeError):
                    continue

            manifest_path = ""
            manifest: dict[str, Any] = {}
            for name in docs:
                if posixpath.basename(name) == "manifest.json":
                    manifest_path = name
                    candidate = docs[name]
                    if isinstance(candidate, Mapping):
                        manifest = dict(candidate)
                    break

            inventory = self._resource_inventory(docs)
            refs = self._collect_references(docs)
            candidates = self._code_candidates(docs, manifest)

            return ZipInspection(
                source=source or (str(package) if isinstance(package, (str, Path)) else "<memory>"),
                package_sha256=digest,
                package_bytes=len(raw_bytes),
                member_count=len(infos),
                members=members,
                crc_all_ok=crc_ok,
                unsafe_members=unsafe,
                duplicate_members=duplicate,
                manifest=manifest,
                manifest_path=manifest_path,
                resource_inventory=inventory,
                references=refs,
                code_candidates=candidates,
                json_members=json_members,
            )
        finally:
            try:
                zf.close()
            except Exception:
                pass

    # -------------------------------------------------------------- inventory
    @staticmethod
    def _resource_inventory(docs: Mapping[str, Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for name, doc in docs.items():
            if not isinstance(doc, Mapping):
                continue
            for key in ("bizSchema", "bizSheets", "bizQuery", "businessRule",
                        "bizDataRuleModels", "processTemplateMetadas", "bizButtonModels"):
                value = doc.get(key)
                if isinstance(value, list):
                    rows.append({
                        "member": name,
                        "collection": key,
                        "count": len(value),
                        "codes": [item.get("code") for item in value
                                  if isinstance(item, Mapping) and isinstance(item.get("code"), str)][:20],
                    })
        return rows

    # -------------------------------------------------------------- references
    @classmethod
    def _collect_references(cls, docs: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
        found: dict[str, dict[str, Any]] = {}

        def walk(node: Any, path: str) -> None:
            if isinstance(node, Mapping):
                for key, value in node.items():
                    child = path + "." + str(key)
                    if key in _REFERENCE_KEYS and isinstance(value, str):
                        entry = found.setdefault(key, {"count": 0, "distinct": set(), "samples": []})
                        entry["count"] += 1
                        entry["distinct"].add(value)
                        if len(entry["samples"]) < 9 and value not in entry["samples"]:
                            entry["samples"].append(value)
                    walk(value, child)
            elif isinstance(node, list):
                for i, item in enumerate(node):
                    walk(item, path + "[%d]" % i)

        for name, doc in docs.items():
            walk(doc, "$" + name)
        result: dict[str, dict[str, Any]] = {}
        for key, entry in found.items():
            samples = entry["samples"]
            result[key] = {
                "count": entry["count"],
                "distinct": len(entry["distinct"]),
                "samples": samples,
                "distinct_values": sorted(entry["distinct"])[:200],
            }
        return result

    # ----------------------------------------------------------- code candidates
    @staticmethod
    def _code_candidates(docs: Mapping[str, Any], manifest: Mapping[str, Any]) -> dict[str, Any]:
        app_codes: set[str] = set()
        model_codes: set[str] = set()
        workflow_codes: set[str] = set()
        form_codes: set[str] = set()

        for key in ("code", "appCode"):
            value = manifest.get(key)
            if isinstance(value, str) and value:
                app_codes.add(value)
        for item in manifest.get("bizModels", []) or []:
            if isinstance(item, Mapping) and isinstance(item.get("code"), str):
                model_codes.add(item["code"])
        for name, doc in docs.items():
            if not isinstance(doc, Mapping):
                continue
            for item in doc.get("bizSchema", []) or []:
                if isinstance(item, Mapping) and isinstance(item.get("code"), str):
                    model_codes.add(item["code"])
            for item in doc.get("bizSheets", []) or []:
                if isinstance(item, Mapping) and isinstance(item.get("code"), str):
                    form_codes.add(item["code"])
            for item in doc.get("processTemplateMetadas", []) or []:
                if isinstance(item, Mapping):
                    header = item.get("headerInfo")
                    wc = header.get("workflowCode") if isinstance(header, Mapping) else item.get("workflowCode")
                    if isinstance(wc, str) and wc:
                        workflow_codes.add(wc)

        def remap(values: Iterable[str]) -> list[dict[str, Any]]:
            return [{"code": code, "newCode": code, "status": "draft_no_server_check"}
                    for code in sorted(values)]

        return {
            "appCodeList": remap(app_codes),
            "modelCodeList": remap(model_codes),
            "formCodeList": remap(form_codes),
            "workflowCodeList": remap(workflow_codes),
            "confidence": "inferred",
            "note": "newCode defaults to original code; final codeMap MUST come from checkApp/check_package_new response and explicit user decision",
        }
