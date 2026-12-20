"""FormulaIR v1 — JSON-serialisable intermediate representation for formula migration."""
from __future__ import annotations

from typing import Any

IR_VERSION = "1.0.0"


def build_formula_ir(source_formula: str, ast: dict | None, field_references: list[dict],
                     functions: list[dict], issues: list[dict], resulting_expression: str | None) -> dict:
    """Build the stable FormulaIR envelope returned by convert_formula().ir."""
    return {
        "irVersion": IR_VERSION,
        "sourceFormula": source_formula,
        "ast": ast,
        "fieldReferences": field_references,
        "functions": functions,
        "unsupported": issues,
        "resultingExpression": resulting_expression,
        "isExecutable": False,
        "note": "FormulaIR is a planning artefact. No CloudPivot evaluate/save/runtime call is made.",
    }


def empty_ir(source_formula: str, issues: list[dict] | None = None) -> dict:
    return build_formula_ir(source_formula, None, [], [], issues or [], None)