"""Source layout extraction for eteams form definitions.

``extract_source_layout`` turns the two frozen read-only evidence documents of
one eteams form (``preview.json`` and ``fields.json``) into a deterministic,
self-describing :class:`LayoutIR` dictionary.  It never touches the network or
the filesystem and never depends on field names or application IDs.

Source structure understood
---------------------------
``preview.formLayout.layoutDetail`` is a JSON string (or object) whose root is a
vertical ``ColumnPanel`` stack::

    ColumnPanel (root, size "1")
      ├─ ColumnPanel (row, size "N")          -> n ColumnPanel column slots
      │    ├─ ColumnPanel (slot, size "1")    -> controls in that column
      │    └─ ...
      ├─ Paragraph / DataTable / field        -> full-width block
      └─ ...

* Every ``ColumnPanel`` directly under the root is a **row**; its children are
  **column** slots.  ``row.size`` is the declared column count; a slot's
  ``size`` is its relative width weight (normally 1).
* ``Paragraph`` is a non-data leaf (``alert-success`` / ``alert-info`` /
  ``alert-warning`` / ``alert-danger`` / ``alert-e-default``).  Its title and
  HTML content are normalised, sanitised and kept as text + safe HTML.
  **Visible text derivation**: the sanitised content plain text is the visible
  business text.  The Paragraph ``title`` is editor metadata (e.g. the generic
  "描述文字" placeholder) and is *not* rendered when the content has any text;
  it is only a fallback for a content-less Paragraph.  Builders that need the
  visible text use ``displayText`` / ``displayHtml`` / ``groupTitle``.
* ``DataTable`` is a **subtable** leaf; its children are subtable columns.
  Column nodes are normalised with ``layoutRole="subtable_column"`` and never
  appear as top-level layout rows.
* Any other known field component is a **field** leaf bound by ``fieldId``.
* Unknown component keys become ``kind="unknown"`` nodes with a validation
  error; known-but-unsupported structural components become ``kind="unsupported"``
  nodes.  Neither is dropped, and both make the layout fail closed at compile.

Node kinds
----------
``root`` | ``row`` | ``column`` | ``field`` | ``subtable`` | ``paragraph`` |
``panel`` (a ColumnPanel nested deeper than a column slot) | ``unknown`` |
``unsupported``.

The IR is deterministic: stable DFS node ids (``n0000``...), array order is
authoritative for layout order (raw ``index``/``order`` are preserved as
``sourceIndex`` / ``sourceOrder`` only), no timestamps, and a SHA-256
fingerprint over the canonical tree.  Chapters of validation issues are
recorded, never silently discarded: duplicate ids, unknown components,
column-count mismatches, or leaf nodes carrying children are errors; fields
present only in ``fields.json`` (legacy / unplaced records) and mismatched
doc kind are warnings plus explicit inventory lists.
"""
from __future__ import annotations

import copy
import hashlib
import html
import json
import math
import re
from collections import Counter
from typing import Any, Iterable, Mapping

from .errors import LayoutExtractionError, make_issue
from .html_sanitize import sanitize_rich_text

LAYOUT_IR_SCHEMA_VERSION = "1.0.0"
LAYOUT_IR_KIND = "eteams-form-layout-ir"
LAYOUT_IR_GENERATOR = "eteams_to_cloudpivot.layouts"
GRID_COLUMNS = 24
MAX_DEPTH = 64

#: Component keys that are structural and handled here.
ROOT_COMPONENT = "ColumnPanel"
PARAGRAPH_COMPONENT = "Paragraph"
SUBTABLE_COMPONENT = "DataTable"

#: Leaf field components observed in the frozen eteams form evidence (plus the
#: legacy aliases).  A component key outside this set is *unknown* and fails
#: closed.  Callers may pass ``known_field_components`` to extend the set for a
#: newer eteams release; the set is deliberately data, not application logic.
KNOWN_FIELD_COMPONENTS = frozenset(
    {
        "Text", "TextArea", "Select", "SelectMultiple", "RadioBox", "CheckBox",
        "NumberComponent", "Number", "Money", "DateComponent", "Date",
        "TimeComponent", "Time", "DateInterval", "FileComponent",
        "ImageComponent", "Image", "SignatureComponent", "Sign", "Mobile",
        "Phone", "Email", "IDCard", "SerialNumber", "ComboSelect",
        "Employee", "Department", "PositionComponent", "FormComponent",
        "CustomerComponent", "ContactComponent", "ProgressBar", "Document",
        "EinvoiceComponent", "AttendComponent", "ODocReceiveComponent",
    }
)

#: Known eteams components that are structural / decorative but have no
#: supported target layout representation here.  They are captured as
#: ``kind="unsupported"`` with an error instead of being treated as fields.
UNSUPPORTED_STRUCTURAL_COMPONENTS = frozenset(
    {
        "TabControl", "TbLayout", "Fold", "Monitor", "DataSource",
        "DividingLine", "Workflow", "SubTableControl",
    }
)

