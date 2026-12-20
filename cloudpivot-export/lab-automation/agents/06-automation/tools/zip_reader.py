"""Native ZIP reader / integrity inspector (stdlib zipfile only; local files only)."""
from __future__ import annotations

import hashlib
import json
import os
import zipfile
from pathlib import Path
from typing import Any

DEFAULT_MAX_ENTRIES = 5000
DEFAULT_MAX_TOTAL_UNCOMPRESSED = 256 * 1024 * 1024
DEFAULT_MAX_ENTRY_UNCOMPRESSED = 64 * 1024 * 1024
DEFAULT_MAX_RATIO = 200.0


class ZipSafetyError(Exception):
    pass


def _check_entry_name(name: str) -> tuple:
    """Return (normalized_name, list_of_problems)."""
    normalized = name.replace("\\", "/")
    problems = []
    if normalized.startswith("/"):
        problems.append("absolute path")
    if len(normalized) >= 2 and normalized[1] == ":":
        problems.append("drive-letter path")
    if "\x00" in normalized:
        problems.append("NUL byte in name")
    if any(part == ".." for part in normalized.split("/")):
        problems.append("parent traversal segment")
    return normalized, problems


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_zip(zip_path: str, *, max_entries: int = DEFAULT_MAX_ENTRIES,
                max_total_uncompressed: int = DEFAULT_MAX_TOTAL_UNCOMPRESSED,
                max_entry_uncompressed: int = DEFAULT_MAX_ENTRY_UNCOMPRESSED,
                max_ratio: float = DEFAULT_MAX_RATIO) -> dict:
    """Inspect a ZIP without extracting it; returns a JSON-serializable summary."""
    path = os.path.abspath(zip_path)
    result: dict = {
        "path": path,
        "exists": os.path.isfile(path),
        "bytes": None,
        "sha256": None,
        "zipValid": False,
        "entryCount": 0,
        "fileEntryCount": 0,
        "jsonEntryCount": 0,
        "totalUncompressed": 0,
        "totalCompressed": 0,
        "rootPrefixes": [],
        "singleRoot": False,
        "entries": [],
        "duplicates": [],
        "unsafePaths": [],
        "encryptedEntries": [],
        "limitViolations": [],
        "errors": [],
    }
    if not result["exists"]:
        result["errors"].append("file does not exist")
        return result
    result["bytes"] = os.path.getsize(path)
    result["sha256"] = _sha256_file(path)
    try:
        zf = zipfile.ZipFile(path, "r")
    except (zipfile.BadZipFile, OSError) as exc:
        result["errors"].append("cannot open as ZIP: %s" % exc)
        return result
    try:
        infos = zf.infolist()
        if len(infos) > max_entries:
            result["limitViolations"].append("entry count %d exceeds limit %d" % (len(infos), max_entries))
        seen: dict = {}
        for info in infos:
            norm, problems = _check_entry_name(info.filename)
            if problems:
                result["unsafePaths"].append({"name": info.filename, "problems": problems})
            seen.setdefault(norm, 0)
            seen[norm] += 1
            if info.flag_bits & 0x1:
                result["encryptedEntries"].append(info.filename)
            is_dir = info.is_dir() or info.filename.endswith("/")
            entry = {
                "name": info.filename,
                "normalized": norm,
                "isDir": is_dir,
                "size": info.file_size,
                "compressSize": info.compress_size,
                "crc32": "%08x" % (info.CRC & 0xFFFFFFFF),
                "encrypted": bool(info.flag_bits & 0x1),
            }
            result["totalUncompressed"] += info.file_size
            result["totalCompressed"] += info.compress_size
            if info.file_size > max_entry_uncompressed:
                result["limitViolations"].append("entry too large: %s (%d bytes)" % (info.filename, info.file_size))
            if info.file_size > 0 and info.compress_size > 0 and (info.file_size / info.compress_size) > max_ratio:
                result["limitViolations"].append("suspicious compression ratio: %s" % info.filename)
            if not is_dir and not (info.flag_bits & 0x1):
                try:
                    with zf.open(info, "r") as fh:
                        h = hashlib.sha256()
                        n = 0
                        while True:
                            chunk = fh.read(65536)
                            if not chunk:
                                break
                            n += len(chunk)
                            h.update(chunk)
                        entry["sha256"] = h.hexdigest()
                        entry["readBytes"] = n
                except Exception as exc:  # corrupt member
                    result["errors"].append("cannot read %s: %s" % (info.filename, exc))
            result["entries"].append(entry)
        result["duplicates"] = sorted(name for name, count in seen.items() if count > 1)
        if result["totalUncompressed"] > max_total_uncompressed:
            result["limitViolations"].append("total uncompressed size exceeds limit %d" % max_total_uncompressed)
        roots = sorted({e["normalized"].split("/")[0] for e in result["entries"]
                        if not e["isDir"] and "/" in e["normalized"]})
        result["rootPrefixes"] = roots
        result["singleRoot"] = len(roots) == 1
        result["entryCount"] = len(result["entries"])
        result["fileEntryCount"] = sum(1 for e in result["entries"] if not e["isDir"])
        result["jsonEntryCount"] = sum(1 for e in result["entries"]
                                      if not e["isDir"] and e["normalized"].lower().endswith(".json"))
        result["zipValid"] = not result["errors"]
    finally:
        zf.close()
    return result


