"""Append-only JSONL audit log with a SHA-256 hash chain.

Each line is one complete record with an increasing seq, timestamp, caller,
request fingerprint, conclusion, reason codes/reasons and a hash chain
(prev_hash -> entry_hash).  The log is redacted before hashing, so credentials
never reach disk.  A broken chain is detected by verify(); appending to a
broken log refuses to proceed.  Writes hold an inter-process lock and perform
one O_APPEND write + fsync, so a line is never spliced into another line.
"""

from __future__ import annotations

import json
import os
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Mapping

from .common import canonical_json, stable_fingerprint, utc_now_iso
from .errors import AuditLogError
from .models import GateDecision
from .secret_redactor import SecretRedactor

GENESIS_HASH = "0" * 64
AUDIT_SCHEMA = "migration-security-audit/v1"

_PATH_LOCKS: dict[str, threading.Lock] = {}
_PATH_LOCKS_GUARD = threading.Lock()


def _thread_lock_for(path: str) -> threading.Lock:
    with _PATH_LOCKS_GUARD:
        lock = _PATH_LOCKS.get(path)
        if lock is None:
            lock = threading.Lock()
            _PATH_LOCKS[path] = lock
        return lock


@contextmanager
def _interprocess_lock(lock_path: Path, timeout: float = 30.0) -> Iterator[None]:
    """Best-effort cross-process lock on a companion one-byte lock file."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(lock_path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt

            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            deadline = time.monotonic() + timeout
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise AuditLogError("timed out waiting for audit log lock")
                    time.sleep(0.01)
            try:
                yield
            finally:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
        else:  # pragma: no cover - Windows is the deployed platform
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        handle.close()


@dataclass(frozen=True)
class AuditVerifyResult:
    """Result of verifying the full audit hash chain."""

    ok: bool
    count: int
    head_hash: str | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe verification summary."""
        return {"ok": self.ok, "count": self.count, "head_hash": self.head_hash, "error": self.error}


def _entry_hash(record: Mapping[str, Any]) -> str:
    payload = {k: v for k, v in record.items() if k != "entry_hash"}
    return stable_fingerprint(payload)


