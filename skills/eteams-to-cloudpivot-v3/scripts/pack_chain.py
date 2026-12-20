"""Generate CloudPivot 8.6.51 application trial packages from linked Weaver layouts."""
import argparse
import copy
import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from wef_subtables import SUBTABLE_TYPE, build_subtable, table_label, make_property
from migration_rules import RULES, active, audit_field, target_signature, MAPPINGS
from layout import layout_tree, child_ids
from preflight import require_clean_base, scan_hazards, visibility_scope, is_approved_builtin_base
from native_defaults import native_rules
from validate_migration import check_readback, verify_source_coverage
from field_codes import normalize_fields, validate_property_codes

VERSION = "8.6.51"
CODE = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")
FIELD_NAMES = RULES["fields"]

def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def uid():
    return uuid4().hex


def read_package(path):
    with ZipFile(path) as archive:
        entries = [item for item in archive.infolist() if not item.is_dir()]
        if sum(item.file_size for item in entries) > 64 * 1024 * 1024:
            raise ValueError(f"{path}: ZIP 解压后超过 64 MiB")
        if any(not item.filename.split("/")[0] or item.filename.split("/")[0] in {".", ".."} or "\\" in item.filename.split("/")[0] for item in entries):
            raise ValueError(f"{path}: ZIP 根目录异常")
        if len({item.filename.split("/")[0] for item in entries}) != 1:
            raise ValueError(f"{path}: ZIP 应只有一个根目录")
        members = {}
        for item in entries:
            part = item.filename.split("/", 1)
            if len(part) != 2 or any(piece in {"", ".", ".."} for piece in part[1].split("/")):
                raise ValueError(f"{path}: ZIP 含异常路径")
            if "\\" in part[1] or part[1] in members:
                raise ValueError(f"{path}: ZIP 有重复或异常成员")
            members[part[1]] = archive.read(item)
    if members["version.md"].decode().strip() != VERSION:
        raise ValueError(f"{path}: 需要云枢 {VERSION}")
    return members


def native_controls(packages):
    protos = {}
    for package in packages:
        properties = {}
        for path, data in package.items():
            if path.endswith(".dm.json"):
                for schema in json.loads(data)["bizSchema"]:
                    for prop in schema["properties"]:
                        properties[schema["code"], prop["code"]] = prop
        for path, data in package.items():
            if path.endswith(".form.json"):
                for sheet in json.loads(data)["bizSheets"]:
                    widgets = json.loads(sheet.get("draftAttributesJson") or
                                         sheet.get("publishedAttributesJson") or "{}")
                    for key, widget in widgets.items():
                        prop = properties.get((sheet["schemaCode"], key))
                        if prop and not prop.get("defaultProperty") and widget["type"] != 100:
                            label = prop["propertyTypeName"]
                            wtype = widget["type"]
                            signature = (wtype, prop["propertyType"])
                            protos.setdefault(signature, (widget, prop))
                            shadow = properties.get((sheet["schemaCode"],key+"_key"))
                            if prop.get("optionProperty") and shadow and shadow.get("optionsKeyProperty") and json.loads(shadow.get("options") or "{}")=={"isOptionsKeyProperty":True}:
                                protos.setdefault(("option_key",wtype,prop["propertyType"]),shadow)
                            # Distinguish phone/image/sign from their shared data property type.
                            aliases = {1:"短文本", 24:"电话", 9:"附件", 10:"图片", 15:"手写签名", 2:"长文本"}
                            if wtype in aliases:
                                label = aliases[wtype]
                            if wtype not in (89, 90, 252, 253, 254) and (label not in protos or widget["options"].get("optionsSet")):
                                protos[label] = (widget, prop)
                        elif widget["type"] == 202:
                            protos.setdefault("描述说明", (widget, None))
    # 8.6.51 published native samples: radio and dropdown-single use the
    # same SHORT_TEXT options-key schema; checkbox and dropdown-multi use
    # the same LONG_TEXT schema (identical non-identity properties).
    for source, equivalent, storage in (
        ((5, "RADIO"), (7, "DROPDOWN_BOX"), "SHORT_TEXT"),
        ((6, "CHECKBOX"), (19, "DROPDOWN_MULTI_BOX"), "LONG_TEXT"),
    ):
        key = ("option_key", *source)
        candidate = protos.get(("option_key", *equivalent))
        if key not in protos and source in protos and protos[source][1].get("optionProperty") and candidate:
            if candidate.get("propertyType") == storage and candidate.get("optionsKeyProperty") is True and not candidate.get("optionProperty"):
                protos[key] = candidate
    return protos


def read_wef(path):
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    if doc.get("source") == "eteams-old-form":
        from old_api_pack import read_old
        from bridge import evidence
        form, nodes = read_old(doc)
        form["_evidence"] = evidence(doc)
        return form, nodes
    if doc.get("source") == "eteams-new-form":
        from new_form import read_new
        layout, pages, meta = read_new(doc)
        pc = [rows for page, rows in pages if page.get("terminalType") == "PC"]
        if len(pc) != 1:
            raise ValueError(f"{path}: 需要一个已验证 PC 布局")
        source = dict(layout, formId=meta["formId"], _sourceFormat=meta["sourceFormat"],
                      _sourceTemplates=meta["sourceTemplates"], _apiPending=meta["pending"])
        controls = {}
        for config in pc[0]:
            node = config["flow"]["nodeId"]
            if node in controls:
                raise ValueError(f"{path}: 源控件标识重复")
            controls[node] = config
        layout_tree(controls)
        return source, controls
    if doc.get("source") == "cloudpivot-form-config":
        raise ValueError("云枢配置 JSON 是目标核对材料，不能作为泛微源表打包")
    source = doc["formLayoutVersion"]
    pages = [page for page in source["pageLayouts"] if page.get("terminalType") == "PC"]
    if len(pages) != 1:
        raise ValueError(f"{path}: 需要一个 PC 源布局")
    controls = {}
    for component in pages[0]["comps"]:
        raw = component.get("config")
        config = component.get("configMap")
        if raw:
            parsed = json.loads(raw)
            if config is not None and config != parsed:
                raise ValueError(f"{path}: 控件配置的两个版本不一致")
            config = parsed
        if not component.get("deleteType") and config and not config.get("isDelete"):
            node = config["flow"]["nodeId"]
            if node in controls:
                raise ValueError(f"{path}: 源控件标识重复")
            controls[node] = config
    return source, controls


