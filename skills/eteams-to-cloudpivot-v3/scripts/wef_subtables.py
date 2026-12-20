"""Stage Weaver display tables as empty, read-only native CloudPivot subtables."""
import argparse
import copy
import json
import re
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile


DATA_CODE = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")
from migration_rules import RULES
from field_codes import compact_code, validate_property_codes

COLUMN_TYPES = RULES["subtableColumns"]
DESCRIPTION_TYPE = 202
SUBTABLE_TYPE = 201


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def source_columns(control):
    fields = {str(field["id"]): field for field in control["field"]}
    for column in control["tableField"]:
        id_ = str(column["id"])
        field = fields.get(id_)
        if not field or not isinstance(field.get("text"), str) or not field["text"].strip():
            raise ValueError(f"子表列缺少源定义或列名：{id_}")
        yield column, field


def table_label(control):
    return control.get("title", {}).get("nameAlias") or control.get("name") or "关联明细"


def make_property(template, code, name, schema):
    prop = copy.deepcopy(template)
    prop.update(id=uuid4().hex, code=code, schemaCode=schema, name=name, i18nMessage=name,
                name_i18n=encode({"zh": name}), createdBy=None, modifiedBy=None,
                published=True, quoteCodes=[])
    return prop


def build_subtable(control, parent_code, protos, *, name=None):
    name = name or table_label(control)
    key = "subtl_" + str(control["fieldId"])
    if not DATA_CODE.fullmatch(key):
        raise ValueError(f"子表数据编码不合法：{key}")
    key = compact_code(key)
    widget_template, prop_template = protos["子表"]
    if widget_template["type"] != SUBTABLE_TYPE or prop_template["propertyType"] != "CHILD_TABLE":
        raise ValueError("需要目标版本原生子表样本")

    prop = make_property(prop_template, key, name, parent_code)
    child = prop["subSchema"]
    child.update(id=uuid4().hex, code=key, name=name, i18nMessage=name,
                 name_i18n=encode({"zh": name}), parentCode=parent_code,
                 createdBy=None, modifiedBy=None, published=True, bizDataRuleModels=[])
    child["summary"] = encode([{"isDataItem": 1, "code": "name"}])
    child["properties"] = [
        make_property(p, p["code"], p["name"], key)
        for p in child["properties"] if p.get("defaultProperty")
    ]
    occupied = {p["code"] for p in child["properties"]}
    widget = copy.deepcopy(widget_template)
    widget.update(key=key, columns=[])
    if "code" in widget: widget["code"] = key
    widget["options"].update(name=name, name_i18n={"zh": name}, span=24,
                             visible=control.get("display", True), labelVisible=True,
                             readonlyFormula=True, editable=False, showAllEdit=False,
                             schemaCode="", queryCode="", emptyRow=False, rows=0,
                             summary=[{"code":"name","isDataItem":1}])

    for column, field in source_columns(control):
        settings = field.get("config") or {}
        candidate = settings.get("dataKey") or field.get("name")
        if not isinstance(candidate, str) or not DATA_CODE.fullmatch(candidate) or candidate in occupied:
            candidate = f"col_{len(widget['columns']) + 1}"
        candidate = compact_code(candidate)
        if candidate in occupied:
            raise ValueError(f"子表列目标编码冲突：{candidate}")
        occupied.add(candidate)
        label = field["text"]
        # Workflow state and node are display values until the corresponding flow is bound.
        kind = COLUMN_TYPES.get(field["type"], "短文本")
        column_widget, column_prop = protos[kind]
        entry = copy.deepcopy(column_widget)
        entry.update(key=candidate, parentKey=key)
        if "code" in entry: entry["code"] = candidate
        entry.pop("historyOpt", None)
        options = entry["options"]
        options.update(name=label, name_i18n={"zh": label}, visible=True,
                       labelVisible=True, readonlyFormula=True, editable=False, defaultValue="")
        storage = make_property(column_prop, candidate, label, key)
        storage.update(defaultValue=None, relativeCode=None, relativePropertyCode=None,
                       relativeQuoteCode=None, subSchema=None)
        storage_options = json.loads(storage["options"] or "{}")
        for option in ("shortTextStitch", "onChange", "mappings", "schemaCode", "queryCode",
                       "dataLinkage", "verifyFormula", "requiredFormula", "displayFormula"):
            if option in options:
                options[option] = ""
            if option in storage_options:
                storage_options[option] = ""
        if kind == "日期":
            fmt = "YYYY-MM-DD HH:mm:ss" if "H" in settings.get("format", "") else "YYYY-MM-DD"
            options.update(format=fmt, format1=fmt)
            storage_options["format"] = fmt
        if type(column.get("width")) is int and column["width"] > 0:
            options["width"] = column["width"]
        storage["options"] = encode(storage_options)
        child["properties"].append(storage)
        widget["columns"].append(entry)
    if not widget["columns"]:
        raise ValueError(f"子表未导出显示列：{name}")
    validate_property_codes([prop])
    verify_subtable(widget, prop, control)
    return widget, prop


