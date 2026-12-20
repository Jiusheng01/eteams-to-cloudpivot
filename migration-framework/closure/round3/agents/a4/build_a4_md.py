#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate WORKFLOW_GRAPH_COMPARISON.md and DEFECTS_AND_TESTS.md from A4 JSON outputs."""
import json, pathlib, datetime
from collections import Counter, OrderedDict
A4 = pathlib.Path(r'D:\奥哲迁移\自动化\migration-framework\closure\round3\agents\a4')
D = json.loads((A4 / 'WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json').read_text(encoding='utf-8'))
R = json.loads((A4 / 'RULE_COVERAGE.json').read_text(encoding='utf-8'))
REP = json.loads((A4 / 'report.json').read_text(encoding='utf-8'))
S = D['summary']; C = D['crossWorkflowFindings']; NS = D['notifyAndCallbackScan']

def esc(s):
    return str(s).replace('|', '\\|').replace('\n', ' ')

def short(v, n=140):
    if v is None: return 'null'
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    v = str(v).replace('|', '\\|').replace('\n', ' ')
    return v if len(v) <= n else v[:n - 1] + '…'

def rule_brief(r):
    parts = []
    if r.get('itemName'): parts.append(str(r['itemName']))
    if r.get('groupType'): parts.append('group=' + str(r['groupType']) + ('/' + str(r['groupTypeId']) if r.get('groupTypeId') else ''))
    if r.get('includeTypeCN'): parts.append('include=' + str(r['includeTypeCN']) + ('(' + str(r.get('includeType')) + ')' if r.get('includeType') is not None else ''))
    if r.get('signOrder') is not None and r.get('signOrder') != -1:
        parts.append('signOrder=' + str(r['signOrder']) + ('/' + str(r.get('signOrderCN')) if r.get('signOrderCN') else ''))
    parts.append('orSign=' + str(r.get('orSignType')) + '/' + str(r.get('orSignNum')))
    if r.get('conditionId') not in (None, '-1', ''): parts.append('condId=' + str(r['conditionId']))
    if r.get('condition'): parts.append('condition=[' + str(r['condition']) + ']')
    return '; '.join(parts)

def participant_brief(t):
    p = t.get('participantParsed')
    if p is None: return 'null'
    if isinstance(p, list): return '[' + ', '.join(str(x) for x in p) + ']'
    return str(p)

L = []
L.append('# 工作流图对比：源 eteams 工作流 → 目标 CloudPivot 草稿（5 条全量）')
L.append('')
L.append(f'- 生成时间：{D["generatedAt"]}；任务：R3-A4（a4-workflow）；轮次：ROUND3-LAYOUT-FULL-CLOSURE')
L.append(f'- 源指纹 SHA-256：`{D["evidence"]["sourceSnapshot"]["sourceFingerprintSha256"]}`')
L.append(f'- 证据：`SOURCE_APPLICATION_SNAPSHOT.json`（sha256 `{D["evidence"]["sourceSnapshot"]["sha256"]}`）、`TARGET_APPLICATION_IR.json`（`{D["evidence"]["targetApplicationIr"]["sha256"]}`）、`closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json`（`{D["evidence"]["targetBaselineReadback"]["sha256"]}`，capturedAt `{D["evidence"]["targetBaselineReadback"]["capturedAt"]}`，为 REPAIR-02 发布后的 get_draft 回读）、`RUN-20261220-HR-REPAIR-02`（36 HTTP 调用，6/6 操作完成，ledger 36 行）')
L.append('- 只读冻结证据；本轮未做任何平台/CDP/网络调用、未执行业务审批或运行时记录。目标值均为发布后草稿回读，不宣称 runtime_verified。')
L.append('- 隐私：具名审批人仅以快照稳定化名 `SRC_NAMED_APPROVER_nn` 出现；原始 `itemName` 与签名条件中的人名已替换为化名；节点标签按快照原文保留；未新增原始操作者 `itemName`。')
L.append('')
L.append('## 1. 总览')
L.append('')
L.append('| 源流程 | 目标 workflowCode | 源节点/边/条件 | 目标活动/规则/条件 | +1 合成发起 | 审批序列保持 | 节点分类(源→目标) | 边分类 | 目标布局 |')
L.append('|---|---|---|---|---|---|---|---|---|')
for a in D['workflows']:
    nc = a['classificationCounts']['nodes']; ec = a['classificationCounts']['edges']
    L.append(f"| {a['sourceName']}（{a['sourceWorkflowId']}） | `{a['targetWorkflowCode']}`（schema `{a['targetSchemaCode']}`） | {a['source']['nodeCount']} / {a['source']['edgeCount']} / {a['source']['conditionCount']} | {a['target']['activityCount']} / {a['target']['ruleCount']} / {a['target']['conditionCount']} | 是（Activity1 START + Activity2 发起） | {'✅ 是' if a['approvalSequencePreserved'] else '❌ 否'} | " + ', '.join(f'{k}={v}' for k, v in nc.items()) + f" | {', '.join(f'{k}={v}' for k, v in ec.items())} | x=327 纵向线性，y=36+100k |")
