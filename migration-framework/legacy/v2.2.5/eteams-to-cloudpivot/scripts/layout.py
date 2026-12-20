"""Read source hierarchy without inventing a target nested container format."""
from collections import Counter

COLUMN_TYPES = {'ColumnTwo', 'ColumnThree', 'MultiColumn'}
STRUCTURES = COLUMN_TYPES | {'Collapse', 'Container', 'InternalContainer', 'TabControl'}
BLOCKS = STRUCTURES | {'Paragraph', 'SimpleText', 'SubTable', 'DivideLine', 'CustomPage', 'QrAndBarCode'}


def child_ids(control):
    flow = control['flow']
    nodes = flow.get('nodes') or []
    links = flow.get('linkedNodes') or {}
    if nodes and links:
        raise ValueError(f"混合子节点顺序待核对: {flow['nodeId']}")
    if control['type'] in COLUMN_TYPES and links and all(str(k).isdigit() for k in links):
        return [links[k] for k in sorted(links, key=lambda k: int(k))]
    if control['type'] == 'TabControl' and control.get('tabOptionTitle'):
        keys = [t['uid'] for t in control['tabOptionTitle']]
        if set(keys) != set(links) or len(keys) != len(links):
            raise ValueError('选项卡与内容节点不一致')
        return [links[k] for k in keys]
    return list(nodes or links.values())


def layout_tree(controls):
    """Keep empty slots and parent boundaries; direct rows use offsets only as evidence."""
    seen = set()

    def rows(ids, parent):
        result = []
        for node in ids:
            item = visit(node, parent)
            offset = item['offsetTop']
            c = controls[node]
            direct = (item['type'] not in BLOCKS and type(offset) in (int, float)
                      and not c.get('singleRow') and not c.get('layout', {}).get('wrapped')
                      and not c.get('layout', {}).get('hidden') and c.get('display', True))
            if direct and result and result[-1]['kind'] == 'direct_row' and result[-1]['offsetTop'] == offset and result[-1]['joinable']:
                row = result[-1]
                row['items'].append(item)
                row['columnCount'] += 1
                row['confidence'] = 'same_offset_candidate'
            else:
                result.append({'kind': 'structure' if item['type'] in STRUCTURES else 'direct_row',
                               'offsetTop': offset, 'joinable': direct,
                               'columnCount': 1, 'confidence': 'explicit_node' if not direct else 'observed_offset',
                               'items': [item]})
        for row in result:
            row.pop('joinable')
        return result

    def visit(node, parent):
        if node in seen or node not in controls:
            raise ValueError(f'布局节点重复或缺失: {node}')
        c = controls[node]
        f = c['flow']
        if f['parent'] != parent:
            raise ValueError(f'布局父节点不一致: {node}')
        seen.add(node)
        typ = c['type']
        ids = child_ids(c)
        item = {'node': node, 'parent': parent, 'type': typ, 'title': c.get('title') or c.get('name'),
                'code': c.get('dataKey'), 'offsetTop': c.get('layout', {}).get('offsetTop'),
                'columnRatio': c.get('columnRatio'), 'singleRow': c.get('singleRow'),
                'wrapped': c.get('layout', {}).get('wrapped'), 'hidden': c.get('layout', {}).get('hidden')}
        if typ == 'OldEditableDetail':
            item['kind'] = 'editable_detail_table'
            item['defaultRows'] = c.get('defaultRows')
            item['columns'] = [{'code':col['dataKey'],'sourceFieldId':col['fieldId'],'title':col['title'],'type':col['type']} for col in c['columns']]
        elif typ in COLUMN_TYPES | {'TabControl'}:
            item['kind'] = 'tabs' if typ == 'TabControl' else 'columns'
            item['columnCount'] = len(ids) if typ != 'TabControl' else None
            item['declaredSize'] = c.get('size')
            item['slots'] = [visit(i, node) for i in ids]
            if typ == 'TabControl':
                item['tabs'] = c.get('tabOptionTitle', [])
            elif typ in ('ColumnTwo','ColumnThree') and len(ids) != {'ColumnTwo':2,'ColumnThree':3}[typ]:
                raise ValueError(f'列数与类型不一致: {node}')
        elif typ in STRUCTURES or ids:
            item['kind'] = {'Collapse':'group','Container':'container','InternalContainer':'internal_slot'}.get(typ,'unknown_structure')
            item['rows'] = rows(ids,node)
            if typ == 'Collapse':
                item['closeCollapse'] = c.get('closeCollapse')
        else:
            item['kind'] = 'control'
        return item

    roots = [node for node,c in controls.items() if c['flow']['parent'] == 'ROOT']
    tree = rows(roots,'ROOT')
    if seen != set(controls):
        raise ValueError(f'有孤立或循环布局节点: {sorted(set(controls)-seen)}')
    return {'counts':dict(Counter(c['type'] for c in controls.values() if c['type'] in STRUCTURES)),
            'rootRows':tree, 'runtime':'unverified'}
