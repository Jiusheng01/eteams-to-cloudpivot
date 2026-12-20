"""Source IR v3 core: envelope, models, schema, offline validation, migration."""
from .envelope import (  # noqa: F401
    SCHEMA_VERSION, SOURCE_PLATFORM, OBJECT_TYPES, VALIDATION_LEVELS,
    NORMALIZATION_STATUSES, RESOLUTION_STATUSES, evidence, dependency_ref,
    validation_status, unspecified, envelope,
)
from .schema import build_schema, load_schema, save_schema, validate, validate_document, SCHEMA_PATH  # noqa: F401
from .serialize import canonical_json, sha256_json, write_json, read_json  # noqa: F401
from .migrate import migrate_document, detect_version, migrate_v1_document  # noqa: F401
from .models import OBJECT_MODEL_REGISTRY, IRRecord  # noqa: F401

__all__ = [
    "SCHEMA_VERSION", "SOURCE_PLATFORM", "OBJECT_TYPES", "VALIDATION_LEVELS",
    "NORMALIZATION_STATUSES", "RESOLUTION_STATUSES", "evidence", "dependency_ref",
    "validation_status", "unspecified", "envelope", "build_schema", "load_schema",
    "save_schema", "validate", "validate_document", "SCHEMA_PATH", "canonical_json",
    "sha256_json", "write_json", "read_json", "migrate_document", "detect_version",
    "migrate_v1_document", "OBJECT_MODEL_REGISTRY", "IRRecord",
]