L.append('')
L.append(f'- 源合计：**{S["sourceNodeCount"]} 节点 / {S["sourceEdgeCount"]} 边 / {S["sourceConditionCount"]} 条件**；操作者规则 {S["sourceOperatorRuleCount"]} 条（{S["sourceOperatorGroupCount"]} 组；其中具名化名规则 {S["sourceNamedOperatorRuleCount"]} 条）；节点字段权限记录 {S["sourceNodeFieldPermissionRecords"]} 条（仅 {S["sourcePopulatedFieldPermissions"]} 条有 permissionId，{29 - S["sourcePopulatedFieldPermissions"]} 条为空/未采集）；节点菜单动作对象 {S["sourceActionObjects"]} 个 / {S["sourceMenuEntries"]} 项（启用 {S["sourceEnabledMenuEntries"]} 项）；businessRules=0；流程级 dataRules=0。')
L.append(f'- 目标合计：**{S["targetActivityCount"]} 活动 / {S["targetRuleCount"]} 规则 / {S["targetConditionCount"]} 条件**；其中 5 个 Activity1 START + 5 个合成 Activity2 发起/{{Originator}} + 19 个源审批映射 + 5 个 END；规则 = 24 条源边映射 + 5 条 Activity1→Activity2 平台脚手架；全部目标草稿 `published=true`、`visibleType=2`、`templateType=DRAFT`，全部为单一纵向线性链（无分支、无并行、无 else/formula/ruleConditionGroup）。')
L.append(f'- 审计映射：29/29 源节点均映射到目标活动（5 equivalent + 24 mismatch）；源节点→目标活动覆盖率 29 + 5 脚手架 = 34；24/24 源边均 1:1 映射到目标规则（equivalent），另 5 条脚手架规则为 `unexpected`（平台必需、良性、不改变审批序列）。')
L.append(f'- 目标全部 24 个 PARTICIPANT 活动共 **{S["targetPropertyPermissionEntriesTotal"]} 条 propertyPermissions**，`visible=true`={S["targetPropertyPermissionVisibleTrue"]}、`editable=true`={S["targetPropertyPermissionEditableTrue"]}、`required=true`={S["targetPropertyPermissionRequiredTrue"]}——全部为 false（见 D-A4-01）。')
L.append('')
L.append('## 2. 审批序列与合成发起节点验证（关键结论）')
L.append('')
L.append('**结论：5/5 流程源审批序列保持；合成发起节点不改变审批顺序、不增删/重排任何业务审批节点。**')
L.append('')
L.append('| 流程 | 源流程序列（按原始 links 推导） | 目标活动序列（readback） | 源审批序列 → 目标审批序列 | 24/24 源边映射 + 5 脚手架 |')
L.append('|---|---|---|---|---|')
for a in D['workflows']:
    sc = a['target']['sequenceCheck']
    L.append(f"| {a['sourceName']} | {' → '.join(sc['sourceFlowSequence'])} | {' → '.join(sc['targetSequence'])} | {' → '.join(sc['sourceApprovalSequence'])} → {' → '.join(sc['targetApprovalSequence'])}；保持={sc['approvalSequencePreserved']} | 源边映射 {sc['sourceEdgesMappedToTargetRules']}/{sc['sourceEdgeCount']}，脚手架 {sc['scaffoldRuleCount']} |")
L.append('')
L.append('- 源 `发起节点` 映射为平台必需的 `Activity2 发起/{Originator}`；原 `Activity1 START` 是目标引擎脚手架（`unexpected`，platformRequired，无源对应物、无审批语义）。')
L.append('- 源 `发起→第一个审批` 边映射为 `Activity2→Activity3`；`Activity1→Activity2` 是新加的脚手架规则，不改写源边。其余源边逐条映射到 `Activity3→Activity4...→END`。')
L.append('- 原始 Source IR 节点数组顺序不等于流顺序的场景（如离职交接清单/离职申请表/实习入职申请表/转岗申请单中结束节点或部分审批节点在数组中靠前）：本审计按 `links` 拓扑推导 flow order；目标审批顺序与拓扑流顺序一致。原始数组顺序、flow order 均已写入 JSON 的 `source.rawArrayOrder` / `source.flowOrderFromEdges`。')
L.append('- 合成发起节点的**唯一语义偏差**：`实习/入职申请表` 的源发起节点是“指定人”，5 条操作者规则（化名 `SRC_NAMED_APPROVER_03` ×1 + `SRC_NAMED_APPROVER_04` ×4；2 个不同具名操作者），而目标 Activity2 为无限制 `{{Originator}}`；发起资格限制丢失（D-A4-05）。其余 4 个流程源发起为“所有人”，合成发起与其等价。')
L.append('- `build_target_ir.nodeMapping` 仅记录 19 个审批节点 + `__SYNTHETIC_ORIGINATOR__`（共 24 条：onboard 3、regular 5、transfer 4、resign 5、handover 7）；**未记录 5 个源发起节点与 5 个源结束节点的映射**（本审计已补齐）。')
L.append('')
L.append('## 3. 条件、分支、并行与原始证据核查')
L.append('')
L.append('| 流程 | 快照 conditionCount | IR coverage conditionCount / conditionalEdgeCount | 原始 links 数 | hasCondition=true | isReject=true | isDefault=true | conditionList/Set present | 非 0/1/3 类型节点 | 原始线性链 | 目标规则条件/else/formula |')
L.append('|---|---|---|---|---|---|---|---|---|---|---|')
for a in D['workflows']:
    rc = a['source']['rawWorkflowChecks']
    L.append(f"| {a['sourceName']} | {a['source']['conditionCount']} | 0 / 0 | {rc['linkCount']} | {rc['linksWithCondition']} | {rc['linksIsReject']} | {rc['linksIsDefault']} | {rc['linksWithConditionRawConfig']} | {rc['rawRejectOrBranchNodes']} | {rc['rawLinearChain']} | 0 条件 / 0 else / 0 formula |")
