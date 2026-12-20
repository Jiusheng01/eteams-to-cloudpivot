"""Bridge legacy field planning to the deterministic 24-grid compiler."""
from layouts import extract_source_layout, compile_target_layout
from old_form import obj


def apply_layout(form, spec, plan):
    preview, fields = form.pop("_evidence")
    attrs, grid, _, _, pending = plan
    try:
        ir = extract_source_layout(preview, fields)
        codes = form["_fieldCodeMapping"]
        bindings = {key[2:]: value for key, value in codes.items() if key.startswith("f_")}
        title = grid[0][0]
        result = compile_target_layout(
            ir, model_code=spec["code"], field_code_by_source_id=bindings,
            subtable_code_by_source_table_id=bindings,
            target_field_controls={k: v for k, v in attrs.items() if k in codes.values()})
        widgets = result["draftAttributes"]
        lost = [k for k, v in attrs.items() if k != title and k not in widgets
                and (k in codes.values() or v["type"] not in (200, 202))]
        if lost or title in widgets:
            raise ValueError(f"布局合并可能覆盖控件 {lost}")
        merged = {title: attrs[title], **widgets}
        view = [[title], *result["draftView"]]
        keys = [k for row in view for k in row]
        if len(keys) != len(set(keys)) or set(keys) != set(merged):
            raise ValueError("布局与控件不一致")
        form["_layoutAudit"] = {"engine": "v3", "coverage": result["coverage"],
                                "rows": result["viewRowMeta"], "validation": result["validation"]}
        for warning in result["validation"]["warnings"]:
            pending.append({"kind": "layout_warning", "field": "@form", "detail": warning})
        attrs.clear()
        attrs.update(merged)
        grid[:] = view
    except ValueError as exc:
        form["_layoutAudit"] = {"engine": "legacy", "reason": str(exc),
                                "errors": getattr(exc, "errors", [])}
        pending.append({"kind": "layout_v3_unverified", "field": "@form", "detail": str(exc)})


def evidence(doc):
    return obj(doc["preview"]), obj(doc["fields"])
