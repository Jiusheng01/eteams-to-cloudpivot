#!/usr/bin/env python3
"""Update crossproject ledgers with round3 facts; preserve prior records."""
from __future__ import annotations
import copy, datetime, hashlib, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / 'closure'; R3 = OUT / 'round3'

def load(p): return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def dump(p, o):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(o, ensure_ascii=False, indent=2), encoding='utf-8')

def main():
    now = datetime.datetime.now().astimezone().isoformat()
    final_status = load(R3 / 'ROUND3_FINAL_STATUS.json')
    layout_ver = load(R3 / 'FORM_LAYOUT_TARGET_VERIFICATION.json')['summary']
    wf_ver = load(R3 / 'WORKFLOW_CONTAINER_REPAIR_VERIFICATION.json')['summary']
    test = load(ROOT / 'reports/TEST_REPORT.json')
    layout_after = load(R3 / 'FORM_LAYOUT_DIFF_AFTER.json')
    app_diff = load(R3 / 'SOURCE_TARGET_APPLICATION_DIFF.json')

    # Root TASKS/PROGRESS/etc are legacy v3 alpha ledgers; update conservatively with round3 facts.
    for rel, kind in [('TASKS.json', 'tasks'), ('PROGRESS.json', 'progress')]:
        p = ROOT / rel
        d = load(p)
        if kind == 'progress':
            d['updatedAt'] = now
            d['round3'] = {'runId': 'ROUND3-LAYOUT-FULL-CLOSURE', 'status': final_status['overallStatus'], 'version': '3.0.0-alpha',
                           'activeTaskIds': ['R3-A1', 'R3-A2', 'R3-A3', 'R3-A4', 'R3-A5', 'R3-A6'],
                           'activeAgentId': 'lead', 'cumulativeNewSubagents': 6, 'maxCumulativeNewSubagents': 24, 'maxDepthUsed': 1,
                           'checkpointPath': 'closure/round3/ROUND3_FINAL_STATUS.json', 'evidencePath': 'closure/round3/FINAL_COMPARISON_REPORT.md'}
            d.setdefault('blockers', []).extend(['ROUND3: full configuration acceptance not passed: workflow node propertyPermissions all-false (450 entries), approver/hierarchy semantics, Money unsupported, rules not compiled, permissions unknown, runtime not verified, L5 blocked, Skill not packaged.'])
        else:
            d['updatedAt'] = now
            d['round3'] = {'runId': 'ROUND3-LAYOUT-FULL-CLOSURE', 'goal': 'layout & full property repair', 'status': final_status['overallStatus'],
                           'tasks': [{'id': 'R3-A1', 'status': 'completed'}, {'id': 'R3-A2', 'status': 'completed'}, {'id': 'R3-A3', 'status': 'completed', 'note': 'source views not_collected'}, {'id': 'R3-A4', 'status': 'completed', 'note': 'source audit complete; high-risk workflow defects open'}, {'id': 'R3-A5', 'status': 'completed', 'note': 'permission baseline unknown; runtime matrix not executed'}, {'id': 'R3-A6', 'status': 'completed', 'note': 'L5 blocked; Skill not packaged'}],
                           'openWork': ['workflow node field permissions', 'approver mapping', 'schema propertyLength 8', 'Money semantics', 'permission baseline + minimal permission', 'runtime E2E', 'L5 native import', 'generality second app', 'Skill packaging/install']}
        dump(p, d)

    vm = load(ROOT / 'VALIDATION_MATRIX.json')
    vm['generatedAt'] = now
    vm['levels']['L3_draft_saved_verified'] = 'save + readback checked (historical lab cplab_exp_01 and round3 hr_flow_mig_01 form drafts)'
    vm['levels']['L5_import_verified'] = 'not tested / blocked (still not verified)'
    vm['levels']['L6_publish_verified'] = 'historical lab apps + round3 hr_flow_mig_01 5 models/5 forms/5 workflows published=true (API readback)'
    vm['levels']['L7_runtime_verified'] = 'historical lab partial only; round3 hr_flow_mig_01 runtime NOT verified (admin list loaded 0; add form not opened)'
    vm['levels']['L8_business_equivalence_verified'] = 'historical lab defined fixtures only; round3 hr_flow_mig_01 NOT verified'
    entries = [e for e in vm.get('entries', []) if not str(e.get('subject', '')).startswith('ROUND3:')]
    entries += [
        {'subject': 'ROUND3: five form layouts/non-data controls/binding', 'level': 'L6_publish_verified', 'status': 'passed_for_layout_scope', 'evidence': ['closure/round3/FORM_LAYOUT_TARGET_VERIFICATION.json', 'closure/round3/FORM_LAYOUT_VERIFICATION.md', 'closure/round3/evidence/screenshots/'], 'note': '296/296 live readback checks; 220/220 layout nodes; 18/18 Paragraph; 61 rows/30 multi-column; PC only'},
        {'subject': 'ROUND3: field widget normalizations (maxLength/tips/mobile regexp/subtable rows/showTotal/importable/widths)', 'level': 'L3_draft_saved_verified', 'status': 'passed_for_widget_options_scope', 'evidence': ['closure/round3/FORM_LAYOUT_TARGET_VERIFICATION.json', 'tests/unit/test_field_normalizations.py'], 'note': 'widget options verified live; schema propertyLength 8 TextArea remains 2000'},
        {'subject': 'ROUND3: workflow containerCode scaffold leak', 'level': 'L6_publish_verified', 'status': 'passed', 'evidence': ['closure/round3/WORKFLOW_CONTAINER_REPAIR_VERIFICATION.json'], 'note': '29 refs; 177/177; 5 workflows published; graph/participants/rules/propertyPer perms semantically unchanged'},
        {'subject': 'ROUND3: workflow node field permissions / approver semantics', 'level': 'L2_api_read_verified', 'status': 'failed_open_high_risk', 'evidence': ['closure/round3/agents/a4/WORKFLOW_NODE_EDGE_PROPERTY_DIFF.json'], 'note': '450 propertyPermissions all-false; approver/hierarchy/sign/start/end issues; runtime not executed'},
        {'subject': 'ROUND3: list/view/report configuration', 'level': 'L0_unknown', 'status': 'not_verified', 'evidence': ['closure/round3/agents/a3/LIST_VIEW_INVENTORY.json'], 'note': 'source config not_collected; target custom config unknown; runtime not tested'},
        {'subject': 'ROUND3: permissions for hr_flow_mig_01 test accounts', 'level': 'L0_unknown', 'status': 'not_verified', 'evidence': ['closure/round3/agents/a5/PERMISSION_BASELINE_GAP.json'], 'note': '0 permission reads/writes in frozen evidence; 221-case matrix 0 executed'},
        {'subject': 'ROUND3: L7 runtime and L8 business equivalence for hr_flow_mig_01', 'level': 'L0_unknown', 'status': 'not_verified', 'evidence': ['closure/round3/evidence/screenshots/target_mhr_handover_after_runtime.png', 'closure/round3/ROUND3_FINAL_STATUS.json'], 'note': 'admin list loaded 0 records; add did not open; no business record/approval/mobile'},
        {'subject': 'ROUND3: L5 native ZIP import/roundtrip', 'level': 'L0_unknown', 'status': 'blocked', 'evidence': ['closure/round3/agents/a6/ZIP_ROUNDTRIP_ASSESSMENT.json'], 'note': 'no native compiler/import executor/clean destination; none verified'},
        {'subject': 'ROUND3: full acceptance and Skill packaging', 'level': 'L0_unknown', 'status': 'not_passed', 'evidence': ['closure/round3/ROUND3_FINAL_STATUS.json', 'closure/round3/FINAL_COMPARISON_REPORT.md'], 'note': 'version remains 3.0.0-alpha; no beta/GA; no install test'},
    ]
    vm['entries'] = entries
    dump(ROOT / 'VALIDATION_MATRIX.json', vm)

    ev = load(ROOT / 'EVIDENCE_INDEX.json')
    ev['generatedAt'] = now
    ev['round3'] = {'runId': 'ROUND3-LAYOUT-FULL-CLOSURE', 'statusPath': 'closure/round3/ROUND3_FINAL_STATUS.json', 'finalReport': 'closure/round3/FINAL_COMPARISON_REPORT.md',
                    'files': [{'path': 'closure/round3/FORM_LAYOUT_TARGET_VERIFICATION.json'}, {'path': 'closure/round3/WORKFLOW_CONTAINER_REPAIR_VERIFICATION.json'}, {'path': 'closure/round3/SOURCE_TARGET_APPLICATION_DIFF.json'}, {'path': 'closure/round3/FINAL_COMPARISON_REPORT.md'}, {'path': 'reports/TEST_REPORT.json'}],
                    'note': 'Round3 appended; original entries preserved.'}
    dump(ROOT / 'EVIDENCE_INDEX.json', ev)

    # closure ledgers
    for rel in ['MIGRATION_CLOSURE_TASKS.json', 'MIGRATION_CLOSURE_EVIDENCE_INDEX.json', 'MIGRATION_CLOSURE_PROGRESS.json', 'MIGRATION_CLOSURE_BASELINE.json']:
        p = OUT / rel; d = load(p)
        if rel == 'MIGRATION_CLOSURE_TASKS.json':
            t = next(x for x in d['tasks'] if x['taskId'] == 'P3-SOURCE'); t['status'] = 'completed'; t['evidence'] = ['closure/round3/agents/a1/RAW_PROPERTY_INVENTORY.json', 'closure/round3/SOURCE_APPLICATION_SNAPSHOT_ROUND3.json']; t['note'] = 'Round3 verified raw source controls/layout and wrote snapshot with layoutIR; source views remain not_collected.'
            for x in d['tasks']:
                if x['taskId'] == 'P5-TARGET':
                    x['status'] = 'completed'; x['evidence'] = ['closure/MIGRATION_TARGET_SCOPE.json', 'closure/runs/RUN-20261220-HR-APP-CREATE/', 'closure/runs/RUN-20261220-HR-R3-AFTER-WF-REPAIR/']; x['note'] = 'Existing target app created and verified in prior round; reused without recreation.'
                elif x['taskId'] == 'P7-MIGRATE':
                    x['status'] = 'in_progress'; x['evidence'] = ['closure/runs/RUN-20261220-HR-R3-LAYOUT-REPAIR-02/RESULT.json', 'closure/runs/RUN-20261220-HR-R3-WF-CONTAINER-REPAIR-02/RESULT.json']; x['note'] = 'Prior API migration 112 ops + repair; round3 fixed layouts/normalizations/container leak. Not full acceptance.'
                elif x['taskId'] == 'P8-DIFF-REPAIR':
                    x['status'] = 'in_progress'; x['evidence'] = ['closure/round3/SOURCE_TARGET_APPLICATION_DIFF.json', 'closure/round3/agents/']; x['note'] = 'Full per-domain audit complete; layout P0 + some props repaired; high-risk open items remain.'
                elif x['taskId'] in ('P4-PIPELINE', 'P6-IMPORT', 'P9-E2E', 'P10-GENERALITY', 'P11-SKILL', 'P12-DELIVERY'):
                    x['status'] = 'blocked' if x['taskId'] in ('P4-PIPELINE', 'P6-IMPORT', 'P9-E2E', 'P10-GENERALITY', 'P11-SKILL', 'P12-DELIVERY') else x['status']
                    if x['taskId'] in ('P4-PIPELINE', 'P10-GENERALITY', 'P11-SKILL', 'P12-DELIVERY'): x['status'] = 'in_progress' if x['taskId'] in ('P4-PIPELINE', 'P10-GENERALITY', 'P11-SKILL') else 'pending'
                    x['evidence'] = ['closure/round3/ROUND3_FINAL_STATUS.json']
            d['updatedAt'] = now; d['round3Status'] = 'layout_p0_fixed__full_acceptance_not_passed'
        elif rel == 'MIGRATION_CLOSURE_PROGRESS.json':
            d['updatedAt'] = now; d['roundId'] = 'ROUND3-LAYOUT-FULL-CLOSURE'; d['phase'] = 'round3_layout_repair_verified__full_closure_not_passed'; d['status'] = 'in_progress'
            d['completedTaskIds'] = ['P1-BASELINE', 'P2-INVENTORY', 'P3-SOURCE', 'P5-TARGET', 'R3-A1', 'R3-A2', 'R3-A3', 'R3-A4', 'R3-A5', 'R3-A6']
            d['activeTaskIds'] = ['P4-PIPELINE', 'P7-MIGRATE', 'P8-DIFF-REPAIR', 'P10-GENERALITY', 'P11-SKILL']
            d['pendingTaskIds'] = ['P12-DELIVERY']; d['blockedTaskIds'] = ['P6-IMPORT', 'P9-E2E']
            d['nextStep'] = 'Resolve high-risk workflow node permissions/approver semantics, runtime/permission baseline and remaining property gaps; L5 blocked until new clean destination + native compiler/executor; then Skill.'
            d['blockers'] = app_diff['still_open']; d['round3StatusPath'] = 'closure/round3/ROUND3_FINAL_STATUS.json'
            d['round3Summary'] = {'layoutChecks': [layout_ver['checksPassed'], layout_ver['checksTotal']], 'workflowChecks': [wf_ver['checksPassed'], wf_ver['checksTotal']], 'tests': test.get('totals')}
        elif rel == 'MIGRATION_CLOSURE_EVIDENCE_INDEX.json':
            d['generatedAt'] = now; d['roundId'] = 'ROUND3-LAYOUT-FULL-CLOSURE'
            items = [('closure/round3/ROUND3_FINAL_STATUS.json', 'round3-final-status'), ('closure/round3/FINAL_COMPARISON_REPORT.md', 'round3-final-comparison'), ('closure/round3/FORM_LAYOUT_VERIFICATION.md', 'layout-verification'), ('closure/round3/FORM_LAYOUT_TARGET_VERIFICATION.json', 'layout-live-checks'), ('closure/round3/FORM_LAYOUT_DIFF_BEFORE.json', 'layout-before'), ('closure/round3/FORM_LAYOUT_DIFF_AFTER.json', 'layout-after'), ('closure/round3/WORKFLOW_CONTAINER_REPAIR_VERIFICATION.json', 'workflow-container-checks'), ('closure/round3/SOURCE_TARGET_APPLICATION_DIFF.json', 'full-domain-diff'), ('closure/round3/SOURCE_TARGET_FIELD_DIFF.csv', 'field-csv'), ('closure/round3/SOURCE_TARGET_RULE_DIFF.json', 'rule-diff'), ('closure/round3/SOURCE_TARGET_WORKFLOW_DIFF.json', 'workflow-diff'), ('closure/round3/REPAIR_EXECUTION_REPORT.json', 'repair-execution'), ('closure/round3/agents/a1/report.json', 'a1-controls'), ('closure/round3/agents/a2/report.json', 'a2-layout'), ('closure/round3/agents/a3/report.json', 'a3-views'), ('closure/round3/agents/a4/report.json', 'a4-workflow'), ('closure/round3/agents/a5/report.json', 'a5-permissions'), ('closure/round3/agents/a6/report.json', 'a6-zip-cli'), ('reports/TEST_REPORT.json', 'tests-261'), ('closure/round3/CLI_SMOKE_ROUND3.json', 'cli-smoke')]
            existing = {x.get('path') for x in d.get('entries', [])}
            for path, kind in items:
                p2 = ROOT / path
                if path not in existing and p2.exists():
                    d.setdefault('entries', []).append({'evidenceId': 'R3-' + kind, 'kind': kind, 'path': path, 'sha256': hashlib.sha256(p2.read_bytes()).hexdigest(), 'exists': True})
        elif rel == 'MIGRATION_CLOSURE_BASELINE.json':
            d['round3UpdatedAt'] = now; d['round3FinalStatus'] = 'closure/round3/ROUND3_FINAL_STATUS.json'; d['round3Tests'] = test.get('totals', {})
        dump(p, d)

    # Update reports/FULL_COVERAGE_GATE and CONTINUATION status honestly
    fcg = load(ROOT / 'reports/FULL_COVERAGE_GATE.json')
    fcg['generatedAt'] = now; fcg['round3'] = {'overall': 'not_passed', 'version': '3.0.0-alpha', 'layoutP0': 'passed_readback_for_layout_scope', 'testTotals': test.get('totals'),
         'layoutChecks': [layout_ver['checksPassed'], layout_ver['checksTotal']], 'workflowContainerChecks': [wf_ver['checksPassed'], wf_ver['checksTotal']],
         'openGates': final_status['gates'], 'reason': 'ROUND3: 布局与非数据控件 P0 已修复并经真实回读/设计器验证；但全量配置验收未通过：流程节点字段权限 450 条全 false、审批人/上级/退回语义缺口、规则引擎未承载、Money/列/表单设置残差、源列表配置未采集、目标权限基线 unknown、221 用例未执行、L5 原生导入 blocked、Skill 未封装。不得宣称完整闭环或 beta/GA。'}
    dump(ROOT / 'reports/FULL_COVERAGE_GATE.json', fcg)
    cont = load(ROOT / 'reports/CONTINUATION_FINAL_STATUS.json')
    cont['updatedAt'] = now; cont['version'] = '3.0.0-alpha'; cont['round3StatusPath'] = 'closure/round3/ROUND3_FINAL_STATUS.json'; cont['round3OverallStatus'] = final_status['overallStatus']
    dump(ROOT / 'reports/CONTINUATION_FINAL_STATUS.json', cont)
    print('ledgers updated')


if __name__ == '__main__':
    main()
