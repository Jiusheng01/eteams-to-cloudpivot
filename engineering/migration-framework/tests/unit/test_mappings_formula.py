"""Executable tests for machine-readable mappings and formula conversion.

Run from workspace root:
    python -m unittest migration-framework/tests/unit/test_mappings_formula.py -v
or from migration-framework:
    python -m unittest tests.unit.test_mappings_formula -v

All tests are local and deterministic. No network/platform calls are made.
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FW = ROOT / "migration-framework"
SRC = FW / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from eteams_to_cloudpivot.mappings import (  # noqa: E402
    ALLOWED_CLASSIFICATIONS,
    ALLOWED_VERIFICATION,
    REQUIRED_ITEM_FIELDS,
    available_mappings,
    load_mapping,
    validate_mapping,
)
from eteams_to_cloudpivot.converters.formula_converter import (  # noqa: E402
    CONFIDENT_STATUSES,
    context_from_registry_record,
    convert_formula,
    is_converted,
)
from eteams_to_cloudpivot.converters.formula_parser import (  # noqa: E402
    FormulaSyntaxError,
    iter_nodes,
    parse_formula,
    strip_span,
)

MAPPING_NAMES = [
    "control-mapping", "property-type-mapping", "control-property-mapping",
    "layout-mapping", "relation-mapping", "formula-mapping",
    "workflow-node-mapping", "workflow-action-mapping", "permission-mapping",
    "organization-mapping-schema", "view-mapping", "business-rule-mapping",
    "data-rule-mapping", "action-mapping", "unsupported-mapping",
]
FORMULA_REG = ROOT / "eteams-research/agents/02-form-logic/formula-registry.json"
FUNCTION_REG = ROOT / "eteams-research/agents/02-form-logic/formula-function-registry.json"
ET_CONTROL_REG = ROOT / "eteams-research/agents/01-controls/control-registry.json"
CP_CONTROL_REG = ROOT / "cloudpivot-export/lab-automation/agents/01-controls/control-registry.json"
COVERAGE = FW / "reports/FORMULA_COVERAGE.json"
UNSUPPORTED = FW / "reports/UNSUPPORTED_FORMULAS.json"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def all_entries(doc: dict):
    for key in ("items", "functionMappings", "operatorMappings"):
        for entry in doc.get(key) or []:
            yield entry


class MappingLibraryTests(unittest.TestCase):
    def test_00_all_fifteen_mapping_files_exist_and_load(self):
        available = available_mappings()
        for name in MAPPING_NAMES:
            self.assertIn(name, available)
            doc = load_mapping(name)
            self.assertIsInstance(doc, dict)
            self.assertEqual(validate_mapping(doc, name + ".json"), [], name)
        self.assertEqual(len(MAPPING_NAMES), 15)

    def test_01_load_mapping_accepts_json_suffix_and_returns_fresh_copy(self):
        a = load_mapping("control-mapping")
        b = load_mapping("control-mapping.json")
        self.assertEqual(a, b)
        a["items"].clear()
        self.assertGreater(len(load_mapping("control-mapping")["items"]), 0)
        with self.assertRaises(KeyError):
            load_mapping("does-not-exist")
        with self.assertRaises(ValueError):
            load_mapping("")

    def test_02_every_entry_has_required_fields_enums_and_no_passed(self):
        for name in MAPPING_NAMES:
            doc = load_mapping(name)
            for entry in all_entries(doc):
                for field in REQUIRED_ITEM_FIELDS:
                    self.assertIn(field, entry, "%s %s missing %s" % (name, entry.get("mappingId"), field))
                self.assertIn(entry["classification"], ALLOWED_CLASSIFICATIONS, "%s %s" % (name, entry.get("mappingId")))
                self.assertIn(entry["verificationStatus"], ALLOWED_VERIFICATION, "%s %s" % (name, entry.get("mappingId")))
                self.assertNotEqual(entry["verificationStatus"], "passed")
                self.assertNotEqual(entry["verificationStatus"], "runtime_verified")
                self.assertIsInstance(entry["evidence"], list)
                self.assertTrue(entry["evidence"])
                self.assertIsInstance(entry["testCases"], list)
                self.assertIsInstance(entry["limitations"], list)
                self.assertIsInstance(entry["prerequisites"], list)
                self.assertIsInstance(entry["dependencies"], list)
                self.assertEqual(entry["testedPlatformVersion"], "8.6.51")

    def test_03_all_evidence_points_to_existing_workspace_files(self):
        checked = 0
        for name in MAPPING_NAMES:
            for entry in all_entries(load_mapping(name)):
                for ev in entry["evidence"]:
                    self.assertNotIn("unknown", ev.lower(), "%s %s" % (name, entry["mappingId"]))
                    self.assertFalse(ev.startswith("http"), ev)
                    target = ROOT / ev.split("#", 1)[0]
                    self.assertTrue(target.is_file(), "missing evidence %s in %s/%s" % (ev, name, entry["mappingId"]))
                    checked += 1
        self.assertGreater(checked, 100)

    def test_04_no_unverified_classification_claims_confident_status(self):
        for name in MAPPING_NAMES:
            for entry in all_entries(load_mapping(name)):
                if entry["classification"] in {"unsupported", "unknown", "needs_manual_review"}:
                    self.assertNotIn(entry["verificationStatus"], CONFIDENT_STATUSES,
                                     "%s %s" % (name, entry["mappingId"]))
                if entry["verificationStatus"] in CONFIDENT_STATUSES:
                    self.assertNotEqual(entry["confidence"], "none", "%s %s" % (name, entry["mappingId"]))
                    self.assertTrue(entry["evidence"])

    def test_05_control_mapping_covers_all_enabled_source_controls_and_target_registry(self):
        cm = load_mapping("control-mapping")
        source = read_json(ET_CONTROL_REG)
        used = [x["controlType"] for x in source["items"] if x.get("usedInEnabledForms")]
        self.assertEqual(len(used), 43)
        mapped = {e["sourceProperty"] for e in cm["items"]}
        for name in used:
            self.assertIn(name, mapped)
        cp = read_json(CP_CONTROL_REG)
        self.assertEqual(len(cp["items"]), 50)
        self.assertEqual(len(cm["targetControls"]), 50)
        self.assertEqual({c["controlType"] for c in cm["targetControls"]}, {c["controlType"] for c in cp["items"]})
        # layout components with observed usage are included
        for name in ["ColumnTwo", "ColumnThree", "Collapse", "TabControl", "CustomPage", "Container"]:
            self.assertIn(name, mapped)

    def test_06_control_mapping_target_property_matches_cloudpivot_registry(self):
        cm = load_mapping("control-mapping")
        cp = {str(x["controlType"]): x for x in read_json(CP_CONTROL_REG)["items"]}
        for entry in cm["items"]:
            if entry["classification"] == "direct" and entry["targetType"] == "cloudpivotControl":
                self.assertIsNotNone(entry["targetProperty"])
                first = entry["targetProperty"].split(" | ")[0]
                ct = first.split(";")[0].split("=")[1]
                self.assertIn(ct, cp)
                self.assertIn("propertyType=" + str(cp[ct]["propertyType"]), first)

    def test_07_property_type_mapping_uses_registered_cloudpivot_types(self):
        pt = load_mapping("property-type-mapping")
        cp_types = {str(x["propertyType"]) for x in read_json(CP_CONTROL_REG)["items"]}
        verified = 0
        for e in pt["items"]:
            if e["targetProperty"]:
                self.assertIn(e["targetProperty"].split(";")[0].split("=")[1], cp_types)
                verified += 1
        self.assertGreater(verified, 0)
        self.assertEqual(pt["summary"]["entries"], len(pt["items"]))

    def test_08_layout_mapping_distinguishes_editable_subtable_from_external_display(self):
        lm = {e["sourceProperty"]: e for e in load_mapping("layout-mapping")["items"]}
        self.assertIn("201", lm["DetailTable"]["targetProperty"])
        self.assertFalse((lm["SubTableControl"]["targetProperty"] or "").startswith("controlType=201"))
        self.assertNotEqual(lm["SubTableControl"]["targetType"], "cloudpivotControl:201")
        self.assertIn(lm["SubTableControl"]["classification"], {"needs_dependency", "needs_manual_review"})
        self.assertEqual(lm["CustomPage"]["verificationStatus"], "not_verified")
        self.assertIn(lm["ColumnTwo"]["classification"], {"composite", "needs_dependency"})

    def test_09_relation_mapping_does_not_treat_external_detail_as_sheet(self):
        rm = load_mapping("relation-mapping")
        by = {e["sourceProperty"]: e for e in rm["items"]}
        self.assertEqual(by["embedded_subtable"]["targetProperty"].split(";")[0], "controlType=201")
        self.assertNotIn("controlType=201", by["relation_subtable_display"]["targetProperty"] or "")
        self.assertIn(by["external_related_detail"]["classification"], {"needs_dependency"})
        instances = [e for e in rm["items"] if e["mappingId"].startswith("REL-INST-")]
        self.assertEqual(len(instances), 4)
        self.assertTrue(all("contract-ledger-specific" in e["sourceType"] for e in instances))

    def test_10_workflow_node_and_action_mappings_cover_source_registries(self):
        wn = load_mapping("workflow-node-mapping")
        src_nodes = read_json(ROOT / "eteams-research/agents/04-workflows/workflow-node-registry.json")["items"]
        for node in src_nodes:
            self.assertTrue(any(("nodeType=" + str(node["nodeType"])) in e["sourceProperty"] for e in wn["items"]))
        wa = load_mapping("workflow-action-mapping")
        src_actions = read_json(ROOT / "eteams-research/agents/04-workflows/workflow-action-registry.json")
        expected = set(src_actions["summary"]["menuTypes"])
        self.assertEqual({e["sourceProperty"] for e in wa["items"]}, expected)
        self.assertEqual(len(expected), 56)
        # no action may claim runtime verification
        self.assertTrue(all(e["verificationStatus"] != "runtime_verified" for e in wa["items"]))

    def test_11_permission_organization_view_rules_do_not_invent_evidence(self):
        perm = load_mapping("permission-mapping")
        org = load_mapping("organization-mapping-schema")
        view = load_mapping("view-mapping")
        br = load_mapping("business-rule-mapping")
        dr = load_mapping("data-rule-mapping")
        act = load_mapping("action-mapping")
        self.assertTrue(any(e["verificationStatus"] == "unknown" or e["verificationStatus"] == "not_verified" for e in view["items"]))
        self.assertTrue(any("list permissions" in e["sourceProperty"] for e in view["items"]))
        self.assertTrue(any(e["classification"] == "unsupported" for e in dr["items"]))
        # Target business rules observed are only default system rules.
        self.assertEqual(br["summary"]["targetDefaultRuleCodes"], ["Available", "Cancel", "Create", "Delete", "GetList", "Load", "Update"])
        self.assertEqual(br["summary"]["targetCustomActionCount"], 0)
        self.assertEqual(dr["summary"]["targetObservedDataRules"], 8)
        # organization file stores references/types/counts only
        self.assertEqual(org["privacyPolicy"], "Only reference structure and counts. Do not add personal identifiers to this file.")
        self.assertEqual(len(org["items"]), 12)
        self.assertGreaterEqual(len(act["items"]), 5)
        self.assertGreaterEqual(len(perm["items"]), 5)

    def test_12_unsupported_aggregate_is_consistent_and_not_success(self):
        uns = load_mapping("unsupported-mapping")
        self.assertEqual(uns["summary"]["total"], len(uns["items"]))
        self.assertGreater(len(uns["items"]), 50)
        originals = {}
        for name in MAPPING_NAMES:
            if name == "unsupported-mapping":
                continue
            originals[name + ".json"] = {e["mappingId"]: e for e in load_mapping(name)["items"]}
        for e in uns["items"]:
            self.assertEqual(e["classification"], "unsupported")
            self.assertEqual(e["verificationStatus"], "not_verified")
            self.assertIsNone(e["targetProperty"])
            self.assertIsNone(e["targetType"])
            self.assertIn(e["originMappingFile"], originals)
            orig = originals[e["originMappingFile"]][e["originMappingId"]]
            self.assertIn(orig["classification"], {"unsupported", "unknown", "needs_manual_review"})
            self.assertEqual(orig["sourceProperty"], e["sourceProperty"])
        # formula unsupported entries are included
        self.assertEqual(uns["summary"]["byOriginFile"]["formula-mapping"], 33)


class FormulaParserTests(unittest.TestCase):
    def test_20_parse_all_50_registry_formulas_to_ast(self):
        reg = read_json(FORMULA_REG)
        self.assertEqual(len(reg["items"]), 50)
        for rec in reg["items"]:
            ast = parse_formula(rec["formulaBody"])
            self.assertEqual(ast["kind"], "Program")
            self.assertIn("expression", ast)
            self.assertIsInstance(list(iter_nodes(ast)), list)

    def test_21_precedence_and_structure(self):
        ast = strip_span(parse_formula("1+2*3"))
        expr = ast["expression"]
        self.assertEqual(expr["kind"], "Binary")
        self.assertEqual(expr["operator"], "+")
        self.assertEqual(expr["left"]["kind"], "Number")
        self.assertEqual(expr["right"]["kind"], "Binary")
        self.assertEqual(expr["right"]["operator"], "*")

    def test_22_field_ref_and_call_and_array_literal(self):
        ast = parse_formula("DATEDIFF({月提成上报审批表.签约日期},{当前数据.日期},['D'])-30")
        nodes = list(iter_nodes(ast))
        calls = [n for n in nodes if n["kind"] == "Call"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["name"], "DATEDIFF")
        self.assertEqual(len(calls[0]["args"]), 3)
        arrays = [n for n in nodes if n["kind"] == "Array"]
        self.assertEqual(len(arrays), 1)
        self.assertEqual(arrays[0]["items"][0]["value"], "D")
        refs = [n for n in nodes if n["kind"] == "FieldRef"]
        self.assertEqual(refs[0]["formName"], "月提成上报审批表")
        self.assertEqual(refs[0]["fieldName"], "签约日期")

    def test_23_old_style_syntax_and_newline_and_equality(self):
        self.assertIsNotNone(parse_formula("0.1\n"))
        ast = parse_formula("IF({主表.取号方式} == {主表.取号方式.领取新文号}, {主表.正式报告编号(新)}, {主表.正式报告编号(旧)})")
        ops = [n["operator"] for n in iter_nodes(ast) if n["kind"] == "Binary"]
        self.assertEqual(ops, ["=="])

    def test_24_syntax_errors_are_explicit(self):
        for bad in ["", "   ", "{未闭合", "'unterminated", "1+", "SUM(1,", "1 @ 2"]:
            with self.assertRaises(FormulaSyntaxError, msg=bad):
                parse_formula(bad)


class FormulaConverterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reg = read_json(FORMULA_REG)
        cls.func_reg = read_json(FUNCTION_REG)
        cls.results = []
        for rec in cls.reg["items"]:
            ctx = context_from_registry_record(rec)
            cls.results.append((rec, ctx, convert_formula(rec["formulaBody"], ctx)))

    def test_30_registries_have_50_formulas_and_200_functions(self):
        self.assertEqual(len(self.reg["items"]), 50)
        self.assertEqual(len(self.func_reg["items"]), 200)
        self.assertEqual(len({r["formulaId"] for r in self.reg["items"]}), 50)
        self.assertEqual(len({f["name"] for f in self.func_reg["items"]}), 200)

    def test_31_all_50_formulas_processed_with_result_no_parse_errors(self):
        self.assertEqual(len(self.results), 50)
        for rec, ctx, res in self.results:
            self.assertIsInstance(res, dict)
            self.assertIn(res["status"], {"converted", "unsupported"})
            self.assertEqual(res["sourcePreserved"], rec["formulaBody"])
            self.assertIsNotNone(res["ast"], rec["formulaId"])
            self.assertEqual(res["ir"]["irVersion"], "1.0.0")
            self.assertEqual(res["ir"]["sourceFormula"], rec["formulaBody"])
            self.assertIsInstance(res["unsupported"], list)
            self.assertEqual(is_converted(res), res["status"] == "converted")

    def test_32_converted_formulas_emit_nonempty_expression_without_functions(self):
        converted = [(rec, res) for rec, _, res in self.results if res["status"] == "converted"]
        self.assertEqual(len(converted), 17)
        for rec, res in converted:
            self.assertTrue(res["supported"])
            self.assertEqual(res["classification"], "transformed")
            self.assertEqual(res["verificationStatus"], "static_verified")
            self.assertEqual(res["confidence"], "medium")
            self.assertEqual(res["functions"], [])
            self.assertEqual(res["unsupported"], [])
            expr = res["cloudpivotExpression"]
            self.assertIsNotNone(expr)
            self.assertTrue(expr["formula"].strip())
            self.assertNotIn("unsupported", expr["formula"])
            # original eteams field references are replaced by target codes
            refs = [n["ref"] for n in iter_nodes(res["ast"]) if n["kind"] == "FieldRef"]
            if refs:
                self.assertIn("{pending_", expr["formula"])
                for ref in refs:
                    self.assertNotIn(ref, expr["formula"])
            if refs:
                self.assertIn("<" + expr["editorMark"] + ">", expr["editorText"])
            else:
                self.assertEqual(expr["editorText"], expr["formula"])
            draft = res["cloudpivotFormulaConfigDraft"]
            self.assertEqual(draft["formulaType"], "EXPRESSION")
            self.assertTrue(draft["draftOnly"])
            self.assertIsNone(draft["resultType"])
            self.assertEqual(json.loads(draft["expression"]), expr)
            codes = [w["code"] for w in res["warnings"]]
            self.assertIn("STATIC_SYNTAX_ONLY", codes)
            self.assertIn("RESULT_TYPE_ENUM_UNVERIFIED", codes)
            self.assertTrue(all(r["verificationStatus"] != "runtime_verified" for r in [res]))

    def test_33_unsupported_formulas_preserve_source_and_emit_no_expression(self):
        unsupported = [(rec, res) for rec, _, res in self.results if res["status"] == "unsupported"]
        self.assertEqual(len(unsupported), 33)
        for rec, res in unsupported:
            self.assertFalse(res["supported"])
            self.assertEqual(res["classification"], "unsupported")
            self.assertEqual(res["confidence"], "none")
            self.assertEqual(res["verificationStatus"], "not_verified")
            self.assertEqual(res["sourcePreserved"], rec["formulaBody"])
            self.assertIsNone(res["cloudpivotExpression"])
            self.assertIsNone(res["cloudpivotFormulaConfigDraft"])
            self.assertTrue(res["unsupported"], rec["formulaId"])
            self.assertEqual(res["ir"]["resultingExpression"], None)

    def test_34_every_function_bearing_formula_is_unsupported(self):
        function_formulas = [r for r in self.reg["items"] if r.get("functions")]
        self.assertEqual(len(function_formulas), 31)
        by_id = {rec["formulaId"]: res for rec, _, res in self.results}
        for rec in function_formulas:
            res = by_id[rec["formulaId"]]
            self.assertEqual(res["status"], "unsupported")
            codes = {i["code"] for i in res["unsupported"]}
            self.assertIn("FUNCTION_MAPPING_UNVERIFIED", codes)
            self.assertIsNone(res["cloudpivotExpression"])

    def test_35_no_silent_constant_or_empty_success(self):
        for rec, _, res in self.results:
            if res["status"] == "converted":
                self.assertTrue(res["cloudpivotExpression"]["formula"].strip())
                if "{" in rec["formulaBody"]:
                    self.assertIn("{pending_", res["cloudpivotExpression"]["formula"])
            else:
                self.assertIsNone(res["cloudpivotExpression"])
                self.assertEqual(res["sourcePreserved"], rec["formulaBody"])
        for text in ["", "   ", "\n", "{未知.字段}+1", "FOO({a.b})", "1 == 1"]:
            res = convert_formula(text, {})
            self.assertEqual(res["status"], "unsupported", text)
            self.assertIsNone(res["cloudpivotExpression"])
            self.assertEqual(res["sourcePreserved"], text)
            self.assertTrue(res["unsupported"])

    def test_36_missing_and_cross_form_references_blocked(self):
        text = "{表单.金额}+1"
        missing = convert_formula(text, {})
        self.assertEqual(missing["status"], "unsupported")
        self.assertIn("UNRESOLVED_FIELD_REF", {i["code"] for i in missing["unsupported"]})
        self.assertTrue(missing["unresolved"])
        self.assertIsNone(missing["cloudpivotExpression"])
        cross = convert_formula(text, {"field_map": {"{表单.金额}": {"targetCode": "amount", "sameForm": False}}})
        self.assertEqual(cross["status"], "unsupported")
        self.assertIn("CROSS_FORM_REFERENCE_UNVERIFIED", {i["code"] for i in cross["unsupported"]})
        self.assertIsNone(cross["cloudpivotExpression"])
        # explicit same-form context succeeds deterministically
        ctx = {"formula_id": "unit-test", "field_map": {"{表单.金额}": {"targetCode": "amount", "sameForm": True}}}
        a = convert_formula(text, ctx)
        b = convert_formula(text, ctx)
        self.assertEqual(a, b)
        self.assertEqual(a["status"], "converted")
        self.assertEqual(a["cloudpivotExpression"]["formula"], "({amount}+1)")
        self.assertEqual(a["cloudpivotExpression"]["editorText"], "(<" + a["cloudpivotExpression"]["editorMark"] + ">amount</" + a["cloudpivotExpression"]["editorMark"] + ">+1)")
        self.assertTrue(a["cloudpivotExpression"]["editorMark"].startswith("field-"))
        self.assertEqual(json.loads(a["cloudpivotFormulaConfigDraft"]["expression"]), a["cloudpivotExpression"])

    def test_37_unknown_function_and_comparison_are_blocked_not_guessed(self):
        ctx = {"field_map": {"{a.b}": {"targetCode": "b", "sameForm": True}}}
        for text in ["SUM({a.b})", "IF({a.b}>0,1,2)", "DATEDIFF({a.b},{a.b},['D'])", "1 AND 2"]:
            res = convert_formula(text, ctx)
            self.assertEqual(res["status"], "unsupported", text)
            self.assertIsNone(res["cloudpivotExpression"])
            self.assertTrue(res["unsupported"])
            self.assertIn("not verified", json.dumps(res["unsupported"]))

    def test_38_operator_and_function_mapping_policy(self):
        fm = load_mapping("formula-mapping")
        self.assertEqual(len(fm["functionMappings"]), 200)
        self.assertEqual({f["sourceProperty"] for f in fm["functionMappings"]}, {f["name"] for f in self.func_reg["items"]})
        used = {name for rec in self.reg["items"] for name in (rec.get("functions") or [])}
        self.assertEqual(len(used), 9)
        for f in fm["functionMappings"]:
            self.assertEqual(f["verificationStatus"], "not_verified")
            self.assertIsNone(f["targetProperty"])
            self.assertNotIn(f["classification"], {"direct", "transformed", "composite"})
            if f["sourceProperty"] in used:
                self.assertEqual(f["classification"], "needs_dependency")
            else:
                self.assertEqual(f["classification"], "unknown")
            self.assertEqual(f["candidateStatus"], "hypothesis_only_not_verified")
        ops = {o["sourceProperty"]: o for o in fm["operatorMappings"]}
        self.assertEqual(len(ops), 12)
        for op in ["+", "-", "*", "/"]:
            self.assertEqual(ops[op]["verificationStatus"], "static_verified")
        for op in ["==", "!=", "<", "<=", ">", ">=", "AND", "OR"]:
            self.assertEqual(ops[op]["verificationStatus"], "not_verified")
            self.assertIsNone(ops[op]["targetProperty"])

    def test_39_formula_mapping_items_match_converter_results(self):
        fm = load_mapping("formula-mapping")
        self.assertEqual(len(fm["items"]), 50)
        by_id = {rec["formulaId"]: res for rec, _, res in self.results}
        for item in fm["items"]:
            res = by_id[item["sourceProperty"]]
            self.assertEqual(item["conversionStatus"], res["status"])
            self.assertEqual(item["sourceFormula"], res["sourcePreserved"])
            self.assertEqual(item["classification"], res["classification"])
            self.assertEqual(item["verificationStatus"], res["verificationStatus"])
            if res["status"] == "converted":
                self.assertEqual(item["generatedExpression"], res["cloudpivotExpression"]["formula"])
                self.assertEqual(item["targetProperty"], "options.formulaConfig.expression")
            else:
                self.assertIsNone(item["generatedExpression"])
                self.assertIsNone(item["targetProperty"])
            self.assertEqual(item["sourceSha256"], res["sourceSha256"])

    def test_40_coverage_report_and_unsupported_report_consistent(self):
        cov = read_json(COVERAGE)
        uns = read_json(UNSUPPORTED)
        s = cov["summary"]
        self.assertEqual(s["formulasTotal"], 50)
        self.assertEqual(s["formulasProcessed"], 50)
        self.assertEqual(s["formulasWithResult"], 50)
        self.assertEqual(s["parseErrors"], 0)
        self.assertEqual(s["parsedOk"], 50)
        self.assertEqual(s["converted"], 17)
        self.assertEqual(s["unsupported"], 33)
        self.assertEqual(s["converted"] + s["unsupported"], 50)
        self.assertEqual(s["unresolved"], 0)
        self.assertEqual(s["unresolvedFormulaIds"], [])
        self.assertEqual(s["fieldReferenceOccurrences"], 116)
        self.assertEqual(s["fieldReferenceOccurrencesResolvedToTarget"], 116)
        self.assertEqual(s["fieldReferenceOccurrencesMappedSameForm"], 105)
        self.assertEqual(s["functionsObservedDistinct"], 9)
        self.assertEqual(s["functionCatalogTotal"], 200)
        self.assertEqual(s["functionMappingsVerified"], 0)
        self.assertEqual(len(cov["formulas"]), 50)
        self.assertTrue(all(r["processed"] for r in cov["formulas"]))
        self.assertTrue(all(r["sourcePreserved"] for r in cov["formulas"]))
        self.assertEqual(len(s["convertedFormulaIds"]), 17)
        self.assertEqual(len(s["unsupportedFormulaIds"]), 33)
        self.assertEqual(set(s["convertedFormulaIds"]) | set(s["unsupportedFormulaIds"]), {r["formulaId"] for r in self.reg["items"]})
        self.assertEqual(uns["totalUnsupported"], 33)
        self.assertEqual(uns["totalConverted"], 17)
        self.assertEqual(len(uns["items"]), 33)
        self.assertTrue(uns["items"])
        for item in uns["items"]:
            self.assertEqual(item["status"], "unsupported")
            self.assertTrue(item["sourcePreserved"])
            self.assertTrue(item["sourcePreservedExact"])
            self.assertIsNone(item["converterOutputExpression"])
            self.assertTrue(item["reasonCodes"])
            self.assertTrue(item["sourceFormula"])
        self.assertEqual(cov["unsupported"]["byReasonCode"]["FUNCTION_MAPPING_UNVERIFIED"], 31)
        self.assertEqual(cov["unsupported"]["byReasonCode"]["CROSS_FORM_REFERENCE_UNVERIFIED"], 9)

    def test_41_documentation_and_api_exports_exist(self):
        readme = (FW / "mappings/README.md").read_text(encoding="utf-8")
        for token in ["load_mapping", "convert_formula", "FORMULA_COVERAGE.json", "UNSUPPORTED_FORMULAS.json", "sourcePreserved"]:
            self.assertIn(token, readme)
        import eteams_to_cloudpivot.converters.formula_api as api
        self.assertIs(api.convert_formula, convert_formula)
        self.assertIs(api.context_from_registry_record, context_from_registry_record)
        self.assertTrue(callable(load_mapping))


if __name__ == "__main__":
    unittest.main(verbosity=2)