#: Source alert style -> semantic presentation.  Colours are applied to the
#: compiled 202 Description HTML (only where the sanitized source does not set
#: its own ``color``); the source style itself is always preserved in the IR.
ALERT_SEMANTICS: dict[str, dict[str, Any]] = {
    "alert-danger": {"severity": "danger", "color": "#c5221f", "rationale": "red foreground for error/warning notice"},
    "alert-warning": {"severity": "warning", "color": "#b06000", "rationale": "amber foreground for warning caption"},
    "alert-info": {"severity": "info", "color": "#1a73e8", "rationale": "blue foreground for informational caption"},
    "alert-success": {"severity": "success", "color": "#188038", "rationale": "green foreground preserved for inline success caption; top-level alert-success becomes a 200 Group Title"},
    "alert-e-default": {"severity": "default", "color": None, "rationale": "default inline label; no semantic colour"},
}


# ---------------------------------------------------------------------------
# small deterministic helpers
# ---------------------------------------------------------------------------
def canonical_json(value: Any) -> str:
    """Canonical compact JSON used for hashing / deterministic comparisons."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _as_id(value: Any) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return str(int(value)) if float(value).is_integer() else str(value)
    text = str(value).strip()
    return text or None


def _clean_title(value: Any) -> str:
    if value is None:
        return ""
    text = html.unescape(str(value))
    text = text.replace("\u00a0", " ").replace("\u3000", " ")
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _path_key(path: Iterable[int]) -> str:
    joined = ".".join(str(p) for p in path)
    return joined or "root"


def _int_or_none(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    text = str(value).strip()
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    return None


def _slot_weight(value: Any) -> tuple[float, bool]:
    """Return ``(weight, explicit)`` for a column slot's ``size`` attribute."""
    if value is None or isinstance(value, bool):
        return 1.0, False
    if isinstance(value, (int, float)):
        if value > 0:
            return float(value), True
        return 1.0, False
    text = str(value).strip()
    try:
        parsed = float(text)
    except ValueError:
        return 1.0, False
    if not math.isfinite(parsed) or parsed <= 0:
        return 1.0, False
    return parsed, True


