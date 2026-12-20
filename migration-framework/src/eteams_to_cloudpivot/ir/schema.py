"""JSON Schema (draft 2020-12) definition + dependency-free offline validator for Source IR v3.

The schema is generated from code so it stays in sync with the envelope contract.
save_schema() writes ../../schemas/source-ir-v3.schema.json (checked in).
The validator implements the JSON-Schema subset used by this schema: $ref, allOf,
anyOf, oneOf, not, type, const, enum, required, properties, additionalProperties,
patternProperties, items, minItems, maxItems, uniqueItems, minLength, maxLength,
pattern. No network and no third-party dependency is required.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .envelope import OBJECT_TYPES, SCHEMA_VERSION, VALIDATION_LEVELS, NORMALIZATION_STATUSES, RESOLUTION_STATUSES

FRAMEWORK_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = FRAMEWORK_ROOT / "schemas" / "source-ir-v3.schema.json"


def _ref(name: str) -> dict:
    return {"$ref": "#/$defs/" + name}


def _arr(ref: str, **kw: Any) -> dict:
    out = {"type": "array", "items": _ref(ref)}
    out.update(kw)
    return out


def _object(object_type: str, extra_required: list[str], extra_props: dict | None = None) -> dict:
    return {
        "allOf": [
            _ref("CommonEnvelope"),
            {
                "type": "object",
                "properties": {"objectType": {"const": object_type}, **(extra_props or {})},
                "required": ["objectType"] + extra_required,
            },
        ]
    }


def build_schema() -> dict:
    s: dict = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:eteams:source-ir:3.0.0",
        "title": "eteams Source IR v3.0.0",
        "description": (
            "Unified, target-neutral Source IR for eteams forms and workflows. "
            "Every core object carries the eleven-field envelope. Extensions are open. "
            "This schema is self-contained and validates offline with the bundled validator."
        ),
        "oneOf": [_ref("FormDocument"), _ref("WorkflowDocument"), _ref("IndexDocument"), _ref("ManifestDocument"), _ref("DeletedFormsDocument"), _ref("MigrationPlanDocument")],
        "$defs": {},
    }
    d = s["$defs"]
    d["EvidenceRef"] = {
        "type": "object",
        "required": ["path", "kind"],
        "properties": {
            "path": {"type": "string", "minLength": 1},
            "pointer": {"type": ["string", "null"]},
            "kind": {"type": "string"},
            "note": {"type": "string"},
        },
    }
    d["DependencyRef"] = {
        "type": "object",
        "required": ["targetResourceId", "relationType", "resolutionStatus"],
        "properties": {
            "targetResourceId": {"type": "string", "minLength": 1},
            "relationType": {"type": "string"},
            "resolutionStatus": {"enum": list(RESOLUTION_STATUSES)},
            "targetName": {"type": ["string", "null"]},
            "targetResourceType": {"type": ["string", "null"]},
            "evidencePath": {"type": ["string", "null"]},
            "detail": {"type": "object"},
        },
    }
    d["UnsupportedProperty"] = {
        "type": "object",
        "required": ["property", "reason"],
        "properties": {"property": {"type": "string"}, "reason": {"type": "string"}},
    }
    d["ValidationStatus"] = {
        "type": "object",
        "required": ["level", "isModelled", "basis"],
        "properties": {
            "level": {"enum": list(VALIDATION_LEVELS)},
            "isModelled": {"type": "boolean"},
            "basis": {"type": "string"},
            "checks": {"type": "array"},
        },
    }
    d["CommonEnvelope"] = {
        "type": "object",
        "required": [
            "schemaVersion", "sourcePlatform", "sourceVersion", "resourceId", "resourceCode",
            "name", "dependencies", "originalEvidence", "normalizationStatus",
            "unsupportedProperties", "validationStatus", "extensions",
        ],
        "properties": {
            "schemaVersion": {"const": SCHEMA_VERSION},
            "sourcePlatform": {"const": "eteams"},
            "sourceVersion": {"type": "string", "minLength": 1},
            "resourceId": {"type": "string", "pattern": "^eteams:"},
            "resourceCode": {"type": ["string", "null"]},
            "name": {"type": ["string", "null"]},
            "dependencies": _arr("DependencyRef"),
            "originalEvidence": _arr("EvidenceRef", minItems=1),
            "normalizationStatus": {"enum": list(NORMALIZATION_STATUSES)},
            "unsupportedProperties": _arr("UnsupportedProperty"),
            "validationStatus": _ref("ValidationStatus"),
            "extensions": {"type": "object", "additionalProperties": True},
        },
    }

    anyv = {"type": ["string", "number", "boolean", "object", "array", "null"]}
    d["ApplicationIR"] = _object("ApplicationIR", ["module", "counts", "resourceIndex"], {
        "module": {"enum": ["workflow", "biaoge", "all"]},
        "counts": {"type": "object"},
        "resourceIndex": {"type": "object"},
    })
    d["DataModelIR"] = _object("DataModelIR", ["formId", "module", "fieldIds", "fieldCount", "tableName"], {
        "formId": {"type": "string"}, "module": {"type": "string"},
        "fieldIds": {"type": "array"}, "fieldCount": {"type": "integer"},
        "tableName": {"type": ["string", "null"]},
    })
    d["FieldIR"] = _object("FieldIR", [
        "fieldId", "formId", "module", "controlType", "typeRaw", "required", "readOnly",
        "hidden", "display", "defaultValue", "options", "optionCount", "templateId",
        "maxLen", "format", "placeholder", "describe", "subTableId", "groupTitle",
        "order", "formula", "conditions", "validation", "relation", "codeSource",
    ], {
        "fieldId": {"type": "string"}, "formId": {"type": "string"}, "module": {"type": "string"},
        "controlType": {"type": ["string", "null"]}, "typeRaw": {"type": ["string", "null"]},
    })
    d["FormIR"] = _object("FormIR", [
        "formId", "module", "designer", "designerLabel", "status", "deleted",
        "categoryId", "categoryName", "pageCount", "dataModelId", "fieldCount",
        "subtableCount", "relatedPanelCount", "relationCount", "formulaCount",
    ], {
        "formId": {"type": "string"}, "module": {"type": "string"},
        "designer": {"type": "string"}, "deleted": {"const": False},
    })
    d["ControlIR"] = _object("ControlIR", ["controlId", "formId", "role", "controlType", "fieldId"], {
        "role": {"enum": ["field", "subtable", "related_panel"]},
        "controlId": {"type": "string"}, "fieldId": {"type": ["string", "null"]},
    })
    d["ControlPropertyIR"] = _object("ControlPropertyIR", [
        "controlId", "controlResourceId", "formId", "propertyKey", "valueType", "value", "present",
    ], {
        "controlId": {"type": "string"}, "controlResourceId": {"type": "string"},
        "propertyKey": {"type": "string"}, "present": {"type": "boolean"},
        "value": anyv,
    })
    d["LayoutIR"] = _object("LayoutIR", [
        "layoutId", "formId", "scope", "designerVersion", "terminalType", "layoutType",
        "pageId", "componentCount",
    ], {})
    d["SubtableIR"] = _object("SubtableIR", [
        "subTableId", "formId", "module", "name", "controlType", "typeRaw",
        "fieldIds", "fieldCount", "properties",
    ], {})
    d["RelatedPanelIR"] = _object("RelatedPanelIR", [
        "panelId", "subTableId", "formId", "module", "name", "controlType", "typeRaw",
        "targetFormId", "targetFormName", "targetModule", "targetDataset",
        "bindLinkToDataSet", "datasetFieldCount", "properties",
    ], {})
    d["RelationIR"] = _object("RelationIR", [
        "relationId", "formId", "module", "sourceFieldId", "sourceFieldName", "kind",
        "targetFormId", "targetFormName", "filterParams", "filterQueryParams",
        "conditionOperate", "isAllFormData", "fieldIds", "selectColumn", "columnFields",
        "relateField", "dataTitle", "isAddForRelation",
    ], {})
    d["FormulaIR"] = _object("FormulaIR", [
        "formulaId", "formId", "module", "ownerFieldId", "ownerFieldName", "name",
        "expressionText", "bodyAvailable", "parameters", "returnType", "execute",
        "designerVersion",
    ], {})
    d["WorkflowIR"] = _object("WorkflowIR", [
        "workflowId", "workflowName", "designerVersion", "status", "statusText",
        "categoryId", "categoryName", "basic", "formBinding", "nodeCount", "edgeCount",
        "conditionCount",
    ], {})
    d["WorkflowNodeIR"] = _object("WorkflowNodeIR", [
        "nodeId", "workflowId", "nodeName", "nodeType", "nodeTypeName", "nodeAttribute",
        "position", "operatorSummary", "operatorGroups", "fieldPermissionId",
        "nodeSettings", "layoutSettings", "flags",
    ], {})
    d["WorkflowEdgeIR"] = _object("WorkflowEdgeIR", [
        "edgeId", "workflowId", "name", "source", "target", "sourceName", "targetName",
        "orderId", "flags", "conditionKey", "condition", "tipsInfo", "conditions",
    ], {})
    d["PermissionIR"] = _object("PermissionIR", [
        "permissionId", "scope", "formId", "nodeId", "workflowId", "allFieldIds",
        "readFieldIds", "writeFieldIds", "disabledWriteFieldIds", "defaultPropFieldIds",
        "readonlyFieldCount",
    ], {})
    d["ViewIR"] = _object("ViewIR", ["viewId", "formId", "module", "kind", "availability"], {})
    d["BusinessRuleIR"] = _object("BusinessRuleIR", ["ruleId", "kind", "scope", "expressionText"], {})
    d["DataRuleIR"] = _object("DataRuleIR", ["ruleId", "kind", "scope", "fieldId", "rule"], {})
    d["ActionIR"] = _object("ActionIR", ["actionId", "kind", "scope", "ownerId", "entries"], {})
    d["DependencyIR"] = _object("DependencyIR", [
        "dependencyId", "fromResourceId", "fromResourceType", "toResourceId",
        "toResourceType", "relationType", "resolutionStatus",
    ], {})
    d["MigrationPlanIR"] = _object("MigrationPlanIR", [
        "planId", "scope", "phases", "resourceOrder", "blockingDependencies", "policy",
    ], {})

    def doc(doc_type: str, required: list[str], props: dict) -> dict:
        return {
            "type": "object",
            "required": ["schemaVersion", "documentType", "generatedAt", "generator"] + required,
            "properties": {
                "schemaVersion": {"const": SCHEMA_VERSION},
                "documentType": {"const": doc_type},
                "generatedAt": {"type": "string", "minLength": 1},
                "generator": {"type": "string"},
                **props,
                "extensions": {"type": "object", "additionalProperties": True},
            },
        }

    d["FormDocument"] = doc("source-ir.form", ["snapshot", "form", "dataModel", "fields", "controls", "controlProperties", "layouts", "subtables", "relatedPanels", "relations", "formulas", "permissions", "views", "businessRules", "dataRules", "actions", "dependencies", "coverage"], {
        "snapshot": {"type": "object"}, "form": _ref("FormIR"), "dataModel": _ref("DataModelIR"),
        "fields": _arr("FieldIR"), "controls": _arr("ControlIR"), "controlProperties": _arr("ControlPropertyIR"),
        "layouts": _arr("LayoutIR"), "subtables": _arr("SubtableIR"), "relatedPanels": _arr("RelatedPanelIR"),
        "relations": _arr("RelationIR"), "formulas": _arr("FormulaIR"), "permissions": _arr("PermissionIR"),
        "views": _arr("ViewIR"), "businessRules": _arr("BusinessRuleIR"), "dataRules": _arr("DataRuleIR"),
        "actions": _arr("ActionIR"), "dependencies": _arr("DependencyIR"), "coverage": {"type": "object"},
    })
    d["WorkflowDocument"] = doc("source-ir.workflow", ["snapshot", "workflow", "nodes", "edges", "permissions", "businessRules", "actions", "dataRules", "dependencies", "coverage"], {
        "snapshot": {"type": "object"}, "workflow": _ref("WorkflowIR"), "nodes": _arr("WorkflowNodeIR"),
        "edges": _arr("WorkflowEdgeIR"), "permissions": _arr("PermissionIR"),
        "businessRules": _arr("BusinessRuleIR"), "actions": _arr("ActionIR"),
        "dataRules": _arr("DataRuleIR"), "dependencies": _arr("DependencyIR"), "coverage": {"type": "object"},
    })
    d["IndexDocument"] = doc("source-ir.index", ["snapshot", "applications", "forms", "workflows", "deletedForms", "dependencySummary", "coverage"], {
        "snapshot": {"type": "object"}, "applications": _arr("ApplicationIR"),
        "forms": {"type": "array"}, "workflows": {"type": "array"},
        "deletedForms": {"type": "object"}, "dependencySummary": {"type": "object"},
        "coverage": {"type": "object"},
    })
    d["ManifestDocument"] = doc("source-ir.manifest", ["buildId", "counts", "files", "upstream"], {
        "buildId": {"type": "string"}, "counts": {"type": "object"},
        "files": {"type": "array"}, "upstream": {"type": "array"},
    })
    d["DeletedFormsDocument"] = doc("source-ir.deleted-forms", ["total", "deleted", "items", "policy"], {
        "total": {"type": "integer"}, "deleted": {"type": "integer"}, "items": {"type": "array"},
    })
    d["MigrationPlanDocument"] = doc("source-ir.migration-plan", ["migrationPlan"], {
        "migrationPlan": _ref("MigrationPlanIR"),
    })
    return s


def save_schema(path: str | Path | None = None) -> Path:
    p = Path(path) if path else SCHEMA_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(build_schema(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def load_schema(path: str | Path | None = None) -> dict:
    p = Path(path) if path else SCHEMA_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def _type_ok(value: Any, t: str) -> bool:
    if t == "null":
        return value is None
    if t == "boolean":
        return isinstance(value, bool)
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "string":
        return isinstance(value, str)
    if t == "array":
        return isinstance(value, list)
    if t == "object":
        return isinstance(value, dict)
    return True


def _resolve(ref: str, root: dict) -> Any:
    if not ref.startswith("#/"):
        raise ValueError("only local $ref supported: " + ref)
    cur: Any = root
    for token in ref[2:].split("/"):
        cur = cur[token.replace("~1", "/").replace("~0", "~")]
    return cur


def validate(instance: Any, schema: dict | None = None, root: dict | None = None, path: str = "$") -> list[str]:
    """Return a list of human-readable validation errors (empty === valid)."""
    if schema is None:
        schema = load_schema()
    if root is None:
        root = schema
    if schema is True:
        return []
    if schema is False:
        return [path + ": schema is false"]
    errors: list[str] = []
    if "$ref" in schema:
        target = _resolve(schema["$ref"], root)
        errors.extend(validate(instance, target, root, path))
        # in draft 2020-12 sibling keywords also apply; our schema only uses bare $ref
        if len(schema) == 1:
            return errors
    for sub in schema.get("allOf", []):
        errors.extend(validate(instance, sub, root, path))
    if "anyOf" in schema and not any(not validate(instance, sub, root, path) for sub in schema["anyOf"]):
        errors.append(path + ": anyOf failed")
    if "oneOf" in schema:
        matched = sum(1 for sub in schema["oneOf"] if not validate(instance, sub, root, path))
        if matched != 1:
            errors.append(path + f": oneOf matched {matched} branches")
    if "not" in schema and not validate(instance, schema["not"], root, path):
        errors.append(path + ": not failed")
    if "const" in schema and instance != schema["const"]:
        errors.append(path + ": const mismatch")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(path + ": value not in enum")
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_type_ok(instance, t) for t in types):
            errors.append(path + f": expected type {schema['type']}, got {type(instance).__name__}")
            return errors
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(path + ": missing required " + key)
        props = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        pats = schema.get("patternProperties", {})
        for key, value in instance.items():
            if key in props:
                errors.extend(validate(value, props[key], root, path + "/" + str(key)))
                continue
            matched = False
            for pattern, subschema in pats.items():
                if re.search(pattern, key):
                    matched = True
                    errors.extend(validate(value, subschema, root, path + "/" + str(key)))
            if matched:
                continue
            if extra is False:
                errors.append(path + ": additional property not allowed: " + str(key))
            elif isinstance(extra, dict):
                errors.extend(validate(value, extra, root, path + "/" + str(key)))
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(path + ": minItems failed")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(path + ": maxItems failed")
        if schema.get("uniqueItems") and len({json.dumps(x, sort_keys=True, ensure_ascii=False) for x in instance}) != len(instance):
            errors.append(path + ": uniqueItems failed")
        items = schema.get("items")
        if isinstance(items, dict):
            for i, value in enumerate(instance):
                errors.extend(validate(value, items, root, path + f"/{i}"))
        elif isinstance(items, list):
            for i, value in enumerate(instance[: len(items)]):
                errors.extend(validate(value, items[i], root, path + f"/{i}"))
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(path + ": minLength failed")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(path + ": maxLength failed")
        if "pattern" in schema and re.search(schema["pattern"], instance) is None:
            errors.append(path + ": pattern failed")
    return errors


def validate_document(document: dict, schema: dict | None = None) -> list[str]:
    """Validate a top-level Source IR artifact document against the root schema."""
    if schema is None:
        schema = load_schema()
    return validate(document, schema, schema, "$")


if __name__ == "__main__":
    out = save_schema()
    print("schema written:", out)
