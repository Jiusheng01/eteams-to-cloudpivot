"""Compile a source :class:`LayoutIR` into a CloudPivot 8.6.51 draft layout.

Public API
----------
``compile_target_layout(layout_ir, *, model_code, field_code_by_source_id,
target_field_controls=None, subtable_code_by_source_table_id=None) -> dict``

What is produced
----------------
* ``draftAttributesJson`` / ``draftAttributes``: the complete widget map in
  draftViewJson order.  Existing target data widgets (passed via
  ``target_field_controls`` keyed by target control code) are deep-copied and
  **only** ``options.span`` is changed (the ``key`` attribute is kept / added
  when absent).  Subtable widgets keep their whole ``columns`` array untouched.
  Non-data controls are generated: 200 Group Title for standalone top-level
  ``alert-success`` paragraphs, 202 Description for every other paragraph.
* ``draftViewJson`` / ``draftView``: rows of target control keys.  A source
  multi-column row becomes one target row with one key per source column, in
  source order.  A full-width leaf becomes a one-key row with span 24.
* ``nodeMapping``: one entry per source node (root / row / column / field /
  subtable / subtable column / paragraph) with its target kind, key, type,
  span and row/column position.
* ``coverage`` / ``validation``: exact source-vs-mapped counts, unmapped lists,
  row span sums and a warning if supplied target controls are left unreferenced.

Binding rules
-------------
* Data fields bind by **source fieldId only** (through
  ``field_code_by_source_id``); their title is never used as a key or identity.
* Subtables bind through ``subtable_code_by_source_table_id`` (falling back to
  ``field_code_by_source_id[subtable_id]``) and stay a single full-width 201
  control at their source position.  Their columns map by column source
  fieldId to the existing 201 widget's ``columns[].key`` and never become
  top-level rows.
* Paragraphs are never bound to a business field; generated keys use the model
  code prefix plus ``_gtNN`` (Group Title) / ``_dsNN`` (Description), are
  unique, deterministic, match ``^[A-Za-z][A-Za-z0-9_]{0,27}$`` and are <=28
  characters.

24-grid spans
-------------
For a source row with N columns and slot weights ``w``:
* N == 1           -> ``[24]``
* equal weights and 24 % N == 0 -> ``[24/N] * N`` (3 cols -> 8, 2 -> 12, 4 -> 6)
* otherwise a constrained largest-remainder allocation, each column at least
  1, total exactly 24 (e.g. 5 equal -> ``[5,5,5,5,4]``; weights 2:1:1 ->
  ``[12,6,6]``; weights 1:1000 -> ``[1,23]``).
Every span is an integer in 1..24 and every row's spans sum to 24.

202 Description height (generic clipping guard)
-----------------------------------------------
The native 8.6.51 designer renders a 202 Description label with a fixed pixel
height ``32 + 56 * (styleInfo.height - 1)`` when ``styleInfo.HeightType == 1``
and ``overflow: hidden`` (chunk 46569.7cd82ccd.js ``heightStyle``; its
``description-label`` has ``line-height: 22px``).  The default ``height: 2`` is
only 88 px and clips long or multi-paragraph descriptions in the designer.
``build_description_widget`` therefore derives ``styleInfo.height`` from the
sanitized visible content instead of always using 2:

* split visible content into top-level blocks (``rich_text_blocks``);
* estimate wrapped lines per block from half-width display units vs the span
  (``span * 6`` half-units per line => ~72 full-width glyphs at span 24);
* required content px = lines * 22 + (blocks - 1) * 14 + 8 safety margin;
* height = 1 + ceil((required_px - 32) / 56), clamped to
  ``[DESCRIPTION_MIN_HEIGHT=2, DESCRIPTION_HEIGHT_CAP=12]``;
* a short one-liner stays at the native default 2 (88 px).

Everything else (HeightType=1, styleInfo default keys, name/name_i18n, span,
code/id, keys and view order) is unchanged.

Fail-closed behaviour
---------------------
A source IR with validation errors is refused.  Anything that cannot be
represented losslessly raises :class:`LayoutCompileError` with structured
``.errors``: nested containers (``nested_container_unsupported``), multiple
controls stacked in one column (``multi_control_column_unsupported``), empty
columns (``empty_column_unsupported``), a subtable inside a multi-column row
(``subtable_inside_row_unsupported``), missing field/subtable/column bindings,
missing target widgets / target subtable columns, wrong target control types
or invalid target codes.  Nothing is dropped silently.
"""
from __future__ import annotations

import copy
import json
import math
import re
import unicodedata
from collections import OrderedDict
from typing import Any, Iterable, Mapping

from .errors import LayoutCompileError, make_issue
from .html_sanitize import rich_text_blocks
from .source import (
    ALERT_SEMANTICS,
    GRID_COLUMNS,
    LAYOUT_IR_KIND,
    canonical_json,
    sha256_text,
)

LAYOUT_TARGET_SCHEMA_VERSION = "1.0.0"
LAYOUT_TARGET_KIND = "cloudpivot-draft-layout"
LAYOUT_TARGET_GENERATOR = "eteams_to_cloudpivot.layouts"

TARGET_CODE_MAX_LEN = 28
TARGET_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,27}$")
MODEL_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

GROUP_TITLE_TYPE = 200
SUBTABLE_TYPE = 201
DESCRIPTION_TYPE = 202
NON_DATA_TARGET_TYPES = frozenset({200, 201, 202, 203})

KEY_ABBREVIATIONS = {"gt": "gt", "ds": "ds"}  # Group Title / Description

# ---------------------------------------------------------------------------
# 202 Description fixed-height model (native designer 8.6.51)
#   heightStyle: HeightType === 1 && isDescription ->
#       height: 32 + 56 * (styleInfo.height - 1) + "px"; overflow: "hidden"
#   label.description-label: line-height: 22px; height: 100%; width: 100%
# Observed in 46569.7cd82ccd.js (artifacts/.../perm_page_js, wfdesign_page_js).
# ---------------------------------------------------------------------------
DESCRIPTION_HEIGHT_BASE_PX = 32
DESCRIPTION_HEIGHT_STEP_PX = 56
DESCRIPTION_LINE_HEIGHT_PX = 22
#: Conservative paragraph gap: the live ds06 scrollHeight 144px for 5 lines
#: suggests ~11px per gap; 14px leaves headroom.
DESCRIPTION_BLOCK_GAP_PX = 14
DESCRIPTION_SAFETY_MARGIN_PX = 8
DESCRIPTION_MIN_HEIGHT = 2
#: Deliberate bound: an extremely long description is clamped to 12 units
#: (32 + 56*11 = 648px in the designer, ~27 lines / ~1900 CJK chars at span 24).
DESCRIPTION_HEIGHT_CAP = 12
#: Half-width display units available per 24-grid span unit.  At span 24 this
#: models ~144 half-width units (about 72 full-width CJK glyphs) per line.
DESCRIPTION_HALF_UNITS_PER_SPAN = 6