L.append('')
L.append('- **源流程条件总数 = 0**（快照/IR/原始 links 三处一致）。原始 links 的 `config.conditionSet` / `conditionList` 均为 `{{present:false}}`；所有 24 条 link `hasCondition=false`、`conditions=[]`、`conditionKey=""`、`isReject=false`、`isDefault=false`。无排他网关、无条件分支、无并行分支、无驳回分支、无隐藏复杂分支。源节点类型分布：发起(0)=5、审批(1)=19、结束(3)=5；无类型 2/网关节点。')
L.append('- 目标全部规则 `ruleConditionGroup=[]`、`formula=""`、`text=""`、`utilizeElse=false`、`alternativeFlag=false`、`fixedPoint=true`；全部活动 `preCondition={"type":"ALL","rule":{}}`；无并行分支（线性链唯一后继；`participationModel="PARALLEL"` 只是模板默认的活动参与者模型字段，不构成图分支）。')
L.append('- **操作者规则级签署条件**（不是流程图分支条件）：仅 2 个节点带条件文本，均属“上级逐级审批”动态链：')
for a in D['workflows']:
    for n in a['nodeMapping']:
        if n['sourceNode']['signConditions'] or n['sourceNode']['nonDefaultConditionIds']:
            L.append(f"  - `{a['targetWorkflowCode']}` / {n['sourceNode']['nodeName']}：groupTypes={n['sourceNode']['groupTypes']}，conditionId(s)={n['sourceNode']['nonDefaultConditionIds']}，condition=`{'; '.join(n['sourceNode']['signConditions'])}` → 目标 `{n['targetActivity']['activityCode']}` participant={participant_brief(n['targetActivity'])}、approveExit={n['targetActivity']['approveExit']}、无任何条件规则。")
L.append('- 另一处“上级逐级审批”节点（`mhr_wf_regular` 1级审批）源规则无 condition 文本，但同样被静态化为 ceshi02。')
L.append('')
L.append('## 4. 图布局（坐标）证据')
L.append('')
L.append(f'- **源端坐标未采集/不可比**：5 份原始 workflow 导出共 29 个节点，`position` 均为 `{{"x":null,"y":null}}`（29/29 null）；Source IR 与快照均无图坐标。故“源图布局是否被保留”只能判 `unknown`，不能宣称已验证等价，也不能凭证据声称源端存在分支布局。')
L.append('- **目标端布局**：全部 5 条草稿为规范化纵向线性链——全部活动 `x=327`，`y=36,136,236,...`（步长 100），`width≈158/ height=40`；全部规则 `points=["406, y1","406, y2"]`、`textPosition.x=406`、`fixedPoint=true`。无分支/旁路几何。')
L.append('- 结论：在已采集证据范围内没有“分支图布局丢失”的证据；目标端采用线性画布布局，源端视觉布局未知（`unknown`）。若验收要求保留源端画布坐标，需先补采源端坐标（当前 raw 导出为 null）。')
L.append('')
L.append('## 5. 逐流程节点/边/属性对比')
for a in D['workflows']:
    L.append('')
    L.append(f"### 5.{D['workflows'].index(a) + 1} {a['sourceName']}（源 `{a['sourceWorkflowId']}` → 目标 `{a['targetWorkflowCode']}` / schema `{a['targetSchemaCode']}`）")
    L.append('')
    L.append(f"- 目标草稿 id `{a['targetDraftId']}`，`published={a['target']['draftState'].get('published')}`，`visibleType={a['target']['draftState'].get('visibleType')}`，`templateType={a['target']['draftState'].get('templateType')}`，`workflowVersion={a['target']['draftState'].get('workflowVersion')}`，`modifiedTime={a['target']['draftState'].get('modifiedTime')}`；`remarks={a['target']['draftState'].get('remarks')}`。")
    L.append(f"- 源：basic.status=1(启用)，basic.workflowDesc=`{a['source']['basic'].get('workflowDesc')}`，category=`{a['source']['categoryName']}`，mainFormId=`{a['source']['mainFormId']}`，formBinding resolved={a['source']['formBinding'].get('mainFormResolved')}；permissions 记录 {a['source']['permissions']['recordCount']}（populated {a['source']['permissions']['populatedCount']} / empty {a['source']['permissions']['emptyCount']}）；actions 对象 {a['source']['actions']['actionObjectCount']} / 菜单项 {a['source']['actions']['menuEntryCount']}（启用 {a['source']['actions']['enabledEntryCount']}）；businessRules=0；workflow dataRules=0。")
    L.append('')
    L.append('**节点/活动表**（flow order 1-based；目标活动表 1-based 含 Activity1 脚手架）')
    L.append('')
    L.append('| flow# | 源节点（type/name） | 源操作者摘要 / 规则要点 | 目标活动（code/type/name） | 目标 participant / participantType / approveExit | 目标 propertyPermissions | 分类 |')
    L.append('|---|---|---|---|---|---|---|')
    L.append(f"| 0（脚手架） | —（无源对应） | — | Activity1 / START / 开始 | null / null / null | — | unexpected（平台必需） |")
    for n in a['nodeMapping']:
        sn = n['sourceNode']; ta = n['targetActivity']
        rules = '; '.join(rule_brief(r) for r in sn['operatorRules']) or '无'
        pps = ta['propertyPermissionsSummary']
        L.append(f"| {sn['flowOrder1Based']}（数组idx {sn['sourceArrayIndex']}） | {sn['nodeTypeName']} / {sn['nodeName']} | summary=`{sn['operatorSummary']}`；{esc(rules)} | {ta['activityCode']} / {ta['activityType']} / {ta['activityName']} | {participant_brief(ta)} / {ta['participantType']} / {ta['approveExit']} | {pps['count']} 条：visible={pps['visibleTrue']} / editable={pps['editableTrue']} / required={pps['requiredTrue']} | **{n['classification']}**：{esc(n['classificationReason'])} |")
    L.append('')
    L.append('**边/规则表**')
    L.append('')
    L.append('| 源边（edgeId） | 源 from → to | 源 orderId | 源条件数 | 目标规则 idx（pre→post） | 目标条件/公式/else | 分类 |')
    L.append('|---|---|---|---|---|---|---|')
    for e in a['edgeMapping']:
        tr = e['targetRule'] or {}
        L.append(f"| `{e['sourceEdgeId']}`（数组idx {e['sourceArrayIndex']}，流序 {e['flowEdgeIndex'] + 1 if e['flowEdgeIndex'] is not None else '?'}） | {e['sourceName']} → {e['targetName']} | {e['orderId']} | {e['conditionCount']} | {tr.get('ruleIndex')}（{tr.get('preActivityCode')}→{tr.get('postActivityCode')}） | 0 / 空 / false | **{e['classification']}** |")
    for sr in a['platformScaffoldRules']:
        L.append(f"| —（脚手架） | — | — | 0 | {sr['ruleIndex']}（{sr['preActivityCode']}→{sr['postActivityCode']}） | 0 / 空 / false | **unexpected**（平台必需，良性） |")
    L.append('')
    L.append('**操作者规则明细（源；化名）**')
    L.append('')
    L.append('| 源节点 | # | itemName/化名 | groupType/Id | includeType(CN) | signOrder(CN) | orSignType/orSignNum | conditionId / condition | 目标 participant | 规则级分类 |')
    L.append('|---|---|---|---|---|---|---|---|---|---|')
    for n in a['nodeMapping']:
        sn = n['sourceNode']; ta = n['targetActivity']
        target_brief = participant_brief(ta) + ' / ' + str(ta['participantType']) + ' / ' + str(ta['approveExit'])
        if not sn['operatorRules']:
            L.append(f"| {sn['nodeName']} | — | — | — | — | — | — | — | {target_brief} | {n['classification']} |")
        for ri, r in enumerate(sn['operatorRules'], 1):
            L.append(f"| {sn['nodeName']} | {ri} | {esc(r.get('itemName'))}{(' [' + r['itemNamePseudonym'] + ']') if r.get('itemNamePseudonym') and r.get('itemNamePseudonym') != r.get('itemName') else ''} | {r.get('groupType')}/{r.get('groupTypeId')} | {r.get('includeType')}({r.get('includeTypeCN') or '空'}) | {r.get('signOrder')}({r.get('signOrderCN') or '空'}) | {r.get('orSignType')}/{r.get('orSignNum')} | {r.get('conditionId')} / {esc(r.get('condition') or '空')} | {target_brief} | {n['classification']} |")
    L.append('')
    L.append('**流程级属性对比**')
    L.append('')
    L.append('| 属性 | 源值（摘要） | 目标值（摘要） | 分类 | 说明 |')
    L.append('|---|---|---|---|---|')
    for p in a['workflowPropertyComparisons']:
        L.append(f"| {p['property']} | {esc(short(p.get('source'), 220))} | {esc(short(p.get('target'), 220))} | **{p['classification']}** | {esc(p.get('note'))} |")
    L.append('')
    L.append('**运行时影响（该流程）**')
    L.append('')
    L.append('- 序列：源审批节点按相同顺序映射到目标 PARTICIPANT；合成发起不改变审批顺序。')
    L.append('- 审批人：目标为测试账号代理（' + '; '.join(f"{x['sourceNodeName']}→{x['targetAccount']}" for x in C['accountAssignmentsByWorkflow'][a['targetWorkflowCode']] if x['targetAccount']) + '）；具名身份与组织层级不等价。')
    mm = [x for x in C['consecutiveSameAccountSteps'] if x['workflowCode'] == a['targetWorkflowCode']]
    if mm:
        L.append('- 同账号连续审批风险：' + '; '.join(f"{x['account']} 同时承担 {' 与 '.join(s['name'] + '(' + s['activity'] + ')' for s in x['steps'])}" for x in mm) + '；需验证平台是否自动通过/要求同人重复操作。')
    L.append('- 字段可见/可编辑：目标 24 个 PARTICIPANT 活动的 propertyPermissions 全为 false（本流程 ' + str(sum(1 for x in D['globalTargetActivityScan'] if x['workflowCode'] == a['targetWorkflowCode'])) + ' 个活动，' + str(sum(x['ppCount'] for x in D['globalTargetActivityScan'] if x['workflowCode'] == a['targetWorkflowCode'])) + ' 条属性权限）；极可能导致表单空白/不可编辑，必须运行期验证（D-A4-01）。')
    L.append('- 动作：目标 permittedAction 对全部 PARTICIPANT 仅 forward/retrieve/cancel=true，reject/showReject/rejectToStart=false；但 btnConfigList 的 rejects 按钮 enabled=true（矛盾，D-A4-07）。')
    L.append('')
