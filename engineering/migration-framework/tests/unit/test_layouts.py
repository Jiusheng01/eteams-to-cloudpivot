"""Unit tests for the deterministic eteams -> CloudPivot layout module.

Covers:
* all five real frozen eteams forms (preview.json + fields.json) end to end;
* handover 3-column / 2-column grouping and inline labels;
* all 18 Paragraphs mapped to 200 Group Title / 202 Description (never a
  business-field binding), native 202 payload contract and safe HTML;
* duplicate titles bound by source fieldId only (描述 / 交接人 / 扣款金额 ...);
* the onboard fields.json-only legacy records (inventoried, never silently
  dropped, never laid out);
* 24-grid span allocation incl. 4-col, weighted and arbitrary-count rows;
* fail-closed behaviour for unknown components and unrepresentable layouts;
* determinism, key regex/length, input immutability.

The real-form fixtures are required repository evidence; a missing fixture
fails loudly (no silent skip).
"""
from __future__ import annotations

import copy
import html
import json
import re
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]  # migration-framework/
_WORKSPACE = _ROOT.parent
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from eteams_to_cloudpivot.layouts import (  # noqa: E402
    DESCRIPTION_HEIGHT_CAP,
    DESCRIPTION_MIN_HEIGHT,
    LAYOUT_IR_KIND,
    TARGET_CODE_MAX_LEN,
    TARGET_CODE_RE,
    LayoutCompileError,
    LayoutExtractionError,
    allocate_row_spans,
    apply_severity_style,
    build_description_widget,
    build_group_title_widget,
    compile_target_layout,
    description_height_details,
    estimate_description_height,
    extract_source_layout,
    sanitize_rich_text,
)

RAW_FORMS = _WORKSPACE / "eteams-form-export" / "raw" / "forms" / "workflow"
BASELINE = _ROOT / "closure" / "runs" / "RUN-20261220-HR-R3-BASELINE" / "readback_snapshot.json"
TARGET_IR = _ROOT / "closure" / "TARGET_APPLICATION_IR.json"

FID_HANDOVER = "1963478540709329220"
FID_REGULAR = "5213696446840809373"
FID_ONBOARD = "8663713445274687204"
FID_TRANSFER = "826679366552150016"
FID_RESIGN = "7413478141361531013"
ALL_FIDS = [FID_HANDOVER, FID_REGULAR, FID_ONBOARD, FID_TRANSFER, FID_RESIGN]

EXPECTED = {
    FID_HANDOVER: {
        "modelCode": "mhr_handover", "nodes": 102, "rootBlocks": 23, "rows": 15, "columns": 36,
        "topLevelFields": 31, "subtableColumns": 6, "dataFields": 37, "subtables": 2,
        "paragraphs": 11, "existingControls": 33, "draftAttributes": 44, "viewRows": 23,
        "groupTitles": 4, "descriptions": 7, "inlineDescriptions": 5,
    },
    FID_REGULAR: {
        "modelCode": "mhr_regular", "nodes": 28, "rootBlocks": 11, "rows": 3, "columns": 7,
        "topLevelFields": 11, "subtableColumns": 2, "dataFields": 13, "subtables": 1,
        "paragraphs": 3, "existingControls": 12, "draftAttributes": 15, "viewRows": 11,
        "groupTitles": 1, "descriptions": 2, "inlineDescriptions": 0,
    },
    FID_ONBOARD: {
        "modelCode": "mhr_onboard", "nodes": 40, "rootBlocks": 9, "rows": 5, "columns": 15,
        "topLevelFields": 17, "subtableColumns": 0, "dataFields": 17, "subtables": 0,
        "paragraphs": 2, "existingControls": 17, "draftAttributes": 19, "viewRows": 9,
        "groupTitles": 1, "descriptions": 1, "inlineDescriptions": 0,
    },
    FID_TRANSFER: {
        "modelCode": "mhr_transfer", "nodes": 26, "rootBlocks": 9, "rows": 4, "columns": 8,
        "topLevelFields": 12, "subtableColumns": 0, "dataFields": 12, "subtables": 0,
        "paragraphs": 1, "existingControls": 12, "draftAttributes": 13, "viewRows": 9,
        "groupTitles": 1, "descriptions": 0, "inlineDescriptions": 0,
    },
    FID_RESIGN: {
        "modelCode": "mhr_resign", "nodes": 24, "rootBlocks": 9, "rows": 3, "columns": 7,
        "topLevelFields": 12, "subtableColumns": 0, "dataFields": 12, "subtables": 0,
        "paragraphs": 1, "existingControls": 12, "draftAttributes": 13, "viewRows": 9,
        "groupTitles": 1, "descriptions": 0, "inlineDescriptions": 0,
    },
}

PARAGRAPH_TOTALS = {"total": 18, "groupTitles": 8, "descriptions": 10}


# ---------------------------------------------------------------------------
# synthetic fixture helpers
# ---------------------------------------------------------------------------
def _field(field_id: str, title: str = "字段", component: str = "Text") -> dict:
    return {
        "componentKey": component, "fieldId": field_id, "title": title,
        "index": "0", "order": "0", "size": "medium",
    }


def _paragraph(field_id: str, content: str, style: str = "alert-e-default", title: str = "") -> dict:
    return {
        "componentKey": "Paragraph", "fieldId": field_id, "title": title,
        "style": style, "content": content, "index": "0", "order": "0",
    }


def _slot(*children, size="1") -> dict:
    return {
        "componentKey": "ColumnPanel", "size": str(size), "index": "0", "order": "0",
        "title": "", "layoutDetail": list(children),
    }


def _row(*slots, size=None) -> dict:
    return {
        "componentKey": "ColumnPanel", "size": str(len(slots) if size is None else size),
        "index": "0", "order": "0", "title": "", "layoutDetail": list(slots),
    }


def _subtable(table_id: str, *columns, size="3") -> dict:
    return {
        "componentKey": "DataTable", "subFormId": table_id, "size": str(size),
        "index": "0", "order": "0", "title": "", "layoutDetail": list(columns),
    }


def _preview(root_children, form_id="9000000000000000001", name="合成布局测试") -> dict:
    root = {
        "componentKey": "ColumnPanel", "size": "1", "index": "0", "order": "0",
        "title": "", "layoutDetail": list(root_children),
    }
    return {
        "formId": form_id,
        "form": {"id": form_id, "name": name},
        "formLayout": {
            "id": "9000000000000000002", "layoutType": "pc", "name": name,
            "layoutDetail": json.dumps(root, ensure_ascii=False),
        },
    }


def _fields_doc(field_specs=(), form_id="9000000000000000001") -> dict:
    """Build a minimal fields.json consistent with a synthetic preview."""
    entries = []
    for i, spec in enumerate(field_specs):
        fid, title, component = spec
        ld = {"componentKey": component, "fieldId": fid, "title": title, "order": str(i)}
        ftype = "panel" if component == "Paragraph" else ("subform" if component == "DataTable" else "field")
        entries.append(
            {
                "id": "L%04d" % i, "fieldId": fid, "fieldType": ftype,
                "layoutId": "9000000000000000002", "parentId": "9000000000000000002",
                "layoutDetail": json.dumps(ld, ensure_ascii=False),
            }
        )
    return {"formId": form_id, "fieldLayoutList": entries}


def _target_widgets(mapping: dict[str, str]) -> dict[str, dict]:
    return {
        code: {"key": code, "type": 1, "options": {"name": "控件-" + code, "visible": True, "span": None}}
        for code in mapping.values()
    }


def _compile_synthetic(root_children, mapping, *, model_code="model_x"):
    """Build a synthetic preview/fields doc, extract and compile it."""
    preview = _preview(root_children)
    fields_doc = {"fieldId": "unused", "fieldLayoutList": []}
    # fields doc is only a cross-check inventory; keep it minimal (warnings only)
    layout = extract_source_layout(preview, fields_doc)
    controls = _target_widgets(mapping)
    result = compile_target_layout(
        layout, model_code=model_code, field_code_by_source_id=mapping,
        target_field_controls=controls,
    )
    return layout, result


def _compile_error_codes(layout, mapping=None, *, controls=None, model_code="model_x") -> list[str]:
    mapping = mapping or {}
    try:
        compile_target_layout(
            layout, model_code=model_code, field_code_by_source_id=mapping,
            target_field_controls=controls if controls is not None else _target_widgets(mapping),
        )
    except LayoutCompileError as exc:
        return [e.get("code") for e in exc.errors]
    raise AssertionError("expected LayoutCompileError")


def _raw_inventory(preview: dict) -> dict:
    """Independent traversal of the raw preview tree (test oracle)."""
    raw = preview["formLayout"]["layoutDetail"]
    root = json.loads(raw) if isinstance(raw, str) else raw
    out = {"topFieldIds": [], "subColumnIds": [], "subtableIds": [], "paragraphIds": [], "nodes": 0}

    def walk(node, *, in_sub=False):
        out["nodes"] += 1
        ck = node.get("componentKey")
        if ck == "ColumnPanel":
            for child in node.get("layoutDetail") or []:
                walk(child, in_sub=in_sub)
        elif ck == "Paragraph":
            out["paragraphIds"].append(str(node.get("fieldId")))
        elif ck == "DataTable":
            out["subtableIds"].append(str(node.get("subFormId")))
            for child in node.get("layoutDetail") or []:
                walk(child, in_sub=True)
        else:
            bucket = "subColumnIds" if in_sub else "topFieldIds"
            out[bucket].append(str(node.get("fieldId")))

    walk(root)
    return out


def _parent_index(path) -> tuple[int, ...]:
    return tuple(path)


def _entry_by_target_key(result: dict, key: str) -> dict:
    for entry in result["nodeMapping"].values():
        if entry.get("targetKey") == key:
            return entry
    raise AssertionError(f"no nodeMapping entry for target key {key!r}")