# ---------------------------------------------------------------------------
# 24-grid allocation
# ---------------------------------------------------------------------------
def allocate_row_spans(weights: Iterable[float], *, grid: int = GRID_COLUMNS) -> list[int]:
    """Deterministically allocate integer 24-grid spans for one source row.

    ``weights`` are the source slot widths (relative).  The result always has
    one positive integer per weight, each <= ``grid``, and sums to ``grid``.
    Equal weights with ``grid % n == 0`` produce equal spans; every other
    shape uses a constrained largest-remainder method (each column gets a
    minimum of 1, the remainder is distributed by fractional quota, ties by
    source order).
    """
    vals = list(weights)
    n = len(vals)
    if n == 0:
        raise ValueError("a row must have at least one column weight")
    if grid < 1:
        raise ValueError("grid must be positive")
    if n > grid:
        raise ValueError(f"{n} columns cannot fit a {grid}-column grid with positive spans")
    clean: list[float] = []
    for w in vals:
        if isinstance(w, bool) or not isinstance(w, (int, float)):
            try:
                w = float(w)
            except (TypeError, ValueError):
                raise ValueError(f"non-numeric column weight: {w!r}") from None
        w = float(w)
        if not math.isfinite(w) or w <= 0:
            raise ValueError(f"column weight must be finite and > 0, got {w!r}")
        clean.append(w)
    if n == 1:
        return [grid]
    if grid % n == 0 and all(math.isclose(w, clean[0], rel_tol=0.0, abs_tol=1e-12) for w in clean):
        return [grid // n] * n

    remaining = grid - n
    total = sum(clean)
    quotas = [remaining * (w / total) for w in clean]
    floors = [int(math.floor(q)) for q in quotas]
    spans = [1 + f for f in floors]
    leftover = grid - sum(spans)
    order = sorted(range(n), key=lambda i: (-(quotas[i] - floors[i]), i))
    for j in range(leftover):
        spans[order[j % n]] += 1
    # Defensive invariants: never emit an invalid grid row.
    if sum(spans) != grid or any(s < 1 or s > grid for s in spans):
        raise ValueError(f"span allocation failed for weights={vals!r}, grid={grid}: {spans!r}")
    return spans


# ---------------------------------------------------------------------------
# 202 Description height estimation
# ---------------------------------------------------------------------------
def _description_span(span: Any) -> int:
    try:
        value = int(span)
    except (TypeError, ValueError):
        return GRID_COLUMNS
    if value < 1 or value > GRID_COLUMNS:
        return GRID_COLUMNS
    return value


def _document_inner_html(doc: str) -> str:
    """Return the body content of one description HTML document."""
    if not isinstance(doc, str):
        return ""
    lowered = doc.lower()
    start = lowered.find("<body")
    if start == -1:
        return doc
    gt = lowered.find(">", start)
    if gt == -1:
        return doc
    end = lowered.rfind("</body>")
    return doc[gt + 1:end] if end > gt else doc[gt + 1:]


def _display_units(text: str) -> int:
    """Count half-width display units (ASCII/narrow=1, wide/fullwidth=2)."""
    units = 0
    for ch in text:
        if ch in "\r\n":
            continue
        units += 2 if unicodedata.east_asian_width(ch) in ("W", "F", "A") else 1
    return units


def description_height_details(
    html_payload: Iterable[str] | str | None, *, span: int = GRID_COLUMNS
) -> dict[str, Any]:
    """Estimate the native 202 Description ``styleInfo.height`` for content.

    The estimator is a pure, conservative function of the sanitized HTML
    payload (the same documents written to ``options.name``) and the target
    ``span``.  It returns diagnostics alongside the chosen height so callers
    and reports can explain the decision:

    ``{"height", "blocks", "lines", "requiredPx", "capacityPx", "capped",
       "span", "unitsPerLine", "lineHeightPx", "blockGapPx", "safetyMarginPx",
       "minHeight", "maxHeight"}``.

    Short one-liners stay at the native default 2 (88px).  Multi-paragraph or
    long text grows in 56px steps (height 3 -> 144px, 4 -> 200px, ...) and is
    clamped at :data:`DESCRIPTION_HEIGHT_CAP` (12 -> 648px).
    """
    span_value = _description_span(span)
    if html_payload is None:
        documents: list[str] = []
    elif isinstance(html_payload, str):
        # Accept either a raw HTML document or the encoded JSON-string array
        # that the native control stores in options.name (convenience for
        # reports/tests that pass widget["options"]["name"] directly).
        stripped = html_payload.strip()
        decoded: Any = None
        if stripped.startswith("[") and stripped.endswith("]"):
            try:
                decoded = json.loads(stripped)
            except Exception:
                decoded = None
        if isinstance(decoded, list) and all(isinstance(d, str) for d in decoded):
            documents = list(decoded)
        else:
            documents = [html_payload]
    else:
        documents = [d if isinstance(d, str) else str(d) for d in html_payload]

    blocks: list[str] = []
    for doc in documents:
        blocks.extend(rich_text_blocks(_document_inner_html(doc)))

    units_per_line = max(1, span_value * DESCRIPTION_HALF_UNITS_PER_SPAN)
    min_capacity = DESCRIPTION_HEIGHT_BASE_PX + DESCRIPTION_HEIGHT_STEP_PX * (DESCRIPTION_MIN_HEIGHT - 1)
    if not blocks:
        return {
            "height": DESCRIPTION_MIN_HEIGHT,
            "blocks": 0,
            "lines": 0,
            "requiredPx": 0,
            "capacityPx": min_capacity,
            "capped": False,
            "span": span_value,
            "unitsPerLine": units_per_line,
            "lineHeightPx": DESCRIPTION_LINE_HEIGHT_PX,
            "blockGapPx": DESCRIPTION_BLOCK_GAP_PX,
            "safetyMarginPx": DESCRIPTION_SAFETY_MARGIN_PX,
            "minHeight": DESCRIPTION_MIN_HEIGHT,
            "maxHeight": DESCRIPTION_HEIGHT_CAP,
        }

    total_lines = 0
    for block in blocks:
        for segment in block.split("\n"):
            units = _display_units(segment)
            total_lines += max(1, math.ceil(units / units_per_line))
    required_px = (
        total_lines * DESCRIPTION_LINE_HEIGHT_PX
        + max(0, len(blocks) - 1) * DESCRIPTION_BLOCK_GAP_PX
        + DESCRIPTION_SAFETY_MARGIN_PX
    )
    if required_px <= min_capacity:
        raw_height = DESCRIPTION_MIN_HEIGHT
    else:
        raw_height = 1 + math.ceil(
            (required_px - DESCRIPTION_HEIGHT_BASE_PX) / DESCRIPTION_HEIGHT_STEP_PX
        )
    height = max(DESCRIPTION_MIN_HEIGHT, min(DESCRIPTION_HEIGHT_CAP, int(raw_height)))
    capacity_px = DESCRIPTION_HEIGHT_BASE_PX + DESCRIPTION_HEIGHT_STEP_PX * (height - 1)
    return {
        "height": height,
        "blocks": len(blocks),
        "lines": total_lines,
        "requiredPx": required_px,
        "capacityPx": capacity_px,
        "capped": raw_height > DESCRIPTION_HEIGHT_CAP,
        "span": span_value,
        "unitsPerLine": units_per_line,
        "lineHeightPx": DESCRIPTION_LINE_HEIGHT_PX,
        "blockGapPx": DESCRIPTION_BLOCK_GAP_PX,
        "safetyMarginPx": DESCRIPTION_SAFETY_MARGIN_PX,
        "minHeight": DESCRIPTION_MIN_HEIGHT,
        "maxHeight": DESCRIPTION_HEIGHT_CAP,
    }


def estimate_description_height(
    html_payload: Iterable[str] | str | None, *, span: int = GRID_COLUMNS
) -> int:
    """Return the native 202 ``styleInfo.height`` units for sanitized content."""
    return int(description_height_details(html_payload, span=span)["height"])


# ---------------------------------------------------------------------------
# native non-data control templates (8.6.51)
# ---------------------------------------------------------------------------
def _group_title_template() -> dict[str, Any]:
    """Type 200 Group Title template derived from the native 8.6.51 sample."""
    return {
        "key": "",
        "options": {
            "name": "",
            "name_i18n": {"zh": ""},
            "tips": "",
            "align": "",
            "styleType": "",
            "colorCode": "#e8eaed",
            "expandable": False,
            "expand": True,
            "iconAlign": "right",
            "iconType": "down-o",
            "lineStyle": {"divisionLineType": 1, "lineColor": "#D4D5D6", "borderWidth": 1},
            "style": "",
            "span": GRID_COLUMNS,
            "styleInfo": {
                "fontSize": 16,
                "textColor": "#111218",
                "blod": True,
                "italic": False,
                "textCss": "",
                "textCssSwitch": False,
            },
            "followFormTheme": True,
        },
        "type": GROUP_TITLE_TYPE,
    }


def _description_template() -> dict[str, Any]:
    """Type 202 Description template derived from the native 8.6.51 sample."""
    return {
        "key": "",
        "options": {
            "name": "",
            "name_i18n": {"zh": ""},
            "dataItemType": "",
            "displayFormula": "",
            "style": "",
            "span": GRID_COLUMNS,
            "styleInfo": {
                "HeightType": 1,
                "height": 2,
                "defaultOpen": False,
                "solidType": 8,
                "borderWidth": 0,
                "lineColor": "#D4D5D6",
                "borderRadius": 2,
            },
            "code": "",
            "id": "",
        },
        "type": DESCRIPTION_TYPE,
    }


def build_group_title_widget(key: str, text: str, *, span: int = GRID_COLUMNS) -> dict[str, Any]:
    """Build one native-contract type 200 Group Title widget."""
    widget = _group_title_template()
    widget["key"] = key
    opts = widget["options"]
    opts["name"] = text
    opts["name_i18n"] = {"zh": text}
    opts["span"] = span
    return widget


def build_description_widget(key: str, html_payload: Iterable[str], *, span: int = GRID_COLUMNS) -> dict[str, Any]:
    """Build one native-contract type 202 Description widget.

    ``html_payload`` is the list of escaped display strings stored inside the JSON
    string array in ``options.name`` (native sample form:
    ``options.name = "[\\"...\\"]"`` and
    ``options.name_i18n = {"zh": <same string>}``).

    ``options.styleInfo.HeightType`` stays ``1`` and ``options.styleInfo.height``
    is computed from the sanitized visible content and ``span`` by
    :func:`estimate_description_height` (minimum/default 2, capped at
    :data:`DESCRIPTION_HEIGHT_CAP`), so long or multi-paragraph descriptions do
    not get clipped by the native fixed-height 202 renderer.
    """
    documents = list(html_payload)
    encoded = json.dumps(documents, ensure_ascii=False, separators=(",", ":"))
    widget = _description_template()
    widget["key"] = key
    opts = widget["options"]
    opts["name"] = encoded
    opts["name_i18n"] = {"zh": encoded}
    opts["span"] = span
    opts["code"] = key
    opts["id"] = key
    opts["styleInfo"]["HeightType"] = 1
    opts["styleInfo"]["height"] = estimate_description_height(documents, span=span)
    return widget


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _as_id(value: Any) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return str(int(value)) if float(value).is_integer() else str(value)
    text = str(value).strip()
    return text or None


def _as_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


class _KeyAllocator:
    """Deterministic, unique, <=28-char generator for non-data control keys."""

    def __init__(self, model_code: str, used: Iterable[str]) -> None:
        base = re.sub(r"[^A-Za-z0-9_]", "_", model_code or "")
        if not base or not base[0].isalpha():
            base = "f" + base
        self.base = base
        self.used = set(used)
        self.counters: dict[str, int] = {kind: 0 for kind in KEY_ABBREVIATIONS}

    def next(self, kind: str) -> str:
        abbr = KEY_ABBREVIATIONS[kind]
        while True:
            self.counters[kind] += 1
            seq = self.counters[kind]
            suffix = f"_{abbr}{seq:02d}"
            max_prefix = TARGET_CODE_MAX_LEN - len(suffix)
            prefix = self.base[:max_prefix] if len(self.base) > max_prefix else self.base
            if not prefix or not prefix[0].isalpha():
                prefix = ("f" + prefix)[:max_prefix] or "f"
            key = prefix + suffix
            if key not in self.used and TARGET_CODE_RE.fullmatch(key):
                self.used.add(key)
                return key


# ---------------------------------------------------------------------------
# compiler
# ---------------------------------------------------------------------------
class _Compiler:
    def __init__(
        self,
        layout_ir: Mapping[str, Any],
        *,
        model_code: str,
        field_code_by_source_id: Mapping[str, Any] | None,
        target_field_controls: Any,
        subtable_code_by_source_table_id: Mapping[str, Any] | None,
    ) -> None:
        self.ir = layout_ir
        self.model_code = model_code
        self.field_map = self._norm_map(field_code_by_source_id, "field_code_by_source_id")
        self.sub_map = self._norm_map(subtable_code_by_source_table_id, "subtable_code_by_source_table_id")
        self.existing = self._load_controls(target_field_controls)
        self.errors: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []
        self.node_by_id: dict[str, dict[str, Any]] = {}
        self.node_mapping: dict[str, dict[str, Any]] = {}
        self.rows_keys: list[list[str]] = []
        self.rows_spans: list[list[int]] = []
        self.row_sources: list[str] = []
        self.widgets: list[tuple[str, dict[str, Any]]] = []
        self.bound_targets: dict[str, str] = {}
        self.allocator: _KeyAllocator | None = None
        self.root_id: str | None = None

    # -- argument normalisation -----------------------------------------
    def _norm_map(self, value: Any, name: str) -> dict[str, str]:
        if value is None:
            return {}
        if not isinstance(value, Mapping):
            raise LayoutCompileError(
                f"{name} must be a mapping",
                code="invalid_argument",
                errors=[make_issue("invalid_argument", f"{name} must be a mapping")],
            )
        out: dict[str, str] = {}
        for k, v in value.items():
            key = _as_id(k)
            if key is None:
                continue
            code = _as_text(v)
            if code:
                out[key] = code
        return out

    def _load_controls(self, value: Any) -> dict[str, dict[str, Any]]:
        if value is None:
            return {}
        out: dict[str, dict[str, Any]] = {}
        if isinstance(value, Mapping):
            items = list(value.items())
        elif isinstance(value, (list, tuple)):
            items = []
            for idx, widget in enumerate(value):
                if not isinstance(widget, Mapping) or not widget.get("key"):
                    raise LayoutCompileError(
                        "target_field_controls list entries must be widget mappings with a key",
                        code="invalid_argument",
                        errors=[make_issue("invalid_argument", f"target_field_controls[{idx}] has no key")],
                    )
                items.append((widget.get("key"), widget))
        else:
            raise LayoutCompileError(
                "target_field_controls must be a mapping code->widget (or list of widgets)",
                code="invalid_argument",
                errors=[make_issue("invalid_argument", "target_field_controls must be a mapping or list")],
            )
        for key, widget in items:
            k = _as_id(key)
            if k is None or not isinstance(widget, Mapping):
                raise LayoutCompileError(
                    "target_field_controls must map control codes to widget objects",
                    code="invalid_argument",
                    errors=[make_issue("invalid_argument", "target_field_controls entry is not a widget object")],
                )
            out[str(k)] = copy.deepcopy(dict(widget))
        return out

    # -- issue / mapping helpers ----------------------------------------
    def _error(self, code: str, message: str, **kw: Any) -> None:
        kw = dict(kw)
        if "sourceResourceId" in kw:
            kw["source_resource_id"] = kw.pop("sourceResourceId")
        self.errors.append(make_issue(code, message, severity="error", **kw))

    def _warning(self, code: str, message: str, **kw: Any) -> None:
        kw = dict(kw)
        if "sourceResourceId" in kw:
            kw["source_resource_id"] = kw.pop("sourceResourceId")
        self.warnings.append(make_issue(code, message, severity="warning", **kw))

    def _map_node(
        self,
        node: Mapping[str, Any],
        *,
        target_kind: str,
        target_key: str | None = None,
        target_type: Any = None,
        target_keys: Iterable[str] | None = None,
        target_row: int | None = None,
        target_col: int | None = None,
        target_span: int | None = None,
        rule: str = "",
        extra: Mapping[str, Any] | None = None,
    ) -> None:
        nid = node["nodeId"]
        entry: dict[str, Any] = {
            "sourceNodeId": nid,
            "sourceKind": node.get("kind"),
            "sourceComponentKey": node.get("componentKey"),
            "sourceResourceId": node.get("sourceResourceId"),
            "sourceTitle": node.get("title", ""),
            "sourcePath": list(node.get("path") or []),
            "depth": node.get("depth"),
            "targetKind": target_kind,
            "targetKey": target_key,
            "targetType": target_type,
            "targetKeys": list(target_keys or []),
            "targetRowIndex": target_row,
            "targetColumnIndex": target_col,
            "targetSpan": target_span,
            "rule": rule,
        }
        if extra:
            for key, value in extra.items():
                entry[key] = copy.deepcopy(value) if isinstance(value, (dict, list)) else value
        self.node_mapping[nid] = entry

    def _check_code(self, code: str, *, node: Mapping[str, Any], what: str) -> bool:
        if not isinstance(code, str) or not TARGET_CODE_RE.fullmatch(code):
            self._error(
                "invalid_target_code",
                f"{what} target code {code!r} does not match {TARGET_CODE_RE.pattern} (<=28 chars)",
                node_id=node.get("nodeId"), path=node.get("pathKey"), targetCode=code,
            )
            return False
        return True

    # -- row / leaf compilation -----------------------------------------
    def _compile_root(self) -> None:
        root = self.node_by_id[self.root_id]
        self._map_node(
            root,
            target_kind="layout_root",
            rule="root ColumnPanel is the vertical stack; every root child produces exactly one draftViewJson row (a multi-column row or a full-width leaf)",
        )
        for cid in root.get("childIds") or []:
            node = self.node_by_id.get(cid)
            if node is None:
                self._error("invalid_layout_ir", f"root references missing node {cid}")
                continue
            if node["kind"] == "row":
                self._compile_row(node)
            elif node["kind"] in ("field", "subtable", "paragraph"):
                self._compile_full_width_leaf(node)
            elif node["kind"] == "panel":
                self._error(
                    "nested_container_unsupported",
                    f"nested ColumnPanel at {node.get('pathKey')} has no equivalent target layout; refuse to flatten",
                    node_id=node["nodeId"], path=node.get("pathKey"),
                )
            elif node["kind"] == "unknown":
                self._error(
                    "unknown_component",
                    f"unknown component {node.get('componentKey')!r} at {node.get('pathKey')} cannot be compiled",
                    node_id=node["nodeId"], path=node.get("pathKey"),
                )
            else:
                self._error(
                    "unsupported_node_kind",
                    f"node kind {node['kind']!r} is not valid directly under the root",
                    node_id=node["nodeId"], path=node.get("pathKey"),
                )

    def _compile_row(self, row_node: Mapping[str, Any]) -> None:
        row_idx = len(self.rows_keys)
        child_nodes = [self.node_by_id[c] for c in row_node.get("childIds", []) if c in self.node_by_id]
        bad_children = [c["nodeId"] for c in child_nodes if c["kind"] != "column"]
        if bad_children:
            self._error(
                "row_child_not_column",
                f"row at {row_node.get('pathKey')} contains {len(bad_children)} non-column child node(s)",
                node_id=row_node["nodeId"], path=row_node.get("pathKey"), detail={"childIds": bad_children},
            )
        cols = [c for c in child_nodes if c["kind"] == "column"]
        if not cols:
            self._error(
                "empty_row", f"row at {row_node.get('pathKey')} has no column slots",
                node_id=row_node["nodeId"], path=row_node.get("pathKey"),
            )
            self._map_node(row_node, target_kind="layout_row", target_row=row_idx, target_keys=[],
                           rule="source row is empty; nothing can be emitted")
            return
        if len(cols) > GRID_COLUMNS:
            self._error(
                "column_count_exceeds_grid",
                f"row at {row_node.get('pathKey')} has {len(cols)} columns; target grid is {GRID_COLUMNS}",
                node_id=row_node["nodeId"], path=row_node.get("pathKey"),
            )
            self._map_node(row_node, target_kind="layout_row", target_row=row_idx, target_keys=[],
                           rule="source row exceeds the 24-column grid; refused")
            return
        declared = row_node.get("columnCount")
        if declared is not None and declared != len(cols):
            self._error(
                "column_count_mismatch",
                f"row at {row_node.get('pathKey')} column count {declared} != actual column slot count {len(cols)}",
                node_id=row_node["nodeId"], path=row_node.get("pathKey"),
                detail={"declaredColumnCount": declared, "actualColumnCount": len(cols)},
            )
        weights: list[float] = []
        for c in cols:
            try:
                w = float(c.get("slotWeight", 1.0))
            except (TypeError, ValueError):
                w = 1.0
            if not math.isfinite(w) or w <= 0:
                w = 1.0
            weights.append(w)
        try:
            spans = allocate_row_spans(weights)
        except ValueError as exc:
            self._error(
                "invalid_row_weights",
                f"row at {row_node.get('pathKey')} weights {weights!r} cannot be allocated: {exc}",
                node_id=row_node["nodeId"], path=row_node.get("pathKey"),
            )
            return

        row_keys: list[str] = []
        row_spans: list[int] = []
        for i, col in enumerate(cols):
            span = spans[i]
            child_ids = list(col.get("childIds") or [])
            col_keys: list[str] = []
            if len(child_ids) == 0:
                self._error(
                    "empty_column_unsupported",
                    f"column {i} of row {row_node.get('pathKey')} contains no control; an empty slot cannot be represented without shifting neighbours",
                    node_id=col["nodeId"], path=col.get("pathKey"),
                )
            elif len(child_ids) > 1:
                self._error(
                    "multi_control_column_unsupported",
                    f"column {i} of row {row_node.get('pathKey')} stacks {len(child_ids)} controls vertically; one target span cannot preserve that stack",
                    node_id=col["nodeId"], path=col.get("pathKey"),
                    detail={"childIds": child_ids},
                )
            else:
                child = self.node_by_id.get(child_ids[0])
                if child is None:
                    self._error("invalid_layout_ir", f"column references missing node {child_ids[0]}",
                                node_id=col["nodeId"], path=col.get("pathKey"))
                elif child["kind"] == "panel":
                    self._error(
                        "nested_container_unsupported",
                        f"nested ColumnPanel inside column {i} of row {row_node.get('pathKey')} has no equivalent target layout; refuse to flatten",
                        node_id=child["nodeId"], path=child.get("pathKey"),
                    )
                elif child["kind"] == "subtable":
                    self._error(
                        "subtable_inside_row_unsupported",
                        f"subtable inside column {i} of row {row_node.get('pathKey')} cannot be both a full-row control and part of a multi-column row",
                        node_id=child["nodeId"], path=child.get("pathKey"),
                    )
                elif child["kind"] in ("field", "paragraph"):
                    widget = self._emit_leaf(child, span=span, row_idx=row_idx, col_idx=i)
                    if widget is not None:
                        row_keys.append(widget["key"])
                        row_spans.append(span)
                        col_keys = [widget["key"]]
                else:
                    self._error(
                        "unsupported_node_kind",
                        f"column {i} of row {row_node.get('pathKey')} holds unsupported node kind {child['kind']!r}",
                        node_id=child["nodeId"], path=child.get("pathKey"),
                    )
            self._map_node(
                col,
                target_kind="layout_column",
                target_row=row_idx,
                target_col=i,
                target_span=span,
                target_keys=col_keys,
                rule="source column slot maps to one target control with the 24-grid span allocated for this row",
            )

        self._map_node(
            row_node,
            target_kind="layout_row",
            target_row=row_idx,
            target_keys=row_keys,
            rule="source ColumnPanel row preserved as one draftViewJson row; keys in source column order; spans sum to 24",
            extra={
                "targetSpans": row_spans,
                "targetColumnCount": len(cols),
                "sourceDeclaredColumnCount": row_node.get("declaredColumnCount"),
                "sourceSlotWeights": weights,
            },
        )
        if row_keys:
            self.rows_keys.append(row_keys)
            self.rows_spans.append(row_spans)
            self.row_sources.append(row_node["nodeId"])

    def _compile_full_width_leaf(self, node: Mapping[str, Any]) -> None:
        row_idx = len(self.rows_keys)
        widget = self._emit_leaf(node, span=GRID_COLUMNS, row_idx=row_idx, col_idx=0)
        if widget is not None:
            self.rows_keys.append([widget["key"]])
            self.rows_spans.append([GRID_COLUMNS])
            self.row_sources.append(node["nodeId"])

    def _emit_leaf(self, node: Mapping[str, Any], *, span: int, row_idx: int, col_idx: int) -> dict[str, Any] | None:
        kind = node["kind"]
        if kind == "field":
            return self._emit_field(node, span=span, row_idx=row_idx, col_idx=col_idx)
        if kind == "subtable":
            return self._emit_subtable(node, span=span, row_idx=row_idx, col_idx=col_idx)
        if kind == "paragraph":
            return self._emit_paragraph(node, span=span, row_idx=row_idx, col_idx=col_idx)
        self._error(
            "unsupported_node_kind", f"cannot emit leaf of kind {kind!r}",
            node_id=node.get("nodeId"), path=node.get("pathKey"),
        )
        return None

    # -- data widgets ----------------------------------------------------
    def _merge_existing(
        self, code: str, span: int, *, node: Mapping[str, Any], expected_type: int | None, what: str
    ) -> dict[str, Any] | None:
        existing = self.existing.get(code)
        if existing is None:
            self._error(
                "missing_target_control",
                f"{what} target code {code!r} has no existing widget in target_field_controls",
                node_id=node.get("nodeId"), path=node.get("pathKey"), targetCode=code,
            )
            return None
        if not isinstance(existing.get("options"), dict):
            self._error(
                "target_control_missing_options",
                f"existing target widget {code!r} has no options object; refusing to fabricate one",
                node_id=node.get("nodeId"), path=node.get("pathKey"), targetCode=code,
            )
            return None
        wtype = existing.get("type")
        type_ok = isinstance(wtype, int) and not isinstance(wtype, bool)
        if type_ok and expected_type is not None:
            type_ok = wtype == expected_type
        elif type_ok:
            type_ok = wtype not in NON_DATA_TARGET_TYPES
        if not type_ok:
            self._error(
                "target_control_type_mismatch",
                f"existing target widget {code!r} type {wtype!r} cannot be used as {what}",
                node_id=node.get("nodeId"), path=node.get("pathKey"), targetCode=code,
                detail={"expected": expected_type if expected_type is not None else "a data control type", "actual": wtype},
            )
            return None
        if "key" in existing and _as_id(existing.get("key")) != code:
            self._error(
                "target_control_key_mismatch",
                f"existing target widget key {existing.get('key')!r} differs from its control code {code!r}",
                node_id=node.get("nodeId"), path=node.get("pathKey"), targetCode=code,
            )
            return None
        merged = copy.deepcopy(existing)
        merged["key"] = code
        merged["options"]["span"] = int(span)
        return merged

    def _emit_field(self, node: Mapping[str, Any], *, span: int, row_idx: int, col_idx: int) -> dict[str, Any] | None:
        field_id = node.get("fieldId") or node.get("sourceResourceId")
        code = self.field_map.get(str(field_id)) if field_id is not None else None
        if not code:
            self._error(
                "missing_field_binding",
                f"source fieldId {field_id!r} ({node.get('title')!r}) has no entry in field_code_by_source_id; title is never used as identity",
                node_id=node.get("nodeId"), path=node.get("pathKey"), sourceResourceId=field_id,
            )
            return None
        if not self._check_code(code, node=node, what="field"):
            return None
        if code in self.bound_targets:
            self._error(
                "duplicate_target_binding",
                f"target code {code!r} is already bound to source node {self.bound_targets[code]}; source fieldId {field_id} cannot reuse it",
                node_id=node.get("nodeId"), path=node.get("pathKey"), targetCode=code,
            )
            return None
        merged = self._merge_existing(code, span, node=node, expected_type=None, what="data field")
        if merged is None:
            return None
        self.bound_targets[code] = node["nodeId"]
        self.widgets.append((code, merged))
        self._map_node(
            node,
            target_kind="data_field",
            target_key=code,
            target_type=merged.get("type"),
            target_keys=[code],
            target_row=row_idx,
            target_col=col_idx,
            target_span=span,
            rule="bind by source fieldId only (titles ignored, duplicate titles allowed); existing target widget preserved, only options.span set",
            extra={
                "sourceFieldId": field_id,
                "mappingBasis": "source fieldId",
                "mergedField": "options.span",
            },
        )
        return merged

    def _emit_subtable(self, node: Mapping[str, Any], *, span: int, row_idx: int, col_idx: int) -> dict[str, Any] | None:
        sid = node.get("sourceResourceId") or node.get("subtableId")
        code = self.sub_map.get(str(sid)) if sid is not None else None
        if not code and sid is not None:
            code = self.field_map.get(str(sid))
        if not code:
            self._error(
                "missing_subtable_binding",
                f"source subtable id {sid!r} has no entry in subtable_code_by_source_table_id or field_code_by_source_id",
                node_id=node.get("nodeId"), path=node.get("pathKey"), sourceResourceId=sid,
            )
            return None
        if not self._check_code(code, node=node, what="subtable"):
            return None
        if code in self.bound_targets:
            self._error(
                "duplicate_target_binding",
                f"target code {code!r} is already bound to source node {self.bound_targets[code]}",
                node_id=node.get("nodeId"), path=node.get("pathKey"), targetCode=code,
            )
            return None
        merged = self._merge_existing(code, span, node=node, expected_type=SUBTABLE_TYPE, what="subtable")
        if merged is None:
            return None
        target_cols = merged.get("columns")
        if not isinstance(target_cols, list):
            self._error(
                "target_subtable_missing_columns",
                f"existing subtable widget {code!r} has no columns array; columns cannot be preserved",
                node_id=node.get("nodeId"), path=node.get("pathKey"), targetCode=code,
            )
            return None

        col_ids = list(node.get("columnIds") or [c for c in node.get("childIds", []) if c in self.node_by_id])
        used_col_codes: set[str] = set()
        for cid in col_ids:
            cnode = self.node_by_id.get(cid)
            if cnode is None:
                continue
            cfid = cnode.get("fieldId") or cnode.get("sourceResourceId")
            ccode = self.field_map.get(str(cfid)) if cfid is not None else None
            if not ccode:
                self._error(
                    "missing_subtable_column_binding",
                    f"subtable column source fieldId {cfid!r} ({cnode.get('title')!r}) has no field code",
                    node_id=cnode.get("nodeId"), path=cnode.get("pathKey"), sourceResourceId=cfid,
                )
                continue
            if not self._check_code(ccode, node=cnode, what="subtable column"):
                continue
            if ccode in used_col_codes:
                self._error(
                    "duplicate_subtable_column_binding",
                    f"two source columns of subtable {sid!r} map to the same target column code {ccode!r}",
                    node_id=cnode.get("nodeId"), path=cnode.get("pathKey"), targetCode=ccode,
                )
                continue
            match = next(
                (tc for tc in target_cols if isinstance(tc, dict) and _as_id(tc.get("key")) == ccode),
                None,
            )
            if match is None:
                self._error(
                    "missing_target_subtable_column",
                    f"existing subtable widget {code!r} has no column with key {ccode!r}",
                    node_id=cnode.get("nodeId"), path=cnode.get("pathKey"), targetCode=ccode,
                )
                continue
            used_col_codes.add(ccode)
            self._map_node(
                cnode,
                target_kind="subtable_column",
                target_key=ccode,
                target_type=match.get("type"),
                target_keys=[ccode],
                target_row=None,
                target_col=cnode.get("columnIndex"),
                target_span=None,
                rule="subtable column binds by source fieldId to the parent 201 widget's existing columns[].key; it stays inside the subtable and never becomes a top-level layout row",
                extra={
                    "parentTargetKey": code,
                    "parentSourceNodeId": node["nodeId"],
                    "mappingBasis": "source fieldId",
                },
            )

        unmapped_cols = [
            _as_id(tc.get("key")) or "?" for tc in target_cols
            if isinstance(tc, dict) and _as_id(tc.get("key")) not in used_col_codes
        ]
        if unmapped_cols:
            self._warning(
                "unreferenced_subtable_columns",
                f"target subtable {code!r} has {len(unmapped_cols)} column(s) not mapped from this source layout; columns left untouched",
                targetCode=code, detail={"codes": unmapped_cols},
            )

        self.bound_targets[code] = node["nodeId"]
        self.widgets.append((code, merged))
        self._map_node(
            node,
            target_kind="subtable",
            target_key=code,
            target_type=SUBTABLE_TYPE,
            target_keys=[code],
            target_row=row_idx,
            target_col=col_idx,
            target_span=span,
            rule="subtable is one full-row type 201 control at its source position; existing columns preserved untouched; only options.span set",
            extra={
                "sourceSubTableId": sid,
                "sourceColumnCount": len(col_ids),
                "targetColumnCount": len(target_cols),
                "mergedField": "options.span",
            },
        )
        return merged

    # -- paragraphs ------------------------------------------------------
    def _emit_paragraph(self, node: Mapping[str, Any], *, span: int, row_idx: int, col_idx: int) -> dict[str, Any] | None:
        alert = _as_text(node.get("alertClass") or node.get("style") or "")
        placement = node.get("placement") or ("top_level" if node.get("depth") == 1 else "inline")
        title = _as_text(node.get("title"))
        plain = node.get("plainText") or ""
        display_text = node.get("displayText") or plain or title
        title_included = bool(node.get("titleIncludedInDisplay"))
        is_heading = placement == "top_level" and alert == "alert-success" and bool(str(display_text).strip())
        if not str(display_text).strip():
            self._warning(
                "empty_paragraph",
                f"Paragraph {node.get('sourceResourceId') or node.get('nodeId')} has no text; an empty description is still emitted so nothing is dropped",
                node_id=node["nodeId"], path=node.get("pathKey"),
            )

        if is_heading:
            key = self.allocator.next("gt")  # type: ignore[union-attr]
            text = _collapse_ws(str(display_text)) or _collapse_ws(title)
            widget = build_group_title_widget(key, text, span=span)
            self.widgets.append((key, widget))
            self._map_node(
                node,
                target_kind="group_title",
                target_key=key,
                target_type=GROUP_TITLE_TYPE,
                target_keys=[key],
                target_row=row_idx,
                target_col=col_idx,
                target_span=span,
                rule="standalone top-level alert-success Paragraph -> 200 Group Title (plain text, span 24, expandable=false, expand=true, followFormTheme=true); never bound to a business field",
                extra={
                    "sourceStyle": alert,
                    "placement": placement,
                    "sourceParagraphId": node.get("paragraphId"),
                    "titleIncludedInDisplay": title_included,
                    "semantic": {
                        "severity": "success",
                        "appliedColor": None,
                        "rationale": "top-level alert-success heading simplified to native Group Title; theme colours the title",
                    },
                },
            )
            return widget

        key = self.allocator.next("ds")  # type: ignore[union-attr]
        semantic = ALERT_SEMANTICS.get(alert) or {
            "severity": "default", "color": None, "rationale": "unknown or missing alert style; plain description",
        }
        color = semantic.get("color")
        # Mobile renders document wrappers as literal text. Use the already
        # sanitised visible content, escaped for the web HTML renderer.
        from html import escape
        document = escape(str(display_text), quote=False)
        if color:
            self._warning("description_style_plain", "Cross-client plain text retains content, omits alert colour", node_id=node["nodeId"])
        widget = build_description_widget(key, [document], span=span)
        self.widgets.append((key, widget))
        if placement == "inline":
            rule = (
                "inline Paragraph (inside a source column slot: alert-e-default labels and any non-top-level alert class) "
                "-> 202 Description kept in its original row/column with span equal to that column's allocated span; never bound to a business field"
            )
        else:
            rule = (
                "top-level Paragraph that is not a standalone alert-success heading -> 202 Description span 24; "
                "plain text shared by web and mobile; never bound to a business field"
            )
        self._map_node(
            node,
            target_kind="description",
            target_key=key,
            target_type=DESCRIPTION_TYPE,
            target_keys=[key],
            target_row=row_idx,
            target_col=col_idx,
            target_span=span,
            rule=rule,
            extra={
                "sourceStyle": alert,
                "placement": placement,
                "sourceParagraphId": node.get("paragraphId"),
                "titleIncludedInDisplay": title_included,
                "semantic": {
                    "severity": semantic.get("severity", "default"),
                    "appliedColor": color,
                    "styleApplied": bool(color),
                    "rationale": semantic.get("rationale", ""),
                },
            },
        )
        return widget

    # -- coverage --------------------------------------------------------
    def _coverage(self, attrs: Mapping[str, Any]) -> dict[str, Any]:
        nodes = [self.node_by_id[nid] for nid in sorted(self.node_by_id)]
        rows_nodes = [n for n in nodes if n["kind"] == "row"]
        col_nodes = [n for n in nodes if n["kind"] == "column"]
        field_nodes = [n for n in nodes if n["kind"] == "field"]
        top_fields = [n for n in field_nodes if n.get("layoutRole") != "subtable_column"]
        sub_cols = [n for n in field_nodes if n.get("layoutRole") == "subtable_column"]
        sub_nodes = [n for n in nodes if n["kind"] == "subtable"]
        para_nodes = [n for n in nodes if n["kind"] == "paragraph"]

        def mapped_entry(n: Mapping[str, Any]) -> dict[str, Any]:
            return self.node_mapping.get(n["nodeId"], {})

        def mapped_leaf(n: Mapping[str, Any], kinds: tuple[str, ...]) -> bool:
            e = mapped_entry(n)
            return e.get("targetKind") in kinds and bool(e.get("targetKey"))

        source = {
            "nodes": len(nodes),
            "rows": len(rows_nodes),
            "columns": len(col_nodes),
            "topLevelFields": len(top_fields),
            "subtableColumns": len(sub_cols),
            "dataFields": len(top_fields) + len(sub_cols),
            "subtables": len(sub_nodes),
            "paragraphs": len(para_nodes),
        }
        mapped = {
            "nodes": sum(1 for n in nodes if n["nodeId"] in self.node_mapping),
            "rows": sum(1 for n in rows_nodes if mapped_entry(n).get("targetKind") == "layout_row"),
            "columns": sum(1 for n in col_nodes if mapped_entry(n).get("targetKind") == "layout_column"),
            "topLevelFields": sum(1 for n in top_fields if mapped_leaf(n, ("data_field",))),
            "subtableColumns": sum(1 for n in sub_cols if mapped_leaf(n, ("subtable_column",))),
            "subtables": sum(1 for n in sub_nodes if mapped_leaf(n, ("subtable",))),
            "paragraphs": sum(1 for n in para_nodes if mapped_leaf(n, ("group_title", "description"))),
        }
        mapped["dataFields"] = mapped["topLevelFields"] + mapped["subtableColumns"]
        mapped["groupTitles"] = sum(1 for n in para_nodes if mapped_entry(n).get("targetKind") == "group_title")
        mapped["descriptions"] = sum(1 for n in para_nodes if mapped_entry(n).get("targetKind") == "description")
        mapped["inlineDescriptions"] = sum(
            1 for n in para_nodes
            if mapped_entry(n).get("targetKind") == "description" and n.get("placement") == "inline"
        )
        unmapped = {
            "nodes": [n["nodeId"] for n in nodes if n["nodeId"] not in self.node_mapping],
            "rows": [n["nodeId"] for n in rows_nodes if mapped_entry(n).get("targetKind") != "layout_row"],
            "columns": [n["nodeId"] for n in col_nodes if mapped_entry(n).get("targetKind") != "layout_column"],
            "topLevelFields": [n["nodeId"] for n in top_fields if not mapped_leaf(n, ("data_field",))],
            "subtableColumns": [n["nodeId"] for n in sub_cols if not mapped_leaf(n, ("subtable_column",))],
            "subtables": [n["nodeId"] for n in sub_nodes if not mapped_leaf(n, ("subtable",))],
            "paragraphs": [n["nodeId"] for n in para_nodes if not mapped_leaf(n, ("group_title", "description"))],
        }
        flat = [k for row in self.rows_keys for k in row]
        span_sums = [sum(s) for s in self.rows_spans]
        all_kinds_ok = all(mapped[k] == source[k] for k in ("nodes", "rows", "columns", "topLevelFields", "subtableColumns", "subtables", "paragraphs"))
        target = {
            "draftAttributes": len(attrs),
            "existingDataControlsUsed": sum(1 for k in attrs if k in self.existing),
            "generatedGroupTitles": mapped["groupTitles"],
            "generatedDescriptions": mapped["descriptions"],
            "generatedNonDataControls": mapped["groupTitles"] + mapped["descriptions"],
            "viewRows": len(self.rows_keys),
            "viewKeys": len(flat),
            "uniqueViewKeys": len(flat) == len(set(flat)),
            "allViewKeysInAttributes": all(k in attrs for k in flat),
            "allAttributesReferenced": set(attrs) == set(flat),
            "spanSums": span_sums,
            "minSpanSum": min(span_sums) if span_sums else 0,
            "maxSpanSum": max(span_sums) if span_sums else 0,
            "allSpansWithinGrid": all(0 < s <= GRID_COLUMNS for row in self.rows_spans for s in row),
            "allRowSumsWithinGrid": all(0 < s <= GRID_COLUMNS for s in span_sums),
            "multiColumnRows": sum(1 for r in self.rows_keys if len(r) > 1),
            "singleColumnRows": sum(1 for r in self.rows_keys if len(r) == 1),
            "unreferencedExistingControls": sorted(k for k in self.existing if k not in attrs),
        }
        expected_rows = source["rows"] + sum(
            1 for n in nodes
            if n["kind"] in ("field", "subtable", "paragraph") and n.get("depth") == 1
        )
        target["expectedViewRowsFromSource"] = expected_rows
        return {
            "ok": all_kinds_ok and not any(unmapped.values()),
            "source": source,
            "mapped": mapped,
            "unmapped": unmapped,
            "target": target,
            "paragraphs": {
                "source": source["paragraphs"],
                "groupTitles": [n["nodeId"] for n in para_nodes if mapped_entry(n).get("targetKind") == "group_title"],
                "descriptions": [n["nodeId"] for n in para_nodes if mapped_entry(n).get("targetKind") == "description"],
                "inlineDescriptions": [
                    n["nodeId"] for n in para_nodes
                    if mapped_entry(n).get("targetKind") == "description" and n.get("placement") == "inline"
                ],
                "topLevelGroupTitles": [
                    n["nodeId"] for n in para_nodes
                    if mapped_entry(n).get("targetKind") == "group_title" and n.get("placement") == "top_level"
                ],
            },
        }

    # -- entry point -----------------------------------------------------
    def run(self) -> dict[str, Any]:
        ir = self.ir
        if not isinstance(ir, Mapping) or ir.get("kind") != LAYOUT_IR_KIND:
            raise LayoutCompileError(
                f"layout_ir must be a {LAYOUT_IR_KIND!r} mapping produced by extract_source_layout",
                code="invalid_layout_ir",
                errors=[make_issue("invalid_layout_ir", "layout_ir is not a LayoutIR of kind eteams-form-layout-ir")],
            )
        src_validation = ir.get("validation") if isinstance(ir.get("validation"), Mapping) else {}
        src_errors = list(src_validation.get("errors") or [])
        if src_errors:
            first = src_errors[0].get("code") if isinstance(src_errors[0], Mapping) else "unknown"
            raise LayoutCompileError(
                f"source layout IR has {len(src_errors)} validation error(s) (first: {first}); refusing to compile",
                errors=src_errors, warnings=list(src_validation.get("warnings") or []),
                code="source_validation_failed",
            )
        self.warnings.extend(copy.deepcopy(list(src_validation.get("warnings") or [])))

        nodes = ir.get("nodes")
        if not isinstance(nodes, list) or not nodes:
            raise LayoutCompileError(
                "layout_ir.nodes must be a non-empty list", code="invalid_layout_ir",
                errors=[make_issue("invalid_layout_ir", "layout_ir.nodes must be a non-empty list")],
            )
        for idx, node in enumerate(nodes):
            if not isinstance(node, Mapping) or not node.get("nodeId"):
                raise LayoutCompileError(
                    f"layout_ir.nodes[{idx}] is not a node object", code="invalid_layout_ir",
                    errors=[make_issue("invalid_layout_ir", f"layout_ir.nodes[{idx}] is malformed")],
                )
            self.node_by_id[str(node["nodeId"])] = dict(node)
        root_id = _as_id(ir.get("rootNodeId")) or _as_id((ir.get("root") or {}).get("nodeId") if isinstance(ir.get("root"), Mapping) else None)
        if not root_id or root_id not in self.node_by_id:
            raise LayoutCompileError(
                "layout_ir has no resolvable root node", code="invalid_layout_ir",
                errors=[make_issue("invalid_layout_ir", "layout_ir.rootNodeId is missing from nodes")],
            )
        self.root_id = root_id
        if self.node_by_id[root_id].get("kind") != "root":
            raise LayoutCompileError(
                "layout_ir root node is not kind='root'", code="invalid_layout_ir",
                errors=[make_issue("invalid_layout_ir", "root node kind is not 'root'")],
            )

        used = set(self.existing) | set(self.field_map.values()) | set(self.sub_map.values())
        self.allocator = _KeyAllocator(self.model_code, used)
        self._compile_root()

        # --- assemble draftAttributesJson in draftViewJson order --------
        widget_by_key: dict[str, dict[str, Any]] = {}
        for key, widget in self.widgets:
            if key in widget_by_key:
                self._error("duplicate_view_key", f"target control key {key!r} emitted more than once")
                continue
            widget_by_key[key] = widget
        attrs: "OrderedDict[str, dict[str, Any]]" = OrderedDict()
        for row in self.rows_keys:
            for key in row:
                if key in attrs:
                    self._error("duplicate_view_key", f"target control key {key!r} appears in more than one row")
                    continue
                if key not in widget_by_key:
                    self._error("unplaced_widget_key", f"view references {key!r} but no widget was emitted")
                    continue
                attrs[key] = widget_by_key[key]
        stray = [k for k, _ in self.widgets if k not in attrs]
        if stray:
            self._error("unplaced_widget_key", f"emitted widget(s) {stray!r} are missing from draftViewJson")

        referenced = {k for row in self.rows_keys for k in row}
        unreferenced = sorted(k for k in self.existing if k not in referenced)
        if unreferenced:
            self._warning(
                "unreferenced_target_controls",
                f"{len(unreferenced)} supplied target data widget(s) are not referenced by the source layout and were not emitted",
                detail={"codes": unreferenced},
            )

        coverage = self._coverage(attrs)
        if self.errors:
            summary = "; ".join(
                f"{e.get('code')}" + (f"[{e.get('targetCode')}]" if e.get("targetCode") else "")
                for e in self.errors[:8]
            )
            more = f" (+{len(self.errors) - 8} more)" if len(self.errors) > 8 else ""
            raise LayoutCompileError(
                f"layout compile failed closed with {len(self.errors)} error(s): {summary}{more}",
                errors=self.errors, warnings=self.warnings, code=self.errors[0].get("code"),
            )

        draft_attributes_json = json.dumps(attrs, ensure_ascii=False, separators=(",", ":"))
        draft_view_json = json.dumps(self.rows_keys, ensure_ascii=False, separators=(",", ":"))
        row_meta = [
            {
                "rowIndex": i,
                "sourceNodeId": self.row_sources[i],
                "keys": list(keys),
                "spans": list(spans),
                "spanSum": sum(spans),
                "columnCount": len(keys),
            }
            for i, (keys, spans) in enumerate(zip(self.rows_keys, self.rows_spans))
        ]
        node_mapping = {nid: self.node_mapping[nid] for nid in sorted(self.node_mapping)}
        result: dict[str, Any] = {
            "schemaVersion": LAYOUT_TARGET_SCHEMA_VERSION,
            "kind": LAYOUT_TARGET_KIND,
            "generator": LAYOUT_TARGET_GENERATOR,
            "modelCode": self.model_code,
            "sourceFormId": ir.get("formId"),
            "sourceLayoutId": ir.get("layoutId"),
            "sourceFingerprintSha256": ir.get("fingerprintSha256"),
            "draftAttributes": dict(attrs),
            "draftView": [list(r) for r in self.rows_keys],
            "draftAttributesJson": draft_attributes_json,
            "draftViewJson": draft_view_json,
            "viewRowMeta": row_meta,
            "nodeMapping": node_mapping,
            "coverage": coverage,
            "validation": {"ok": True, "errors": [], "warnings": self.warnings},
            "fingerprintSha256": sha256_text(
                canonical_json(
                    {
                        "modelCode": self.model_code,
                        "draftAttributesJson": draft_attributes_json,
                        "draftViewJson": draft_view_json,
                    }
                )
            ),
        }
        return result


def compile_target_layout(
    layout_ir: Mapping[str, Any],
    *,
    model_code: str,
    field_code_by_source_id: Mapping[str, Any],
    target_field_controls: Mapping[str, Any] | Iterable[Mapping[str, Any]] | None = None,
    subtable_code_by_source_table_id: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compile a source LayoutIR into a CloudPivot draft layout (see module docs).

    ``layout_ir`` is the dict returned by :func:`extract_source_layout`.
    ``field_code_by_source_id`` maps **source fieldId (str)** -> target field
    code, including subtable column fieldIds.  ``target_field_controls`` is the
    existing target widget map (target code -> draftAttributesJson widget; a
    list of widgets with ``key`` is also accepted).  It is not mutated.
    ``subtable_code_by_source_table_id`` maps the source DataTable
    ``subFormId`` to the target 201 control code; if omitted the compiler falls
    back to ``field_code_by_source_id[subtable_id]``.

    Raises :class:`LayoutCompileError` (with ``.errors``) for any source
    validation error, unknown component, unrepresentable structure, missing
    binding, missing / mistyped target widget or invalid target code.  Never
    silently drops a node; returns deterministic output for equal inputs.
    """
    if not isinstance(model_code, str) or not MODEL_CODE_RE.fullmatch(model_code):
        raise LayoutCompileError(
            f"invalid model_code {model_code!r}: must match {MODEL_CODE_RE.pattern}",
            code="invalid_model_code",
            errors=[make_issue("invalid_model_code", f"invalid model_code {model_code!r}")],
        )
    if not isinstance(layout_ir, Mapping):
        raise LayoutCompileError(
            "layout_ir must be a mapping", code="invalid_layout_ir",
            errors=[make_issue("invalid_layout_ir", "layout_ir must be a mapping")],
        )
    compiler = _Compiler(
        layout_ir,
        model_code=model_code,
        field_code_by_source_id=field_code_by_source_id,
        target_field_controls=target_field_controls,
        subtable_code_by_source_table_id=subtable_code_by_source_table_id,
    )
    return compiler.run()


__all__ = [
    "DESCRIPTION_HEIGHT_BASE_PX",
    "DESCRIPTION_HEIGHT_CAP",
    "DESCRIPTION_HEIGHT_STEP_PX",
    "DESCRIPTION_HALF_UNITS_PER_SPAN",
    "DESCRIPTION_LINE_HEIGHT_PX",
    "DESCRIPTION_MIN_HEIGHT",
    "DESCRIPTION_SAFETY_MARGIN_PX",
    "DESCRIPTION_TYPE",
    "KEY_ABBREVIATIONS",
    "LAYOUT_TARGET_GENERATOR",
    "LAYOUT_TARGET_KIND",
    "LAYOUT_TARGET_SCHEMA_VERSION",
    "NON_DATA_TARGET_TYPES",
    "SUBTABLE_TYPE",
    "TARGET_CODE_MAX_LEN",
    "TARGET_CODE_RE",
    "allocate_row_spans",
    "build_description_widget",
    "build_group_title_widget",
    "compile_target_layout",
    "description_height_details",
    "estimate_description_height",
]