L.append('## 6. 跨流程关键发现（身份映射 / 模板残留 / 风险扫描）')
L.append('')
L.append('### 6.1 具名审批人 → 测试账号映射')
L.append('')
L.append('| 源化名 | 目标账号（按流程） | 是否跨流程一致 |')
L.append('|---|---|---|')
for p, v in C['pseudonymAccountVariants'].items():
    L.append(f"| {p} | " + '; '.join(f"{x['workflowCode']}:{x['activityCode']}→{x['account']}" for x in v['occurrences']) + f" | {'✅ 一致' if v['consistentAcrossWorkflows'] else '❌ 不一致'} |")
L.append('')
L.append('- **跨流程身份不一致**：`SRC_NAMED_APPROVER_04` 在 resign/regular/transfer 映射 `ceshi02`、在 handover 映射 `ceshi01`；`SRC_NAMED_APPROVER_06` 在 resign/regular/transfer 映射 `ceshi03`、在 onboard/handover 映射 `ceshi02`；`SRC_NAMED_APPROVER_05` 在 resign/regular/transfer 映射 `ceshi01`、在 onboard/handover 映射 `ceshi03`。原因是 `build_workflow` 用**流程内** `named_idx` 轮转 `[ceshi02,ceshi03,ceshi01]`，未按源化名全局固定。')
L.append('- **同一账号承担多个不同具名审批人**：ceshi02 承担 ' + ', '.join(C['accountsUsedForMultipleDistinctPseudonyms'].get('ceshi02', [])) + '；ceshi03 承担 ' + ', '.join(C['accountsUsedForMultipleDistinctPseudonyms'].get('ceshi03', [])) + '；ceshi01 承担 ' + ', '.join(C['accountsUsedForMultipleDistinctPseudonyms'].get('ceshi01', [])) + '。')
L.append('- **同一账号连续审批步骤**（直接导致分离职责/顺序审批不可验证）：')
for x in C['consecutiveSameAccountSteps']:
    L.append(f"  - `{x['workflowCode']}`：{x['account']} 连续承担 " + ' → '.join(f"{s['name']}（{s['activity']}）" for s in x['steps']))
