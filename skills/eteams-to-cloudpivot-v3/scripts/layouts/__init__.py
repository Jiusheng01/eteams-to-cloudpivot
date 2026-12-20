"""Deterministic eteams form layout -> CloudPivot 8.6.51 draft layout.

This package is pure, offline and application-agnostic: it never reads files,
never calls the network or a platform, and contains no application IDs, field
names or field IDs.  Layout identity comes only from the source evidence;
data widgets bind by source ``fieldId`` through caller-supplied maps.

Exact public API
----------------
``extract_source_layout(preview_doc, fields_doc, *, known_field_components=None) -> dict``
    Parse the frozen eteams evidence for one form (``preview.json`` and
    ``fields.json``) into a deterministic ``LayoutIR`` dict:

    * ``kind == "eteams-form-layout-ir"``, ``schemaVersion == "1.0.0"``;
    * ``nodes``: flat pre-order list with stable ids ``n0000``...; every node
      has ``nodeId``, ``kind`` (root|row|column|field|subtable|paragraph|
      panel|unknown|unsupported), ``componentKey``, ``sourceResourceId``,
      ``parent``, ``order``, ``depth``, ``path``, ``pathKey``, ``title``,
      ``childIds`` and ``sourceAttributes``;
    * ``root``: the same nodes nested via ``children`` (plus ``rootNodeId``);
    * rows carry ``declaredColumnCount``, ``columnCount``, ``columnIds``,
      ``slotWeights``; columns carry ``columnIndex`` and ``slotWeight``;
    * Paragraph nodes carry ``title``, ``style``/``alertClass``, ``placement``
      (top_level|inline), sanitised ``html``, ``plainText``, ``displayHtml``,
      ``displayText``, ``severity``/``semanticColor``, ``isStandaloneHeading``,
      ``isInlineLabel`` and a ``sanitization`` report.  Visible
      ``displayText``/``displayHtml`` come from the sanitised content plain
      text; ``title`` is editor metadata and only a fallback for content-less
      Paragraphs (e.g. onboard title "描述文字" is never rendered when content
      exists; transfer "审批意见" is rendered once);
    * DataTable nodes carry ``subtableId``, ``columnIds``, ``columnCount`` and
      ``columns``; their column nodes are ``kind="field"`` with
      ``layoutRole="subtable_column"``;
    * fields carry ``fieldId`` and ``layoutRole`` (top_level|subtable_column);
    * ``counts``, ``inventory`` (incl. ``fieldsDoc.unplaced`` legacy records),
      ``validation`` ({status, ok, errors, warnings}) and
      ``fingerprintSha256``.

    Unknown components are kept as ``kind="unknown"`` (known structural but
    unsupported ones as ``kind="unsupported"``) with a validation error; the
    tree is never silently truncated.  Malformed documents raise
    :class:`LayoutExtractionError`.

``compile_target_layout(layout_ir, *, model_code, field_code_by_source_id, target_field_controls=None, subtable_code_by_source_table_id=None) -> dict``
    Compile a ``LayoutIR`` into a target draft layout:

    * ``draftAttributesJson`` (str) / ``draftAttributes`` (dict) -- existing
      target data widgets deep-copied and merged **only** ``options.span``
      (``key`` added only when absent); generated 200 Group Title and 202
      Description widgets for Paragraph nodes; a 202's ``styleInfo.height`` is
      derived from its sanitized visible content and span by
      :func:`estimate_description_height` (short one-liners stay at the native
      default 2; long/multi-block content grows in 56px steps; clamped to
      ``DESCRIPTION_HEIGHT_CAP=12``) so the native fixed-height 202 renderer
      never clips, while ``styleInfo.HeightType`` stays 1; subtable 201 widgets
      keep their ``columns`` untouched;
    * ``draftViewJson`` (str) / ``draftView`` (list[list[str]]) -- target
      rows with keys in source order; 24-grid spans;
    * ``viewRowMeta`` -- one entry per target row with source node id, keys,
      spans, spanSum;
    * ``nodeMapping`` -- source nodeId -> target mapping (targetKind,
      targetKey, targetType, targetSpan, targetRowIndex, targetColumnIndex,
      rule, semantic info for paragraphs, parentTargetKey for subtable
      columns);
    * ``coverage`` -- source vs mapped counts, unmapped node-id lists, target
      row/span checks; ``validation`` -- {ok, errors, warnings};
    * ``fingerprintSha256``.

    ``field_code_by_source_id``: source fieldId (str, includes subtable column
    fieldIds) -> target control code.  ``target_field_controls``: existing
    target widget map targetCode -> widget (or list of widgets with ``key``),
    e.g. the target baseline's ``draftAttributesJson`` parsed.  When omitted,
    any layout containing data controls fails closed with
    ``missing_target_control``.  ``subtable_code_by_source_table_id`` maps
    source DataTable ``subFormId`` -> target 201 code (falls back to
    ``field_code_by_source_id``).

    Anything unknown or unrepresentable raises :class:`LayoutCompileError`
    with structured ``.errors``; never a silent drop.

Helper exports: ``allocate_row_spans``, ``estimate_description_height``,
``description_height_details``, ``rich_text_blocks``,
``build_group_title_widget``, ``build_description_widget``, ``sanitize_rich_text``,
``apply_severity_style``, ``TARGET_CODE_RE``, ``DESCRIPTION_HEIGHT_CAP`` and
the error classes.
"""
from __future__ import annotations

