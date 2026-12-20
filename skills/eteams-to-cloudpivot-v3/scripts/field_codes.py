"""Deterministic target codes with room for CloudPivot 8.6.51 rule paths."""
import hashlib
import re

BASE_LIMIT = 15  # plus _end/_key (4); two 19-char codes + "-" = 39
PROPERTY_LIMIT = 40
VALID = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")


def compact_code(source):
    if not isinstance(source, str) or not VALID.fullmatch(source):
        raise ValueError(f"无效字段编码: {source!r}")
    if len(source) <= BASE_LIMIT:
        return source
    return "f_" + hashlib.sha256(source.encode("utf-8")).hexdigest()[:BASE_LIMIT-2]


def normalize_fields(controls, spec):
    """Keep source keys in the saved plan; translate exact references in the working copy."""
    from migration_rules import RULES
    layout_types = set(RULES["layoutTypes"])
    mapping = {}
    occupied = {}
    def register(source, target):
        if source in mapping:
            raise ValueError(f"源字段编码重复: {source}")
        if target in occupied:
            raise ValueError(f"目标字段编码冲突: {source} / {occupied[target]} -> {target}")
        mapping[source] = target
        occupied[target] = source

    def visit(c):
        source = c.get("dataKey")
        if source and c.get("type") not in layout_types:
            target = compact_code(source)
            if c.get("type") == "OldEditableDetail":
                # CloudPivot checks child model codes across applications.
                identity = spec["code"] + ":" + source
                target = "d_" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:BASE_LIMIT-2]
            register(source, target)
            c["dataKey"] = target
            if c.get("type") == "DateRange":
                register(source + "_end", target + "_end")
        for col in c.get("columns", []) if c.get("type") == "OldEditableDetail" else []:
            visit(col)
    for c in controls.values():
        visit(c)
    def resolve(key):
        return mapping.get(key, key)
    for name in ("titleField",):
        if name in spec:
            spec[name] = resolve(spec[name])
    for name in ("listFields", "multiRelations"):
        if name in spec:
            spec[name] = [resolve(key) for key in spec[name]]
    for name in ("options", "selectionModes", "formulas"):
        if name in spec:
            value = spec[name]
            if not isinstance(value, dict):
                raise ValueError(f"{name} 必须为字段编码到配置的映射")
            remapped = {}
            for key, item in value.items():
                target = resolve(key)
                if target in remapped:
                    raise ValueError(f"{name} 字段引用重复: {target}")
                if name == "formulas":
                    item = re.sub(r"\{([A-Za-z][A-Za-z0-9_]*)\}", lambda m: "{" + resolve(m[1]) + "}", item)
                remapped[target] = item
            spec[name] = remapped
    return mapping


def validate_property_codes(properties, parent=None):
    """Reject overlong persisted business rule paths, including generated option keys."""
    for p in properties:
        code = p["code"]
        path = f"{parent}-{code}" if parent else code
        if len(path) > PROPERTY_LIMIT:
            raise ValueError(f"propertyCode 超过 {PROPERTY_LIMIT} 字符: {path} ({len(path)})")
        if p.get("subSchema"):
            validate_property_codes(p["subSchema"]["properties"], path)