L.append('- **逐级审批代理**：resign 部门负责人审批→ceshi02、handover 1级审批→ceshi02、regular 1级审批→ceshi02；3 个节点均为 `hierarchical_supervisor_proxy`，源动态上级链与签署条件被压成单一静态账号。')
L.append('')
L.append('### 6.2 通知 / 外部回调 / 模板残留风险扫描')
L.append('')
L.append('- **未发现危险启用项**：5 份目标草稿中所有 `enable` 布尔标志共 ' + str(NS['targetDraftScan']['boolEnableFlagsTrue']) + ' 个 true / ' + str(NS['targetDraftScan']['boolEnableFlagsFalse']) + ' 个 false；唯一 `enabled=true` 是 `btnConfigList` 的按钮（submit/agree/rejects），不是通知通道。')
L.append('- **无外部回调/URL**：全量扫描目标草稿未发现 http(s)/callback/webhook/externalUrl 字符串（' + str(len(NS['targetDraftScan']['callbackOrUrlStrings'])) + ' 条）；`startEventHandler`/`cancelEventHandler`/`activateEventHandler`/`endEventHandler`/`timeoutConfig` 均 null；`externalLinkEnable=false`、`trackEnable=false`。')
L.append('- **通知接收者仅内置角色 token**：`Originator`/`Participant`/`SubOriginator`/`SystemManager`/`WorkflowManager`（+ exceptionNotify receiver 中的 null）；`customizeReceiver` 为 `""`/null，无真实员工、无邮箱/手机号。')
L.append('- **仍持久化的模板默认通知结构**：每个流程 `allWorkflowNotifyConfig` 7 项；`todoNotify` 的 WECHAT/DINGTALK/EMAIL 渠道 `enable=false`；活动级 `todoDataItems` 各渠道（WECHAT/DINGTALK/EMAIL/FEISHU/SMS 等）`enable=false`；`beforeActivate/afterActivate/endActivity/cancelActivity/activityApproved/activityRejected` 的 receiver/messageDetails/dataDisposals/bizActions 均 null；`smsDisposal.receiver=""`。属休眠设计态配置，无外发启用；站内待办（Participant）为流程引擎固有，运行期需只用测试账号验证。')
L.append('- **模板残留（非通知）**：`buttonPermission.containerCode = "lab_wf0_model"` 出现在 5 个流程的全部 24 个 PARTICIPANT 活动及 originateActivity 副本（共 ' + str(NS['targetDraftScan']['containerCodeCounts'].get('lab_wf0_model', 0)) + ' 处）；`customBtns=[]`/`childTableBtns=[]`，预计休眠但属错误容器绑定（D-A4-08）。')
L.append('- **提交载荷模板残留**：`i18nMessage` 在提交的 participant 活动中为旧模板 `LAB审批`、结束副本为 `结束`；回读被服务端按 activityName 重算，未持久化错误标签，但转换器应显式设置（D-A4-10）。')
L.append('- **安全门禁**：REPAIR-02 `security-audit.jsonl` 6 行（5 次 WFU update + 1 次 app publish），全部 allowed=true、codes=[]；`payload_scan` 通过（无禁止副作用/隐藏所有权引用）；这只是配置写门禁，不代表运行期通知/审批已验证。')
L.append('')
L.append('### 6.3 目标模板默认行为（非源驱动）')
L.append('')
L.append('- 全部 24 个 PARTICIPANT 活动继承模板默认 `permittedAction`：`forward=true, retrieve=true, cancel=true`；其余（reject/showReject/rejectToStart/adjustParticipant/finishInstance/assist/circulate/batchOperate/fastApproval/pauseInstance/resumeInstance）均为 false；`btnConfigList` 启用按钮一律为 `submit, agree, rejects`。`reject` 在 permittedAction 为 false 但 rejects 按钮 enabled=true，行为以平台为准，必须运行期确认。')
L.append('- 全部 24 个 PARTICIPANT 活动继承模板默认超时/其他字段：`timeoutStrategy=NOTIFY_HANDLER`、`allowedTime=""`、`timeoutCondition=null`、`timeoutWarnings=[]`（即无超时阈值）；`participationModel=PARALLEL`、`noParticipant=TO_ADMIN`、`settingPrint=true`、`aiAssistApproval=null`、`lockType=NONE`。源 `overTimeSet=false`（29/29）→ 无超时阈值一致；其余为模板默认，非源映射。')
L.append('- 源 `nodeSignSet`：24/29 节点 true，仅 `转岗申请单` 5 个节点为 false；源 `logSet=true` 29/29。目标无对应节点属性，模板按钮 signPermission/commentPermission.visible=true 且 `trackEnable=false`；转岗申请单节点在目标仍显示签字/意见权限，属未映射/可能不一致（D-A4-12）。')
L.append('')
L.append('## 7. 规则数据（128 条 dataRules）摘要')
L.append('')
L.append('- 源 5 表单共 **128 条 dataRules**（按表单：离职交接清单 44、员工转正申请表 17、员工离职申请表 17、转岗申请单 19、实习/入职申请表 31）；=91 条 `field_validation` + 37 条 `field_condition`。')
L.append('- **实际有效约束仅 53 个字段上的 63 个约束实例**：required=true 26 字段；maxlen=200 37 字段；两者同时 10 字段。38 条 validation 是全 false/empty 的 no-op；37 条 condition 全部是同一字段 `validation.maxlen=200` 的完全重复（`{{maxlen:"200"}}`），不是独立可见性/条件行为规则。')
L.append('- 目标回读映射：required 26/26 等价（`requiredFormula="true"`）；maxlen 29/37 等价，**8/37 不匹配**（TextArea 目标 `maxLength=2000` vs 源 200：转岗 5 个 TextArea、离职申请 3 个 TextArea）；38 条 no-op 为 not_applicable；37 条重复 condition 中 29 等价 + 8 随同 maxlen 不匹配。合计 128 条：equivalent 74、mismatch 16、not_applicable 38。')
L.append('- 目标无业务规则对象：`bizDataRuleModels` 为空/null、`draftActionsJson=[]`、源表单 formulas=0；仅静态字段属性。原始 `fields.json` 未发现非空 express/regular/customcheck/isMust/unique/min-max 或 formula；另发现 onboard 原始 fields.json 有 5 个非当前布局的残留字段（required=false, maxlen=200，不在当前 preview/normalized/Source IR/target，不计入 128，见 D-A4-14 / RULE_COVERAGE.json）。')
L.append('')
L.append('> 完整的 128 行逐条映射、字段级目标值、原始 fields.json 对照、通用映射规则与运行期测试建议见 `RULE_COVERAGE.json`；缺陷清单与测试矩阵见 `DEFECTS_AND_TESTS.md`；机器可读总表见 `WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json`、`report.json`。')
L.append('')
(A4 / 'WORKFLOW_GRAPH_COMPARISON.md').write_text('\n'.join(L) + '\n', encoding='utf-8')

