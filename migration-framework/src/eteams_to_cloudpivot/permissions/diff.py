"""Permission IR diff + incremental repair planning (pure functions)."""
from __future__ import annotations

from typing import Any


def _gap(group_code: str, schema: str | None, dimension: str, path: str, expected: Any, actual: Any) -> dict:
    return {
        "groupCode": group_code, "schemaCode": schema, "dimension": dimension,
        "path": path, "expected": expected, "actual": actual,
    }


def diff_permission_ir(expected: dict, actual: dict) -> list[dict]:
    """Compare a (full) expected IR with the actual canonical IR.

    Returns one gap per missing/disabled permission leaf.  Only the expected
    leaves are asserted; extra permissions are reported separately by
    ``unexpected_permissions``.
    """
    gaps: list[dict] = []
    g = expected.get("groupCode") or actual.get("groupCode") or ""
    if expected.get("enabled") is True and not actual.get("enabled", False):
        gaps.append(_gap(g, None, "group_enabled", "enabled", True, actual.get("enabled")))
    amodels = actual.get("models") or {}
    for sc, em in (expected.get("models") or {}).items():
        am = amodels.get(sc)
        if am is None:
            gaps.append(_gap(g, sc, "model_present", sc, "present", None))
            continue
        for mk in ("web", "mobile"):
            if (em.get("menu") or {}).get(mk) is True and not (am.get("menu") or {}).get(mk):
                gaps.append(_gap(g, sc, "menu", f"menu.{mk}", True, (am.get("menu") or {}).get(mk)))
        if em.get("dataScope") and am.get("dataScope") != em.get("dataScope"):
            gaps.append(_gap(g, sc, "data_scope", "dataScope", em.get("dataScope"), am.get("dataScope")))
        ebtn = em.get("buttons") or {}
        abtn = am.get("buttons") or {}
        for kind in ("view", "form"):
            for code, want in (ebtn.get(kind) or {}).items():
                got = (abtn.get(kind) or {}).get(code)
                if want and got is not True:
                    gaps.append(_gap(g, sc, f"buttons_{kind}", f"buttons.{kind}.{code}", True, got))
        for sub, codes in (ebtn.get("subtable") or {}).items():
            acodes = (abtn.get("subtable") or {}).get(sub)
            if acodes is None:
                gaps.append(_gap(g, sc, "buttons_subtable", f"buttons.subtable.{sub}", sorted([c for c, v in codes.items() if v]), None))
                continue
            for code, want in codes.items():
                got = acodes.get(code)
                if want and got is not True:
                    gaps.append(_gap(g, sc, "buttons_subtable", f"buttons.subtable.{sub}.{code}", True, got))
        af = am.get("fields") or {}
        for fk, ef in (em.get("fields") or {}).items():
            got = af.get(fk)
            if got is None:
                gaps.append(_gap(g, sc, "field_visible", f"fields.{fk}.visible", True, None))
                if ef.get("writeAble", True):
                    gaps.append(_gap(g, sc, "field_editable", f"fields.{fk}.writeAble", True, None))
                continue
            if ef.get("visible", True) and not got.get("visible"):
                gaps.append(_gap(g, sc, "field_visible", f"fields.{fk}.visible", True, got.get("visible")))
            if ef.get("writeAble", True) and not got.get("writeAble"):
                gaps.append(_gap(g, sc, "field_editable", f"fields.{fk}.writeAble", True, got.get("writeAble")))
        for code, want in (em.get("businessInvoke") or {}).items():
            got = (am.get("businessInvoke") or {}).get(code)
            if want and got is not True:
                gaps.append(_gap(g, sc, "business_invoke", f"businessInvoke.{code}", True, got))
    return gaps


def unexpected_permissions(expected: dict, actual: dict) -> list[dict]:
    """Leaves enabled in actual but not required by expected (for restricted
    profiles).  Only checks button/field flags; scope/visibility is not
    treated as an unexpected permission here."""
    out: list[dict] = []
    for sc, am in (actual.get("models") or {}).items():
        em = (expected.get("models") or {}).get(sc) or {}
        for kind in ("view", "form"):
            want = (em.get("buttons") or {}).get(kind) or {}
            for code, got in ((am.get("buttons") or {}).get(kind) or {}).items():
                if got is True and want.get(code) is not True:
                    out.append({"groupCode": actual.get("groupCode"), "schemaCode": sc,
                                "path": f"buttons.{kind}.{code}", "expected": bool(want.get(code)), "actual": True})
        for sub, codes in ((am.get("buttons") or {}).get("subtable") or {}).items():
            want = (((em.get("buttons") or {}).get("subtable") or {}).get(sub) or {})
            for code, got in (codes or {}).items():
                if got is True and want.get(code) is not True:
                    out.append({"groupCode": actual.get("groupCode"), "schemaCode": sc,
                                "path": f"buttons.subtable.{sub}.{code}", "expected": bool(want.get(code)), "actual": True})
    return out


def gaps_by_model(gaps: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for g in gaps:
        if g.get("schemaCode"):
            out.setdefault(g["schemaCode"], []).append(g)
    return out


def changed_models(gaps: list[dict]) -> list[str]:
    return sorted({g["schemaCode"] for g in gaps if g.get("schemaCode")})


def summary(gaps: list[dict]) -> dict:
    by: dict[str, int] = {}
    for g in gaps:
        by[g["dimension"]] = by.get(g["dimension"], 0) + 1
    return {"gapCount": len(gaps), "byDimension": by, "models": changed_models(gaps)}


def incremental_repair_plan(gaps: list[dict]) -> dict:
    """One update_function call per changed model (minimum write set).

    Repair order: data scope/menu/buttons first then fields is not required by
    API (one DTO contains all leaf values).  The DTO itself is rebuilt by the
    builder from the freshly read actual detail and the expected IR.
    """
    models = changed_models(gaps)
    return {
        "schemaVersion": "1.0.0",
        "operation": "update_function",
        "models": models,
        "gapCount": len(gaps),
        "dims": sorted({g["dimension"] for g in gaps}),
        "requiresFreshDetail": True,
        "writes": [] if not models else [{"api": "POST /api/api/system/permission/update_function", "schemaCodes": models}],
    }