class AuditLogger:
    """Append-only, redacting, hash-chained JSONL audit logger."""

    def __init__(self, path: str | os.PathLike[str], *, redactor: SecretRedactor | None = None,
                 fsync: bool = True, lock_timeout: float = 30.0) -> None:
        self.path = Path(path)
        self.redactor = redactor or SecretRedactor()
        self.fsync = bool(fsync)
        self.lock_timeout = float(lock_timeout)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = _thread_lock_for(str(self.path.resolve()))

    # ---------------------------------------------------------------- reading
    def _read_records_unlocked(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            text = self.path.read_text(encoding="utf-8")
        except Exception as exc:
            raise AuditLogError("cannot read audit log: " + type(exc).__name__) from exc
        if text == "":
            return []
        records: list[dict[str, Any]] = []
        for number, line in enumerate(text.splitlines(), 1):
            if line.strip() == "":
                raise AuditLogError("audit log contains a blank line at %d" % number)
            try:
                obj = json.loads(line)
            except Exception as exc:
                raise AuditLogError("audit log line %d is not valid JSON" % number) from exc
            if not isinstance(obj, dict):
                raise AuditLogError("audit log line %d is not a JSON object" % number)
            records.append(obj)
        return records

    def _verify_records(self, records: list[dict[str, Any]]) -> AuditVerifyResult:
        previous = GENESIS_HASH
        for index, record in enumerate(records, 1):
            if record.get("seq") != index:
                return AuditVerifyResult(False, len(records), previous,
                                         "sequence mismatch at record %d" % index)
            if record.get("prev_hash") != previous:
                return AuditVerifyResult(False, len(records), previous,
                                         "prev_hash mismatch at record %d" % index)
            actual = record.get("entry_hash")
            try:
                expected = _entry_hash(record)
            except Exception:
                return AuditVerifyResult(False, len(records), previous,
                                         "record %d cannot be hashed" % index)
            if actual != expected:
                return AuditVerifyResult(False, len(records), previous,
                                         "entry_hash mismatch at record %d" % index)
            previous = str(actual)
        return AuditVerifyResult(True, len(records), previous if records else None, None)

    def read_records(self) -> tuple[dict[str, Any], ...]:
        """Read and verify records; raise AuditLogError if the chain is broken."""
        records = self._read_records_unlocked()
        result = self._verify_records(records)
        if not result.ok:
            raise AuditLogError(result.error or "audit chain is broken")
        return tuple(records)

    def verify(self) -> AuditVerifyResult:
        """Verify the complete on-disk chain (an empty/absent log is ok)."""
        with self._lock:
            try:
                records = self._read_records_unlocked()
            except AuditLogError as exc:
                return AuditVerifyResult(False, 0, None, str(exc))
        return self._verify_records(records)

    # --------------------------------------------------------------- appending
    def append_decision(self, decision: GateDecision, *, caller: str,
                        request_fingerprint: str | None = None,
                        action: str | None = None,
                        extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Append one redacted decision record and return the recorded object.

        caller is required; request_fingerprint defaults to the decision's
        fingerprint (or a fingerprint of the decision itself).  Raw request
        bodies are never accepted or written by this API.
        """
        if not isinstance(decision, GateDecision):
            raise TypeError("append_decision expects a GateDecision")
        if not isinstance(caller, str) or not caller.strip():
            raise ValueError("caller is required for an audit record")
        fp = request_fingerprint or decision.request_fingerprint or stable_fingerprint(decision.to_dict())
        record: dict[str, Any] = {
            "schema": AUDIT_SCHEMA,
            "timestamp": utc_now_iso(),
            "caller": caller.strip(),
            "request_fingerprint": str(fp),
            "action": action if action is not None else (decision.operation or ""),
            "allowed": bool(decision.allowed),
            "conclusion": "allowed" if decision.allowed else "denied",
            "codes": list(decision.codes),
            "reasons": list(decision.reasons),
            "checks": [c.to_dict() for c in decision.checks],
            "metadata": dict(decision.metadata),
        }
        if extra is not None:
            if not isinstance(extra, Mapping):
                raise TypeError("extra must be a mapping")
            record["extra"] = dict(extra)
        return self.append_record(record)

    def append_record(self, record: Mapping[str, Any]) -> dict[str, Any]:
        """Redact, chain and atomically append an arbitrary JSON-object record.

        Required semantic fields (caller/request_fingerprint/conclusion etc.)
        are the caller's responsibility when using this lower-level method.
        """
        if not isinstance(record, Mapping):
            raise TypeError("audit record must be a mapping")
        safe = self.redactor.redact(dict(record))
        if not isinstance(safe, dict):  # defensive
            raise AuditLogError("redacted record is not an object")
        with self._lock:
            with _interprocess_lock(self.path.with_name(self.path.name + ".lock"), self.lock_timeout):
                records = self._read_records_unlocked()
                result = self._verify_records(records)
                if not result.ok:
                    raise AuditLogError(result.error or "audit chain is broken")
                safe = dict(safe)
                safe["seq"] = len(records) + 1
                safe["prev_hash"] = (str(records[-1]["entry_hash"]) if records else GENESIS_HASH)
                safe["entry_hash"] = _entry_hash(safe)
                line = canonical_json(safe) + "\n"
                data = line.encode("utf-8")
                fd = os.open(str(self.path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                try:
                    view = memoryview(data)
                    while view:
                        written = os.write(fd, view)
                        if written <= 0:
                            raise AuditLogError("short write while appending audit record")
                        view = view[written:]
                    if self.fsync:
                        os.fsync(fd)
                finally:
                    os.close(fd)
                return safe


def verify_audit_chain(path: str | os.PathLike[str] | AuditLogger) -> AuditVerifyResult:
    """Verify a JSONL audit file (or an AuditLogger) without the network."""
    if isinstance(path, AuditLogger):
        return path.verify()
    return AuditLogger(path, fsync=False).verify()