# =============================== DEFECTS_AND_TESTS.md
M = []
M.append('# 缺陷与运行期测试建议（R3-A4：工作流 5 条 + 128 条规则）')
M.append('')
M.append(f'- 生成时间：{REP["generatedAt"]}；任务 R3-A4；证据边界：冻结只读证据 + 发布后草稿回读，无平台/CDP/网络调用、无运行期审批/通知/记录执行。')
M.append('- 所有目标值来自 `RUN-20261220-HR-R3-BASELINE/readback_snapshot.json`（REPAIR-02 发布后）；目标端尚未执行保存后业务运行时验证；源端从未运行。')
M.append('')
M.append('## 1. 缺陷总览')
M.append('')
M.append('| ID | 严重度 | 标题 | 运行期测试必需 |')
M.append('|---|---|---|---|')
for d in D['defects']:
    M.append(f"| {d['id']} | {d['severity']} | {esc(d['title'])} | {'是' if d.get('requires_runtime_test') else '否（静态/文档）'} |")
M.append('')
M.append(f"计数：共 {len(D['defects'])} 项 = " + '、'.join(f'{k} {v}' for k, v in Counter(d['severity'] for d in D['defects']).items()) + '。')
M.append('')
M.append('## 2. 缺陷详情')
for d in D['defects']:
    M.append('')
    M.append(f"### {d['id']} [{d['severity']}] {d['title']}")
    M.append('')
    M.append(f"- **证据**：{esc(d.get('evidence'))}")
    M.append(f"- **观察值**：`{short(d.get('observed'), 1800)}`")
    M.append(f"- **影响**：{esc(d.get('impact'))}")
    M.append(f"- **建议修复**：{esc(d.get('proposed_fix'))}")
    M.append(f"- **需运行期测试**：{'是' if d.get('requires_runtime_test') else '否'}")
M.append('')
M.append('## 3. 规则覆盖与映射测试（RULE_COVERAGE.json 同步）')
M.append('')
M.append('- 源 dataRules：**128** = 91 field_validation + 37 field_condition；按表单：离职交接清单 44、员工转正申请表 17、员工离职申请表 17、转岗申请单 19、实习/入职申请表 31。')
M.append('- 实际约束类型：required=true **26**；maxlen=200 **37**；同时 **10**；无约束 no-op validation **38**；条件重复 **37**（全为同字段 maxlen=200 重复，独立条件行为规则 **0**）；非空 isMust/isUnique/unique/customcheck/regular/minNum/maxNum **0**。')
M.append('- 目标回读：required 26/26 等价；maxlen 29/37 等价、**8/37 不匹配**；128 条分类：equivalent 74 / mismatch 16 / not_applicable 38；目标无 bizDataRuleModels/businessRules 对象。')
M.append('')
M.append('| 源表单 | 目标模型 | 合计 | validation | condition | required=true | maxlen=200 | 两者 | no-op | 条件重复 | 目标等价 | 目标不匹配 | not_applicable |')
M.append('|---|---|---|---|---|---|---|---|---|---|---|---|---|')
for x in R['summary']['targetMappingByForm']:
    v = x['validationSubtypes']
    t = x['targetMapping']
    M.append(f"| {x['sourceFormName']} | `{x['targetModelCode']}` | {x['totalDataRules']} | {x['field_validation']} | {x['field_condition']} | {v['requiredTrue']} | {v['maxlenActive']} | {v['requiredAndMaxlen']} | {v['noop']} | {x['conditionAllDuplicateOfValidationMaxlen'] and x['field_condition'] or 0} | {t['equivalent']} | {t['mismatch']} | {t['not_applicable']} |")