from .errors import LayoutCompileError, LayoutError, LayoutExtractionError
from .html_sanitize import apply_severity_style, rich_text_blocks, sanitize_rich_text
from .source import (
    ALERT_SEMANTICS,
    GRID_COLUMNS,
    KNOWN_FIELD_COMPONENTS,
    LAYOUT_IR_KIND,
    LAYOUT_IR_SCHEMA_VERSION,
    UNSUPPORTED_STRUCTURAL_COMPONENTS,
    canonical_json,
    extract_source_layout,
    sha256_text,
)
from .target import (
    DESCRIPTION_HEIGHT_BASE_PX,
    DESCRIPTION_HEIGHT_CAP,
    DESCRIPTION_HEIGHT_STEP_PX,
    DESCRIPTION_LINE_HEIGHT_PX,
    DESCRIPTION_MIN_HEIGHT,
    DESCRIPTION_TYPE,
    GROUP_TITLE_TYPE,
    LAYOUT_TARGET_KIND,
    LAYOUT_TARGET_SCHEMA_VERSION,
    SUBTABLE_TYPE,
    TARGET_CODE_MAX_LEN,
    TARGET_CODE_RE,
    allocate_row_spans,
    build_description_widget,
    build_group_title_widget,
    compile_target_layout,
    description_height_details,
    estimate_description_height,
)

__all__ = [
    "ALERT_SEMANTICS",
    "DESCRIPTION_HEIGHT_BASE_PX",
    "DESCRIPTION_HEIGHT_CAP",
    "DESCRIPTION_HEIGHT_STEP_PX",
    "DESCRIPTION_LINE_HEIGHT_PX",
    "DESCRIPTION_MIN_HEIGHT",
    "DESCRIPTION_TYPE",
    "GRID_COLUMNS",
    "GROUP_TITLE_TYPE",
    "KNOWN_FIELD_COMPONENTS",
    "LAYOUT_IR_KIND",
    "LAYOUT_IR_SCHEMA_VERSION",
    "LAYOUT_TARGET_KIND",
    "LAYOUT_TARGET_SCHEMA_VERSION",
    "LayoutCompileError",
    "LayoutError",
    "LayoutExtractionError",
    "SUBTABLE_TYPE",
    "TARGET_CODE_MAX_LEN",
    "TARGET_CODE_RE",
    "UNSUPPORTED_STRUCTURAL_COMPONENTS",
    "allocate_row_spans",
    "apply_severity_style",
    "build_description_widget",
    "build_group_title_widget",
    "canonical_json",
    "compile_target_layout",
    "description_height_details",
    "estimate_description_height",
    "extract_source_layout",
    "rich_text_blocks",
    "sanitize_rich_text",
    "sha256_text",
]
