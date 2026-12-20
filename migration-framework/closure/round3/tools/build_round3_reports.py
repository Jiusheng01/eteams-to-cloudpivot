#!/usr/bin/env python3
"""Assemble round3 summary diffs and field CSV from frozen final readback and agent outputs."""
from __future__ import annotations
import csv, datetime, hashlib, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / 'closure'; R3 = OUT / 'round3'
AG = R3 / 'agents'


def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def dump(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    now = datetime.datetime.now().astimezone().isoformat()
    tir = load(R3 / 'TARGET_APPLICATION_IR_ROUND3_FINAL.json')
    snap = load(R3 / 'SOURCE_APPLICATION_SNAPSHOT_ROUND3.json')
    final_snap = load(OUT / 'runs' / 'RUN-20261220-HR-R3-AFTER-WF-REPAIR' / 'readback_snapshot.json')
    before = load(OUT / 'runs' / 'RUN-20261220-HR-R3-BASELINE' / 'readback_snapshot.json')
    a1 = load(AG / 'a1' / 'report.json'); a3 = load(AG / 'a3' / 'report.json'); a4 = load(AG / 'a4' / 'report.json'); a5 = load(AG / 'a5' / 'report.json'); a6 = load(AG / 'a6' / 'report.json')
    layout_ver = load(R3 / 'FORM_LAYOUT_TARGET_VERIFICATION.json')
    wf_ver = load(R3 / 'WORKFLOW_CONTAINER_REPAIR_VERIFICATION.json')
    forms_by_id = {f['sourceFormId']: f for f in snap['forms']}
    fmap = {k: v['targetResourceCode'] for k, v in tir['mapping'].items()}
    rows = []
    for m in tir['models']:
        mc = m['modelCode']; sf = forms_by_id[m['sourceFormId']]
        attrs = json.loads(final_snap['forms'][mc]['get']['draftAttributesJson'])
        def widget(code):
            if code in attrs: return attrs[code]
            for w in attrs.values():
                if w.get('type') == 201:
                    for c in w.get('columns') or []:
                        if c.get('key') == code: return c
            return None
        for f in sf['fields']:
            sid = str(f['fieldId']); code = fmap.get(sid); w = widget(code) if code else None
            raw = f.get('rawConfig') or {}
            opts = (w or {}).get('options') or {}
            req_src = bool(f.get('required')); req_t = opts.get('requiredFormula') is True or str(opts.get('requiredFormula')).lower() == 'true'
            ro_src = bool(f.get('readOnly')); ro_t = opts.get('readonlyFormula') is True or str(opts.get('readonlyFormula')).lower() == 'true'
            ml_src = raw.get('maxlen') if f.get('controlType') in ('Text', 'TextArea') else ''
            ml_t = opts.get('maxLength', '') if f.get('controlType') in ('Text', 'TextArea') else ''
            try: ml_ok = (str(ml_src) == str(ml_t)) if ml_src not in (None, '') else True
            except Exception: ml_ok = False
            src_opts = [str(o.get('value') if o.get('value') is not None else o.get('name')) for o in (f.get('options') or [])]
            tgt_opts = [str(o.get('value')) for o in ((opts.get('optionsSet') or {}).get('custom') or [])]
            opt_ok = (src_opts == tgt_opts) if src_opts else True
            desc_src = (f.get('describe') or '').strip(); tips_t = (opts.get('tips') or '').strip(); tips_ok = (not desc_src) or desc_src == tips_t
            money_sem = 'unsupported: Money(人民币/isMinus/pointSize) -> Number(format integer)' if f.get('controlType') == 'Money' else ''
            rel_sem = 'missing: source relateField→target dataLinkage not mapped' if raw.get('relateField') else ''
            # classification (current final state)
            if not w: cls = 'missing'
            elif money_sem: cls = 'unsupported'
            elif rel_sem: cls = 'missing'
            elif (req_src != req_t or ro_src != ro_t or not ml_ok or not opt_ok or not tips_ok): cls = 'mismatch'
            elif f.get('controlType') in ('Money',): cls = 'unsupported'
            elif f.get('controlType') in ('Mobile',): cls = 'equivalent'
            elif f.get('controlType') in ('Employee', 'Department', 'ImageComponent', 'SignatureComponent', 'Money'): cls = 'transformed'
            else: cls = 'equivalent' if True else 'exact_match'
            rows.append({'formId': m['sourceFormId'], 'formName': sf['name'], 'sourceFieldId': sid, 'sourceName': f['name'],
                         'controlType': f['controlType'], 'targetSchema': (m['modelCode'] if code and code in attrs else (next((s['code'] for s in m['subtables'] if any(c['code'] == code for c in s['columns'])), m['modelCode']))),
                         'targetCode': code, 'source_required': req_src, 'target_required': req_t,
                         'source_readOnly': ro_src, 'target_readOnly': ro_t,
                         'source_maxLength': ml_src, 'target_maxLength': ml_t, 'tips_source': desc_src, 'tips_target': tips_t,
                         'options_match': opt_ok, 'money_semantics': money_sem, 'relateField_issue': rel_sem,
                         'classification_final': cls, 'note': 'targetUsesCodeBinding'})
    csv_path = R3 / 'SOURCE_TARGET_FIELD_DIFF.csv'
    with csv_path.open('w', encoding='utf-8-sig', newline='') as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0])); wr.writeheader(); wr.writerows(rows)
    from collections import Counter
    field_counts = Counter(r['classification_final'] for r in rows)

    # Summary application diff
    app_diff = {
        'schemaVersion': '1.0.0', 'generatedAt': now, 'kind': 'source-target-application-diff',
        'sourceApplicationId': snap['sourceApplication']['sourceApplicationId'], 'sourceName': snap['sourceApplication']['name'],
        'targetApplication': {'appId': '35c475854fac4559a39f899fe05347a2', 'appCode': 'hr_flow_mig_01', 'namespace': 'hrv1', 'appName': '入职转正转岗迁移验证'},
        'finalReadbackRun': 'RUN-20261220-HR-R3-AFTER-WF-REPAIR',
        'overall': 'not_passed_full_acceptance',
        'fixedInRound3': [
            'P0 layout: 18 Paragraph non-data controls + full 108-container row structure compiled into 30 multi-column rows and 61 target rows; 18 native 200/202 controls live-readback verified',
            'P0 data binding: 91/91 source field IDs mapped/rendered (83 top-level + 8 subtable columns), unique stable codes retained; duplicate titles not used for binding',
            'TextArea maxLength: 8 fields raw maxlen=200 -> target widget options.maxLength fixed from 2000 to 200 (schema propertyLength 2000 still residual)',
            '3 source describe help texts -> target tips; 1 invented Mobile regexp removed; subtable defaultRows/showTotal/importable/thArray widths mapped for 3 subtables',
            'Workflow containerCode scaffold leak: 29 references in 5 workflows rebound to each real target model; approval graph/participants/rules/forms unchanged (177/177 checks)'
        ],
        'still_open': [
            'Schema propertyLength for 8 TextArea fields remains 2000 (requires bizproperty update + publish; no reviewed descriptor/plan executed)',
            '128 dataRule entries are 91 validation +37 duplicate maxlen conditions; target bizDataRuleModels remains empty; only field attributes required/maxLength/tips carry proven semantics; 38 no-op validation records and 37 duplicates = not behavioural rules',
            'Workflow node propertyPermissions are all-false (450 entries) across 24 participant activities; source explicit permissions for 8 nodes not migrated; likely blocks editing/runtime',
            'Workflow approver mapping: 6 named pseudonyms collapsed to 3 test accounts; 3 hierarchical supervisor nodes collapsed to static ceshi02; 2 sign conditions lost; start eligibility on onboard not preserved; END operator rules lost; template permittedAction/button contradictions remain',
            'Money currency/isMinus/pointSize semantics unsupported (7 fields -> integer Number)',
            'handover 部门 relateField→姓名 dataLinkage not mapped; handover styleConfig not migrated; transfer form description 每人仅有一次机会 not migrated; subtable names generated by converter; maxRows/showSreial/requiredRows no target carrier observed',
            'Source list/view/report configuration not captured in frozen evidence (placeholder views); target custom list/view config unknown; runtime list/subtable behaviour not verified',
            'Permission baseline for hr_flow_mig_01 unknown (no permission reads/writes); 221 runtime cases not executed',
            'L5 native ZIP import/roundtrip not executed and blocked (no native Target IR->ZIP compiler/import executor; no clean authorized destination); L7 runtime not verified'
        ],
        'domainDiffs': {
            'controlsAndFormSettings': 'closure/round3/agents/a1/CONTROL_INSTANCE_PROPERTY_DIFF.json; FORM_SETTINGS_DIFF.json',
            'layout': 'closure/round3/FORM_LAYOUT_DIFF_BEFORE.json; FORM_LAYOUT_DIFF_AFTER.json; FORM_LAYOUT_TARGET_VERIFICATION.json',
            'listsViewsRelations': 'closure/round3/agents/a3/LIST_VIEW_PROPERTY_DIFF.json; RELATION_AND_SUBTABLE_DIFF.json',
            'workflowsRules': 'closure/round3/agents/a4/WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json; RULE_COVERAGE.json',
            'permissionsRuntime': 'closure/round3/agents/a5/PERMISSION_BASELINE_GAP.json; APPLICATION_RUNTIME_TEST_MATRIX.json',
            'zipCliSkill': 'closure/round3/agents/a6/ZIP_ROUNDTRIP_ASSESSMENT.json; CLI_AND_GENERALITY_AUDIT.md; INDEPENDENT_SKILL_CHECKLIST.json'
        },
        'fieldCsv': 'closure/round3/SOURCE_TARGET_FIELD_DIFF.csv', 'fieldClassificationCounts': dict(field_counts),
        'layoutVerification': layout_ver['summary'], 'workflowRepairVerification': wf_ver['summary'],
        'fullAcceptance': False
    }
    dump(R3 / 'SOURCE_TARGET_APPLICATION_DIFF.json', app_diff)
    dump(R3 / 'SOURCE_TARGET_FORM_DIFF.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'overall': 'partial_not_passed',
         'sourceFormSettingsCompared': a1.get('formSettings', {}).get('settingsCompared'), 'sourceFormSettingsCounts': a1.get('formSettings', {}).get('classificationCounts'),
         'findings': 'FORM_SETTINGS_DIFF.json contains 105 settings; layout/description residuals listed in A1-D10/D11; trigger: full detailed path closure/round3/agents/a1/FORM_SETTINGS_DIFF.json',
         'layoutAfterSummary': app_diff['layoutVerification']['totals'], 'detailPath': 'closure/round3/agents/a1/FORM_SETTINGS_DIFF.json'})
    dump(R3 / 'SOURCE_TARGET_RULE_DIFF.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'overall': 'partial_not_passed',
         'sourceRuleEntries': 128, 'breakdown': {'field_validation': 91, 'field_condition': 37, 'independent_conditional_rules': 0},
         'ruleTargetMapping': a4.get('realCounts', {}).get('ruleTargetMapping'),
         'summary': '128 source entries = 91 validation bundles + 37 duplicate maxlen=200 condition bundles; 38 no-op validation; active constraint instances: required 26, maxlen 37 (10 both). Target has requiredFormula on 26 fields and widget maxLength on all 37 after round3; target bizDataRuleModels empty. 8 schema propertyLength remain 2000.',
         'detailPaths': ['closure/round3/agents/a4/RULE_COVERAGE.json', 'closure/round3/agents/a1/CONTROL_INSTANCE_PROPERTY_DIFF.json']})
    dump(R3 / 'SOURCE_TARGET_RELATION_DIFF.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'overall': 'pass_absent_with_unmapped_field_hint',
         'sourceFormRelations': 0, 'sourceRelationControls': 0, 'targetRelationControls': 0,
         'note': 'All five source forms have relations=[] and no relation controls; target has 0 relation-type props. One source raw relateField (handover 部门→姓名) is not a full relation model and remains unmapped to dataLinkage.',
         'detailPath': 'closure/round3/agents/a3/RELATION_AND_SUBTABLE_DIFF.json'})
    dump(R3 / 'SOURCE_TARGET_VIEW_DIFF.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'overall': 'unknown_not_verified',
         'sourceViewsCollected': False, 'sourcePlaceholderViews': 5, 'sourceRealListConfigObjects': 0,
         'targetCustomListConfig': 'unknown_not_captured', 'runtimeListProbe': 'admin mhr_handover list loaded 0 records with default columns 创建时间/创建人/数据标题/单据号; not source-equivalence',
         'note': 'Source list/view/report configuration is not present in frozen evidence. Cannot claim full list/view acceptance. 19 proposed runtime tests unexecuted.',
         'detailPaths': ['closure/round3/agents/a3/LIST_VIEW_INVENTORY.json', 'closure/round3/agents/a3/LIST_VIEW_PROPERTY_DIFF.json', 'closure/round3/agents/a3/EVIDENCE_AND_GAPS.md']})
    dump(R3 / 'SOURCE_TARGET_WORKFLOW_DIFF.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'overall': 'partial_partial_with_high_open_defects',
         'realCounts': a4.get('realCounts'), 'containerRepairVerification': wf_ver['summary'],
         'resolvedRound3': ['D-A4-08 containerCode lab_wf0_model -> actual model: 29 refs; 177/177 checks; graph/participants/rules/property permissions semantically unchanged'],
         'openDefects': [d for d in a4.get('keyFindings', []) if d.get('id') not in ('D-A4-08',)],
         'detailPaths': ['closure/round3/agents/a4/WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json', 'closure/round3/agents/a4/WORKFLOW_GRAPH_COMPARISON.md', 'closure/round3/agents/a4/DEFECTS_AND_TESTS.md']})
    dump(R3 / 'SOURCE_TARGET_PERMISSION_DIFF.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'overall': 'unknown_not_verified',
         'targetPermissionBaseline': 'UNKNOWN_NOT_COLLECTED (0 permission reads/writes in frozen evidence); ceshi01/02/03 access unknown',
         'workflowNodePropertyPermissions': 'all-false (450 entries) across all 24 participant activities; source 8 populated node permission records not migrated; 21 source nodes empty/unknown',
         'permissionWritesExecuted': False, 'runtimeCasesTotal': a5.get('matrixSummary', {}).get('totalCases', 221), 'runtimeCasesExecuted': 0,
         'detailPaths': ['closure/round3/agents/a5/PERMISSION_BASELINE_GAP.json', 'closure/round3/agents/a5/APPLICATION_RUNTIME_TEST_MATRIX.json', 'closure/round3/agents/a5/SECURITY_AUDIT.md']})

    # Repair plan / execution report
    plans = []
    for fname in ['LAYOUT_REPAIR_01_HANDOVER.json', 'LAYOUT_REPAIR_02_ALL_FIVE.json', 'WORKFLOW_CONTAINER_REPAIR_01.json', 'WORKFLOW_CONTAINER_REPAIR_02_REMAINING.json']:
        p = R3 / 'plans' / fname
        if p.exists():
            d = load(p); plans.append({'file': str(p.relative_to(ROOT)).replace('\\', '/'), 'planId': d.get('planId'), 'planSha256': d.get('planSha256'), 'operationCount': d.get('operationCount'), 'status': d.get('status')})
    dump(R3 / 'REPAIR_PLAN.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'kind': 'round3-repair-plan-index', 'plans': plans,
         'note': 'All plans are hash-bound to exact target identity hr_flow_mig_01/hrv1/appId 35c475854fac4559a39f899fe05347a2. layout1/2 and workflow continuation executed; workflow repair1 is a partial run: handover server write succeeded, readback pointer generation bug stopped it before publish; effective state read back and continuation plan executed.',
         'executed': True, 'policy': 'closure/policy_round12.json'})
    exec_runs = []
    for rid in ['RUN-20261220-HR-R3-LAYOUT-REPAIR-01', 'RUN-20261220-HR-R3-LAYOUT-REPAIR-02', 'RUN-20261220-HR-R3-WF-CONTAINER-REPAIR-01', 'RUN-20261220-HR-R3-WF-CONTAINER-REPAIR-02']:
        r = OUT / 'runs' / rid / 'RESULT.json'
        if r.exists(): exec_runs.append({'runId': rid, 'result': load(r)})
    dump(R3 / 'REPAIR_EXECUTION_REPORT.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'overall': 'executed_with_partial_then_continuation',
         'runs': exec_runs, 'postRepairVerification': {'layoutChecks': layout_ver['summary']['checksTotal'], 'layoutPassed': layout_ver['summary']['checksPassed'], 'layoutFailed': layout_ver['summary']['checksFailed'], 'workflowChecks': wf_ver['summary']['checksTotal'], 'workflowPassed': wf_ver['summary']['checksPassed'], 'workflowFailed': wf_ver['summary']['checksFailed']},
         'incident': {'runId': 'RUN-20261220-HR-R3-WF-CONTAINER-REPAIR-01', 'stoppedAt': 'R3-WF-HANDOVER-CONTAINER', 'rootCause': 'Generated readback JSON Pointers used activities[1] instead of JSON Pointer activities/1; server update response errcode 0 and independent readback showed handover containerCode already rebound. No blind retry: fresh read confirmed effective state, remaining four + publish executed under continuation plan HR-R3-WORKFLOW-CONTAINER-REPAIR-02.', 'serverWritesNotLost': True},
         'safety': {'writeTargets': ['hr_flow_mig_01/hrv1'], 'formalAppsWritten': False, 'securityGate': 'PlanExecutor evaluated every POST on final hydrated body; all writes allowed by gate; logs in run dirs. Preflight/gate dry-runs passed before each plan.', 'secretsPersisted': False}})
    # master status
    dump(R3 / 'ROUND3_FINAL_STATUS.json', {'schemaVersion': '1.0.0', 'generatedAt': now, 'version': '3.0.0-alpha', 'round': 'ROUND3-LAYOUT-FULL-CLOSURE',
         'overallStatus': 'layout_and_property_repair_verified__full_acceptance_not_passed',
         'layoutP0': {'status': 'passed_for_layout_structure_non_data_controls_and_binding_under_live_readback_and_designer_dom', 'forms': 5, 'sourceNodes': 220, 'mappedNodes': 220, 'sourceParagraphs': 18, 'liveNonDataControls': 18, 'targetRows': 61, 'multiColumnRows': 30, 'checksPassed': layout_ver['summary']['checksPassed'], 'checksTotal': layout_ver['summary']['checksTotal'], 'screenshots': 'closure/round3/evidence/screenshots/*_designer.png and target_mhr_handover_after_repair_designer_scroll{1,2}.png', 'explicitUnresolved': ['mobile runtime layout unverified', 'source handover styleConfig not migrated', 'source titleLayout/size hints not literally mapped except row spans']},
         'additionalRepairsVerified': ['workflow containerCode leak 29 refs fixed + 177/177 checks', 'TextArea widget maxLength 8 fixed', 'tips 3 fixed', 'invented Mobile regexp 1 removed', 'subtable rows/showTotal/importable/widths 3 subtables fixed'],
         'fullAudit': {'a1Controls': 'complete', 'a2Layout': 'complete', 'a3Views': 'complete_with_source_not_collected_gap', 'a4Workflow': 'complete_with_open_high_defects', 'a5Permissions': 'complete_baseline_unknown_runtime_not_executed', 'a6ZipCli': 'complete_blockers_recorded'},
         'testSummary': {'frameworkTotal': 261, 'unit': 184, 'security': 60, 'regression': 17, 'allOk': True, 'cliSmokeCases': 8, 'cliSmokeAllRcZero': True, 'evidence': ['reports/TEST_REPORT.json', 'closure/round3/CLI_SMOKE_ROUND3.json']},
         'gates': {'layoutReadbackVerified': True, 'workflowContainerLeakFixed': True, 'fullConfigurationAcceptance': False, 'fullRuntimeAcceptance': False, 'permissionsVerified': False, 'L5ImportVerified': False, 'nativeRoundtripVerified': False, 'skillPackagedAndInstalled': False, 'formalAppsDeepUnchangedProven': False},
         'blockingReasons': app_diff['still_open'], 'reports': ['closure/round3/FORM_LAYOUT_VERIFICATION.md', 'closure/round3/SOURCE_TARGET_APPLICATION_DIFF.md', 'closure/round3/FINAL_COMPARISON_REPORT.md', 'closure/round3/APPLICATION_MIGRATION_ACCEPTANCE.md', 'closure/round3/REPAIR_EXECUTION_REPORT.json']})
    print('wrote summaries; field status counts:', dict(field_counts), 'rows', len(rows))


if __name__ == '__main__':
    main()
