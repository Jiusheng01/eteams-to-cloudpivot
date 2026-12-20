#!/usr/bin/env python3
"""Build the R3-A2 layout closure evidence reports (local, static-only).

Run from anywhere:
    python migration-framework/closure/round3/agents/a2/build_layout_reports.py

The script:
* loads the frozen 5-form raw evidence, target baseline readback and Target IR;
* runs extract_source_layout + compile_target_layout for the 5 forms;
* runs tests.unit.test_layouts and records the exact result;
* writes LAYOUT_MAPPING_CONTRACT.json, FORM_LAYOUT_SOURCE_INVENTORY.json,
  FORM_LAYOUT_DIFF_BEFORE.json, LAYOUT_TESTS_REPORT.json, report.json and
  unittest_output.txt into this directory.

It makes no network / platform / CDP calls and never writes outside this
directory.  Deterministic except for ``generatedAt`` / duration fields.
"""
from __future__ import annotations

import copy
import datetime
import hashlib
import html
import io
import json
import os
import platform
import re
import sys
import time
import unittest
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
FRAMEWORK = HERE.parents[3]
WORKSPACE = FRAMEWORK.parent
if str(FRAMEWORK / "src") not in sys.path:
    sys.path.insert(0, str(FRAMEWORK / "src"))

from eteams_to_cloudpivot.layouts import (  # noqa: E402
    DESCRIPTION_HEIGHT_CAP,
    LAYOUT_IR_KIND,
    TARGET_CODE_MAX_LEN,
    TARGET_CODE_RE,
    compile_target_layout,
    description_height_details,
    extract_source_layout,
)

ORDER = [
    "1963478540709329220",
    "5213696446840809373",
    "8663713445274687204",
    "826679366552150016",
    "7413478141361531013",
]
RAW_DIR = WORKSPACE / "eteams-form-export" / "raw" / "forms" / "workflow"
TARGET_IR_PATH = FRAMEWORK / "closure" / "TARGET_APPLICATION_IR.json"
BASELINE_DIR = FRAMEWORK / "closure" / "runs" / "RUN-20261220-HR-R3-BASELINE"
BASELINE_PATH = BASELINE_DIR / "readback_snapshot.json"
NATIVE_ZIP = FRAMEWORK / "legacy" / "v2.2.5" / "eteams-to-cloudpivot" / "assets" / "cloudpivot_8.6.51" / "native_base_all_controls_8.6.51.zip"
CONTRACTS_PATH = FRAMEWORK / "config" / "control-contracts-8.6.51.json"
LAYOUTS_INDEX_PATH = FRAMEWORK / "knowledge-base" / "layouts" / "LAYOUTS_INDEX.json"
LEGACY_PACK_CHAIN = FRAMEWORK / "legacy" / "v2.2.5" / "eteams-to-cloudpivot" / "scripts" / "pack_chain.py"
DESCRIPTION_DESIGNER_JS = FRAMEWORK / "artifacts" / "permission-research" / "perm_page_js" / "46569.7cd82ccd.js"
DESCRIPTION_RUNTIME_JS = FRAMEWORK / "artifacts" / "permission-research" / "runtime_page_js" / "form-pc-base.ca0e2afa.js"
AFTER_HANDOVER_SNAPSHOT = FRAMEWORK / "closure" / "runs" / "RUN-20261220-HR-R3-AFTER-HANDOVER" / "readback_snapshot.json"
PRE_HEIGHT_SNAPSHOT = HERE / "PRE_HEIGHT_FIX_COMPILE_SNAPSHOT.json"

