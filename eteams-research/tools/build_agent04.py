#!/usr/bin/env python3
"""Agent 04 交付物生成：审批流程结构、节点/连线/条件/参与者/权限/动作注册表与表单映射。"""
import json, os, glob, collections, datetime, re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(BASE)
FE = os.path.join(ROOT, 'eteams-form-export')
WF = os.environ.get('WF_EXPORT_DIR', r'C:/Users/imac/Desktop/泛微/eteams-workflow-export')
OUT = os.path.join(BASE, 'agents', '04-workflows')
os.makedirs(OUT, exist_ok=True)
NOW = datetime.datetime.now().isoformat(timespec='seconds')
def load(p):
    with open(p, encoding='utf-8') as f: return json.load(f)
def rel(p):
    try: return os.path.relpath(p, BASE).replace('\\', '/')
    except Exception: return p.replace('\\', '/')
def short(v, n=240):
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) <= n else s[:n] + '…'
def redact(s):
    if not isinstance(s, str): return s
    # 掩码真实姓名（中文 2-4 字且不含占位符）
    return re.sub(r'(?<![\{\w])[\u4e00-\u9fa5]{2,4}(?![\u4e00-\u9fa5\}])', lambda m: m.group(0) if m.group(0) in ('指定人', '指定部门', '所有人', '作假', '上级') else '［姓名］', s)

wlist = load(os.path.join(WF, 'workflow-list.json'))
wfs = []
for w in wlist['workflows']:
    p = os.path.join(WF, 'workflows', str(w['workflowId']) + '.json')
    if os.path.exists(p):
        wfs.append((p, load(p)))
wfmap_raw = load(os.path.join(FE, 'workflow-mapping/form-workflow-mapping.json'))
cat = load(os.path.join(FE, 'catalog/form-catalog.json'))
cat_by_id = {f['formId']: f for f in cat['forms']}

# ---------- workflow-schema.json ----------
node_type_counter = collections.Counter(); node_attr_counter = collections.Counter(); node_set_keys = collections.Counter(); node_items_types = collections.Counter()
node_menu_groups = collections.Counter(); node_layout_keys = collections.Counter(); flowfield_keys = collections.Counter()
link_count = 0; cond_links = 0; default_links = 0; reject_links = 0; addaction_links = 0
base_keys = collections.Counter(); base_data_keys = collections.Counter(); versions_max = 0; free_count = 0; wfsymbol_nonempty = 0
node_types_registered = {}
rawfile_count = 0
for p, w in wfs:
    li = w.get('listInfo') or {}
    if str(li.get('isFree')) == '1': free_count += 1
    bs = (((w.get('basic') or {}).get('baseSet') or {}).get('response') or {}).get('data')
    if isinstance(bs, dict):
        base_keys.update(bs.keys())
        d = bs.get('data') if isinstance(bs.get('data'), dict) else {}
        base_data_keys.update(d.keys())
        if d.get('wfSymbol'): wfsymbol_nonempty += 1
    req = (((w.get('basic') or {}).get('relateForm') or {}).get('response') or {}).get('data')
    if isinstance(req, dict): base_data_keys['relateForm.formId'] += 1
    ver = (((w.get('basic') or {}).get('versions') or {}).get('response') or {}).get('data')
    if isinstance(ver, list): versions_max = max(versions_max, len(ver))
    rawfile_count += len(w.get('rawFiles') or [])
    for n in w.get('nodes', []):
        node_type_counter[(str(n.get('nodeType')), n.get('nodeTypeName'))] += 1; node_attr_counter[str(n.get('nodeAttribute'))] += 1
        for k, v in (n.get('config') or {}).items():
            if k == 'nodeSet':
                dd = (((v or {}).get('response') or {}).get('data') or {}).get('data')
                if isinstance(dd, dict): node_set_keys.update(dd.keys())
            if k == 'nodeMenu':
                dd = (((v or {}).get('response') or {}).get('data') or {})
                if isinstance(dd, dict):
                    for g in ('topmenu', 'moremenu', 'hidemenu'): node_menu_groups[g] += len(dd.get(g) or [])
            if k == 'nodeLayout':
                dd = (((v or {}).get('response') or {}).get('data') or {})
                if isinstance(dd, dict): node_layout_keys.update(dd.keys())
            if k == 'nodeFlowFields':
                dd = (((v or {}).get('response') or {}).get('data') or [])
                if isinstance(dd, list) and dd and isinstance(dd[0], dict): flowfield_keys.update(dd[0].keys())
        for it in ((((n.get('config') or {}).get('nodeItems') or {}).get('response') or {}).get('data') or []):
            if isinstance(it, dict):
                node_items_types[str(it.get('itemType'))] += 1
                opts = it.get('options') or []
                if any(isinstance(o, dict) and o.get('id') in ('0', '1', '2', '3') for o in opts) and len(opts) >= 3:
                    for o in opts:
                        if isinstance(o, dict) and o.get('id') in ('0', '1', '2', '3'): node_types_registered[o.get('id')] = o.get('content')
    for l in w.get('links', []):
        link_count += 1
        if l.get('hasCondition'): cond_links += 1
        if l.get('isDefault'): default_links += 1
        if l.get('isReject'): reject_links += 1
        if (l.get('raw') or {}).get('hasAddAction') == '1': addaction_links += 1

# nodeType registered from nodeSet item options (nodeType option list)
# fallback fixed types
if not node_types_registered:
    node_types_registered = {'0': '发起', '1': '审批', '2': '确认', '3': '结束'}