def _source_attributes(raw: Mapping[str, Any], *, drop_content: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if key == "layoutDetail" and isinstance(value, list):
            # Children are represented as first-class nodes; keep any non-list
            # value (malformed evidence) in the attributes copy.
            continue
        if drop_content and key == "content":
            continue
        try:
            out[key] = copy.deepcopy(value)
        except Exception:  # pragma: no cover - defensive for exotic inputs
            out[key] = value
    return out


class _Extractor:
    def __init__(
        self,
        preview_doc: Mapping[str, Any],
        fields_doc: Mapping[str, Any],
        *,
        known_field_components: Iterable[str] | None = None,
    ) -> None:
        self.preview_doc = preview_doc
        self.fields_doc = fields_doc
        self.known_fields = (
            frozenset(known_field_components)
            if known_field_components is not None
            else KNOWN_FIELD_COMPONENTS
        )
        self.errors: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []
        self.nodes: list[dict[str, Any]] = []
        self.node_by_id: dict[str, dict[str, Any]] = {}
        self._used_field_ids: set[str] = set()
        self._used_paragraph_ids: set[str] = set()
        self._used_subtable_ids: set[str] = set()
        self.form_id: str | None = None
        self.layout_id: str | None = None
        self.layout_type: str = ""
        self.form_name: str = ""
        self._unplaced: list[dict[str, Any]] = []
        self._absent_from_doc: list[str] = []
        self._doc_entry_count = 0
        self._doc_kind_counts: dict[str, int] = {"field": 0, "paragraph": 0, "subtable": 0}

    # -- issues ----------------------------------------------------------
    def _error(self, code: str, message: str, **kw: Any) -> None:
        self.errors.append(make_issue(code, message, severity="error", **kw))

    def _warning(self, code: str, message: str, **kw: Any) -> None:
        self.warnings.append(make_issue(code, message, severity="warning", **kw))

    # -- node helpers ----------------------------------------------------
    def _new_node(
        self,
        raw: Mapping[str, Any] | None,
        *,
        kind: str,
        parent: str | None,
        depth: int,
        order: int,
        path: list[int],
        component_key: Any,
        source_resource_id: str | None,
        title: str = "",
        source_attributes: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        node_id = f"n{len(self.nodes):04d}"
        node: dict[str, Any] = {
            "nodeId": node_id,
            "kind": kind,
            "componentKey": component_key,
            "sourceResourceId": source_resource_id,
            "parent": parent,
            "order": order,
            "depth": depth,
            "path": list(path),
            "pathKey": _path_key(path),
            "title": title,
            "childIds": [],
            "sourceIndex": None if raw is None else raw.get("index"),
            "sourceOrder": None if raw is None else raw.get("order"),
            "sourceSize": None if raw is None else raw.get("size"),
            "sourceAttributes": copy.deepcopy(source_attributes) if source_attributes is not None else {},
        }
        self.nodes.append(node)
        self.node_by_id[node_id] = node
        if parent is not None:
            self.node_by_id[parent]["childIds"].append(node_id)
        return node

    # -- traversal -------------------------------------------------------
    def _traverse(
        self,
        raw: Any,
        *,
        parent_id: str,
        parent_kind: str,
        depth: int,
        order: int,
        path: list[int],
        subtable_id: str | None = None,
        subtable_column_index: int | None = None,
    ) -> str:
        if depth > MAX_DEPTH:
            node = self._new_node(
                raw if isinstance(raw, Mapping) else None,
                kind="unknown", parent=parent_id, depth=depth, order=order, path=path,
                component_key=None, source_resource_id=None,
            )
            self._error(
                "max_depth_exceeded",
                f"layout nesting exceeds {MAX_DEPTH} levels; node kept as unknown and not traversed",
                node_id=node["nodeId"], path=node["pathKey"],
            )
            return node["nodeId"]

        if not isinstance(raw, dict):
            node = self._new_node(
                None, kind="unknown", parent=parent_id, depth=depth, order=order,
                path=path, component_key=None, source_resource_id=None,
            )
            node["sourceAttributes"] = {"_nonObjectNode": repr(raw)[:500]}
            self._error(
                "malformed_child_node",
                f"layout child at {_path_key(path)} is {type(raw).__name__}, not an object",
                node_id=node["nodeId"], path=node["pathKey"],
            )
            return node["nodeId"]

        raw_ck = raw.get("componentKey")
        ck = raw_ck.strip() if isinstance(raw_ck, str) else raw_ck

        if ck == PARAGRAPH_COMPONENT:
            return self._traverse_paragraph(
                raw, parent_id=parent_id, parent_kind=parent_kind, depth=depth,
                order=order, path=path, subtable_id=subtable_id,
            )["nodeId"]
        if ck == SUBTABLE_COMPONENT:
            return self._traverse_subtable(
                raw, parent_id=parent_id, depth=depth, order=order, path=path,
                subtable_id=subtable_id,
            )["nodeId"]
        if ck == ROOT_COMPONENT:
            return self._traverse_columnpanel(
                raw, parent_id=parent_id, parent_kind=parent_kind, depth=depth,
                order=order, path=path, subtable_id=subtable_id,
            )["nodeId"]
        if ck in self.known_fields:
            return self._traverse_field(
                raw, ck, parent_id=parent_id, parent_kind=parent_kind, depth=depth,
                order=order, path=path, subtable_id=subtable_id,
                subtable_column_index=subtable_column_index,
            )["nodeId"]
        if ck in UNSUPPORTED_STRUCTURAL_COMPONENTS:
            return self._traverse_container_unknown(
                raw, parent_id=parent_id, parent_kind=parent_kind, depth=depth,
                order=order, path=path, subtable_id=subtable_id,
                kind="unsupported",
                code="unsupported_component",
                message=f"structural component {ck!r} has no supported target layout representation",
                component_key=ck,
            )
        code = "missing_component_key" if not ck else "unknown_component"
        message = (
            f"layout node at {_path_key(path)} has no componentKey"
            if not ck
            else f"unknown layout component {ck!r}; no silent drop: node kept and compile will fail closed"
        )
        return self._traverse_container_unknown(
            raw, parent_id=parent_id, parent_kind=parent_kind, depth=depth,
            order=order, path=path, subtable_id=subtable_id,
            kind="unknown", code=code, message=message, component_key=ck,
        )

    def _traverse_container_unknown(
        self,
        raw: dict[str, Any],
        *,
        parent_id: str,
        parent_kind: str,
        depth: int,
        order: int,
        path: list[int],
        subtable_id: str | None,
        kind: str,
        code: str,
        message: str,
        component_key: Any,
    ) -> str:
        node = self._new_node(
            raw, kind=kind, parent=parent_id, depth=depth, order=order, path=path,
            component_key=component_key, source_resource_id=None,
            source_attributes=_source_attributes(raw),
        )
        self._error(code, message, node_id=node["nodeId"], path=node["pathKey"])
        children = raw.get("layoutDetail")
        if isinstance(children, list):
            for i, child in enumerate(children):
                self._traverse(
                    child, parent_id=node["nodeId"], parent_kind="unknown",
                    depth=depth + 1, order=i, path=path + [i],
                    subtable_id=subtable_id,
                )
        elif children not in (None, []):
            self._error(
                "malformed_children", f"layoutDetail of {node['pathKey']} is not an array",
                node_id=node["nodeId"], path=node["pathKey"],
            )
        return node["nodeId"]

    def _traverse_paragraph(
        self,
        raw: dict[str, Any],
        *,
        parent_id: str,
        parent_kind: str,
        depth: int,
        order: int,
        path: list[int],
        subtable_id: str | None,
    ) -> dict[str, Any]:
        field_id = _as_id(raw.get("fieldId"))
        title = _clean_title(raw.get("title"))
        raw_content = raw.get("content")
        raw_html = raw_content if isinstance(raw_content, str) else ("" if raw_content is None else str(raw_content))
        sanitized = sanitize_rich_text(raw_html)
        alert = raw.get("style")
        alert = alert.strip() if isinstance(alert, str) else ("" if alert is None else str(alert))
        placement = "top_level" if parent_kind == "root" else "inline"

        plain = sanitized["plainText"]
        # Visible text = source content.  The Paragraph title is editor metadata
        # (onboard uses the generic placeholder "描述文字"); it must NOT be
        # prepended to real content.  Use the title only as a fallback when the
        # content is empty (and never duplicate it when it equals the content).
        if plain:
            display_text = plain
            display_html = sanitized["html"]
            title_included = False
        elif title:
            display_text = title
            display_html = f"<p><strong>{html.escape(title, quote=False)}</strong></p>"
            title_included = True
        else:
            display_text = ""
            display_html = sanitized["html"]
            title_included = False

        semantic = ALERT_SEMANTICS.get(alert)
        if semantic is None:
            semantic = {"severity": "default", "color": None, "rationale": "unknown or missing alert style; plain safe description"}
            if alert:
                self._warning(
                    "unknown_paragraph_style",
                    f"Paragraph {field_id or '?'} has unrecognised style {alert!r}; treated as plain description",
                    path=_path_key(path), source_resource_id=field_id,
                )
            else:
                self._warning(
                    "paragraph_style_missing",
                    f"Paragraph {field_id or '?'} has no style; treated as plain description",
                    path=_path_key(path), source_resource_id=field_id,
                )

        node = self._new_node(
            raw, kind="paragraph", parent=parent_id, depth=depth, order=order,
            path=path, component_key=PARAGRAPH_COMPONENT,
            source_resource_id=field_id, title=title,
            source_attributes=_source_attributes(raw, drop_content=True),
        )
        node.update(
            {
                "paragraphId": field_id,
                "fieldId": field_id,
                "style": alert,
                "alertClass": alert,
                "placement": placement,
                "html": sanitized["html"],
                "plainText": plain,
                "displayText": display_text,
                "displayHtml": display_html,
                "groupTitle": _collapse_ws(display_text),
                "severity": semantic["severity"],
                "semanticColor": semantic["color"],
                "semanticRationale": semantic["rationale"],
                "isStandaloneHeading": placement == "top_level" and alert == "alert-success" and bool(display_text.strip()),
                "isInlineLabel": placement == "inline",
                "titleIncludedInDisplay": title_included,
                "sourceHtmlSha256": sha256_text(raw_html),
                "sourceHtmlLength": len(raw_html),
                "sanitization": {
                    "changed": sanitized["changed"],
                    "removedTags": sanitized["removedTags"],
                    "droppedTags": sanitized["droppedTags"],
                    "removedAttributes": sanitized["removedAttributes"],
                    "removedStyleDeclarations": sanitized["removedStyleDeclarations"],
                    "droppedElements": sanitized["droppedElements"],
                    "removedUrls": sanitized["removedUrls"],
                    "commentsRemoved": sanitized["commentsRemoved"],
                },
            }
        )

        if field_id is None:
            self._warning("missing_paragraph_id", f"Paragraph at {node['pathKey']} has no fieldId",
                node_id=node["nodeId"], path=node["pathKey"],
            )
        elif field_id in self._used_paragraph_ids:
            self._error(
                "duplicate_paragraph_id", f"Paragraph fieldId {field_id} appears more than once",
                node_id=node["nodeId"], path=node["pathKey"], source_resource_id=field_id,
            )
        else:
            self._used_paragraph_ids.add(field_id)

        extra_children = raw.get("layoutDetail")
        if isinstance(extra_children, list) and extra_children:
            self._error(
                "leaf_has_children",
                f"Paragraph at {node['pathKey']} unexpectedly carries {len(extra_children)} child node(s)",
                node_id=node["nodeId"], path=node["pathKey"], source_resource_id=field_id,
                detail={"childCount": len(extra_children)},
            )
            # No silent drop: traverse the unexpected children too even though
            # the source error already makes compile refuse this layout.
            for i, child in enumerate(extra_children):
                self._traverse(
                    child, parent_id=node["nodeId"], parent_kind="leaf",
                    depth=depth + 1, order=i, path=path + [i], subtable_id=subtable_id,
                )
        if raw.get("jsCode"):
            self._warning(
                "custom_code_not_migrated", f"Paragraph {field_id or '?'} carries jsCode; code is not migrated",
                node_id=node["nodeId"], path=node["pathKey"], source_resource_id=field_id,
            )
        return node

    def _traverse_field(
        self,
        raw: dict[str, Any],
        ck: str,
        *,
        parent_id: str,
        parent_kind: str,
        depth: int,
        order: int,
        path: list[int],
        subtable_id: str | None,
        subtable_column_index: int | None,
    ) -> dict[str, Any]:
        field_id = _as_id(raw.get("fieldId"))
        title = _clean_title(raw.get("title"))
        role = "subtable_column" if subtable_id is not None else "top_level"
        node = self._new_node(
            raw, kind="field", parent=parent_id, depth=depth, order=order, path=path,
            component_key=ck, source_resource_id=field_id, title=title,
            source_attributes=_source_attributes(raw),
        )
        node.update(
            {
                "fieldId": field_id,
                "layoutRole": role,
                "isSubtableColumn": role == "subtable_column",
            }
        )
        if subtable_column_index is not None:
            node["columnIndex"] = subtable_column_index
        if subtable_id is not None:
            node["subTableId"] = subtable_id
            raw_sub = _as_id(raw.get("subFormId"))
            if raw_sub is not None and raw_sub != subtable_id:
                self._error(
                    "subtable_column_parent_mismatch",
                    f"column {field_id or '?'} declares subFormId {raw_sub} but sits under subtable {subtable_id}",
                    node_id=node["nodeId"], path=node["pathKey"], source_resource_id=field_id,
                )

        if field_id is None:
            self._error(
                "missing_field_id", f"{ck} control at {node['pathKey']} has no fieldId",
                node_id=node["nodeId"], path=node["pathKey"],
            )
        elif field_id in self._used_field_ids:
            self._error(
                "duplicate_field_id", f"fieldId {field_id} appears more than once in the layout",
                node_id=node["nodeId"], path=node["pathKey"], source_resource_id=field_id,
            )
        else:
            self._used_field_ids.add(field_id)

        extra_children = raw.get("layoutDetail")
        if isinstance(extra_children, list) and extra_children:
            self._error(
                "leaf_has_children",
                f"field control {ck} at {node['pathKey']} unexpectedly carries {len(extra_children)} child node(s)",
                node_id=node["nodeId"], path=node["pathKey"], source_resource_id=field_id,
                detail={"childCount": len(extra_children)},
            )
            # No silent drop: traverse the unexpected children too even though
            # the source error already makes compile refuse this layout.
            for i, child in enumerate(extra_children):
                self._traverse(
                    child, parent_id=node["nodeId"], parent_kind="leaf",
                    depth=depth + 1, order=i, path=path + [i], subtable_id=subtable_id,
                )
        if raw.get("jsCode"):
            self._warning(
                "custom_code_not_migrated", f"field {field_id or '?'} carries jsCode; code is not migrated",
                node_id=node["nodeId"], path=node["pathKey"], source_resource_id=field_id,
            )
        return node

    def _traverse_subtable(
        self,
        raw: dict[str, Any],
        *,
        parent_id: str,
        depth: int,
        order: int,
        path: list[int],
        subtable_id: str | None,
    ) -> dict[str, Any]:
        sub_id = _as_id(raw.get("subFormId")) or _as_id(raw.get("fieldId"))
        node = self._new_node(
            raw, kind="subtable", parent=parent_id, depth=depth, order=order,
            path=path, component_key=SUBTABLE_COMPONENT,
            source_resource_id=sub_id, title=_clean_title(raw.get("title")),
            source_attributes=_source_attributes(raw),
        )
        node.update(
            {
                "subtableId": sub_id,
                "subFormId": sub_id,
                "fieldId": _as_id(raw.get("fieldId")),
                "columnIds": [],
                "columnCount": 0,
                "columns": [],
            }
        )
        if sub_id is None:
            self._error(
                "missing_subtable_id", f"DataTable at {node['pathKey']} has no subFormId/fieldId",
                node_id=node["nodeId"], path=node["pathKey"],
            )
        elif sub_id in self._used_subtable_ids:
            self._error(
                "duplicate_subtable_id", f"subtable id {sub_id} appears more than once",
                node_id=node["nodeId"], path=node["pathKey"], source_resource_id=sub_id,
            )
        else:
            self._used_subtable_ids.add(sub_id)

        children = raw.get("layoutDetail")
        if children is None:
            children = []
        if not isinstance(children, list):
            self._error(
                "malformed_children", f"DataTable at {node['pathKey']} has non-array layoutDetail",
                node_id=node["nodeId"], path=node["pathKey"], source_resource_id=sub_id,
            )
            children = []

        for i, child in enumerate(children):
            cid = self._traverse(
                child, parent_id=node["nodeId"], parent_kind="subtable",
                depth=depth + 1, order=i, path=path + [i],
                subtable_id=sub_id, subtable_column_index=i,
            )
            cnode = self.node_by_id[cid]
            if cnode["kind"] == "field" and cnode.get("layoutRole") == "subtable_column":
                node["columnIds"].append(cid)
                node["columns"].append(
                    {
                        "nodeId": cid,
                        "sourceFieldId": cnode.get("fieldId"),
                        "title": cnode.get("title", ""),
                        "componentKey": cnode.get("componentKey"),
                        "columnIndex": cnode.get("columnIndex", i),
                    }
                )
            elif not any(
                e.get("nodeId") == cid and e.get("severity") == "error" for e in self.errors
            ):
                self._error(
                    "unsupported_subtable_child",
                    f"DataTable column {i} at {cnode['pathKey']} is a {cnode['kind']} node, not a field",
                    node_id=cid, path=cnode["pathKey"], source_resource_id=cnode.get("sourceResourceId"),
                )

        node["columnCount"] = len(node["columnIds"])
        if node["columnCount"] == 0:
            self._warning(
                "subtable_has_no_columns", f"DataTable {sub_id or '?'} exposes no column field nodes",
                node_id=node["nodeId"], path=node["pathKey"], source_resource_id=sub_id,
            )
        return node

    def _traverse_columnpanel(
        self,
        raw: dict[str, Any],
        *,
        parent_id: str,
        parent_kind: str,
        depth: int,
        order: int,
        path: list[int],
        subtable_id: str | None,
    ) -> dict[str, Any]:
        if parent_kind == "root":
            kind = "row"
        elif parent_kind == "row":
            kind = "column"
        else:
            kind = "panel"
        node = self._new_node(
            raw, kind=kind, parent=parent_id, depth=depth, order=order, path=path,
            component_key=ROOT_COMPONENT, source_resource_id=None,
            title=_clean_title(raw.get("title")), source_attributes=_source_attributes(raw),
        )
        if kind == "row":
            declared = _int_or_none(raw.get("size"))
            node["declaredColumnCount"] = declared
            if declared is None:
                self._warning(
                    "row_size_missing_or_invalid",
                    f"row at {node['pathKey']} has non-numeric size {raw.get('size')!r}; column count inferred from slot count",
                    node_id=node["nodeId"], path=node["pathKey"],
                )
        elif kind == "column":
            weight, explicit = _slot_weight(raw.get("size"))
            node["slotWeight"] = weight
            node["weightExplicit"] = explicit
            node["columnIndex"] = order

        children = raw.get("layoutDetail")
        if children is None:
            children = []
        if not isinstance(children, list):
            self._error(
                "malformed_children", f"ColumnPanel at {node['pathKey']} has non-array layoutDetail",
                node_id=node["nodeId"], path=node["pathKey"],
            )
            children = []

        for i, child in enumerate(children):
            self._traverse(
                child, parent_id=node["nodeId"], parent_kind=kind, depth=depth + 1,
                order=i, path=path + [i], subtable_id=subtable_id,
            )

        if kind == "row":
            col_ids = [cid for cid in node["childIds"] if self.node_by_id[cid]["kind"] == "column"]
            non_cols = [cid for cid in node["childIds"] if self.node_by_id[cid]["kind"] != "column"]
            declared = node.get("declaredColumnCount")
            actual = len(col_ids)
            column_count = declared if (declared is not None and declared > 0) else actual
            node["columnCount"] = column_count
            node["actualColumnCount"] = actual
            node["columnIds"] = col_ids
            node["slotWeights"] = [self.node_by_id[cid].get("slotWeight", 1.0) for cid in col_ids]
            weight_sum = sum(node["slotWeights"])
            node["columnWidthRatios"] = (
                [round(w / weight_sum, 6) for w in node["slotWeights"]] if weight_sum > 0 else []
            )
            if non_cols:
                self._error(
                    "row_child_not_column",
                    f"row at {node['pathKey']} has {len(non_cols)} child node(s) that are not column slots",
                    node_id=node["nodeId"], path=node["pathKey"],
                    detail={"nonColumnChildIds": non_cols},
                )
            if actual == 0:
                self._error(
                    "empty_row", f"row at {node['pathKey']} has no column slots",
                    node_id=node["nodeId"], path=node["pathKey"],
                )
            if declared is not None and declared != actual:
                self._error(
                    "column_count_mismatch",
                    f"row at {node['pathKey']} declares size {declared} but has {actual} column slot(s)",
                    node_id=node["nodeId"], path=node["pathKey"],
                    detail={"declaredColumnCount": declared, "actualColumnCount": actual},
                )
            if declared is not None and declared > GRID_COLUMNS:
                self._error(
                    "column_count_exceeds_grid",
                    f"row at {node['pathKey']} declares {declared} columns, more than the {GRID_COLUMNS}-column target grid",
                    node_id=node["nodeId"], path=node["pathKey"],
                )
        return node

    # -- fields.json cross-check ----------------------------------------
    def _check_fields_doc(self) -> None:
        doc = self.fields_doc
        entries = doc.get("fieldLayoutList")
        doc_form_id = _as_id(doc.get("formId"))
        if self.form_id and doc_form_id and self.form_id != doc_form_id:
            self._error(
                "form_id_mismatch",
                f"preview.formId {self.form_id} differs from fields.formId {doc_form_id}",
                detail={"previewFormId": self.form_id, "fieldsFormId": doc_form_id},
            )

        placed_ids = {
            n["sourceResourceId"]
            for n in self.nodes
            if n["kind"] in ("field", "paragraph", "subtable") and n.get("sourceResourceId")
        }
        doc_by_id: dict[str, dict[str, Any]] = {}
        kind_counts = {"field": 0, "paragraph": 0, "subtable": 0}
        layout_id_mismatch = 0
        for idx, entry in enumerate(entries):
            if not isinstance(entry, dict):
                self._error(
                    "invalid_fields_doc_entry",
                    f"fields.fieldLayoutList[{idx}] is {type(entry).__name__}, not an object",
                )
                continue
            fid = _as_id(entry.get("fieldId"))
            if fid is None:
                self._error(
                    "fields_doc_entry_missing_field_id",
                    f"fields.fieldLayoutList[{idx}] has no fieldId",
                )
                continue
            raw_ld = entry.get("layoutDetail")
            ld: Any = raw_ld
            if isinstance(raw_ld, str):
                try:
                    ld = json.loads(raw_ld)
                except Exception:
                    self._error(
                        "invalid_fields_doc_layout_detail",
                        f"fields.fieldLayoutList[{idx}] layoutDetail is not valid JSON",
                    )
                    ld = {}
            if not isinstance(ld, dict):
                ld = {}
            ck = ld.get("componentKey")
            field_type = entry.get("fieldType")
            if ck == PARAGRAPH_COMPONENT or field_type == "panel":
                kind = "paragraph"
            elif ck == SUBTABLE_COMPONENT or field_type == "subform":
                kind = "subtable"
            else:
                kind = "field"
            rec = {
                "fieldId": fid,
                "title": _clean_title(ld.get("title")),
                "componentKey": ck,
                "fieldType": field_type,
                "kind": kind,
                "parentId": _as_id(entry.get("parentId")),
                "layoutId": _as_id(entry.get("layoutId")),
            }
            if fid in doc_by_id:
                self._error(
                    "duplicate_fields_doc_id",
                    f"fields.fieldLayoutList contains fieldId {fid} more than once",
                    source_resource_id=fid,
                )
                continue
            doc_by_id[fid] = rec
            kind_counts[kind] += 1
            rec_layout_id = rec["layoutId"]
            if rec_layout_id and self.layout_id and rec_layout_id != self.layout_id:
                layout_id_mismatch += 1

        self._doc_entry_count = len(entries)
        self._doc_kind_counts = kind_counts
        self._unplaced = [rec for fid, rec in doc_by_id.items() if fid not in placed_ids]
        self._absent_from_doc = sorted(placed_ids - set(doc_by_id))

        if self._unplaced:
            self._warning(
                "fields_doc_unplaced",
                f"{len(self._unplaced)} fields.json record(s) are not present in the active preview layout; "
                "kept in inventory, not laid out and not mapped",
                detail={
                    "count": len(self._unplaced),
                    "items": [
                        {"fieldId": r["fieldId"], "title": r["title"], "componentKey": r["componentKey"], "kind": r["kind"]}
                        for r in self._unplaced
                    ],
                },
            )
        if self._absent_from_doc:
            self._warning(
                "layout_item_absent_from_fields_doc",
                f"{len(self._absent_from_doc)} layout node id(s) have no fields.json record",
                detail={"count": len(self._absent_from_doc), "items": list(self._absent_from_doc)},
            )
        if layout_id_mismatch:
            self._warning(
                "layout_id_mismatch",
                f"{layout_id_mismatch} fields.json record(s) reference a layoutId other than {self.layout_id}",
                detail={"count": layout_id_mismatch, "layoutId": self.layout_id},
            )
        kind_mismatches = []
        for n in self.nodes:
            if n["kind"] not in ("field", "paragraph", "subtable"):
                continue
            rid = n.get("sourceResourceId")
            rec = doc_by_id.get(rid) if rid else None
            if rec is None:
                continue
            expected = n["kind"]
            if rec["kind"] != expected:
                kind_mismatches.append({"fieldId": rid, "layoutKind": expected, "fieldsDocKind": rec["kind"]})
        if kind_mismatches:
            self._warning(
                "fields_doc_kind_mismatch",
                f"{len(kind_mismatches)} fields.json record kind(s) disagree with the layout node kind",
                detail={"count": len(kind_mismatches), "items": kind_mismatches},
            )

    # -- summaries -------------------------------------------------------
    def _counts(self) -> dict[str, Any]:
        by_kind = Counter(n["kind"] for n in self.nodes)
        fields = [n for n in self.nodes if n["kind"] == "field"]
        top_fields = [n for n in fields if n.get("layoutRole") != "subtable_column"]
        sub_cols = [n for n in fields if n.get("layoutRole") == "subtable_column"]
        paras = [n for n in self.nodes if n["kind"] == "paragraph"]
        styles = Counter(n.get("alertClass") or "" for n in paras)
        root = self.node_by_id.get("n0000")
        return {
            "nodes": len(self.nodes),
            "rootBlocks": len(root["childIds"]) if root else 0,
            "rows": by_kind.get("row", 0),
            "columns": by_kind.get("column", 0),
            "topLevelFields": len(top_fields),
            "subtableColumns": len(sub_cols),
            "dataFields": len(top_fields) + len(sub_cols),
            "subtables": by_kind.get("subtable", 0),
            "paragraphs": len(paras),
            "paragraphGroupTitleCandidates": sum(1 for n in paras if n.get("isStandaloneHeading")),
            "paragraphInline": sum(1 for n in paras if n.get("isInlineLabel")),
            "paragraphStyles": {k: styles[k] for k in sorted(styles)},
            "unknownNodes": by_kind.get("unknown", 0) + by_kind.get("unsupported", 0),
            "panelNodes": by_kind.get("panel", 0),
        }

    def _inventory(self) -> dict[str, Any]:
        top_fields = [
            n["fieldId"] for n in self.nodes
            if n["kind"] == "field" and n.get("layoutRole") != "subtable_column" and n.get("fieldId")
        ]
        sub_cols = [
            n["fieldId"] for n in self.nodes
            if n["kind"] == "field" and n.get("layoutRole") == "subtable_column" and n.get("fieldId")
        ]
        return {
            "topLevelFieldIds": top_fields,
            "subtableColumnIds": sub_cols,
            "subtableIds": [n["sourceResourceId"] for n in self.nodes if n["kind"] == "subtable" and n.get("sourceResourceId")],
            "paragraphIds": [n["sourceResourceId"] for n in self.nodes if n["kind"] == "paragraph" and n.get("sourceResourceId")],
            "fieldsDoc": {
                "entryCount": self._doc_entry_count,
                "kindCounts": dict(self._doc_kind_counts),
                "unplaced": [
                    {"fieldId": r["fieldId"], "title": r["title"], "componentKey": r["componentKey"], "kind": r["kind"]}
                    for r in self._unplaced
                ],
                "absentFromDoc": list(self._absent_from_doc),
            },
        }

    def _nested_tree(self, node_id: str) -> dict[str, Any]:
        node = copy.deepcopy(self.node_by_id[node_id])
        node["children"] = [self._nested_tree(cid) for cid in node["childIds"]]
        return node

    # -- entry point -----------------------------------------------------
    def run(self) -> dict[str, Any]:
        preview = self.preview_doc
        layout = preview.get("formLayout")
        if not isinstance(layout, dict):
            raise LayoutExtractionError("preview_doc.formLayout must be an object")
        form = preview.get("form") if isinstance(preview.get("form"), dict) else {}
        self.form_id = _as_id(preview.get("formId")) or _as_id(form.get("id"))
        self.layout_id = _as_id(layout.get("id"))
        self.layout_type = str(layout.get("layoutType") or "")
        self.form_name = _clean_title(form.get("name"))

        if not isinstance(self.fields_doc, dict) or not isinstance(self.fields_doc.get("fieldLayoutList"), list):
            raise LayoutExtractionError("fields_doc must be an object with a fieldLayoutList array")

        raw_ld = layout.get("layoutDetail")
        if isinstance(raw_ld, str):
            try:
                root_raw = json.loads(raw_ld)
            except Exception as exc:
                raise LayoutExtractionError(f"preview_doc.formLayout.layoutDetail is not valid JSON: {exc}") from exc
        elif isinstance(raw_ld, dict):
            root_raw = raw_ld
        else:
            raise LayoutExtractionError("preview_doc.formLayout.layoutDetail must be a JSON string or object")
        if not isinstance(root_raw, dict):
            raise LayoutExtractionError("layout root must be an object (ColumnPanel)")

        ck = root_raw.get("componentKey")
        root = self._new_node(
            root_raw, kind="root", parent=None, depth=0, order=0, path=[],
            component_key=ck, source_resource_id=self.layout_id, title=self.form_name,
            source_attributes=_source_attributes(root_raw),
        )
        if ck != ROOT_COMPONENT:
            self._error(
                "root_not_column_panel",
                f"layout root componentKey is {ck!r}, expected {ROOT_COMPONENT!r}",
                node_id=root["nodeId"], path="root",
            )
        children = root_raw.get("layoutDetail")
        if children is None:
            self._error(
                "missing_layout_children",
                "layout root ColumnPanel has no layoutDetail array",
                node_id=root["nodeId"], path="root",
            )
            children = []
        if not isinstance(children, list):
            self._error(
                "malformed_children", "layout root layoutDetail is not an array",
                node_id=root["nodeId"], path="root",
            )
            children = []

        for i, child in enumerate(children):
            self._traverse(
                child, parent_id=root["nodeId"], parent_kind="root", depth=1,
                order=i, path=[i],
            )

        self._check_fields_doc()
        counts = self._counts()
        tree = self._nested_tree(root["nodeId"])
        status = "error" if self.errors else ("warning" if self.warnings else "ok")
        fingerprint = sha256_text(
            canonical_json(
                {
                    "formId": self.form_id,
                    "layoutId": self.layout_id,
                    "counts": counts,
                    "tree": tree,
                }
            )
        )
        ir: dict[str, Any] = {
            "schemaVersion": LAYOUT_IR_SCHEMA_VERSION,
            "kind": LAYOUT_IR_KIND,
            "generator": LAYOUT_IR_GENERATOR,
            "formId": self.form_id,
            "formName": self.form_name,
            "layoutId": self.layout_id,
            "layoutType": self.layout_type,
            "rootNodeId": root["nodeId"],
            "nodes": self.nodes,
            "root": tree,
            "counts": counts,
            "inventory": self._inventory(),
            "validation": {
                "status": status,
                "ok": not self.errors,
                "errors": self.errors,
                "warnings": self.warnings,
                "errorCount": len(self.errors),
                "warningCount": len(self.warnings),
            },
            "fingerprintSha256": fingerprint,
        }
        return ir


def extract_source_layout(
    preview_doc: Mapping[str, Any],
    fields_doc: Mapping[str, Any],
    *,
    known_field_components: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Extract a deterministic, lossless :class:`LayoutIR` from eteams evidence.

    Parameters
    ----------
    preview_doc:
        Parsed ``preview.json`` (must contain ``formLayout.layoutDetail``).
    fields_doc:
        Parsed ``fields.json`` (must contain ``fieldLayoutList``); used for a
        cross-check inventory and for the placed / unplaced field report.
    known_field_components:
        Optional override of the known leaf component-key set (default
        :data:`KNOWN_FIELD_COMPONENTS`).  Unknown keys always fail closed.

    Raises
    ------
    LayoutExtractionError
        If the documents are not shaped like an eteams form preview / fields
        export or ``layoutDetail`` cannot be parsed at all.

    A parseable tree with suspicious nodes is returned with
    ``validation.errors`` populated (unknown components, duplicate ids,
    column-count mismatches, ...); :func:`compile_target_layout` refuses such
    an IR.  Nothing is silently dropped: every raw node becomes a node in
    ``nodes`` and in the nested ``root`` tree.
    """
    if not isinstance(preview_doc, Mapping):
        raise LayoutExtractionError("preview_doc must be a mapping")
    if not isinstance(fields_doc, Mapping):
        raise LayoutExtractionError("fields_doc must be a mapping")
    return _Extractor(preview_doc, fields_doc, known_field_components=known_field_components).run()


__all__ = [
    "ALERT_SEMANTICS",
    "GRID_COLUMNS",
    "KNOWN_FIELD_COMPONENTS",
    "LAYOUT_IR_GENERATOR",
    "LAYOUT_IR_KIND",
    "LAYOUT_IR_SCHEMA_VERSION",
    "UNSUPPORTED_STRUCTURAL_COMPONENTS",
    "canonical_json",
    "extract_source_layout",
    "sha256_text",
]

