# USER GUIDE — ROUND3 alpha build

## Current supported/verified scope

- **Verified P0 layout scope for the five HR migration forms**: source layout tree → 24-grid target rows, native 200 Group Title / 202 Description controls, unique-code binding for duplicate display labels, PC designer/API readback at draft/published state.
- **Verified normalizations**: 8 TextArea widget `maxLength=200`; 3 `describe→tips`; remove one invented Mobile regexp; 3 subtables rows/showTotal/importable/widths.
- **Verified fix**: workflow scaffold `buttonPermission.containerCode` rebound from `lab_wf0_model` to the five real target model codes (29 refs), with graph/participants/rules/field-permission flags unchanged.
- Deterministic offline helpers are importable:
  - `from eteams_to_cloudpivot.layouts import extract_source_layout, compile_target_layout`
  - `from eteams_to_cloudpivot.builders.field_normalizations import apply_field_normalizations, apply_subtable_normalizations`
  - `from eteams_to_cloudpivot.builders.workflow_normalizations import repair_workflow_container_references`

## Not yet supported/verified (do not rely on)

- Full configuration acceptance: workflow node field permissions, approver/hierarchy/return semantics, Money semantics, schema `propertyLength`, remaining form settings.
- Target permission setup for ceshi01/02/03 and negative tests.
- Runtime business submission/approval, mobile layout.
- Native ZIP import/roundtrip (`native_import_verified=false`, `native_roundtrip_verified=false`, `api_compensated_roundtrip_verified=false`).
- Independent Skill installation / WorkBuddy / DSH invocation.
- CLI has **no** `migrate/import/export/roundtrip/skill` commands; `validate` still echoes old report and `apply --dry-run` is not a ScopeGuard check. Real writes must use PlanExecutor with explicit Scope/SecurityGate, not a hand-written POST.

## Recommended reading order

1. `MIGRATION_FINAL_REPORT.md`
2. `FORM_LAYOUT_VERIFICATION.md`
3. `APPLICATION_MIGRATION_ACCEPTANCE.md`
4. `ROUND3_FINAL_STATUS.json`
5. `SOURCE_TARGET_APPLICATION_DIFF.md`
6. Detailed domain audits: `migration-framework/closure/round3/agents/a1..a6/`

## Reproducing the next phase

Start from `ROUND3_FINAL_STATUS.json.blockingReasons` and `FINAL_COMPARISON_REPORT.md §7`. Any follow-up real write needs a new hash-bound plan, fresh read-only scope check, preflight + SecurityGate dry-run, then execution and independent readback. Do not reuse an already-completed plan as authorization for a different payload.
