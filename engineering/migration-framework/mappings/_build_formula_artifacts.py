"""Build formula-mapping.json, FORMULA_COVERAGE.json and UNSUPPORTED_FORMULAS.json.

Deterministic local script. Reads only eteams-research registries and the local
mapping JSON files; makes no network/platform calls.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
FW = HERE.parent
ROOT = FW.parent
SRC = FW / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from eteams_to_cloudpivot.converters.formula_converter import (  # noqa: E402
    CONVERTER_VERSION, context_from_registry_record, convert_formula,
)

FORMULA_REG = ROOT / "eteams-research/agents/02-form-logic/formula-registry.json"
FUNCTION_REG = ROOT / "eteams-research/agents/02-form-logic/formula-function-registry.json"
FIELD_MAP_REG = ROOT / "eteams-research/agents/02-form-logic/formula-field-mapping.json"
REPORTS = FW / "reports"
MAPPINGS = FW / "mappings"
NOW = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
TARGET_VERSION = "8.6.51"

EV_FUNC_REG = "eteams-research/agents/02-form-logic/formula-function-registry.json"
EV_FORMULA_REG = "eteams-research/agents/02-form-logic/formula-registry.json"
EV_FIELD_MAP = "eteams-research/agents/02-form-logic/formula-field-mapping.json"
EV_EVIDENCE_FUNCLIST = "eteams-research/evidence/api-calls/a02-formula/probe1/formula-funclist-empty.json"
EV_CP_FORMULA_LIB = "cloudpivot-export/lab-automation/agents/03-forms/formula-library.json"
EV_CP_JS = "cloudpivot-export/tools/probe/hits/72111.acab0928.js"
EV_CP_SCHEMAS = "cloudpivot-export/batch1-result/inputs/control_schemas.json"
EV_CP_DEFAULTS = "cloudpivot-export/batch1-result/inputs/control_defaults.json"
EV_CP_FORM_JSON = "cloudpivot-export/research/source/all_001-8473a9be800d45e9bb7a9fc868599b56/meta/form/all_001.form.json"


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def base_entry(**kw) -> dict:
    order = ["mappingId", "sourceType", "sourceProperty", "targetType", "targetProperty",
             "transformation", "prerequisites", "dependencies", "limitations",
             "confidence", "verificationStatus", "evidence", "testCases",
             "testedPlatformVersion", "classification"]
    out = OrderedDict()
    for k in order:
        out[k] = kw.pop(k)
    for k, v in kw.items():
        out[k] = v
    return out


formula_reg = json.loads(FORMULA_REG.read_text(encoding="utf-8"))
function_reg = json.loads(FUNCTION_REG.read_text(encoding="utf-8"))
field_map_reg = json.loads(FIELD_MAP_REG.read_text(encoding="utf-8"))
functions = function_reg["items"]
formulas = formula_reg["items"]
assert len(formulas) == 50, len(formulas)
assert len(functions) == 200, len(functions)

used_functions = Counter()
for rec in formulas:
    for fn in rec.get("functions") or []:
        used_functions[fn] += 1

# ---------------------------------------------------------------------------
# 1. Function mappings (all 200 eteams functions, conservative unknown policy)
# ---------------------------------------------------------------------------
function_mappings = []
for idx, fn in enumerate(functions, start=1):
    name = fn["name"]
    used = used_functions.get(name, 0)
    classification = "needs_dependency" if used else "unknown"
    function_mappings.append(base_entry(
        mappingId="FM-FN-%04d" % idx,
        sourceType="eteamsFormulaFunction",
        sourceProperty=name,
        targetType="cloudpivotFormulaFunction",
        targetProperty=None,
        transformation=("No automatic translation emitted. Candidate same-name hypothesis only; "
                        "CloudPivot function existence/signature/semantics not verified."),
        prerequisites=[
            "Capture read-only CloudPivot dataRuleApi.getFuncList response for the target tenant/version",
            "Confirm target function name, arity, parameter types and return type",
            "Obtain save_verified or stronger evidence before enabling this mapping",
        ],
        dependencies=["cloudpivot-function-catalog:unknown (dataRuleApi.getFuncList response not captured locally)"],
        limitations=[
            "eteams function is api_verified as a source registry item only",
            "CloudPivot function catalog is not present in captured evidence; candidateTargetFunction is not a mapping claim",
            "Runtime calculation semantics/type coercion/rounding/locale not compared",
        ],
        confidence="none",
        verificationStatus="not_verified",
        evidence=[EV_FUNC_REG, EV_EVIDENCE_FUNCLIST, EV_CP_JS, EV_CP_FORMULA_LIB],
        testCases=[
            "test_function_mappings_cover_all_200_registry_functions",
            "test_converter_blocks_unverified_functions",
        ],
        testedPlatformVersion=TARGET_VERSION,
        classification=classification,
        sourceChineseName=fn.get("chineseName"),
        sourceGroup=fn.get("group"),
        sourceParamCount=fn.get("paramCount"),
        sourceReturnType=fn.get("returnType"),
        sourceExample=fn.get("example"),
        usageCountInCollectedFormulas=used,
        candidateTargetFunction=name,
        candidateStatus="hypothesis_only_not_verified",
    ))

# ---------------------------------------------------------------------------
# 2. Operator mappings
# ---------------------------------------------------------------------------
operator_defs = [
    ("FM-OP-ADD", "+", "binary addition", "static_verified", "medium", "direct"),
    ("FM-OP-SUB", "-", "binary subtraction", "static_verified", "medium", "direct"),
    ("FM-OP-MUL", "*", "binary multiplication", "static_verified", "medium", "direct"),
    ("FM-OP-DIV", "/", "binary division", "static_verified", "medium", "direct"),
    ("FM-OP-EQ", "==", "equality comparison used by eteams IF formulas", "not_verified", "none", "unknown"),
    ("FM-OP-NE", "!=", "inequality comparison", "not_verified", "none", "unknown"),
    ("FM-OP-LT", "<", "less-than comparison", "not_verified", "none", "unknown"),
    ("FM-OP-LE", "<=", "less-or-equal comparison", "not_verified", "none", "unknown"),
    ("FM-OP-GT", ">", "greater-than comparison", "not_verified", "none", "unknown"),
    ("FM-OP-GE", ">=", "greater-or-equal comparison", "not_verified", "none", "unknown"),
    ("FM-OP-AND", "AND", "logical AND keyword", "not_verified", "none", "unknown"),
    ("FM-OP-OR", "OR", "logical OR keyword", "not_verified", "none", "unknown"),
]
operator_mappings = []
for mid, op, desc, status, conf, cls in operator_defs:
    verified = status == "static_verified"
    operator_mappings.append(base_entry(
        mappingId=mid,
        sourceType="eteamsFormulaOperator",
        sourceProperty=op,
        targetType="cloudpivotFormulaOperator" if verified else None,
        targetProperty=op if verified else None,
        transformation=("Preserve operator with canonical parenthesised rendering" if verified
                        else "Not emitted: comparison/logical operator semantics not verified in CloudPivot formula compiler"),
        prerequisites=["AST parsed deterministically"] if verified else ["Non-empty CloudPivot formula compiler/validate sample covering this operator"],
        dependencies=["cloudpivot formula editor tokenizer/compiler (frontend static evidence)"] if verified else ["cloudpivot-formula-compiler:not_verified"],
        limitations=[
            "Frontend lexer accepts the operator token only; evaluation, null handling, type coercion and precedence are not runtime-verified",
            "Numeric division by zero, precision and text-vs-number coercion remain untested",
        ] if verified else [
            "CloudPivot lexer tokenises comparison symbols, but compiler support and eteams comparison semantics are not verified",
            "Converter blocks formulas containing this operator",
        ],
        confidence=conf,
        verificationStatus=status,
        evidence=[EV_CP_JS, EV_CP_FORMULA_LIB, EV_FORMULA_REG],
        testCases=["test_operator_only_formulas_convert_candidate", "test_converter_blocks_unverified_operators"] if verified else ["test_converter_blocks_unverified_operators"],
        testedPlatformVersion=TARGET_VERSION,
        classification=cls,
        description=desc,
    ))

# ---------------------------------------------------------------------------
# 3. Write a base formula-mapping so converter can load function policy ids.
# ---------------------------------------------------------------------------
base_mapping = OrderedDict([
    ("schemaVersion", "1.0.0"),
    ("generatedAt", NOW),
    ("module", "mappings-formula"),
    ("description", "Formula migration mapping: eteams formula fields/functions/operators -> CloudPivot 8.6.51 formulaConfig candidate."),
    ("targetPlatformVersion", TARGET_VERSION),
    ("converterVersion", CONVERTER_VERSION),
    ("classificationLegend", {
        "direct": "same construct, no semantic change observed",
        "transformed": "structurally rewritten; equivalence not runtime-verified",
        "composite": "multiple target constructs required",
        "needs_dependency": "blocked by missing target/context dependency",
        "needs_manual_review": "candidate exists but needs human/model decision",
        "unsupported": "no conversion emitted; source preserved",
        "unknown": "target evidence not captured",
    }),
    ("verificationLegend", {
        "static_verified": "only frontend JS/schema/sample structure supports the statement; not saved or executed",
        "not_verified": "no target-side verification; candidate/hypothesis only",
        "needs_dependency": "blocked by missing evidence/dependency",
    }),
    ("policy", {
        "functionPolicy": "No CloudPivot function catalog response (dataRuleApi.getFuncList) was captured. All 200 eteams functions stay unknown/needs_dependency. Function-bearing formulas are unsupported and keep source text.",
        "operatorPolicy": "Only + - * / are emitted, based on CloudPivot formula lexer static evidence. Comparisons/logical operators are blocked.",
        "fieldReferencePolicy": "Replace {sourceForm.title} only with a caller-supplied target dataItem code whose same-form scope is established. Provisional coverage codes are pending_<sourceFieldId> and are not persisted CloudPivot codes.",
        "unsupportedPolicy": "Never emit empty/constant expression for a failed conversion. status=unsupported, cloudpivotExpression=null, sourcePreserved=exact input.",
        "evidenceCaution": "static_verified here is syntax/structure only; no CloudPivot save, export, import or runtime evaluation was executed.",
    }),
    ("functionMappings", function_mappings),
    ("operatorMappings", operator_mappings),
    ("items", []),
])
dump(MAPPINGS / "formula-mapping.json", base_mapping)

# Clear converter caches and run the real public API on all 50 records.
from eteams_to_cloudpivot.converters import formula_converter as fc  # noqa: E402
fc._load_formula_mapping.cache_clear()
fc._function_policy.cache_clear()

results = []
for rec in formulas:
    ctx = context_from_registry_record(rec)
    res = convert_formula(rec["formulaBody"], ctx)
    results.append((rec, ctx, res))

# ---------------------------------------------------------------------------
# 4. Formula instance mappings (50)
# ---------------------------------------------------------------------------
formula_mappings = []
coverage_rows = []
unsupported_items = []
reason_counter = Counter()
status_counter = Counter()
classification_counter = Counter()
verification_counter = Counter()
total_ref_occ = 0
mapped_ref_occ = 0
unresolved_issues_total = 0
for i, (rec, ctx, res) in enumerate(results, start=1):
    fid = rec["formulaId"]
    status = res["status"]
    status_counter[status] += 1
    classification_counter[res["classification"]] += 1
    verification_counter[res["verificationStatus"]] += 1
    issues = res.get("unsupported") or []
    codes = sorted(set(ix.get("code") for ix in issues))
    for c in codes:
        reason_counter[c] += 1
    unresolved_issues_total += len(res.get("unresolved") or [])
    refs = res.get("fieldReferences") or []
    total_ref_occ += len(refs)
    mapped_ref_occ += sum(1 for r in refs if r.get("resolved") and r.get("sameForm") is True)
    fnames = [f["name"] for f in (res.get("functions") or [])]
    raw_ev = "eteams-research/" + rec.get("rawFile", "") if rec.get("rawFile") else None
    evidence = [EV_FORMULA_REG, EV_FIELD_MAP, EV_CP_FORMULA_LIB, EV_CP_JS]
    if raw_ev:
        evidence.insert(1, raw_ev)
    if status == "converted":
        transformation = ("AST parsed; arithmetic operators preserved with explicit parentheses; "
                          "same-form field refs replaced by provisional target codes; emitted EXPRESSION candidate.")
        limitations = [
            "static_verified covers syntax-level structure only; not save_verified/export_verified/runtime_verified",
            "Target field codes are provisional pending_<sourceFieldId> placeholders, not real CloudPivot dataItem codes",
            "CloudPivot formulaConfig.resultType enum is not assigned; requires save/export probe",
            "Arithmetic precision, division-by-zero, null handling and type coercion were not executed on CloudPivot",
        ]
        prerequisites = [
            "Create CloudPivot formula control (controlType 89, propertyType 100) for this field",
            "Replace provisional target codes with real same-form CloudPivot dataItem codes",
            "Run save/export/runtime probe before production use",
        ]
        deps = ["cloudpivot formula control 89 (sample_verified control structure, not this formula instance)",
                "cloudpivot formula resultType enum: not_verified"]
        target_prop = "options.formulaConfig.expression"
        target_type = "cloudpivotFormulaControl:89"
        confidence = "medium"
        vs = "static_verified"
        classification = "transformed"
        test_cases = ["test_formula_coverage_all_50_processed", "test_converted_formula_emits_nonempty_expression_without_functions"]
    else:
        transformation = ("No CloudPivot expression emitted. Source formula text preserved exactly. Blocking codes: "
                          + ", ".join(codes))
        limitations = [ix.get("message", "") for ix in issues] + [
            "No runtime/save probe executed; equivalence is not claimed",
            "For function formulas, target-side function existence/signature/semantics is unknown because getFuncList response is absent",
        ]
        prerequisites = ["Resolve blocking codes with target-side evidence (function catalog, save/export probe, or verified cross-form reference context)"]
        deps = []
        if any(c == "FUNCTION_MAPPING_UNVERIFIED" for c in codes):
            deps.append("cloudpivot function catalog via dataRuleApi.getFuncList: unknown/not captured")
        if any(c == "CROSS_FORM_REFERENCE_UNVERIFIED" for c in codes):
            deps.append("cloudpivot cross-form/subtable formula reference mechanism: not_verified")
        target_prop = None
        target_type = "cloudpivotFormulaControl:89"
        confidence = "none"
        vs = "not_verified"
        classification = "unsupported"
        test_cases = ["test_formula_coverage_all_50_processed", "test_unsupported_formulas_preserve_source_and_emit_no_expression"]
        unsupported_items.append(OrderedDict([
            ("formulaId", fid),
            ("formulaName", rec.get("formulaName")),
            ("formName", rec.get("formName")),
            ("fieldName", rec.get("fieldName")),
            ("designer", rec.get("designer")),
            ("sourceFormula", rec.get("formulaBody")),
            ("sourceFormulaOld", rec.get("formulaBodyOld")),
            ("sourcePreserved", True),
            ("sourcePreservedExact", res.get("sourcePreserved") == rec.get("formulaBody")),
            ("status", "unsupported"),
            ("classification", "unsupported"),
            ("verificationStatus", "not_verified"),
            ("reasonCodes", codes),
            ("reasons", issues),
            ("functions", fnames),
            ("returnType", rec.get("returnType")),
            ("mappingId", "FM-%04d" % i),
            ("converterOutputExpression", None),
            ("nextSteps", [
                "Capture CloudPivot dataRuleApi.getFuncList read-only response and verify function signatures/semantics" if "FUNCTION_MAPPING_UNVERIFIED" in codes else "Provide verified target field codes and same-form/cross-form reference semantics",
                "After mapping is verified, build save/export/runtime probes before marking converted formulas usable",
            ]),
        ]))

    entry = base_entry(
        mappingId="FM-%04d" % i,
        sourceType="eteamsFormulaField",
        sourceProperty=fid,
        targetType=target_type,
        targetProperty=target_prop,
        transformation=transformation,
        prerequisites=prerequisites,
        dependencies=deps,
        limitations=limitations,
        confidence=confidence,
        verificationStatus=vs,
        evidence=evidence,
        testCases=test_cases,
        testedPlatformVersion=TARGET_VERSION,
        classification=classification,
        formulaName=rec.get("formulaName"),
        formName=rec.get("formName"),
        fieldName=rec.get("fieldName"),
        fieldId=rec.get("fieldId"),
        formId=rec.get("formId"),
        designer=rec.get("designer"),
        returnType=rec.get("returnType"),
        sourceFormula=rec.get("formulaBody"),
        sourceFormulaOld=rec.get("formulaBodyOld"),
        conversionStatus=status,
        functionsUsed=fnames,
        blockingCodes=codes,
        generatedExpression=(res["cloudpivotExpression"]["formula"] if status == "converted" else None),
        generatedEditorText=(res["cloudpivotExpression"]["editorText"] if status == "converted" else None),
        sourceSha256=hashlib.sha256(rec["formulaBody"].encode("utf-8")).hexdigest(),
    )
    formula_mappings.append(entry)
    coverage_rows.append(OrderedDict([
        ("mappingId", "FM-%04d" % i),
        ("formulaId", fid),
        ("formulaName", rec.get("formulaName")),
        ("formName", rec.get("formName")),
        ("fieldName", rec.get("fieldName")),
        ("designer", rec.get("designer")),
        ("returnType", rec.get("returnType")),
        ("sourceFormula", rec.get("formulaBody")),
        ("sourcePreserved", res.get("sourcePreserved") == rec.get("formulaBody")),
        ("processed", True),
        ("parsed", res.get("ast") is not None),
        ("status", status),
        ("classification", res["classification"]),
        ("confidence", res["confidence"]),
        ("verificationStatus", res["verificationStatus"]),
        ("functionsUsed", fnames),
        ("fieldRefOccurrences", len(refs)),
        ("fieldRefsResolvedToTarget", sum(1 for r in refs if r.get("resolved"))),
        ("fieldRefsMappedSameForm", sum(1 for r in refs if r.get("resolved") and r.get("sameForm") is True)),
        ("blockingCodes", codes),
        ("unresolvedIssueCount", len(res.get("unresolved") or [])),
        ("outputExpression", res["cloudpivotExpression"]["formula"] if status == "converted" else None),
        ("outputEditorText", res["cloudpivotExpression"]["editorText"] if status == "converted" else None),
        ("sourceSha256", entry["sourceSha256"]),
    ]))

mapping = OrderedDict(base_mapping)
mapping["generatedAt"] = NOW
mapping["items"] = formula_mappings
mapping["summary"] = OrderedDict([
    ("formulaFieldsTotal", len(formula_mappings)),
    ("converted", status_counter.get("converted", 0)),
    ("unsupported", status_counter.get("unsupported", 0)),
    ("byClassification", dict(sorted(classification_counter.items()))),
    ("byVerificationStatus", dict(sorted(verification_counter.items()))),
    ("functionMappingsTotal", len(function_mappings)),
    ("functionsUsed", dict(sorted(used_functions.items()))),
    ("functionsMappedVerified", 0),
    ("operatorMappingsTotal", len(operator_mappings)),
    ("operatorsVerified", sum(1 for o in operator_mappings if o["verificationStatus"] == "static_verified")),
])
dump(MAPPINGS / "formula-mapping.json", mapping)

# ---------------------------------------------------------------------------
# 5. Coverage report + unsupported formulas
# ---------------------------------------------------------------------------
by_group = OrderedDict()
for fn in functions:
    g = fn.get("group") or "unknown"
    by_group[g] = by_group.get(g, 0) + 1
function_usage_rows = []
for name, cnt in sorted(used_functions.items(), key=lambda kv: (-kv[1], kv[0])):
    entry = next(f for f in function_mappings if f["sourceProperty"] == name)
    function_usage_rows.append(OrderedDict([
        ("name", name), ("usedInFormulaFields", cnt), ("mappingId", entry["mappingId"]),
        ("classification", entry["classification"]), ("verificationStatus", entry["verificationStatus"]),
        ("candidateTargetFunction", name), ("targetVerified", False),
    ]))
summary = OrderedDict([
    ("formulasTotal", len(formulas)),
    ("formulasProcessed", len(results)),
    ("formulasWithResult", sum(1 for _, _, r in results if isinstance(r, dict) and r.get("status") in {"converted", "unsupported"})),
    ("parsedOk", sum(1 for _, _, r in results if r.get("ast") is not None)),
    ("parseErrors", sum(1 for _, _, r in results if r.get("ast") is None)),
    ("converted", status_counter.get("converted", 0)),
    ("unsupported", status_counter.get("unsupported", 0)),
    ("unresolved", unresolved_issues_total),
    ("unresolvedFormulaIds", [rec["formulaId"] for rec, _, r in results if r.get("unresolved")]),
    ("unsupportedFormulaIds", [rec["formulaId"] for rec, _, r in results if r.get("status") == "unsupported"]),
    ("convertedFormulaIds", [rec["formulaId"] for rec, _, r in results if r.get("status") == "converted"]),
    ("byClassification", dict(sorted(classification_counter.items()))),
    ("byVerificationStatus", dict(sorted(verification_counter.items()))),
    ("blockingIssueCounts", dict(sorted(reason_counter.items()))),
    ("functionsObservedDistinct", len(used_functions)),
    ("functionUsage", dict(sorted(used_functions.items()))),
    ("functionCatalogTotal", len(functions)),
    ("functionMappingsVerified", 0),
    ("fieldReferenceOccurrences", total_ref_occ),
    ("fieldReferenceOccurrencesResolvedToTarget", sum(1 for _, _, r in results for fr in (r.get("fieldReferences") or []) if fr.get("resolved"))),
    ("fieldReferenceOccurrencesMappedSameForm", mapped_ref_occ),
    ("fieldReferenceOccurrencesBlockedCrossForm", sum(1 for _, _, r in results for fr in (r.get("fieldReferences") or []) if fr.get("resolved") and fr.get("sameForm") is False)),
])
coverage = OrderedDict([
    ("schemaVersion", "1.0.0"),
    ("generatedAt", NOW),
    ("reportType", "FORMULA_COVERAGE"),
    ("targetPlatformVersion", TARGET_VERSION),
    ("source", {
        "formulaRegistry": EV_FORMULA_REG,
        "functionRegistry": EV_FUNC_REG,
        "fieldMappingRegistry": EV_FIELD_MAP,
        "formulaRegistryGeneratedAt": formula_reg.get("generatedAt"),
        "functionRegistrySummary": function_reg.get("summary"),
        "evidenceApi": formula_reg.get("api"),
        "fieldMappingSummary": field_map_reg.get("summary"),
    }),
    ("implementation", {
        "parser": "migration-framework/src/eteams_to_cloudpivot/converters/formula_parser.py",
        "ir": "migration-framework/src/eteams_to_cloudpivot/converters/formula_ir.py",
        "converter": "migration-framework/src/eteams_to_cloudpivot/converters/formula_converter.py",
        "apiFacade": "migration-framework/src/eteams_to_cloudpivot/converters/formula_api.py",
        "mapping": "migration-framework/mappings/formula-mapping.json",
        "tests": "migration-framework/tests/unit/test_mappings_formula.py",
        "converterVersion": CONVERTER_VERSION,
        "deterministic": True,
        "usesEval": False,
        "networkCalls": 0,
        "platformWriteCalls": 0,
    }),
    ("conversionPolicy", mapping["policy"]),
    ("summary", summary),
    ("functionCoverage", OrderedDict([
        ("registryTotal", len(functions)),
        ("registryGroups", by_group),
        ("usedDistinct", len(used_functions)),
        ("usedWithVerifiedTargetMapping", 0),
        ("usedFunctions", function_usage_rows),
        ("mappingPolicy", "All 200 function mappings are classification needs_dependency (9 used) or unknown (191 unused), verificationStatus not_verified; candidate same-name target is a hypothesis only."),
        ("targetEvidenceGap", "cloudpivot-export/tools/probe/hits/72111.acab0928.js calls dataRuleApi.getFuncList({}); the response catalog is not captured in local evidence. Only CloudPivot sample formula ABS(8) is known (formula-library.json)."),
    ])),
    ("formulas", coverage_rows),
    ("unresolved", {
        "count": unresolved_issues_total,
        "meaning": "field refs/identifiers lacking a target mapping during conversion. With context_from_registry_record all 50 formulas parsed and every blocking issue was an explicit unsupported reason, not an unresolved parser/reference result.",
        "fieldReferenceOccurrences": total_ref_occ,
        "fieldReferenceOccurrencesResolvedToTarget": sum(1 for _, _, r in results for fr in (r.get("fieldReferences") or []) if fr.get("resolved")),
        "fieldReferenceOccurrencesMappedSameForm": mapped_ref_occ,
        "fieldReferenceOccurrencesBlockedCrossForm": sum(1 for _, _, r in results for fr in (r.get("fieldReferences") or []) if fr.get("resolved") and fr.get("sameForm") is False),
    }),
    ("unsupported", {
        "count": len(unsupported_items),
        "byReasonCode": dict(sorted(reason_counter.items())),
        "report": "migration-framework/reports/UNSUPPORTED_FORMULAS.json",
        "sourcePreservedForAll": all(x["sourcePreservedExact"] for x in unsupported_items),
    }),
    ("limitations", [
        "No CloudPivot save/export/import/runtime test was executed; static_verified means frontend syntax/structure evidence only.",
        "CloudPivot function catalog was not captured; all function-bearing formulas stay unsupported (31 of 50).",
        "2 old-designer formulas with 当前数据 references are cross-form/unresolved in source parameter metadata and stay unsupported.",
        "Provisional target field codes pending_<sourceFieldId> are placeholders for structural testing; a real migration needs final CloudPivot dataItem codes.",
        "formulaConfig.resultType/resultFormat and editorText mark behaviour require a save/export probe.",
        "No target model for the formula fields was created or modified.",
    ]),
    ("testCommand", "python -m unittest migration-framework/tests/unit/test_mappings_formula.py -v (or run from migration-framework: python -m unittest tests.unit.test_mappings_formula -v)"),
])
dump(REPORTS / "FORMULA_COVERAGE.json", coverage)

unsupported_report = OrderedDict([
    ("schemaVersion", "1.0.0"),
    ("generatedAt", NOW),
    ("reportType", "UNSUPPORTED_FORMULAS"),
    ("targetPlatformVersion", TARGET_VERSION),
    ("policy", "Each item is preserved verbatim. No CloudPivot expression is emitted; converter output cloudpivotExpression is null. These are NOT converted successes."),
    ("totalFormulas", len(formulas)),
    ("totalUnsupported", len(unsupported_items)),
    ("totalConverted", status_counter.get("converted", 0)),
    ("byReasonCode", dict(sorted(reason_counter.items()))),
    ("functionNamesBlocking", dict(sorted(used_functions.items()))),
    ("items", unsupported_items),
])
dump(REPORTS / "UNSUPPORTED_FORMULAS.json", unsupported_report)

print(json.dumps({"processed": len(results), "summary": {k: summary[k] for k in ("converted", "unsupported", "unresolved", "parseErrors", "fieldReferenceOccurrences", "fieldReferenceOccurrencesResolvedToTarget", "fieldReferenceOccurrencesMappedSameForm", "blockingIssueCounts")}}, ensure_ascii=False, indent=2))