M.append('')
M.append('**maxlen 不匹配字段（8 个，全部 TextArea，目标 readback maxLength=2000 vs 源 maxlen=200）**')
M.append('')
M.append('| 源表单 | 目标模型/字段码 | 源字段 | 源校验 maxlen | 目标 maxLength |')
M.append('|---|---|---|---|---|')
for m in R['summary']['targetMaxlenMismatches']:
    M.append(f"| {m['fieldName']}（{m['sourceFormId']}） | `{m['targetFieldCode']}` | {m['fieldName']} | {m['sourceMaxlen']} | {m['targetMaxLength']} |")
M.append('')
M.append('根因：`build_target_ir.option_override` 读取 `raw.get("maxLen") or raw.get("maxLength")`，而原始 `fields.json` 键名为小写 `maxlen`；未命中后 Text 默认 200、TextArea 默认 2000，导致 8 个 TextArea 恰好错误地落到 2000。修复：规范读取 `maxlen`（raw fields.json）并同时设置 `maxLength`/`propertyLength`，对 TextArea 增加 200 的回归断言。')
M.append('')
M.append('**原始 fields.json 附加核查**')
M.append('')
M.append('| 源表单 | 原始布局项 | 原始 field 项 | 活跃字段命中原始 | 原始独有 field 项 | 其中在当前 preview 布局 | 非空 express/regular/customcheck/isMust/unique/minmax | 快照公式数 |')
M.append('|---|---|---|---|---|---|---|---|')
for x in R['rawFieldsJsonChecks']:
    ex = x['rawActiveFieldsWithNonEmptyValidationExtras']
    M.append(f"| {x['sourceFormName']} | {x['rawLayoutItems']} | {x['rawFieldTypeCounts'].get('field', 0)} | {x['activeFieldsFoundInRaw']}/{x['activeSourceFields']} | {x['rawOnlyFieldEntryCount']} | {x['rawOnlyFieldsInCurrentPreviewLayout']} | {short(ex, 120)} | {x['snapshotFormulaCount']} |")
M.append('')
M.append('- 原始 `fields.json` 本身不含条件/公式行为字段；`express` 全为空 dict、无 `formula`、`regular={}`、`customcheck=""`、`isMust/unique/isUnique` 全 false、`minNum/maxNum` 为空；raw `required`/`maxlen` 与快照 validation 逐字段一致（无 mismatch）。')
M.append('- **实习/入职申请表 raw 独有 5 个 field 项**（来自非当前 layoutId）：`毕业院校`、`紧急联系人`、`紧急联系人电话`、`实习岗位`（layoutId 5214146718002533975）与 `补助`（layoutId 8665295014678022806）；均 Text、required=false、maxlen=200、无公式，不在当前 preview.layoutDetail、不在 normalized form、不在 Source IR/target。判定为非当前布局残留（不计入 128），但需 a1/a2 布局负责人确认 active scope（D-A4-14）；若其本应生效，则表单字段与规则覆盖均漏 5 项。')
M.append('')
M.append('**通用映射规则（结论）**')
M.append('')
M.append('| 源类型/子类型 | 目标映射 | 当前覆盖 | 通用规则 |')
M.append('|---|---|---|---|')
for g in R['genericMapping']:
    M.append(f"| {esc(g['sourceKind'])} / {esc(g['subtype'])} | {esc(g['targetRepresentation'])} | {esc(g['coverage'])} | {esc(g['genericRule'])} |")