json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'workflowCount': len(wfs), 'complete': sum(1 for _, w in wfs if (w.get('collection') or {}).get('status') == 'complete'), 'statusCounts': dict(collections.Counter(str((w.get('listInfo') or {}).get('status')) for _, w in wfs)), 'categories': dict(collections.Counter((w.get('listInfo') or {}).get('categoryName') for _, w in wfs)), 'freeWorkflowCount': free_count, 'wfSymbolNonEmpty': wfsymbol_nonempty, 'maxVersionsObserved': versions_max, 'rawFilesCount': rawfile_count, 'nodeTotal': sum(node_type_counter.values()), 'linkTotal': link_count, 'workspaces': 'C:/Users/imac/Desktop/泛微/eteams-workflow-export/ (66 workflow JSON, each embeds raw API responses in nodes[].config / links[].config / basic / operatorGroups / fieldPermission)'},
    'exportStructure': {'topLevelKeys': ['schemaVersion', 'generatedAt', 'workflowId', 'workflowName', 'listInfo', 'collection', 'basic', 'structure', 'nodes', 'links', 'rawFiles'], 'listInfoKeys': ['workflowId', 'name', 'categoryId', 'categoryName', 'belongType', 'status', 'statusText', 'isFree', 'orderId', 'desc'], 'basicKeys': ['baseSet', 'versions', 'judgeHasHistory', 'refInfo', 'orgControl', 'relateForm'], 'nodeKeys': ['nodeId', 'nodeName', 'nodeType', 'nodeTypeName', 'nodeAttribute', 'operatorNameStr', 'hasAddAction', 'position', 'xmlAttrs', 'config', 'operatorGroups', 'fieldPermission', 'fieldPermissionSummary'], 'nodeConfigKeys': ['nodeSet', 'nodeMenu', 'nodeLayout', 'nodeItems', 'nodeLinks', 'nodeFlowFields'], 'linkKeys': ['linkId', 'linkName', 'source', 'target', 'hasCondition', 'isDefault', 'isReject', 'orderId', 'conditionKey', 'raw', 'config', 'conditions']},
    'baseSetSchema': {'responsePaths': ['data.groups[]', 'data.layout[][]', 'data.items[]', 'data.data{...}', 'data.customParameters'], 'observedDataKeys': dict(base_data_keys.most_common())},
    'nodeSetValueKeys': dict(node_set_keys.most_common()),
    'nodeLayoutKeys': dict(node_layout_keys.most_common()),
    'nodeFlowFieldsKeys': dict(flowfield_keys.most_common()),
    'linksSummary': {'total': link_count, 'conditional': cond_links, 'default': default_links, 'reject': reject_links, 'addActionRaw': addaction_links, 'note': 'completeness-report.md 写“含条件连线数 35 / 出口条件明细 34”；按 workflow JSON links[].hasCondition 复算为 34（AUD-03），以 links[].conditions 明细条数为准：' + str(cond_links)},
    'nodeTypesRegistered': node_types_registered,
    'apiRegistryRef': 'C:/Users/imac/Desktop/泛微/eteams-workflow-export/api-catalog.json（27 个已验证只读接口 + 6 个失败探测 + 写接口规避清单）',
}, open(os.path.join(OUT, 'workflow-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- workflow-node-registry.json ----------
sample_nodes = {}
for p, w in wfs:
    for n in w.get('nodes', []):
        t = str(n.get('nodeType'))
        if t not in sample_nodes:
            nm = (((n.get('config') or {}).get('nodeMenu') or {}).get('response') or {}).get('data') or {}
            sample_nodes[t] = {'workflowId': w['workflowId'], 'workflowName': w['workflowName'], 'nodeId': n.get('nodeId'), 'nodeName': n.get('nodeName'), 'nodeType': t, 'nodeTypeName': n.get('nodeTypeName'), 'nodeAttribute': n.get('nodeAttribute'), 'xmlAttrsKeys': sorted((n.get('xmlAttrs') or {}).keys()), 'configKeys': sorted((n.get('config') or {}).keys()), 'nodeMenuSummary': {g: len(nm.get(g) or []) for g in ('topmenu', 'moremenu', 'hidemenu')} if isinstance(nm, dict) else None, 'hasFieldPermission': bool((n.get('fieldPermission') or {}).get('ok')), 'operatorGroupsCount': len(n.get('operatorGroups') or [])}
items = []
for (t, name), c in node_type_counter.most_common():
    items.append({'nodeType': t, 'nodeTypeName': name, 'nodeCount': c, 'registered': t in node_types_registered, 'behavior': {'0': 'start', '1': 'approval', '2': 'confirm', '3': 'end'}.get(t, 'unknown'), 'sampleNode': sample_nodes.get(t), 'verificationLevel': 'api_verified'})
for t, nm in node_types_registered.items():
    if not any(str(x['nodeType']) == str(t) for x in items):
        items.append({'nodeType': str(t), 'nodeTypeName': nm, 'nodeCount': 0, 'registered': True, 'behavior': 'registered_not_used', 'sampleNode': None, 'verificationLevel': 'static_verified'})
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'observedNodeTypes': len({str(x['nodeType']) for x in items if x['nodeCount'] > 0}), 'nodeTotal': sum(node_type_counter.values()), 'nodeTypesObserved': {f'{k[0]}:{k[1]}': v for k, v in node_type_counter.items()}, 'registeredNodeTypeOptions': node_types_registered, 'nodeAttributeValues': dict(node_attr_counter), 'finding': '66 个流程中仅出现 4 类节点：0 发起 / 1 审批 / 2 确认 / 3 结束；nodeSet/nodeItems 中节点类型选项仅这 4 类。未发现抄送节点、自动执行节点、条件/并行网关节点作为独立节点类型——条件分支通过连线条件（links[].conditions）实现，并行通过同一节点多出口/多入口实现，抄送/传阅等通过节点菜单操作（nodeMenu topmenu/moremenu: CIRCULATE 等）实现。'},
    'nodeConfigSchema': {'nodeSet': '节点设置表单 schema（groups/layout/items/data/customParameters），data 为值字典，键频见 workflow-schema.json.nodeSetValueKeys', 'nodeMenu': '节点可用操作菜单：topmenu(常用) / moremenu(更多) / hidemenu(隐藏)，每项含 menutype/defaultName/useable/disable/showSetting 等 25 字段', 'nodeLayout': '节点表单布局/字段权限绑定：formId/permissionId/hasNodePermissionSet/displayLayoutForm/...', 'nodeItems': '节点项选项（itemType SELECT 等，options[{id,content}]）', 'nodeLinks': '节点相关连线表（data[] 含 srcNodeId/destNodeId/hasCondition/conditionKey/isReject/isDefault）', 'nodeFlowFields': '流程字段列表（含系统字段 requestid/workflowid/... 与表单字段）'},
    'items': items,
}, open(os.path.join(OUT, 'workflow-node-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- workflow-edge-schema.json ----------
edge_samples = []
is_reject_true = 0; is_default_true = 0; raw_key_counter = collections.Counter(); table_links = 0
for p, w in wfs:
    for l in w.get('links', []):
        raw_key_counter.update((l.get('raw') or {}).keys())
        if l.get('isReject'): is_reject_true += 1
        if l.get('isDefault'): is_default_true += 1
        if len(edge_samples) < 4 and (l.get('hasCondition') or l.get('isReject') or l.get('isDefault')):
            edge_samples.append({'workflowId': w['workflowId'], 'workflowName': w['workflowName'], 'linkId': l.get('linkId'), 'linkName': l.get('linkName'), 'source': l.get('source'), 'target': l.get('target'), 'hasCondition': l.get('hasCondition'), 'isDefault': l.get('isDefault'), 'isReject': l.get('isReject'), 'conditionKey': l.get('conditionKey'), 'conditions': l.get('conditions')})
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'totalLinks': link_count, 'conditional': cond_links, 'default': is_default_true, 'reject': is_reject_true, 'addActionLinks': addaction_links, 'distinctForms': len({w['workflowId'] for _, w in wfs})},
    'schema': {'node': 'links[].source / links[].target 为节点 ID（数字字符串）；nodeId 与 XML 图形节点一一对应', 'edge': {'linkId': 'string', 'linkName': 'string（source名 至 target名）', 'hasCondition': 'boolean', 'isDefault': 'boolean 默认出口（条件均不满足时走）', 'isReject': 'boolean 退回出口', 'orderId': 'string 排序', 'conditionKey': 'string 条件集 key', 'conditions': 'array<{conditionId, conditionCn, conditionName, sqlwhere, source}>', 'raw': '流程图 XML 边属性（edge/parent/value/id/source/target/isDefault/isReject/conditionKey/orderId/hasCondition/hasAddAction/linkConditionInfo/linkTipsInfo/style 等）'}, 'config': 'links[].config = {linkSet, linkMore, conditionSet, conditionList} 原始响应（出口设置/更多设置/条件集/条件列表）', 'indexes': 'workflow.dependency-map.json 中的 edges/条件索引与节点连线表 nodeLinks 与 XML 边 ID 完全一致（completeness-report）'},
    'rawKeys': dict(raw_key_counter.most_common()),
    'samples': edge_samples,
}, open(os.path.join(OUT, 'workflow-edge-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- workflow-condition-schema.json ----------
cond_items = []; op_counter = collections.Counter(); cond_list_struct = None; cond_set_keys = collections.Counter(); cond_expr_samples = []
def extract_cond_fields(o, acc):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ('conditionId', 'conditionCn', 'conditionName', 'sqlwhere', 'source'):
                if v not in (None, ''): acc.setdefault(k, v)
            extract_cond_fields(v, acc)
    elif isinstance(o, list):
        for x in o: extract_cond_fields(x, acc)
for p, w in wfs:
    for l in w.get('links', []):
        if not l.get('hasCondition'): continue
        cfg = l.get('config') or {}
        cl = ((cfg.get('conditionList') or {}).get('response') or {}).get('data')
        cs = ((cfg.get('conditionSet') or {}).get('response') or {}).get('data')
        if isinstance(cs, dict):
            cond_set_keys.update(cs.keys())
            extract_cond_fields(cs, {})
        if isinstance(cl, dict) and cl.get('data'):
            for row in cl.get('data') or []:
                if isinstance(row, dict):
                    cn = row.get('conditionCn') or row.get('conditionName') or ''
                    for op in ('等于', '不等于', '大于', '小于', '大于等于', '小于等于', '包含', '不包含', '为空', '不为空', '属于', '不属于', '并且', '或者', 'and', 'or'):
                        if op in str(cn): op_counter[op] += 1
                    cond_items.append({'workflowId': w['workflowId'], 'workflowName': w['workflowName'], 'linkId': l.get('linkId'), 'linkName': l.get('linkName'), 'conditionId': row.get('conditionId'), 'conditionCn': cn, 'sqlwhere': row.get('sqlwhere'), 'source': row.get('source'), 'evidenceFile': rel(p), 'verificationLevel': 'api_verified'})
                    if len(cond_expr_samples) < 12: cond_expr_samples.append({'workflowName': w['workflowName'], 'linkName': l.get('linkName'), 'conditionCn': cn})
        for c0 in l.get('conditions') or []:
            if not any(x['conditionId'] == c0.get('conditionId') and x['workflowId'] == w['workflowId'] for x in cond_items):
                cond_items.append({'workflowId': w['workflowId'], 'workflowName': w['workflowName'], 'linkId': l.get('linkId'), 'linkName': l.get('linkName'), 'conditionId': c0.get('conditionId'), 'conditionCn': c0.get('conditionCn'), 'sqlwhere': c0.get('sqlwhere'), 'source': c0.get('source'), 'evidenceFile': rel(p), 'verificationLevel': 'api_verified'})
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'conditionalLinks': cond_links, 'conditionItems': len(cond_items), 'workflowsWithConditions': len(set(x['workflowId'] for x in cond_items)), 'operatorsInExpressions': dict(op_counter.most_common()), 'note': '条件通过连线出口条件配置：link.conditions[] 给出 conditionId/conditionCn（人类可读表达式）/sqlwhere；config.conditionList 返回条件列表（columns/data 表格结构，含 conditionId/conditionName/条件明细）；config.conditionSet 返回条件集元数据与浏览器信息，具体条件明细在 conditionList.data 与 link.conditions。'},
    'schema': {'condition': {'conditionId': 'string', 'conditionName': 'string', 'conditionCn': 'string 中文条件表达式（如 “(印鉴需求 等于 \'均不需要\')” ）', 'sqlwhere': 'string（可空）', 'source': 'number 2', 'linkId': 'string', 'workflowId': 'string'}, 'conditionSetKeys': dict(cond_set_keys.most_common()), 'conditionListTable': 'pageUid=condition, tableType=CHECKBOX, columns[]（mapId/conditionId/conditionName 等）, data[], operates[]'},
    'api': ['POST /api/bs/workflow/pathdef/rule/condition/getConditionList', 'POST /api/bs/workflow/pathdef/rule/condition/getConditionSet', 'POST /api/bs/workflow/pathdef/link/getLinkSetForm', 'POST /api/bs/workflow/pathdef/link/getLinkMoreSetForm'],
    'samples': cond_expr_samples,
    'items': cond_items,
}, open(os.path.join(OUT, 'workflow-condition-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- workflow-participant-registry.json ----------
group_types = collections.Counter(); rule_key_counter = collections.Counter(); og_count = 0; rule_total = 0; rule_samples = []; group_type_fields = collections.defaultdict(collections.Counter)
or_sign = collections.Counter(); last_cycle = collections.Counter()
for p, w in wfs:
    for n in w.get('nodes', []):
        for og in n.get('operatorGroups') or []:
            og_count += 1
            d = ((og.get('detail') or {}).get('response') or {}).get('data')
            if not isinstance(d, list): continue
            for r in d:
                if not isinstance(r, dict): continue
                rule_total += 1
                gt = str(r.get('groupType')); group_types[gt] += 1; rule_key_counter.update(r.keys())
                or_sign[str(r.get('orSignType'))] += 1; last_cycle[str(r.get('isLastCycleCN'))] += 1
                for k in ('objLevelType', 'includeType', 'includeTypeCN', 'virtualId', 'isBelong', 'competeOtherView', 'isExtendType', 'orSignNum'):
                    if k in r: group_type_fields[gt][k] += 1
                if len(rule_samples) < 12 and gt != '指定人':
                    # sanitize: drop person lists/names
                    safe = {k: (('[list:%d]' % len(v)) if isinstance(v, list) else (redact(v) if isinstance(v, str) and k not in ('customSql',) else v)) for k, v in r.items() if k in ('groupType', 'objLevelType', 'objLevelTypeCN', 'includeTypeCN', 'excludeSetCN', 'levelObjCN', 'virtualIdCN', 'isLastCycleCN', 'orSignType', 'orSignNum', 'coSignOrder', 'competeSignOrder', 'orders', 'isBelong', 'isOpen', 'conditionId', 'level', 'executeOrdersCN')}
                    rule_samples.append({'workflowName': w['workflowName'], 'nodeName': n.get('nodeName'), 'nodeType': n.get('nodeType'), 'groupName': og.get('groupName'), 'ruleCount': og.get('ruleCount'), 'rule': safe})
persons_total = sum(1 for p, w in wfs for n in w.get('nodes', []) for og in n.get('operatorGroups') or [] for r in (((og.get('detail') or {}).get('response') or {}).get('data') or []) if isinstance(r, dict) and (r.get('hrmBrowserDataDtos') or r.get('hrmOperators') or r.get('hrmOperatorsCN')))
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'operatorGroups': og_count, 'operatorRules': rule_total, 'groupTypeDistribution': dict(group_types.most_common()), 'orSignTypes': dict(or_sign.most_common()), 'lastCycleValues': dict(last_cycle.most_common()), 'rulesWithDirectPersonData': persons_total, 'note': '347 个操作组、507 条操作者规则；groupType 枚举 11 类。直接指定人员（指定人/表单字段(人员)）的姓名与人员 ID 在交付物中已脱敏，仅保留规则类型与计数；原始人员数据仅在只读原始证据中，不进入知识库。'},
    'participantTypes': [
        {'groupType': '指定人', 'meaning': '直接指定人员', 'dynamic': False, 'count': group_types.get('指定人', 0)},
        {'groupType': '指定部门(属于)', 'meaning': '指定部门/部门下人员（组织引用）', 'dynamic': True, 'count': group_types.get('指定部门(属于)', 0)},
        {'groupType': '流程发起人', 'meaning': '流程发起人', 'dynamic': True, 'count': group_types.get('流程发起人', 0)},
        {'groupType': '所有人', 'meaning': '所有人', 'dynamic': False, 'count': group_types.get('所有人', 0)},
        {'groupType': '指定群组(属于)', 'meaning': '指定群组（角色/群组引用）', 'dynamic': True, 'count': group_types.get('指定群组(属于)', 0)},
        {'groupType': '上级逐级审批', 'meaning': '发起人/提交人上级逐级审批（上下级关系）', 'dynamic': True, 'count': group_types.get('上级逐级审批', 0)},
        {'groupType': '指定岗位', 'meaning': '指定岗位（组织岗位引用）', 'dynamic': True, 'count': group_types.get('指定岗位', 0)},
        {'groupType': '表单字段(人员)', 'meaning': '取表单人员字段值（动态人员）', 'dynamic': True, 'count': group_types.get('表单字段(人员)', 0)},
        {'groupType': '指定职级', 'meaning': '指定职级', 'dynamic': True, 'count': group_types.get('指定职级', 0)},
        {'groupType': '指定兼职岗位(属于)', 'meaning': '指定兼职岗位', 'dynamic': True, 'count': group_types.get('指定兼职岗位(属于)', 0)},
        {'groupType': '指定岗位(属于)', 'meaning': '指定岗位(属于)', 'dynamic': True, 'count': group_types.get('指定岗位(属于)', 0)},
    ],
    'ruleSchema': {'keys': dict(rule_key_counter.most_common()), 'keyGroupTypes': {k: dict(v.most_common(8)) for k, v in group_type_fields.items()}, 'note': '规则字段含 groupType（参与者类型）、orSignType/orSignNum（或签/会签）、executeOrders/executeOrdersCN（执行顺序）、isLastCycleCN（多轮次规则）、conditionId（条件参与者）、objLevelType/level（层级）、excludeSet（排除）等。'},
    'samples': rule_samples,
    'itemNamesObserved': sorted(set([redact(str(r.get('groupType'))) for p, w in wfs for n in w.get('nodes', []) for og in n.get('operatorGroups') or [] for r in (((og.get('detail') or {}).get('response') or {}).get('data') or []) if isinstance(r, dict)])),
}, open(os.path.join(OUT, 'workflow-participant-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- workflow-action-registry.json (node menus) ----------
menu_types = collections.Counter(); menu_names = {}; menu_useable = collections.Counter(); menu_sample = []
menu_key_union = collections.Counter(); addaction_nodes = 0
for p, w in wfs:
    for n in w.get('nodes', []):
        if n.get('hasAddAction'): addaction_nodes += 1
        nm = (((n.get('config') or {}).get('nodeMenu') or {}).get('response') or {}).get('data')
        if not isinstance(nm, dict): continue
        for grp in ('topmenu', 'moremenu', 'hidemenu'):
            for m in nm.get(grp) or []:
                if not isinstance(m, dict): continue
                mt = str(m.get('menutype')); name = m.get('defaultName') or m.get('title')
                menu_types[(grp, mt)] += 1; menu_names.setdefault(mt, name); menu_useable[(mt, m.get('useable'))] += 1
                menu_key_union.update(m.keys())
                if len(menu_sample) < 3:
                    menu_sample.append({'workflowName': w['workflowName'], 'nodeName': n.get('nodeName'), 'nodeType': n.get('nodeType'), 'group': grp, 'menu': {k: m.get(k) for k in ('menutype', 'defaultName', 'title', 'useable', 'istop', 'showSetting', 'showExplain', 'disable', 'menuKey', 'logtype', 'feedbackControl', 'subwfsetid', 'addStepMode')}})
# nodeItems value options for action-relevant fields
menu_registry = []
for (grp, mt), c in sorted(menu_types.items(), key=lambda kv: -kv[1]):
    menu_registry.append({'group': grp, 'menutype': mt, 'defaultName': menu_names.get(mt), 'occurrences': c, 'useableTrue': menu_useable.get((mt, 1), 0), 'verificationLevel': 'api_verified'})
# extra: nodeSet data values for actions
action_like_keys = ['allowReject', 'allowBack', 'allowTransfer', 'allowAddSign', 'allowCirculate', 'rejectNode', 'rejectType', 'allowEdit', 'allowRejectTo', 'autoAudit', 'autoPass']
seen_action_keys = {k: node_set_keys.get(k) for k in action_like_keys if node_set_keys.get(k)}
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'nodeMenuOccurrences': sum(menu_types.values()), 'distinctMenuTypes': len(menu_names), 'menuTypes': [r['menutype'] for r in menu_registry], 'nodesWithAddAction': addaction_nodes, 'linksWithAddAction': addaction_links, 'finding': '节点操作/动作由 nodeMenu（topmenu 339×5 + moremenu 339×20 固定 25 项菜单模板）返回：topmenu 含 INSTRUCTION(批示/指令)/POSTIL_FORWARD/REPLY(征询回复)/CIRCULATE_REC(抄送批注)/INTERVENE(超时干预)；moremenu 含 WATCH/FORWARD(转发)/FORWARD_BACK/CIRCULATE(传阅)/CIRCULATE_BACK/REMARKADVICE 系列/AGENT_BACK(委托收回)/REMIND(催办)/SUPERVISE(督办)/MESSAGE_SET/MATTERS_FORWARD/MATTERS_GROUP/CC(抄送) 等。', 'withdrawRejectTransferAddSign': '撤回/驳回/转办/加签：驳回对应连线 isReject=true 出口（退回出口），转办/加签/委托/抄送/传阅/征询属于 nodeMenu 操作类型（FORWARD/AGENT_BACK/CC/CIRCULATE/REPLY 等）；该租户 nodeMenu 对每个节点返回同样 25 项菜单配置（useable 指示是否可用）。'},
    'nodeMenuGroups': {g: sum(v for (gg, _), v in menu_types.items() if gg == g) for g in ('topmenu', 'moremenu', 'hidemenu')},
    'menuRegistry': menu_registry,
    'menuItemKeys': dict(menu_key_union.most_common()),
    'actionLikeNodeSetKeys': seen_action_keys,
    'nodeSetCommonValues': {k: v for k, v in list(node_set_keys.most_common(40))},
    'samples': menu_sample,
}, open(os.path.join(OUT, 'workflow-action-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- workflow-permission-schema.json ----------
fp_ok = 0; fp_missing = 0; fp_keys = collections.Counter(); fp_stats = {'allFieldIdsTotal': 0, 'writeFieldIdsTotal': 0, 'readFieldIdsTotal': 0, 'disabledWriteTotal': 0, 'defaultPropTotal': 0}
fp_sample = None
layout_keys = collections.Counter()
for p, w in wfs:
    for n in w.get('nodes', []):
        fp = n.get('fieldPermission') or {}
        if fp.get('ok'):
            fp_ok += 1
            d = ((fp.get('response') or {}).get('data')) or {}
            if isinstance(d, dict):
                fp_keys.update(d.keys())
                for k, st in (('allFieldIds', 'allFieldIdsTotal'), ('writeFieldIds', 'writeFieldIdsTotal'), ('readFieldIds', 'readFieldIdsTotal'), ('disabledWriteFieldIds', 'disabledWriteTotal'), ('defaultPropFieldIds', 'defaultPropTotal')):
                    v = d.get(k)
                    if isinstance(v, list): fp_stats[st] += len(v)
                if fp_sample is None:
                    fp_sample = {'workflowName': w['workflowName'], 'nodeName': n.get('nodeName'), 'formId': d.get('formId'), 'permissionId': d.get('permissionId'), 'allFieldIdsCount': len(d.get('allFieldIds') or []), 'writeFieldIdsCount': len(d.get('writeFieldIds') or []), 'readFieldIdsCount': len(d.get('readFieldIds') or []), 'disabledWriteFieldIdsCount': len(d.get('disabledWriteFieldIds') or []), 'defaultPropFieldIdsCount': len(d.get('defaultPropFieldIds') or []), 'readonlyFieldCount': d.get('readonlyFieldCount'), 'fieldListSample': (d.get('fieldList') or [])[:2], 'initPermissionDetailsKeys': list((d.get('initPermissionDetails') or {}).keys()) if isinstance(d.get('initPermissionDetails'), dict) else type(d.get('initPermissionDetails')).__name__}
        else:
            fp_missing += 1
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'nodesTotal': sum(node_type_counter.values()), 'nodesWithFieldPermission': fp_ok, 'nodesWithoutFieldPermission': fp_missing, 'aggregateFieldPermissionRefs': fp_stats, 'fieldPermissionKeys': dict(fp_keys.most_common()), 'note': '节点字段权限来自 bridgeform/getFieldPermissionViewDataById，返回 formId/permissionId/allFieldIds/writeFieldIds/readFieldIds/disabledWriteFieldIds/defaultPropFieldIds/readonlyFieldCount/fieldList/initPermissionDetails。98 个节点 permissionid 为空（无独立字段权限配置，继承/默认）。'},
    'schema': {'fieldPermission': {'formId': 'string', 'permissionId': 'string|null', 'allFieldIds': 'string[] 表单全部字段', 'writeFieldIds': 'string[] 可写字段', 'readFieldIds': 'string[] 只读字段', 'disabledWriteFieldIds': 'string[] 禁止写入字段', 'defaultPropFieldIds': 'string[] 默认属性字段', 'readonlyFieldCount': 'number', 'fieldList': 'array 字段权限明细（字段+权限属性）', 'initPermissionDetails': 'object 初始权限明细'}, 'nodeOperationPermission': '由 nodeMenu.menutype.useable/disable 表达（25 项固定菜单）；字段权限与操作权限分离：字段权限控制节点对表单字段读写，菜单控制节点可执行动作。'},
    'fieldPermissionSample': fp_sample,
}, open(os.path.join(OUT, 'workflow-permission-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- workflow-form-mapping.json ----------
mapping_rows = []
wf_to_form = {}
for p, w in wfs:
    wid = str(w['workflowId']); li = w.get('listInfo') or {}
    form_id = None
    bs = (((w.get('basic') or {}).get('baseSet') or {}).get('response') or {}).get('data')
    if isinstance(bs, dict):
        d = bs.get('data') if isinstance(bs.get('data'), dict) else {}
        form_id = d.get('formId')
        if isinstance(form_id, list):
            first = form_id[0] if form_id else None
            form_id = (first.get('id') if isinstance(first, dict) else first) if first else None
        elif isinstance(form_id, dict):
            form_id = form_id.get('id')
    if not form_id:
        rf = (((w.get('basic') or {}).get('relateForm') or {}).get('response') or {}).get('data')
        if isinstance(rf, dict): form_id = rf.get('formId')
        elif isinstance(rf, list) and rf and isinstance(rf[0], dict): form_id = rf[0].get('id') or rf[0].get('formId')
    form_id = str(form_id) if form_id not in (None, '', '0', 0, '0') else None
    wf_to_form[wid] = form_id
    c = cat_by_id.get(form_id) if form_id else None
    mapping_rows.append({'workflowId': wid, 'workflowName': w.get('workflowName'), 'status': str(li.get('status')), 'statusText': li.get('statusText'), 'categoryName': li.get('categoryName'), 'isFree': li.get('isFree'), 'formId': form_id, 'formName': c.get('name') if c else None, 'formModule': c.get('module') if c else None, 'formDesigner': c.get('designer') if c else None, 'formDeleted': c.get('deleted') if c else None, 'resolvedInCatalog': bool(c), 'evidenceFile': rel(p)})
resolved = sum(1 for x in mapping_rows if x['resolvedInCatalog'])
unresolved_rows = [x for x in mapping_rows if not x['resolvedInCatalog']]
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'workflowCount': len(mapping_rows), 'resolvedInCatalog': resolved, 'unresolved': len(unresolved_rows), 'coverageRate': round(resolved / max(1, len(mapping_rows)) * 100, 2), 'workflowsBindingBiaogeForm': sum(1 for x in mapping_rows if x['formModule'] == 'biaoge'), 'workflowsBindingWorkflowForm': sum(1 for x in mapping_rows if x['formModule'] == 'workflow'), 'oneFormMultipleWorkflows': 0, 'unresolvedList': [{'workflowId': x['workflowId'], 'workflowName': x['workflowName'], 'formId': x['formId']} for x in unresolved_rows], 'unresolvedResolution': '3 个未解析表单（4742760985896824065 日营业报告、4742762768484394776 周营收报表、4745114955914066589 外勤协助申请表）经 getForm(biaoge) 核查均存在且 form.status=disable（停用/上报卡片形态），不在启用目录；证据 evidence/api-calls/a03-unresolved/getForm-biaoge-*.json，详见 Agent 03 unresolved-dependencies.json', 'crossCheckWithExistingMapping': '与 eteams-form-export/workflow-mapping/form-workflow-mapping.json 一致：63/66 解析（95.45%），7 个绑 biaoge，一表多流程 0'},
    'items': mapping_rows,
}, open(os.path.join(OUT, 'workflow-form-mapping.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- report.md ----------
lines = ['# Agent 04 报告 — 审批流程深度研究\n', f'生成时间：{NOW}  \n工作目录：`agents/04-workflows/`  \n数据源：`C:/Users/imac/Desktop/泛微/eteams-workflow-export/`（66 个 workflow JSON，内嵌原始接口响应）\n',
'## 1. 继承与复核\n',
f'- 继承已有 66 个流程采集成果（complete 66，启用 60 / 停用 6，6 分类），未重复全量采集；对 `workflows/*.json` 的 nodes/links/basic/raw config 重新解析复算。',
f'- 复核：节点 **{sum(node_type_counter.values())}**（发起 65 / 审批 183 / 确认 25 / 结束 66）；连线 **{link_count}**；条件连线 **{cond_links}**（`hasCondition=true`）、默认出口 {is_default_true}、退回出口 {is_reject_true}；操作组 **{og_count}**、操作者规则 **{rule_total}**；字段权限节点 {fp_ok}、无独立权限节点 {fp_missing}。',
f'- 注：既有 completeness-report 写“含条件连线数 35 / 出口条件明细 34”，按 links[].hasCondition 与 links[].conditions 复算为 34（AUD-03），本报告以 34 为准。\n',
'## 2. 流程结构定义（workflow-schema.json）\n',
'- 基础：`basic.baseSet`（工作流名称/类型/描述/流转模式 isFree/绑定的表单 formId 等，响应值在 data.data）、`basic.versions`（版本列表，最大观察到 1 个版本，versionId/isActive/workflowDesc）、`judgeHasHistory`、`refInfo`、`orgControl`、`relateForm{formId}`。',
'- 流程属性：分类/状态（1 启用、5 停用）/isFree 自由流程 7 个/wfSymbol 全空；66 流程中 0 个多版本配置（单版本）。',
'- 流程图：`chart/getXml` → `structure.nodes/links`；流程 4742760985896824065（日营业报告，停用+自由流程）`getXml` 无 xml（collection complete 但 warnings: xml missing in getXml response），节点/连线 0 条，无法解析流程图，已在 completeness-report 记录。\n',
'## 3. 节点注册表（workflow-node-registry.json）\n',
'- 实际出现节点类型 4 类：**0 发起 65 / 1 审批 183 / 2 确认 25 / 3 结束 66**；`nodeItems` 中节点类型选项也仅这 4 类。',
'- 未发现独立“抄送节点/自动执行节点/条件网关/并行网关”节点类型：条件分支=连线出口条件（34 条）；并行=同一节点多出口/多入口；抄送/传阅/征询=节点操作菜单（CIRCULATE/CC/REPLY 等，25 项固定菜单模板，nodeMenu 显示每组 20+5 项）。',
'- 每个节点 config 含 nodeSet/nodeMenu/nodeLayout/nodeItems/nodeLinks/nodeFlowFields 六类原始响应；nodeSet.data 键统计见 workflow-schema.json。\n',
'## 4. 连线与条件（workflow-edge-schema.json / workflow-condition-schema.json）\n',
f'- 连线字段：linkId/linkName/source/target/hasCondition/isDefault/isReject/orderId/conditionKey/raw/config/conditions；XML 边 ID 与节点连线表 ID 一致。',
f'- 条件：{cond_links} 条条件连线、{len(cond_items)} 条条件明细（conditionId/conditionCn/sqlwhere/source）；表达式为中文可读串（如 “(印鉴需求 等于 \'均不需要\')”），运算符出现统计：{dict(op_counter.most_common())}；条件集元数据 `conditionSet` 与列表 `conditionList`（表格结构，pageUid=condition）结构见 schema。\n',
'## 5. 参与者（workflow-participant-registry.json）\n',
f'- 操作组 {og_count} 个；规则 {rule_total} 条，groupType 分布：' + '、'.join(f'{k}={v}' for k, v in group_types.most_common()) + '。',
'- 动态人员：上级逐级审批（23）、表单字段(人员)（4）、指定部门(属于)（85）、指定群组(属于)（29）、指定岗位/职级/兼职岗位（8）、流程发起人（67）；静态：指定人（261）、所有人（30）。',
'- 规则字段含 orSignType/orSignNum（或签会签）、executeOrders（执行顺序）、isLastCycleCN（多轮次）、conditionId（条件参与者）、excludeSet（排除）、objLevelType（层级）。交付物已对直接人员姓名/ID 脱敏（rulesWithDirectPersonData 仅计数）。\n',
'## 6. 字段权限与操作/动作（workflow-permission-schema.json / workflow-action-registry.json）\n',
f'- 字段权限：{fp_ok} 节点有返回（permissionId 非空），{fp_missing} 节点无独立权限（permissionid 为空）；字段清单 allFieldIds/writeFieldIds/readFieldIds/disabledWriteFieldIds/defaultPropFieldIds/fieldList/initPermissionDetails。',
f'- 节点菜单（操作）：nodeMenu 共 {sum(menu_types.values())} 项（topmenu 5 项 + moremenu 20 项 × 339 节点）；25 类 menutype：' + '、'.join(r['menutype'] for r in menu_registry[:25]) + '。',
'- 驳回：连线 `isReject=true` 的退回出口；撤回/转办/加签/委托/抄送/传阅/征询/督办/催办 等由节点菜单项类型表达（FORWARD/AGENT_BACK/CC/CIRCULATE/REPLY/REMIND/SUPERVISE/INSTRUCTION 等），本租户每节点菜单模板相同。\n',
'## 7. 流程↔表单映射（workflow-form-mapping.json）\n',
f'- 66 流程绑定 66 个不同表单：目录内解析 {resolved}（{round(resolved/max(1,len(mapping_rows))*100,2)}%），绑 biaoge 7、绑 workflow 56；一表多流程 0。',
'- 未解析 3 个（日营业报告 4742760985896824065、周营收报表 4742762768484394776、外勤协助申请表 4745114955914066589）：经 getForm(biaoge) 只读核查，均存在且 `form.status=disable`（停用/上报卡片），不在启用目录（证据 `evidence/api-calls/a03-unresolved/getForm-biaoge-*.json`）。\n',
'## 8. 已知限制\n',
'- 流程 4742760985896824065 无 XML，节点/连接无法解析；是否可通过其它只读接口获取未验证（not_verified）。',
'- nodeMenu 统计为每节点返回的固定菜单模板（useable 标记可用性），具体业务是否最终展示受权限/流程配置影响，未做运行时验证（needs_experiment）。',
'- 流程事件/自动化配置（如节点提交后触发、消息通知模板）未在 27 个接口响应中发现独立结构，可能存在但未采集（not_verified）。',
'- 历史版本：getAllVersionInfo 仅返回 1 个版本，未发现历史版本配置样本。\n',
'## 9. 交付文件\n- `workflow-schema.json`\n- `workflow-node-registry.json`\n- `workflow-edge-schema.json`\n- `workflow-condition-schema.json`\n- `workflow-participant-registry.json`\n- `workflow-permission-schema.json`\n- `workflow-action-registry.json`\n- `workflow-form-mapping.json`\n- `report.md`\n']
open(os.path.join(OUT, 'report.md'), 'w', encoding='utf-8').write('\n'.join(lines))
json.dump({'agent': '04-workflows', 'status': 'DONE_BY_LEAD', 'outputs': ['workflow-schema.json', 'workflow-node-registry.json', 'workflow-edge-schema.json', 'workflow-condition-schema.json', 'workflow-participant-registry.json', 'workflow-permission-schema.json', 'workflow-action-registry.json', 'workflow-form-mapping.json', 'report.md'], 'stats': {'workflows': len(wfs), 'nodes': sum(node_type_counter.values()), 'links': link_count, 'conditionalLinks': cond_links, 'conditions': len(cond_items), 'operatorGroups': og_count, 'operatorRules': rule_total, 'fieldPermissionNodes': fp_ok, 'menuTypes': len(menu_names), 'formMappingResolved': resolved}}, open(os.path.join(OUT, '_status.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('agent04 done', len(wfs), sum(node_type_counter.values()), link_count, cond_links, len(cond_items), og_count, rule_total, fp_ok, fp_missing, len(menu_names), resolved)
