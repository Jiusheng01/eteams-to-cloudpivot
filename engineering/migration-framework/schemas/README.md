# Source IR v3 schema (draft 2020-12, offline)

`source-ir-v3.schema.json` is the normative structural contract for the eteams Source IR v3.
It is self-contained (local `$ref` only) and validated offline by `eteams_to_cloudpivot.ir.schema.validate_document`.
No third-party JSON Schema package is required.

## Files

- `source-ir-v3.schema.json` — `$id: urn:eteams:source-ir:3.0.0`; root `oneOf` FormDocument | WorkflowDocument | IndexDocument | ManifestDocument | DeletedFormsDocument | MigrationPlanDocument.
- `../src/eteams_to_cloudpivot/ir/envelope.py` — envelope builder (`envelope(...)`, `evidence(...)`, `dependency_ref(...)`) and enum constants.
- `../src/eteams_to_cloudpivot/ir/schema.py` — `build_schema()`, `save_schema()`, `load_schema()`, `validate(instance, schema)`, `validate_document(document)`.
- `../src/eteams_to_cloudpivot/ir/models.py` — `OBJECT_MODEL_REGISTRY` (21 object models) and `IRRecord` serializable record.
- `../src/eteams_to_cloudpivot/ir/serialize.py` — canonical JSON / sha256 / write_json.
- `../src/eteams_to_cloudpivot/ir/migrate.py` — v1 → v3 legacy-adapter migration, v2 → v3, `detect_version`.
- `../src/eteams_to_cloudpivot/normalizers/source_ir.py` — deterministic form/workflow normalizers.
- `../src/eteams_to_cloudpivot/normalizers/build.py` — `build_source_ir()` full build + reports.

## Common envelope (every one of the 21 object types)

Every core object carries:

`schemaVersion` (const 3.0.0), `sourcePlatform` (const eteams), `sourceVersion`, `resourceId`, `resourceCode`, `name`, `dependencies[]`, `originalEvidence[]`, `normalizationStatus`, `unsupportedProperties[]`, `validationStatus`, `extensions` (open object).

`validationStatus` is `{ level, isModelled, basis }`: **isModelled is separate from the validation level**.
Levels used in these artifacts: `sample_verified` (source-response derived), `static_verified` (derived index), `needs_dependency` (unresolved dependency edges), `not_verified` (explicit placeholders). No `save_verified`/`export_verified`/`import_verified`/`runtime_verified` is claimed.

`normalizationStatus`: `normalized` | `partial` | `not_modelled` | `excluded`.
`extensions` is always open (`additionalProperties: true`); unknown vendor keys live under `extensions.eteams` (e.g. `rawConfig`, `xmlAttrs`, menus).

## 21 object types (`$defs`)

`ApplicationIR`, `DataModelIR`, `FieldIR`, `FormIR`, `ControlIR`, `ControlPropertyIR`, `LayoutIR`, `SubtableIR`, `RelatedPanelIR`, `RelationIR`, `FormulaIR`, `WorkflowIR`, `WorkflowNodeIR`, `WorkflowEdgeIR`, `PermissionIR`, `ViewIR`, `BusinessRuleIR`, `DataRuleIR`, `ActionIR`, `DependencyIR`, `MigrationPlanIR`.

Each object definition is `allOf: [CommonEnvelope, {objectType const, type-specific required fields}]`.

Key semantics:
- `RelatedPanelIR` is used for cross-table `SubTableControl` (dataset → form) and is **not** a DataTable; ordinary embedded subtables are `SubtableIR` with controlType DataTable.
- `FormulaIR.bodyAvailable=false` + `expressionText: null` + `unsupportedProperties` when only the new-designer ffExpress reference exists.
- `ViewIR` objects in the generated artifacts are explicit `not_modelled` placeholders (view config was not collected).
- `BusinessRuleIR` on forms is an explicit `not_modelled` placeholder; on workflow edges it is a real condition (conditionCn expression).
- `DependencyIR.resolutionStatus` ∈ resolved | unresolved | deleted_excluded | not_applicable | external. Deleted catalog forms are separate statistics and never counted as unresolved dependencies.

## Offline validation

```python
from eteams_to_cloudpivot.ir.schema import load_schema, validate_document
schema = load_schema()
errors = validate_document(doc, schema)   # [] == valid; no network, no third-party packages
```

`save_schema()` regenerates `source-ir-v3.schema.json` from code. Rebuild artifacts with:

```bash
cd migration-framework
set PYTHONPATH=src
python -m eteams_to_cloudpivot.normalizers.build
python -m unittest discover -s tests/unit -p 'test_ir*.py' -v
```

## Version migration

`eteams_to_cloudpivot.ir.migrate.migrate_document(doc)` accepts v1 collector documents (`irVersion: 1.0`, formDocument/workflowDocument) and returns a v3 `source-ir.legacy-adapter` document: the whole v1 body is preserved verbatim in `extensions.legacyV1`; the v3 envelope is derived from v1 identity/source/rawRefs. v2.0.0 → 3.0.0 upgrades `schemaVersion`; calling on an existing 3.0.0 document is an idempotent deep copy.

## Generated artifact sizes / counts (snapshot 2026-12-18T17:51:24)

- 157 form documents (115 new designer, 42 old designer) + 66 workflow documents + index + manifest + deleted-forms + migration-plan
- 2655 FieldIR; 2704 ControlIR; 50445 ControlPropertyIR; 30 SubtableIR; 19 RelatedPanelIR (12 new + 7 old); 423 RelationIR; 50 FormulaIR (50 bodies); 4888 DataRuleIR; 157 ViewIR placeholders
- 339 WorkflowNodeIR; 301 WorkflowEdgeIR; 34 condition BusinessRuleIR; 339 PermissionIR; 339 ActionIR
- 334 dependency edges (315 resolved / 19 unresolved); unresolved = 12 external_related_detail + 3 related_workflow + 1 related_panel_dataset + 3 workflow_primary_form
- 23 deleted forms excluded from Source IR and from unresolved dependency counts