def _all_paragraph_entries(forms: dict) -> list[tuple[str, dict, dict, dict]]:
    """Return (formId, layout, result, entry) for every Paragraph node."""
    out = []
    for fid in ALL_FIDS:
        f = forms[fid]
        for node in f["layout"]["nodes"]:
            if node["kind"] == "paragraph":
                out.append((fid, f["layout"], f["result"], f["result"]["nodeMapping"][node["nodeId"]]))
    return out


# ---------------------------------------------------------------------------
# real forms
# ---------------------------------------------------------------------------
class RealFormsLayoutTests(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        for path in (RAW_FORMS, BASELINE, TARGET_IR):
            if not path.exists():
                raise AssertionError(f"required repository fixture missing: {path}")
        cls.ir_doc = json.loads(TARGET_IR.read_text(encoding="utf-8"))
        cls.snapshot = json.loads(BASELINE.read_text(encoding="utf-8"))
        cls.forms = {}
        for model in cls.ir_doc["models"]:
            fid = str(model["sourceFormId"])
            mc = model["modelCode"]
            preview = json.loads((RAW_FORMS / fid / "preview.json").read_text(encoding="utf-8"))
            fields_doc = json.loads((RAW_FORMS / fid / "fields.json").read_text(encoding="utf-8"))
            layout = extract_source_layout(preview, fields_doc)
            field_map = {str(k): str(v["targetCode"]) for k, v in model["mapping"].items()}
            subtable_map = {str(st["sourceSubTableId"]): str(st["code"]) for st in model.get("subtables", [])}
            controls = json.loads(cls.snapshot["forms"][mc]["get"]["draftAttributesJson"])
            controls_before = copy.deepcopy(controls)
            result = compile_target_layout(
                layout,
                model_code=mc,
                field_code_by_source_id=field_map,
                target_field_controls=controls,
                subtable_code_by_source_table_id=subtable_map,
            )
            cls.forms[fid] = {
                "formId": fid,
                "model": model,
                "modelCode": mc,
                "preview": preview,
                "fieldsDoc": fields_doc,
                "layout": layout,
                "result": result,
                "fieldMap": field_map,
                "subtableMap": subtable_map,
                "controls": controls,
                "controlsBefore": controls_before,
            }

    # -- fixture sanity / counts ----------------------------------------
    def test_real_fixtures_exist_and_cover_five_forms(self):
        self.assertEqual(set(self.forms), set(ALL_FIDS))
        self.assertEqual(len(self.forms), 5)
        for fid in ALL_FIDS:
            self.assertTrue((RAW_FORMS / fid / "preview.json").is_file())
            self.assertTrue((RAW_FORMS / fid / "fields.json").is_file())
            self.assertEqual(self.forms[fid]["layout"]["kind"], LAYOUT_IR_KIND)
            self.assertEqual(self.forms[fid]["result"]["kind"], "cloudpivot-draft-layout")

    def test_all_five_forms_extract_and_compile_with_expected_counts(self):
        for fid in ALL_FIDS:
            exp = EXPECTED[fid]
            me = self.forms[fid]
            layout, result, model_code = me["layout"], me["result"], me["modelCode"]
            counts = layout["counts"]
            self.assertEqual(layout["validation"]["errors"], [], model_code)
            self.assertEqual(counts["nodes"], exp["nodes"], model_code)
            self.assertEqual(len(layout["nodes"]), exp["nodes"], model_code)
            for key in ("rootBlocks", "rows", "columns", "topLevelFields", "subtableColumns",
                        "dataFields", "subtables", "paragraphs"):
                self.assertEqual(counts[key], exp[key], f"{model_code} counts.{key}")
            self.assertEqual(counts["unknownNodes"], 0, model_code)
            self.assertEqual(counts["panelNodes"], 0, model_code)
            self.assertEqual(len(layout["root"]["children"]), exp["rootBlocks"], model_code)
            self.assertEqual(len(layout["inventory"]["topLevelFieldIds"]), exp["topLevelFields"], model_code)
            self.assertEqual(len(layout["inventory"]["subtableColumnIds"]), exp["subtableColumns"], model_code)
            self.assertEqual(len(layout["inventory"]["subtableIds"]), exp["subtables"], model_code)
            self.assertEqual(len(layout["inventory"]["paragraphIds"]), exp["paragraphs"], model_code)

            # independent raw-tree oracle: no node / leaf dropped
            raw_inv = _raw_inventory(me["preview"])
            self.assertEqual(raw_inv["nodes"], exp["nodes"], model_code)
            self.assertEqual(raw_inv["topFieldIds"], layout["inventory"]["topLevelFieldIds"], model_code)
            self.assertEqual(raw_inv["subColumnIds"], layout["inventory"]["subtableColumnIds"], model_code)
            self.assertEqual(raw_inv["subtableIds"], layout["inventory"]["subtableIds"], model_code)
            self.assertEqual(raw_inv["paragraphIds"], layout["inventory"]["paragraphIds"], model_code)

            cov = result["coverage"]
            self.assertTrue(cov["ok"], model_code)
            for key in ("nodes", "rows", "columns", "topLevelFields", "subtableColumns",
                        "dataFields", "subtables", "paragraphs"):
                self.assertEqual(cov["source"][key], exp[key], f"{model_code} source.{key}")
                self.assertEqual(cov["mapped"][key], exp[key], f"{model_code} mapped.{key}")
            for key, value in cov["unmapped"].items():
                self.assertEqual(value, [], f"{model_code} unmapped.{key}")
            self.assertEqual(len(result["nodeMapping"]), exp["nodes"], model_code)
            self.assertEqual(cov["mapped"]["groupTitles"], exp["groupTitles"], model_code)
            self.assertEqual(cov["mapped"]["descriptions"], exp["descriptions"], model_code)
            self.assertEqual(cov["mapped"]["inlineDescriptions"], exp["inlineDescriptions"], model_code)

            target = cov["target"]
            self.assertEqual(target["draftAttributes"], exp["draftAttributes"], model_code)
            self.assertEqual(target["existingDataControlsUsed"], exp["existingControls"], model_code)
            self.assertEqual(target["generatedNonDataControls"], exp["paragraphs"], model_code)
            self.assertEqual(target["viewRows"], exp["viewRows"], model_code)
            self.assertEqual(target["viewKeys"], exp["draftAttributes"], model_code)
            self.assertEqual(target["expectedViewRowsFromSource"], exp["viewRows"], model_code)
            self.assertEqual(target["multiColumnRows"], exp["rows"], model_code)
            self.assertEqual(target["singleColumnRows"], exp["viewRows"] - exp["rows"], model_code)
            self.assertTrue(target["uniqueViewKeys"], model_code)
            self.assertTrue(target["allViewKeysInAttributes"], model_code)
            self.assertTrue(target["allAttributesReferenced"], model_code)
            self.assertTrue(target["allSpansWithinGrid"], model_code)
            self.assertTrue(target["allRowSumsWithinGrid"], model_code)
            self.assertEqual(target["unreferencedExistingControls"], [], model_code)
            self.assertEqual(len(result["draftView"]), exp["viewRows"], model_code)
            self.assertEqual(len(result["draftAttributes"]), exp["draftAttributes"], model_code)
            self.assertEqual(len(result["viewRowMeta"]), exp["viewRows"], model_code)

            # valid and warning-only where source evidence has known legacy notes
            self.assertTrue(result["validation"]["ok"], model_code)
            self.assertEqual(result["validation"]["errors"], [], model_code)
            self.assertEqual(result["validation"]["warnings"], layout["validation"]["warnings"], model_code)

    def test_draft_view_keys_order_and_span_invariants(self):
        for fid in ALL_FIDS:
            me = self.forms[fid]
            result = me["result"]
            mc = me["modelCode"]
            view = result["draftView"]
            flat = [k for row in view for k in row]
            self.assertEqual(len(flat), len(set(flat)), mc)
            self.assertEqual(flat, list(result["draftAttributes"].keys()), mc)
            self.assertEqual(set(flat), set(json.loads(result["draftAttributesJson"]).keys()), mc)
            self.assertEqual(view, json.loads(result["draftViewJson"]), mc)

            for row, spans, meta in zip(view, [m["spans"] for m in result["viewRowMeta"]], result["viewRowMeta"]):
                self.assertEqual(len(row), len(spans), mc)
                self.assertEqual(meta["keys"], row, mc)
                self.assertEqual(meta["spanSum"], 24, mc)
                self.assertEqual(sum(spans), 24, mc)
                self.assertTrue(all(isinstance(s, int) and 1 <= s <= 24 for s in spans), mc)
                self.assertEqual(meta["columnCount"], len(row), mc)
                self.assertEqual(meta["sourceNodeId"], result["nodeMapping"][meta["sourceNodeId"]]["sourceNodeId"], mc)

            # view key order == pre-order emission order of leaf source nodes
            emitted = [
                e["targetKey"] for e in result["nodeMapping"].values()
                if e["targetKind"] in ("data_field", "subtable", "group_title", "description")
                and e["targetRowIndex"] is not None
            ]
            self.assertEqual(flat, emitted, mc)

    def test_data_widgets_are_merged_only_for_span_and_key(self):
        for fid in ALL_FIDS:
            me = self.forms[fid]
            controls = me["controls"]
            result = me["result"]
            mc = me["modelCode"]
            self.assertEqual(controls, me["controlsBefore"], f"{mc}: compile mutated its input controls")
            for code, old in controls.items():
                self.assertIn(code, result["draftAttributes"], f"{mc}: missing {code}")
                expected = copy.deepcopy(old)
                expected.setdefault("options", {})["span"] = result["draftAttributes"][code]["options"]["span"]
                if "key" not in expected:
                    expected["key"] = code
                self.assertEqual(result["draftAttributes"][code], expected, f"{mc}: widget {code} changed beyond options.span")
                self.assertIn(result["draftAttributes"][code]["options"]["span"], (8, 12, 24), f"{mc}: {code}")
            # subtable columns are deep-copied untouched
            for code, old in controls.items():
                if old.get("type") == 201:
                    self.assertEqual(result["draftAttributes"][code]["columns"], old["columns"], f"{mc}: {code} columns changed")

    def test_handover_two_and_three_column_rows(self):
        me = self.forms[FID_HANDOVER]
        result = me["result"]

        def names(i):
            return [result["draftAttributes"][k]["options"].get("name") for k in result["draftView"][i]]

        spans = [m["spans"] for m in result["viewRowMeta"]]
        self.assertEqual(spans[0], [8, 8, 8])
        self.assertEqual(names(0), ["姓名", "部门", "岗位"])
        self.assertEqual(spans[1], [8, 8, 8])
        self.assertEqual(names(1), ["联系电话", "入职日期", "最后工作日"])

        two_col = [(i, spans[i], names(i)) for i in range(len(result["draftView"])) if spans[i] == [12, 12]]
        self.assertEqual(len(two_col), 9)
        expected_pairs = [
            ("钥匙已交", "交接人"), ("工作用品已交", "交接人"), ("eteams账号注销", "办理人"),
            ("社保停保/转移时间", "办理人"), ("缺勤/迟到扣款", "扣款金额"), ("月报/周报扣款", "扣款金额"),
            ("其他扣款", "扣款金额"), ("工资结算至", "工资"),
        ]
        self.assertEqual([tuple(n) for _, _, n in two_col[:8]], expected_pairs)
        # final 2-col row: inline success label + signature; both span 12
        self.assertEqual(two_col[-1][1], [12, 12])
        self.assertEqual(two_col[-1][2][1], "签名")
        w = result["draftAttributes"][result["draftView"][two_col[-1][0]][0]]
        self.assertEqual(w["type"], 202)

    def test_handover_inline_label_rows_stay_in_original_three_column_rows(self):
        me = self.forms[FID_HANDOVER]
        result = me["result"]
        labels = {4: "1，客户资料", 5: "2，商业合同", 6: "3，工作文件", 7: "4，其他交接事项"}
        for row_idx, label in labels.items():
            row = result["draftView"][row_idx]
            spans = result["viewRowMeta"][row_idx]["spans"]
            self.assertEqual(len(row), 3)
            self.assertEqual(spans, [8, 8, 8], f"row {row_idx}")
            first = result["draftAttributes"][row[0]]
            self.assertEqual(first["type"], 202)
            self.assertEqual(first["options"]["span"], 8)
            entry = _entry_by_target_key(result, row[0])
            self.assertEqual(entry["sourceKind"], "paragraph")
            self.assertEqual(entry["sourceStyle"], "alert-e-default")
            self.assertEqual(entry["placement"], "inline")
            self.assertEqual(entry["targetKind"], "description")
            self.assertEqual(entry["targetRowIndex"], row_idx)
            self.assertEqual(entry["targetColumnIndex"], 0)
            self.assertEqual(entry["targetSpan"], 8)
            inner = json.loads(first["options"]["name"])[0]
            self.assertIn(label, inner)
            # the two business fields next to the label stay in the same row
            names = [result["draftAttributes"][k]["options"].get("name") for k in row[1:]]
            self.assertEqual(names, ["描述", "交接人"])

        # inline alert-success "本人确认无误" is NOT a heading: 202, span 12, row preserved
        row = result["draftView"][-1]
        self.assertEqual(result["viewRowMeta"][-1]["spans"], [12, 12])
        entry = _entry_by_target_key(result, row[0])
        self.assertEqual(entry["sourceStyle"], "alert-success")
        self.assertEqual(entry["placement"], "inline")
        self.assertEqual(entry["targetType"], 202)
        self.assertEqual(entry["targetSpan"], 12)
        self.assertEqual(result["draftAttributes"][row[0]]["type"], 202)

    def test_all_18_paragraphs_map_to_200_or_202_never_to_business_fields(self):
        entries = _all_paragraph_entries(self.forms)
        self.assertEqual(len(entries), PARAGRAPH_TOTALS["total"])
        self.assertEqual(sum(1 for _, _, _, e in entries if e["targetType"] == 200), PARAGRAPH_TOTALS["groupTitles"])
        self.assertEqual(sum(1 for _, _, _, e in entries if e["targetType"] == 202), PARAGRAPH_TOTALS["descriptions"])
        for fid in ALL_FIDS:
            me = self.forms[fid]
            layout, result = me["layout"], me["result"]
            data_codes = set(me["fieldMap"].values())
            para_nodes = [n for n in layout["nodes"] if n["kind"] == "paragraph"]
            self.assertEqual(len(para_nodes), EXPECTED[fid]["paragraphs"], me["modelCode"])
            for node in para_nodes:
                entry = result["nodeMapping"][node["nodeId"]]
                self.assertIn(entry["targetType"], (200, 202), me["modelCode"])
                self.assertEqual(entry["targetKind"], "group_title" if entry["targetType"] == 200 else "description")
                expected_type = 200 if node["isStandaloneHeading"] else 202
                self.assertEqual(entry["targetType"], expected_type, me["modelCode"])
                key = entry["targetKey"]
                self.assertIsNotNone(key, me["modelCode"])
                self.assertRegex(key, r"^[A-Za-z][A-Za-z0-9_]{0,27}$")
                self.assertLessEqual(len(key), TARGET_CODE_MAX_LEN)
                self.assertNotIn(key, data_codes, "Paragraph must never bind to a business field code")
                self.assertFalse(key in me["controls"], "Paragraph key must be a new generated control")
                self.assertTrue(key.startswith(me["modelCode"] + "_"), key)
                widget = result["draftAttributes"][key]
                self.assertEqual(widget["type"], entry["targetType"])
                self.assertEqual(widget["key"], key)
                self.assertEqual(widget["options"]["span"], entry["targetSpan"])
                # top-level Paragraph -> 24; inline Paragraph -> column span (8 or 12)
                if node["placement"] == "top_level":
                    self.assertEqual(entry["targetSpan"], 24, me["modelCode"])
                else:
                    self.assertIn(entry["targetSpan"], (8, 12), me["modelCode"])
                    self.assertIn(entry["targetSpan"], [8, 12], me["modelCode"])
                # key is present in exactly one draftView row, at the mapped position
                row = result["draftView"][entry["targetRowIndex"]]
                self.assertEqual(row[entry["targetColumnIndex"]], key, me["modelCode"])
                self.assertEqual(result["viewRowMeta"][entry["targetRowIndex"]]["spans"][entry["targetColumnIndex"]],
                                 entry["targetSpan"])
        # all 18 source Paragraph ids are distinct
        para_ids = []
        for fid in ALL_FIDS:
            para_ids += [n["paragraphId"] for n in self.forms[fid]["layout"]["nodes"] if n["kind"] == "paragraph"]
        self.assertEqual(len(para_ids), len(set(para_ids)))

    def test_group_title_200_contract_and_titles(self):
        entries = _all_paragraph_entries(self.forms)
        gt = [(fid, e) for fid, _, _, e in entries if e["targetType"] == 200]
        self.assertEqual(len(gt), 8)
        expected_titles = {
            FID_HANDOVER: {"一、部门交接清单", "二、行政部门交接清单", "三、人力资源部交接清单", "四、财务部交接清单"},
            FID_REGULAR: {"达标业绩详情"},
            FID_ONBOARD: {"候选人信息"},
            FID_TRANSFER: {"审批意见"},
            FID_RESIGN: {"部门领导审批"},
        }
        observed: dict[str, set[str]] = {fid: set() for fid in ALL_FIDS}
        for fid, entry in gt:
            me = self.forms[fid]
            result = me["result"]
            key = entry["targetKey"]
            w = result["draftAttributes"][key]
            o = w["options"]
            self.assertEqual(w["type"], 200, key)
            self.assertEqual(w["key"], key)
            self.assertEqual(o["span"], 24, key)
            self.assertIsInstance(o["name"], str)
            self.assertEqual(o["name_i18n"], {"zh": o["name"]})
            self.assertFalse(o["expandable"], key)
            self.assertTrue(o["expand"], key)
            self.assertTrue(o["followFormTheme"], key)
            self.assertEqual(o["iconAlign"], "right")
            self.assertEqual(o["iconType"], "down-o")
            self.assertEqual(o["lineStyle"]["divisionLineType"], 1)
            self.assertEqual(o["styleInfo"]["fontSize"], 16)
            self.assertNotIn(key, set(me["fieldMap"].values()))
            self.assertEqual(entry["sourceKind"], "paragraph")
            self.assertEqual(entry["sourceStyle"], "alert-success")
            self.assertEqual(entry["placement"], "top_level")
            self.assertEqual(entry["targetSpan"], 24)
            # standalone heading = its own single-key, span-24 row
            row_idx = entry["targetRowIndex"]
            self.assertEqual(result["draftView"][row_idx], [key])
            self.assertEqual(result["viewRowMeta"][row_idx]["spans"], [24])
            observed[fid].add(o["name"])
        self.assertEqual(observed, expected_titles)

    def test_description_202_contract_safe_payload_and_business_text(self):
        entries = _all_paragraph_entries(self.forms)
        ds = [(fid, e) for fid, _, _, e in entries if e["targetType"] == 202]
        self.assertEqual(len(ds), 10)
        for fid, entry in ds:
            me = self.forms[fid]
            result = me["result"]
            key = entry["targetKey"]
            w = result["draftAttributes"][key]
            o = w["options"]
            self.assertEqual(w["type"], 202, key)
            self.assertEqual(o["code"], key)
            self.assertEqual(o["id"], key)
            self.assertEqual(o["span"], entry["targetSpan"])
            self.assertIsInstance(o["name"], str)
            payload = json.loads(o["name"])
            self.assertIsInstance(payload, list, key)
            self.assertEqual(len(payload), 1, key)
            doc = payload[0]
            self.assertTrue(doc.startswith("<head></head><body>"), key)
            self.assertTrue(doc.endswith("</body>"), key)
            self.assertEqual(o["name_i18n"], {"zh": o["name"]}, key)
            self.assertEqual(o["dataItemType"], "")
            self.assertEqual(o["displayFormula"], "")
            self.assertEqual(o["styleInfo"]["HeightType"], 1)
            self.assertEqual(o["styleInfo"]["borderRadius"], 2)
            inner = doc[len("<head></head><body>"):-len("</body>")]
            lowered = inner.lower()
            for bad in ("<script", "</script", "javascript:", "onerror", "onclick", "onload",
                        "<iframe", "<object", "<embed", "url(", "expression("):
                self.assertNotIn(bad, lowered, f"{key}: unsafe fragment {bad!r}")
            # every business line of the source Paragraph survives in the rendered HTML
            node = next(n for n in me["layout"]["nodes"] if n["nodeId"] == entry["sourceNodeId"])
            unescaped = html.unescape(inner)
            for line in [ln.strip() for ln in node["plainText"].splitlines() if ln.strip()]:
                self.assertIn(line, unescaped, f"{key}: lost business text {line!r}")
            # generated key is not a business field and appears once in the view
            self.assertNotIn(key, set(me["fieldMap"].values()))
            self.assertEqual(result["draftView"][entry["targetRowIndex"]][entry["targetColumnIndex"]], key)

    def test_description_heights_never_clip_long_or_multi_paragraph_content(self):
        """Regression: the fixed-height 202 renderer clipped handover ds06 at height 2.

        Native designer JS (46569.7cd82ccd.js ``heightStyle``) renders a 202
        Description as ``height: 32 + 56 * (styleInfo.height - 1) + 'px'`` with
        ``overflow: hidden``.  Lead's live post-save designer measurement for
        handover ds06 (4 paragraphs) was clientHeight=88 (height 2) vs
        scrollHeight=144, clipping item 3.  The compiler must compute a height
        from the sanitized visible content so long/multi-block descriptions
        never remain at the default 2.
        """
        heights: dict[tuple[str, str], int] = {}
        ds06_key = None
        for fid in ALL_FIDS:
            me = self.forms[fid]
            layout, result = me["layout"], me["result"]
            for node in layout["nodes"]:
                if node["kind"] != "paragraph":
                    continue
                entry = result["nodeMapping"][node["nodeId"]]
                if entry["targetType"] != 202:
                    continue
                key = entry["targetKey"]
                w = result["draftAttributes"][key]
                si = w["options"]["styleInfo"]
                # HeightType stays 1; height is an int within [2, CAP]
                self.assertEqual(si["HeightType"], 1, key)
                h = si["height"]
                self.assertIsInstance(h, int, key)
                self.assertGreaterEqual(h, DESCRIPTION_MIN_HEIGHT, key)
                self.assertLessEqual(h, DESCRIPTION_HEIGHT_CAP, key)
                heights[(fid, key)] = h
                details = description_height_details(w["options"]["name"], span=w["options"]["span"])
                self.assertEqual(details["height"], h, key)
                self.assertEqual(details["span"], w["options"]["span"], key)
                self.assertEqual(details["capacityPx"], 32 + 56 * (h - 1), key)
                # chosen height always covers the conservative content estimate
                self.assertGreaterEqual(details["capacityPx"], details["requiredPx"], key)
                is_long = details["blocks"] > 1 or details["lines"] > 3
                if is_long:
                    self.assertGreater(h, 2, f"{key}: long/multi-block Description left at default height 2")
                else:
                    self.assertEqual(h, 2, f"{key}: short one-liner must stay at native default 2")
                if "公司与离职员工确认" in node["plainText"]:
                    ds06_key = (fid, key)
                    self.assertEqual(details["blocks"], 4, key)
                    self.assertGreaterEqual(details["lines"], 5, key)
                    self.assertGreaterEqual(h, 4, "handover ds06 must get height >= 4")
                    # covers the lead-reported live designer scrollHeight 144px
                    self.assertGreaterEqual(details["capacityPx"], 144, key)
                    self.assertEqual(h, 4, key)

        self.assertIsNotNone(ds06_key, "handover ds06 not found")
        self.assertEqual(len(heights), 10)
        self.assertEqual(sum(1 for h in heights.values() if h > 2), 1, "only ds06 should grow for these 5 forms")
        self.assertEqual(heights[ds06_key], 4)
        for fid in ALL_FIDS:
            hs = sorted(h for (f, _), h in heights.items() if f == fid)
            if fid == FID_HANDOVER:
                self.assertEqual(hs, [2, 2, 2, 2, 2, 2, 4])
            else:
                self.assertTrue(all(h == 2 for h in hs), f"{fid}: {hs}")

    def test_semantic_colours_and_safe_inline_styles_in_compiled_html(self):
        def inner_for(fid, substring):
            me = self.forms[fid]
            node = next(n for n in me["layout"]["nodes"]
                        if n["kind"] == "paragraph" and substring in n["plainText"])
            entry = me["result"]["nodeMapping"][node["nodeId"]]
            w = me["result"]["draftAttributes"][entry["targetKey"]]
            return entry, json.loads(w["options"]["name"])[0]

        # handover: top-level danger notice keeps its centered 16px formatting and gets red
        entry, doc = inner_for(FID_HANDOVER, "该员工已申请离职")
        self.assertIn("text-align:center", doc)
        self.assertIn("font-size:16px", doc)
        self.assertIn("color:#c5221f", doc)
        self.assertEqual(entry["semantic"]["appliedColor"], "#c5221f")
        self.assertTrue(entry["semantic"]["styleApplied"])

        # handover: long multi-paragraph danger text keeps every paragraph and the colour
        entry, doc = inner_for(FID_HANDOVER, "公司与离职员工确认")
        self.assertIn("color:#c5221f", doc)
        text = html.unescape(doc)
        for fragment in ("公司与离职员工确认：", "1，请您确认以上清单交接完毕；",
                         "2，请您确认双方不存在需日后清偿的任何事项；",
                         "3，离职员工保证在离职后，保守本公司的商业机密"):
            self.assertIn(fragment, text)
        self.assertGreaterEqual(doc.count("<p"), 4)

        # alert-e-default inline labels get NO semantic colour and keep span 8
        entry, doc = inner_for(FID_HANDOVER, "1，客户资料")
        self.assertNotIn("color:", doc)
        self.assertEqual(entry["targetSpan"], 8)
        self.assertEqual(entry["semantic"]["appliedColor"], None)

        # inline alert-success "本人确认无误": stays 202, span 12, green
        entry, doc = inner_for(FID_HANDOVER, "本人确认无误")
        self.assertIn("color:#188038", doc)
        self.assertEqual(entry["targetSpan"], 12)
        self.assertFalse(entry["targetKey"].endswith("_gt05"))

        # regular: alert-info and alert-warning top-level captions -> 202 span 24 with colours
        entry, doc = inner_for(FID_REGULAR, "自我评价")
        self.assertIn("color:#1a73e8", doc)
        self.assertEqual(entry["targetSpan"], 24)
        entry, doc = inner_for(FID_REGULAR, "部门评价")
        self.assertIn("color:#b06000", doc)
        self.assertEqual(entry["targetSpan"], 24)

        # onboard danger gets red; the generic editor title "描述文字" is NOT
        # visible business text and must not be rendered (only 综合部信息备案)
        entry, doc = inner_for(FID_ONBOARD, "综合部信息备案")
        self.assertIn("color:#c5221f", doc)
        self.assertIn("综合部信息备案", doc)
        self.assertNotIn("描述文字", html.unescape(doc))

    def test_generic_editor_title_is_not_rendered_when_content_exists(self):
        """Regression: onboard Panel titles '描述文字' are editor metadata only."""
        # 200 Group Title: exactly the content plain text, no generic prefix
        me = self.forms[FID_ONBOARD]
        gt_nodes = [n for n in me["layout"]["nodes"]
                    if n["kind"] == "paragraph" and n["isStandaloneHeading"]]
        self.assertEqual(len(gt_nodes), 1)
        gt_key = me["result"]["nodeMapping"][gt_nodes[0]["nodeId"]]["targetKey"]
        self.assertEqual(me["result"]["draftAttributes"][gt_key]["options"]["name"], "候选人信息")
        # 202 Description: visible content only, generic title appears nowhere
        ds_nodes = [n for n in me["layout"]["nodes"]
                    if n["kind"] == "paragraph" and not n["isStandaloneHeading"]]
        self.assertEqual(len(ds_nodes), 1)
        ds_key = me["result"]["nodeMapping"][ds_nodes[0]["nodeId"]]["targetKey"]
        inner = json.loads(me["result"]["draftAttributes"][ds_key]["options"]["name"])[0]
        visible = html.unescape(re.sub(r"<[^>]+>", "", inner[len("<head></head><body>"):-len("</body>")]))
        self.assertEqual(visible.strip(), "综合部信息备案")
        self.assertNotIn("描述文字", visible)

        # every compiled 200/202 visible text across all five forms is free of the
        # generic editor placeholder and of any "generic title：" prefix
        for fid in ALL_FIDS:
            f = self.forms[fid]
            for node in f["layout"]["nodes"]:
                if node["kind"] != "paragraph":
                    continue
                entry = f["result"]["nodeMapping"][node["nodeId"]]
                w = f["result"]["draftAttributes"][entry["targetKey"]]
                if w["type"] == 200:
                    visible = w["options"]["name"]
                else:
                    doc = json.loads(w["options"]["name"])[0]
                    visible = html.unescape(re.sub(r"<[^>]+>", "", doc[len("<head></head><body>"):-len("</body>")]))
                self.assertNotIn("描述文字", visible, f"{fid} {entry['targetKey']}")
                self.assertNotIn("描述文字：", visible, f"{fid} {entry['targetKey']}")

        # transfer: title == content -> rendered once, deduped
        tf = self.forms[FID_TRANSFER]
        tf_node = next(n for n in tf["layout"]["nodes"] if n["kind"] == "paragraph")
        tf_key = tf["result"]["nodeMapping"][tf_node["nodeId"]]["targetKey"]
        tf_title = tf["result"]["draftAttributes"][tf_key]["options"]["name"]
        self.assertEqual(tf_title, "审批意见")
        self.assertEqual(tf_title.count("审批意见"), 1)
        self.assertEqual(tf_node["title"], "审批意见")  # metadata is still preserved in the IR
        self.assertFalse(tf_node["titleIncludedInDisplay"])

        # fallback: a content-less Paragraph may use its title as visible text
        fallback_root = [
            _paragraph("9900000000000000101", "", "alert-success", title="仅标题分组"),
            _paragraph("9900000000000000102", "", "alert-info", title="仅标题说明"),
        ]
        fallback_fields = _fields_doc([
            ("9900000000000000101", "仅标题分组", "Paragraph"),
            ("9900000000000000102", "仅标题说明", "Paragraph"),
        ])
        fl = extract_source_layout(_preview(fallback_root), fallback_fields)
        self.assertEqual(fl["validation"]["errors"], [])
        para_nodes = [n for n in fl["nodes"] if n["kind"] == "paragraph"]
        self.assertEqual(para_nodes[0]["displayText"], "仅标题分组")
        self.assertTrue(para_nodes[0]["titleIncludedInDisplay"])
        self.assertEqual(para_nodes[1]["displayText"], "仅标题说明")
        fr = compile_target_layout(fl, model_code="model_x", field_code_by_source_id={}, target_field_controls=None)
        north = fr["draftAttributes"][fr["draftView"][0][0]]
        self.assertEqual(north["type"], 200)
        self.assertEqual(north["options"]["name"], "仅标题分组")
        sout = json.loads(fr["draftAttributes"][fr["draftView"][1][0]]["options"]["name"])[0]
        self.assertIn("仅标题说明", sout)

    def test_duplicate_titles_bind_by_field_id_only(self):
        me = self.forms[FID_HANDOVER]
        layout, result, fmap = me["layout"], me["result"], me["fieldMap"]
        for title, expected_count in (("描述", 4), ("交接人", 6), ("扣款金额", 3), ("办理人", 2)):
            nodes = [n for n in layout["nodes"] if n["kind"] == "field" and n["title"] == title]
            self.assertEqual(len(nodes), expected_count, title)
            ids = [n["fieldId"] for n in nodes]
            self.assertEqual(len(set(ids)), len(ids), f"duplicate fieldId among {title!r}")
            codes = [result["nodeMapping"][n["nodeId"]]["targetKey"] for n in nodes]
            self.assertEqual(len(set(codes)), len(codes), f"duplicate target code among {title!r}")
            for node, code in zip(nodes, codes):
                self.assertEqual(code, fmap[node["fieldId"]], title)
                entry = result["nodeMapping"][node["nodeId"]]
                self.assertEqual(entry["sourceFieldId"], node["fieldId"])
                self.assertEqual(entry["mappingBasis"], "source fieldId")
                self.assertEqual(result["draftAttributes"][code]["options"]["name"], title)
        # duplicate title "补助" with an orphan fields.json record (onboard): only the placed field binds
        onb = self.forms[FID_ONBOARD]
        placed = [n for n in onb["layout"]["nodes"] if n["kind"] == "field" and n["title"] == "补助"]
        self.assertEqual(len(placed), 1)
        unplaced_ids = {i["fieldId"] for i in onb["layout"]["inventory"]["fieldsDoc"]["unplaced"]}
        self.assertNotIn(placed[0]["fieldId"], unplaced_ids)
        code = onb["result"]["nodeMapping"][placed[0]["nodeId"]]["targetKey"]
        self.assertEqual(code, onb["fieldMap"][placed[0]["fieldId"]])
        self.assertEqual(onb["result"]["draftAttributes"][code]["options"]["name"], "补助")

    def test_onboard_unplaced_fields_are_inventoried_not_silently_dropped(self):
        me = self.forms[FID_ONBOARD]
        layout, result = me["layout"], me["result"]
        doc_inv = layout["inventory"]["fieldsDoc"]
        self.assertEqual(doc_inv["entryCount"], 24)
        self.assertEqual(doc_inv["kindCounts"], {"field": 22, "paragraph": 2, "subtable": 0})
        unplaced = doc_inv["unplaced"]
        self.assertEqual(len(unplaced), 5)
        self.assertEqual({u["title"] for u in unplaced},
                         {"毕业院校", "紧急联系人", "紧急联系人电话", "实习岗位", "补助"})
        self.assertTrue(all(u["kind"] == "field" for u in unplaced))
        unplaced_ids = {u["fieldId"] for u in unplaced}
        self.assertEqual(len(unplaced_ids), 5)
        warn = [w for w in layout["validation"]["warnings"] if w["code"] == "fields_doc_unplaced"]
        self.assertEqual(len(warn), 1)
        self.assertEqual(warn[0]["detail"]["count"], 5)
        self.assertEqual({i["fieldId"] for i in warn[0]["detail"]["items"]}, unplaced_ids)
        # unplaced ids have no target mapping and appear nowhere in the compiled output
        for fid in unplaced_ids:
            self.assertNotIn(fid, me["fieldMap"])
        flat = [k for row in result["draftView"] for k in row]
        self.assertEqual(len(flat), 19)
        self.assertEqual(result["coverage"]["mapped"]["topLevelFields"], 17)
        self.assertEqual(result["coverage"]["mapped"]["dataFields"], 17)
        frozen = {k for k in flat}
        self.assertEqual(len(frozen), 19)  # 17 data + 1 group title + 1 description
        # no other real form has fields.json-only records
        for fid in (FID_HANDOVER, FID_REGULAR, FID_TRANSFER, FID_RESIGN):
            self.assertEqual(self.forms[fid]["layout"]["inventory"]["fieldsDoc"]["unplaced"], [], fid)
        # the only warning on onboard is the legacy/unplaced note (+ layout id of those records)
        self.assertIn("fields_doc_unplaced", [w["code"] for w in result["validation"]["warnings"]])

    def test_subtable_is_single_full_row_control_with_columns_preserved(self):
        for fid in (FID_HANDOVER, FID_REGULAR):
            me = self.forms[fid]
            layout, result = me["layout"], me["result"]
            subs = [n for n in layout["nodes"] if n["kind"] == "subtable"]
            self.assertEqual(len(subs), EXPECTED[fid]["subtables"])
            for sub in subs:
                entry = result["nodeMapping"][sub["nodeId"]]
                self.assertEqual(entry["targetKind"], "subtable")
                self.assertEqual(entry["targetType"], 201)
                self.assertEqual(entry["targetSpan"], 24)
                key = entry["targetKey"]
                self.assertEqual(key, me["subtableMap"][sub["sourceResourceId"]])
                w = result["draftAttributes"][key]
                self.assertEqual(w["type"], 201)
                self.assertEqual(w["columns"], me["controls"][key]["columns"])
                self.assertEqual(w["columns"], me["controlsBefore"][key]["columns"])
                row = entry["targetRowIndex"]
                self.assertEqual(result["draftView"][row], [key])
                self.assertEqual(result["viewRowMeta"][row]["spans"], [24])
                # columns are nested nodes, mapped inside the parent, never top-level rows
                col_nodes = [n for n in layout["nodes"] if n.get("parent") == sub["nodeId"]]
                self.assertEqual(len(col_nodes), sub["columnCount"])
                self.assertEqual(len(col_nodes), len(sub["columns"]))
                self.assertEqual(sub["columnCount"], EXPECTED[fid]["subtableColumns"] if fid == FID_REGULAR else 3)
                top_flat = [k for r in result["draftView"] for k in r]
                for c in col_nodes:
                    ce = result["nodeMapping"][c["nodeId"]]
                    self.assertEqual(ce["targetKind"], "subtable_column")
                    self.assertEqual(ce["targetType"], me["controls"][key]["columns"][ce["targetColumnIndex"]]["type"])
                    self.assertEqual(ce["targetKey"], me["fieldMap"][c["fieldId"]])
                    self.assertEqual(ce["parentTargetKey"], key)
                    self.assertEqual(ce["parentSourceNodeId"], sub["nodeId"])
                    self.assertIsNone(ce["targetRowIndex"])
                    self.assertIsNone(ce["targetSpan"])
                    self.assertNotIn(ce["targetKey"], top_flat, "subtable column must not be a top-level control")
                    self.assertNotIn(ce["targetKey"], result["draftAttributes"])
            self.assertEqual(result["coverage"]["mapped"]["subtableColumns"], EXPECTED[fid]["subtableColumns"])
            self.assertEqual(result["coverage"]["mapped"]["subtables"], EXPECTED[fid]["subtables"])

    # -- determinism / purity -------------------------------------------
    def test_deterministic_extract_and_compile(self):
        for fid in ALL_FIDS:
            me = self.forms[fid]
            mc = me["modelCode"]
            pv2 = json.loads((RAW_FORMS / fid / "preview.json").read_text(encoding="utf-8"))
            fd2 = json.loads((RAW_FORMS / fid / "fields.json").read_text(encoding="utf-8"))
            layout2 = extract_source_layout(pv2, fd2)
            self.assertEqual(layout2, me["layout"], mc)
            self.assertEqual(layout2["fingerprintSha256"], me["layout"]["fingerprintSha256"], mc)
            self.assertEqual(len(layout2["fingerprintSha256"]), 64, mc)

            controls2 = copy.deepcopy(me["controls"])
            result2 = compile_target_layout(
                layout2, model_code=mc, field_code_by_source_id=dict(me["fieldMap"]),
                target_field_controls=controls2, subtable_code_by_source_table_id=dict(me["subtableMap"]),
            )
            self.assertEqual(result2, me["result"], mc)
            self.assertEqual(result2["draftAttributesJson"], me["result"]["draftAttributesJson"], mc)
            self.assertEqual(result2["draftViewJson"], me["result"]["draftViewJson"], mc)
            self.assertEqual(result2["fingerprintSha256"], me["result"]["fingerprintSha256"], mc)
            self.assertEqual(controls2, me["controlsBefore"], mc)

            # a list of widgets is accepted as target_field_controls too
            as_list = list(copy.deepcopy(me["controls"]).values())
            result3 = compile_target_layout(
                layout2, model_code=mc, field_code_by_source_id=dict(me["fieldMap"]),
                target_field_controls=as_list, subtable_code_by_source_table_id=dict(me["subtableMap"]),
            )
            self.assertEqual(result3["draftAttributesJson"], me["result"]["draftAttributesJson"], mc)
            self.assertEqual(result3["draftViewJson"], me["result"]["draftViewJson"], mc)

            # generated non-data keys never collide with business field codes
            generated = [k for k in me["result"]["draftAttributes"] if k not in me["controls"]]
            self.assertEqual(len(generated), EXPECTED[fid]["paragraphs"], mc)
            self.assertEqual(len(generated), len(set(generated)), mc)
            for key in generated:
                self.assertRegex(key, r"^[A-Za-z][A-Za-z0-9_]{0,27}$")
                self.assertLessEqual(len(key), TARGET_CODE_MAX_LEN)
                self.assertTrue(key.startswith(mc + "_"), key)

    def test_ir_has_no_unknown_nodes_and_paragraph_html_is_safe(self):
        for fid in ALL_FIDS:
            me = self.forms[fid]
            for node in me["layout"]["nodes"]:
                self.assertNotIn(node["kind"], ("unknown", "unsupported"), me["modelCode"])
                if node["kind"] == "paragraph":
                    safe = node["html"].lower()
                    for bad in ("<script", "javascript:", "onerror", "onclick", "<iframe"):
                        self.assertNotIn(bad, safe, node["nodeId"])
                    self.assertEqual(node["sanitization"]["droppedElements"], 0, node["nodeId"])
                    self.assertEqual(node["sanitization"]["removedAttributes"], [], node["nodeId"])
                    self.assertIsInstance(node["plainText"], str)
                    self.assertIsInstance(node["displayHtml"], str)


# ---------------------------------------------------------------------------
# 24-grid allocation and synthetic edges
# ---------------------------------------------------------------------------
class RowSpanAllocationTests(unittest.TestCase):
    def test_equal_columns_use_exact_24_over_n_when_divisible(self):
        self.assertEqual(allocate_row_spans([1]), [24])
        self.assertEqual(allocate_row_spans([1, 1]), [12, 12])
        self.assertEqual(allocate_row_spans([1, 1, 1]), [8, 8, 8])
        self.assertEqual(allocate_row_spans([1, 1, 1, 1]), [6, 6, 6, 6])
        self.assertEqual(allocate_row_spans([1, 1, 1, 1, 1, 1]), [4, 4, 4, 4, 4, 4])
        self.assertEqual(allocate_row_spans([1] * 24), [1] * 24)

    def test_non_divisible_and_weighted_rows_fall_back_within_24(self):
        self.assertEqual(allocate_row_spans([1, 1, 1, 1, 1]), [5, 5, 5, 5, 4])
        self.assertEqual(allocate_row_spans([2, 1, 1]), [12, 6, 6])
        self.assertEqual(allocate_row_spans([1, 1000]), [1, 23])
        self.assertEqual(allocate_row_spans([1] * 7), [4, 4, 4, 3, 3, 3, 3])
        for weights in ([1] * 5, [1] * 7, [1] * 11, [1] * 13, [1, 2, 3, 4], [5, 1, 1, 1]):
            spans = allocate_row_spans(weights)
            self.assertEqual(len(spans), len(weights))
            self.assertEqual(sum(spans), 24)
            self.assertTrue(all(isinstance(s, int) and 1 <= s <= 24 for s in spans))

    def test_invalid_weights_or_too_many_columns_raise(self):
        for weights in ([], [1] * 25, [0, 1], [-1, 2], [float("nan"), 1], [float("inf"), 1]):
            with self.assertRaises(ValueError):
                allocate_row_spans(weights)


class SyntheticEdgeLayoutTests(unittest.TestCase):
    maxDiff = None

    def test_four_column_weighted_and_five_column_rows_compile(self):
        four = ["900000000000000010%d" % i for i in range(1, 5)]
        weighted = ["900000000000000020%d" % i for i in range(1, 4)]
        five = ["900000000000000030%d" % i for i in range(1, 6)]
        top = "9000000000000000401"
        mapping = {}
        titles = {}
        for i, fid in enumerate(four + weighted + five + [top]):
            code = "syn_%02d" % (i + 1)
            mapping[fid] = code
            titles[fid] = "字段%d" % (i + 1)
        root = [
            _row(*[_slot(_field(fid, titles[fid])) for fid in four], size=4),
            _row(_slot(_field(weighted[0], titles[weighted[0]]), size="2"),
                 _slot(_field(weighted[1], titles[weighted[1]]), size="1"),
                 _slot(_field(weighted[2], titles[weighted[2]]), size="1"), size=3),
            _row(*[_slot(_field(fid, titles[fid])) for fid in five], size=5),
            _field(top, titles[top]),
        ]
        preview = _preview(root)
        fields_doc = _fields_doc([(fid, titles[fid], "Text") for fid in four + weighted + five + [top]])
        layout = extract_source_layout(preview, fields_doc)
        self.assertEqual(layout["validation"]["errors"], [])
        self.assertEqual(layout["counts"]["rows"], 3)
        self.assertEqual(layout["counts"]["columns"], 12)
        self.assertEqual(layout["counts"]["topLevelFields"], 13)
        controls = {
            code: {"key": code, "type": 1,
                   "options": {"name": titles[src], "visible": True, "span": None}}
            for src, code in mapping.items()
        }
        result = compile_target_layout(
            layout, model_code="syn_model", field_code_by_source_id=mapping,
            target_field_controls=controls,
        )
        self.assertTrue(result["coverage"]["ok"])
        self.assertEqual([m["spans"] for m in result["viewRowMeta"]],
                         [[6, 6, 6, 6], [12, 6, 6], [5, 5, 5, 5, 4], [24]])
        self.assertEqual([len(r) for r in result["draftView"]], [4, 3, 5, 1])
        self.assertEqual([sum(m["spans"]) for m in result["viewRowMeta"]], [24, 24, 24, 24])
        weighted_row = result["nodeMapping"][result["viewRowMeta"][1]["sourceNodeId"]]
        self.assertEqual(weighted_row["sourceSlotWeights"], [2.0, 1.0, 1.0])
        self.assertEqual(weighted_row["targetSpans"], [12, 6, 6])
        row_nodes = [n for n in layout["nodes"] if n["kind"] == "row"]
        self.assertEqual(row_nodes[0]["columnWidthRatios"], [0.25, 0.25, 0.25, 0.25])
        self.assertEqual(row_nodes[1]["columnWidthRatios"], [0.5, 0.25, 0.25])
        self.assertEqual(row_nodes[2]["columnWidthRatios"], [0.2, 0.2, 0.2, 0.2, 0.2])
        for key in result["draftView"][0] + result["draftView"][1] + result["draftView"][2]:
            self.assertIn(result["draftAttributes"][key]["options"]["name"], set(titles.values()))
        self.assertEqual(result["draftAttributes"][result["draftView"][3][0]]["options"]["name"], titles[top])

    def test_unknown_component_is_captured_then_compile_raises(self):
        unknown_id = "9100000000000000001"
        root = [
            {"componentKey": "MysteryWidget", "fieldId": unknown_id, "title": "未知组件", "layoutDetail": []},
            _paragraph("9100000000000000002", "<p>正常段落</p>", "alert-info"),
        ]
        layout = extract_source_layout(_preview(root), {"formId": "9000000000000000001", "fieldLayoutList": []})
        unknown = [n for n in layout["nodes"] if n["kind"] == "unknown"]
        self.assertEqual(len(unknown), 1)
        self.assertEqual(unknown[0]["componentKey"], "MysteryWidget")
        self.assertEqual(unknown[0]["sourceAttributes"]["fieldId"], unknown_id)
        self.assertIn("unknown_component", [e["code"] for e in layout["validation"]["errors"]])
        self.assertEqual(layout["counts"]["unknownNodes"], 1)
        codes = _compile_error_codes(layout)
        self.assertIn("unknown_component", codes)

    def test_unknown_structural_component_keeps_children_then_compile_raises(self):
        child = _field("9200000000000000001", "页签内字段")
        tab = {"componentKey": "TabControl", "title": "标签页", "layoutDetail": [child]}
        layout = extract_source_layout(_preview([tab]), {"formId": "9000000000000000001", "fieldLayoutList": []})
        unsupported = [n for n in layout["nodes"] if n["kind"] == "unsupported"]
        self.assertEqual(len(unsupported), 1)
        self.assertEqual(unsupported[0]["componentKey"], "TabControl")
        # child of the unsupported container is preserved as a normal node
        self.assertTrue(any(n["kind"] == "field" and n["fieldId"] == "9200000000000000001" for n in layout["nodes"]))
        self.assertIn("unsupported_component", [e["code"] for e in layout["validation"]["errors"]])
        codes = _compile_error_codes(layout, {"9200000000000000001": "syn_01"})
        self.assertIn("unsupported_component", codes)

    def test_nested_container_is_preserved_and_rejected(self):
        f1, f2 = "9300000000000000001", "9300000000000000002"
        nested_panel = _slot(_field(f1, "嵌套字段"))
        root = [_row(_slot(nested_panel), _slot(_field(f2, "并列字段")), size=2)]
        layout = extract_source_layout(_preview(root), {"formId": "9000000000000000001", "fieldLayoutList": []})
        self.assertEqual(layout["validation"]["errors"], [])
        self.assertEqual(layout["counts"]["panelNodes"], 1)
        self.assertEqual(layout["counts"]["topLevelFields"], 2)
        self.assertEqual(layout["counts"]["nodes"], 7)  # root + row + 2 cols + panel + 2 fields
        self.assertTrue(any(n["kind"] == "panel" for n in layout["nodes"]))
        self.assertTrue(any(n["kind"] == "field" and n["fieldId"] == f1 for n in layout["nodes"]))
        mapping = {f1: "syn_01", f2: "syn_02"}
        codes = _compile_error_codes(layout, mapping)
        self.assertIn("nested_container_unsupported", codes)

    def test_multi_control_column_and_empty_column_rejected(self):
        f1, f2, f3 = "9400000000000000001", "9400000000000000002", "9400000000000000003"
        multi_root = [_row(_slot(_field(f1), _field(f2)), _slot(_field(f3)), size=2)]
        layout = extract_source_layout(_preview(multi_root), {"formId": "9000000000000000001", "fieldLayoutList": []})
        self.assertEqual(layout["validation"]["errors"], [])
        codes = _compile_error_codes(layout, {f1: "syn_01", f2: "syn_02", f3: "syn_03"})
        self.assertIn("multi_control_column_unsupported", codes)

        empty_root = [_row(_slot(_field(f1)), _slot(), size=2)]
        layout2 = extract_source_layout(_preview(empty_root), {"formId": "9000000000000000001", "fieldLayoutList": []})
        self.assertEqual(layout2["counts"]["columns"], 2)
        self.assertEqual(layout2["counts"]["paragraphs"], 0)
        codes2 = _compile_error_codes(layout2, {f1: "syn_01"})
        self.assertIn("empty_column_unsupported", codes2)

    def test_column_count_mismatch_is_source_error_and_compile_error(self):
        f1, f2 = "9500000000000000001", "9500000000000000002"
        root = [_row(_slot(_field(f1)), _slot(_field(f2)), size=3)]
        layout = extract_source_layout(_preview(root), {"formId": "9000000000000000001", "fieldLayoutList": []})
        self.assertIn("column_count_mismatch", [e["code"] for e in layout["validation"]["errors"]])
        codes = _compile_error_codes(layout, {f1: "syn_01", f2: "syn_02"})
        self.assertIn("column_count_mismatch", codes)

    def test_missing_bindings_and_missing_or_wrong_target_controls_fail_closed(self):
        f1, f2 = "9600000000000000001", "9600000000000000002"
        root = [_row(_slot(_field(f1)), _slot(_field(f2)), size=2)]
        layout = extract_source_layout(_preview(root), {"formId": "9000000000000000001", "fieldLayoutList": []})

        codes = _compile_error_codes(layout, {f1: "syn_01"})
        self.assertIn("missing_field_binding", codes)

        codes = _compile_error_codes(layout, {f1: "syn_01", f2: "syn_02"},
                                      controls={"syn_01": _target_widgets({f1: "syn_01"})["syn_01"]})
        self.assertIn("missing_target_control", codes)

        wrong = _target_widgets({f1: "syn_01", f2: "syn_02"})
        wrong["syn_02"] = {"key": "syn_02", "type": 202, "options": {"name": "x"}}
        codes = _compile_error_codes(layout, {f1: "syn_01", f2: "syn_02"}, controls=wrong)
        self.assertIn("target_control_type_mismatch", codes)

        both_same = {f1: "syn_01", f2: "syn_01"}
        codes = _compile_error_codes(layout, both_same, controls=_target_widgets({"x": "syn_01"}))
        self.assertIn("duplicate_target_binding", codes)

        # invalid target codes (too long / bad shape) fail closed
        long_code = "a" * 29
        codes = _compile_error_codes(layout, {f1: long_code, f2: "syn_02"},
                                     controls={"syn_02": _target_widgets({"x": "syn_02"})["syn_02"]})
        self.assertIn("invalid_target_code", codes)

    def test_leaf_with_unexpected_children_is_captured_and_rejected(self):
        p = _paragraph("9950000000000000001", "<p>文本</p>", "alert-info")
        unexpected = _field("9950000000000000002", "意外子字段")
        p["layoutDetail"] = [unexpected]
        layout = extract_source_layout(_preview([p]), {"formId": "9000000000000000001", "fieldLayoutList": []})
        self.assertIn("leaf_has_children", [e["code"] for e in layout["validation"]["errors"]])
        self.assertEqual(layout["counts"]["nodes"], 3)  # root + paragraph + captured child
        self.assertTrue(any(n["kind"] == "field" and n["fieldId"] == "9950000000000000002" for n in layout["nodes"]))
        # compile refuses via the source validation error; nothing is silently dropped
        codes = _compile_error_codes(layout, {"9950000000000000002": "syn_01"})
        self.assertIn("leaf_has_children", codes)

    def test_subtable_inside_a_row_is_rejected(self):
        sid, cf1, cf2 = "9700000000000000001", "9700000000000000002", "9700000000000000003"
        root = [_row(_slot(_subtable(sid, _field(cf1, "列A"))), _slot(_field(cf2, "列B")), size=2)]
        layout = extract_source_layout(_preview(root), {"formId": "9000000000000000001", "fieldLayoutList": []})
        self.assertEqual(layout["validation"]["errors"], [])
        codes = _compile_error_codes(layout, {cf1: "syn_01", cf2: "syn_02"}, controls=_target_widgets({cf1: "syn_01", cf2: "syn_02"}))
        self.assertIn("subtable_inside_row_unsupported", codes)

    def test_generated_keys_always_fit_28_characters_and_avoid_collisions(self):
        p1, p2 = "9800000000000000001", "9800000000000000002"
        root = [
            _paragraph(p1, "<p>分组标题</p>", "alert-success"),
            _paragraph(p2, "<p>说明文字</p>", "alert-info"),
        ]
        fields_doc = _fields_doc([(p1, "分组标题", "Paragraph"), (p2, "说明文字", "Paragraph")])
        layout = extract_source_layout(_preview(root), fields_doc)
        self.assertEqual(layout["validation"]["errors"], [])
        long_model = "very_long_model_code_exceeding_twenty_eight_chars_1234567890"
        result = compile_target_layout(
            layout, model_code=long_model, field_code_by_source_id={}, target_field_controls=None,
        )
        keys = list(result["draftAttributes"])
        self.assertEqual(len(keys), 2)
        self.assertEqual(len(set(keys)), 2)
        for key in keys:
            self.assertRegex(key, r"^[A-Za-z][A-Za-z0-9_]{0,27}$")
            self.assertLessEqual(len(key), TARGET_CODE_MAX_LEN)
        self.assertEqual(result["coverage"]["target"]["viewRows"], 2)
        self.assertEqual([m["spans"] for m in result["viewRowMeta"]], [[24], [24]])

        # collision with a supplied target control code is skipped deterministically
        existing = {"m_gt01": {"key": "m_gt01", "type": 1, "options": {"name": "占位"}}}
        result2 = compile_target_layout(
            layout, model_code="m", field_code_by_source_id={}, target_field_controls=existing,
        )
        keys2 = list(result2["draftAttributes"])
        self.assertNotIn("m_gt01", keys2)
        self.assertIn("m_gt02", keys2)
        self.assertIn("m_ds01", keys2)
        self.assertEqual(len(keys2), len(set(keys2)))
        self.assertIn("unreferenced_target_controls", [w["code"] for w in result2["validation"]["warnings"]])

    def test_malformed_documents_raise_typed_extraction_errors(self):
        pv = _preview([])
        good_fields = {"formId": "9000000000000000001", "fieldLayoutList": []}
        with self.assertRaises(LayoutExtractionError):
            extract_source_layout({}, good_fields)
        with self.assertRaises(LayoutExtractionError):
            extract_source_layout(pv, {})
        bad = copy.deepcopy(pv)
        bad["formLayout"]["layoutDetail"] = "{not-json"
        with self.assertRaises(LayoutExtractionError):
            extract_source_layout(bad, good_fields)
        bad2 = copy.deepcopy(pv)
        bad2["formLayout"].pop("layoutDetail")
        with self.assertRaises(LayoutExtractionError):
            extract_source_layout(bad2, good_fields)
        # a parseable tree with a non-ColumnPanel root is an extraction error, not a crash
        bad3 = copy.deepcopy(pv)
        bad3["formLayout"]["layoutDetail"] = json.dumps({"componentKey": "Text", "fieldId": "x"})
        layout = extract_source_layout(bad3, {"formId": "9000000000000000001", "fieldLayoutList": []})
        self.assertIn("root_not_column_panel", [e["code"] for e in layout["validation"]["errors"]])
        self.assertIn("root_not_column_panel", _compile_error_codes(layout))


# ---------------------------------------------------------------------------
# 202 Description height estimation (native fixed-height clipping guard)
# ---------------------------------------------------------------------------
class DescriptionHeightTests(unittest.TestCase):
    @staticmethod
    def _doc(inner: str) -> list[str]:
        return ["<head></head><body>" + inner + "</body>"]

    def test_short_one_liners_default_to_native_height_2(self):
        for span in (24, 12, 8):
            self.assertEqual(
                estimate_description_height(self._doc("<p>1，客户资料</p>"), span=span), 2, span
            )
        self.assertEqual(
            estimate_description_height(
                self._doc("<p>该员工已申请离职，请依下列项目办理离职交接手续</p>"), span=24
            ),
            2,
        )
        self.assertEqual(estimate_description_height(self._doc("<p>Hello world</p>"), span=24), 2)
        self.assertEqual(estimate_description_height(self._doc("<p>审批意见</p>"), span=24), 2)
        # 2 short paragraphs (2 lines) still fit the 88px default
        self.assertEqual(
            estimate_description_height(self._doc("<p>第一段</p><p>第二段</p>"), span=24), 2
        )
        # empty / missing content keeps the native default
        self.assertEqual(estimate_description_height(None, span=24), 2)
        self.assertEqual(estimate_description_height(self._doc(""), span=24), 2)
        self.assertEqual(estimate_description_height(self._doc("<p>   </p>"), span=24), 2)

    def test_multi_paragraph_and_long_text_grow_conservatively(self):
        # Same shape as handover ds06: 3 short paragraphs + 1 long paragraph.
        inner = (
            "<p>公司与离职员工确认：</p>"
            "<p>1，请您确认以上清单交接完毕；</p>"
            "<p>2，请您确认双方不存在需日后清偿的任何事项；</p>"
            "<p>3，离职员工保证在离职后，保守本公司的商业机密，本公司的任何资源和有关本公司的任何信息，"
            "未经公司书面允许，不得向第三者透露，任何由此引发的法律责任由您个人承担。</p>"
        )
        det = description_height_details(self._doc(inner), span=24)
        self.assertEqual(det["blocks"], 4)
        self.assertGreaterEqual(det["lines"], 5)
        self.assertEqual(det["height"], 4)
        self.assertEqual(det["capacityPx"], 200)
        self.assertGreaterEqual(det["capacityPx"], det["requiredPx"])
        self.assertFalse(det["capped"])
        # a single long paragraph also wraps and grows above the default
        long_one = description_height_details(self._doc("<p>" + "长" * 220 + "</p>"), span=24)
        self.assertGreater(long_one["lines"], 3)
        self.assertGreater(long_one["height"], 2)
        self.assertGreaterEqual(long_one["capacityPx"], long_one["requiredPx"])
        # monotonic in the number of short paragraphs
        hs = [
            estimate_description_height(
                self._doc("".join(f"<p>第{i}段</p>" for i in range(n))), span=24
            )
            for n in range(1, 9)
        ]
        self.assertEqual(hs, sorted(hs))
        self.assertEqual(hs[0], 2)
        self.assertGreater(hs[-1], 2)
        # chosen height is the smallest units whose capacity covers required_px
        for n in (1, 2, 3, 4, 5, 6, 8, 12):
            det = description_height_details(
                self._doc("".join(f"<p>第{i}段说明文字</p>" for i in range(n))), span=24
            )
            self.assertGreaterEqual(det["capacityPx"], det["requiredPx"], n)
            if det["height"] > DESCRIPTION_MIN_HEIGHT and not det["capped"]:
                self.assertLess(32 + 56 * (det["height"] - 2), det["requiredPx"], n)

    def test_height_respects_span_width_and_is_capped(self):
        inner = "<p>" + "长" * 200 + "</p>"
        h24 = estimate_description_height(self._doc(inner), span=24)
        h12 = estimate_description_height(self._doc(inner), span=12)
        h8 = estimate_description_height(self._doc(inner), span=8)
        self.assertLessEqual(h24, h12)
        self.assertLess(h12, h8)  # narrower column wraps more -> taller
        self.assertGreater(h8, 2)
        d8 = description_height_details(self._doc(inner), span=8)
        self.assertEqual(d8["unitsPerLine"], 48)
        self.assertGreaterEqual(d8["capacityPx"], d8["requiredPx"])
        # a hard cap bounds extreme content (12 units -> 648px designer height)
        huge = "<p>" + "长" * 5000 + "</p>"
        det = description_height_details(self._doc(huge), span=24)
        self.assertTrue(det["capped"])
        self.assertEqual(det["height"], DESCRIPTION_HEIGHT_CAP)
        self.assertEqual(det["capacityPx"], 32 + 56 * (DESCRIPTION_HEIGHT_CAP - 1))
        self.assertGreater(det["requiredPx"], det["capacityPx"])
        # encoded options.name JSON-string-array is accepted like the list form
        doc = self._doc(inner)
        encoded = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(description_height_details(encoded, span=8)["height"], h8)
        # <br> inside one paragraph counts extra lines
        br = description_height_details(
            self._doc("<p>第一行<br>第二行<br>第三行<br>第四行</p>"), span=24
        )
        self.assertEqual(br["blocks"], 1)
        self.assertEqual(br["lines"], 4)
        self.assertGreater(br["height"], 2)

    def test_description_widget_builder_sets_computed_height_and_keeps_height_type(self):
        short = build_description_widget("m_ds01", self._doc("<p>1，客户资料</p>"), span=8)
        self.assertEqual(short["options"]["styleInfo"]["height"], 2)
        self.assertEqual(short["options"]["styleInfo"]["HeightType"], 1)
        long_doc = self._doc("<p>" + "长" * 200 + "</p>")
        long_widget = build_description_widget("m_ds02", long_doc, span=8)
        self.assertEqual(
            long_widget["options"]["styleInfo"]["height"],
            estimate_description_height(long_doc, span=8),
        )
        self.assertGreater(long_widget["options"]["styleInfo"]["height"], 2)
        self.assertEqual(long_widget["options"]["styleInfo"]["HeightType"], 1)
        # fresh objects: building a long one does not change the short one
        self.assertEqual(short["options"]["styleInfo"]["height"], 2)
        # between two widgets that differ only in text content, the only
        # styleInfo field that changes is height (name/name_i18n carry content)
        a = build_description_widget("k", self._doc("<p>短</p>"), span=24)
        b = build_description_widget("k", self._doc("<p>" + "长" * 500 + "</p>"), span=24)
        self.assertNotEqual(a["options"]["styleInfo"]["height"], b["options"]["styleInfo"]["height"])
        for key in a["options"]:
            if key in ("name", "name_i18n", "styleInfo"):
                continue
            self.assertEqual(a["options"][key], b["options"][key], key)
        for si_key in a["options"]["styleInfo"]:
            if si_key != "height":
                self.assertEqual(
                    a["options"]["styleInfo"][si_key],
                    b["options"]["styleInfo"][si_key],
                    si_key,
                )
        self.assertEqual(a["options"]["styleInfo"]["HeightType"], 1)
        self.assertEqual(b["options"]["styleInfo"]["HeightType"], 1)


# ---------------------------------------------------------------------------
# sanitizer / semantic helper tests
# ---------------------------------------------------------------------------
class SanitizerTests(unittest.TestCase):
    def test_dangerous_markup_is_removed_and_business_text_kept(self):
        dirty = (
            '<p onclick="steal()">Hello <script>alert(1)</script>'
            '<a href="javascript:alert(1)">click</a>'
            '<img src=x onerror=alert(1)>'
            '<span style="color:red;background:url(javascript:x);position:fixed">world</span></p>'
        )
        out = sanitize_rich_text(dirty)
        safe = out["html"]
        self.assertNotIn("<script", safe)
        self.assertNotIn("alert(1)", safe)
        self.assertNotIn("javascript:", safe)
        self.assertNotIn("onerror", safe)
        self.assertNotIn("onclick", safe)
        self.assertNotIn("url(", safe)
        self.assertNotIn("position", safe)
        self.assertIn("Hello", out["plainText"])
        self.assertIn("click", out["plainText"])
        self.assertIn("world", out["plainText"])
        self.assertIn("color:red", safe)
        self.assertIn("onclick", out["removedAttributes"])
        self.assertIn("script", out["droppedTags"])
        self.assertTrue(out["changed"])
        self.assertEqual(out["removedUrls"], 1)

    def test_safe_http_link_is_kept_with_hardened_attributes(self):
        out = sanitize_rich_text('<p><a href="https://example.test/doc" target="_self" onmouseover="x()">文档</a></p>')
        self.assertIn('href="https://example.test/doc"', out["html"])
        self.assertIn('target="_blank"', out["html"])
        self.assertIn('rel="noopener noreferrer"', out["html"])
        self.assertNotIn("onmouseover", out["html"])
        self.assertEqual(out["plainText"], "文档")

    def test_rich_formatting_of_real_headings_survives(self):
        source = ('<p style="text-align:center"><strong><span style="font-size:18px">'
                  '达标业绩详情</span></strong></p>\n')
        out = sanitize_rich_text(source)
        self.assertIn("text-align:center", out["html"])
        self.assertIn("font-size:18px", out["html"])
        self.assertIn("<strong>", out["html"])
        self.assertIn("<span", out["html"])
        self.assertEqual(out["plainText"], "达标业绩详情")
        self.assertFalse(out["changed"])

    def test_severity_style_helper_only_touches_colour_safely(self):
        self.assertEqual(
            apply_severity_style('<p style="text-align:center">Hello</p>', "#c5221f"),
            '<p style="text-align:center;color:#c5221f">Hello</p>',
        )
        # an explicit source colour wins
        self.assertEqual(
            apply_severity_style('<p style="color:#ff0000">Hi</p>', "#c5221f"),
            '<p style="color:#ff0000">Hi</p>',
        )
        # top-level inline text is wrapped in a coloured span
        self.assertEqual(
            apply_severity_style("plain", "#1a73e8"),
            '<span style="color:#1a73e8">plain</span>',
        )
        # no colour requested -> unchanged
        self.assertEqual(apply_severity_style("<p>x</p>", None), "<p>x</p>")
        # already unsafe input is re-sanitised on the way through
        cleaned = apply_severity_style('<p onclick="x()">a<script>b</script></p>', "#c5221f")
        self.assertNotIn("script", cleaned)
        self.assertNotIn("onclick", cleaned)
        self.assertIn("color:#c5221f", cleaned)

    def test_native_widget_builders_match_contract(self):
        g = build_group_title_widget("m_gt01", "标题", span=24)
        self.assertEqual(g["type"], 200)
        self.assertEqual(g["key"], "m_gt01")
        self.assertEqual(g["options"]["name"], "标题")
        self.assertEqual(g["options"]["name_i18n"], {"zh": "标题"})
        self.assertFalse(g["options"]["expandable"])
        self.assertTrue(g["options"]["expand"])
        self.assertTrue(g["options"]["followFormTheme"])
        d = build_description_widget("m_ds01", ["<head></head><body><p>x</p></body>"], span=8)
        self.assertEqual(d["type"], 202)
        self.assertEqual(d["options"]["code"], "m_ds01")
        self.assertEqual(d["options"]["id"], "m_ds01")
        self.assertEqual(d["options"]["span"], 8)
        self.assertEqual(d["options"]["styleInfo"]["HeightType"], 1)
        self.assertEqual(d["options"]["styleInfo"]["height"], 2)  # short one-liner -> native default
        payload = json.loads(d["options"]["name"])
        self.assertEqual(payload, ["<head></head><body><p>x</p></body>"])
        self.assertEqual(d["options"]["name_i18n"], {"zh": d["options"]["name"]})
        # builders return fresh objects (no shared mutable template state)
        g2 = build_group_title_widget("m_gt02", "标题2", span=24)
        self.assertEqual(g["options"]["name"], "标题")
        self.assertEqual(g2["options"]["name"], "标题2")


if __name__ == "__main__":
    unittest.main(verbosity=2)