def verify_subtable(widget, prop, source, *, require_unbound=True):
    cols = widget["columns"]
    child = prop["subSchema"]
    data_props = [p for p in child["properties"] if not p.get("defaultProperty")]
    expected = [field["text"] for _, field in source_columns(source)]
    keys = [column["key"] for column in cols]
    assert widget["type"] == SUBTABLE_TYPE and prop["propertyType"] == "CHILD_TABLE"
    assert [column["options"]["name"] for column in cols] == expected
    assert [p["name"] for p in data_props] == expected
    assert len(set(keys)) == len(cols) and keys == [p["code"] for p in data_props]
    assert all(column["parentKey"] == widget["key"] for column in cols)
    assert widget["key"] == prop["code"] == child["code"]
    assert child["parentCode"] == prop["schemaCode"] and child["subSchema"]
    assert all(p["schemaCode"] == child["code"] for p in child["properties"])
    assert type(widget["options"]["rows"]) is int and widget["options"]["rows"] == 0
    if require_unbound:
        assert not widget["options"]["schemaCode"] and not widget["options"]["queryCode"]


def patch_package(source, base, native, output, rename):
    # Keep these imports local so pack_chain can also use the subtable builder.
    from pack_chain import native_controls, read_package, read_wef

    form, controls = read_wef(source)
    package = read_package(base)
    protos = native_controls([package, *(read_package(path) for path in native)])
    manifest = json.loads(package["manifest.json"])
    code = manifest["code"]
    form_path = f"meta/form/{code}.form.json"
    dm_path = f"meta/dm/{code}.dm.json"
    doc = json.loads(package[form_path])
    dm = json.loads(package[dm_path])
    sheet = next(x for x in doc["bizSheets"] if x["formType"] == "DEFAULT_SHEET")
    model = next(x for x in dm["bizSchema"] if x["code"] == sheet["schemaCode"])
    if model["name"] != form["name"]:
        raise ValueError("源 WEF 和目标应用的表单名称不一致")
    attrs = {phase: json.loads(sheet[phase + "AttributesJson"]) for phase in ("draft", "published")}
    layouts = {phase: json.loads(sheet[phase + "ViewJson"]) for phase in attrs}
    results = []
    for c in controls.values():
        if c["type"] != "SubTable":
            continue
        name = table_label(c)
        widget, prop = build_subtable(c, model["code"], protos, name=rename.get(name))
        key = widget["key"]
        if any(p["code"] == key for p in model["properties"]):
            raise ValueError(f"子表编码已存在：{key}")
        for phase in attrs:
            fields = attrs[phase]
            placeholder = [
                existing for existing, item in fields.items()
                if item["type"] == DESCRIPTION_TYPE and any(
                    name + "（数据源待绑定）" in tag for tag in item["options"].get("name", [])
                )
            ]
            if len(placeholder) != 1 or key in fields:
                raise ValueError(f"{phase}: 预期恰好一个待替换的占位说明：{name}")
            previous = placeholder[0]
            fields[key] = widget
            del fields[previous]
            count = 0
            for row in layouts[phase]:
                for index, code_ in enumerate(row):
                    if code_ == previous:
                        row[index] = key
                        count += 1
            if count != 1:
                raise ValueError(f"{phase}: 占位说明没有唯一的布局位置：{name}")
        model["properties"].append(prop)
        results.append((c, key, widget["options"]["name"], c.get("dataset", {}).get("text", "")))
    if not results:
        raise ValueError("源 WEF 未找到需要转换的子表")
    for phase, fields in attrs.items():
        sheet[phase + "AttributesJson"] = encode(fields)
        sheet[phase + "ViewJson"] = encode(layouts[phase])
    package[form_path] = encode(doc).encode()
    package[dm_path] = encode(dm).encode()
    note = [
        "", "子表阶段", "",
        "原来的文字占位已替换为只读原生子表。来源记录和过滤条件待绑定。",
        "",
    ]
    for _, key, name, dataset in results:
        note.append(f"- {name}（{key}）的来源待绑定：{dataset}")
    readme = package["README.md"].decode()
    readme = readme.replace("包内仍使用说明占位。", "包内已设置空的原生子表。")
    package["README.md"] = (readme + "\n".join(note) + "\n").encode()

    temp = output.with_name(f".{output.name}-{uuid4().hex}.tmp")
    try:
        with ZipFile(base) as original, ZipFile(temp, "x") as revised:
            for info in original.infolist():
                data = b"" if info.is_dir() else package[info.filename.split("/", 1)[1]]
                revised.writestr(info, data)
        readback = read_package(temp)
        check = json.loads(readback[form_path])
        actual = next(s for s in check["bizSheets"] if s["formType"] == "DEFAULT_SHEET")
        actual_model = next(
            p for p in json.loads(readback[dm_path])["bizSchema"] if p["code"] == model["code"]
        )
        by_code = {p["code"]: p for p in actual_model["properties"]}
        for phase in attrs:
            controls = json.loads(actual[phase + "AttributesJson"])
            assert json.loads(actual[phase + "ViewJson"]) == layouts[phase]
            for c, key, _, _ in results:
                verify_subtable(controls[key], by_code[key], c)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wef", type=Path)
    parser.add_argument("application", type=Path)
    parser.add_argument("--native", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rename", action="append", default=[], metavar="源名称=目标名称")
    args = parser.parse_args()
    if args.out.suffix.lower() != ".zip" or args.out.resolve() == args.application.resolve():
        parser.error("输出需要为另一个 .zip 文件")
    try:
        aliases = dict(value.split("=", 1) for value in args.rename)
        results = patch_package(args.wef, args.application, args.native, args.out, aliases)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    for c, _, name, dataset in results:
        print(encode({"子表": name, "列": [f["text"] for _, f in source_columns(c)], "待绑定": dataset}))
    print(args.out.resolve())


if __name__ == "__main__":
    main()
