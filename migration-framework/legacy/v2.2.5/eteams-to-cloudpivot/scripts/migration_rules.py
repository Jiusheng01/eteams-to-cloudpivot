"""Shared static control mapping and conservative loss accounting (stdlib only)."""
import json
from pathlib import Path

RULES = json.loads((Path(__file__).resolve().parents[1] / 'schemas/control-mapping.json').read_text(encoding='utf-8'))


MAPPINGS = {v['source']['type']: v for v in RULES.get('mappings', [])}

def target_signature(control):
    """Return an exact widget/property pair only when the source mode is established."""
    rule = MAPPINGS.get(control['type'], {})
    target = rule.get('target') or {}
    typ, prop = target.get('formControlType'), target.get('propertyType')
    if isinstance(typ, list):
        if type(control.get('isSingle')) is not bool:
            return None
        index = 0 if control['isSingle'] else 1
        typ, prop = typ[index], prop[index]
    if type(typ) is int and prop and control['type'] not in ('SubTable','SerialNum'):
        return typ, prop
    return None

def mapping_info(control):
    rule = MAPPINGS.get(control['type'])
    if rule:
        result = {'status': rule['status'], 'target': rule['target'], 'signature': target_signature(control)}
        from cloudpivot_form import schema_info
        typ = (rule.get('target') or {}).get('formControlType')
        if type(typ) is int:
            result['targetSchema'] = schema_info(typ)
        elif isinstance(typ, list):
            result['targetSchema'] = [schema_info(t) for t in typ if type(t) is int]
        return result
    related = next((r for r in RULES.get('relatedControlCandidates', []) if r['sourceType'] == control['type']), None)
    return {'status': related['status'] if related else 'legacy_or_unknown', 'target': None}

def active(value):
    # Serialized empty structures are common in native exports. Do not treat a formula
    # string 'false' as an empty configuration: it may be an intentional condition.
    return value not in (None, False, '', [], {}, '[]', '{}', 'null')


# Only identity/layout metadata or settings that the converter explicitly consumes.
# Everything else with a meaningful value is reported rather than assumed equivalent.
HANDLED = {
    'flow', 'type', 'dataKey', 'title', 'name', 'fieldId', 'isDelete', 'layout',
    'display', 'isHide', 'isHideTitle', 'readOnly', 'disableEdit', 'required',
    'maxLen', 'typeLen', 'placeholder', 'format', 'isDelimiter', 'options', 'hasTemplate',
    'templateName', 'sformId', 'formName', 'viewDataDetail', 'isSingle', 'ffExpress',
    'unique', 'isUnique', 'columnRatio', 'singleRow', 'closeCollapse', 'content',
    'dataset', 'field', 'tableField', 'describe'
}


def audit_field(control, widget, prop, audit):
    key = widget['key']
    opts = widget['options']
    def issue(kind, source, target=None):
        audit.append({'kind': kind, 'field': key, 'source': source, 'target': target})
    for name, value in control.items():
        if name not in HANDLED and active(value):
            issue('unverified_source_property', {name: value})
    # Explicitly check frequently lost attributes, even if an alternative rule consumes them.
    for name in ('maxLen', 'typeLen'):
        if active(control.get(name)) and control[name] != opts.get('maxLength') and control['type'] in ('Text', 'TextArea'):
            issue('text_length_difference', {name: control[name]}, opts.get('maxLength'))
    if 'unique' in control and 'isUnique' in control and bool(control['unique']) != bool(control['isUnique']):
        issue('conflicting_unique_flags', {k: control[k] for k in ('unique', 'isUnique')}, opts.get('noRepeat'))
    elif control.get('unique') or control.get('isUnique'):
        issue('unique_runtime_unverified', True, opts.get('noRepeat'))
    if control.get('isDefault') or ('defaultValue' in control and control['defaultValue'] is not None and control['defaultValue'] != ''):
        issue('default_value_unverified', {k: control[k] for k in ('isDefault', 'defaultValue') if k in control}, opts.get('defaultValue'))
    if control.get('isHide') and control.get('display', True):
        issue('conflicting_visibility_flags', {'isHide': control['isHide'], 'display': control.get('display', True)}, opts.get('visible'))
    for flag, expect in (('visible', bool(control.get('display', True) and not control.get('isHide'))),
                         ('readonlyFormula', bool(control.get('readOnly') or control.get('disableEdit'))),
                         ('labelVisible', not control.get('isHideTitle', False))):
        if opts.get(flag) != expect:
            issue('field_behavior_difference', {flag: expect}, opts.get(flag))
    if control.get('type') == 'Number':
        issue('number_precision_unverified', control.get('format'), opts.get('format'))
    if control.get('type') in ('Date', 'Time') and control.get('format'):
        if control['format'] != opts.get('format'):
            issue('date_time_format_unverified', control['format'], opts.get('format'))
    if control.get('type') in ('File', 'Employee'):
        issue('control_behavior_unverified', control['type'], prop.get('propertyType'))
    if control.get('type') in ('Select', 'RadioBox', 'CheckBox'):
        issue('choice_runtime_unverified', control.get('options', []), opts.get('options'))
    if active(control.get('layout')) and any(active(v) for k, v in control['layout'].items() if k not in ('offsetTop', 'wrapped', 'hidden')):
        issue('layout_properties_unverified', control['layout'])
