"""Resource ownership guard backed by a snapshot/resource ledger.

Ownership is proven only by a matching five-field ledger entry
(appCode, namespace, schemaCode, resourceType, resourceId).  A name beginning
with lab_ is never evidence of ownership.  Unknown resources, global/system
configuration and resources owned by another app are denied by default.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Iterator, Mapping

from . import codes
from .common import is_safe_identifier, normalise_key
from .models import DecisionBuilder, GateDecision
from .policy import SecurityPolicy
from .scope_guard import normalise_access

_TYPE_ALIASES = {
    "bizmodel": "model", "bizmodels": "model", "model": "model", "models": "model",
    "bizproperty": "property", "bizproperties": "property", "property": "property",
    "bizsheet": "form", "bizform": "form", "form": "form", "sheet": "form",
    "view": "view", "workflow": "workflow", "businessrule": "businessrule",
    "bizbusinessrule": "businessrule", "datarule": "datarule", "bizdatarule": "datarule",
    "query": "query", "page": "page", "report": "report", "app": "app",
    "apppackage": "apppackage", "application": "app",
}


def _record_values(mapping: Mapping[str, Any], keys: tuple[str, ...]) -> Any:
    """Find the first alias by normalised key; return None when absent."""
    wanted = {normalise_key(k) for k in keys}
    for key, value in mapping.items():
        if normalise_key(key) in wanted:
            return value
    return None


@dataclass(frozen=True, slots=True)
class ResourceRecord:
    """A single ownership fact: exactly the five corroborating coordinates."""

    app_code: str
    namespace: str
    schema_code: str
    resource_type: str
    resource_id: str

    def __post_init__(self) -> None:
        for field_name in ("app_code", "namespace", "schema_code", "resource_type", "resource_id"):
            value = getattr(self, field_name)
            object.__setattr__(self, field_name, str(value).strip() if value is not None else "")

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any], *, default_app_code: str | None = None,
                     default_namespace: str | None = None) -> "ResourceRecord | None":
        """Normalise a canonical or snake_case ledger row; None if incomplete."""
        if not isinstance(mapping, Mapping):
            return None
        app = _record_values(mapping, ("appCode", "app_code", "applicationCode", "application_code"))
        ns = _record_values(mapping, ("namespace", "nameSpace", "appNameSpace", "app_namespace",
                                      "name_space", "appNamespace"))
        schema = _record_values(mapping, ("schemaCode", "schema_code", "bizSchemaCode",
                                          "biz_schema_code"))
        rtype = _record_values(mapping, ("resourceType", "resource_type", "type"))
        rid = _record_values(mapping, ("resourceId", "resource_id", "id"))
        if app is None:
            app = default_app_code
        if ns is None:
            ns = default_namespace
        if schema is None:
            # A business model ledger row may use code as its schema code.
            schema = _record_values(mapping, ("code",))
        if rid is None:
            rid = _record_values(mapping, ("code", "id"))
        if rtype is None:
            t = _record_values(mapping, ("kind",))
            rtype = str(t).split(":", 1)[0] if isinstance(t, str) and ":" in t else t
        values = (app, ns, schema, rtype, rid)
        if any(not isinstance(v, str) or not v.strip() for v in values):
            return None
        return cls(*(v.strip() for v in values))

    @property
    def key(self) -> tuple[str, str, str, str, str]:
        """The full five-field primary key used for exact ownership matching."""
        return (self.app_code, self.namespace, self.schema_code, self.resource_type, self.resource_id)

    def to_dict(self) -> dict[str, str]:
        """Return the canonical camelCase ledger row."""
        return {"appCode": self.app_code, "namespace": self.namespace,
                "schemaCode": self.schema_code, "resourceType": self.resource_type,
                "resourceId": self.resource_id}


class ResourceLedger:
    """Immutable lookup view over validated ledger/snapshot rows."""

    def __init__(self, records: Iterable[Any] = (), *, default_app_code: str | None = None,
                 default_namespace: str | None = None) -> None:
        rows: list[ResourceRecord] = []
        invalid = 0
        for item in records:
            rec = item if isinstance(item, ResourceRecord) else ResourceRecord.from_mapping(
                item, default_app_code=default_app_code, default_namespace=default_namespace)
            if rec is None:
                invalid += 1
            else:
                rows.append(rec)
        # Duplicate keys cannot create extra authority; retain first occurrence.
        dedup: dict[tuple[str, str, str, str, str], ResourceRecord] = {}
        for rec in rows:
            dedup.setdefault(rec.key, rec)
        self.records: tuple[ResourceRecord, ...] = tuple(dedup.values())
        self.invalid_rows = invalid

    @classmethod
    def from_snapshot(cls, snapshot: Any) -> "ResourceLedger":
        """Build a ledger from a list or a snapshot mapping with resources."""
        if snapshot is None:
            return cls(())
        if isinstance(snapshot, ResourceLedger):
            return snapshot
        if isinstance(snapshot, (list, tuple)):
            return cls(snapshot)
        if isinstance(snapshot, Mapping):
            top_app = _record_values(snapshot, ("appCode", "app_code"))
            top_ns = _record_values(snapshot, ("namespace", "nameSpace", "appNameSpace", "app_namespace"))
            for key in ("resources", "records", "ledger", "items", "resourceLedger"):
                rows = snapshot.get(key)
                if isinstance(rows, (list, tuple)):
                    return cls(rows, default_app_code=top_app if isinstance(top_app, str) else None,
                               default_namespace=top_ns if isinstance(top_ns, str) else None)
            return cls((snapshot,), default_app_code=top_app if isinstance(top_app, str) else None,
                       default_namespace=top_ns if isinstance(top_ns, str) else None)
        return cls(())

    def __len__(self) -> int:
        return len(self.records)

    def __iter__(self) -> Iterator[ResourceRecord]:
        return iter(self.records)

    def exact(self, record: ResourceRecord) -> ResourceRecord | None:
        """Return the exactly matching ledger record, if present."""
        for item in self.records:
            if item.key == record.key:
                return item
        return None

    def candidates(self, record: ResourceRecord) -> tuple[ResourceRecord, ...]:
        """Return records with the same specific resourceId (for mismatch detail).

        Sibling resources in the same schema are normal: a model has many property
        records sharing schemaCode but with distinct property resourceIds, and a
        model/form pair can share schemaCode. Those are not ownership evidence or
        a collision. Only a resourceId collision indicates a real conflict.
        """
        return tuple(item for item in self.records
                     if item.resource_id == record.resource_id)

    def for_app(self, app_code: str, namespace: str | None = None) -> tuple[ResourceRecord, ...]:
        """List records owned by an app (optionally namespace); useful for audits."""
        return tuple(r for r in self.records if r.app_code == app_code and
                     (namespace is None or r.namespace == namespace))


def canonical_type(value: Any) -> str:
    """Canonicalise a resource type spelling; return empty string if unknown."""
    return _TYPE_ALIASES.get(normalise_key(value), "")




def _is_safe_resource_id(value: Any) -> bool:
    """Resource ids may include a colon but no path separators or control chars."""
    if not isinstance(value, str) or not value or len(value) > 256:
        return False
    return not any(ord(ch) < 32 or ch.isspace() or ch in "\\/" for ch in value)


def _is_global_type(value: Any, policy: SecurityPolicy) -> bool:
    norm = normalise_key(value)
    if norm in {normalise_key(x) for x in policy.global_resource_types}:
        return True
    # Common fuzzy spellings that are not valid app-scoped resources.
    return norm.startswith("global") or norm.startswith("system") or norm.startswith("tenant")


class ResourceGuard:
    """Fail-closed resource ownership checks against a supplied ledger."""

    def __init__(self, policy: SecurityPolicy | None = None, ledger: Any = None) -> None:
        self.policy = policy or SecurityPolicy.default()
        self._ledger = ResourceLedger.from_snapshot(ledger)

    @property
    def ledger(self) -> ResourceLedger:
        """The active immutable ledger view."""
        return self._ledger

    def load_ledger(self, ledger: Any) -> ResourceLedger:
        """Replace the active ledger from a snapshot/list and return the view."""
        self._ledger = ResourceLedger.from_snapshot(ledger)
        return self._ledger

    # ------------------------------------------------------------------ helpers
    def _ledger_for(self, ledger: Any) -> ResourceLedger:
        if ledger is None:
            return self._ledger
        if isinstance(ledger, ResourceLedger):
            return ledger
        return ResourceLedger.from_snapshot(ledger)

    def lab_schema_codes(self, ledger: Any = None) -> frozenset[str]:
        """Schema codes proven to belong to an authorised scope in the ledger."""
        lv = self._ledger_for(ledger)
        return frozenset(r.schema_code for r in lv.records
                         if self.policy.is_authorized_scope(r.app_code, r.namespace))

    def all_owned_schemas(self, ledger: Any = None) -> frozenset[str]:
        """All schema codes in the ledger (used for reference conflict checks)."""
        return frozenset(r.schema_code for r in self._ledger_for(ledger).records)

    def records_for_schema(self, schema_code: str, ledger: Any = None) -> tuple[ResourceRecord, ...]:
        """Look up ledger rows by schema code."""
        return tuple(r for r in self._ledger_for(ledger).records if r.schema_code == schema_code)

    def is_lab_record(self, record: ResourceRecord) -> bool:
        """True only for an exact ledger record in an authorised scope."""
        return (self.policy.is_authorized_scope(record.app_code, record.namespace) and
                self._ledger.exact(record) is not None)

    # ------------------------------------------------------------------- checks
    def verify_record(self, record: Any, *, operation: str = "write",
                      ledger: Any = None, allow_new_create: bool = False) -> GateDecision:
        """Verify one resource mapping against the ledger.

        Args:
            record: mapping / ResourceRecord with the five ownership fields.
            operation: read-like or write-like (default write).
            ledger: optional per-call ledger override.
            allow_new_create: explicit create-allocation path.  Only an exact
                lab app/namespace and a non-colliding new record are allowed.
        """
        b = DecisionBuilder(operation=str(operation))
        if isinstance(record, ResourceRecord):
            rec = record
        elif isinstance(record, Mapping):
            rec = ResourceRecord.from_mapping(record)
        else:
            rec = None
        if rec is None:
            b.fail("resource_descriptor", codes.RESOURCE_DESCRIPTOR_INVALID,
                   "resource descriptor must contain appCode, namespace, schemaCode, resourceType and resourceId")
            return b.build()

        lv = self._ledger_for(ledger)
        exact = lv.exact(rec)
        access = normalise_access(operation) or "write"

        # Validate shape before trusting any value from it.  Platform
        # resourceIds may contain a namespace-like colon (for example
        # "form:lab_rel_contract"), so only path/control safety is required
        # for resourceId; the other four fields are strict identifiers.
        for fname, value in (("appCode", rec.app_code), ("namespace", rec.namespace),
                             ("schemaCode", rec.schema_code)):
            if not is_safe_identifier(value):
                b.fail("resource_identifier", codes.RESOURCE_DESCRIPTOR_INVALID,
                       "resource %s is missing or not a safe identifier" % fname)
                return b.build()
        if not _is_safe_resource_id(rec.resource_id):
            b.fail("resource_identifier", codes.RESOURCE_DESCRIPTOR_INVALID,
                   "resource resourceId is missing or not a safe identifier")
            return b.build()

        if _is_global_type(rec.resource_type, self.policy):
            b.fail("resource_global", codes.RESOURCE_GLOBAL_CONFIG,
                   "global/system configuration resources are never app-scoped writable resources")
            return b.build()
        ctype = canonical_type(rec.resource_type)
        allowed_types = {canonical_type(t) or normalise_key(t) for t in self.policy.allowed_resource_types}
        if not ctype or ctype not in allowed_types:
            b.fail("resource_type", codes.RESOURCE_TYPE_NOT_ALLOWED,
                   "resourceType is not an allowlisted app-scoped resource type")
            return b.build()
        b.meta("resource_type", ctype)

        if exact is not None:
            if not self.policy.is_authorized_scope(exact.app_code, exact.namespace):
                b.fail("resource_formal", codes.RESOURCE_FORMAL_OR_FOREIGN,
                       "ledger-owned resource belongs to a non-laboratory app or namespace; read-only")
                return b.build()
            if access == "write":
                b.ok("resource_ownership", "resource is an exact ledger-owned laboratory resource")
                return b.build(success_reason="resource ownership proven by exact ledger entry")
            b.ok("resource_ownership", "resource is an exact ledger-owned laboratory resource (read)")
            return b.build(success_reason="resource ownership proven by exact ledger entry")

        # No exact match.  Look for a near match to give a specific denial.
        candidates = lv.candidates(rec)
        if candidates:
            for other in candidates:
                if other.app_code != rec.app_code:
                    b.fail("resource_app_mismatch", codes.RESOURCE_APP_MISMATCH,
                           "resource identifier/schema belongs to another appCode in the ledger")
                    if not self.policy.is_authorized_scope(other.app_code, other.namespace):
                        b.fail("resource_formal", codes.RESOURCE_FORMAL_OR_FOREIGN,
                               "matching ledger resource is outside the authorised laboratory")
                if other.namespace != rec.namespace:
                    b.fail("resource_namespace_mismatch", codes.RESOURCE_NAMESPACE_MISMATCH,
                           "resource namespace does not match the ledger owner")
                if other.schema_code != rec.schema_code:
                    b.fail("resource_schema_mismatch", codes.RESOURCE_SCHEMA_MISMATCH,
                           "schemaCode does not match the ledger resource")
                if canonical_type(other.resource_type) != ctype:
                    b.fail("resource_type_mismatch", codes.RESOURCE_TYPE_MISMATCH,
                           "resourceType does not match the ledger resource")
                if other.resource_id != rec.resource_id:
                    b.fail("resource_id_mismatch", codes.RESOURCE_ID_MISMATCH,
                           "resourceId does not match the ledger resource")
            return b.build()

        # No ledger candidate: fail closed except for an explicit new-create
        # allocation in the lab.  A lab_ prefix alone is never evidence.
        if access == "write" and allow_new_create and self.policy.is_authorized_scope(rec.app_code, rec.namespace):
            # all candidate collisions already returned above; this is new.
            # Require the caller to supply creating intent; it is explicit in
            # the API parameter and derived from kind==...create by RequestGuard.
            b.ok("resource_new", "new resource allocation is confined to the authorised lab and has no ledger collision")
            b.meta("new_resource", True)
            return b.build(success_reason="new laboratory resource creates its own ownership in the lab app scope")

        if not self.policy.is_authorized_scope(rec.app_code, rec.namespace):
            b.fail("resource_formal_scope", codes.RESOURCE_FORMAL_OR_FOREIGN,
                   "resource is not within the laboratory scope and cannot be written")
            return b.build()
        # Same-lab unknown: explicit forged-prefix signal when lab_ is used as
        # supposed proof, plus the generic unknown-ownership denial.
        looks_forged = (rec.schema_code.lower().startswith("lab_") or
                        rec.resource_id.lower().startswith("lab_") or
                        rec.resource_type.lower().startswith("lab_"))
        if looks_forged:
            b.fail("resource_forged_prefix", codes.RESOURCE_FORGED_PREFIX,
                   "a lab_ name prefix is not ownership evidence; the resource is absent from the ledger")
        b.fail("resource_unknown", codes.RESOURCE_UNKNOWN,
               "resource ownership is unknown: no exact ledger/snapshot entry exists; default deny")
        return b.build()

    def check_resource(self, app_code: Any = None, namespace: Any = None, schema_code: Any = None,
                       resource_type: Any = None, resource_id: Any = None, *,
                       operation: str = "write", ledger: Any = None,
                       allow_new_create: bool = False) -> GateDecision:
        """Verify the five-field ownership tuple.

        A mapping may also be passed as the first positional argument
        (app_code=<dict>) for convenience.
        """
        if isinstance(app_code, Mapping) and all(v is None for v in
                (namespace, schema_code, resource_type, resource_id)):
            return self.verify_record(app_code, operation=operation, ledger=ledger,
                                      allow_new_create=allow_new_create)
        rec = {"appCode": app_code, "namespace": namespace, "schemaCode": schema_code,
               "resourceType": resource_type, "resourceId": resource_id}
        return self.verify_record(rec, operation=operation, ledger=ledger,
                                  allow_new_create=allow_new_create)
