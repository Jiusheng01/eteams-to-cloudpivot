"""Deterministic Source IR v3 normalizers and builder API.

Caller entry points (no CLI main change required):
    from eteams_to_cloudpivot.normalizers import build_source_ir
    result = build_source_ir()                 # writes artifacts/source-ir + reports
    from eteams_to_cloudpivot.normalizers import build_context, normalize_form, normalize_workflow
    ctx = build_context(); doc = normalize_form(form, ctx); wdoc = normalize_workflow(workflow, ctx)

CLI-equivalent module entry (lead may wire into cli/main.py):
    python -m eteams_to_cloudpivot.normalizers.build
"""
from .source_ir import (  # noqa: F401
    build_context, normalize_form, normalize_workflow, normalize_forms, normalize_workflows,
    make_dependency_ir, make_dependency_id, resolve_form_target, GENERATOR,
)
from .build import build_source_ir, ARTIFACTS_ROOT, REPORTS_ROOT  # noqa: F401

build_all = build_source_ir

__all__ = [
    "build_context", "normalize_form", "normalize_workflow", "normalize_forms",
    "normalize_workflows", "build_source_ir", "build_all", "ARTIFACTS_ROOT", "REPORTS_ROOT",
]
