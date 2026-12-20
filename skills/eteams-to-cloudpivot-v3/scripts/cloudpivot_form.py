"""Inspect CloudPivot V2/V3/V3.1 configuration snapshots; never build application ZIPs."""
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "cloudpivot-control-schema-8.6.51.json"
REGISTRY = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
BY_TYPE = {r["info"]["formControllerType"]: r for r in REGISTRY}
# Actual controls observed on a native draft, not a proof of runtime behavior.
NATIVE_SAMPLE_TYPES = frozenset({1,2,3,4,5,6,8,9,10,11,15,17,24,28,50,51,60,61,62,
    80,81,82,89,90,100,101,102,103,104,105,106,109,200,201,202,203,249,252,253,254,497,498,499,500})


def js_truthy(value):
    # In JS arrays and objects are truthy, including empty ones.
    return value is not None and value is not False and value != "" and not (
        isinstance(value, (int, float)) and value == 0)


def default_options(control_type):
    """Reproduce observed FM + D with empty input, not a final widget instance."""
    schema = BY_TYPE[control_type]["schema"]
    opts = {}
    for key, prop in schema["properties"].items():
        value = prop.get("default")
        fallback = False if prop["type"] == "boolean" else [] if prop["type"] == "array" else ""
        opts[key] = deepcopy(value if js_truthy(value) else fallback)
    if control_type in (5, 6, 7, 19):
        if js_truthy(opts.get("labels")):
            opts["options"] = deepcopy(opts["labels"])
        if not js_truthy(opts.get("options")) and not js_truthy(opts.get("optionsSet")):
            opts["optionsSet"] = {
                "dictionary": {}, "optionsType": "custom",
                "custom": [{"code": f"option{i}", "name_i18n": '{"zh":"选项'+n+'"}', "value": "选项"+n}
                           for i, n in ((1, "一"), (2, "二"))],
                "businessModel": {}}
    if control_type in (80, 81):
        opts.update(mainTableCode="", relativeMainPropertyMatchCode="")
    if control_type == 82:
        opts.update(referenceFieldPropertyType="", referenceFieldControlType="")
    return opts


def schema_info(control_type):
    if control_type not in BY_TYPE:
        return None
    info = BY_TYPE[control_type]["info"]
    return {"type": control_type, "dataItemType": info["dataItemType"],
            "title": info["title"], "schemaKey": BY_TYPE[control_type]["key"],
            "nativeSampleObserved": control_type in NATIVE_SAMPLE_TYPES,
            "evidence": "8.6.51 registry snapshot; not a ZIP prototype"}


def unpack(raw):
    if isinstance(raw, str):
        raw = json.loads(raw)
    if isinstance(raw, dict) and "errcode" in raw and "data" in raw:
        if raw["errcode"] != 0:
            raise ValueError("云枢原始接口响应失败")
        return raw["data"]
    return raw