def field_formula(widget, expression):
    mark = "field-" + uid()[:8]
    render = lambda match: f"<{mark}>{match.group(1)}</{mark}>"
    value = encode({"editorMark": mark, "formula": expression,
                    "editorText": re.sub(r"{([A-Za-z][A-Za-z0-9_]*)}", render, expression)})
    widget["options"]["shortTextStitch"] = value
    widget.setdefault("historyOpt", {})["shortTextStitch"] = value


def apply_choice(control, widget, prop_options, rows):
    settings = widget["options"]
    labels = ";".join(row["label"] for row in rows)
    option_set = {"dictionary": {}, "businessModel": {}, "optionsType": "custom", "custom": [
        {"code": row["value"], "value": row["label"], "name_i18n": encode({"zh": row["label"]})}
        for row in rows
    ]}
    uses_native_set = bool(settings.get("optionsSet"))
    if uses_native_set:
        native = settings["optionsSet"]
        settings["optionsSet"] = encode(option_set) if isinstance(native, str) else option_set
        prop_options["optionsSet"] = option_set
        old = settings.get("options", "")
        settings["options"] = option_set if isinstance(old,dict) else encode(option_set) if str(old).startswith("{") else labels
    else:
        settings["options"] = labels
        if any(row["label"] != row["value"] for row in rows):
            control["audit"].append({"kind": "option_storage", "field": widget["key"],
                                     "sourceOptions": rows, "detail": "目标样本按选项名称保存"})
    if "options" in prop_options or not uses_native_set:
        prop_options["options"] = settings["options"]
    defaults = [row["label"] for row in rows if row.get("default")]
    if len(defaults) == 1:
        settings["defaultValue"] = defaults[0]
        prop_options["defaultValue"] = defaults[0]
    if any(row.get("color") for row in rows):
        control["audit"].append({"kind": "option_color", "field": widget["key"],
                                 "sourceOptions": rows, "detail": "选项配色需导入验收"})


