"""CloudPivot application permission reverse-engineering + migration module (v3.0.0-alpha)."""
from .ir import (  # noqa: F401
    IR_SCHEMA_VERSION, DATA_SCOPE_BY_CODE, DATA_SCOPE_CODE, DATA_SCOPE_ZH,
    VIEW_BUTTON_CODES, FORM_BUTTON_CODES, SUBTABLE_BUTTON_CODES, BUSINESS_INVOKE_CODES,
    canonical_json, sha256_of, ir_from_group, model_ir_from_detail,
    catalog_from_bizproperties, expected_full_ir, expected_full_model,
)
from .builder import (  # noqa: F401
    build_function_dto, apply_full_target, build_group_shell_payload, build_status_payload,
)
from .diff import (  # noqa: F401
    diff_permission_ir, unexpected_permissions, gaps_by_model, changed_models,
    summary, incremental_repair_plan,
)
from .executor import PermissionAPIExecutor, PermissionScopeError, PermissionAPIError  # noqa: F401