def inspect_cloudpivot(doc):
    if doc.get("source") != "cloudpivot-form-config" or doc.get("exportSchemaVersion") not in (1, 2):
        raise ValueError("未知云枢配置格式")
    sheet, fields = unpack(doc["sheet"]), unpack(doc["fields"])
    if not isinstance(sheet, dict) or not isinstance(fields, list):
        raise ValueError("云枢表单或字段结构异常")
    if sheet.get("code") != doc.get("sheetCode") or sheet.get("schemaCode") != doc.get("schemaCode"):
        raise ValueError("云枢表单身份不一致")
    by_code = {}
    for f in fields:
        if not isinstance(f, dict) or not isinstance(f.get("code"), str) or f["code"] in by_code:
            raise ValueError("云枢数据项编码缺失或重复")
        if f.get("schemaCode") not in (None, doc["schemaCode"]):
            raise ValueError("数据项属于不同模型")
        by_code[f["code"]] = f
    normalized = doc["exportSchemaVersion"] == 2
    issues = list(doc.get("issues") or [])
    kind_key = "type" if normalized else "propertyType"
    sys_key = "isSystem" if normalized else "defaultProperty"
    children = []
    for f in fields:
        if f.get(kind_key) == 8:
            nested = f.get("properties") if normalized else (f.get("subSchema") or {}).get("properties")
            children.append({"code": f["code"], "name": f.get("name"),
                "propertyCount": len(nested) if isinstance(nested, list) else None})
    phases = {}
    def phase_report(name, widgets, rows):
        if not isinstance(widgets, dict) or not isinstance(rows, list) or any(not isinstance(r,list) for r in rows):
            raise ValueError(f"{name} 云枢布局结构异常")
        over24 = []
        for index, row in enumerate(rows):
            if any(k not in widgets for k in row):
                issues.append({"kind":"grid_widget_missing","phase":name,"row":index+1})
            spans = [widgets.get(k,{}).get("options",{}).get("span") for k in row]
            if all(type(s) in (int,float) for s in spans) and sum(spans)>24:
                over24.append(index+1)
        counts = Counter()
        unknown = []
        mismatches = []
        default_total = default_matched = 0
        def walk(ctrls, path=""):
            nonlocal default_total, default_matched
            for key,w in ctrls.items():
                if not isinstance(w,dict) or not isinstance(w.get("options"),dict):
                    raise ValueError(f"{name} 控件结构异常: {key}")
                typ = w.get("type")
                counts[typ]+=1
                if typ not in BY_TYPE:
                    unknown.append({"key":path+key,"type":typ})
                else:
                    defaults = default_options(typ)
                    default_total += len(defaults)
                    default_matched += len(defaults.keys() & w["options"].keys())
                    if not path and key in by_code:
                        itemtype=by_code[key].get(kind_key)
                        if itemtype != BY_TYPE[typ]["info"]["dataItemType"]:
                            mismatches.append({"key":key,"widgetType":typ,"dataItemType":itemtype})
                if isinstance(w.get("controls"),dict): walk(w["controls"],path+key+"/")
                for panel in w.get("panels") or []:
                    if isinstance(panel.get("controls"),dict): walk(panel["controls"],path+key+"/"+str(panel.get("key"))+"/")
                for column in w.get("columns") or []:
                    if isinstance(column,dict): walk({str(column.get("key")):column},path+key+"/")
        walk(widgets)
        phases[name]={"widgetCount":len(widgets),"rowCount":len(rows),"boundWidgetCount":len(widgets.keys() & by_code.keys()),
                      "nestedInclusiveTypes":dict(counts),"over24Rows":over24,
                      "defaultPropertyKeyCount":default_total,"defaultPropertyKeysPresent":default_matched,
                      "unknownTypes":unknown,"boundTypeMismatches":mismatches}
    for phase in ("draft","published"):
        a,v=sheet.get(phase+"AttributesJson"),sheet.get(phase+"ViewJson")
        if a or v:
            phase_report(phase,unpack(a),unpack(v))
    live=doc.get("liveDesigner")
    if isinstance(live,dict):
        phase_report("live",live["controls"],live["layout"])
    catalog=doc.get("controlCatalog") or []
    menu_types={c["type"] for g in catalog for c in g["controls"]}
    registry=doc.get("controlSchemas")
    defaults=doc.get("controlDefaults")
    if registry is not None and registry != REGISTRY:
        issues.append({"kind":"registry_snapshot_mismatch"})
    if defaults is not None:
        mismatched=[i for i in BY_TYPE if defaults.get(str(i),{}).get("options") != default_options(i)]
        if mismatched: issues.append({"kind":"default_options_mismatch","types":mismatched})
    return {"source": "cloudpivot-form-config", "mode":"inspect_only",
            "schemaCode":doc["schemaCode"],"sheetCode":doc["sheetCode"],"name":sheet.get("name"),
            "fieldState":"normalized" if normalized else "raw_api",
            "fieldCount":len(fields),"systemFieldCount":sum(f.get(sys_key) is True for f in fields),
            "customFieldCount":sum(f.get(sys_key) is False for f in fields),
            "childTables":children,"phases":phases,"catalogCount":len(menu_types),
            "missingRegistryTypes":sorted(menu_types-BY_TYPE.keys()),
            "registryCount":len(BY_TYPE),"embeddedRegistryMatches":registry==REGISTRY if registry is not None else None,
            "modelFound":doc.get("model") is not None,"modelCandidateCount":len(doc.get("modelCandidates") or []),
            "issues":issues}