NOW = datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(WORKSPACE.resolve()).as_posix()
    except ValueError:
        return str(path)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(name: str, obj) -> None:
    (HERE / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# build context
# ---------------------------------------------------------------------------
def build_context():
    ir_doc = load_json(TARGET_IR_PATH)
    snapshot = load_json(BASELINE_PATH)
    ctx = {"ir_doc": ir_doc, "snapshot": snapshot, "forms": {}}
    for model in ir_doc["models"]:
        fid = str(model["sourceFormId"])
        mc = model["modelCode"]
        preview_path = RAW_DIR / fid / "preview.json"
        fields_path = RAW_DIR / fid / "fields.json"
        preview = load_json(preview_path)
        fields_doc = load_json(fields_path)
        layout = extract_source_layout(preview, fields_doc)
        field_map = {str(k): str(v["targetCode"]) for k, v in model["mapping"].items()}
        sub_map = {str(st["sourceSubTableId"]): str(st["code"]) for st in model.get("subtables", [])}
        controls = json.loads(snapshot["forms"][mc]["get"]["draftAttributesJson"])
        controls_before = copy.deepcopy(controls)
        result = compile_target_layout(
            layout,
            model_code=mc,
            field_code_by_source_id=field_map,
            target_field_controls=controls,
            subtable_code_by_source_table_id=sub_map,
        )
        assert controls == controls_before, "target_field_controls was mutated"
        ctx["forms"][fid] = {
            "formId": fid,
            "model": model,
            "modelCode": mc,
            "previewPath": preview_path,
            "fieldsPath": fields_path,
            "previewSha256": sha256_file(preview_path),
            "fieldsSha256": sha256_file(fields_path),
            "preview": preview,
            "fieldsDoc": fields_doc,
            "layout": layout,
            "result": result,
            "fieldMap": field_map,
            "subtableMap": sub_map,
            "controls": controls,
        }
    return ctx


# ---------------------------------------------------------------------------
# helpers for summaries
# ---------------------------------------------------------------------------
def inner_html(doc: str) -> str:
    prefix = "<head></head><body>"
    suffix = "</body>"
    if doc.startswith(prefix) and doc.endswith(suffix):
        return doc[len(prefix):-len(suffix)]
    return doc


def visible_text(result: dict, key: str) -> str:
    w = result["draftAttributes"][key]
    t = w.get("type")
    if t == 202:
        doc = json.loads(w["options"]["name"])[0]
        text = html.unescape(re.sub(r"<[^>]+>", " ", inner_html(doc)))
        return re.sub(r"\s+", " ", text).strip()
    return w.get("options", {}).get("name") or ""


def one_line(text: str, limit: int = 120) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def row_titles(result: dict, row) -> list[str]:
    return [one_line(visible_text(result, k), 90) for k in row]


def description_heights(ctx) -> list[dict]:
    """Diagnostics for every compiled 202 Description (height estimation)."""
    rows = []
    for fid in ORDER:
        me = ctx["forms"][fid]
        result = me["result"]
        nodes = {n["nodeId"]: n for n in me["layout"]["nodes"]}
        for nid, entry in result["nodeMapping"].items():
            if entry.get("targetKind") != "description":
                continue
            w = result["draftAttributes"][entry["targetKey"]]
            si = w["options"]["styleInfo"]
            det = description_height_details(w["options"]["name"], span=w["options"]["span"])
            rows.append(
                {
                    "formId": fid,
                    "modelCode": me["modelCode"],
                    "sourceNodeId": nid,
                    "sourceResourceId": entry.get("sourceResourceId"),
                    "targetKey": entry["targetKey"],
                    "span": w["options"]["span"],
                    "height": si["height"],
                    "heightType": si["HeightType"],
                    "blocks": det["blocks"],
                    "lines": det["lines"],
                    "requiredPx": det["requiredPx"],
                    "capacityPx": det["capacityPx"],
                    "capped": det["capped"],
                    "plainText": nodes[nid]["plainText"],
                }
            )
    return rows


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------
def iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from iter_tests(item)
        else:
            yield item


def run_tests() -> dict:
    os.chdir(FRAMEWORK)
    if str(FRAMEWORK) not in sys.path:
        sys.path.insert(0, str(FRAMEWORK))
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromName("tests.unit.test_layouts")
    names = [t.id() for t in iter_tests(suite)]
    stream = io.StringIO()
    started = time.time()
    res = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    duration = round(time.time() - started, 3)
    output = stream.getvalue()
    (HERE / "unittest_output.txt").write_text(output, encoding="utf-8")
    per_class = Counter(n.rsplit(".", 2)[-2] for n in names)
    return {
        "names": names,
        "perClass": dict(per_class),
        "testsRun": res.testsRun,
        "failures": [str(t) for t, _ in res.failures],
        "errors": [str(t) for t, _ in res.errors],
        "skipped": [str(t) for t, _ in res.skipped],
        "wasSuccessful": res.wasSuccessful(),
        "durationSeconds": duration,
        "output": output,
    }


# ---------------------------------------------------------------------------
# reports
# ---------------------------------------------------------------------------
def build_mapping_contract(ctx) -> dict:
    module_files = {}
    for name in ("__init__.py", "source.py", "target.py", "html_sanitize.py", "errors.py"):
        p = FRAMEWORK / "src" / "eteams_to_cloudpivot" / "layouts" / name
        module_files[f"migration-framework/src/eteams_to_cloudpivot/layouts/{name}"] = {
            "sha256": sha256_file(p), "bytes": p.stat().st_size,
        }
    test_path = FRAMEWORK / "tests" / "unit" / "test_layouts.py"
    source_forms = [
        {
            "formId": fid,
            "modelCode": ctx["forms"][fid]["modelCode"],
            "previewPath": rel(ctx["forms"][fid]["previewPath"]),
            "previewSha256": ctx["forms"][fid]["previewSha256"],
            "fieldsPath": rel(ctx["forms"][fid]["fieldsPath"]),
            "fieldsSha256": ctx["forms"][fid]["fieldsSha256"],
        }
        for fid in ORDER
    ]
    return {
        "schemaVersion": "1.0.0",
        "documentType": "cloudpivot-layout-mapping-contract",
        "round": "ROUND3-LAYOUT-FULL-CLOSURE",
        "taskId": "R3-A2",
        "agent": "a2-layout",
        "generatedAt": NOW,
        "status": "implemented_and_unit_tested_locally; NOT saved to any platform",
        "scope": "Deterministic, application-agnostic eteams form layout -> CloudPivot 8.6.51 draftAttributesJson / draftViewJson compiler (types 200/202/201 handling, 24-grid rows, source->target node mapping, coverage).",
        "module": {
            "package": "migration-framework/src/eteams_to_cloudpivot/layouts/",
            "publicApi": {
                "extract_source_layout": "extract_source_layout(preview_doc: Mapping, fields_doc: Mapping, *, known_field_components: Iterable[str] | None = None) -> dict",
                "compile_target_layout": "compile_target_layout(layout_ir: Mapping, *, model_code: str, field_code_by_source_id: Mapping, target_field_controls: Mapping | Iterable[Mapping] | None = None, subtable_code_by_source_table_id: Mapping | None = None) -> dict",
                "helpers": [
                    "allocate_row_spans(weights, *, grid=24) -> list[int]",
                    "estimate_description_height(html_payload, *, span=24) -> int",
                    "description_height_details(html_payload, *, span=24) -> dict",
                    "rich_text_blocks(html_text) -> list[str]",
                    "build_group_title_widget(key, text, *, span=24) -> dict",
                    "build_description_widget(key, html_payload, *, span=24) -> dict",
                    "sanitize_rich_text(source_html) -> dict",
                    "apply_severity_style(html_text, color) -> str",
                    "DESCRIPTION_HEIGHT_CAP = 12; DESCRIPTION_MIN_HEIGHT = 2; DESCRIPTION_HEIGHT_BASE_PX = 32; DESCRIPTION_HEIGHT_STEP_PX = 56; DESCRIPTION_LINE_HEIGHT_PX = 22",
                    "TARGET_CODE_RE = ^[A-Za-z][A-Za-z0-9_]{0,27}$",
                ],
                "errors": ["LayoutError(ValueError)", "LayoutExtractionError", "LayoutCompileError (exposes .errors/.warnings/.code)"],
            },
            "moduleFiles": module_files,
            "testFile": {"path": rel(test_path), "sha256": sha256_file(test_path), "bytes": test_path.stat().st_size},
            "io": "pure functions only; no filesystem/network/platform access inside the package; no application IDs, field names or field IDs embedded",
        },
        "evidence": {
            "sourceForms": source_forms,
            "targetBaseline": {
                "runId": "RUN-20261220-HR-R3-BASELINE",
                "snapshotPath": rel(BASELINE_PATH),
                "snapshotSha256": sha256_file(BASELINE_PATH),
                "capturedAt": ctx["snapshot"].get("capturedAt"),
            },
            "targetIR": {"path": rel(TARGET_IR_PATH), "sha256": sha256_file(TARGET_IR_PATH)},
            "nativeSamples": {
                "nativeBaseAllControlsZip": {"path": rel(NATIVE_ZIP), "sha256": sha256_file(NATIVE_ZIP)},
                "controlContracts": {"path": rel(CONTRACTS_PATH), "sha256": sha256_file(CONTRACTS_PATH)},
                "layoutsIndex": {"path": rel(LAYOUTS_INDEX_PATH), "sha256": sha256_file(LAYOUTS_INDEX_PATH)},
                "legacyPackChainReference": {"path": rel(LEGACY_PACK_CHAIN), "sha256": sha256_file(LEGACY_PACK_CHAIN)},
            },
            "descriptionHeightEvidence": {
                "designerJs": {
                    "path": rel(DESCRIPTION_DESIGNER_JS),
                    "sha256": sha256_file(DESCRIPTION_DESIGNER_JS),
                    "snippet": "heightStyle: if HeightType===1 && isDescription -> {height: 32 + 56*(styleInfo.height-1) + 'px', overflow: 'hidden'}; label.description-label has line-height 22px, height 100%, width 100%",
                },
                "runtimeJs": {
                    "path": rel(DESCRIPTION_RUNTIME_JS),
                    "sha256": sha256_file(DESCRIPTION_RUNTIME_JS),
                    "snippet": "runtime RichText heightStyle for HeightType===1 -> height: 56*styleInfo.height + 'px', overflow hidden; description adds padding 12px / line-height 1.5",
                    "note": "Runtime gives 112px at height 2 vs designer 88px; sizing for the stricter designer formula is conservative for runtime too (runtime not independently measured here).",
                },
                "livePostSaveReadback": {
                    "path": rel(AFTER_HANDOVER_SNAPSHOT),
                    "sha256": sha256_file(AFTER_HANDOVER_SNAPSHOT),
                    "observed": "After first live layout repair, handover draft/published attributes contain 7 type-202 controls, all with styleInfo {HeightType:1,height:2} (ds06 included). This is the pre-height-fix live state.",
                },
                "leadLiveDesignerMeasurement": {
                    "reportedAt": "2026-12-20T19:08+08:00",
                    "reportedBy": "lead (integration smoke / live post-save designer verification; NOT re-measured by a2, which made no live calls)",
                    "finding": "handover ds06 (公司与离职员工确认... 4 paragraphs), label.description clientHeight=88px, scrollHeight=144px, overflow:hidden -> item 3 clipped in designer at default height 2.",
                    "formula": "designer fixed height = 32 + 56*(styleInfo.height - 1); height 2 -> 88px, height 4 -> 200px",
                },
            },
            "nativeEvidenceNotes": [
                "native_base_all_controls_8.6.51.zip -> all_001.form.json bizSheets[0].draftAttributesJson: type 200 Group Title, type 201 Sheet, type 202 Description examples were read as the template source.",
                "type 200 native options: name (plain string), name_i18n {zh: name}, tips/align/styleType/colorCode/expandable/expand/iconAlign/iconType/lineStyle/style/span/styleInfo/followFormTheme.",
                "type 202 native options: name is a JSON *string* encoding a one-element list ['<head></head><body>...</body>']; name_i18n is {zh: <same JSON string>}; styleInfo HeightType/height/defaultOpen/solidType/borderWidth/lineColor/borderRadius; code=id=control key.",
                "type 201 native: columns array holds the subtable column controls; only options.span is merged by this module.",
                "Legacy pack_chain.py description() sets options.name to a Python list and name_i18n {zh: json.dumps(list)}; the native 8.6.51 ZIP shows options.name as the JSON string of the array. This module follows the native sample (per task requirement) and records the discrepancy as unverified-at-runtime.",
                "LAYOUTS_INDEX.json / address-pool evidence: 24-grid spans 12+12 for 2 columns, span 24 full-width, draftViewJson is a row array.",
            ],
        },
        "sourceTreeContract": {
            "root": "preview.formLayout.layoutDetail (JSON string or object); root ColumnPanel is a vertical stack; every root child produces exactly one target draftViewJson row.",
            "row": "ColumnPanel directly under root: declared size = column count; children must be ColumnPanel column slots; slot size = relative width weight (default 1).",
            "column": "ColumnPanel directly under a row: one column slot; columnIndex = order; slotWeight from size (numeric > 0 else 1).",
            "rowWidthRatios": "row nodes carry slotWeights plus columnWidthRatios (normalized weight/sum), satisfying the source column count/width-ratio contract; target spans are derived from these weights via the 24-grid allocator.",
            "panel": "ColumnPanel nested deeper than a column slot -> kind='panel'; captured in the IR, rejected by compile (nested_container_unsupported).",
            "subtable": "DataTable -> kind='subtable', sourceResourceId=subFormId; its children are kind='field' with layoutRole='subtable_column'; columnIds/columnCount/columns descriptors stored on the parent.",
            "paragraph": "Paragraph -> kind='paragraph', sourceResourceId=fieldId; title, style/alertClass, placement (top_level when parent is root, else inline), sanitized html, plainText, displayHtml, displayText, severity/semanticColor, isStandaloneHeading, isInlineLabel, sanitization report; raw content kept only as sha256/length, not as HTML.",
            "field": "Any other known field component -> kind='field', sourceResourceId=fieldId, title, componentKey, layoutRole (top_level | subtable_column); sourceAttributes keeps all raw attributes except layoutDetail (and paragraph content).",
            "unknown": "componentKey not in KNOWN_FIELD_COMPONENTS and not ColumnPanel/Paragraph/DataTable -> kind='unknown' with error unknown_component; children still traversed. Known structural-but-unsupported (TabControl/TbLayout/Fold/Monitor/DataSource/DividingLine/Workflow/SubTableControl) -> kind='unsupported' with error unsupported_component; children still traversed.",
            "ordering": "array order is authoritative for layout order; raw index/order are preserved only as sourceIndex/sourceOrder (not used for ordering).",
            "nodeIds": "n0000... assigned DFS pre-order; root is n0000; deterministic for equal input.",
            "nodeFields": ["nodeId", "kind", "componentKey", "sourceResourceId", "parent", "order", "depth", "path", "pathKey", "title", "childIds", "sourceIndex", "sourceOrder", "sourceSize", "sourceAttributes", "extra kind-specific fields"],
            "fingerprint": "sha256(canonical_json({formId, layoutId, counts, tree})); no timestamps in the IR.",
            "counts": {"nodes": "all nodes incl. root, rows, columns, leaves, subtable columns", "rows": "ColumnPanel rows", "columns": "ColumnPanel column slots", "topLevelFields": "field nodes with layoutRole=top_level", "subtableColumns": "field nodes with layoutRole=subtable_column", "dataFields": "topLevelFields + subtableColumns", "subtables": "DataTable nodes", "paragraphs": "all Paragraph nodes", "rootBlocks": "root child count"},
            "fieldsDocCrossCheck": "fields.json is a cross-check inventory only. Records present in fields.json but absent from the active preview layout (onboard: 5 legacy/unplaced records) are recorded as warning fields_doc_unplaced + inventory.fieldsDoc.unplaced; they are never laid out or mapped. Layout ids absent from fields.json -> warning layout_item_absent_from_fields_doc. Form id mismatch or duplicate fields_doc id -> errors.",
        },
        "paragraphRules": {
            "visibleTextDerivation": "Visible text = sanitized content plain text. Paragraph title is editor metadata; it is NOT rendered when content has text; title is only a fallback for content-less Paragraphs (transfer '审批意见' content is used once, deduped). Onboard title '描述文字' never appears in target 200/202 visible text (regression test test_generic_editor_title_is_not_rendered_when_content_exists).",
            "rules": [
                {"id": "P1", "condition": "placement == top_level AND alertClass == alert-success AND displayText non-empty", "target": "type 200 Group Title", "targetKind": "group_title", "span": 24, "options": "name = collapsed content plain text; name_i18n = {zh: name}; expandable=false; expand=true; followFormTheme=true; native lineStyle/styleInfo defaults; single-key row", "neverBoundToBusinessField": True},
                {"id": "P2", "condition": "any other Paragraph (top-level alert-danger/warning/info, or any inline Paragraph incl. alert-e-default labels and inline alert-success)", "target": "type 202 Description", "targetKind": "description", "span": "column span for inline (8/12) or 24 for top-level", "payload": "options.name = json.dumps(['<head></head><body>{rendered_html}</body>'], ensure_ascii=False, separators=(',',':')); options.name_i18n = {zh: options.name}; options.code = options.id = control key; styleInfo.HeightType stays 1 and styleInfo.height is computed from sanitized visible content/span (see descriptionHeightContract)", "neverBoundToBusinessField": True},
            ],
            "semanticSeverity": {
                "alert-danger": {"severity": "danger", "color": "#c5221f"},
                "alert-warning": {"severity": "warning", "color": "#b06000"},
                "alert-info": {"severity": "info", "color": "#1a73e8"},
                "alert-success": {"severity": "success", "color": "#188038", "note": "only for inline/non-heading 202; top-level alert-success becomes 200"},
                "alert-e-default": {"severity": "default", "color": None},
                "unknown_or_missing": {"severity": "default", "color": None, "note": "warning unknown_paragraph_style / paragraph_style_missing"},
                "application": "inline colour is merged into top-level block styles only when the source block does not already declare its own color; top-level text/inline runs are wrapped in a coloured span; existing source formatting (text-align, font-size, strong/em...) is preserved through the sanitizer allow-list. Bold is kept only where source markup already had strong/b.",
            },
            "sanitizer": {
                "allowedTags": ["p", "br", "strong", "b", "em", "i", "u", "s", "span", "div", "ul", "ol", "li", "h1-h6", "blockquote", "pre", "code", "sub", "sup", "hr", "table", "thead", "tbody", "tfoot", "tr", "th", "td", "a"],
                "droppedWithContent": ["script", "style", "noscript", "template", "iframe", "object", "embed", "applet", "svg", "math", "form", "input", "button", "select", "textarea", "option", "optgroup", "head", "title", "link", "meta", "base", "canvas", "audio", "video", "source", "track", "frame", "frameset", "noframes", "marquee", "bgsound", "keygen"],
                "otherUnknownTags": "unwrapped (text kept)",
                "allowedStyleProperties": "text-align, font-size, font-weight, font-style, text-decoration, color, background-color, line-height, letter-spacing, text-indent, vertical-align, width, max-width, border-collapse, border*, margin*, padding* — each regex-validated; url()/expression/javascript/vbscript/@import/behavior/-moz-binding/backslash/comments rejected",
                "links": "only http://, https://, mailto: kept; href gains target=_blank rel='noopener noreferrer'; unsafe href dropped and text kept; all on*/class/id/style-dangerous attributes removed",
                "text": "business text kept and HTML-escaped on serialization; plainText collapses whitespace, preserves block line breaks",
            },
        },
        "descriptionHeightContract": {
            "status": "patched after lead's live post-save designer verification found 202 clipping; 40/40 unit tests pass; live re-verification pending lead",
            "problem": "Native 8.6.51 designer renders a 202 Description label at a fixed pixel height driven by styleInfo.height with overflow:hidden. The default height 2 = 88px clips multi-paragraph / long descriptions. Lead measured handover ds06 (4 paragraphs): clientHeight=88px, scrollHeight=144px, overflow:hidden -> item 3 clipped.",
            "nativeFormula": "designer chunk 46569.7cd82ccd.js heightStyle: when styleInfo.HeightType===1 && isDescription -> height = 32 + 56*(styleInfo.height-1) px, overflow:hidden; .description-label line-height: 22px, height:100%, width:100%. At height 2 -> 88px; height 3 -> 144px; height 4 -> 200px.",
            "runtimeDifference": "runtime form-pc-base.ca0e2afa.js uses height=56*styleInfo.height px (height 2 -> 112px) with padding 12px and line-height 1.5; the designer formula is stricter at height>=2, so designer-driven sizing is conservative for runtime as well. Runtime was not measured in this task.",
            "inputs": "sanitized visible content of the 202 options.name documents (rich_text_blocks on body inner HTML) and the target span; title is already excluded from visible text when content exists",
            "constants": {
                "DESCRIPTION_HEIGHT_BASE_PX": 32,
                "DESCRIPTION_HEIGHT_STEP_PX": 56,
                "DESCRIPTION_LINE_HEIGHT_PX": 22,
                "DESCRIPTION_BLOCK_GAP_PX": 14,
                "DESCRIPTION_SAFETY_MARGIN_PX": 8,
                "DESCRIPTION_HALF_UNITS_PER_SPAN": 6,
                "DESCRIPTION_MIN_HEIGHT": 2,
                "DESCRIPTION_HEIGHT_CAP": DESCRIPTION_HEIGHT_CAP,
            },
            "algorithm": [
                "documents = payload list (or decoded options.name JSON string array); take body inner HTML",
                "blocks = rich_text_blocks(inner): one entry per top-level block element / consecutive inline run; <br> and nested blocks split lines inside a block",
                "units_per_line = span * 6 half-width display units (CJK/fullwidth=2, ASCII/narrow=1; span 24 -> 144 units ~ 72 fullwidth glyphs)",
                "lines = sum over blocks and newline segments of max(1, ceil(display_units(segment) / units_per_line))",
                "requiredPx = lines * 22 + max(0, blocks-1) * 14 + 8 safety margin",
                "if requiredPx <= 88 (height 2 capacity) -> height 2; else height = 1 + ceil((requiredPx - 32) / 56)",
                "clamp height to [2, DESCRIPTION_HEIGHT_CAP=12]; capacityPx = 32 + 56*(height-1); capped flag when the raw estimate exceeds 12",
            ],
            "examples": [
                {"case": "short one-liner (any span 24/12/8)", "blocks": 1, "lines": 1, "requiredPx": 30, "height": 2, "capacityPx": 88},
                {"case": "two short paragraphs", "blocks": 2, "lines": 2, "requiredPx": 66, "height": 2, "capacityPx": 88},
                {"case": "three short paragraphs", "blocks": 3, "lines": 3, "requiredPx": 102, "height": 3, "capacityPx": 144},
                {"case": "handover ds06 (4 blocks / 5 estimated lines at span 24)", "blocks": 4, "lines": 5, "requiredPx": 160, "height": 4, "capacityPx": 200, "leadObservedScrollHeightPx": 144},
                {"case": "200 fullwidth chars at span 24", "blocks": 1, "lines": 3, "requiredPx": 74, "height": 2, "capacityPx": 88},
                {"case": "200 fullwidth chars at span 8", "blocks": 1, "lines": 9, "requiredPx": 206, "height": 5, "capacityPx": 256},
                {"case": "5000 fullwidth chars at span 24", "blocks": 1, "lines": 70, "requiredPx": 1548, "height": 12, "capacityPx": 648, "capped": True},
            ],
            "actualFormResult": {
                "descriptions": description_heights(ctx),
                "summary": {
                    "total202": len(description_heights(ctx)),
                    "heightHistogram": {str(h): sum(1 for r in description_heights(ctx) if r["height"] == h) for h in sorted({r["height"] for r in description_heights(ctx)})},
                    "aboveDefault": [{"modelCode": r["modelCode"], "targetKey": r["targetKey"], "height": r["height"], "blocks": r["blocks"], "lines": r["lines"], "requiredPx": r["requiredPx"], "capacityPx": r["capacityPx"]} for r in description_heights(ctx) if r["height"] > 2],
                    "cappedAny": any(r["capped"] for r in description_heights(ctx)),
                },
            },
            "unchanged": "styleInfo.HeightType stays 1; other styleInfo keys, options.name/name_i18n/span/code/id, widget key/type, draftViewJson, nodeMapping, ordering, data widgets and all 200/201 logic are unchanged. HEIGHT_FIX_DELTA.json proves only /options/styleInfo/height changed (ds06: 2 -> 4).",
            "capRationale": "DESCRIPTION_HEIGHT_CAP=12 maps to 648px in the designer (~27 lines at 22px, ~1900 fullwidth chars at span 24). Extremely long content beyond the cap is clamped and flagged capped=true by description_height_details; none of the 5 real forms is capped.",
        },
        "spanAllocation": {
            "grid": 24,
            "rules": [
                "one column -> [24]",
                "N equal weights and 24 % N == 0 -> [24/N] * N (2->12, 3->8, 4->6, 6->4, 8->3, 12->2, 24->1)",
                "otherwise constrained largest-remainder: every column starts at 1; remaining (24-N) units allocated proportional to weights by floor + largest fractional remainder (ties by source order)",
            ],
            "invariants": ["len(spans) == column count", "each span is an int in [1,24]", "sum(spans) == 24 for every row", "N > 24 or non-positive / non-finite weight -> error (no invalid row emitted)"],
            "examples": [[[1, 1, 1], [8, 8, 8]], [[1, 1], [12, 12]], [[1, 1, 1, 1], [6, 6, 6, 6]], [[1, 1, 1, 1, 1], [5, 5, 5, 5, 4]], [[2, 1, 1], [12, 6, 6]], [[1, 1000], [1, 23]], [[1] * 7, [4, 4, 4, 3, 3, 3, 3]]],
            "sourceWeights": "row.size = declared column count; column slot size = weight (numeric > 0 else 1). declared count must equal actual slot count, else source error column_count_mismatch -> compile refuses.",
            "rowRepresentation": "draftViewJson = list[list[key]]; one key per source column in source order; target widget options.span carries the allocated span; sum per row == 24.",
        },
        "bindings": {
            "dataField": "source fieldId (str) -> target code via field_code_by_source_id only; titles are never identity (duplicate titles 描述x4/交接人x6/扣款金额x3/办理人x2 in handover bind to distinct target codes). Missing binding -> missing_field_binding. Existing target widget must exist, have options, a non-layout type; only options.span is written (key added only if absent).",
            "subtable": "source subFormId -> subtable_code_by_source_table_id (fallback field_code_by_source_id[subtable_id]); target widget must be type 201; emitted as one full-row control with span 24 at its source position; existing columns array is deep-copied untouched; a subtable inside a multi-column row is refused (subtable_inside_row_unsupported).",
            "subtableColumn": "column source fieldId -> field_code_by_source_id -> target column key; must exist in the parent 201 widget's columns[].key; mapped in nodeMapping with targetKind=subtable_column, targetRowIndex=null, targetSpan=null, parentTargetKey; never a top-level draftViewJson key; missing -> missing_subtable_column_binding / missing_target_subtable_column.",
            "paragraph": "never bound to a business field; generated keys only.",
        },
        "keyGeneration": {
            "regex": TARGET_CODE_RE.pattern,
            "maxLength": TARGET_CODE_MAX_LEN,
            "scheme": "prefix = sanitized model_code (truncated to fit 28 - len(suffix)); Group Title = <prefix>_gtNN; Description = <prefix>_dsNN; NN is a per-kind 1-based sequence in source order",
            "collisionPolicy": "allocator's used-set starts with existing target control codes + all mapped field/subtable codes; on collision the sequence advances until a free valid key is found (e.g. existing m_gt01 -> m_gt02)",
            "determinism": "pure function of model_code, source order and used target codes; no random ids, no timestamps",
        },
        "mergeContract": {
            "dataWidgets": "deep-copied from target_field_controls; ONLY options.span is overwritten with the allocated int; key is kept (added only if absent) and must equal the control code if present; type/options/columns and every other field are unchanged (test compares full widget deep equality against a copy with only span set).",
            "ordering": "draftAttributesJson keys are emitted in draftViewJson first-occurrence order; draftViewJson rows are in source root-child order (respecting the generic columns inline group).",
            "outputScope": "the module returns draftAttributesJson + draftViewJson only; callers keep draftActionsJson / draftHtmlJson (and all other bizsheet fields) from the existing target record unchanged.",
            "inputPurity": "layout_ir, mapping dicts and target_field_controls are never mutated; output uses fresh deep copies.",
            "unreferencedTargets": "supplied target widgets not referenced by the source layout are not emitted and produce warning unreferenced_target_controls (never silently dropped or silently added); unreferenced target subtable columns produce warning unreferenced_subtable_columns and stay untouched in the 201 widget.",
        },
        "subtableContract": {
            "type": 201,
            "placement": "one full-row control (span 24) at its source root position; no layout rows for its columns",
            "columns": "existing target widget.columns preserved untouched; column order/widths are not modified by this module",
            "mapping": "column nodes map source fieldId -> target column code; nodeMapping entry includes parentTargetKey and parentSourceNodeId; targetColumnIndex = source column order",
        },
        "validation": {
            "sourceErrorCodes": ["root_not_column_panel", "missing_layout_children", "malformed_children", "malformed_child_node", "max_depth_exceeded", "missing_component_key", "unknown_component", "unsupported_component", "missing_field_id", "duplicate_field_id", "missing_paragraph_id", "duplicate_paragraph_id", "missing_subtable_id", "duplicate_subtable_id", "subtable_column_parent_mismatch", "unsupported_subtable_child", "leaf_has_children", "column_count_mismatch", "column_count_exceeds_grid", "row_child_not_column", "empty_row", "form_id_mismatch", "invalid_fields_doc_entry", "fields_doc_entry_missing_field_id", "duplicate_fields_doc_id", "invalid_fields_doc_layout_detail"],
            "sourceWarningCodes": ["unknown_paragraph_style", "paragraph_style_missing", "row_size_missing_or_invalid", "custom_code_not_migrated", "subtable_has_no_columns", "fields_doc_unplaced", "layout_item_absent_from_fields_doc", "layout_id_mismatch", "fields_doc_kind_mismatch"],
            "compileErrorCodes": ["invalid_layout_ir", "invalid_argument", "invalid_model_code", "source_validation_failed", "unknown_component", "unsupported_node_kind", "nested_container_unsupported", "multi_control_column_unsupported", "empty_column_unsupported", "subtable_inside_row_unsupported", "row_child_not_column", "empty_row", "column_count_mismatch", "column_count_exceeds_grid", "invalid_row_weights", "invalid_target_code", "missing_field_binding", "missing_subtable_binding", "missing_subtable_column_binding", "missing_target_control", "missing_target_subtable_column", "target_control_missing_options", "target_control_type_mismatch", "target_control_key_mismatch", "target_subtable_missing_columns", "duplicate_target_binding", "duplicate_subtable_column_binding", "duplicate_view_key", "unplaced_widget_key"],
            "compileWarningCodes": ["empty_paragraph", "unreferenced_target_controls", "unreferenced_subtable_columns"],
            "failClosed": "extract keeps every node (unknown/unsupported included) and records errors; compile refuses any IR with source errors and raises LayoutCompileError with structured .errors; nothing is silently dropped. Only warnings are non-blocking.",
            "inputDocuments": "preview_doc must have formLayout.layoutDetail (JSON string or object) and fields_doc must have fieldLayoutList; otherwise LayoutExtractionError.",
        },
        "coverageContract": {
            "source_counts": ["nodes", "rows", "columns", "topLevelFields", "subtableColumns", "dataFields", "subtables", "paragraphs"],
            "mapped": "same keys plus groupTitles, descriptions, inlineDescriptions",
            "unmapped": "node-id lists per category (must all be empty for ok=true)",
            "target": ["draftAttributes", "existingDataControlsUsed", "generatedGroupTitles", "generatedDescriptions", "generatedNonDataControls", "viewRows", "viewKeys", "uniqueViewKeys", "allViewKeysInAttributes", "allAttributesReferenced", "spanSums", "minSpanSum", "maxSpanSum", "allSpansWithinGrid", "allRowSumsWithinGrid", "multiColumnRows", "singleColumnRows", "unreferencedExistingControls", "expectedViewRowsFromSource"],
            "ok": "all mapped counts equal source counts and every unmapped list is empty",
        },
        "limitations": [
            "Source support is limited to the ColumnPanel vertical stack / row->ColumnPanel slots / leaf structure evidenced here; nested ColumnPanels, multiple controls stacked in one slot, empty slots, and subtables inside multi-column rows are explicitly rejected (LayoutCompileError) rather than flattened.",
            "Standalone-heading classification is structural: top_level placement + alert-success + non-empty visible text. A non-heading top-level alert-success Paragraph would also become a 200 Group Title; this threshold is a rule, not a semantic reading of the text.",
            "Inline slots that contain a field and a Paragraph together are representable only because the Paragraph gets its own target key/span in the same row; columns with more than one control are refused.",
            "DSL/JS behavior, conditional visibility and interactive editing semantics are out of scope; only layout structure/static draft attributes are produced.",
            "200/202 templates are derived from the 8.6.51 native ZIP sample and control-contracts defaults; live rendering/behaviour of the generated 200/202 controls is NOT runtime-verified. No save/export/import/publish/runtime verification is claimed by this task.",
            "The legacy pack_chain.py description encoder (options.name as list) differs from the native ZIP sample (options.name as JSON string); this module follows the native sample. Runtime acceptance of the native string-array form remains unverified live.",
            "202 styleInfo.height is a conservative static estimate (22px line, 14px block gap, 8px safety margin, 6 half-width units per span grid unit, cap 12) derived from the designer's fixed-height formula; actual browser layout can differ with fonts/zoom. Lead's live designer measurement (ds06 88px vs 144px) motivated the patch; post-repair live designer confirmation is pending lead. The runtime renderer uses a different (56*height) formula, so the designer-based sizing is conservative there.",
            "fields.json may contain legacy/orphan records not in the active preview (onboard: 5). They are inventoried as unplaced; only active-preview items are laid out/mapped.",
            "target_field_controls must be supplied by the caller (e.g. parsed from the target baseline draftAttributesJson); when omitted, any data field/subtable fails closed with missing_target_control. The module does not create/update data properties or 201 column definitions.",
        ],
        "notClaimed": ["live save / platform write", "L3 save_verified", "L4 export_verified", "L5 import_verified", "L6 publish", "L7 runtime_verified", "L8 business equivalence"],
    }


def build_inventory(ctx) -> dict:
    forms = []
    totals = Counter()
    style_totals = Counter()
    for fid in ORDER:
        f = ctx["forms"][fid]
        L = f["layout"]
        c = L["counts"]
        for k in ("nodes", "rootBlocks", "rows", "columns", "topLevelFields", "subtableColumns",
                  "dataFields", "subtables", "paragraphs", "paragraphInline"):
            totals[k] += c.get(k, 0)
        style_totals.update(c.get("paragraphStyles", {}))
        forms.append(
            {
                "formId": fid,
                "modelCode": f["modelCode"],
                "formName": L["formName"],
                "layoutId": L["layoutId"],
                "layoutType": L["layoutType"],
                "previewPath": rel(f["previewPath"]),
                "fieldsPath": rel(f["fieldsPath"]),
                "previewSha256": f["previewSha256"],
                "fieldsSha256": f["fieldsSha256"],
                "counts": c,
                "inventory": L["inventory"],
                "validation": {
                    "status": L["validation"]["status"],
                    "ok": L["validation"]["ok"],
                    "errorCount": L["validation"]["errorCount"],
                    "warningCount": L["validation"]["warningCount"],
                    "warnings": L["validation"]["warnings"],
                },
                "fingerprintSha256": L["fingerprintSha256"],
                "tree": L["root"],
            }
        )
    summary = {k: totals[k] for k in ("nodes", "rootBlocks", "rows", "columns", "topLevelFields",
                                      "subtableColumns", "dataFields", "subtables", "paragraphs", "paragraphInline")}
    summary["paragraphStyles"] = dict(style_totals)
    summary["forms"] = len(forms)
    summary["fieldsDocUnplacedRecords"] = sum(len(f["inventory"]["fieldsDoc"]["unplaced"]) for f in forms)
    return {
        "schemaVersion": "1.0.0",
        "documentType": "form-layout-source-inventory",
        "round": "ROUND3-LAYOUT-FULL-CLOSURE",
        "taskId": "R3-A2",
        "agent": "a2-layout",
        "generatedAt": NOW,
        "source": "Frozen raw eteams evidence only; no live reads. Layout tree normalized by extract_source_layout (kind=eteams-form-layout-ir). Node ids n0000.. are stable per form; arrays are in source order.",
        "summary": summary,
        "forms": forms,
    }


def _span_hist(values):
    c = Counter("missing" if v is None else str(v) for v in values)
    return {k: c[k] for k in sorted(c, key=lambda x: (x == "missing", int(x) if x.isdigit() else 0))}


def _hashable_row(row):
    return tuple(str(k) for k in row)


def build_diff_before(ctx) -> dict:
    summary = Counter()
    desc_height_total: Counter = Counter()
    forms = []
    for fid in ORDER:
        f = ctx["forms"][fid]
        mc = f["modelCode"]
        L, R = f["layout"], f["result"]
        g = ctx["snapshot"]["forms"][mc]["get"]
        base_attrs = json.loads(g["draftAttributesJson"])
        base_view = json.loads(g["draftViewJson"])
        base_pub_attrs = json.loads(g.get("publishedAttributesJson") or "{}")
        base_pub_view = json.loads(g.get("publishedViewJson") or "[]")
        b_types = Counter(str(w.get("type")) for w in base_attrs.values())
        b_spans = {k: (w.get("options") or {}).get("span") for k, w in base_attrs.items()}
        b_hist = _span_hist(b_spans.values())
        b_paragraph_controls = [k for k, w in base_attrs.items() if w.get("type") in (200, 202)]
        b_group_titles = [k for k, w in base_attrs.items() if w.get("type") == 200]
        b_descriptions = [k for k, w in base_attrs.items() if w.get("type") == 202]
        b_multi = [i for i, row in enumerate(base_view) if len(row) > 1]
        b_row_lengths = Counter(len(row) for row in base_view)

        r_attrs = R["draftAttributes"]
        r_view = R["draftView"]
        r_types = Counter(str(w.get("type")) for w in r_attrs.values())
        r_hist = _span_hist(w.get("options", {}).get("span") for w in r_attrs.values())
        r_multi = [i for i, row in enumerate(r_view) if len(row) > 1]
        r_row_lengths = Counter(len(row) for row in r_view)
        desc_widgets = {k: w for k, w in r_attrs.items() if w.get("type") == 202}
        desc_height_hist = Counter(str(w["options"]["styleInfo"]["height"]) for w in desc_widgets.values())
        desc_heights = {k: int(w["options"]["styleInfo"]["height"]) for k, w in desc_widgets.items()}
        desc_above_default = []
        for k in desc_widgets:
            if desc_heights[k] > 2:
                det = description_height_details(desc_widgets[k]["options"]["name"], span=desc_widgets[k]["options"]["span"])
                desc_above_default.append(
                    {"key": k, "height": desc_heights[k], "blocks": det["blocks"], "lines": det["lines"],
                     "requiredPx": det["requiredPx"], "capacityPx": det["capacityPx"]}
                )
        desc_height_max = max(desc_heights.values(), default=2)

        generated_keys = [k for k in r_attrs if k not in base_attrs]
        generated_details = [
            {
                "key": k,
                "type": r_attrs[k].get("type"),
                "span": r_attrs[k].get("options", {}).get("span"),
                "rowIndex": R["nodeMapping"][_entry_node_id(R, k)]["targetRowIndex"],
                "visibleText": one_line(visible_text(R, k), 160),
                "targetKind": R["nodeMapping"][_entry_node_id(R, k)]["targetKind"],
                "descriptionHeight": (
                    r_attrs[k]["options"]["styleInfo"].get("height")
                    if r_attrs[k].get("type") == 202 else None
                ),
            }
            for k in generated_keys
        ]
        span_updates = [
            {"key": k, "beforeSpan": b_spans.get(k), "afterSpan": r_attrs[k]["options"]["span"]}
            for k in base_attrs
            if b_spans.get(k) != r_attrs[k]["options"]["span"]
        ]

        row_plan = []
        for i in range(max(len(base_view), len(r_view))):
            before = base_view[i] if i < len(base_view) else []
            after = r_view[i] if i < len(r_view) else []
            spans = [r_attrs[k]["options"]["span"] for k in after]
            row_plan.append(
                {
                    "rowIndex": i,
                    "beforeKeys": list(before),
                    "afterKeys": list(after),
                    "afterSpans": spans,
                    "afterTitles": row_titles(R, after),
                    "changed": [str(x) for x in before] != [str(x) for x in after],
                }
            )
        multi_before_after = [
            {
                "rowIndex": i,
                "before": base_view[i],
                "after": r_view[i],
                "spans": [r_attrs[k]["options"]["span"] for k in r_view[i]],
                "titles": row_titles(R, r_view[i]),
            }
            for i in r_multi
        ]
        baseline_missing_span = sum(1 for k in base_attrs if b_spans.get(k) is None)
        form_diff = {
            "formId": fid,
            "modelCode": mc,
            "baseline": {
                "source": f"readback_snapshot.forms.{mc}.get.draftAttributesJson / draftViewJson",
                "attributeCount": len(base_attrs),
                "viewRows": len(base_view),
                "rowLengths": {str(k): b_row_lengths[k] for k in sorted(b_row_lengths)},
                "multiColumnRows": len(b_multi),
                "maxKeysPerRow": max((len(r) for r in base_view), default=0),
                "typeHistogram": {k: b_types[k] for k in sorted(b_types, key=int)},
                "groupTitleControls": len(b_group_titles),
                "descriptionControls": len(b_descriptions),
                "paragraphControls": len(b_paragraph_controls),
                "spanHistogram": b_hist,
                "widgetsWithMissingSpan": baseline_missing_span,
                "explicitSpanWidgets": [{"key": k, "type": base_attrs[k].get("type"), "span": b_spans[k]} for k in base_attrs if b_spans.get(k) is not None],
                "draftEqualsPublished": base_attrs == base_pub_attrs and base_view == base_pub_view,
            },
            "expectedFromCompile": {
                "attributeCount": len(r_attrs),
                "viewRows": len(r_view),
                "rowLengths": {str(k): r_row_lengths[k] for k in sorted(r_row_lengths)},
                "multiColumnRows": len(r_multi),
                "maxKeysPerRow": max((len(r) for r in r_view), default=0),
                "typeHistogram": {k: r_types[k] for k in sorted(r_types, key=int)},
                "groupTitleControls": R["coverage"]["mapped"]["groupTitles"],
                "descriptionControls": R["coverage"]["mapped"]["descriptions"],
                "paragraphControls": R["coverage"]["mapped"]["paragraphs"],
                "spanHistogram": r_hist,
                "descriptionHeightHistogram": {k: desc_height_hist[k] for k in sorted(desc_height_hist, key=int)},
                "descriptionHeightsByKey": desc_heights,
                "descriptionsAboveDefaultHeight": desc_above_default,
                "maxDescriptionHeight": desc_height_max,
                "generatedNonDataControls": len(generated_keys),
                "rowSpanSums": R["coverage"]["target"]["spanSums"],
                "viewRowMeta": R["viewRowMeta"],
            },
            "diff": {
                "dataWidgetsPreserved": sum(1 for k in base_attrs if k in r_attrs),
                "dataWidgetsLost": [k for k in base_attrs if k not in r_attrs],
                "generatedControlsAdded": len(generated_keys),
                "generatedControls": generated_details,
                "paragraphControlsToAdd": len(generated_keys),
                "groupTitlesToAdd": R["coverage"]["mapped"]["groupTitles"],
                "descriptionsToAdd": R["coverage"]["mapped"]["descriptions"],
                "paragraphGap": len(generated_keys),
                "descriptionsWithHeightAboveDefault": len(desc_above_default),
                "descriptionsAboveDefaultHeight": desc_above_default,
                "maxDescriptionHeight": desc_height_max,
                "rowCountBefore": len(base_view),
                "rowCountAfter": len(r_view),
                "multiColumnRowsBefore": len(b_multi),
                "multiColumnRowsAfter": len(r_multi),
                "rowGroupingToIntroduce": len(r_multi),
                "rowsWithSpanBelow24Before": sum(
                    1 for l in base_view
                    if any(
                        isinstance((base_attrs[k].get("options") or {}).get("span"), int)
                        and (base_attrs[k]["options"]["span"] < 24)
                        for k in l
                    )
                ),
                "widgetsNeedingSpanUpdate": len(span_updates),
                "spanUpdates": span_updates,
                "allBaselineDataWidgetsPreserved": all(k in r_attrs for k in base_attrs),
                "allBaselineRowsSingleKey": all(len(row) == 1 for row in base_view),
                "baselineHasParagraphOrGroupControls": bool(b_paragraph_controls),
                "baselineHasMultiColumnRows": bool(b_multi),
                "baselineExplicitSpanBelow24": any(isinstance(v, int) and v < 24 for v in b_spans.values()),
            },
            "rowPlan": row_plan,
            "multiColumnRows": multi_before_after,
            "conclusion": (
                "CURRENT TARGET BASELINE: every draftViewJson row has one key; no 200 Group Title and no 202 Description control exists; "
                "only " + str(len([k for k in base_attrs if b_spans.get(k) == 24])) + " widget(s) carry span 24 (subtable 201), "
                + str(baseline_missing_span) + " widgets have no span; paragraph source nodes=" + str(L["counts"]["paragraphs"])
                + " have no target control. CANDIDATE (not saved): " + str(len(r_view)) + " rows, " + str(len(r_multi))
                + " multi-column rows, " + str(len(generated_keys)) + " generated 200/202 controls; all " + str(len(base_attrs))
                + " baseline data widgets preserved with only options.span merged. 202 height: ds06 (4-block description) gets styleInfo.height=4 (200px) instead of default 2 (88px); the other "
                + str(len(desc_heights) - len(desc_above_default)) + " Description control(s) stay at 2."
            ),
        }
        forms.append(form_diff)
        summary["baselineAttributes"] += len(base_attrs)
        summary["expectedAttributes"] += len(r_attrs)
        summary["baselineRows"] += len(base_view)
        summary["expectedRows"] += len(r_view)
        summary["baselineMultiColumnRows"] += len(b_multi)
        summary["expectedMultiColumnRows"] += len(r_multi)
        summary["baselineGroupTitles"] += len(b_group_titles)
        summary["baselineDescriptions"] += len(b_descriptions)
        summary["baselineParagraphControls"] += len(b_paragraph_controls)
        summary["expectedGroupTitles"] += R["coverage"]["mapped"]["groupTitles"]
        summary["expectedDescriptions"] += R["coverage"]["mapped"]["descriptions"]
        summary["baselineWidgetsMissingSpan"] += baseline_missing_span
        summary["widgetsNeedingSpanUpdate"] += len(span_updates)
        summary["generatedControlsAdded"] += len(generated_keys)
        summary["dataWidgetsPreserved"] += sum(1 for k in base_attrs if k in r_attrs)
        summary["dataWidgetsLost"] += sum(1 for k in base_attrs if k not in r_attrs)
        summary["baselineExplicitSpanWidgets"] += sum(1 for k in base_attrs if b_spans.get(k) is not None)
        summary["descriptionsWithHeightAboveDefault"] += len(desc_above_default)
        summary["maxDescriptionHeight"] = max(summary.get("maxDescriptionHeight", 2), desc_height_max)
        desc_height_total.update(desc_height_hist)

    return {
        "schemaVersion": "1.0.0",
        "documentType": "form-layout-diff-before",
        "round": "ROUND3-LAYOUT-FULL-CLOSURE",
        "taskId": "R3-A2",
        "agent": "a2-layout",
        "generatedAt": NOW,
        "direction": "CURRENT TARGET BASELINE (frozen readback) vs CANDIDATE compiled draft layout from this module (local compile only, NOT saved).",
        "baseline": {
            "runId": "RUN-20261220-HR-R3-BASELINE",
            "snapshotPath": rel(BASELINE_PATH),
            "snapshotSha256": sha256_file(BASELINE_PATH),
            "capturedAt": ctx["snapshot"].get("capturedAt"),
            "appCode": ctx["snapshot"].get("appCode"),
            "note": "Frozen readback only. No live read / no CDP / no network / no platform write was performed for this diff.",
        },
        "targetIR": {"path": rel(TARGET_IR_PATH), "sha256": sha256_file(TARGET_IR_PATH)},
        "summary": {
            "forms": len(forms),
            "baselineDraftAttributes": summary["baselineAttributes"],
            "expectedDraftAttributes": summary["expectedAttributes"],
            "baselineDraftViewRows": summary["baselineRows"],
            "expectedDraftViewRows": summary["expectedRows"],
            "baselineMultiColumnRows": summary["baselineMultiColumnRows"],
            "expectedMultiColumnRows": summary["expectedMultiColumnRows"],
            "baselineGroupTitleControls": summary["baselineGroupTitles"],
            "baselineDescriptionControls": summary["baselineDescriptions"],
            "baselineParagraphControls": summary["baselineParagraphControls"],
            "expectedGroupTitles": summary["expectedGroupTitles"],
            "expectedDescriptions": summary["expectedDescriptions"],
            "baselineWidgetsMissingSpan": summary["baselineWidgetsMissingSpan"],
            "baselineExplicitSpanWidgets": summary["baselineExplicitSpanWidgets"],
            "widgetsNeedingSpanUpdate": summary["widgetsNeedingSpanUpdate"],
            "generatedControlsAdded": summary["generatedControlsAdded"],
            "dataWidgetsPreserved": summary["dataWidgetsPreserved"],
            "dataWidgetsLost": summary["dataWidgetsLost"],
            "descriptionsWithHeightAboveDefault": summary["descriptionsWithHeightAboveDefault"],
            "maxDescriptionHeight": summary["maxDescriptionHeight"],
            "descriptionHeightHistogram": {k: desc_height_total[k] for k in sorted(desc_height_total, key=int)},
            "allFormsNeedLayoutChange": all(
                f["diff"]["paragraphGap"] > 0 and f["diff"]["rowGroupingToIntroduce"] > 0 and f["diff"]["widgetsNeedingSpanUpdate"] > 0
                for f in forms
            ),
        },
        "headline": "Current target baseline has 0 Paragraph controls (200/202), 0 multi-column rows, all rows single-key, and no span except 201 subtables on 24. The candidate adds 18 non-data controls (8 Group Title 200 + 10 Description 202) and 30 multi-column rows while preserving every baseline data widget and only merging options.span. It also computes 202 styleInfo.height from sanitized visible content: handover ds06 (4 blocks) gets height 4 (200px) versus the default 2 (88px that clipped its 144px scrollHeight); the other 9 Description controls stay at the native default 2.",
        "livePostRepairReadback": {
            "path": rel(AFTER_HANDOVER_SNAPSHOT),
            "sha256": sha256_file(AFTER_HANDOVER_SNAPSHOT),
            "note": "Frozen read-only evidence from the lead's first live layout repair (RUN-20261220-HR-R3-AFTER-HANDOVER). Handover draft/published attributes contain 7 type-202 controls, all with styleInfo {HeightType:1,height:2} - the pre-height-fix live state. Lead's post-save designer verification measured ds06 clipping at 88px vs 144px scrollHeight. This build compiles ds06 at height 4; live re-save/re-verification has NOT been performed by a2.",
        },
        "forms": forms,
        "notClaimed": ["This is a local static diff against frozen readback; no platform save/update was performed and no live readback of the candidate exists yet."],
    }


def _entry_node_id(result: dict, key: str) -> str:
    for nid, entry in result["nodeMapping"].items():
        if entry.get("targetKey") == key and entry.get("targetRowIndex") is not None:
            return nid
    raise KeyError(key)


def build_tests_report(ctx, test_run: dict) -> dict:
    evidence = {}
    for fid in ORDER:
        f = ctx["forms"][fid]
        R = f["result"]
        evidence[f["modelCode"]] = {
            "formId": fid,
            "counts": f["layout"]["counts"],
            "compiled": {
                "draftAttributes": len(R["draftAttributes"]),
                "viewRows": len(R["draftView"]),
                "multiColumnRows": R["coverage"]["target"]["multiColumnRows"],
                "generatedGroupTitles": R["coverage"]["mapped"]["groupTitles"],
                "generatedDescriptions": R["coverage"]["mapped"]["descriptions"],
                "coverageOk": R["coverage"]["ok"],
                "validationOk": R["validation"]["ok"],
                "spanSums": R["coverage"]["target"]["spanSums"],
                "fingerprintSha256": R["fingerprintSha256"],
            },
        }
    # business-text regression evidence derived from compiled output
    onboard = ctx["forms"]["8663713445274687204"]
    obr = onboard["result"]
    ob_gt = [e for e in obr["nodeMapping"].values() if e["targetKind"] == "group_title"][0]
    ob_ds = [e for e in obr["nodeMapping"].values() if e["targetKind"] == "description"][0]
    transfer = ctx["forms"]["826679366552150016"]
    tr_gt = [e for e in transfer["result"]["nodeMapping"].values() if e["targetKind"] == "group_title"][0]
    generic_visible = 0
    for fid in ORDER:
        R = ctx["forms"][fid]["result"]
        for e in R["nodeMapping"].values():
            if e["targetKind"] in ("group_title", "description"):
                if "描述文字" in visible_text(R, e["targetKey"]):
                    generic_visible += 1
    # 202 Description height regression evidence
    height_rows = description_heights(ctx)
    ds06 = next(r for r in height_rows if "公司与离职员工确认" in r["plainText"])
    height_hist = Counter(str(r["height"]) for r in height_rows)
    post_readback_info: dict = {
        "path": rel(AFTER_HANDOVER_SNAPSHOT),
        "sha256": sha256_file(AFTER_HANDOVER_SNAPSHOT),
        "note": "Frozen read-only snapshot from lead's first live layout repair; pre-height-fix state.",
    }
    try:
        snap_after = load_json(AFTER_HANDOVER_SNAPSHOT)
        hget = snap_after["forms"]["mhr_handover"]["get"]
        for scope in ("draftAttributesJson", "publishedAttributesJson"):
            attrs = json.loads(hget[scope])
            post_readback_info[scope] = {
                "description202Count": sum(1 for w in attrs.values() if w.get("type") == 202),
                "styleInfoHeightValues": sorted({w["options"]["styleInfo"].get("height") for w in attrs.values() if w.get("type") == 202}),
                "heightTypeValues": sorted({w["options"]["styleInfo"].get("HeightType") for w in attrs.values() if w.get("type") == 202}),
            }
    except Exception as exc:  # pragma: no cover - evidence only
        post_readback_info["parseNote"] = f"not parsed: {exc!r}"
    return {
        "schemaVersion": "1.0.0",
        "documentType": "layout-tests-report",
        "round": "ROUND3-LAYOUT-FULL-CLOSURE",
        "taskId": "R3-A2",
        "agent": "a2-layout",
        "generatedAt": NOW,
        "command": "python -m unittest tests.unit.test_layouts -v",
        "workingDirectory": "migration-framework",
        "pythonExecutable": sys.executable,
        "pythonVersion": platform.python_version(),
        "result": "OK" if test_run["wasSuccessful"] else "FAILED",
        "testsRun": test_run["testsRun"],
        "failures": len(test_run["failures"]),
        "errors": len(test_run["errors"]),
        "skipped": len(test_run["skipped"]),
        "durationSeconds": test_run["durationSeconds"],
        "testClasses": test_run["perClass"],
        "tests": test_run["names"],
        "rawOutputPath": rel(HERE / "unittest_output.txt"),
        "fixturesRequired": [
            rel(RAW_DIR / fid / "preview.json") for fid in ORDER
        ] + [rel(RAW_DIR / fid / "fields.json") for fid in ORDER] + [rel(BASELINE_PATH), rel(TARGET_IR_PATH)],
        "fixturePolicy": "required repository fixtures; a missing fixture fails the class setUpClass loudly (no skip)",
        "compiledEvidence": evidence,
        "businessTextRegression": {
            "issue": "Onboard Paragraph source title='描述文字' (generic editor placeholder) with content '候选人信息' / '综合部信息备案' was prefixed in compiled visible text; source UI shows only the content.",
            "fix": "source.py displayText/displayHtml now use sanitized content plain text when non-empty; title is metadata and only a fallback for content-less Paragraphs; never prefixed.",
            "onboard200Name": obr["draftAttributes"][ob_gt["targetKey"]]["options"]["name"],
            "onboard200Key": ob_gt["targetKey"],
            "onboard202Key": ob_ds["targetKey"],
            "onboard202VisibleText": visible_text(obr, ob_ds["targetKey"]),
            "transfer200Name": transfer["result"]["draftAttributes"][tr_gt["targetKey"]]["options"]["name"],
            "genericTitleVisibleCountAcrossAll200And202": generic_visible,
            "regressionTest": "tests.unit.test_layouts.RealFormsLayoutTests.test_generic_editor_title_is_not_rendered_when_content_exists",
            "fallbackTest": "content-less Paragraph uses title: tested in the same regression test (仅标题分组 / 仅标题说明)",
        },
        "descriptionHeightRegression": {
            "issue": "Lead live post-save designer verification (2026-12-20T19:08+08): handover ds06 202 Description (公司与离职员工确认... 4 paragraphs) rendered at styleInfo {HeightType:1,height:2}: label.description clientHeight=88px, scrollHeight=144px, overflow:hidden -> item 3 clipped in the designer.",
            "nativeDesignerFormula": "46569.7cd82ccd.js heightStyle: when HeightType===1 && isDescription -> height = 32 + 56*(styleInfo.height-1) px, overflow:hidden; .description-label line-height 22px. Height 2=88px, 3=144px, 4=200px.",
            "fix": "build_description_widget now sets options.styleInfo.height = estimate_description_height(sanitized payload documents, span) using visible top-level block count, wrapped line estimate from half-width display units vs span (span*6 units per line), 22px line-height, 14px block gap, 8px safety margin, min 2, cap 12. HeightType stays 1. Only styleInfo.height changed.",
            "ds06": {
                **ds06,
                "leadObservedClientHeightPx": 88,
                "leadObservedScrollHeightPx": 144,
                "capacityPxAtHeight2": 88,
                "capacityPxAtNewHeight": ds06["capacityPx"],
                "wouldClipAtDefaultHeight2": 88 < 144,
                "coveredObservedScrollHeight": ds06["capacityPx"] >= 144,
            },
            "summary": {
                "total202": len(height_rows),
                "heightHistogram": {k: height_hist[k] for k in sorted(height_hist, key=int)},
                "aboveDefaultHeight": [r for r in height_rows if r["height"] > 2],
                "allHeightType1": all(r["heightType"] == 1 for r in height_rows),
                "maxHeight": max(r["height"] for r in height_rows),
                "allCapacityCoversRequired": all(r["capacityPx"] >= r["requiredPx"] for r in height_rows),
                "cappedAny": any(r["capped"] for r in height_rows),
            },
            "allDescriptions": height_rows,
            "livePostRepairReadbackObserved": post_readback_info,
            "regressionTests": [
                "tests.unit.test_layouts.RealFormsLayoutTests.test_description_heights_never_clip_long_or_multi_paragraph_content",
                "tests.unit.test_layouts.DescriptionHeightTests.test_short_one_liners_default_to_native_height_2",
                "tests.unit.test_layouts.DescriptionHeightTests.test_multi_paragraph_and_long_text_grow_conservatively",
                "tests.unit.test_layouts.DescriptionHeightTests.test_height_respects_span_width_and_is_capped",
                "tests.unit.test_layouts.DescriptionHeightTests.test_description_widget_builder_sets_computed_height_and_keeps_height_type",
            ],
            "unchangedProof": "HEIGHT_FIX_DELTA.json compares this build against PRE_HEIGHT_FIX_COMPILE_SNAPSHOT.json: the only changed attribute path is /options/styleInfo/height for handover ds06 (2 -> 4); draftView and nodeMapping are identical; the other 4 forms have identical fingerprints. 9 of 10 Descriptions remain at height 2.",
        },
        "assertionsCovered": [
            "all 5 real raw forms extract and compile; counts of data fields / subtables / paragraphs mapped; no node dropped; independent raw traversal oracle",
            "handover 3-column rows 姓名/部门/岗位 and 联系电话/入职日期/最后工作日 -> [8,8,8]; 9 two-column rows [12,12]; inline 标签+描述+交接人 rows are 3-col [8,8,8]",
            "all 18 Paragraphs mapped to 200 (8) / 202 (10), never bound to business fields; inline labels keep original row/column span; standalone top-level alert-success -> 200",
            "202 payload native contract: options.name JSON string array + name_i18n {zh: same}; leading <head></head><body> wrapper; safe HTML; business text preserved",
            "duplicate titles 描述/交接人/扣款金额/办理人 bind by fieldId only; target codes distinct; title '补助' orphan record not confused with placed field",
            "onboard 5 fields.json-only legacy records inventoried (warning), not laid out, not mapped",
            "span sums <=24 and ==24 per row; 4-col [6,6,6,6]; weighted [2,1,1] -> [12,6,6]; 5-col -> [5,5,5,5,4]; 7/11/13-col sums 24",
            "unknown component / unsupported structural -> captured + error + compile raises; nested container, multi-control column, empty column, column count mismatch, subtable in row -> typed compile errors; missing bindings / target controls / wrong types -> typed errors",
            "generated keys regex ^[A-Za-z][A-Za-z0-9_]{0,27}$ and <=28 chars; long model code truncation; collision avoidance; deterministic output; no input mutation",
            "sanitizer strips script/on*/javascript:/url()/position and keeps business text + safe inline formatting; severity colours applied safely",
            "202 Description height: ds06 (4 blocks / 5 estimated lines at span 24) gets styleInfo.height=4 (200px) covering the lead-observed 144px scrollHeight; HeightType stays 1; the other 9 Descriptions stay at native default 2; single long paragraph grows; 3+ paragraphs grow; narrower span grows more; 5000-char text is capped at height 12; <br> lines counted; short one-liners at span 24/12/8 remain 2; only /options/styleInfo/height changed vs pre-fix compile",
        ],
        "moduleAndTestHashes": {
            "test_layouts.py": sha256_file(FRAMEWORK / "tests" / "unit" / "test_layouts.py"),
            **{
                "layouts/" + n: sha256_file(FRAMEWORK / "src" / "eteams_to_cloudpivot" / "layouts" / n)
                for n in ("__init__.py", "source.py", "target.py", "html_sanitize.py", "errors.py")
            },
        },
        "notes": ["No live platform/CDP/network call. Fixture-based local static unit tests only.", "unittest_output.txt is the verbatim captured unittest -v output."],
    }


def _recursive_diffs(a, b, path=""):
    out = []
    if type(a) is not type(b):
        return [{"path": path, "before": a, "after": b}]
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            p = f"{path}/{k}"
            if k not in a:
                out.append({"path": p, "before": "<absent>", "after": b[k]})
            elif k not in b:
                out.append({"path": p, "before": a[k], "after": "<absent>"})
            else:
                out.extend(_recursive_diffs(a[k], b[k], p))
    elif isinstance(a, list):
        if a != b:
            out.append({"path": path, "before": a, "after": b})
    elif a != b:
        out.append({"path": path, "before": a, "after": b})
    return out


def build_height_delta(ctx) -> dict:
    """Prove the 202 height patch changed only /options/styleInfo/height."""
    if not PRE_HEIGHT_SNAPSHOT.exists():
        raise FileNotFoundError(f"pre-height-fix compile snapshot missing: {PRE_HEIGHT_SNAPSHOT}")
    pre = load_json(PRE_HEIGHT_SNAPSHOT)
    forms = []
    compared_total = 0
    changed_total = 0
    unchanged_fp_forms = 0
    all_paths: set[str] = set()
    non_description_changed = 0
    for fid in ORDER:
        me = ctx["forms"][fid]
        mc = me["modelCode"]
        R = me["result"]
        old = pre["forms"][mc]
        changed = []
        for key in old["draftAttributes"]:
            diffs = _recursive_diffs(old["draftAttributes"][key], R["draftAttributes"][key])
            if not diffs:
                continue
            w = R["draftAttributes"][key]
            is_desc = w.get("type") == 202
            det = description_height_details(w["options"]["name"], span=w["options"]["span"]) if is_desc else None
            changed.append(
                {
                    "key": key,
                    "type": w.get("type"),
                    "diffs": diffs,
                    "descriptionHeightBefore": old["draftAttributes"][key].get("options", {}).get("styleInfo", {}).get("height"),
                    "descriptionHeightAfter": w["options"]["styleInfo"]["height"] if is_desc else None,
                    "blocks": det["blocks"] if det else None,
                    "lines": det["lines"] if det else None,
                    "requiredPx": det["requiredPx"] if det else None,
                    "capacityPx": det["capacityPx"] if det else None,
                }
            )
            all_paths.update(d["path"] for d in diffs)
        compared_total += len(old["draftAttributes"])
        changed_total += len(changed)
        non_description_changed += sum(1 for c in changed if c["type"] != 202)
        view_same = old["draftView"] == R["draftView"]
        mapping_same = old["nodeMapping"] == R["nodeMapping"]
        if not changed and old["fingerprintSha256"] == R["fingerprintSha256"]:
            unchanged_fp_forms += 1
        forms.append(
            {
                "formId": fid,
                "modelCode": mc,
                "widgetsCompared": len(old["draftAttributes"]),
                "changedWidgets": changed,
                "viewIdentical": view_same,
                "nodeMappingIdentical": mapping_same,
                "fingerprintBefore": old["fingerprintSha256"],
                "fingerprintAfter": R["fingerprintSha256"],
            }
        )
    changed_widgets = [
        {"modelCode": f["modelCode"], "key": c["key"], "type": c["type"],
         "paths": [d["path"] for d in c["diffs"]],
         "before": [d["before"] for d in c["diffs"]], "after": [d["after"] for d in c["diffs"]]}
        for f in forms for c in f["changedWidgets"]
    ]
    return {
        "schemaVersion": "1.0.0",
        "documentType": "layout-height-fix-delta",
        "round": "ROUND3-LAYOUT-FULL-CLOSURE",
        "taskId": "R3-A2",
        "agent": "a2-layout",
        "generatedAt": NOW,
        "purpose": "Prove the 202 Description height patch changed ONLY options.styleInfo.height for the long handover ds06 description; draftViewJson, nodeMapping, spans, keys, ordering and all data widgets are unchanged.",
        "baselineSnapshot": {
            "path": rel(PRE_HEIGHT_SNAPSHOT),
            "sha256": sha256_file(PRE_HEIGHT_SNAPSHOT),
            "note": "PRE_HEIGHT_FIX_COMPILE_SNAPSHOT.json: compile output of the prior (35-test) module revision before the height patch; all 202 Descriptions had styleInfo.height=2. Local compile only; no platform output.",
        },
        "summary": {
            "forms": len(forms),
            "widgetsCompared": compared_total,
            "changedWidgets": changed_total,
            "changedPaths": sorted(all_paths),
            "nonDescriptionWidgetsChanged": non_description_changed,
            "viewIdenticalAll": all(f["viewIdentical"] for f in forms),
            "nodeMappingIdenticalAll": all(f["nodeMappingIdentical"] for f in forms),
            "formsWithIdenticalFingerprint": unchanged_fp_forms,
            "formsWithChangedFingerprint": [f["modelCode"] for f in forms if f["fingerprintBefore"] != f["fingerprintAfter"]],
            "changed": changed_widgets,
        },
        "forms": forms,
        "notClaimed": ["No live save/readback in this delta; comparison is between two local compile outputs. Lead will regenerate TIR and repair live."],
    }


def main() -> int:
    ctx = build_context()
    tests = run_tests()
    write_json("LAYOUT_MAPPING_CONTRACT.json", build_mapping_contract(ctx))
    write_json("FORM_LAYOUT_SOURCE_INVENTORY.json", build_inventory(ctx))
    write_json("FORM_LAYOUT_DIFF_BEFORE.json", build_diff_before(ctx))
    write_json("LAYOUT_TESTS_REPORT.json", build_tests_report(ctx, tests))
    write_json("HEIGHT_FIX_DELTA.json", build_height_delta(ctx))

    artifacts = []
    for name in ("LAYOUT_MAPPING_CONTRACT.json", "FORM_LAYOUT_SOURCE_INVENTORY.json",
                 "FORM_LAYOUT_DIFF_BEFORE.json", "LAYOUT_TESTS_REPORT.json", "HEIGHT_FIX_DELTA.json",
                 "PRE_HEIGHT_FIX_COMPILE_SNAPSHOT.json", "unittest_output.txt",
                 "report.md", "DEFECTS.md"):
        p = HERE / name
        if p.exists():
            artifacts.append({"path": rel(p), "bytes": p.stat().st_size, "sha256": sha256_file(p)})
    height_rows = description_heights(ctx)
    ds06 = next(r for r in height_rows if "公司与离职员工确认" in r["plainText"])
    height_hist = Counter(str(r["height"]) for r in height_rows)
    report = {
        "schemaVersion": "1.0.0",
        "documentType": "layout-agent-report",
        "round": "ROUND3-LAYOUT-FULL-CLOSURE",
        "taskId": "R3-A2",
        "agent": "a2-layout",
        "parent": "lead",
        "generatedAt": NOW,
        "status": "completed_local_static_only; 202 Description height clipping fix applied; live save/re-verification not performed",
        "subject": "布局与表单：原生布局树/非数据控件转换模块、布局Diff与旧版样例回归 + 202 Description 高度防裁切修复",
        "publicApi": {
            "extract_source_layout": "extract_source_layout(preview_doc, fields_doc, *, known_field_components=None) -> dict",
            "compile_target_layout": "compile_target_layout(layout_ir, *, model_code, field_code_by_source_id, target_field_controls=None, subtable_code_by_source_table_id=None) -> dict",
        },
        "tests": {
            "command": "python -m unittest tests.unit.test_layouts -v",
            "testsRun": tests["testsRun"],
            "result": "OK" if tests["wasSuccessful"] else "FAILED",
            "failures": len(tests["failures"]),
            "errors": len(tests["errors"]),
            "skipped": len(tests["skipped"]),
            "testClasses": tests["perClass"],
            "rawOutputPath": rel(HERE / "unittest_output.txt"),
        },
        "realFormSummary": {
            fid: {
                "modelCode": ctx["forms"][fid]["modelCode"],
                "counts": ctx["forms"][fid]["layout"]["counts"],
                "draftAttributes": len(ctx["forms"][fid]["result"]["draftAttributes"]),
                "viewRows": len(ctx["forms"][fid]["result"]["draftView"]),
                "groupTitles": ctx["forms"][fid]["result"]["coverage"]["mapped"]["groupTitles"],
                "descriptions": ctx["forms"][fid]["result"]["coverage"]["mapped"]["descriptions"],
                "coverageOk": ctx["forms"][fid]["result"]["coverage"]["ok"],
            }
            for fid in ORDER
        },
        "descriptionHeightFix": {
            "trigger": "Lead live post-save designer verification: handover ds06 202 Description clipped at default height 2 (clientHeight 88px vs scrollHeight 144px, overflow hidden, item 3 clipped).",
            "nativeFormula": "designer 46569.7cd82ccd.js heightStyle: 32 + 56*(styleInfo.height-1) px when HeightType===1; .description-label line-height 22px",
            "fix": "build_description_widget computes styleInfo.height from sanitized visible content (top-level blocks + display units vs span width; 22px line, 14px block gap, 8px margin; min 2, cap 12) while keeping HeightType=1. Only styleInfo.height changed.",
            "ds06": {
                "modelCode": "mhr_handover",
                "targetKey": ds06["targetKey"],
                "heightBefore": 2,
                "heightAfter": ds06["height"],
                "heightType": ds06["heightType"],
                "blocks": ds06["blocks"],
                "lines": ds06["lines"],
                "requiredPx": ds06["requiredPx"],
                "capacityPx": ds06["capacityPx"],
                "leadObservedClientHeightPx": 88,
                "leadObservedScrollHeightPx": 144,
            },
            "descriptionHeightHistogram": {k: height_hist[k] for k in sorted(height_hist, key=int)},
            "aboveDefaultDescriptions": [
                {"modelCode": r["modelCode"], "targetKey": r["targetKey"], "height": r["height"],
                 "blocks": r["blocks"], "lines": r["lines"], "requiredPx": r["requiredPx"], "capacityPx": r["capacityPx"]}
                for r in height_rows if r["height"] > 2
            ],
            "unchangedProof": "HEIGHT_FIX_DELTA.json: only /options/styleInfo/height for handover ds06 changed 2 -> 4 across all 104 widgets; draftView and nodeMapping identical; other 4 forms fingerprints identical.",
            "liveStatus": "Local module + tests updated; lead to regenerate TIR and repair live; post-fix live designer measurement not yet done.",
        },
        "artifacts": artifacts,
        "livePlatformAccess": "none",
        "limitations": [
            "No live save/readback/export/import/publish/runtime verification; candidate draft layout is computed locally only.",
            "202 height estimation is a conservative static model; post-fix live designer confirmation is pending lead. The runtime renderer uses a different 56*height formula.",
            "Nested containers, multi-control columns, empty columns and subtables inside multi-column rows are explicitly rejected.",
            "200/202 templates are native-sample-derived; runtime rendering is unverified.",
            "fields.json-only legacy records (onboard 5) are inventoried as unplaced and not mapped.",
        ],
    }
    write_json("report.json", report)
    print(f"wrote reports to {HERE}; tests: {tests['testsRun']} run, success={tests['wasSuccessful']}")
    return 0 if tests["wasSuccessful"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
