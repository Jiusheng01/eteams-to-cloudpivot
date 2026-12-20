"""Read-back validation, independent of ZIP-writing code (not a runtime import test)."""
import json
from field_codes import validate_property_codes


def check_readback(package, code, expected):
    attrs, grid, props, links, _ = expected
    sheet = json.loads(package[f'meta/form/{code}.form.json'])['bizSheets'][0]
    schema = json.loads(package[f'meta/dm/{code}.dm.json'])['bizSchema'][0]
    manifest = json.loads(package['manifest.json'])
    def require(ok, message):
        if not ok:
            raise ValueError(message)
    require(manifest['code'] == sheet['schemaCode'] == schema['code'] == code, '应用与模型编码不一致')
    permissions = manifest.get('permissions')
    if permissions is not None:
        require(isinstance(permissions, dict) and not permissions.get('permissionGroups')
                and permissions.get('appPackage', {}).get('id') == manifest['id'], '权限组或应用引用异常')
    for phase in ('draft', 'published'):
        require(not json.loads(sheet.get(phase + 'HtmlJson') or 'null'), phase + ' 含自定义 HTML/CSS/JS')
        require(not json.loads(sheet.get(phase + 'ActionsJson') or 'null'), phase + ' 含自定义动作')
    for phase in ('draft', 'published'):
        require(json.loads(sheet[phase + 'AttributesJson']) == attrs, phase + ' 控件全部配置读回不一致')
        require(json.loads(sheet[phase + 'ViewJson']) == grid, phase + ' 布局读回不一致')
    require([p for p in schema['properties'] if not p['defaultProperty']] == props, '业务字段全部模型属性读回不一致')
    flat = [key for row in grid for key in row]
    require(len(flat) == len(set(flat)) and set(flat) == set(attrs), '布局控件缺失、重复或未使用')
    def check_keys(properties):
        by={p['code']:p for p in properties}
        for prop in properties:
            if prop.get('optionProperty'):
                shadow=by.get(prop['code']+'_key')
                require(shadow and shadow.get('optionsKeyProperty') and shadow['schemaCode']==prop['schemaCode'],'缺少选项编码字段: '+prop['code'])
            if prop.get('optionsKeyProperty'):
                require(prop['code'].endswith('_key') and by.get(prop['code'][:-4],{}).get('optionProperty'),'孤立选项编码字段: '+prop['code'])
    for key, widget in attrs.items():
        if widget.get('code'):
            require(widget['code'] == key, '控件残留原型编码: ' + key)
        for col in widget.get('columns', []):
            if col.get('code'):
                require(col['code'] == col['key'], '子表列残留原型编码: ' + col['key'])
    validate_property_codes(schema['properties'])
    check_keys(schema['properties'])
    for prop in schema['properties']:
        if prop.get('propertyType') != 'CHILD_TABLE' or prop['code'] not in attrs:
            continue
        key = prop['code']
        child = prop['subSchema']
        check_keys(child['properties'])
        columns = attrs[key]['columns']
        column_keys = [col['key'] for col in columns]
        require(child['code'] == key and child['parentCode'] == code,
                '子模型父子编码不一致: '+key)
        require(column_keys == [p['code'] for p in child['properties'] if not p.get('defaultProperty') and not p.get('optionsKeyProperty')]
                and len(column_keys) == len(set(column_keys)), '子表字段与控件列不一致: '+key)
        require(all(p['schemaCode'] == key for p in child['properties'])
                and all(c['parentKey'] == key for c in columns), '子表字段父引用不一致: '+key)
    for link in links:
        stored = attrs[link['field']]['options']
        require((stored['schemaCode'], stored['queryCode']) == (link['targetModel'], link['targetView']), '关联配置不一致: ' + link['field'])
    return {'readback': 'passed', 'runtime': 'unverified'}


def verify_source_coverage(controls, attrs, audit):
    """Every source data field must exist or have an explicit pending entry."""
    from migration_rules import RULES
    layout_types = set(RULES['layoutTypes'])
    pending = {item.get('field') for item in audit if isinstance(item.get('field'), str)}
    for c in controls.values():
        if c['type'] in layout_types:
            continue
        key = c.get('dataKey')
        if c['type'] == 'QrAndBarCode' and not key and any(
                i.get('kind') == 'display_code_control_unverified' and i.get('field') == c.get('flow', {}).get('nodeId')
                for i in audit):
            continue
        if not key or (key not in attrs and key not in pending):
            raise ValueError(f'源字段未覆盖: {key!r} ({c["type"]})')
