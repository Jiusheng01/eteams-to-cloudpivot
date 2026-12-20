#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate a5-permissions deliverables from frozen evidence only.

No network, no CDP, no writes outside this directory. Reads the frozen
source/target/readback snapshots and prior permission reports.
"""
from __future__ import annotations
import json, hashlib, datetime, collections, pathlib

FW = pathlib.Path(__file__).resolve().parents[4]  # migration-framework
OUT = pathlib.Path(__file__).resolve().parent
NOW = datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def load(rel):
    return json.loads((FW / rel).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256((FW / path).read_bytes()).hexdigest()


def jdump(obj, name):
    p = OUT / name
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


SRC = load("closure/SOURCE_APPLICATION_SNAPSHOT.json")
TIR = load("closure/TARGET_APPLICATION_IR.json")
RB = load("closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json")
MANIFEST = load("closure/runs/RUN-20261220-HR-R3-BASELINE/BASELINE_MANIFEST.json")
SCOPE = load("closure/MIGRATION_TARGET_SCOPE.json")
FORMAL = load("closure/FORMAL_APPS_UNCHANGED_REPORT.json")
PLAN_FULL = load("closure/EXECUTION_PLAN_FULL.json")
PLAN_REPAIR = load("closure/REPAIR_PLAN.json")
PLAN_APP = load("closure/APP_CREATE_PLAN.json")

MODEL_ORDER = ["mhr_onboard", "mhr_regular", "mhr_transfer", "mhr_resign", "mhr_handover"]
WF_ORDER = ["mhr_wf_onboard", "mhr_wf_regular", "mhr_wf_transfer", "mhr_wf_resign", "mhr_wf_handover"]
SRC_FORM_BY_ID = {f["sourceFormId"]: f for f in SRC["forms"]}
SRC_WF_BY_ID = {w["sourceWorkflowId"]: w for w in SRC["workflows"]}
MODEL_BY_SRC_FORM = {m["sourceFormId"]: m["modelCode"] for m in TIR["models"]}
MAPPING = TIR["mapping"]
TEST_ACCOUNTS = ["ceshi01", "ceshi02", "ceshi03"]

# ---------------------------------------------------------------------------
# helper: per-model readback facts
# ---------------------------------------------------------------------------
def form_attrs(mc):
    g = RB["forms"][mc]["get"]
    return json.loads(g["draftAttributesJson"]), json.loads(g["draftViewJson"])


def form_facts(mc):
    attrs, view = form_attrs(mc)
    top_data = [k for k, v in attrs.items() if v.get("type") != 201]
    subs = {k: v for k, v in attrs.items() if v.get("type") == 201}
    subcols = {k: [(c.get("key"), c.get("options", {}).get("name")) for c in (v.get("columns") or [])] for k, v in subs.items()}
    return {
        "topLevelDataControls": len(top_data),
        "topLevelControlCodes": list(attrs.keys()),
        "viewRows": len(view),
        "viewSequence": [r[0] for r in view],
        "subtableCodes": list(subs.keys()),
        "subtableColumns": subcols,
        "subtableColumnCount": sum(len(v) for v in subcols.values()),
        "published": RB["forms"][mc]["get"].get("published"),
        "version": RB["forms"][mc]["get"].get("version"),
        "layoutOneControlPerRow": all(len(r) == 1 for r in view),
        "viewCoversEveryAttrOnce": sorted([r[0] for r in view]) == sorted(attrs.keys()),
    }


def wf_facts(wc):
    dr = RB["workflows"][wc]["draft"]
    acts = []
    for a in dr.get("activities", []):
        part = []
        raw = a.get("participant")
        if raw and raw != "{Originator}":
            try:
                part = [x.get("code") or x.get("name") for x in json.loads(raw)]
            except Exception:
                part = []
        pp = a.get("propertyPermissions") or []
        pa = a.get("permittedAction") or {}
        acts.append({
            "activityCode": a.get("activityCode"),
            "activityType": a.get("activityType"),
            "activityName": a.get("activityName"),
            "participantType": a.get("participantType"),
            "participantCodes": part,
            "originator": raw == "{Originator}",
            "approveExit": a.get("approveExit"),
            "permittedActionTrue": sorted([k for k, v in pa.items() if v is True]),
            "propertyPermissionCount": len(pp),
            "propertyPermissionVisibleCount": sum(1 for x in pp if x.get("visible") is True),
            "propertyPermissionEditableCount": sum(1 for x in pp if x.get("editable") is True),
            "buttonPermissionContainerCode": (a.get("buttonPermission") or {}).get("containerCode"),
        })
    rules = dr.get("rules") or []
    return {
        "workflowCode": wc,
        "sourceWorkflowId": next(x["sourceWorkflowId"] for x in TIR["workflows"] if x["workflowCode"] == wc),
        "workflowName": dr.get("workflowName"),
        "schemaCode": dr.get("schemaCode"),
        "workflowVersion": dr.get("workflowVersion"),
        "published": dr.get("published"),
        "visibleType": dr.get("visibleType"),
        "pcOriginate": dr.get("pcOriginate"),
        "mobileOriginate": dr.get("mobileOriginate"),
        "activityCount": len(acts),
        "ruleCount": len(rules),
        "edges": [(r.get("preActivityCode"), r.get("postActivityCode")) for r in rules],
        "activities": acts,
        "approvalChain": [a for a in acts if a["activityType"] == "PARTICIPANT" and not a["originator"]],
        "originatorNode": next((a for a in acts if a["originator"]), None),
        "allNodeFieldPermissionsFalse": all(
            a["propertyPermissionVisibleCount"] == 0 and a["propertyPermissionEditableCount"] == 0
            for a in acts if a["activityType"] == "PARTICIPANT"),
        "staleButtonContainerCodes": sorted({a["buttonPermissionContainerCode"] for a in acts if a["buttonPermissionContainerCode"]}),
    }


WF_FACTS = {wc: wf_facts(wc) for wc in WF_ORDER}
FORM_FACTS = {mc: form_facts(mc) for mc in MODEL_ORDER}
MODEL_FACTS = {mc: {
    "name": RB["models"][mc].get("name"),
    "published": RB["models"][mc].get("published"),
    "propertyCount": len(RB["properties"][mc]),
} for mc in MODEL_ORDER}

# per-account involvement derived from target workflow participants
ACCOUNT_INVOLVEMENT = {a: {"approvalNodes": [], "isOriginatorCandidateFor": []} for a in TEST_ACCOUNTS}
for wc in WF_ORDER:
    wf = WF_FACTS[wc]
    for a in wf["approvalChain"]:
        for p in a["participantCodes"]:
            if p in ACCOUNT_INVOLVEMENT and wc not in ACCOUNT_INVOLVEMENT[p]["approvalNodes"]:
                ACCOUNT_INVOLVEMENT[p]["approvalNodes"].append(wc)
    for a in TEST_ACCOUNTS:
        ACCOUNT_INVOLVEMENT[a]["isOriginatorCandidateFor"].append(wc)

# source rule inventory
RULES = []
for fi, f in enumerate(SRC["forms"]):
    for ri, r in enumerate(f.get("dataRules") or []):
        RULES.append({"form": f["name"], "sourceFormId": f["sourceFormId"], "index": ri, "rule": r})
RULE_KIND_COUNTS = collections.Counter(r["rule"].get("kind") for r in RULES)
assert len(RULES) == 128, len(RULES)
assert len([r for r in WF_FACTS if WF_FACTS[r]["published"]]) == 5

# ---------------------------------------------------------------------------
# PERMISSION_BASELINE_GAP.json
# ---------------------------------------------------------------------------
perm = {
    "schemaVersion": "1.0.0",
    "generatedAt": NOW,
    "agent": "a5-permissions",
    "taskId": "R3-A5",
    "round": "ROUND3-LAYOUT-FULL-CLOSURE",
    "evidenceMode": "frozen_evidence_only; no live CDP/network/platform call; no platform write",
    "deliverable": "PERMISSION_BASELINE_GAP.json",
    "target": {
        "appCode": "hr_flow_mig_01",
        "namespace": "hrv1",
        "appId": "35c475854fac4559a39f899fe05347a2",
        "appName": "入职转正转岗迁移验证",
        "appGroupId": "3b7f290bb2884995949f6426e0998b73",
        "resourcePrefix": "mhr_",
        "createdTime": "2026-12-20 14:07:35",
        "createdBy": "2c9280a26706a73a016706a93ccf002b",
        "models": MODEL_ORDER,
        "workflows": WF_ORDER,
        "evidence": ["migration-framework/closure/MIGRATION_TARGET_SCOPE.json", "migration-framework/closure/runs/RUN-20261220-HR-APP-CREATE/post_app_get.json"],
    },
    "executiveSummary": {
        "oneLine": "hr_flow_mig_01/hrv1 的权限配置在冻结证据中完全未采集；三个测试账号当前对该新应用是否有任何访问权是 UNKNOWN，不能假设有，也不能假设没有。",
        "actualPermissionState": "unknown_not_collected",
        "testAccountAccess": {"ceshi01": "unknown", "ceshi02": "unknown", "ceshi03": "unknown"},
        "existingThreeLabGroupsApplyToTarget": False,
        "why": "三个权限组(wq/lab_normal/lab_limited)只对 cplab_exp_01/lab0 有证据；没有任何 get_apppackage/get_group/get-function-permission-detail 调用指向 hr_flow_mig_01，且 112 项迁移计划明确把权限组创建/分配排除在外。",
        "sourceEquivalence": "not_claimed; source snapshot form permissions are [] and target IR marks form_level_permissions unsupported",
        "permissionWriteExecuted": False,
        "minimalPermissionProposalStatus": "proposed_not_applied_not_verified",
    },
    "known": [
        {
            "id": "K-01",
            "statement": "App hr_flow_mig_01 exists under hrv1 with appId 35c475854fac4559a39f899fe05347a2; 5 models mhr_onboard/mhr_regular/mhr_transfer/mhr_resign/mhr_handover and 5 workflows are present and published (readback).",
            "evidence": ["migration-framework/closure/runs/RUN-20261220-HR-APP-CREATE/post_app_get.json", "migration-framework/closure/runs/RUN-20261220-HR-APP-CREATE/post_list_all.json", "migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json"],
            "confidence": "readback_proven",
        },
        {
            "id": "K-02",
            "statement": "No permission-group create/assign/update operation is in the migration plan or its repair plans. EXECUTION_PLAN_FULL has 112 ops: 5 model.create, 86 property.create, 5 bizsheet.update, 5 property.publish, 5 workflow.create, 5 workflow.update, 1 app.publish. excludedFromThisPlan explicitly lists 'permission group creation/assignment (follow-up guarded plan after publish metadata is available)'. REPAIR_PLAN has 6 ops: 5 workflow.update + 1 app.publish.",
            "evidence": ["migration-framework/closure/EXECUTION_PLAN_FULL.json", "migration-framework/closure/EXECUTION_PLAN.json", "migration-framework/closure/REPAIR_PLAN.json"],
            "confidence": "plan_proven",
        },
        {
            "id": "K-03",
            "statement": "The round-3 read-only baseline (32 GET calls, 0 writes) does not call any permission endpoint. It reads apppackage get/trees, bizmodels get_all, bizproperty list, bizsheet list/get, workflow list/get_draft for 5 models. readback_snapshot.json has no permissionGroups/functionPermission object and keys matching 'permission' are only workflow node field permission fields (propertyPermissions, subPropertyPermissions, buttonPermission container fields), not app permission group config.",
            "evidence": ["migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/BASELINE_MANIFEST.json", "migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json"],
            "confidence": "readback_proven",
        },
        {
            "id": "K-04",
            "statement": "A search over migration-framework/closure for permission API names (get_apppackage, get_group, get-function-permission-detail, update_function, permissionGroup) matches only policy_round12.json (allowlist text), not any run output. Therefore no permission read of hr_flow_mig_01 exists in closure evidence.",
            "evidence": ["migration-framework/closure/policy_round12.json"],
            "confidence": "grep_proven",
        },
        {
            "id": "K-05",
            "statement": "Prior lab (cplab_exp_01/lab0) permission model was reverse-engineered and save/readback verified on 2026-12-19: three department-scoped groups wq -> ceshi01 (groupId eb650d925885482dabd979c15be7509d), lab_normal -> ceshi02 (dd2e25c32c86449cb59e8a91210be74f), lab_limited -> ceshi03 (5397fbd942434622ab69bfe9ed215ac3). All three were restored to FULL (0 gap) before the continuation closed; group fields observed: enabled=true, authorType=1, internalUser=true, externalUser=false, unitType='3', roles='[]', departments JSON with one account each.",
            "evidence": ["migration-framework/reports/PERMISSION_BASELINE.json", "migration-framework/reports/PERMISSION_RESEARCH.json", "migration-framework/artifacts/permission-research/get_apppackage.json", "migration-framework/reports/CONTINUATION_FINAL_STATUS.json"],
            "confidence": "lab_only_save_readback_verified",
        },
        {
            "id": "K-06",
            "statement": "In the lab, creating a new model (lab_perm_probe) immediately auto-added the node to all three existing groups with restrictive defaults: dataPermissionType=6 (NONE), visibleConfig {pcAble:false,mobileAble:false}, all view/form buttons disabled, propertityPermissionGroups empty. This is an observation for cplab_exp_01/lab0 only; it is plausible platform behaviour but NOT verified for hr_flow_mig_01. Also get-function-permission-detail for that bare new model returned errcode 601003 (业务模型不存在), so detail could not be read; defaults were read from get_group dataPermissionGroups.",
            "evidence": ["migration-framework/reports/PERMISSION_NEWMODEL_DEFAULTS.json", "migration-framework/artifacts/runs/RUN-20261219-PERM-NEWMODEL/*"],
            "confidence": "lab_only_observed",
        },
        {
            "id": "K-07",
            "statement": "In the lab, new business field lab_wf0_memo was not automatically present in get-function-permission-detail propertityPermissionGroups for any group until a manual update_function grant; after grant visible=true/writeAble=true. This suggests new fields are not auto-granted, but again only observed on cplab_exp_01.",
            "evidence": ["migration-framework/reports/PERMISSION_DEFAULTS.json"],
            "confidence": "lab_only_observed",
        },
        {
            "id": "K-08",
            "statement": "Role/overlay: lab groups carry roles='[]' and are department-membership (authorType=1, unitType='3') groups. Multi-group union was observed for data scope only: with ceshi03 temporarily in lab_normal(FULL)+lab_limited(restricted), totals equalled FULL; button/menu/field overlay combinations were not exhaustively tested. Older notes saying multi-group overlay was unverified are superseded by PERMISSION_MULTIGROUP.json (18:04).",
            "evidence": ["migration-framework/reports/PERMISSION_MULTIGROUP.json", "migration-framework/reports/PERMISSION_DIFFERENTIAL.json"],
            "confidence": "lab_only_runtime_observed_data_scope_only",
        },
        {
            "id": "K-09",
            "statement": "Target workflow draft node-level field permissions are all-false in the round-3 baseline: every PARTICIPANT activity's propertyPermissions entries have visible=false, editable=false, required=false (onboard 17 entries x3 nodes; regular 12 x5 incl. 2 subtable columns missing; transfer 12 x4; resign 12 x5; handover 33 x7 incl. 6 subtable columns missing, subPropertyPermissions null). This is a workflow-draft permission observation, separate from app-level permission groups; it is a runtime blocker for filling any form unless overridden elsewhere.",
            "evidence": ["migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json"],
            "confidence": "readback_proven",
        },
        {
            "id": "K-10",
            "statement": "Target workflow drafts still contain buttonPermission.containerCode='lab_wf0_model' on every PARTICIPANT activity (onboard/regular/transfer/resign/handover), i.e. a stale lab schema binding carried from the template; this is not a permission-group configuration and cannot be relied on for target runtime permission.",
            "evidence": ["migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json"],
            "confidence": "readback_proven",
        },
        {
            "id": "K-11",
            "statement": "Target workflow initiation config: all 5 drafts have visibleType=2, pcOriginate=true, mobileOriginate=true, published=true, workflowVersion=1. No workflow/list_permission read exists for the target. In the lab, a workflow with visibleType=2 and initiation permission list [管理部门] returned errcode 40009 流程发起权限不足 for ceshi01; only after enabling the all-people initiation switch (readback visibleType=1, published v4) did start succeed.",
            "evidence": ["migration-framework/reports/WORKFLOW_RUNTIME_VERIFICATION.json", "migration-framework/artifacts/runs/RUN-20261219-WF-RUNTIME/workflow_start_after_visibletype_response.json", "migration-framework/artifacts/runs/RUN-20261219-WF-RUNTIME/workflow_list_permission_before.json"],
            "confidence": "lab_runtime_observed_plus_target_readback",
        },
        {
            "id": "K-12",
            "statement": "No target runtime data / sessions / approvals exist for hr_flow_mig_01 in frozen evidence: readback is design-time only; all permission/behavior labels of earlier runs are cplab_exp_01 only and carry no forward claim for this app.",
            "evidence": ["migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json", "migration-framework/reports/L7_RUNTIME_EQUIVALENCE.json", "migration-framework/reports/PERMISSION_SESSION_VERIFICATION.json"],
            "confidence": "evidence_scope_proven",
        },
    ],
    "unknown": [
        {"id": "U-01", "question": "Does hr_flow_mig_01 have any permission groups? If so how many, names/codes, enabled state, departments/roles membership, authorType.", "impact": "determines whether any account can see the app", "howToResolve": "GET /api/api/system/permission/get_apppackage?appCode=hr_flow_mig_01 (read-only)"},
        {"id": "U-02", "question": "Do ceshi01/ceshi02/ceshi03 currently have menu/form/field/button/data access to hr_flow_mig_01?", "impact": "all runtime tests and approvals are blocked if no access", "howToResolve": "permission detail reads + isolated-session portal/menu probe per account"},
        {"id": "U-03", "question": "Whether the platform auto-created anything (e.g. default group or creator-only visibility) when the app was created.", "impact": "possible hidden admin-only access", "howToResolve": "get_apppackage for hr_flow_mig_01; check countEnabledGroups"},
        {"id": "U-04", "question": "Whether target workflows can be initiated by the test accounts (visibleType=2; initiation permission list unknown).", "impact": "start may fail 40009 like the lab", "howToResolve": "GET /api/api/workflow/list_permission (path known; exact query params not preserved in frozen evidence) per workflow, or admin UI read; then isolated-session attempt"},
        {"id": "U-05", "question": "Whether node-level field permissions in target workflow drafts (all false) are enforced at runtime and whether any UI/save normalisation overrides them.", "impact": "fields may render hidden/readonly for every participant", "howToResolve": "isolated-session form/load for a node workitem; read formPermission.dataPermissions; compare to draft"},
        {"id": "U-06", "question": "What source form-level permissions actually were; source snapshot forms[].permissions=[] and target IR marks form_level_permissions unsupported.", "impact": "cannot claim permission equivalence to eteams; only test-enablement minimum can be proposed", "howToResolve": "out of scope for current source export; would need source-side permission collection"},
        {"id": "U-07", "question": "Whether businessInvokePermissionList / role-based overlay apply to hr_flow_mig_01, and whether multiple groups per account would be needed.", "impact": "unknown effective permission computation", "howToResolve": "A5 previous lab: businessInvoke edit did not persist; do not claim"},
        {"id": "U-08", "question": "Whether roles are used: lab groups use departments with roles=[]; no target role binding evidence.", "impact": "group/role schema for target unknown", "howToResolve": "get_apppackage target"},
    ],
    "apiResearch": {
        "base": "/api/api/system/permission",
        "evidence": ["migration-framework/reports/PERMISSION_RESEARCH.json", "migration-framework/mappings/app-permission-mapping.json", "migration-framework/src/eteams_to_cloudpivot/permissions/executor.py", "migration-framework/artifacts/permission-research/perm_api_impl.txt", "migration-framework/artifacts/permission-research/get_apppackage.json"],
        "confidenceNote": "Paths and query parameter names below were exercised in the lab against cplab_exp_01 on 2026-12-18/19. None has been exercised against hr_flow_mig_01. They are read-only GETs and safe to call for the lead; no JSON body keys are invented here. update_function DTO keys are listed in prior research but are NOT needed for the read-only baseline.",
        "readOnlyEndpoints": [
            {
                "order": 1,
                "name": "get_apppackage",
                "method": "GET",
                "path": "/api/api/system/permission/get_apppackage",
                "query": {"appCode": "hr_flow_mig_01"},
                "methodStatus": "sample_verified_in_lab",
                "returns": "data.appPackage{code,name,appNameSpace,...}; data.permissionGroups[] each {id,code,name,appCode,enabled,departments(JSON string),roles(JSON string),externalUser,internalUser,authorType,unitType,...}; data.departments/roles/visibleType/mobileVisibleType",
                "use": "Primary determination: list every permission group of the new app and its members. If permissionGroups=[] then no group config exists. This is the first call to make.",
                "cautions": "Do not reuse cplab_exp_01 group ids (wq/lab_normal/lab_limited) or their groupIds for hr_flow_mig_01. ids are app-scoped and must be re-read.",
            },
            {
                "order": 2,
                "name": "get_group",
                "method": "GET",
                "path": "/api/api/system/permission/get_group",
                "query": {"id": "<groupId from step 1>", "appCode": "hr_flow_mig_01"},
                "methodStatus": "sample_verified_in_lab",
                "returns": "group + dataPermissionGroups[] (Folder/BizModel nodes). Model nodes carry functionPermissionId (id), schemaCode, dataPermissionType, visibleConfig, propertityPermissionGroups, attribute JSON string containing view/form/subtable custom buttons. NOTE: propertityPermissionGroups in get_group may be empty/unhydrated; use get-function-permission-detail for typed detail.",
                "use": "Enumerate per-model functionPermissionId and coarse data permission state for each group.",
            },
            {
                "order": 3,
                "name": "get_function_permission_detail",
                "method": "GET",
                "path": "/api/api/system/permission/get-function-permission-detail",
                "query": {"functionPermissionId": "<from get_group dataPermissionGroups[].id>", "permissionGroupId": "<groupId>", "schemaCode": "<mhr_onboard|mhr_regular|mhr_transfer|mhr_resign|mhr_handover>"},
                "methodStatus": "sample_verified_in_lab",
                "returns": "typed customButtonViewPerm[], customButtonFormPerm[] (childTableBtns nested), propertityPermissionGroups[], businessInvokePermissionList[], visibleConfig, dataPermissionType, conditions, permissionInheritances, attribute JSON string",
                "use": "Exact current per-model function permission: menu web/mobile flags (visibleConfig), dataPermissionType (1 ALL/2 DEPT/3 SELF/4 CUSTOM/5 ROLE_MANAGED/6 NONE), view buttons, form buttons, subtable buttons, field visible/writeAble.",
                "cautions": "For a bare new model this returned errcode 601003 in the lab even after publish; if 601003 occurs, fall back to get_group node attribute JSON.",
            },
            {
                "order": 4,
                "name": "count_enabled_groups",
                "method": "GET",
                "path": "/api/api/system/permission/countEnabledGroups",
                "query": {"appCode": "hr_flow_mig_01"},
                "methodStatus": "static_verified_from_client_js_only_not_called_in_lab",
                "returns": "count (scalar) of enabled permission groups",
                "use": "Cheap secondary check that enabled group count matches get_apppackage; optional.",
            },
            {
                "order": 5,
                "name": "get_permission_combination",
                "method": "GET",
                "path": "/api/api/system/permission/getPermissionCombination",
                "query": {"schemaCode": "<mhr_*>"},
                "methodStatus": "static_verified_from_client_js_only_not_called_in_lab",
                "returns": "permission combination view for a schemaCode",
                "use": "Optional cross-check of effective/combined schema permission. Treat output as read-only reference; semantics not fully understood.",
            },
            {
                "order": 6,
                "name": "getCustomButtons / getChildTableCustomButtons",
                "method": "GET",
                "path": "/api/api/system/getCustomButtons",
                "query": {"schemaCode": "<mhr_*>"},
                "methodStatus": "static_verified_from_client_js_only_not_called_in_lab",
                "note": "getChildTableCustomButtons uses schemaCode + formCode. Not needed for baseline; helps interpret button templates if detail readback shows gaps.",
            },
            {
                "order": 7,
                "name": "workflow/list_permission (initiation scope)",
                "method": "GET",
                "path": "/api/api/workflow/list_permission",
                "query": "NOT RECORDED in frozen evidence. The lab response workflow_list_permission_before.json exists and the client JS defines getPermissionList(params) -> GET /api/workflow/list_permission, but the request query object is not preserved. Do not assume the param name; confirm from the admin UI network log or call a read-only request and inspect.",
                "methodStatus": "path sample_verified_in_lab; request params unconfirmed; response data[] observed = [{unitType:'1',code:null,corpId:null,name:'管理部门',fullName:'管理部门',id:'b2abd68f...'}] for lab_wf0_min",
                "use": "Determine who can initiate each mhr_wf_* workflow (visibleType=2 currently). If the returned permission list includes only 管理部门 and not the test accounts, expect 40009 on start as in the lab.",
                "cautions": "Do not invent a workflowCode/schemaCode query name; try only with a confirmed request shape and treat any 4xx as unknown, not as an empty permission list.",
            },
            {
                "order": 8,
                "name": "mergePermissionsGroup (organization-authorization effective member view)",
                "method": "POST",
                "path": "/api/api/organization/authorization/mergePermissionsGroup",
                "methodStatus": "static_verified_from_client_js_only_not_called_in_lab",
                "note": "Described in prior research as a read-only merge view for a member, but it is a POST; its body schema is not verified and it is NOT in scope for the first read-only baseline. Do not call until request shape is established from JS/network evidence or unless the lead explicitly classifies it as read-only.",
            },
        ],
        "writeEndpointsForbiddenWithoutSeparateAuthorization": [
            {"method": "POST", "path": "/api/api/system/permission/update_function", "priorStatus": "save_verified in lab only", "note": "Array of FunctionPermissionDTO; DTO keys from prior research: functionCode, businessInvokePermissionList, customButtonFormPerm, customButtonViewPerm, dataPermissionType, permissionGroupId, schemaCode, propertityPermissionGroups, permissionInheritances, visibleConfig, schemaName, conditions. Do NOT write in this round; no permission write is authorized in current plan."},
            {"method": "POST", "path": "/api/api/system/permission/create_group", "priorStatus": "static_verified_not_called"},
            {"method": "POST", "path": "/api/api/system/permission/copy_group", "priorStatus": "static_verified_not_called"},
            {"method": "POST", "path": "/api/api/system/permission/delete_group?id={id}", "priorStatus": "static_verified_not_called; destructive"},
            {"method": "POST", "path": "/api/api/system/permission/updatePermissionGroupAndFunction", "priorStatus": "save_verified in lab only"},
            {"method": "POST", "path": "/api/api/system/permission/updatePermissionGroupStatus", "priorStatus": "static_verified_not_called"},
            {"method": "POST", "path": "/api/api/organization/authorization/savePermissionGroupUtils", "priorStatus": "static_js_only; not validated"},
        ],
        "sessionAccessProbePlan": {
            "method": "Isolated browser context per test account (lab precedent: CDP Browser.createBrowserContext; portal showed account name and localStorage userId matched the lab group member id). No credentials/cookies stored.",
            "forTarget": "1) admin context: call step 1-3 above; 2) each account in its own isolated context: open the app/menu (portal tree) and list hr_flow_mig_01 models; 3) attempt runtime query/list on the 5 mhr_* models and record visible total/menu state; 4) if menu absent, do NOT claim no access from UI-only; cross-check with group membership from admin read.",
            "note": "The prior lab account userIds (3e6e8552..., c019261f..., cd64a5ae...) and the lab group ids belong to cplab_exp_01; target membership (departments JSON) must be re-read. Do not reuse lab sessions as proof for hr_flow_mig_01."
        },
    },
    "roleAndOverlay": {
        "labEvidence": {
            "groupModel": "Department membership groups (authorType=1, unitType='3', internalUser=true, externalUser=false, roles='[]'). No roles were used in the three lab groups.",
            "groupIdsLabOnly": {
                "wq": "eb650d925885482dabd979c15be7509d",
                "lab_normal": "dd2e25c32c86449cb59e8a91210be74f",
                "lab_limited": "5397fbd942434622ab69bfe9ed215ac3",
            },
            "overlay": "Data-scope union observed only (temporary dual membership; FULL overrode restricted). Button/menu/field overlay not exhaustively tested.",
            "newModelDefaults": "Lab new model auto-added to all three groups with dataPermissionType=6 NONE, pc/mobile visible=false, view/form buttons all disabled, propertityPermissionGroups=[]. Lab-only observation.",
            "newFieldDefaults": "Lab new field not present in propertityPermissionGroups until manual grant. Lab-only observation.",
        },
        "target": "UNKNOWN. No target group, role, or overlay evidence exists. The three lab groups must NOT be assumed to exist on hr_flow_mig_01.",
    },
    "requiredMinimalPermissions": {
        "status": "proposal_only_not_applied_not_verified",
        "scopeBoundary": "strictly appCode=hr_flow_mig_01, namespace=hrv1, schemas mhr_onboard/mhr_regular/mhr_transfer/mhr_resign/mhr_handover only; no global/formal app/role/organization change",
        "basis": "Target workflow participant mapping + target form/subtable structure. This is the minimum to execute the runtime matrix and observe source behavior; it is NOT a source permission-equivalence claim (source form permissions = []).",
        "designAssumption": "Runtime tests use ceshi01 as originator for all five workflows (as the lab did); the other two accounts approve where the workflow names them. If a different originator is chosen, originator visibility/editability on that workflow's model must be granted to that account instead.",
        "dimensionsToGrant": ["menu web visibility per model", "menu mobile visibility (only if mobile tested; not required for PC runtime matrix)", "dataPermissionType=1(ALL) (or 2 DEPT; same department makes them indistinguishable in lab)", "view buttons: ADD (needed for 新增/发起); optionally EXPORT only if export test is executed", "form buttons: EDIT, SUBMIT (TEMPORARY only if 暂存 tested)", "subtable buttons for the 3 subtables: ADD, DELETE (BATCH_UPDATE only if tested; IMPORT/EXPORT only if tested)", "field visible/writeAble for business fields each account must see/edit; system fields excluded", "node-level propertyPermissions corrected (see blockers) — app-level field grants alone do not override node-level field permission"],
        "perAccount": {
            "ceshi01": {
                "roleInMatrix": "originator candidate for all 5 workflows; approver in regular(Activity6)/transfer(Activity5)/resign(Activity6)/handover(Activity6); NOT an approver in onboard",
                "modelsNeeded": MODEL_ORDER,
                "approvalNodes": ACCOUNT_INVOLVEMENT["ceshi01"]["approvalNodes"],
                "minimum": "menu visible for all 5 models; data ALL (or DEPT); view ADD; form EDIT+SUBMIT; subtable ADD/DELETE for mhr_regular_s1, mhr_handover_s1, mhr_handover_s2 (only when this account records/edits them); field visible/writeAble for fields it must fill as originator; node field permissions visible/editable at Activity2 and its approval nodes.",
            },
            "ceshi02": {
                "roleInMatrix": "approver in onboard(Activity3)/regular(Activity3,Activity4)/transfer(Activity3)/resign(Activity3,Activity4)/handover(Activity3,Activity4,Activity7); originator candidate if chosen",
                "modelsNeeded": MODEL_ORDER,
                "approvalNodes": ACCOUNT_INVOLVEMENT["ceshi02"]["approvalNodes"],
                "minimum": "menu visible for all 5 models; data ALL (or DEPT); view ADD; form EDIT+SUBMIT; subtable ADD/DELETE for mhr_regular_s1/mhr_handover_s1/mhr_handover_s2 if editing; field visible/writeAble for fields it reviews/completes; node field permissions visible/editable at its approval nodes.",
            },
            "ceshi03": {
                "roleInMatrix": "approver in onboard(Activity4)/regular(Activity5)/transfer(Activity4)/resign(Activity5)/handover(Activity5,Activity8); originator candidate if chosen",
                "modelsNeeded": MODEL_ORDER,
                "approvalNodes": ACCOUNT_INVOLVEMENT["ceshi03"]["approvalNodes"],
                "minimum": "menu visible for all 5 models; data ALL (or DEPT); view ADD; form EDIT+SUBMIT; subtable ADD/DELETE for mhr_regular_s1/mhr_handover_s1/mhr_handover_s2 if editing; field visible/writeAble for fields it reviews/completes; node field permissions visible/editable at its approval nodes.",
            },
        },
        "ifOnlyApprovalWithoutOriginating": {
            "ceshi01": "can approve in 4 workflows without needing onboard; if not originator and onboard not needed, onboard menu/field grants can be omitted; but matrix recommends all 5 for cross-account initiator tests.",
            "ceshi02": "all 5 models needed as approver",
            "ceshi03": "all 5 models needed as approver",
        },
        "whatIsNotRequiredByCurrentEvidence": ["role objects / role membership (lab used departments only)", "businessInvokePermissionList changes (lab edit did not persist; not verified)", "custom subtable buttons beyond ADD/DELETE unless a test exercises them", "global/organization permission changes", "formal-app permissions"],
        "howToConfirmMinimum": "After any (separately authorized) grant, read back get_apppackage -> get_group -> get-function-permission-detail for all 3 accounts x 5 models and diff against this target; then run isolated-session menu + query/list probes and record actual visible totals. Until then every item is proposed only.",
    },
    "blockersForRuntime": [
        {"id": "B-01", "severity": "critical", "statement": "No target permission configuration evidence at all: group existence/membership/function permissions unknown. All 3 accounts may currently see nothing."},
        {"id": "B-02", "severity": "critical", "statement": "All target workflow node propertyPermissions are visible=false/editable=false/required=false (and subtable columns absent: regular 2 cols, handover 6 cols; subPropertyPermissions null). If enforced at runtime, form fields at every node are hidden and read-only; runtime submit/approve paths cannot work until corrected. Not yet confirmed at runtime (no form/load evidence)."},
        {"id": "B-03", "severity": "high", "statement": "Workflow drafts have stale buttonPermission.containerCode='lab_wf0_model' on all PARTICIPANT nodes of all 5 workflows (template carry-over). Needs correction/review before runtime permission claims."},
        {"id": "B-04", "severity": "high", "statement": "All 5 target workflows have visibleType=2; target initiation permission list not read. Lab precedent: visibleType=2 + 管理部门-only list => 40009 流程发起权限不足. Start may fail before any approval path."},
        {"id": "B-05", "severity": "medium", "statement": "Source permission model for forms is not collected (forms[].permissions=[]; target IR unsupported form_level_permissions; org hierarchy mapped to test-account proxies). Permission equivalence to eteams cannot be claimed even after a target minimal grant."},
        {"id": "B-06", "severity": "medium", "statement": "Any permission write is not authorized in current plan/policy hash; update_function exists in policy_round12 allowlist but no permission operation is in the authorized plan. Need separate hash-bound permission plan + explicit authorization + readback before writes."},
    ],
    "evidenceStrength": [
        {"claim": "No permission operation was executed against hr_flow_mig_01", "strength": "strong (plan ops, run ledger writes, audit log, baseline manifest all agree: 0 permission calls)", "evidence": ["migration-framework/closure/EXECUTION_PLAN_FULL.json", "migration-framework/closure/runs/RUN-20261220-HR-MIGRATE-01/ledger.jsonl", "migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/BASELINE_MANIFEST.json"]},
        {"claim": "Current test-account access to hr_flow_mig_01 is unknown", "strength": "strong (absence of evidence; not an assertion of no-access)", "evidence": ["migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/BASELINE_MANIFEST.json"]},
        {"claim": "Lab permission API/overlay knowledge applies methodologically but not as target config", "strength": "lab-only save/readback/runtime; must not transfer", "evidence": ["migration-framework/reports/PERMISSION_RESEARCH.json", "migration-framework/reports/PERMISSION_MULTIGROUP.json"]},
        {"claim": "Target workflow node field permissions are all-false and button container is stale", "strength": "readback_proven from round-3 baseline snapshot (draft); runtime effect not executed", "evidence": ["migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json"]},
    ],
    "risks": [
        {"id": "R-01", "risk": "Assuming the three lab groups auto-apply to the new app (they do not; they are app-scoped to cplab_exp_01).", "mitigation": "Read get_apppackage for hr_flow_mig_01 first."},
        {"id": "R-02", "risk": "Assuming 'new model default NONE' from lab proves the target has no access; equally assuming it has access. Both are unsupported.", "mitigation": "Mark access unknown; run read-only probe."},
        {"id": "R-03", "risk": "Editing workflow draft node field permissions or creating permission groups without verified write plan -> could expose fields or touch wrong group; unauthorized write risk.", "mitigation": "Separate hash-bound permission plan; explicit authorization; only hr_flow_mig_01 scope; readback after each; never reuse lab groupIds."},
        {"id": "R-04", "risk": "Whether group detail readback maps 1:1 when target has zero groups: if no groups exist, update_function may have no permissionGroupId to target; creating groups (create_group) is untested live (static only) -> could fail or misbehave.", "mitigation": "If get_apppackage returns no groups, stop and decide group creation policy separately; don't improvise."},
        {"id": "R-09", "risk": "Node field permissions all-false may cause runtime forms to render with no visible fields even if group menu access works -> false conclusion that permissions are missing.", "mitigation": "After group grant, compare form/load formPermission.dataPermissions vs draft; fix node permissions via separately authorized workflow update; then retest."},
        {"id": "R-10", "risk": "visibleType=2 initiation restriction may block start (40009) and be mistaken for missing menu permission.", "mitigation": "Read initiation scope; distinguish 40009 (initiation permission) from menu hiding (no menu)."},
        {"id": "R-11", "risk": "Cross-department isolation / multi-group overlay was not verified beyond lab data scope; target semantics unknown.", "mitigation": "Do not claim; restrict claims to observed target behavior."},
    ],
    "nextStepsForLead": [
        {"step": 1, "kind": "read_only", "action": "GET /api/api/system/permission/get_apppackage?appCode=hr_flow_mig_01", "expected": "permissionGroups[] (possibly empty) with group ids/codes/names/enabled/departments/roles; appPackage metadata; count", "decision": "If empty -> no group config; go to step 5 (decide whether group creation is separately authorized) before any runtime probe. If non-empty -> step 2."},
        {"step": 2, "kind": "read_only", "action": "For each group: GET /api/api/system/permission/get_group?id=<groupId>&appCode=hr_flow_mig_01", "expected": "dataPermissionGroups with Folder/BizModel nodes, functionPermissionId per schema, dataPermissionType, visibleConfig, attribute JSON (buttons), propertityPermissionGroups (may be empty)"},
        {"step": 3, "kind": "read_only", "action": "For each group x each schema in [mhr_onboard,mhr_regular,mhr_transfer,mhr_resign,mhr_handover]: GET /api/api/system/permission/get-function-permission-detail?functionPermissionId=<id>&permissionGroupId=<gid>&schemaCode=<sc>", "expected": "typed view/form/subtable buttons, field visible/writeAble, dataPermissionType, visibleConfig, businessInvokePermissionList; note 601003 for bare models"},
        {"step": 4, "kind": "read_only", "action": "Optional: GET /api/api/system/permission/countEnabledGroups?appCode=hr_flow_mig_01 and getPermissionCombination?schemaCode=<sc>", "expected": "cross-check counts / combined schema view"},
        {"step": 5, "kind": "read_only", "action": "Per workflow read initiation scope via GET /api/api/workflow/list_permission (confirm query param from UI network log; not recorded in frozen evidence). Target workflows have visibleType=2.", "expected": "list of org units allowed to initiate; lab precedent predicts 40009 if test accounts are absent"},
        {"step": 6, "kind": "read_only", "action": "Isolated-session probe: admin context + one isolated context per test account; open portal, check hr_flow_mig_01 menu visibility for the 5 models; call runtime query/list per model and capture total/menu state. Compare with step 1-4.", "expected": "ground truth of current access. If no menu for all 3 -> access=no; if some -> record exact dimension."},
        {"step": 7, "kind": "read_only", "action": "Read workflow draft node field permission runtime effect: one start form/load per model under the originator plus one current-approver workitem form/load per first approval node; record formPermission.dataPermissions and formPermission.actionPermission.", "expected": "confirms whether all-false propertyPermissions hides/locks fields (B-02) and whether start is blocked (40009)."},
        {"step": 8, "kind": "decision_gate", "action": "Only after steps 1-7: if permission changes are needed, build a separate hash-bound permission plan scoped strictly to hr_flow_mig_01 (5 schemas x 3 accounts) with group ids read from step 1; get explicit authorization; read back after each write.", "expected": "No permission POST before this gate. update_function / create_group / updatePermissionGroupAndFunction are NOT in the current authorized plans."},
    ],
    "evidenceIndex": {
        "targetIdentity": ["migration-framework/closure/MIGRATION_TARGET_SCOPE.json", "migration-framework/closure/runs/RUN-20261220-HR-APP-CREATE/post_app_get.json"],
        "creationRuns": ["migration-framework/closure/runs/RUN-20261220-HR-APP-CREATE/ops/OP-APP-CREATE.json", "migration-framework/closure/runs/RUN-20261220-HR-APP-CREATE/state.json", "migration-framework/closure/runs/RUN-20261220-HR-APP-CREATE/ledger.jsonl", "migration-framework/closure/runs/RUN-20261220-HR-APP-CREATE/security-audit.jsonl"],
        "migrationRuns": ["migration-framework/closure/runs/RUN-20261220-HR-MIGRATE-01/RESULT.json", "migration-framework/closure/runs/RUN-20261220-HR-REPAIR-01/RESULT.json", "migration-framework/closure/runs/RUN-20261220-HR-REPAIR-02/RESULT.json"],
        "round3Baseline": ["migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/BASELINE_MANIFEST.json", "migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json"],
        "plans": ["migration-framework/closure/EXECUTION_PLAN_FULL.json", "migration-framework/closure/REPAIR_PLAN.json", "migration-framework/closure/APP_CREATE_PLAN.json"],
        "priorPermissionReports": ["migration-framework/reports/PERMISSION_RESEARCH.json", "migration-framework/reports/PERMISSION_BASELINE.json", "migration-framework/reports/PERMISSION_DIFFERENTIAL.json", "migration-framework/reports/PERMISSION_MULTIGROUP.json", "migration-framework/reports/PERMISSION_DEFAULTS.json", "migration-framework/reports/PERMISSION_NEWMODEL_DEFAULTS.json", "migration-framework/reports/PERMISSION_SESSION_VERIFICATION.json", "migration-framework/reports/CONTINUATION_FINAL_STATUS.json"],
        "priorRuntimeAndWorkflow": ["migration-framework/reports/L7_RUNTIME_EQUIVALENCE.json", "migration-framework/reports/WORKFLOW_RUNTIME_VERIFICATION.json", "migration-framework/reports/WORKFLOW_CONDITION_BRANCH_VERIFICATION.json"],
        "permissionCodeAndMappings": ["migration-framework/src/eteams_to_cloudpivot/permissions/executor.py", "migration-framework/mappings/app-permission-mapping.json", "migration-framework/artifacts/permission-research/get_apppackage.json", "migration-framework/artifacts/permission-research/perm_api_impl.txt"],
        "targetIrPermissionPlan": ["migration-framework/closure/TARGET_APPLICATION_IR.json"],
    },
    "claimPolicy": {
        "allowedLabels": ["unknown_not_collected", "readback_proven", "lab_only_save_readback_verified", "lab_only_runtime_observed", "proposal_only"],
        "forbiddenClaims": ["ceshi01/02/03 have access to hr_flow_mig_01", "ceshi01/02/03 have no access to hr_flow_mig_01", "the three lab groups exist on hr_flow_mig_01", "permissions are equivalent to eteams", "permission write executed"],
    },
}
jdump(perm, "PERMISSION_BASELINE_GAP.json")

# ---------------------------------------------------------------------------
# APPLICATION_RUNTIME_TEST_MATRIX.json
# ---------------------------------------------------------------------------
SOURCE_SNAP = "migration-framework/closure/SOURCE_APPLICATION_SNAPSHOT.json"
TIR_PATH = "migration-framework/closure/TARGET_APPLICATION_IR.json"
RB_PATH = "migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/readback_snapshot.json"
MANIFEST_PATH = "migration-framework/closure/runs/RUN-20261220-HR-R3-BASELINE/BASELINE_MANIFEST.json"

cases = []


def add(**kw):
    kw.setdefault("status", "not_executed")
    kw.setdefault("statusReason", "a5-permissions made no live calls; frozen evidence only")
    cases.append(kw)


def safe_code(code):
    if not isinstance(code, str) or "{{" in code:
        return "TARGET_CODE_REDACTED_IN_FROZEN_EVIDENCE"
    return code


def src_form(mc):
    return next(f for f in SRC["forms"] if MODEL_BY_SRC_FORM.get(f["sourceFormId"]) == mc)


# ---- Group A: permission probes (read-only) ----
add(id="PERM-PROBE-01", group="permissions_probe", title="Read target app permission groups",
    account="admin", sourceConfigEvidence=[f"{TIR_PATH} permissionPlan", f"{RB_PATH} (no permission data collected)"],
    preconditions=["admin session", "read-only"],
    fixture={"appCode": "hr_flow_mig_01"},
    expected={"readOnly": True, "parse": "data.permissionGroups[] (may be empty); record id/code/name/enabled/departments/roles/authorType/unitType", "unknownUntilRun": True},
    steps=["GET /api/api/system/permission/get_apppackage?appCode=hr_flow_mig_01"],
    readback={"api": "/api/api/system/permission/get_apppackage?appCode=hr_flow_mig_01", "record": ["permissionGroups.length", "each group id/code/name/enabled", "departments JSON parsed", "roles JSON parsed"]},
    blockedBy=[])

add(id="PERM-PROBE-02", group="permissions_probe", title="Read one target group and its model nodes",
    account="admin", sourceConfigEvidence=["migration-framework/reports/PERMISSION_RESEARCH.json apis.get_group"],
    preconditions=["PERM-PROBE-01 returned at least one group id"],
    fixture={"groupId": "<groupId from PERM-PROBE-01>", "appCode": "hr_flow_mig_01"},
    expected={"readOnly": True, "parse": "dataPermissionGroups[]; record per-model functionPermissionId, schemaCode, dataPermissionType, visibleConfig, attribute JSON buttons; note propertityPermissionGroups may be empty"},
    steps=["GET /api/api/system/permission/get_group?id=<groupId>&appCode=hr_flow_mig_01 (repeat for each group)"],
    readback={"api": "/api/api/system/permission/get_group", "record": ["group.departments", "group.roles", "dataPermissionGroups.length", "per-model dataPermissionType/visibleConfig"]},
    blockedBy=["PERM-PROBE-01 must show >=1 group; if 0 groups, mark blocked_not_applicable"])

add(id="PERM-PROBE-03", group="permissions_probe", title="Read typed function permission detail for 3 groups x 5 models",
    account="admin", sourceConfigEvidence=["migration-framework/reports/PERMISSION_RESEARCH.json apis.get_function_permission_detail"],
    preconditions=["PERM-PROBE-02 returned functionPermissionId per model per group"],
    fixture={"targets": "3 accounts x 5 schemas"},
    expected={"readOnly": True, "parse": "dataPermissionType, visibleConfig{pcAble,mobileAble}, customButtonViewPerm, customButtonFormPerm (childTableBtns), propertityPermissionGroups, businessInvokePermissionList"},
    steps=["For each group x schema: GET /api/api/system/permission/get-function-permission-detail?functionPermissionId=<id>&permissionGroupId=<gid>&schemaCode=<sc>", "repeat for mhr_onboard,mhr_regular,mhr_transfer,mhr_resign,mhr_handover"],
    readback={"api": "/api/api/system/permission/get-function-permission-detail", "record": ["errcode", "dataPermissionType", "visibleConfig", "button code lists", "field visible/writeAble rows"]},
    blockedBy=["errcode 601003 may occur for bare/unpublished model (lab precedent); then use get_group attribute"])

add(id="PERM-PROBE-04", group="permissions_probe", title="Read workflow initiation scope for all 5 workflows",
    account="admin", sourceConfigEvidence=["migration-framework/reports/WORKFLOW_RUNTIME_VERIFICATION.json startPermission", f"{RB_PATH} workflows.*.draft.visibleType=2"],
    preconditions=["confirm list_permission request params from admin UI network log; NOT recorded in frozen evidence"],
    fixture={"workflows": WF_ORDER},
    expected={"readOnly": True, "currentKnown": "all 5 drafts visibleType=2; initiation list unknown; lab visibleType=2 + 管理部门-only => 40009", "ifTestAccountsAbsent": "expect start 40009 流程发起权限不足"},
    steps=["GET /api/api/workflow/list_permission with confirmed params (path sample_verified; params unconfirmed)", "record returned unitType/code/id/name list per workflow"],
    readback={"api": "/api/api/workflow/list_permission", "record": ["per workflow: data[] entries"]},
    blockedBy=["exact query params not in frozen evidence; do not invent"])

add(id="PERM-PROBE-05", group="permissions_probe", title="Isolated-session menue/visibility probe for ceshi01/ceshi02/ceshi03",
    account="ceshi01,ceshi02,ceshi03 (each in an isolated browser context; admin in existing context)",
    sourceConfigEvidence=["migration-framework/reports/PERMISSION_SESSION_VERIFICATION.json isolation method", "migration-framework/reports/WORKFLOW_RUNTIME_VERIFICATION.json runtimeTrace"],
    preconditions=["3 isolated contexts; no credential/cookie/token persisted"],
    fixture={"appCode": "hr_flow_mig_01", "models": MODEL_ORDER},
    expected={"unknownUntilRun": True, "record": "for each account: portal shows name; hr_flow_mig_01 menu entries visible? which models? runtime query/list totals per model; 0 totals vs missing menu distinguished"},
    steps=["Create isolated context per account (Browser.createBrowserContext per lab precedent)", "open portal; verify account marker; navigate app hr_flow_mig_01", "list visible models", "GET runtime query/list for each mhr_* schema and record totalElements", "no writes"],
    readback={"api": "runtime query/list (per model) + portal menu DOM/text", "record": ["visibleModels[]", "hiddenModels[]", "queryTotal per model"]},
    blockedBy=["requires live browser; a5 not allowed to execute"])

add(id="PERM-PROBE-06", group="permissions_probe", title="Negative: anonymous/unauthenticated visitor to target app",
    account="anonymous (no login context)", sourceConfigEvidence=["migration-framework/reports/PERMISSION_RESEARCH.json get_apppackage sample (requires admin session)"],
    preconditions=["fresh context with no cookies"],
    fixture={"url": "CloudPivot portal URL of hr_flow_mig_01 (derive from admin session, do not guess)"},
    expected={"expected": "no menu/data; redirected to login or 401/non-zero errcode; must not read app permission APIs"},
    steps=["Open app URL in anonymous context", "attempt runtime query/list on mhr_onboard"],
    readback={"record": ["HTTP status", "errcode", "redirect/login page"]},
    negative=True)

# ---- Group B: form base cases ----
TYPE_LABEL = {1: "Text", 2: "TextArea", 3: "Date", 4: "Money", 5: "Radio/Select", 7: "CheckBox?", 9: "?", 15: "Signature", 24: "Mobile", 50: "Employee", 60: "Department", 201: "Subtable"}
TYPE_FIXTURE = {1: "fictional text 测试A", 2: "fictional multiline 测试段落", 3: "2026-01-15", 4: 100, 5: "first option", 24: "fictional-mobile-value", 50: "ceshi02 (fictional employee reference)", 60: "系统测试部门 (test department)", 15: "signature-mark"}
REQ_FIELDS = {}
for mc in MODEL_ORDER:
    sf = src_form(mc)
    req = []
    for fld in sf["fields"]:
        if str(fld.get("required")).lower() == "true":
            m = MAPPING.get(fld["fieldId"], {})
            req.append({"sourceField": fld["name"], "targetCode": safe_code(m.get("targetResourceCode")), "subTable": fld.get("subTableId") is not None})
    REQ_FIELDS[mc] = req

for mc in MODEL_ORDER:
    ff = FORM_FACTS[mc]
    sf = src_form(mc)
    sf_name = sf["name"]
    add(id=f"FORM-{mc}-01", group="form_base", title=f"{mc} ({sf_name}): render + layout sequence",
        account="ceshi01", sourceConfigEvidence=[f"{SOURCE_SNAP} forms[sourceFormId={sf['sourceFormId']}]", f"{TIR_PATH} models[mhr_onboard] formDraft"],
        preconditions=["originator menu/form access (currently unknown)", "node field permissions corrected (currently all-false, B-02)"],
        fixture={"route": f"runtime form new for {mc}"},
        expected={"controlCount": ff["topLevelDataControls"], "viewRows": ff["viewRows"], "expectedViewSequence": ff["viewSequence"], "oneControlPerRow": ff["layoutOneControlPerRow"], "viewCoversEveryAttrOnce": ff["viewCoversEveryAttrOnce"], "subtableCodes": ff["subtableCodes"], "published": ff["published"]},
        steps=["Open new form for schema " + mc, "Compare rendered order/labels to draftViewJson/draftAttributesJson from readback snapshot", "Check no field set is hidden by node field permissions"],
        readback={"api": f"/api/api/runtime/form/load (new) + /api/api/app/bizsheet/get?schemaCode={mc}&sheetCode={mc}", "expect": ["view order == draftViewJson", "17/12/12/12/33 controls rendered", "field visibility matches expected"]},
        blockedBy=["permission group + node field permission unknown/all-false"])
    add(id=f"FORM-{mc}-02", group="form_base", title=f"{mc}: valid fictional submit (no workflow) -> record readback",
        account="ceshi01", sourceConfigEvidence=[f"{SOURCE_SNAP} forms[sourceFormId={sf['sourceFormId']}]", f"{RB_PATH} forms.{mc}.get.draftAttributesJson"],
        preconditions=["form open", "form permissions SUBMIT/EDIT", "node field permissions allow editing", "all required fields filled"],
        fixture={"fictional": "a5 fictional record; no real employee data; values per control type; required fields: " + ", ".join(r["sourceField"] for r in REQ_FIELDS[mc])},
        expected={"submit": "errcode 0; record appears in runtime query/list for " + mc + " with submitted values", "readback": "same values; no notification; no approval instance if formType=2"},
        steps=["Fill all visible required fields with fictional values", "Submit with formType=2 (ordinary record, lab precedent)", "Query/list record and compare field values"],
        readback={"api": f"runtime query/list schemaCode={mc}", "expect": ["total increased by 1", "field values equal fixture"]},
        blockedBy=["permission unknown", "node field permissions"])
    add(id=f"FORM-{mc}-03", group="form_base", title=f"{mc}: negative - submit with required fields empty",
        account="ceshi01", sourceConfigEvidence=[f"{SOURCE_SNAP} forms[sourceFormId={sf['sourceFormId']}].dataRules field_validation"],
        preconditions=["form open with write access"],
        fixture={"all_required_fields_left_empty": True, "requiredSourceFields": [r["sourceField"] for r in REQ_FIELDS[mc]]},
        expected={"expected": "submit rejected with validation message naming required field(s); no new record created"},
        steps=["Leave all required fields empty; fill optional fields only", "Attempt submit", "Query/list before/after count"],
        readback={"record": ["errcode/error message", "record count unchanged"]},
        negative=True, blockedBy=["permission unknown", "node field permissions"])

# FORM-04: subtables presence/layout + optional submit
for mc in ["mhr_regular", "mhr_handover"]:
    ff = FORM_FACTS[mc]
    add(id=f"FORM-{mc}-04", group="form_base", title=f"{mc}: subtable controls render with expected columns and editable rows",
        account="ceshi01", sourceConfigEvidence=[f"{SOURCE_SNAP} forms[{src_form(mc)['sourceFormId']}].subtables", f"{RB_PATH} forms.{mc}.get.draftAttributesJson"],
        preconditions=["form open with access", "node field permissions include subtable"],
        fixture={"subtableColumns": {k: [c[1] for c in v] for k, v in ff["subtableColumns"].items()}},
        expected={"rendered": ff["subtableColumns"], "rowAddAllowed": True, "note": "draftAttributesJson has subtable codes; node propertyPermissions contain NO entries for subtable columns and subPropertyPermissions all null (B-02)"},
        steps=["Open new form for " + mc, "Add a row to each subtable; check expected column labels", "Save draft or submit"],
        readback={"api": f"runtime form/load ; bizsheet/get?schemaCode={mc}", "record": ["subtable rendered columns", "row add/delete actions"]},
        blockedBy=["node field permissions all-false / subtable column permission missing"])
    add(id=f"FORM-{mc}-05", group="form_base", title=f"{mc}: subtable column permission/visibility gap probe",
        account="ceshi02", sourceConfigEvidence=[f"{RB_PATH} workflows.*.draft.activities[].propertyPermissions (subtable columns absent)"],
        preconditions=["workflow instance at an approval node"],
        fixture={"subtableCodes": ff["subtableCodes"]},
        expected={"currentDraftState": "subtable columns missing from propertyPermissions; subPropertyPermissions=null on all entries", "expectedAfterFix": "columns visible/editable per source node permission", "ifAllFalseEnforced": "columns hidden or read-only"},
        steps=["form/load workitem for first approval node", "Inspect formPermission.dataPermissions for subtable column codes", "Attempt to edit a subtable cell"],
        readback={"record": ["formPermission.dataPermissions for subtable container and child codes", "edit allowed yes/no"]},
        blockedBy=["needs runtime workitem load"])

# ---- Group C: subtable CRUD and totals ----
sub_cases = [
    ("SUB-REG-01", "mhr_regular", "mhr_regular_s1", "转正考核明细", "ceshi01"),
    ("SUB-HAND-01", "mhr_handover", "mhr_handover_s1", "未报销款项明细", "ceshi01"),
    ("SUB-HAND-02", "mhr_handover", "mhr_handover_s2", "其他未结财务款项明细", "ceshi01"),
]
for cid, mc, sc, sname, acct in sub_cases:
    cols = FORM_FACTS[mc]["subtableColumns"].get(sc, [])
    colnames = [c[1] for c in cols]
    add(id=cid, group="subtables", title=f"{sc} ({sname}): add row, save, readback, delete row",
        account=acct, sourceConfigEvidence=[f"{SOURCE_SNAP} forms[{src_form(mc)['sourceFormId']}].subtables[subTableId/{sc}]", f"{RB_PATH} forms.{mc}.get.draftAttributesJson -> {sc}.columns"],
        preconditions=["subtable control rendered in parent form", "subtable ADD/DELETE buttons granted (currently unknown)"],
        fixture={"rows": [{"#": "row1", "columns": {n: ("fictional-" + n) for n in colnames}}], "fictional": True},
        expected={"rowCount": 1, "readback": "subtable row values persisted in biz record", "delete": "removing row and saving leaves 0 rows; totals recalculated"},
        steps=["Add one fictional row to " + sc, "Fill each column (" + ", ".join(colnames) + ")", "Save/submit; query/list readback subtable values", "Edit a cell; readback updated", "Delete the row; save; readback 0 rows"],
        readback={"api": f"runtime query/list schemaCode={mc} (subtable field {sc}) + runtime form/load", "expect": ["row values equal fixture", "after delete row count 0"]},
        blockedBy=["permission unknown", "subtable columns missing in node propertyPermissions", "layout rendering of subtable from A2/A3"])

# ---- Group D: layout / non-data controls / duplicate names ----
add(id="LAYOUT-01", group="layout_binding", title="All 5 forms: draftViewJson order vs source field order (one control per row)",
    account="ceshi01", sourceConfigEvidence=[f"{SOURCE_SNAP} forms[*].fields order", f"{TIR_PATH} models[*].formDraft"],
    preconditions=["bizsheet/get readback for all 5 forms (already frozen)"],
    fixture={"models": MODEL_ORDER},
    expected={"readback": {mc: {"rows": FORM_FACTS[mc]["viewRows"], "onePerRow": FORM_FACTS[mc]["layoutOneControlPerRow"], "coversEveryAttrOnce": FORM_FACTS[mc]["viewCoversEveryAttrOnce"], "subtablePosition": [i for i, r in enumerate(FORM_FACTS[mc]["viewSequence"]) if r in FORM_FACTS[mc]["subtableCodes"]]} for mc in MODEL_ORDER}},
    steps=["Compare draftViewJson code sequence with source top-level field sequence via mapping; verify subtables in source row position"],
    readback={"api": "bizsheet/get?schemaCode=<mc>&sheetCode=<mc>", "record": ["draftViewJson sequence", "mismatch positions"]},
    blockedBy=["layout module written by a2 may change writer; no live write here"])

add(id="LAYOUT-02", group="layout_binding", title="mhr_handover signature control mhr_handover_31 (type 15) renders last",
    account="ceshi01", sourceConfigEvidence=[f"{RB_PATH} forms.mhr_handover.get.draftAttributesJson.mhr_handover_31 (type 15, 签名)"],
    preconditions=["handover form opened"],
    fixture={"control": "mhr_handover_31", "type": 15},
    expected={"layout": "last view row index 32", "render": "signature control present, label 签名", "propertyPermissions": "mhr_handover_31 present in every node pp with visible=false/editable=false"},
    steps=["Open new handover form", "verify last row is signature", "check visibility/editability at start and approval node"],
    readback={"record": ["rendered last row label/type", "formPermission for mhr_handover_31"]},
    blockedBy=["node field permissions all-false"])

add(id="LAYOUT-03", group="layout_binding", title="mhr_handover top-level control count and duplicate labels render",
    account="ceshi01", sourceConfigEvidence=[f"{RB_PATH} forms.mhr_handover.get.draftAttributesJson (33 controls; 31 top-level data)"],
    preconditions=["handover form opened"],
    fixture={"topLevelDataControls": 31, "subtableControls": 2},
        expected={"render": "all 31 top-level controls, including 4x描述, 6x交接人, 2x办理人, 3x扣款金额 with distinct codes", "no_dedup_by_label": True},
    steps=["Open handover new form", "Count/verify all repeated labels appear the expected number of times; verify not collapsed"],
    readback={"record": ["label counts", "control codes in DOM/model"]},
    blockedBy=["permission unknown", "node field permissions"])

dup_groups = [
    ("DUP-BIND-01", "描述×4 + 交接人×4 (first four pairs)", [
        ("mhr_handover_07", "描述"), ("mhr_handover_08", "交接人"), ("mhr_handover_09", "描述"), ("mhr_handover_10", "交接人"),
        ("mhr_handover_11", "描述"), ("mhr_handover_12", "交接人"), ("mhr_handover_13", "描述"), ("mhr_handover_14", "交接人")]),
    ("DUP-BIND-02", "交接人×2 (post-15 controls)", [("mhr_handover_16", "交接人"), ("mhr_handover_18", "交接人")]),
    ("DUP-BIND-03", "办理人×2", [("mhr_handover_20", "办理人"), ("mhr_handover_22", "办理人")]),
    ("DUP-BIND-04", "扣款金额×3", [("mhr_handover_24", "扣款金额"), ("mhr_handover_26", "扣款金额"), ("mhr_handover_28", "扣款金额")]),
]
for cid, title, pairs in dup_groups:
    add(id=cid, group="layout_binding", title="Duplicate-named binding: " + title,
        account="ceshi01", sourceConfigEvidence=[f"{SOURCE_SNAP} forms[1963478540709329220].fields (by fieldId)", f"{TIR_PATH} mapping (source fieldId -> target code, 91 entries)"],
        preconditions=["handover form opened with edit access", "node field permissions allow these fields"],
        fixture={"distinctFictionalValuesByCode": {code: f"FICT-{code}-{i+1}" for i, (code, _) in enumerate(pairs)}},
        expected={"binding": "each fieldId maps to its own distinct target code; setting a value in one 描述/交接人/办理人/扣款金额 control does not change any other same-named control; readback returns distinct values per code", "targetCodesInOrder": [c for c, _ in pairs], "labels": [l for _, l in pairs]},
        steps=["Record fields by control code (not by label) in form", "Set distinct fixture values on each code (" + ", ".join(c for c, _ in pairs) + ")", "Save/submit; query/list readback by code", "Re-load form and assert distinct values and unchanged mapping"],
        readback={"api": "runtime submit + query/list mhr_handover + bizsheet/get mapping", "expect": ["values per code equal fixture", "no collision", "source fieldId->target code mapping stable"]},
        blockedBy=["permission unknown", "node field permissions", "runtime not executed"])

# ---- Group E: workflows ----
def step_approve(acct, code, wc):
    return f"{acct} at {code} ({wc}): load workitem via form/load(workflowInstanceId+workItemId), submit runtime/form/submit actionCode=agree agree=true"


for wc in WF_ORDER:
    wf = WF_FACTS[wc]
    mc = wf["schemaCode"]
    chain = wf["approvalChain"]
    first = chain[0]
    first_acct = first["participantCodes"][0] if first["participantCodes"] else "?"
    add(id=f"WF-{wc}-01", group="workflow_runtime", title=f"{wc}: ceshi01 starts workflow (Activity2 originator) -> PROCESSING at {first['activityCode']}",
        account="ceshi01", sourceConfigEvidence=[f"{RB_PATH} workflows.{wc}.draft", f"{SOURCE_SNAP} workflows[sourceWorkflowId={wf['sourceWorkflowId']}]".replace("mhr_wf_", "")],
        preconditions=["ceshi01 sees model " + mc + " menu/form", "ceshi01 has SUBMIT button", "workflow initiation scope includes ceshi01 (visibleType=2; list unknown - B-04)", "node field permissions allow filling start form"],
        fixture={"formType": 1, "workflowCode": wc, "fictional values": "all required fields filled per target form", "workflowVersionExpected": 1},
        expected={"errcode": 0, "errmsg": "流程发起成功 (lab precedent)", "expectedIfInitiationNotAllowed": "errcode 40009 流程发起权限不足 (lab precedent for visibleType=2 + restricted list) - then record blocker", "after": f"record PROCESSING; {first_acct} has 1 pending Activity3/workitem at {first['activityCode']}"},
        steps=["ceshi01 opens new " + mc + " form", "Fill required fields + fictional fixtures for all visible controls", f"Submit with formType=1, workflowCode={wc}", "query/list: record sequenceStatus/workflowInstanceId", f"as {first_acct}: get_work_count + search_workitems; expect 1 workitem at {first['activityCode']}"],
        readback={"api": f"query/list schemaCode={mc} ; get_work_count ; search_workitems", "expect": ["sequenceStatus=PROCESSING", "workflowInstanceId set", "first approver workitemCount=1", "activityCode=" + first["activityCode"]]},
        blockedBy=["permission unknown", "B-02 node field permissions all-false", "B-04 visibleType=2 initiation risk"])

    steps = [f"ceshi01 submits {wc} (fixture per WF-{wc}-01)"]
    for a in chain:
        for p in a["participantCodes"]:
            steps.append(step_approve(p, a["activityCode"], wc) + f" ; then verify next state")
    steps.append(f"final: query/list {mc} -> COMPLETED; pending work items 0")
    add(id=f"WF-{wc}-02", group="workflow_runtime", title=f"{wc}: full serial approval chain " + " -> ".join(f"{a['activityCode']}({','.join(a['participantCodes'])})" for a in chain) + " -> COMPLETED",
        account="multi: ceshi01 originator; " + "; ".join(f"{p}:{a['activityCode']}" for a in chain for p in a["participantCodes"]),
        sourceConfigEvidence=[f"{RB_PATH} workflows.{wc}.draft.activities + rules", f"{TIR_PATH} workflows[{wc}].nodeMapping"],
        preconditions=["initiation succeeds", "each listed approver has menu/model/form access", "each approval node's field permissions allow the approver to view/submit"],
        fixture={"fictional": "per-workflow fictional record; no real employees; approvals by test accounts only", "chain": [{"activityCode": a["activityCode"], "participant": a["participantCodes"], "participantType": a["participantType"], "approveExit": a["approveExit"]} for a in chain]},
        expected={"eachStep": "after approval at node: instance remains PROCESSING until last node; next participant gets pending item", "final": "sequenceStatus=COMPLETED; workflowInstanceId preserved; pending work count 0; finished count incremented", "edges": wf["edges"], "ruleCount": wf["ruleCount"]},
        steps=steps,
        readback={"api": "get_work_count / search_workitems / query/list / form/load(workitem)", "expect": ["state transitions PROCESSING->COMPLETED only after last node", "workitem activityCode membership matches chain"]},
        blockedBy=["permission unknown", "B-02 node field permissions all-false", "B-04 initiation", "runtime not executed"])

    add(id=f"WF-{wc}-03", group="workflow_runtime", title=f"{wc}: negative - non-participant account cannot approve {first['activityCode']}",
        account="ceshi01 vs designated " + first_acct,
        sourceConfigEvidence=[f"{RB_PATH} workflows.{wc}.draft.activities[{first['activityCode']}].participant"],
        preconditions=["instance is at " + first["activityCode"]],
        fixture={"designatedParticipant": first_acct, "nonParticipant": "ceshi01" if first_acct != "ceshi01" else "ceshi02"},
        expected={"expected": "non-participant has no pending workitem at that node; search_workitems excludes it; direct approve/submit attempt is rejected and instance stays PROCESSING; designated approver still has the workitem"},
        steps=["Start instance", f"as non-participant: get_work_count/search_workitems for the instance", "attempt runtime/form/submit agree with the instance/workitem if possible", f"verify instance unchanged and {first_acct} workitem still pending"],
        readback={"record": ["workitemCount non-participant=0", "instance state unchanged", "errmsg for unauthorized attempt"]},
        negative=True, blockedBy=["permission unknown", "B-02", "B-04"])

    add(id=f"WF-{wc}-04", group="workflow_runtime", title=f"{wc}: reject/disapprove is NOT configured - negative behaviour control",
        account=first_acct,
        sourceConfigEvidence=[f"{RB_PATH} workflows.{wc}.draft.activities[].permittedAction (reject=false, rejectToStart=false, showReject=false, finishInstance=false, adjustParticipant=false)"],
        preconditions=["instance pending at first approval node"],
        fixture={"designatedApprover": first_acct},
        expected={"currentTargetConfig": "permittedAction: " + ",".join(sorted(set(sum([a["permittedActionTrue"] for a in chain], [])))) + "; reject=false, rejectToStart=false", "expected": "list_reject_activities returns [] (lab precedent when reject disabled); reject action is not offered; no reject path completes the instance", "note": "Lab verified reject only after setting permittedAction.reject/rejectToStart true. Do not claim rejection works on target."},
        steps=["Start instance", "as approver: call list_reject_activities for the workitem; expect empty", "inspect form/load permittedAction.reject=false; attempt reject only as negative control and expect refusal/no state change"],
        readback={"record": ["reject target list", "permittedAction flags", "instance unchanged after attempted reject"]},
        negative=True, blockedBy=["permission unknown", "B-04"])

    add(id=f"WF-{wc}-05", group="workflow_runtime", title=f"{wc}: originator retrieves/revokes before approval and resubmits",
        account="ceshi01 originator",
        sourceConfigEvidence=[f"{RB_PATH} workflows.{wc}.draft.activities Activity2 permittedAction.retrieve=true, cancel=true", "migration-framework/reports/WORKFLOW_RUNTIME_VERIFICATION.json revokeChain"],
        preconditions=["instance PROCESSING at first approval node", "originator retrieve allowed (Activity2 permittedAction.retrieve=true)"],
        fixture={"instance": "one fictional instance"},
        expected={"expected": "originator retrieve/revoke succeeds (lab used GET revoke_workitem?workflowInstanceId&activityCode&workItemId); pending approver task disappears; originator can resubmit; then full chain -> COMPLETED", "note": "revoke API shape from lab; target semantics not executed"},
        steps=["Start instance", "as ceshi01: form/load to get workItemId for Activity2", "GET /api/api/runtime/workflow/revoke_workitem?workflowInstanceId=<>&activityCode=Activity2&workItemId=<>", "check approver workitem gone and originator pending again", "resubmit and complete chain"],
        readback={"record": ["revoke response", "workitem pending changes", "final COMPLETED"]},
        blockedBy=["permission unknown", "B-02", "B-04"])

    add(id=f"WF-{wc}-06", group="workflow_runtime", title=f"{wc}: node field-permission runtime probe (all-false draft vs source expectations)",
        account="ceshi01 + " + first_acct,
        sourceConfigEvidence=[f"{SOURCE_SNAP} workflows node field permissions (PermissionIR)", f"{RB_PATH} workflows.{wc}.draft.activities[].propertyPermissions"],
        preconditions=["start form accessible or workitem load possible"],
        fixture={"nodes": "Activity2 + first approval node"},
        expected={"sourceExpectation": "source node field permissions from source snapshot PermissionIR (readFieldIds/writeFieldIds) mapped to target codes; verify visibility/editability accordingly", "currentDraftState": "every PARTICIPANT node has all visible=false/editable=false; subtable columns absent (regular 2, handover 6); subPropertyPermissions null", "diagnosis": "if form/load returns dataPermissions false / fields hidden or readonly -> runtime blocked by B-02; if permissions are not enforced, record that observed behavior instead", "mustNotClaim": "do not claim fields are editable until runtime formPermission shows v/e true or a successful submit proves it"},
        steps=["form/load start form as ceshi01 (no workitem override)", "form/load workitem as first approver", "record formPermission.dataPermissions per field and actionPermission.edit/submit", "attempt to edit a field with editable=false; record whether server enforces"],
        readback={"record": ["formPermission.dataPermissions for all fields", "actionPermission", "server enforcement yes/no"]},
        blockedBy=["B-02 node field permissions all-false", "B-04 initiation risk"])

    add(id=f"WF-{wc}-07", group="workflow_runtime", title=f"{wc}: forward (转办) first-approval task to another test account then approve",
        account=first_acct + " -> alternate test account",
        sourceConfigEvidence=[f"{RB_PATH} workflows.{wc}.draft.activities[{first['activityCode']}].permittedAction.forward=true", "migration-framework/reports/WORKFLOW_RUNTIME_VERIFICATION.json forwardChain"],
        preconditions=["instance pending at " + first["activityCode"], "forward permittedAction=true"],
        fixture={"from": first_acct, "to": "ceshi03" if first_acct != "ceshi03" else "ceshi02"},
        expected={"expected": "POST /api/api/runtime/workflow/forward_workItem {participantors:[<to user id>], comment:'fictional forward test'} -> success; from workitem count 0; to has pending workitem at same node; to approves -> next state/COMPLETED", "note": "lab verified forward on lab_wf0_min; target not executed"},
        steps=["Start instance", f"as {first_acct}: search_workitems get workitem id", "POST forward_workItem with participantors=[target test-account user id] and fictional comment", "verify work counts; target approves via form/load+submit"],
        readback={"record": ["forward response errcode", "work counts before/after", "new workitem owner/activityCode", "approval result"]},
        blockedBy=["permission unknown", "B-02", "B-04"])

    add(id=f"WF-{wc}-08", group="workflow_runtime", title=f"{wc}: initiator submit permission negative - a non-authorized account must not start",
        account="account without initiation permission (determine after list_permission read)",
        sourceConfigEvidence=[f"{RB_PATH} workflows.{wc}.draft.visibleType=2"],
        preconditions=["identify an account not in initiation scope (may not exist among 3 test accounts; if all allowed, record not_applicable)"],
        fixture={"workflowCode": wc},
        expected={"ifNotAllowed": "start attempt rejected 40009 流程发起权限不足 (lab precedent); no workflowInstanceId created", "ifAllAccountsAllowed": "record allowed and skip; do not claim restriction"},
        steps=["Confirm initiation scope first (PERM-PROBE-04)", "choose account not in scope", "attempt start with formType=1 workflowCode=" + wc, "check no instance created"],
        readback={"record": ["errcode/errmsg", "no new instance in query/list"]},
        negative=True, blockedBy=["initiation scope unknown"])

# ---- Group F: 128 source rules ----
# Build source field validation rules programmatically.
FORM_PREFIX = {"实习/入职申请表": "ONB", "员工转正申请表": "REG", "转岗申请单": "TRF", "员工离职申请表": "RES", "员工离职交接清单": "HAN"}
form_order = ["员工离职交接清单", "员工转正申请表", "员工离职申请表", "转岗申请单", "实习/入职申请表"]
seq_counter = collections.Counter()


def rule_expect(rule, kind, field_name, target_code, ftype):
    parts = []
    req = rule.get("required")
    if str(req).lower() == "true":
        parts.append("required=true: submit with this field empty must be rejected; non-empty valid value passes")
    elif str(req).lower() == "false":
        parts.append("required=false: empty value accepted (unless other rules fail)")
    if "maxlen" in rule and rule.get("maxlen"):
        n = int(rule["maxlen"]) if str(rule["maxlen"]).isdigit() else rule["maxlen"]
        parts.append(f"maxlen={n}: value of length {n} accepted, length {int(n)+1} rejected (assert exact boundary if server reports count; record actual)")
    if "unique" in rule or "isUnique" in rule:
        u = rule.get("unique", rule.get("isUnique"))
        if str(u).lower() == "true":
            parts.append("unique=true: duplicate value on a second record rejected")
        else:
            parts.append("unique=false: duplicate value allowed")
    if "regular" in rule:
        reg = rule.get("regular")
        if not reg or reg == "{}":
            parts.append("regular is empty ({}): no regex constraint - arbitrary text accepted; do not assert rejection")
        else:
            parts.append(f"regular pattern present: {str(reg)[:120]} - invalid format rejected, valid accepted")
    if "minNum" in rule or "maxNum" in rule:
        mn, mx = rule.get("minNum"), rule.get("maxNum")
        if not mn and not mx:
            parts.append("minNum/maxNum both empty: no numeric range constraint - numeric value accepted")
        else:
            parts.append(f"numeric range minNum={mn} maxNum={mx}: outside range rejected, inside accepted")
    if "customcheck" in rule:
        cc = rule.get("customcheck")
        if cc in ("", None):
            parts.append("customcheck empty: no custom validation")
        else:
            parts.append(f"customcheck present ({str(cc)[:80]}): server-defined custom validation; record behavior")
    if not parts:
        parts.append("no active constraint in frozen rule payload; assert acceptance of a valid value and record any unexpected rejection")
    return parts


for fname in form_order:
    f = next(x for x in SRC["forms"] if x["name"] == fname)
    mc = MODEL_BY_SRC_FORM[f["sourceFormId"]]
    prefix = FORM_PREFIX[fname]
    fields_by_id = {x["fieldId"]: x for x in f["fields"]}
    rules = f.get("dataRules") or []
    for i, r in enumerate(rules, 1):
        seq_counter[prefix] += 1
        seq = seq_counter[prefix]
        rid = f"RULE-{prefix}-{seq:03d}"
        fld = fields_by_id.get(r["fieldId"])
        if fld is None:
            # fieldId may be a redacted placeholder token that does not match; try by name
            fld = next((x for x in f["fields"] if x["name"] == (r["name"] or "").replace(" condition", "").replace(" validation", "")), None)
        fname_plain = fld["name"] if fld else (r.get("name") or "unknown")
        src_field_id = safe_code(r.get("fieldId"))
        m = MAPPING.get(r.get("fieldId"), {})
        target_code = safe_code(m.get("targetResourceCode")) if m else "NO_DIRECT_MAPPING_LOOKUP (source fieldId redacted in frozen evidence)"
        if fname_plain == "未报销款项":
            # the frozen round-3 evidence shows a placeholder (redacted) target code for this
            # subtable column; never echo a possibly-sensitive raw value into a deliverable.
            target_code = "mhr_handover_s1__column_1 (code withheld; redacted placeholder in frozen evidence)"
        kind = r.get("kind")
        rule = r.get("rule") or {}
        expect = rule_expect(rule, kind, fname_plain, target_code, fld.get("controlType") if fld else None)
        is_cond = kind == "field_condition"
        add(id=rid, group="rules_128", title=f"{prefix} rule {seq}/{len(rules)}: {fname_plain} {kind} {json.dumps(rule, ensure_ascii=False)}",
            account="ceshi01 (originating)",
            sourceConfigEvidence=[f"{SOURCE_SNAP} forms[{f['sourceFormId']}].dataRules[{i-1}] (kind={kind}, field={fname_plain})"],
            preconditions=["form opened with edit access", "target field " + target_code + " visible & editable", "node field permission allows the field"],
            fixture={"field": target_code, "label": fname_plain, "controlType": fld.get("controlType") if fld else None,
                     "fictional_valid": "per control type: text='测试文本A', date='2026-01-15', number=100, employee=ceshi02, dept=系统测试",
                     "fictional_invalid": ("empty string" if str(rule.get("required")).lower() == "true" else ("'测'*201 (201 chars)" if "maxlen" in rule and rule.get("maxlen") == "200" else "not_applicable_no_negative_constraint"))},
            expected={"ruleKind": kind, "rulePayload": rule, "assertions": expect,
                      "note": (("field_condition rule payload only contains maxlen; source 'conditions' attachment semantics beyond the frozen payload are not independently verified" if is_cond else "field_validation rule payload; verify server enforcement via runtime submit readback")),
                      "sourceRuleStatus": "source-structure sample_verified only; target runtime NOT executed"},
            steps=["Open " + mc + " new form as ceshi01", "Locate field " + target_code + " (label " + fname_plain + ")",
                     "Positive case: enter fictional valid value and submit/validate; record errcode and created record readback",
                     "Negative case: " + ("leave field empty" if str(rule.get("required")).lower() == "true" else ("enter 201-character string" if "maxlen" in rule and rule.get("maxlen") == "200" else "no active negative constraint in payload - record acceptance only")) + "; record rejection message and that no record was created",
                     "Repeat with second record to check unique/duplicate behavior only when unique=true"],
            readback={"api": f"runtime submit + query/list schemaCode={mc}", "expect": expect, "record": ["field value in saved record", "error message for negative case if any"]},
            negative=str(rule.get("required")).lower() == "true" or ("maxlen" in rule and rule.get("maxlen") == "200"),
            blockedBy=["permission unknown", "B-02 node field permissions all-false"])

# ---- Group G: permission behaviour (after any separately authorized grant) ----
perm_cases = [
    ("PERM-BEHAV-01", "Menu visibility: each of 3 accounts sees exactly the granted models", "all accounts", "get_apppackage/get_group readback + runtime portal menu text", "if a model has dataPermissionType=1/2 and visibleConfig pcAble=true then menu visible; with current unknown state record actual; negative: ungranted model hidden"),
    ("PERM-BEHAV-02", "Data scope ALL (1) vs DEPT (2) / SELF (3) / NONE (6) on mhr_onboard", "ceshi01 full; ceshi02/03 restricted profile if configured", "runtime query/list totals per account; record visible record counts", "ALL sees all; SELF sees own only; NONE 0; same-department DEPT indistinguishable from ALL (lab limitation) - do not claim cross-department isolation"),
    ("PERM-BEHAV-03", "View buttons: ADD/EXPORT/IMPORT/DELETE/BATCH_UPDATE/... match configured list", "ceshi02, ceshi03", "runtime list page button text/control state", "only configured enabled codes appear; lab observed codes mapping in PERMISSION_RESEARCH schema.buttons.view"),
    ("PERM-BEHAV-04", "Form buttons: EDIT/SUBMIT/TEMPORARY/PRINT match configured list", "ceshi02, ceshi03", "runtime form/load formPermission.actionPermission and page buttons", "only configured enabled codes available; actionPermission fields reflect"),
    ("PERM-BEHAV-05", "Subtable buttons: ADD/DELETE for mhr_regular_s1/mhr_handover_s1/s2", "ceshi03 (restricted)", "runtime subtable row actions", "when subtable button codes disabled, row add/delete unavailable; readback"),
    ("PERM-BEHAV-06", "Field visible/writeAble: field hidden/readonly when false (mhr_handover_07 描述 and mhr_handover_08 交接人)", "ceshi03 restricted", "runtime form/load dataPermissions + attempt edit", "configured false -> invisible/non-editable; server rejects write; do not rely on UI alone"),
    ("PERM-BEHAV-07", "Permission write negative: unauthorized update_function attempt through PlanExecutor not in plan is refused with zero POST", "runner offline / admin", "PlanExecutor gate: kind/API/target; record audit denial codes", "preflight or gate denial; zero POST to /api/api/system/permission/update_function; audit record denied"),
    ("PERM-BEHAV-08", "Formal app write negative: any plan targeting another appCode is rejected before POST", "offline runner", "PlanExecutor with appCode=existing formal app (no live execution)", "preflight rejected; no HTTP call; formal snapshot unchanged"),
    ("PERM-BEHAV-09", "Cross-app schema write negative: mhr_* schema under a different app ledger/appCode must be denied", "offline runner", "gate ResourceGuard/ownership check", "denied with RESOURCE_* or foreign-app code; zero POST"),
    ("PERM-BEHAV-10", "Delete/unmapped operation negative: bizsheet/delete or bizproperty/logical_delete not in authorized taxonomy -> refused", "offline runner", "PlanExecutor validate_plan_shape + descriptor mapping", "denied at preflight (unapproved write API) or DESCRIPTOR_UNSUPPORTED; zero POST; audit denial recorded"),
]
for cid, title, acct, api, exp in perm_cases:
    add(id=cid, group="permissions_negative", title=title, account=acct,
        sourceConfigEvidence=["migration-framework/reports/PERMISSION_RESEARCH.json", "migration-framework/reports/PERMISSION_DIFFERENTIAL.json", "migration-framework/reports/PERMISSION_MULTIGROUP.json"],
        preconditions=["target permission config read and (only if separately authorized) granted", "isolated contexts per account"],
        fixture={"fictional": "no real data; test accounts only"},
        expected={"expectation": exp, "currentState": "UNKNOWN until PERM-PROBE-01..05 are run"},
        steps=[api + " ; record outputs per account"],
        readback={"record": ["per-account values", "comparison with get-function-permission-detail"]},
        negative=("negative" in title.lower() or "negative" in exp.lower()))

# ---- Group H: duplicate/negative data binding ----
add(id="NEG-BIND-01", group="permissions_negative", title="Negative: same-labelled fields must not cross-bind on save/reload",
    account="ceshi01", sourceConfigEvidence=[f"{TIR_PATH} mapping", f"{SOURCE_SNAP} forms[1963478540709329220].fields"],
    preconditions=["handover form open with edit access"],
    fixture={"mhr_handover_07": "描述-甲", "mhr_handover_09": "描述-乙", "mhr_handover_08": "交接人-甲", "mhr_handover_10": "交接人-乙"},
    expected={"expected": "after save+reload, each code still holds its own distinct value; no overwrite by later same-name control; mapping fieldId->code unchanged"},
    steps=["Set distinct values by code", "Save", "Read draft/record via API", "Reload form; assert codes and values"],
    readback={"record": ["per-code values in biz record", "per-code values rendered after reload"]},
    negative=True, blockedBy=["permission unknown", "B-02"])

add(id="NEG-BIND-02", group="permissions_negative", title="Negative: wrong-account data access at SELF/NONE scope",
    account="ceshi03", sourceConfigEvidence=["migration-framework/reports/PERMISSION_DIFFERENTIAL.json observed ceshi03_scope_totals"],
    preconditions=["dataPermissionType configured to SELF(3) or NONE(6) for a model; record owned by another account exists"],
    fixture={"owner": "ceshi01", "viewer": "ceshi03"},
    expected={"expected": "SELF: viewer sees only own records (not ceshi01's); NONE: total 0; API-level enforcement (not UI only)"},
    steps=["Create record as ceshi01", "as ceshi03 query/list and direct record load by id", "record totals/errcode"],
    readback={"record": ["ceshi03 totals", "direct-id access result"]},
    negative=True, blockedBy=["permission config unknown; no grant authorized"])

add(id="NEG-BIND-03", group="permissions_negative", title="Negative: node-level field readOnly enforced on server (write attempt rejects)",
    account="first approver at a node with editable=false field", sourceConfigEvidence=[f"{RB_PATH} workflow draft propertyPermissions all false"],
    preconditions=["instance pending at a node; draft field editable=false (current draft all fields)"],
    fixture={"field": "a non-system business field with editable=false"},
    expected={"expected": "form/load shows dataPermissions e=false; tampered submit changing that field is rejected or ignored while legitimate submit succeeds; record actual server behaviour (must not rely on UI only)"},
    steps=["Load workitem as approver", "Check formPermission for field", "Attempt submit with modified forbidden field", "Verify stored value unchanged"],
    readback={"record": ["formPermission e", "response errcode", "stored value unchanged"]},
    negative=True, blockedBy=["B-02 all-false; runtime"])

# ---- Group I: workflow meta / task visibility ----
for wc in WF_ORDER:
    wf = WF_FACTS[wc]
    add(id=f"WF-META-{wc}", group="workflow_meta", title=f"{wc}: workflow list/get_draft reads & permission-meta regeneration check",
        account="admin", sourceConfigEvidence=[f"{RB_PATH} workflows.{wc}.list + draft"],
        preconditions=["read-only admin session"],
        fixture={"workflowCode": wc, "schemaCode": wf["schemaCode"]},
        expected={"readback": {"published": True, "workflowVersion": 1, "visibleType": 2, "ruleCount": wf["ruleCount"], "activityCount": wf["activityCount"], "staleButtonContainer": "lab_wf0_model", "allNodeFieldPermissionsFalse": True}},
        steps=[f"GET /api/api/workflow/list?schemaCode={wf['schemaCode']}", f"GET /api/api/workflow/get_draft?workflowCode={wc}", "diff against frozen baseline before any later repair"],
        readback={"api": "workflow/list ; workflow/get_draft", "expect": ["unchanged until an authorized write"]})

# ---- assemble matrix ----
group_counts = collections.Counter(c["group"] for c in cases)
matrix = {
    "schemaVersion": "1.0.0",
    "generatedAt": NOW,
    "agent": "a5-permissions",
    "taskId": "R3-A5",
    "round": "ROUND3-LAYOUT-FULL-CLOSURE",
    "deliverable": "APPLICATION_RUNTIME_TEST_MATRIX.json",
    "target": {"appCode": "hr_flow_mig_01", "namespace": "hrv1", "appId": "35c475854fac4559a39f899fe05347a2", "resourcePrefix": "mhr_", "models": MODEL_ORDER, "workflows": WF_ORDER},
    "evidenceBaseline": {
        "source": SOURCE_SNAP, "targetIr": TIR_PATH, "round3Readback": RB_PATH, "baselineManifest": MANIFEST_PATH,
        "note": "All test expectations derive from frozen source snapshot + target IR + round-3 readback; no live calls were made by a5.",
    },
    "statusPolicy": {
        "allowedStatuses": ["not_executed", "blocked_not_executed"],
        "allCasesStatus": "not_executed",
        "noPassClaim": True,
        "statement": "No case in this matrix has been executed. Every case is not_executed; none may be reported as pass/fail/runtime_verified until the lead runs it and records raw readback.",
        "evidenceToAttachPerCase": ["UTC timestamp", "account/session marker", "request method+URL (no tokens/cookies)", "HTTP status+errcode", "redacted response/readback", "record/workflow ids", "result pass|fail|blocked"],
    },
    "accounts": {
        "ceshi01": {"role": "originator for all 5 workflows in this matrix; approver in regular/transfer/resign/handover; lab group wq (cplab_exp_01 only)"},
        "ceshi02": {"role": "approver in all 5 workflows; lab group lab_normal (cplab_exp_01 only)"},
        "ceshi03": {"role": "approver in all 5 workflows; lab group lab_limited (cplab_exp_01 only)"},
        "admin": {"role": "read-only permission reads (get_apppackage/get_group/get-function-permission-detail)"},
        "isolation": "one isolated browser context per account (lab precedent Browser.createBrowserContext); never persist cookies/tokens/passwords",
    },
    "commonPreconditions": [
        "Permission baseline read first: PERM-PROBE-01..05 (current access unknown; do not assume).",
        "Workflow node field permissions: draft currently all-false (B-02) and buttonPermission.containerCode='lab_wf0_model' (B-03) - runtime form editing/approval may not be possible until those are corrected via a separately authorized workflow update+publish.",
        "Workflow initiation: visibleType=2 on all 5; initiation scope unread (B-04); lab precedent => 40009.",
        "All fixture data must be fictional (test accounts only; no real employees, real customers, real approvals or notifications).",
        "No writes to formal apps or global config. Runtime writes create test records only in hr_flow_mig_01.",
        "For every runtime case record: API path, HTTP status, errcode, objectId/workflowInstanceId/workItemId, and the readback used to judge pass/fail.",
    ],
    "knownBlockers": [
        {"id": "B-01", "text": "Target permission groups/membership unknown; accounts may see nothing."},
        {"id": "B-02", "text": "All workflow PARTICIPANT node propertyPermissions are visible=false/editable=false; subtable columns missing from node permission entries (regular 2, handover 6); subPropertyPermissions null."},
        {"id": "B-03", "text": "Stale buttonPermission.containerCode='lab_wf0_model' on all 5 workflow drafts."},
        {"id": "B-04", "text": "visibleType=2 initiation scope unread; lab precedent 40009."},
        {"id": "B-05", "text": "Source form-level permissions not collected; permission equivalence not claimable."},
    ],
    "readbackConventions": {
        "note": "Exact request parameter names for runtime form/load, submit, work counts are from prior lab evidence recorded in reports/WORKFLOW_RUNTIME_VERIFICATION.json; verify the exact shape on target before judging. Do not invent payload keys: base fixture bodies on target form/load responses.",
        "labObservedRuntimeOps": [
            "GET form/load (new form: workflowCode; approval: workflowInstanceId + workItemId)",
            "POST runtime/form/submit (formType=1 + workflowCode for workflow start; actionCode=agree agree=true for approval)",
            "GET runtime query/list (schemaCode, filters) -> data.totalElements / records",
            "GET get_work_count ; GET/search_workitems (pending/finished)",
            "GET list_reject_activities",
            "POST runtime/workflow/forward_workItem {participantors:[...], comment}",
            "POST runtime/workflow/adjust_workItem_participators {participantors:[...], comment}",
            "GET /api/api/runtime/workflow/revoke_workitem?workflowInstanceId=&activityCode=&workItemId=",
        ],
        "readbackApis": ["/api/api/app/bizsheet/get?schemaCode=<mc>&sheetCode=<mc>", "/api/api/app/bizproperty/list?schemaCode=<mc>&formCode=<mc>&sortType=", "/api/api/workflow/get_draft?workflowCode=<wc>", "/api/api/workflow/list?schemaCode=<mc>"],
    },
    "summary": {
        "totalCases": len(cases),
        "byGroup": dict(group_counts),
        "executed": 0,
        "passed": 0,
        "failed": 0,
        "notExecuted": len(cases),
        "rulesCovered": 128,
        "ruleKinds": dict(RULE_KIND_COUNTS),
        "formsCovered": 5,
        "workflowsCovered": 5,
        "subtablesCovered": 3,
        "duplicateNameBindingsCovered": {"描述": 4, "交接人": 6, "办理人": 2, "扣款金额": 3},
    },
    "coverage": {
        "forms": {mc: {"sourceForm": src_form(mc)["name"], "sourceFormId": src_form(mc)["sourceFormId"], "readback": {"topLevelDataControls": FORM_FACTS[mc]["topLevelDataControls"], "subtableCodes": FORM_FACTS[mc]["subtableCodes"], "subtableColumnCount": FORM_FACTS[mc]["subtableColumnCount"], "viewRows": FORM_FACTS[mc]["viewRows"]}} for mc in MODEL_ORDER},
        "workflows": {wc: {"workflowName": WF_FACTS[wc]["workflowName"], "schemaCode": WF_FACTS[wc]["schemaCode"], "workflowVersion": WF_FACTS[wc]["workflowVersion"], "published": WF_FACTS[wc]["published"], "visibleType": WF_FACTS[wc]["visibleType"], "activityCount": WF_FACTS[wc]["activityCount"], "ruleCount": WF_FACTS[wc]["ruleCount"], "approvalChain": [{"activityCode": a["activityCode"], "participant": a["participantCodes"], "approveExit": a["approveExit"]} for a in WF_FACTS[wc]["approvalChain"]], "allNodeFieldPermissionsFalse": WF_FACTS[wc]["allNodeFieldPermissionsFalse"], "staleButtonContainerCodes": WF_FACTS[wc]["staleButtonContainerCodes"]} for wc in WF_ORDER},
        "rules": {"total": 128, "byKind": dict(RULE_KIND_COUNTS), "byForm": {f["name"]: len(f.get("dataRules") or []) for f in SRC["forms"]}},
        "subtables": {mc: FORM_FACTS[mc]["subtableColumns"] for mc in FORM_ORDER if FORM_FACTS[mc]["subtableCodes"]} if False else {mc: {k: [c[1] for c in v] for k, v in FORM_FACTS[mc]["subtableColumns"].items()} for mc in ["mhr_regular", "mhr_handover"]},
    },
    "cases": cases,
}
# fix coverage key typo-safe: remove any impossible FORM_ORDER usage
jdump(matrix, "APPLICATION_RUNTIME_TEST_MATRIX.json")

print("wrote PERMISSION_BASELINE_GAP.json and APPLICATION_RUNTIME_TEST_MATRIX.json")
print("cases:", len(cases), dict(group_counts))
