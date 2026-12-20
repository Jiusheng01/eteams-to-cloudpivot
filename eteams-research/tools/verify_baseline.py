#!/usr/bin/env python3
"""独立复核已有采集成果基线（只读，不信任历史报告）。"""
import json, os, glob, sys, hashlib, datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(BASE)  # D:/奥哲迁移/自动化
FE = os.path.join(ROOT, 'eteams-form-export')
WF = os.environ.get('WF_EXPORT_DIR', r'C:/Users/imac/Desktop/泛微/eteams-workflow-export')

def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)

out = {'generatedAt': datetime.datetime.now().isoformat(timespec='seconds'), 'base': BASE}
cat = load(os.path.join(FE, 'catalog/form-catalog.json'))
forms = cat['forms']
enabled = [f for f in forms if not f.get('deleted') and not f.get('delete')]
deleted = [f for f in forms if f.get('deleted') or f.get('delete')]
out['catalog'] = {
    'total': len(forms), 'enabled': len(enabled), 'deleted': len(deleted),
    'enabled_by_module': {}, 'deleted_by_module': {},
    'enabled_by_designer': {}, 'deleted_by_designer': {},
    'sample_keys': sorted(forms[0].keys())[:30],
}
for f in enabled:
    out['catalog']['enabled_by_module'][f.get('module')] = out['catalog']['enabled_by_module'].get(f.get('module'), 0) + 1
    d = f.get('designer')
    out['catalog']['enabled_by_designer'][d] = out['catalog']['enabled_by_designer'].get(d, 0) + 1
for f in deleted:
    out['catalog']['deleted_by_module'][f.get('module')] = out['catalog']['deleted_by_module'].get(f.get('module'), 0) + 1
    d = f.get('designer')
    out['catalog']['deleted_by_designer'][d] = out['catalog']['deleted_by_designer'].get(d, 0) + 1

# normalized forms recount
fields_total = 0; subtables = 0; subfields = 0; ctrl_types = {}; design_forms = {'new': 0, 'old': 0}; norm_missing = []
for f in enabled:
    p = os.path.join(FE, 'normalized/forms', f['module'], f['formId'] + '.json')
    if not os.path.exists(p): norm_missing.append(f['formId']); continue
    d = load(p)
    design_forms[d.get('designer')] = design_forms.get(d.get('designer'), 0) + 1
    fields_total += len(d.get('fields', []))
    subtables += len(d.get('subtables', []))
    for s in d.get('subtables', []):
        subfields += len(s.get('fields', []) or s.get('fieldIds', []) or [])
    for fl in d.get('fields', []):
        ct = fl.get('controlType') or 'UNKNOWN'
        ctrl_types[ct] = ctrl_types.get(ct, 0) + 1
out['normalized'] = {
    'enabled_with_normalized': len(enabled) - len(norm_missing), 'missing': norm_missing,
    'fields_total': fields_total, 'subtables': subtables, 'subtable_fields': subfields,
    'control_type_count': len(ctrl_types),
    'control_types_sorted': dict(sorted(ctrl_types.items(), key=lambda x: -x[1])),
    'designer_counts': design_forms,
}

# raw files
raw_files = [p for p in glob.glob(os.path.join(FE, 'raw', '**', '*'), recursive=True) if os.path.isfile(p)]
out['raw'] = {'file_count': len(raw_files), 'bytes': sum(os.path.getsize(p) for p in raw_files)}

# deps
dep = load(os.path.join(FE, 'dependencies/form-dependency-graph.json'))
def brief(dep):
    r = {}
    for k, v in dep.items():
        if isinstance(v, list): r[k] = len(v)
        elif isinstance(v, dict): r[k] = list(v.keys())[:12]
        else: r[k] = v
    return r
out['dependency_graph'] = brief(dep)

# workflow mapping
wm = load(os.path.join(FE, 'workflow-mapping/form-workflow-mapping.json'))
out['workflow_mapping'] = brief(wm)

# workflow export
wl = load(os.path.join(WF, 'workflow-list.json'))
wfs = wl.get('workflows', [])
out['workflows'] = {'total': len(wfs), 'statusSummary': wl.get('statusSummary'), 'collectionSummary': wl.get('collectionSummary'),
                    'categories': wl.get('categories')}
node_total = 0; edge_total = 0; node_types = {}; cond_links = 0; wf_complete = 0
for w in wfs:
    p = os.path.join(WF, 'workflows', str(w['workflowId']) + '.json')
    if not os.path.exists(p): continue
    d = load(p)
    if d.get('collection', {}).get('status') == 'complete': wf_complete += 1
    nodes = d.get('nodes', []) or []
    links = d.get('links', []) or []
    node_total += len(nodes); edge_total += len(links)
    for n in nodes:
        t = str(n.get('nodeType')) + ':' + str(n.get('nodeTypeName'))
        node_types[t] = node_types.get(t, 0) + 1
    for l in links:
        if l.get('hasCondition'): cond_links += 1
out['workflows'].update({'complete': wf_complete, 'nodes_total': node_total, 'links_total': edge_total, 'conditional_links': cond_links, 'node_types': node_types})
out['workflows']['workflow_files'] = len(glob.glob(os.path.join(WF, 'workflows', '*.json')))

os.makedirs(os.path.join(BASE, 'reports'), exist_ok=True)
with open(os.path.join(BASE, 'reports/baseline-verification.json'), 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=2)[:6000])
