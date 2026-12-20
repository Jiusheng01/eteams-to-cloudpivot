"""Offline native-ZIP inspection and import planning (NO network writes).

This package turns previously gathered js-reverse evidence into reusable,
fail-closed Python objects.  It only parses local ZIP bytes and produces an
inspection record plus an import *plan* (a payload draft and a codeMap draft).
It never sends an HTTP request and never claims that an L5 import happened.
"""

from .native_zip import NativeZipInspector, ZipInspection, MemberInfo
from .import_planner import ImportPlanner, ImportPlan
from .protocol import (
    IMPORT_ENDPOINTS,
    UPLOAD_ENDPOINTS,
    PAYLOAD_FIELDS,
    CODEMAP_SHAPES,
    IMPORT_STATUS_STATES,
    ERROR_TYPE_MAP,
    TARGET_APP_CODE,
    TARGET_NAMESPACE,
    CONFLICT_POLICIES,
    ISOLATION_PROOF_CONDITIONS,
)

__all__ = [
    "NativeZipInspector",
    "ZipInspection",
    "MemberInfo",
    "ImportPlanner",
    "ImportPlan",
    "IMPORT_ENDPOINTS",
    "UPLOAD_ENDPOINTS",
    "PAYLOAD_FIELDS",
    "CODEMAP_SHAPES",
    "IMPORT_STATUS_STATES",
    "ERROR_TYPE_MAP",
    "TARGET_APP_CODE",
    "TARGET_NAMESPACE",
    "CONFLICT_POLICIES",
    "ISOLATION_PROOF_CONDITIONS",
]