def read_zip_documents(zip_path: str, *, max_entries: int = DEFAULT_MAX_ENTRIES,
                       max_total_uncompressed: int = DEFAULT_MAX_TOTAL_UNCOMPRESSED,
                       max_entry_uncompressed: int = DEFAULT_MAX_ENTRY_UNCOMPRESSED) -> dict:
    """Read and parse every *.json member; never extracts to disk."""
    summary = inspect_zip(zip_path, max_entries=max_entries,
                          max_total_uncompressed=max_total_uncompressed,
                          max_entry_uncompressed=max_entry_uncompressed)
    documents: dict = {}
    json_errors: list = []
    non_json: list = []
    if not summary["zipValid"]:
        return {"summary": summary, "documents": documents, "jsonErrors": json_errors, "nonJson": non_json}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename
            if not name.lower().endswith(".json"):
                non_json.append(name)
                continue
            try:
                raw = zf.read(info)
                documents[name] = json.loads(raw.decode("utf-8-sig"))
            except Exception as exc:
                json_errors.append({"entry": name, "error": "%s: %s" % (type(exc).__name__, exc)})
    return {"summary": summary, "documents": documents, "jsonErrors": json_errors, "nonJson": non_json}


def find_entry(names: list, suffix: str) -> str | None:
    """Find the first ZIP entry whose normalized name ends with suffix."""
    for name in names:
        if name.replace("\\", "/").endswith(suffix):
            return name
    return None


def get_document(documents: dict, suffix: str) -> Any:
    name = find_entry(list(documents.keys()), suffix)
    return documents.get(name) if name else None


def extract_zip_safely(zip_path: str, out_dir: str) -> list:
    """Extract a ZIP to out_dir after rejecting unsafe paths, duplicates or encryption."""
    summary = inspect_zip(zip_path)
    if not summary["zipValid"]:
        raise ZipSafetyError("invalid ZIP: %s" % "; ".join(summary["errors"]))
    if summary["unsafePaths"]:
        raise ZipSafetyError("unsafe ZIP paths: %s" % summary["unsafePaths"])
    if summary["duplicates"]:
        raise ZipSafetyError("duplicate ZIP entries: %s" % summary["duplicates"])
    if summary["encryptedEntries"]:
        raise ZipSafetyError("encrypted ZIP entries are not supported")
    base = Path(out_dir).resolve()
    base.mkdir(parents=True, exist_ok=True)
    written = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            norm, _ = _check_entry_name(info.filename)
            target = (base / norm).resolve()
            if base != target and base not in target.parents:
                raise ZipSafetyError("path escapes output directory: %s" % info.filename)
            if info.is_dir() or info.filename.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, open(target, "wb") as dst:
                dst.write(src.read())
            written.append(str(target))
    return written
