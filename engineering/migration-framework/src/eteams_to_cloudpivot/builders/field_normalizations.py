"""Deterministic post-layout normalizations from raw source field/subtable config.

The layout compiler (``eteams_to_cloudpivot.layouts``) owns the layout tree and
non-data controls.  These helpers apply a small set of source-config-driven
corrections to existing data widgets in a compiled Target IR draft, with every
change recorded.  They are intentionally data-driven (no application/model names).

Rules implemented (each maps an actual raw source key):
- Text/TextArea ``maxlen`` -> target widget ``options.maxLength`` (raw key is
  lower-case; prior converter looked up camelCase and fell back to 2000).
- source ``describe`` -> target ``options.tips`` when non-empty and supported.
- target Phone ``regexp`` must not be invented when the source has no regexp:
  clear a previously injected regexp/regexpText and record it.
- subtable raw ``defaultRows`` -> target subtable ``options.rows``.
- subtable raw ``totalLine`` empty -> ``showTotal=false`` (no total definition).
- subtable raw ``isImport='false'`` -> ``importable=false``.
- subtable raw ``thArray`` integer widths -> widget column widths (both the
  column object ``width`` and ``options.width`` when present).
"""
from __future__ import annotations
import copy
from typing import Any, Mapping

TEXT_TYPES = {"Text", "TextArea", "TextAreaComponent"}


def _iter_widgets(widgets: Mapping[str, Any]):
    for key, w in widgets.items():
        if not isinstance(w, dict):
            continue
        yield key, w, None
        if w.get("type") == 201:
            for col in w.get("columns") or []:
                if isinstance(col, dict):
                    yield col.get("key"), col, key


def apply_field_normalizations(widgets: Mapping[str, Any], source_fields: list[Mapping[str, Any]],
                               field_code_by_source_id: Mapping[str, Any]) -> dict[str, Any]:
    """Mutate a deep-copied widget map and return changes/issues/report."""
    out = copy.deepcopy(dict(widgets))
    by_code = {k: (w, parent) for k, w, parent in _iter_widgets(out)}
    changes: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    residual: list[dict[str, Any]] = []
    seen = set()
    for f in source_fields:
        sid = str(f.get("fieldId"))
        code = field_code_by_source_id.get(sid)
        if not code:
            issues.append({"code": "field_not_mapped", "sourceFieldId": sid, "name": f.get("name")})
            continue
        seen.add(code)
        hit = by_code.get(code)
        if not hit:
            issues.append({"code": "target_widget_missing", "sourceFieldId": sid, "targetCode": code})
            continue
        w, parent = hit
        opts = w.setdefault("options", {})
        raw = f.get("rawConfig") or {}
        ctype = f.get("controlType")

        if ctype in TEXT_TYPES:
            ml = raw.get("maxlen", raw.get("maxLen", raw.get("maxLength")))
            try:
                ml_int = int(ml) if ml not in (None, "") else None
            except Exception:
                ml_int = None
            if ml_int and ml_int > 0:
                old = opts.get("maxLength")
                if old != ml_int:
                    opts["maxLength"] = ml_int
                    changes.append({"rule": "text_maxLength_from_raw_maxlen", "sourceFieldId": sid, "targetCode": code,
                                    "old": old, "new": ml_int, "evidence": "raw layoutDetail.maxlen"})
                residual.append({"sourceFieldId": sid, "targetCode": code, "source_maxlen": ml_int,
                                 "target_widget_maxLength": opts.get("maxLength"),
                                 "note": "target schema propertyLength is not changed by this form-draft normalizer; compare separately"})

        desc = f.get("describe")
        if isinstance(desc, str) and desc.strip():
            old = opts.get("tips", "")
            new = desc.strip()
            if old != new:
                opts["tips"] = new
                changes.append({"rule": "source_describe_to_target_tips", "sourceFieldId": sid, "targetCode": code,
                                "old": old, "new": new, "evidence": "raw layoutDetail.describe"})

        if ctype == "Mobile":
            validation = f.get("validation") or {}
            src_reg = raw.get("regular") or validation.get("regular") or raw.get("customcheck") or validation.get("customcheck")
            if not src_reg and (opts.get("regexp") or opts.get("regexpText")):
                changes.append({"rule": "remove_invented_mobile_regexp", "sourceFieldId": sid, "targetCode": code,
                                "old": {"regexp": opts.get("regexp"), "regexpText": opts.get("regexpText")},
                                "new": {"regexp": "", "regexpText": ""},
                                "evidence": "source raw.regular/validation.regular absent or empty"})
                opts["regexp"] = ""
                opts["regexpText"] = ""
    issues += [{"code": "unused_target_code", "targetCode": k} for k in sorted(set(by_code) - seen) if k]
    return {"widgets": out, "changes": changes, "issues": issues,
            "maxLengthResiduals": residual,
            "unchanged": not changes}


