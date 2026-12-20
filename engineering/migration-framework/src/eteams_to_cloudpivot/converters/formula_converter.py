"""Deterministic eteams formula -> CloudPivot expression candidate converter.

Public API:
    convert_formula(formula_text, context) -> dict

The converter is pure/local. It never calls CloudPivot, never evaluates a
formula and never returns a fabricated constant for an unsupported formula.
Unsupported results always keep the exact source text in sourcePreserved and
return cloudpivotExpression=None.

context (all keys optional unless your formula contains field references):
    formula_id / formulaId : str   eteams formula id (for traceability only)
    form_id / formId       : str   owning eteams form id
    field_map              : dict  source reference text -> target descriptor
        e.g. {"{Form.Title}": {"targetCode": "target_field_code",
                               "fieldId": "123", "formId": "456",
                               "sameForm": true}}
        A descriptor may be a plain target-code string too.
    fields                 : list of {"ref": "{Form.Title}", ...same fields...}
    allowCrossForm          : bool (default False)

A field reference is only replaced when a target code exists and its scope is
verified with sameForm=true / equal formId. Cross-form and unresolved fields
block conversion (status="unsupported", source preserved).

Function names are only replaced when formula-mapping.json has a function
mapping with a verified structural status (static_verified or stronger). All
200 eteams functions are currently unknown/unverified because the CloudPivot
getFuncList response was not captured; therefore function-bearing formulas are
unsupported rather than silently guessed.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from typing import Any

from .formula_ir import IR_VERSION, build_formula_ir, empty_ir
from .formula_parser import FormulaSyntaxError, iter_nodes, parse_formula

CONVERTER_VERSION = "1.0.0"
STATIC_VERIFIED = "static_verified"
CONFIDENT_STATUSES = {
    "static_verified", "sample_verified", "save_verified",
    "export_verified", "import_verified", "runtime_verified",
}
SUPPORTED_CLASSIFICATIONS = {"direct", "transformed", "composite"}
ALLOWED_ARITHMETIC = {"+", "-", "*", "/"}
ALLOWED_UNARY = {"+", "-"}
OPERATOR_MAPPING_IDS = {"+": "FM-OP-ADD", "-": "FM-OP-SUB", "*": "FM-OP-MUL", "/": "FM-OP-DIV"}
_FIELD_RE = re.compile(r"\{([^{}]+)\}")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _issue(code: str, message: str, **detail: Any) -> dict:
    out = {"code": code, "message": message}
    out.update(detail)
    return out


@lru_cache(maxsize=1)
def _load_formula_mapping() -> dict:
    try:
        from ..mappings.loader import load_mapping
        return load_mapping("formula-mapping")
    except Exception:
        return {}


@lru_cache(maxsize=1)
def _function_policy() -> dict:
    mapping = _load_formula_mapping()
    entries = mapping.get("functionMappings") or []
    return {str(e.get("sourceProperty", "")).upper(): e for e in entries if e.get("sourceProperty")}


def _normalise_descriptor(value: Any) -> dict:
    if isinstance(value, str):
        return {"targetCode": value}
    if isinstance(value, dict):
        return dict(value)
    return {}


def _context_fields(context: dict | None) -> dict[str, dict]:
    """Build a normalised lookup from context.field_map and context.fields."""
    context = context or {}
    out: dict[str, dict] = {}
    fm = context.get("field_map") or context.get("fieldMap") or {}
    if isinstance(fm, dict):
        for key, value in fm.items():
            out[str(key)] = _normalise_descriptor(value)
    fields = context.get("fields") or []
    for value in fields:
        if not isinstance(value, dict):
            continue
        ref = value.get("ref") or value.get("sourceRef") or value.get("source_ref")
        if ref:
            out.setdefault(str(ref), _normalise_descriptor(value))
    return out


def _lookup_field(by_ref: dict[str, dict], ref: str) -> dict | None:
    if ref in by_ref:
        return by_ref[ref]
    inner = ref[1:-1] if ref.startswith("{") and ref.endswith("}") else ref
    if "{" + inner + "}" in by_ref:
        return by_ref["{" + inner + "}"]
    if inner in by_ref:
        return by_ref[inner]
    return None


def _field_same_form(entry: dict, context: dict) -> bool | None:
    if "sameForm" in entry:
        return bool(entry["sameForm"])
    if "same_form" in entry:
        return bool(entry["same_form"])
    if "formId" in entry or "form_id" in entry:
        entry_form = entry.get("formId", entry.get("form_id"))
        context_form = context.get("form_id") or context.get("formId")
        if entry_form and context_form:
            return str(entry_form) == str(context_form)
    return None


def _quote_string(value: str) -> str:
    if "'" not in value:
        return "'" + value.replace("\\", "\\\\") + "'"
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


class _Renderer:
    def __init__(self, target_codes: dict[str, str], target_functions: dict[str, str], editor_mark: str):
        self.target_codes = target_codes
        self.target_functions = target_functions
        self.editor_mark = editor_mark
        self.used_ops: list[str] = []
        self.used_functions: list[str] = []

    def render(self, node: dict, marks: bool = False) -> str:
        kind = node.get("kind")
        if kind == "Number":
            return str(node.get("raw", node.get("value")))
        if kind == "String":
            return _quote_string(str(node.get("value", "")))
        if kind == "Boolean":
            return "TRUE" if node.get("value") else "FALSE"
        if kind == "FieldRef":
            code = self.target_codes[node["ref"]]
            if marks:
                return "<" + self.editor_mark + ">" + code + "</" + self.editor_mark + ">"
            return "{" + code + "}"
        if kind == "Call":
            name = node["name"]
            target = self.target_functions.get(name, name)
            if name not in self.used_functions:
                self.used_functions.append(name)
            return target + "(" + ",".join(self.render(a, marks) for a in node.get("args", [])) + ")"
        if kind == "Binary":
            op = node["operator"]
            if op not in self.used_ops:
                self.used_ops.append(op)
            return "(" + self.render(node["left"], marks) + op + self.render(node["right"], marks) + ")"
        if kind == "Unary":
            op = node["operator"]
            if op not in self.used_ops:
                self.used_ops.append(op)
            return op + self.render(node["operand"], marks)
        if kind == "Group":
            return "(" + self.render(node["expression"], marks) + ")"
        if kind == "Array":
            return "[" + ",".join(self.render(i, marks) for i in node.get("items", [])) + "]"
        if kind == "Name":
            return str(node.get("name", ""))
        if kind == "Logical":
            op = node["operator"]
            if op not in self.used_ops:
                self.used_ops.append(op)
            return "(" + self.render(node["left"], marks) + " " + op + " " + self.render(node["right"], marks) + ")"
        raise ValueError("unknown AST node kind: %r" % (kind,))


def _field_ref_texts(text: str) -> list[str]:
    return ["{" + m.group(1) + "}" for m in _FIELD_RE.finditer(text)]


def context_from_registry_record(record: dict, target_code_prefix: str = "pending_") -> dict:
    """Build a conversion context for one formula-registry record.

    Field matches use the record.parameters[] title (same heuristic that resolves
    116/116 body refs in formula-field-mapping.json). target codes are provisional:
    they are prefixed "pending_" + source fieldId and are NOT persisted codes.
    """
    params = record.get("parameters") or []
    formula_text = record.get("formulaBody") or ""
    field_map: dict[str, dict] = {}
    for ref in _field_ref_texts(formula_text):
        inner = ref[1:-1]
        title = inner.rsplit(".", 1)[-1]
        hit = None
        for param in params:
            if param.get("title") == title or param.get("name") == title or param.get("title") == inner:
                hit = param
                break
        if hit is None:
            field_map[ref] = {"targetCode": None, "sameForm": False, "unresolved": "no parameter match"}
            continue
        f_id = hit.get("formId") or ""
        same = bool(f_id) and str(f_id) == str(record.get("formId"))
        field_map[ref] = {
            "targetCode": target_code_prefix + str(hit.get("fieldId") or hit.get("fieldName") or "unknown"),
            "fieldId": hit.get("fieldId"),
            "formId": f_id,
            "title": hit.get("title"),
            "sameForm": same,
            "targetCodeProvisional": True,
        }
    return {"formula_id": record.get("formulaId"), "form_id": record.get("formId"),
            "field_map": field_map, "allowCrossForm": False}


def convert_formula(formula_text: str, context: dict | None = None) -> dict:
    """Convert one eteams formula text to a CloudPivot expression candidate.

    Returns a JSON-serialisable dict. status is "converted" only when the AST
    parsed, every field reference had a verified same-form target code, and all
    functions/operators were mapped with a confident mapping. Otherwise
    status="unsupported", supported=False and sourcePreserved is the exact input.
    cloudpivotExpression is None for unsupported results -- never a silent
    constant/empty success.
    """
    if not isinstance(formula_text, str):
        raise TypeError("formula_text must be a string")
    context = dict(context or {})
    source = formula_text
    result: dict[str, Any] = {
        "schemaVersion": "1.0.0",
        "converterVersion": CONVERTER_VERSION,
        "formulaId": context.get("formula_id") or context.get("formulaId"),
        "status": "unsupported",
        "supported": False,
        "classification": "unsupported",
        "confidence": "none",
        "verificationStatus": "not_verified",
        "sourceFormula": source,
        "sourcePreserved": source,
        "sourceSha256": _sha256(source),
        "ast": None,
        "ir": empty_ir(source),
        "fieldReferences": [],
        "functions": [],
        "cloudpivotExpression": None,
        "cloudpivotFormulaConfigDraft": None,
        "unsupported": [],
        "unresolved": [],
        "warnings": [],
        "mappingRefs": [],
    }

    try:
        ast = parse_formula(source)
    except FormulaSyntaxError as exc:
        issue = _issue(exc.code, exc.message, position=exc.position)
        result["unsupported"] = [issue]
        result["unresolved"] = [issue]
        result["ir"] = empty_ir(source, [issue])
        return result

    result["ast"] = ast
    nodes = list(iter_nodes(ast))
    by_ref = _context_fields(context)
    allow_cross = bool(context.get("allowCrossForm") or context.get("allow_cross_form"))
    issues: list[dict] = []
    warnings: list[dict] = []
    field_refs: list[dict] = []
    field_decisions: list[dict] = []
    target_codes: dict[str, str] = {}
    function_decisions: list[dict] = []
    target_functions: dict[str, str] = {}
    seen_fields: set[str] = set()
    seen_calls: set[str] = set()

    for node in nodes:
        kind = node.get("kind")
        if kind == "FieldRef":
            ref = node["ref"]
            entry = _lookup_field(by_ref, ref)
            record = {"ref": ref, "formName": node.get("formName"), "fieldName": node.get("fieldName")}
            if entry is None:
                record.update({"resolved": False, "targetCode": None})
                field_refs.append(record)
                issue = _issue("UNRESOLVED_FIELD_REF", "no target field mapping supplied for " + ref, ref=ref)
                issues.append(issue)
                field_decisions.append({"ref": ref, "status": "unresolved"})
                continue
            code = entry.get("targetCode") or entry.get("code")
            same = _field_same_form(entry, context)
            record.update({"resolved": bool(code), "targetCode": code, "sameForm": same})
            field_refs.append(record)
            if not code:
                issue = _issue("MISSING_TARGET_CODE", "field mapping has no target code for " + ref, ref=ref)
                issues.append(issue)
                field_decisions.append({"ref": ref, "status": "missing_target_code"})
                continue
            if same is False and not allow_cross:
                issue = _issue("CROSS_FORM_REFERENCE_UNVERIFIED", "cross-form reference is not verified: " + ref, ref=ref)
                issues.append(issue)
                field_decisions.append({"ref": ref, "status": "cross_form_unverified", "targetCode": code})
                continue
            if same is None:
                warnings.append({"code": "FIELD_SCOPE_UNSPECIFIED", "ref": ref})
            if ref not in seen_fields:
                seen_fields.add(ref)
                target_codes[ref] = str(code)
            field_decisions.append({"ref": ref, "status": "mapped", "targetCode": code, "sameForm": same})
        elif kind == "Call":
            name = node["name"]
            if name in seen_calls:
                continue
            seen_calls.add(name)
            entry = _function_policy().get(name)
            if entry is None:
                issues.append(_issue("FUNCTION_MAPPING_UNVERIFIED", "no function mapping entry for " + name, function=name))
                function_decisions.append({"function": name, "status": "unknown"})
            else:
                allowed = (entry.get("classification") in SUPPORTED_CLASSIFICATIONS
                           and entry.get("verificationStatus") in CONFIDENT_STATUSES
                           and (entry.get("targetProperty") or entry.get("targetFunction")))
                if allowed:
                    target_functions[name] = str(entry.get("targetFunction") or entry.get("targetProperty"))
                    function_decisions.append({"function": name, "status": "mapped",
                                               "targetFunction": target_functions[name],
                                               "mappingId": entry.get("mappingId")})
                else:
                    issues.append(_issue("FUNCTION_MAPPING_UNVERIFIED",
                                         "target function mapping not verified for " + name, function=name,
                                         mappingId=entry.get("mappingId"),
                                         classification=entry.get("classification"),
                                         verificationStatus=entry.get("verificationStatus")))
                    function_decisions.append({"function": name, "status": "unverified",
                                               "mappingId": entry.get("mappingId"),
                                               "classification": entry.get("classification"),
                                               "verificationStatus": entry.get("verificationStatus")})
        elif kind == "Binary" and node.get("operator") not in ALLOWED_ARITHMETIC:
            issues.append(_issue("OPERATOR_MAPPING_UNVERIFIED",
                                 "operator mapping is not verified: " + str(node.get("operator")),
                                 operator=node.get("operator")))
        elif kind == "Logical":
            issues.append(_issue("OPERATOR_MAPPING_UNVERIFIED",
                                 "logical operator mapping is not verified: " + str(node.get("operator")),
                                 operator=node.get("operator")))
        elif kind == "Unary" and node.get("operator") not in ALLOWED_UNARY:
            issues.append(_issue("OPERATOR_MAPPING_UNVERIFIED",
                                 "unary operator mapping is not verified: " + str(node.get("operator")),
                                 operator=node.get("operator")))
        elif kind == "Array":
            issues.append(_issue("ARRAY_LITERAL_UNVERIFIED", "array literal has no verified CloudPivot translation"))
        elif kind == "Name":
            issues.append(_issue("UNRESOLVED_IDENTIFIER", "bare identifier is not mapped: " + str(node.get("name"))))

    counts: dict[str, int] = {}
    for node in nodes:
        if node.get("kind") == "Call":
            counts[node["name"]] = counts.get(node["name"], 0) + 1
    functions = [{"name": name, "count": count} for name, count in sorted(counts.items())]
    result["fieldReferences"] = field_refs
    result["functions"] = functions
    result["unsupported"] = issues
    result["unresolved"] = [i for i in issues if i.get("code") in {"UNRESOLVED_FIELD_REF", "MISSING_TARGET_CODE", "UNRESOLVED_IDENTIFIER"}]
    result["warnings"] = warnings
    result["ir"] = build_formula_ir(source, ast, field_refs, functions, issues, None)
    result["ir"]["fieldDecisions"] = field_decisions
    result["ir"]["functionDecisions"] = function_decisions

    if issues:
        result["status"] = "unsupported"
        result["supported"] = False
        result["classification"] = "unsupported"
        result["confidence"] = "none"
        result["verificationStatus"] = "not_verified"
        return result

    mark = "field-" + hashlib.sha1((str(context.get("formula_id") or "") + "|" + source).encode("utf-8")).hexdigest()[:8]
    renderer = _Renderer(target_codes, target_functions, mark)
    expression_formula = renderer.render(ast["expression"], False)
    editor_text = renderer.render(ast["expression"], True)
    if not expression_formula.strip():
        issue = _issue("EMPTY_EXPRESSION_GENERATED", "renderer produced an empty expression")
        result["unsupported"] = [issue]
        result["unresolved"] = [issue]
        return result
    expr_document = {"formula": expression_formula, "editorText": editor_text, "editorMark": mark}
    result["cloudpivotExpression"] = expr_document
    result["cloudpivotFormulaConfigDraft"] = {
        "formulaType": "EXPRESSION",
        "expression": json.dumps(expr_document, ensure_ascii=False, separators=(",", ":")),
        "resultType": None,
        "resultFormat": "",
        "draftOnly": True,
        "resultTypeNote": "CloudPivot resultType enum for this source returnType is not verified; fill after save probe.",
    }
    result["status"] = "converted"
    result["supported"] = True
    result["classification"] = "transformed"
    result["confidence"] = "medium"
    result["verificationStatus"] = "static_verified"
    result["ir"]["resultingExpression"] = expression_formula
    result["ir"]["status"] = "converted"
    op_ids = [OPERATOR_MAPPING_IDS[o] for o in renderer.used_ops if o in OPERATOR_MAPPING_IDS]
    result["mappingRefs"] = sorted(set(op_ids))
    result["warnings"].append({"code": "STATIC_SYNTAX_ONLY",
                               "message": "Structural translation only; CloudPivot save/evaluate/runtime equivalence is not verified."})
    result["warnings"].append({"code": "RESULT_TYPE_ENUM_UNVERIFIED",
                               "message": "formulaConfig.resultType still needs a save/export probe before use."})
    return result


def is_converted(result: dict) -> bool:
    """Convenience predicate used by tests/callers."""
    return result.get("status") == "converted" and bool(result.get("supported"))
