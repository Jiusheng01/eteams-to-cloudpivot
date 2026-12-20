"""Inspect Weaver layouts and convert a restricted CloudPivot 8.6.51 template."""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile


from migration_rules import RULES, mapping_info
from layout import layout_tree

LAYOUT = set(RULES["layoutTypes"])
SYSTEM = {"id", "name", "createdDeptId", "createdTime", "creater", "modifiedTime",
          "modifier", "owner", "ownerDeptId", "ownerDeptQueryCode", "sequenceNo",
          "sequenceStatus", "version", "workflowInstanceId"}
CHECKS = {
    "ffExpress": "公式定义及触发时机",
    "templateId": "选项模板及业务值",
    "sformId": "关联表与目标字段绑定",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def source_pages(path):
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    require(doc.get("source") not in ("eteams-new-form", "eteams-old-form", "cloudpivot-form-config"), "API / 设计器配置 JSON 仅支持 inspect，暂不支持直接打包")
    layout = doc["formLayoutVersion"]
    pages = []
    for page in layout["pageLayouts"]:
        rows = []
        for component in page["comps"]:
            if component.get("deleteType", 0):
                continue
            config = component.get("configMap")
            raw = component.get("config")
            if raw:
                parsed = json.loads(raw)
                require(config is None or config == parsed,
                        f"源控件 {component.get('type')} 的配置存在两个不同版本")
                config = parsed
            require(isinstance(config, dict), "源控件缺少配置")
            if not config.get("isDelete"):
                rows.append(config)
        pages.append((page, rows))
    return layout, pages


def read_zip(path):
    with ZipFile(path) as archive:
        entries = [entry for entry in archive.infolist() if not entry.is_dir()]
        require(sum(entry.file_size for entry in entries) <= 64 * 1024 * 1024,
                "ZIP 解压后超过 64 MiB")
        names = [entry.filename for entry in entries]
        for name in names:
            path_parts = PurePosixPath(name)
            require(not path_parts.is_absolute() and ".." not in path_parts.parts
                    and "\\" not in name and len(path_parts.parts) >= 2, "ZIP 路径异常")
        require(len(names) == len(set(names)), "ZIP 路径重复")
        require(len({name.split("/")[0] for name in names}) == 1, "ZIP 必须有一个应用根目录")
        return {entry.filename: archive.read(entry) for entry in entries}


def entry(files, suffix):
    paths = [key for key in files if key.endswith(suffix)]
    require(len(paths) == 1, f"需要恰好一个 {suffix}")
    return paths[0]


def target_structure(files):
    version = files[entry(files, "/version.md")].decode().strip()
    dm_path = entry(files, ".dm.json")
    form_path = entry(files, ".form.json")
    dm = json.loads(files[dm_path])
    form = json.loads(files[form_path])
    return version, dm_path, form_path, dm, form


def inspect_target(template):
    version, _, _, dm, form = target_structure(read_zip(template))
    return {
        "version": version,
        "schemas": [{"code": schema["code"], "properties": [
            {key: prop.get(key) for key in ("code", "name", "propertyType", "defaultProperty")}
            for prop in schema["properties"]
        ]} for schema in dm["bizSchema"]],
        "sheets": [{"code": sheet["code"], "type": sheet["formType"],
                    "phase": "draft" if sheet.get("draftAttributesJson") else "published",
                    "grid": json.loads(sheet.get("draftViewJson") or sheet.get("publishedViewJson") or "[]"),
                    "widgets": [{"code": key, "type": widget["type"],
                                 "name": widget["options"].get("name"),
                                 "span": widget["options"].get("span"),
                                 "nestedLayout": widget.get("layout"), "panels": widget.get("panels"),
                                 "tableLayout": widget["options"].get("tableLayout")}
                                for key, widget in json.loads(
                                    sheet.get("draftAttributesJson") or sheet.get("publishedAttributesJson") or "{}").items()]}
                   for sheet in form["bizSheets"]]
    }


def inspect(source, template):
    source_doc = json.loads(source.read_text(encoding="utf-8-sig"))
    if source_doc.get("source") == "cloudpivot-form-config":
        from cloudpivot_form import inspect_cloudpivot
        report = inspect_cloudpivot(source_doc)
        if template:
            report["target"] = inspect_target(template)
        return report
    if source_doc.get("source") == "eteams-old-form":
        from old_form import inspect_old
        report = inspect_old(source_doc)
        if template:
            report["target"] = inspect_target(template)
        return report
    new_meta = {}
    if source_doc.get("source") == "eteams-new-form":
        from new_form import read_new
        layout, pages, new_meta = read_new(source_doc)
    else:
        layout, pages = source_pages(source)
    report = {"source": layout["name"], "pages": [], **new_meta}
    for page, controls in pages:
        items = []
        for control in controls:
            kind = control["type"]
            items.append({
                "mapping": mapping_info(control),
                "type": kind, "category": "layout" if kind in LAYOUT else "data",
                "title": control.get("title") or control.get("name"),
                "code": control.get("dataKey"),
                "node": control.get("flow", {}).get("nodeId"),
                "parent": control.get("flow", {}).get("parent"),
                "children": control.get("flow", {}).get("nodes", []),
                "columns": list(control.get("flow", {}).get("linkedNodes", {}).values()),
                "settings": {key: control[key] for key in (
                    "required", "readOnly", "disableEdit", "display", "isHideTitle",
                    "maxLen", "unique", "isDefault", "format", "showSeconds",
                    "minuteStep", "secondStep", "cols", "closeCollapse",
                    "hasTemplate", "displayType", "viewDataDetail", "isAddForRelation",
                ) if key in control},
                "option_labels_and_values": [
                    [option.get("name"), option.get("valueKey")]
                    for option in control.get("options", [])
                ] if isinstance(control.get("options"), list) else None,
                "dependencies": [name for key, name in CHECKS.items() if control.get(key)],
            })
            if new_meta and control.get("templateId"):
                tid = str(control["templateId"])
                items[-1]["templateId"] = tid
                items[-1]["referenced_options"] = new_meta["sourceTemplates"].get(tid, {}).get("options", [])
        report["pages"].append({
            "terminal": page.get("terminalType"),
            "counts": dict(Counter(item["type"] for item in items)),
            "controls": items,
            "layout": layout_tree({c["flow"]["nodeId"]: c for c in controls}),
        })
    if template:
        report["target"] = inspect_target(template)
    return report


def source_texts(layout, pages):
    require(len(pages) == 1 and pages[0][0].get("terminalType") == "PC",
            "自动转换仅覆盖单个 PC 布局")
    page, rows = pages[0]
    require(rows, "源表没有控件")
    require(not any(page.get(key) for key in ("sourceCodeMap", "sysVariableMap", "compStyles"))
            and not layout.get("layoutDetail") and not layout.get("virtualLayout")
            and not layout.get("dataCrossLayout"), "源表包含额外样式、代码或布局")
    header = layout.get("formStyle", {})
    require(not any(header.get(key) for key in ("formHeader", "styleConfig", "styleDetail")),
            "需要核对源表表头和自定义样式")
    for field in rows:
        code = field.get("dataKey")
        require(field.get("type") == "Text" and field.get("flow", {}).get("parent") == "ROOT",
                "自动转换覆盖单行排列的普通单行文本。先用 inspect 获取其余控件和依赖")
        require(isinstance(code, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", code)
                and code not in SYSTEM and isinstance(field.get("title"), str)
                and bool(field["title"].strip()), f"无效或保留的字段编码 {code}")
        require(not any(field.get(key) for key in (
            "content", "ffExpress", "required", "readOnly", "disableEdit", "isHide",
            "isHideTitle", "scan", "unique", "isUnique", "isDefault", "hasDisplayFormat",
            "columnTypeSwitch", "styles", "describe", "readonlyTransLink", "singleRow",
            "titleLayout", "defaultValue",
        )) and field.get("display", True) and not field.get("layout", {}).get("hidden"),
                f"{code} 含需要手工核对的功能或样式")
        require(not ("defaultValue" in field and field["defaultValue"] is not None and field["defaultValue"] != ""),
                f"{code} 含默认值，需要手工核对")
        require(field.get("columnType", "VARCHAR") == "VARCHAR"
                and field.get("dataCount", 1) == 1 and not field.get("tableName")
                and field.get("groupId", "-1") == "-1", f"{code} 的数据类型或容器需要核对")
        length = field.get("maxLen")
        require(type(length) is int and 1 <= length <= 200
                and field.get("typeLen", length) == length, f"{code} 的文本长度需要核对")
    require(len({field["dataKey"] for field in rows}) == len(rows), "源字段编码重复")
    return rows


def field_label(model, title):
    model["name"] = title
    for key in ("i18nMessage", "name_i18n"):
        if key not in model:
            continue
        if key == "i18nMessage":
            model[key] = title
        elif isinstance(model[key], dict):
            model[key]["zh"] = title
        else:
            translations = json.loads(model[key] or "{}")
            translations["zh"] = title
            model[key] = dump(translations)


def convert(source, template, output):
    layout, pages = source_pages(source)
    fields = source_texts(layout, pages)
    files = read_zip(template)
    version, dm_path, form_path, dm, form = target_structure(files)
    from preflight import require_clean_base
    require_clean_base({path.split("/", 1)[1]: data for path, data in files.items()})
    require(version == "8.6.51", "当前自动转换按 8.6.51 包结构实现")
    require(len(dm["bizSchema"]) == 1, "模板必须只有一个业务模型")
    schema = dm["bizSchema"][0]
    require(schema["name"] == layout["name"] and not schema.get("subSchema"),
            "请用同名、无子表的新应用作转换模板")
    require(not any(dm.get(key) for key in (
        "bizButtonModels", "bizDataRuleModels", "businessRule",
        "businessRuleDecisionModels", "businessRuleSource",
    )) and not schema.get("bizDataRuleModels"), "模板含数据规则、动作流或按钮")
    workflow = json.loads(files[entry(files, ".workflow.json")])
    require(workflow.get("processTemplateMetadas") == [], "模板含审批流程")
    sheets = [sheet for sheet in form["bizSheets"] if sheet["formType"] == "DEFAULT_SHEET"]
    require(len(sheets) == 1 and all(not sheet.get("published") for sheet in form["bizSheets"]
            if sheet not in sheets), "模板含多个业务表单或启用的打印模板")
    sheet = sheets[0]
    require(sheet["published"] and not sheet.get("existDraft"), "请导出已发布且没有改动草稿的模板")
    for flag in ("draftActionsJson", "publishedActionsJson", "draftHtmlJson", "publishedHtmlJson"):
        require(not json.loads(sheet.get(flag) or "null"), f"模板包含 {flag} 自定义内容")
    codes = [field["dataKey"] for field in fields]
    properties = {prop["code"]: prop for prop in schema["properties"] if prop["code"] not in SYSTEM}
    require(set(properties) == set(codes), "模板的自定义字段编码必须与 WEF 一致")
    attrs = json.loads(sheet["publishedAttributesJson"])
    require(json.loads(sheet["draftAttributesJson"]) == attrs, "模板草稿与已发布控件不同")
    view = json.loads(sheet["publishedViewJson"])
    require(json.loads(sheet["draftViewJson"]) == view, "模板草稿与已发布布局不同")
    require(all(len(row) == 1 for row in view) and
            [row[0] for row in view if attrs[row[0]]["type"] != 203] == codes,
            "模板可见控件的顺序或布局与源表不一致")
    require(set(attrs) == {row[0] for row in view}, "模板含未纳入布局的控件")

    # Refuse packages where related metadata would also need renaming.
    other_entries = {key: value for key, value in files.items() if key not in (dm_path, form_path)}
    for code in codes:
        token = re.compile(rb"(?<![A-Za-z0-9_])" + code.encode() + rb"(?![A-Za-z0-9_])")
        require(not any(token.search(data) for data in other_entries.values()),
                f"{code} 被列表、应用权限或其他包文件引用，请使用干净模板")
    for field in fields:
        code = field["dataKey"]
        prop = properties[code]
        widget = attrs[code]
        options = widget["options"]
        storage = json.loads(prop["options"])
        require(prop["propertyType"] == "SHORT_TEXT" and widget["type"] == 1
                and not any(prop.get(key) for key in ("virtualField", "enableEncrypt", "repeated",
                                                     "relativeCode", "quoteCodes", "defaultValue"))
                and options.get("visible") is True and options.get("labelVisible") is True
                and options.get("span") == 24
                and not any(options.get(key) for key in (
                    "dataItemName", "dataItemType", "dictionaryData", "widgetType", "enableMask",
                    "displayFormula", "readonlyFormula", "readonlyCondition", "requiredFormula",
                    "verifyFormula", "defaultValue", "onChange", "regexp", "regexpText",
                    "noRepeat", "dataLinkage", "shortTextStitch", "isScan", "style", "aiAutoFill",
                )), f"{code} 不是普通、可编辑的单行文本模板控件")
        title, length = field["title"], field["maxLen"]
        field_label(prop, title)
        field_label(options, title)
        storage["maxLength"] = length
        prop["options"] = dump(storage)
        prop["propertyLength"] = length
        options["maxLength"] = length
        options["placeholder"] = field.get("placeholder", "")
        if "maxLength" in widget.get("historyOpt", {}):
            widget["historyOpt"]["maxLength"] = length
    sheet["draftAttributesJson"] = sheet["publishedAttributesJson"] = dump(attrs)
    files[dm_path], files[form_path] = dump(dm).encode(), dump(form).encode()
    output = Path(output)
    require(output.suffix.lower() == ".zip", "输出文件须以 .zip 结尾")
    with ZipFile(output, "x", compression=8) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    require(read_zip(output) == files, "生成 ZIP 的成员读回校验失败")
    return {"status": "待导入验收", "fields": codes, "file": str(output)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    audit = sub.add_parser("inspect")
    audit.add_argument("source", type=Path)
    audit.add_argument("--template", type=Path)
    write = sub.add_parser("convert")
    write.add_argument("source", type=Path)
    write.add_argument("--template", type=Path, required=True)
    write.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = (inspect(args.source, args.template) if args.command == "inspect"
                  else convert(args.source, args.template, args.output))
    except (BadZipFile, OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
        print(str(error), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