def apply_subtable_normalizations(widgets: Mapping[str, Any], source_subtables: list[Mapping[str, Any]],
                                  subtable_code_by_source_table_id: Mapping[str, Any]) -> dict[str, Any]:
    """Mutate a deep-copied widget map from raw subtable config (rows/showTotal/import/widths)."""
    out = copy.deepcopy(dict(widgets))
    changes: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for st in source_subtables:
        sid = str(st.get("sourceSubTableId") or st.get("subTableId"))
        code = subtable_code_by_source_table_id.get(sid)
        if not code or code not in out or out[code].get("type") != 201:
            issues.append({"code": "subtable_target_missing", "sourceSubTableId": sid, "targetCode": code})
            continue
        w = out[code]; opts = w.setdefault("options", {})
        rc = st.get("rawConfig") or {}

        dr = rc.get("defaultRows")
        try:
            dr_int = int(dr) if dr not in (None, "") else None
        except Exception:
            dr_int = None
        if dr_int is not None and opts.get("rows") != dr_int:
            changes.append({"rule": "subtable_defaultRows_to_rows", "sourceSubTableId": sid, "targetCode": code,
                            "old": opts.get("rows"), "new": dr_int, "evidence": "raw DataTable.defaultRows"})
            opts["rows"] = dr_int

        if "totalLine" in rc and isinstance(rc.get("totalLine"), list) and len(rc["totalLine"]) == 0:
            old = opts.get("showTotal")
            if old is not False:
                changes.append({"rule": "subtable_empty_totalLine_to_showTotal_false", "sourceSubTableId": sid,
                                "targetCode": code, "old": old, "new": False, "evidence": "raw DataTable.totalLine=[]"})
                opts["showTotal"] = False

        is_import = rc.get("isImport")
        if is_import is not None:
            want_import = str(is_import).lower() == "true"
            old = opts.get("importable")
            if old is not None and old is not want_import:
                changes.append({"rule": "subtable_isImport_to_importable", "sourceSubTableId": sid, "targetCode": code,
                                "old": old, "new": want_import, "evidence": "raw DataTable.isImport"})
                opts["importable"] = want_import

        widths = []
        for x in rc.get("thArray") or []:
            try: widths.append(int(x))
            except Exception: widths.append(None)
        cols = w.get("columns") or []
        for i, col in enumerate(cols):
            if i < len(widths) and widths[i] and widths[i] > 0:
                old_w = col.get("width"); old_ow = (col.get("options") or {}).get("width")
                target_w = widths[i]
                if old_w != target_w or old_ow not in (target_w, None):
                    changes.append({"rule": "subtable_thArray_to_column_width", "sourceSubTableId": sid,
                                    "targetCode": code, "columnKey": col.get("key"), "old": [old_w, old_ow],
                                    "new": target_w, "evidence": "raw DataTable.thArray"})
                    col["width"] = target_w
                    if "width" in (col.get("options") or {}):
                        col["options"]["width"] = target_w
        # Keys with no target carrier in the 8.6.51 widget contract are recorded, not invented.
        for src_key in ("maxRows", "showSreial", "requiredRows", "isDran", "frozenColumn"):
            if src_key in rc:
                issues.append({"code": "subtable_source_property_no_target_carrier", "sourceSubTableId": sid,
                               "sourceKey": src_key, "sourceValue": rc.get(src_key),
                               "note": "not present in the observed target 201 widget options; recorded as unsupported/unverified"})
    return {"widgets": out, "changes": changes, "issues": issues, "unchanged": not changes}