M.append('')
M.append('## 4. 工作流运行期测试矩阵（建议，全部未执行；仅虚构测试数据、仅 cplab_exp_01/测试账号）')
M.append('')
M.append('| 测试 ID | 范围 | 前置/步骤 | 源配置预期 | 目标需采集证据 | 关联缺陷 |')
M.append('|---|---|---|---|---|---|')
WF_TESTS = [
 ('RT-WF-01', '合成发起与序列', '对 5 条流程各以映射发起人账号创建 1 条虚构单据并提交；观察首任务分配给谁、后续任务顺序。', '首个业务审批为源 flow 的第一个审批节点；无额外业务审批；onboard 源仅 2 个具名操作者可发起。', '实际任务列表/activityCode 顺序与发起人权限；onboard 非指定账号能否发起。', 'D-A4-05'),
 ('RT-WF-02', '字段可见/可编辑（高优先）', '分别以发起人与每级审批人打开 5 条流程的草稿/待办表单，记录每个字段 visible/editable/required。', '有显式权限的 8 个节点：read=all，write=子集（如转岗发起 read13/write8；离职发起 read20/write17；转正1级 read25/write4；转岗管理 read13/write4；王总/潘总 read13/write1）；未采集节点未知。', '每角色每字段实际渲染权限；预计当前全空白/不可编辑（450 条全 false）。', 'D-A4-01'),
 ('RT-WF-03', '测试账号路由与顺序', '按各流程逐级用映射账号（见第 5 节表）执行；对 resign/handover/regular 观察 1级与 2级同为 ceshi02 时是否自动跳过或需同账号两次操作。', '每一审批节点由源指定的独立主体/动态上级处理，顺序逐级。', '每步实际 assignee、是否自动通过、是否允许同一账号连续处理；记录 ceshi01/02/03 身份一致性。', 'D-A4-02, D-A4-03, D-A4-04'),
 ('RT-WF-04', '上级逐级审批代理', 'resign 部门负责人审批、handover 1级审批、regular 1级审批：用非 ceshi02 账号尝试处理；用 ceshi02 处理；观察条件是否生效。', '源为动态上级链、依次逐个处理；resign/handover 带结束条件（下一操作者属于化名 SRC_NAMED_APPROVER_06）。', '实际 assignee 是否固定 ceshi02；条件文本是否存在于任何目标规则；无源上级关系时目标行为。', 'D-A4-03'),
 ('RT-WF-05', '审批动作：同意/驳回', '在审批节点点击同意；另一虚构实例点击驳回按钮；检查按钮是否展示、permittedAction 是否拦截、驳回后路由。', '源所有 19 个审批节点 topmenu 启用 AGREE+REJECT（批准/退回）；源发起节点启用 SUBMIT/SAVE_DATA/DELETE 等。', '实际可点击动作、reject 是否生效/路由到哪、是否仅 forward/retrieve/cancel；btnConfigList rejects 与 permittedAction.reject 的优先级。', 'D-A4-07'),
 ('RT-WF-06', '按钮权限容器', '在目标表单/流程打开按钮权限相关界面或触发自定义按钮（当前 customBtns 空）；检查对 lab_wf0_model 的引用是否报错/影响。', '源无 lab 模板依赖。', '是否出现容器不存在/权限错配；按钮是否正常。', 'D-A4-08'),
 ('RT-WF-07', '通知/外部回调安全', '用 3 个测试账号走完 1 条虚构流程（如 onboard），检查站内待办/消息与任何外部渠道投递；全程不配置真实员工。', '源 workflow 无外部回调/机器人节点（addAction=false 全部；节点类型仅 0/1/3）。目标应无外部通道投递。', '仅测试账号站内待办可接受；确认无 WECHAT/DINGTALK/EMAIL/FEISHU/SMS/GO 外发、无 HTTP 回调；记录异常。', 'D-A4-09'),
 ('RT-WF-08', '结束节点与结束条件', '完成全部审批到 END；检查是否需要额外确认、结束通知接收者、抄送/传阅是否触发（transfer END 源规则含 部门负责人 指定职级 signOrder 3 抄送）。', '源 END 有 本人（4 流程）/本人+部门负责人（转岗）；目标 END 无 participant。', '流程是否直接完成、是否漏确认/抄送；记录结束任务/通知接收者。', 'D-A4-06'),
 ('RT-WF-09', '布局/显示', '以 PC/移动端打开流程设计器与实例表单；记录画布节点坐标、流程走向、表单实际布局。', '源坐标未采集（raw position 全 null）；源表单有子表/面板等布局（a2 负责）。', '目标画布是否全为垂直线性 x=327；若验收要求复刻源画布/分支布局，记录为未知/未保留。', '布局 unknown（第 4 节）'),
 ('RT-WF-10', '通知/超时默认值与签字权限', '检查目标流程超时、签字/意见按钮、跟踪日志开关；在 转岗申请单 审批节点观察是否显示签字/意见（源 nodeSignSet=false）。', '源 overTimeSet=false 全部；logSet=true 全部；nodeSignSet=true 24 节点，false 仅转岗 5 节点。', '未配置超时是否不触发；签字/意见是否强制/可见；跟踪日志是否记录。', 'D-A4-12'),
]
for t in WF_TESTS:
    M.append('| ' + ' | '.join(esc(x) for x in t) + ' |')
M.append('')
M.append('## 5. 具名审批人映射与运行期账号清单（化名 → 测试账号）')
M.append('')
M.append('| 流程 | 源审批节点 | 源化名/角色 | 目标活动 | 目标账号 | 路由类型 |')
M.append('|---|---|---|---|---|---|')
for code, assigns in C['accountAssignmentsByWorkflow'].items():
    for x in assigns:
        M.append(f"| `{code}` | {x['sourceNodeName']} | " + (', '.join(x['pseudonyms']) if x['pseudonyms'] else '上级逐级审批') + f" | {x['targetActivityCode']} | {x['targetAccount']} | {x['kind']} |")
M.append('')
M.append('## 6. 规则运行期测试（RT-RULE；全部未执行）')
M.append('')
M.append('| 测试 ID | 范围 | 步骤 | 源预期 | 目标采集证据 |')
M.append('|---|---|---|---|---|')
for t in R['runtimeTestProposals']:
    M.append(f"| {t['id']} | {esc(t['scope'])} | {esc(t['procedure'])} | {esc(t['expectedFromSource'])} | {esc(t['targetEvidenceToCapture'])} |")
M.append('')
M.append('## 7. 证据与边界')
M.append('')
for k, v in D['evidence'].items():
    if k in ('sourceRawWorkflowsExternalReadOnly', 'sourceIrWorkflows'):
        M.append(f"- `{k}`：{len(v)} 个文件，哈希见 JSON `evidence`；")
    elif k == 'targetBaselineReadback':
        M.append(f"- 目标基线回读：`{v['path']}`（sha256 `{v['sha256']}`，capturedAt `{v['capturedAt']}`，appCode `{v['appCode']}`，appId `{v['appId']}`）。")
    elif k == 'repair02Run':
        M.append(f"- REPAIR-02：`{v['path']}`，result={json.dumps(v['result'], ensure_ascii=False)}，ledger 行数 {v['ledgerRows']}；发布后 5 个 get_draft 与基线草稿一致（publishOpReadbackDraftMatch 见 JSON）。")
    elif k == 'targetApplicationIr':
        M.append(f"- Target IR：`{v['path']}`（sha256 `{v['sha256']}`）。")
    elif k == 'sourceSnapshot':
        M.append(f"- 源快照：`{v['path']}`（sha256 `{v['sha256']}`，源指纹 `{v['sourceFingerprintSha256']}`）。")
    elif k == 'repairPlan':
        M.append(f"- REPAIR_PLAN：`{v['path']}`（planSha256 `{v['planSha256']}`）。")
    else:
        M.append(f"- `{k}`：{short(v, 240)}")
M.append('')
M.append('- 未执行任何运行期测试；本文件测试均为建议。不得把回读静态证据表述为 runtime_verified / import_verified / save_verified 之外的等级。')
M.append('')
(A4 / 'DEFECTS_AND_TESTS.md').write_text('\n'.join(M) + '\n', encoding='utf-8')
print('MD written', (A4 / 'WORKFLOW_GRAPH_COMPARISON.md').stat().st_size, (A4 / 'DEFECTS_AND_TESTS.md').stat().st_size)