class InlineText(HTMLParser):
    """Keep text and the formatting used by the source's static captions."""
    tags = {"p", "span", "strong", "em", "br"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.tags:
            return
        style = dict(attrs).get("style", "").strip()
        if re.fullmatch(r"(?:text-align:(?:left|center|right)|font-size:[0-9]{1,2}px);?", style):
            self.parts.append(f'<{tag} style="{style}">')
        else:
            self.parts.append(f"<{tag}>")

    def handle_endtag(self, tag):
        if tag in self.tags and tag != "br":
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        self.parts.append(html.escape(data))


def plan_model(form, controls, spec, all_codes, protos, group_template, title_template):
    app_code = spec["code"]
    attrs = {title_template["key"]: copy.deepcopy(title_template)}
    attrs[title_template["key"]]["options"].update(name=form["name"], name_i18n={"zh": form["name"]})
    props, links, audit, visited = [], [], [], set()
    state = {"audit": audit}
    for issue in form.get("_apiPending", []):
        if issue.get("kind") == "old_selection_mode_unverified" and "f_"+str(issue.get("fieldId")) in spec.get("selectionModes",{}):
            continue
        audit.append({"kind": "api_source_pending", "field": "@form", "detail": issue})
    controls = copy.deepcopy(controls)
    form["_fieldCodeMapping"] = normalize_fields(controls, spec)
    used_codes = set()
    mode_overrides=spec.get("selectionModes",{})
    if not isinstance(mode_overrides,dict) or any(v not in ("single","multi") for v in mode_overrides.values()):
        raise ValueError("selectionModes 必须为字段编码到 single/multi 的映射")
    applied_modes=set()

    def label_widget(template, key, label):
        widget = copy.deepcopy(template)
        opts = widget["options"]
        widget["key"] = key
        if "code" in widget: widget["code"] = key
        opts.update(name=label, name_i18n={"zh": label}, span=24)
        attrs[key] = widget
        return widget

    def description(label, source_html=None):
        key = "description" + uid()[:12]
        widget = label_widget(protos["描述说明"][0], key, label)
        parser = InlineText()
        parser.feed(source_html or f"<p>{html.escape(label)}</p>")
        value = ["".join(parser.parts)]
        widget["options"].update(name=value, name_i18n={"zh": encode(value)})
        return key

    def add_field(c, code=None, label=None, force_type=None, child_schema=None):
        key = code or c.get("dataKey")
        if not isinstance(key, str) or not CODE.fullmatch(key) or key in used_codes:
            raise ValueError(f"{form['name']}: 无效或重复字段编码 {key!r}")
        used_codes.add(key)
        name = label or c.get("title") or c.get("name")
        source_type = c["type"]
        if key in mode_overrides:
            if source_type not in ("Employee","Department","FormData","Customer"):
                raise ValueError(f"{key}: 不支持此控件的单多选覆盖")
            c=dict(c,isSingle=mode_overrides[key]=="single")
            applied_modes.add(key)
            audit.append({"kind":"user_verified_selection_mode","field":key,"source":mode_overrides[key]})
        native_name = force_type or FIELD_NAMES.get(source_type)
        signature = target_signature(c) if not force_type else None
        if signature:
            native_name = signature
        elif source_type in MAPPINGS and not force_type and source_type not in ("SerialNum",):
            audit.append({"kind": "mapping_mode_or_semantics_unverified", "field": key, "source": source_type})
        target = all_codes.get(str(c.get("sformId"))) if child_schema is None else None
        is_multi = key in spec.get("multiRelations", []) or c.get("isSingle") is False
        if source_type == "Customer":
            # Customer is a dedicated external CRM selector, not free text.
            # dataCount=1 supports a single-selection candidate, not verified
            # business semantics. Never bind a sample's arbitrary customer model.
            if key not in mode_overrides:
                if c.get("dataCount") != 1:
                    raise ValueError(f"{key}: 关联客户单多选需要确认")
                is_multi = False
                audit.append({"kind":"customer_selection_mode_unverified","field":key,"source":"dataCount=1","candidate":"single"})
            native_name = "关联多选" if is_multi else "关联单选"
            if native_name not in protos:
                raise ValueError(f"{key}: 缺少原生客户关联候选 {native_name}")
            target = None
            audit.append({"kind":"customer_model_binding_required","field":key,"sourceType":"Customer",
                          "targetControl":native_name,"detail":"待绑定实际客户模型，过滤条件与新增客户行为待配置"})
        elif source_type == "FormData":
            native_name = "关联多选" if is_multi else "关联单选"
            if native_name not in protos:
                raise ValueError(f"{key}: 缺少关联控件原生样本 {native_name}，不降级为其他类型")
            if not target:
                audit.append({"kind":"relation_binding_required","field":key,
                              "detail":c.get("formName") or c.get("name"),
                              "sourceFormId":c.get("sformId"),"multipleRequested":is_multi,
                              "targetControl":native_name})
        elif source_type == "Flow":
            native_name = "短文本"
            audit.append({"kind": "external_dependency", "field": key,
                          "detail": c.get("formName") or c.get("name"),
                          "sourceFormId": c.get("sformId")})
        elif source_type == "SerialNum":
            audit.append({"kind": "serial_number_semantics_unverified", "field": key})
        if source_type == "Department" and not signature:
            # Keep the selector family. Unknown cardinality is a draft assumption only.
            signature = native_name = (60, "DEPARTMENT_SELECTOR")
            audit.append({"kind":"department_mode_unverified","field":key,"candidate":"single"})
        if source_type in ("Phone", "Sign") and native_name not in protos:
            raise ValueError(f"{key}: 缺少原生控件 {native_name}，禁止替换为文本")
        if source_type in ("Employee","Department") and signature and native_name not in protos:
            raise ValueError(f"{key}: 缺少已确认人员/部门单多选原生样本 {native_name}")
        if source_type in ("Select", "SelectMultiple", "RadioBox", "CheckBox") and native_name not in protos:
            raise ValueError(f"{key}: 缺少原生{source_type}控件，不转换成下拉框")
        if native_name not in protos:
            native_name = ("人员单选" if source_type == "Employee" else "短文本")
            audit.append({"kind": "control_substitution", "field": key,
                          "source": source_type, "target": native_name})
        if native_name not in protos:
            raise ValueError(f"{key}: 缺少原生控件样本 {native_name}")
        widget, prototype = protos[native_name]
        if isinstance(native_name, tuple):
            native_name = {1:"短文本", 2:"长文本", 3:"日期", 4:"数值", 28:"时间", 24:"电话"}.get(widget["type"], prototype["propertyTypeName"])
        if source_type == "Sign":
            audit.append({"kind": "signature_runtime_unverified", "field": key})
        if signature and (widget["type"], prototype["propertyType"]) != signature:
            if source_type in ("Select", "SelectMultiple", "RadioBox", "CheckBox"):
                raise ValueError(f"{key}: choice signature mismatch {signature}")
            audit.append({"kind": "native_signature_mismatch", "field": key, "expected": signature})
        # Fail if a sample contains executable/custom binding settings that are not
        # covered by the cleanup below; do not carry these from another business form.
        cleaned = {"shortTextStitch", "verifyFormula", "requiredFormula", "readonlyCondition",
                   "displayFormula", "onChange", "mappings", "defaultValue", "dataLinkage",
                   "noRepeat", "regexp", "regexpText", "aiAutoFill"}
        for issue in scan_hazards({"widget": widget, "prop": prototype}):
            if issue["key"] not in cleaned:
                raise ValueError(f"{key}: 原生样本包含未处理的活动配置 {issue['path']}")
        if source_type == "Number" and c.get("currencyLabel"):
            unit = c["currencyLabel"]
            if unit == "人民币" or (isinstance(unit, str) and re.fullmatch("[A-Z]{3}", unit)):
                if unit not in name:
                    name = f"{name}（{unit}）"
        label_widget(widget, key, name)
        widget = attrs[key]
        settings = widget["options"]
        prop = copy.deepcopy(prototype)
        prop_options = json.loads(prop["options"] or "{}")
        prop.update(id=uid(), code=key, name=name, name_i18n=encode({"zh": name}),
                    i18nMessage=name, schemaCode=child_schema or app_code, defaultProperty=False, published=True,
                    defaultValue=None, quoteCodes=[], propertyEmpty=False, createdBy=None, modifiedBy=None)
        # Native control Tips are user-facing help, not a placeholder or default value.
        help_text = c.get("describe")
        if active(help_text):
            if isinstance(help_text,str) and "tips" in settings:
                settings["tips"] = html.escape(help_text, quote=False)
                audit.append({"kind":"field_help_runtime_unverified","field":key,
                              "source":help_text,"targetProperty":"tips"})
            else:
                audit.append({"kind":"field_help_unmapped","field":key,"source":help_text})
        elif "tips" in settings and isinstance(settings["tips"],str):
            settings["tips"] = ""
        settings.update(visible=bool(c.get("display", True) and not c.get("isHide")),
                        readonlyFormula=bool(c.get("readOnly") or c.get("disableEdit")),
                        labelVisible=not c.get("isHideTitle", False))
        for opt in ("shortTextStitch", "verifyFormula", "requiredFormula", "readonlyCondition",
                    "displayFormula", "onChange", "mappings", "defaultValue", "dataLinkage",
                    "noRepeat", "regexp", "regexpText", "aiAutoFill"):
            if opt in settings:
                settings[opt] = False if opt == "noRepeat" else [] if opt == "defaultValue" and isinstance(settings[opt],list) else ""
            if opt in prop_options:
                prop_options[opt] = False if opt == "noRepeat" else [] if opt == "defaultValue" and isinstance(prop_options[opt],list) else ""
            if opt in widget.get("historyOpt", {}):
                widget["historyOpt"][opt] = False if opt == "noRepeat" else ""
        # A native sample supplies shape, not business bindings or constraints.
        for k in ("relativeCode", "relativePropertyCode", "relativeQuoteCode"):
            if k in prop:
                prop[k] = None
        if source_type in ("FormData", "Customer"):
            # Keep the original native association control, but never reuse a sample's binding.
            for k in ("schemaCode","queryCode","displayField","relativePropertyMatchCode","relativeMainPropertyMatchCode","mainTableCode","subTableCode","searchFormula","conditions","mobileConditions","defaultVal","mappings"):
                if k in settings: settings[k]=""
                if k in prop_options: prop_options[k]=""
            if "showField" in settings: settings["showField"]=[]
        else:
            for k in ("schemaCode", "queryCode", "displayField"):
                if k in settings:
                    settings[k] = ""
                if k in prop_options:
                    prop_options[k] = ""
        # Keep defaults cleared even for prototype properties that use a top-level flag.
        for k in ("repeated", "enableEncrypt", "virtualField"):
            if active(prop.get(k)):
                audit.append({"kind": "native_property_constraint_unverified", "field": key, "source": {k: prop[k]}})
        if c.get("required"):
            settings["requiredFormula"] = "true"
            widget.setdefault("historyOpt", {})["requiredFormula"] = "true"
        if native_name in ("短文本", "长文本"):
            length = c.get("maxLen") or c.get("typeLen") or prop.get("propertyLength")
            if native_name == "短文本":
                length = min(length if isinstance(length, int) and length > 0 else 200, 200)
            else:
                length = length if isinstance(length, int) and length > 0 else 2000
            settings.update(maxLength=length, placeholder=c.get("placeholder", ""))
            prop_options["maxLength"] = prop["propertyLength"] = length
            widget.setdefault("historyOpt", {})["maxLength"] = length
        if native_name == "日期":
            date_fmt = "YYYY-MM-DD HH:mm:ss" if "HH" in c.get("format", "") else "YYYY-MM-DD"
            settings.update(format=date_fmt, format1=date_fmt)
            prop_options["format"] = date_fmt
        if source_type == "Time":
            if native_name == "时间":
                for opt in ("format", "format1"):
                    if opt in settings:
                        settings[opt] = c.get("format", "HH:mm:ss")
                    if opt in prop_options:
                        prop_options[opt] = c.get("format", "HH:mm:ss")
            else:
                settings["placeholder"] = c.get("format", "HH:mm:ss")
        if native_name == "数值":
            if c.get("isDelimiter"):
                settings["format"] = prop_options["format"] = "percentile"
            else:
                settings["format"] = prop_options["format"] = "none"
            if c.get("currencyLabel"):
                settings["format1"] = settings["format"]
        if source_type in ("Select", "SelectMultiple", "RadioBox", "CheckBox"):
            rows = [{"label": str(x["name"]), "value": str(x["valueKey"]),
                     "default": bool(x.get("defOption")), "color": (x.get("styleConfig") or {}).get("OptionBackground")}
                    for x in c.get("options", [])]
            tid = str(c.get("templateId") or "")
            if tid and form.get("_sourceFormat") == "eteams-new-form":
                template = form.get("_sourceTemplates", {}).get(tid)
                template_invalid = any(str(i.get("templateId")) == tid for i in form.get("_apiPending", []))
                if template and not template_invalid:
                    from_api = template["options"]
                    if rows and [(r["label"], r["value"]) for r in rows] != [(r["label"], r["value"]) for r in from_api]:
                        audit.append({"kind": "api_inline_template_conflict", "field": key, "templateId": tid})
                    elif not rows:
                        rows = copy.deepcopy(from_api)
                else:
                    audit.append({"kind": "api_template_missing_or_complex", "field": key, "templateId": tid})
            rows = spec.get("options", {}).get(key, rows)
            if c.get("hasTemplate") and not rows:
                audit.append({"kind": "missing_choice_template", "field": key,
                              "detail": c.get("templateName")})
            apply_choice(state, widget, prop_options, rows)
        if source_type == "FormData" and target:
            settings.update(schemaCode=target, queryCode=target, displayField="name",
                            relativePropertyMatchCode="name",
                            linkMode=bool(c.get("viewDataDetail", True)))
            prop_options.update(schemaCode=target, queryCode=target, displayField="name",
                                relativePropertyMatchCode="name", linkMode=settings["linkMode"])
            prop.update(relativeCode=target, relativePropertyCode="name")
            links.append({"field": key, "targetModel": target, "targetView": target,
                          "multipleRequested": is_multi})
        expression = spec.get("formulas", {}).get(key) if child_schema is None else None
        if expression:
            field_formula(widget, expression)
        elif c.get("ffExpress"):
            audit.append({"kind": "missing_formula", "field": key, "source": c["ffExpress"]})
        if c.get("unique") or c.get("isUnique"):
            # Conflicting source flags must not silently impose a new restriction.
            if not ("unique" in c and "isUnique" in c and bool(c["unique"]) != bool(c["isUnique"])):
                settings["noRepeat"] = True
        prop["options"] = encode(prop_options)
        audit_field(c, widget, prop, audit)
        if source_type == "FormData" and target:
            audit.append({"kind": "relation_runtime_unverified", "field": key, "target": target})
        if expression:
            audit.append({"kind": "formula_runtime_unverified", "field": key, "source": expression})
        props.append(prop)
        if prop.get("optionProperty"):
            shadow=protos.get(("option_key",widget["type"],prop["propertyType"]))
            if shadow is None:
                raise ValueError(f"{key}: 原生选项控件缺少选项编码字段样本")
            shadowkey=key+"_key"
            if shadowkey in used_codes or not CODE.fullmatch(shadowkey):
                raise ValueError("选项编码字段冲突："+shadowkey)
            used_codes.add(shadowkey)
            sk=make_property(shadow,shadowkey,name+"-选项编码",child_schema or app_code)
            sk.update(defaultValue=None,relativeCode=None,relativePropertyCode="",relativeQuoteCode=None)
            props.append(sk)
        return key

    raw_style = form.get("formStyle", {}).get("styleConfig") or "{}"
    style = json.loads(raw_style) if isinstance(raw_style, str) else raw_style
    form_proportion = style.get("formLayout", {}).get("typeSetting", {}).get("proportion")

    def render_siblings(ids, parent, depth):
        rows = []
        pending = []
        row_offset = None

        def flush():
            if len(pending) > 1 and sum(span for _, span in pending) == 24:
                for key, span in pending:
                    attrs[key]["options"]["span"] = span
                rows.append([key for key, _ in pending])
            else:
                rows.extend([key] for key, _ in pending)
                if pending and sum(span for _, span in pending) != 24:
                    audit.append({"kind":"direct_row_width_unverified", "field":pending[0][0],
                                  "source": [span for _,span in pending]})
            pending.clear()

        for node in ids:
            c = controls[node]
            rendered = render(node, parent, depth)
            layout = c.get("layout") or {}
            offset = layout.get("offsetTop")
            proportion = c.get("columnRatio") or form_proportion
            keep_in_row = (
                len(rendered) == 1 and len(rendered[0]) == 1
                and c.get("dataKey") == rendered[0][0]
                and type(offset) in (int, float)
                and str(proportion) in {"2", "3", "4", "5", "6", "7", "8", "9", "10", "11"}
                and not any((c.get("singleRow"), layout.get("wrapped"), layout.get("hidden")))
                and c.get("display", True)
            )
            if not keep_in_row:
                flush()
                rows.extend(rendered)
                continue
            span = 2 * int(proportion)
            if offset != row_offset or sum(width for _, width in pending) + span > 24:
                flush()
            row_offset = offset
            pending.append((rendered[0][0], span))
        flush()
        return rows

    def render(node, parent, depth=0):
        if depth > 25 or node in visited:
            raise ValueError(f"{form['name']}: 循环或重复布局节点")
        c = controls[node]
        f = c["flow"]
        if f["parent"] != parent:
            raise ValueError(f"{form['name']}: 布局父节点不匹配")
        visited.add(node)
        typ = c["type"]
        ids = child_ids(c)
        if typ in ("Collapse", "InternalContainer", "MultiColumn", "ColumnTwo", "ColumnThree", "SimpleText"):
            audit.append({"kind": "layout_runtime_unverified", "field": c.get("title") or c.get("name") or node, "source": typ})
        if typ in ("Collapse", "InternalContainer", "MultiColumn", "ColumnTwo", "ColumnThree"):
            if typ in ("MultiColumn", "ColumnTwo", "ColumnThree"):
                children = [render(child, node, depth + 1) for child in ids]
                if children and all(len(rows) == 1 and len(rows[0]) == 1 for rows in children):
                    row = [rows[0][0] for rows in children]
                    for idx, key in enumerate(row):
                        attrs[key]["options"]["span"] = (idx + 1) * 24 // len(row) - idx * 24 // len(row)
                    return [row]
                audit.append({"kind":"column_slots_not_preserved", "field": c.get("dataKey") or node,
                              "source": {"columns":len(children), "rowsPerColumn":[len(r) for r in children]}})
                return [row for column in children for row in column]
            rows = render_siblings(ids, node, depth + 1)
            if typ == "Collapse":
                key = "group" + uid()[:12]
                widget = label_widget(group_template, key, c.get("title") or c.get("name"))
                widget["options"].update(expandable=True, expand=bool(c.get("closeCollapse", True)))
                return [[key], *rows]
            return rows
        if typ in ("SimpleText", "Paragraph"):
            audit.append({"kind": "description_style_unverified", "field": c.get("dataKey") or node})
            return [[description("", c.get("content", ""))]]
        if typ in ("Container", "TabControl"):
            audit.append({"kind": "nested_layout_unverified", "field": c.get("dataKey") or node, "source": typ,
                          "detail": "草稿仅保留顺序，原生嵌套容器/标签页需非空样本验证"})
            return render_siblings(ids, node, depth + 1)
        if typ in ("DivideLine", "CustomPage"):
            audit.append({"kind": "layout_control_unverified", "field": c.get("dataKey") or node, "source": typ})
            return [[description(c.get("title") or c.get("name") or typ)]]
        if typ == "QrAndBarCode" and not c.get("dataKey"):
            title = c.get("title")
            label = (title.get("nameAlias") or title.get("value")) if isinstance(title, dict) else title
            audit.append({"kind":"display_code_control_unverified","field":node,"source":typ,
                          "detail":"显示型二维码/条形码，无数据项编码；仅授权草稿可用说明占位"})
            return [[description(f"{label or c.get('name') or typ}（二维码/条形码待实现）")]]
        if typ == "OldEditableDetail":
            key, name = c["dataKey"], c["title"]
            if key in used_codes or not CODE.fullmatch(key):
                raise ValueError("老版明细表编码冲突：" + key)
            if (201, "CHILD_TABLE") not in protos:
                raise ValueError("缺少原生可编辑子表样本 (201, CHILD_TABLE)")
            used_codes.add(key)
            tw, tp = protos[(201, "CHILD_TABLE")]
            for hazard in scan_hazards({"widget":tw,"prop":tp}):
                if hazard["key"] not in {"defaultValue","displayFormula","onAddRow","onDeleteRow"}:
                    raise ValueError("原生子表样本含未处理配置："+hazard["path"])
            prop = make_property(tp, key, name, app_code)
            child = prop["subSchema"]
            child.update(id=uid(), code=key, name=name, i18nMessage=name,
                         name_i18n=encode({"zh":name}), parentCode=app_code, parentSchema=None,
                         createdBy=None, modifiedBy=None, published=True, bizDataRuleModels=[],
                         businessRuleEnable=False, summary=encode([{"code":"name","isDataItem":1}]))
            child["properties"] = [make_property(p,p["code"],p["name"],key)
                                   for p in child["properties"] if p.get("defaultProperty")]
            prop.update(defaultValue=None,relativeCode=None,relativePropertyCode=None,relativeQuoteCode=None)
            widget = copy.deepcopy(tw)
            widget.update(key=key, columns=[])
            if "code" in widget: widget["code"] = key
            opts = widget["options"]
            opts.update(name=name,name_i18n={"zh":name},span=24,visible=True,labelVisible=not c.get("isHideTitle", False),
                        readonlyFormula=False,editable=True,showAllEdit=False,
                        schemaCode="",queryCode="",onAddRow="",onDeleteRow="",sheetCustomBtns="",
                        importFormRelevanceForm="",sheetFiters=[],defaultSort=[],headGroup=[],
                        displayFormula="",defaultValue="",summary=[{"code":"name","isDataItem":1}])
            try:
                rows = int(c.get("defaultRows") or 0)
                if not 0 <= rows <= 100:
                    raise ValueError()
            except (ValueError,TypeError):
                rows = 0
                audit.append({"kind":"old_default_rows_unverified","field":key})
            opts["rows"] = str(rows) if isinstance(tw["options"].get("rows"),str) else rows
            if c.get("required"):
                opts["requiredFormula"]="true"
            else:
                opts["requiredFormula"]=""
            widths = c.get("columnWidths") or []
            for idx, col in enumerate(c["columns"]):
                before=len(props)
                colkey = add_field(col,child_schema=key)
                entry, storage = attrs.pop(colkey), props[before:]
                del props[before:]
                entry["parentKey"]=key
                entry["options"]["editable"]=not entry["options"]["readonlyFormula"]
                if isinstance(widths,list) and idx<len(widths):
                    try:
                        width=float(widths[idx])
                        if 0<width<=10000: entry["width"]=round(width)
                    except (TypeError,ValueError): pass
                child["properties"].extend(storage)
                widget["columns"].append(entry)
            if not widget["columns"]:
                raise ValueError("老版明细表无可迁移列：" + key)
            attrs[key]=widget
            props.append(prop)
            audit.append({"kind":"old_editable_detail_runtime_unverified","field":key,
                          "columns":[v["key"] for v in widget["columns"]],"defaultRows":rows})
            return [[key]]
        if typ == "SubTable":
            label = table_label(c)
            dataset = c.get("dataset", {})
            audit.append({"kind": "external_view", "field": label,
                          "detail": dataset.get("text"), "sourceFormId": dataset.get("id")})
            if spec.get("stageSubTables"):
                widget, prop = build_subtable(
                    c, app_code, protos, name=spec.get("subTableAliases", {}).get(label)
                )
                key = widget["key"]
                if key in used_codes:
                    raise ValueError(f"子表编码重复：{key}")
                used_codes.add(key)
                attrs[key] = widget
                props.append(prop)
                return [[key]]
            return [[description(f"{label}（数据源待绑定）")]]
        if typ == "DateRange":
            key = c["dataKey"]
            left = add_field(c, key, c["title"] + "（开始）", "日期")
            right = add_field(c, key + "_end", c["title"] + "（结束）", "日期")
            for k in (left, right):
                attrs[k]["options"]["span"] = 12
            audit.append({"kind": "split_date_range", "field": key, "fields": [left, right]})
            return [[left, right]]
        return [[add_field(c)]]

    layout_tree(controls)  # Validate hierarchy before rendering.
    root_nodes = [node for node, c in controls.items() if c["flow"]["parent"] == "ROOT"]
    view = [[title_template["key"]], *render_siblings(root_nodes, "ROOT", 0)]
    if visited != set(controls):
        raise ValueError(f"{form['name']}: 有未进入布局的源控件")
    for key, expression in spec.get("formulas", {}).items():
        names = set(re.findall(r"{([A-Za-z][A-Za-z0-9_]*)}", expression))
        if key not in used_codes or not names <= used_codes:
            raise ValueError(f"{form['name']}: 公式引用不存在 {key} {names - used_codes}")
    for page in form["pageLayouts"]:
        if page.get("terminalType") != "PC":
            audit.append({"kind": "non_pc_layout_unverified", "field": "@form", "source": page.get("terminalType")})
        for flag in ("sourceCodeMap", "sysVariableMap", "compStyles"):
            if active(page.get(flag)):
                audit.append({"kind": "source_page_configuration_unverified", "field": "@form", "source": flag})
    for flag in ("layoutDetail", "virtualLayout", "dataCrossLayout", "formStyle"):
        if active(form.get(flag)):
            audit.append({"kind": "source_form_configuration_unverified", "field": "@form", "source": flag})
    verify_source_coverage(controls, attrs, audit)
    if applied_modes != set(mode_overrides):
        raise ValueError("selectionModes 引用不存在的字段: "+str(set(mode_overrides)-applied_modes))
    top_codes = {p["code"] for p in props if not p.get("optionsKeyProperty")}
    if spec.get("titleField", "name") not in top_codes | {"name"}:
        raise ValueError("titleField 引用不存在的字段")
    if not set(spec.get("listFields", [])) <= top_codes:
        raise ValueError("listFields 引用不存在的字段")
    if not set(spec.get("options", {})) <= used_codes or not set(spec.get("multiRelations", [])) <= top_codes or not set(spec.get("formulas", {})) <= top_codes:
        raise ValueError("选项或多选关联计划引用不存在的字段")
    validate_property_codes(props)
    return attrs, view, props, links, audit


# Remap known identity values only, BEFORE injecting user fields or formulas.
# Unknown references remain unmodified and require review; never substitute substrings.
IDENTITY_KEYS = {"code", "appCode", "appPackageCode", "schemaCode", "modelCode", "queryCode",
                 "parentCode", "relativeCode", "bizSchemaCode", "sheetCode", "viewCode"}
ID_REFS = {"id", "appId", "appPackageId", "schemaId", "bizSchemaId", "modelId", "sheetId",
           "queryId", "viewId", "propertyId", "parentId"}
ACTOR_KEYS = {"createdBy", "modifiedBy", "creater", "modifier", "publishBy"}


def remap_base(base, old_code, new_code, new_name):
    docs = {p: json.loads(v) for p, v in base.items() if p.endswith(".json")}
    core = {p for p in docs if p == "manifest.json" or p.startswith("meta/")}
    id_map = {}
    def register(obj):
        value = obj.get("id")
        if isinstance(value, str) and re.fullmatch(r"[a-f0-9]{32}", value):
            id_map.setdefault(value, uid())
    manifest = docs["manifest.json"]
    permissions = manifest.get("permissions")
    for obj in (manifest, *manifest.get("bizModels", []), *manifest.get("modelGroups", [])):
        register(obj)
    if isinstance(permissions, dict):
        register(permissions.get("appPackage") or {})
    def register_schema(schema):
        register(schema)
        for prop in schema.get("properties", []):
            register(prop)
            if isinstance(prop.get("subSchema"), dict):
                register_schema(prop["subSchema"])
    for path in core:
        doc = docs[path]
        if isinstance(doc, dict):
            register(doc)
        if path.endswith(".dm.json"):
            for schema in doc.get("bizSchema", []):
                register_schema(schema)
            for rule in doc.get("businessRule",[]): register(rule)
        elif path.endswith(".form.json"):
            for sheet in doc.get("bizSheets", []):
                register(sheet)
        elif path.endswith(".view.json"):
            for query in doc.get("bizQuery", []):
                register(query)
                for key in ("queryColumns", "queryActions", "querySorts", "queryConditions"):
                    for item in query.get(key) or []:
                        register(item)
    def remap(value, key=None):
        if isinstance(value, dict):
            result = {k: remap(v, k) for k, v in value.items()}
            if value.get("code") == old_code:
                for k in ("name", "i18nMessage"):
                    if k in result:
                        result[k] = new_name
                if "name_i18n" in result:
                    original = result["name_i18n"]
                    labels = json.loads(original or "{}") if isinstance(original, str) else dict(original or {})
                    labels["zh"] = new_name
                    result["name_i18n"] = encode(labels) if isinstance(original, str) else labels
            return result
        if isinstance(value, list):
            return [remap(v, key) for v in value]
        if key in ACTOR_KEYS:
            return None
        if not isinstance(value, str):
            return value
        if key in ID_REFS and value in id_map:
            return id_map[value]
        if key in IDENTITY_KEYS and value == old_code:
            return new_code
        # Only deserialize known structural JSON, not arbitrary business text.
        if key and (key.endswith("Json") or key in {"options", "summary", "parentApp"}) and value.startswith(("{", "[")):
            try:
                nested = json.loads(value)
            except ValueError:
                return value
            return encode(remap(nested))
        return value
    result = {}
    for path, data in base.items():
        parts = path.split("/")
        if parts[-1].startswith(old_code + ".") and path.startswith("meta/"):
            parts[-1] = new_code + parts[-1][len(old_code):]
        new_path = "/".join(parts)
        if new_path in result:
            raise ValueError("基包文件名重映射冲突")
        result[new_path] = encode(remap(docs[path])).encode() if path in core else data
    return result


def app_package(base, form, spec, plan):
    attrs, grid, fields, links, audit = plan
    name, code = form["name"], spec["code"]
    old_code = json.loads(base["manifest.json"])["code"]
    if code == old_code:
        raise ValueError("目标应用编码不能与基包相同")
    files = remap_base(base, old_code, code, name)
    manifest = json.loads(files["manifest.json"])
    dm_path, form_path, view_path = [
        f"meta/{kind}/{code}.{kind}.json" for kind in ("dm", "form", "view")
    ]
    dm, screen, views = [json.loads(files[p]) for p in (dm_path, form_path, view_path)]
    builtin_base = is_approved_builtin_base(base)
    permissions = manifest.get("permissions")
    apps = [manifest]
    if isinstance(permissions, dict):
        permissions.update(permissionGroups=[], roles=None, departments=None)
        apps.append(permissions["appPackage"])
    # Native exports can carry permissions=null. Preserve that representation;
    # visibility is inherited only from a user-reviewed isolated template.
    for app in apps:
        app.update(groupId=None, appDescription="来自泛微表单配置的迁移表单，待管理员验收。")
        app.update(visibility_scope(manifest))
    schema = dm["bizSchema"][0]
    schema["properties"] = [p for p in schema["properties"] if p["defaultProperty"]] + fields
    # An unresolved association is an importable design-time dependency, not a
    # publishable relationship. Keep its native control/property shape, but do
    # not mark the dependent model as published until the target is bound.
    unresolved_relation_fields = {
        item.get("field") for item in audit
        if item.get("kind") in {"relation_binding_required", "customer_model_binding_required"}
    }
    if unresolved_relation_fields:
        for prop in fields:
            if prop.get("code") in unresolved_relation_fields:
                prop["published"] = False
        schema["published"] = False
    keep_rules=native_rules(dm,code)
    schema.update(businessRuleEnable=keep_rules,
                  summary=encode([{"isDataItem": 1, "code": spec.get("titleField", "name")}]))
    # The bundled archive is a control-prototype library, not a business app
    # template. Do not copy its sample validation rules or custom buttons into
    # customer apps. Preserve only platform default business rules.
    dm["bizDataRuleModels"] = []
    dm["bizButtonModels"] = []
    if builtin_base:
        dm["businessRule"] = [r for r in dm.get("businessRule", [])
                              if r.get("defaultRule") is True or r.get("developmentMode") == "DEFAULT"]
    elif not keep_rules:
        dm["businessRule"] = []
    sheet = screen["bizSheets"][0]
    screen["bizSheets"] = [sheet]
    sheet.update(draftAttributesJson=encode(attrs), publishedAttributesJson=encode(attrs),
                 draftViewJson=encode(grid), publishedViewJson=encode(grid), printTemplateJson=None, existDraft=False)
    if unresolved_relation_fields:
        # Keep the app importable as a draft, matching CloudPivot's staged
        # workflow: import first, bind relation models/views, then publish.
        sheet["published"] = False
        sheet["existDraft"] = True
    # Remove print-sheet metadata and any sample print-template references.
    sheet["printTemplateJson"] = None

    prototype_by_code = {p["code"]: p for p in fields}
    for view in views["bizQuery"]:
        # Rebuild the default list query around the new model; never inherit
        # sample-app filters, buttons, or references to all_001 fields.
        view["queryConditions"] = []
        view["queryConditionMap"] = {}
        view["customButtonJson"] = []
        view["customButtons"] = []
        prototype = next(col for col in view["queryColumns"] if col["propertyCode"] == "name")
        view["queryColumns"] = [prototype]
        for index, key in enumerate(spec.get("listFields", []), 2):
            prop = prototype_by_code[key]
            view["queryColumns"].append(dict(prototype, id=uid(), propertyAlias=key,
                                             propertyCode=key, name=prop["name"], i18nMessage=prop["name"],
                                             propertyType=prop["propertyType"], isDefaultProperty=False,
                                             sortKey=index))

    for path, data in (("manifest.json", manifest), (dm_path, dm), (form_path, screen), (view_path, views)):
        files[path] = encode(data).encode()

    root = code + "-" + uid()
    return {root + "/" + path: data for path, data in files.items()}


def validate(path, expected_code, plan):
    return check_readback(read_package(path), expected_code, plan)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="表单路径、应用编码、公式和选项补充的 JSON")
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--native", type=Path, action="append", default=[])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=("inspect", "strict", "draft", "convert"), default="convert")
    args = parser.parse_args()
    specs = json.loads(args.plan.read_text(encoding="utf-8-sig"))["forms"]
    if not isinstance(specs, list) or not specs:
        parser.error("计划至少需要一个表单")
    base = read_package(args.base)
    require_clean_base(base)
    builtin_dropdown = Path(__file__).resolve().parents[1] / "assets/cloudpivot_8.6.51/native_dropdown_8.6.51.zip"
    protos = native_controls([base, *(read_package(p) for p in args.native), read_package(builtin_dropdown)])
    old_code = json.loads(base["manifest.json"])["code"]
    first = json.loads(base[f"meta/form/{old_code}.form.json"])["bizSheets"][0]
    native_attrs = json.loads(first["publishedAttributesJson"])
    group = next(v for v in native_attrs.values() if v["type"] == 200)
    title = next(v for v in native_attrs.values() if v["type"] == 203)
    forms, codes = [], {}
    for spec in specs:
        allowed = {"path", "code", "titleField", "listFields", "multiRelations", "formulas", "options",
                   "stageSubTables", "subTableAliases", "expectedVisibility", "selectionModes"}
        if set(spec) - allowed:
            raise ValueError(f"未知计划配置：{sorted(set(spec) - allowed)}")
        form, nodes = read_wef(args.plan.parent / spec["path"])
        code = spec["code"]
        id_ = str(form["formId"])
        if not CODE.fullmatch(code) or code == old_code or code in codes.values() or id_ in codes:
            raise ValueError(f"应用编码或源表 ID 无效或重复：{code}")
        codes[id_] = code
        forms.append((form, nodes, spec))

    staged = []
    for form, nodes, spec in forms:
        plan = plan_model(form, nodes, spec, codes, protos, group, title)
        if "_evidence" in form:
            from bridge import apply_layout
            apply_layout(form, spec, plan)
        sys_keys={"creater":101,"createdTime":104,"sequenceNo":100}
        for row in json.loads(first["publishedViewJson"]):
            if set(row)==set(sys_keys) and all(native_attrs[k]["type"]==sys_keys[k] for k in row):
                plan[0].update({k:copy.deepcopy(native_attrs[k]) for k in row})
                plan[1].insert(1,row)
                break
        # Visibility policy is deployment-specific; require explicit acknowledgement
        # of the exact inherited values before a strict package can be generated.
        scope = visibility_scope(json.loads(base["manifest.json"]))
        if spec.get("expectedVisibility") != scope or None in scope.values():
            plan[4].append({"kind": "visibility_scope_unverified", "field": "@app", "source": scope})
        staged.append((form, spec, plan, layout_tree(nodes)))
    previous = set()
    for form, spec, plan, _ in staged:
        target_codes = {link["targetModel"] for link in plan[3]}
        if not target_codes <= previous:
            raise ValueError(f"{form['name']}: 必须先列出被关联的应用")
        previous.add(spec["code"])

    args.out.mkdir(parents=True, exist_ok=True)
    report = {"mode": args.mode, "runtime": "unverified",
              "scope": "form_structure", "excluded": ["custom_css", "custom_js", "workflow", "action_flow", "organization_permissions", "historical_data", "reports"], "forms": [
        {"name": form["name"], "code": spec["code"], "sourceFormat": form.get("_sourceFormat","wef"), "fields": len(plan[2]),
         "links": plan[3], "pending": plan[4], "sourceLayout": source_layout,
         "fieldCodeMapping": form.get("_fieldCodeMapping", {}),
         "layoutAudit": form.get("_layoutAudit", {"engine":"legacy"}), "targetGrid": plan[1], "editableDetailTables": [{"code": key, "columns": [{"code": col["key"], "name": col["options"]["name"], "type": col["type"]} for col in widget.get("columns", [])]} for key, widget in plan[0].items() if widget["type"] == 201 and form.get("_sourceFormat") == "eteams-old-form"]} for form, spec, plan, source_layout in staged]}
    report_path = args.out / "migration-report.json"
    if report_path.exists():
        raise ValueError("输出目录已有 migration-report.json，请使用新目录")
    report["outputs"] = []
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.mode == "inspect":
        print(encode(report))
        return
    if args.mode == "strict" and any(plan[4] for _, _, plan, _ in staged):
        raise SystemExit("strict 模式存在待处理差异，未生成应用 ZIP；请查看 migration-report.json")
    def output_name(form, spec):
        name = str(form.get("name") or Path(spec["path"]).stem)
        name = "".join("_" if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in name).strip(" .")
        if not name or name.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}:
            name = spec["code"]
        return name[:150] + ".zip"
    outputs = []
    for index, (form, spec, plan, _) in enumerate(staged, 1):
        package = app_package(base, form, spec, plan)
        code = spec["code"]
        # Use form name unless multiple inputs would collide.
        filename = output_name(form, spec)
        if sum(output_name(other[0], other[1]).casefold() == filename.casefold() for other in staged) > 1:
            filename = f"{index:02d}-{code}-{filename}"
        path = args.out / filename
        if path.exists():
            raise ValueError(f"输出已存在：{path}")
        temp = path.with_name(f".{path.name}-{uid()}.tmp")
        try:
            with ZipFile(temp, "w", ZIP_DEFLATED) as archive:
                for member, data in package.items():
                    archive.writestr(member, data)
            validate(temp, code, plan)
            temp.replace(path)
            outputs.append({"code": code, "path": str(path.resolve()), "readback": "passed"})
            report["outputs"] = outputs
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        finally:
            temp.unlink(missing_ok=True)
        print(encode({"name": form["name"], "path": str(path.resolve()), "fields": len(plan[2]),
                      "links": plan[3], "pending": plan[4], "status": "草稿待导入验收" if args.mode == "draft" else "待导入验收"}))
    report["outputs"] = outputs
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
