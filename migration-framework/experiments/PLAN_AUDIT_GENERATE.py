# -*- coding: utf-8 -*-
"""Generate PLAN_VALIDATION.json and NEXT_EXECUTION_PLAN_v2_draft.* from the immutable v1 plan.

Read-only inputs:
  cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN.json  (v1, never written)
  cloudpivot-export/lab-automation/integration/live-state/*.json
  migration-framework/artifacts/runs/RUN-20261218-LIVE-REL/baseline.json(.state.json)

Writes only into migration-framework/experiments/.
"""
import copy, datetime, hashlib, json, os, re, sys
from pathlib import Path

ROOT = Path(r"D:\奥哲迁移\自动化")
INT = ROOT / "cloudpivot-export" / "lab-automation" / "integration"
OUT = ROOT / "migration-framework" / "experiments"
NEWSNAP = ROOT / "migration-framework" / "artifacts" / "runs" / "RUN-20261218-LIVE-REL"
sys.path.insert(0, str(ROOT / "cloudpivot-export" / "lab-automation" / "agents" / "06-automation"))
from tools import authorized_executor as ax

def sha_file(p):
    h = hashlib.sha256(); h.update(Path(p).read_bytes()); return h.hexdigest()

NOW = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
P1 = INT / "NEXT_EXECUTION_PLAN.json"
v1 = json.loads(P1.read_text(encoding="utf-8"))
v1_file_sha = sha_file(P1)
v1_sha = ax.canonical_plan_sha(v1)
assert v1_sha == v1["planSha256"], (v1_sha, v1["planSha256"])

oldstate = json.loads((INT / "next-execution" / "state-resource-keys.json").read_text(encoding="utf-8"))
newstate = json.loads((NEWSNAP / "baseline.json.state.json").read_text(encoding="utf-8"))
newbase = json.loads((NEWSNAP / "baseline.json").read_text(encoding="utf-8"))
newstate_obs = {"capturedAt": newstate.get("capturedAt"), "models": newstate.get("models"), "forms": newstate.get("forms"), "workflows": newstate.get("workflows"), "resourceKeysCount": len(newstate.get("resourceKeys", []))}

ops1 = v1["operations"]
byid1 = {o["id"]: o for o in ops1}

# ---------- blocked lists ----------
NUM_FIX = ["OP-F002", "OP-F008", "OP-F009", "OP-F014", "OP-F015", "OP-F020", "OP-F024"]
RADIO_FIX = ["OP-F004", "OP-F011", "OP-F017", "OP-F022"]
SUBTABLE_FIX = ["OP-F028"]
PROBEKEY_FIX = ["OP-S01", "OP-S02"]

# ---------- findings ----------
findings = [
 {"id":"F-PT-01","severity":"blocking","category":"propertyType","title":"Number/Radio 数据项 propertyType 名实不符（误用了 controlType）",
  "detail":"OP-F002/008/009/014/015/020/024 的 requestBody.propertyType=4（4 是 Logic/逻辑，不是 Number）；Number 控件 controlType=4 对应 propertyType=2。OP-F004/011/017/022 的 propertyType=5（5 是 StaffDeptMixed 混合选人，不是 Radio）；Radio 控件 controlType=5 对应 propertyType=12。OP-F028 子表内嵌 3 列同样错：lab_rel_bpl_amount / lab_rel_bpl_received 4→2，lab_rel_bpl_flag 5→12。",
  "evidence":["cloudpivot-export/batch1-result/analysis/control-creation-matrix.json（controls[].controlType→controls[].propertyType：Number=2, Radio=12, Logic=4, StaffDeptMixed=5）",
              "cloudpivot-export/lab-automation/agents/01-controls/control-creation-library.json（buckets: 4=Logic, 5=StaffDeptMixed）",
              "cloudpivot-export/batch1-result/inputs/control_catalog.json（dataItemType 映射）"],
  "affectedOperations": NUM_FIX + RADIO_FIX + SUBTABLE_FIX,
  "fix":"bizproperty/create 的 propertyType 按数据项类型改：7 个 Number→2、4 个 Radio→12、OP-F028 的 2 个 Number 子列→2、1 个 Radio 子列→12。注意 draftAttributesJson 控件 type 是 controlType，保持 4/5 不变。"},
 {"id":"F-KEY-01","severity":"blocking","category":"code_length","title":"S01/S02 的 16 个探针控件 key 超出数据项编码正则（≤28 字符）",
  "detail":"这些 key 被当作 dataItemName/控件编码使用（type 80/81/82/90），长度 29–50 字符。前端数据项编码校验为 /^[a-zA-Z][a-zA-Z0-9_]{0,27}$/（DataItemCodeError.regexp 文案：以字母开头不超过28个字符，仅支持字母、数字、下划线）。若写入时触发该校验，S01/S02 整个表单保存会被拒绝；即使不触发，也留下非法/不可绑定的 key。",
  "evidence":["cloudpivot-export/batch1-result/frontend-source/main.af392519.js @~602723 DataItemCodeError.regexp 文案（不超过28个字符）",
              "cloudpivot-export/batch1-result/frontend-source/hits/20156.091644cf.js @~25984 正则 /^[a-zA-Z][a-zA-Z0-9_]{0,27}$/",
              "本审计复算：S01 maxkeylen=34（6 个 >28），S02 maxkeylen=50（10 个 >28）"],
  "affectedOperations": PROBEKEY_FIX,
  "fix":"v2 草案对 16 个 key 做确定性短名重命名（最长 23，全部符合正则），同步改 draftViewJson 与所有断言/说明文字中的引用；语义与顺序不变。"},
 {"id":"F-READBACK-01","severity":"blocking_for_acceptance","category":"readback_assertions","title":"99 条 readback 的 expect 全为空数组，零机器可判断言",
  "detail":"plan.operations[].readback[*].expect 全部是 []，现有 authorized_executor.check_readback 只认 expect[] 里的 jsonPointer/equals/contains；也就是说执行器只判 HTTP 200，assertions 里的 expected 是散文，不会被任何程序复核。照原样执行无法用 readback 断言判定 propertyType/关联字段/statistics 是否正确。",
  "evidence":["本审计统计：52 ops / 99 readback entries / empty expect = 99",
              "cloudpivot-export/lab-automation/agents/06-automation/tools/authorized_executor.py check_readback()",
              "NEXT_EXECUTION_PLAN.json 各 op.readback[].expect"],
  "affectedOperations":"all",
  "fix":"不能直接执行验收；需为每个 readback 补 jsonPointer/equals 断言（或统一用独立 predicate 引擎对整份 bizsheet/get、bizproperty/list 做模式匹配）。在补全前任何 'passed' 都只能算 HTTP 成功，不是 save_verified。"},
 {"id":"F-LIVE-01","severity":"needs_live_refresh","category":"live_state","title":"计划内嵌快照为 12:39:41Z；现仅有 15:09:06Z 新快照且 state 资源键命名不同",
  "detail":"v1 currentState 指向 12:39:41.718Z（本地 20:39）的 cplab_exp_01-readonly JSON。已有新 baseline：migration-framework/artifacts/runs/RUN-20261218-LIVE-REL/baseline.json，capturedAt 2026-12-18T15:09:06.405691Z（本地 23:09）。两者状态一致：models=['lab_b1_missing'], forms=['lab_b1_missing'], workflows=[]，无 lab_rel_*、无 lab_wf0_model。但新 state 把子表内嵌字段资源键从 field:lab_f_sheet.<child> 改成 field:lab_b1_missing.<child>；旧 state-resource-keys.json（20:39）不能直接用于冲突检查。且快照不是写锁：执行前必须重新 GET 产生最新 state。",
  "evidence":["cloudpivot-export/lab-automation/integration/live-state/cplab_exp_01-readonly-2026-12-18T12-39-41_718Z.json",
              "migration-framework/artifacts/runs/RUN-20261218-LIVE-REL/baseline.json (capturedAt=2026-12-18T15:09:06.405691Z)",
              "migration-framework/artifacts/runs/RUN-20261218-LIVE-REL/baseline.json.state.json",
              "migration-framework/src/eteams_to_cloudpivot/executors/live_snapshot.py resource_keys()"],
  "affectedOperations":"all (conflictCheck)",
  "fix":"写前必须再 capture 一次 state（至少 app/trees/get_all/bizproperty/list/bizsheet/list/workflow/list），确认 models 仍只有 lab_b1_missing、workflows=[]；用新 snapshot 而非旧 state-resource-keys.json。若发现任何 lab_rel_*/lab_wf0_* 已存在 → 停并标 blocked。"},
 {"id":"F-90-01","severity":"needs_fix","category":"query_display","title":"90 查询控件的 listCode 是猜的（=模型 code），查询显示列未落实",
  "detail":"4 个 90 baseline（lab_rel_c_q_pay_main / bpay_sub / invoice_main / refund_cand）的 options.listCode 都写 = schemaCode。设计报告自己把默认 listCode 与查询显示列列为 GAP-07（无视图写 API，默认视图 code 从未读回确认）。90 无 showField 属性（20156 JS），查询显示列取决于 listCode 指向的 list/query 的列配置；当前没有回读列配置的步骤。因此即使保存成功，也不能声称 eteams 六列显示已实现。",
  "evidence":["agents/07-relation-experiment/report.md §5.2 / §6 GAP-07",
              "NEXT_EXECUTION_PLAN.json OP-S01/S02 90 baseline options.listCode",
              "20156.091644cf.js（90 无 showField 属性）"],
  "affectedOperations": ["OP-S01","OP-S02"],
  "fix":"执行前先只读确认每个新模型的默认 list/query code（若无则 90 的 listCode 结果不可预期，需降级为探索）；不得宣称显示列已覆盖。"},
 {"id":"F-SUBPATH-01","severity":"needs_fix","category":"subtable_reference","title":"90 子表关联列 fieldCode 用裸码 lab_rel_bpl_contract，与子列 schemaCode=lab_rel_bp_lines 不一致",
  "detail":"OP-F028 的 subSchema.properties 子列 schemaCode=lab_rel_bp_lines（与 Batch1 lab_f_sheet 子列 schemaCode=lab_f_sheet 一致），而 OP-S01 lab_rel_c_q_bpay_sub 的 fieldCode 只写裸码 lab_rel_bpl_contract；S01 另有 lab_rel_v90_fieldCode_subpathprobe 写 'lab_rel_bp_lines.lab_rel_bpl_contract'。设计报告 GAP-06 已说 90 fieldCode 设计器过滤只看顶层数据项，子表列可能不可选，裸码 vs 路径哪个可被保存/求值未验证。",
  "evidence":["agents/07-relation-experiment/report.md §5.10 GAP-06",
              "migration-framework/artifacts/runs/RUN-20261218-LIVE-REL/baseline.json snapshot properties.lab_b1_missing[lab_f_sheet].subSchema.properties[].schemaCode=lab_f_sheet",
              "NEXT_EXECUTION_PLAN.json OP-S01 draftAttributesJson.lab_rel_c_q_bpay_sub.options.fieldCode"],
  "affectedOperations": ["OP-S01"],
  "fix":"C2 子表 90 属 needs_live_refresh/unresolved；不要把裸码 baseline 当既定成功断言。建议以路径型 fieldCode 优先探针，保存后必须回读 fieldCode 与保存结果；失败即 C2 降为 needs_dependency，不动其他 C1/C3/C4 断言。"},
 {"id":"F-WF0-01","severity":"needs_fix","category":"WF0_isolation","title":"WF0 挂在已有 lab_b1_missing 上，不是独立模型",
  "detail":"WF0-CREATE requestBody.schemaCode=lab_b1_missing，readback workflow/list?schemaCode=lab_b1_missing。这会把最小流程绑到 Batch1 样本模型上（污染 Batch1 的已验收对象，且无法在只看 lab_rel_* 时独立归因）。另 WF0-CREATE dependsOn OP-S16，把一个无关的 REL-2 状态序列变成 WF0 的前置。",
  "evidence":["NEXT_EXECUTION_PLAN.json WF0-CREATE.requestBody.schemaCode / dependsOn",
              "migration-framework/artifacts/runs/RUN-20261218-LIVE-REL/baseline.json.state.json models=['lab_b1_missing'], workflows=[]"],
  "affectedOperations": ["WF0-CREATE","WF0-UPDATE"],
  "fix":"v2 增加 OP-WF0-MODEL 新建独立模型 lab_wf0_model（同 Batch1 成功 model create body），WF0-CREATE 改 schemaCode=lab_wf0_model、dependsOn=[OP-WF0-MODEL]；WF0-UPDATE template 及断言中 schemaCode 一并改 lab_wf0_model。"},
 {"id":"F-WF0-02","severity":"needs_fix","category":"WF0_real_construction","title":"WF0-UPDATE 仍是 45KB 模板+8 占位符的候选构造，含 'null' 字符串和无关配置",
  "detail":"模板是 phase3 get_draft 结构改造（3 节点/2 连线），确认了 schemaCode/workflowName/workflowCode；但 appGroupName/i18nAppGroupName/shortCode 值为字符串 'null'（不是 JSON null），来自原样本；还带 exceptionNotify/todoNotify/circulateNotify/endNotify/cancelNotify/deleteNotify/startSubInstanceNotify/allWorkflowNotifyConfig、urgencyConfig、originateActivity 等与最小流程无关配置（可能沿用原 workflow 的设置）。这是候选而不是已验证的真实构造；update 的请求体完整接受性仍未被任何保存证明（Agent08 原判 needs_dependency）。",
  "evidence":["agents/08-api-discovery/WF-0.md",
              "agents/08-api-discovery/report.md §一 (workflow/update 请求体未确认→后续 chunk 95383 setWorkflowDataForAjax 静态补强)",
              "NEXT_EXECUTION_PLAN.json WF0-UPDATE.requestBodyHydration.template"],
  "affectedOperations": ["WF0-UPDATE"],
  "fix":"执行前把 public check 静态字段（字符串 null）改为 JSON null 或按最新 get_draft 实测原文；明确即使 HTTP 200 也只能算候选保存，不可宣称流程可发起。建议先只读 get_draft 确认默认 workflow 的实际初值后再生成 body；把 8 占位符的替换结果先打印人工确认。"},
 {"id":"F-HYDRATE-01","severity":"major","category":"hydration_extra_config","title":"bizsheet/update hydration 每次强制覆盖 draftActionsJson/draftHtmlJson='[]'，可能清空无关配置",
  "detail":"S01–S16 的 requestBodyHydration.overrides 固定 4 键：draftAttributesJson/draftViewJson/draftActionsJson/draftHtmlJson；后两者无条件设为 '[]'。若新建默认表单带有动作/HTML，或在两条保存之间被外部改动，这两项会被覆盖。同样，整份 GET data 作为 POST body，draftSchemaOptionsJson、publishedViewJson 等并不属于本次改动，也被原样回传（详见 F-OVERWRITE-01）。",
  "evidence":["NEXT_EXECUTION_PLAN.json requestBodyHydration.overrides 键与值",
              "Batch1 request-form-update.json（draftActionsJson/draftHtmlJson 原本均为 []）"],
  "affectedOperations": "OP-S01..OP-S16",
  "fix":"写前读回原值；仅当原值为空数组/空字符串时才覆盖为 []，否则不覆盖并停止；给 4 个 override 增加 before/after 证据。把 hydration 限定为必须改动的键。"},
 {"id":"F-OVERWRITE-01","severity":"major","category":"full_save_overwrite","title":"全量保存（GET 整个 data 对象回传）无并发控制；可能覆盖外部修改",
  "detail":"S01–S16 都是 GET /bizsheet/get 得到整个 data，再替换 4 键后 POST /bizsheet/update。GET 与 POST 之间有 TOCTOU 窗口：如果另一个 agent / 页面/自动保存改动了同一表单，则后写者会用旧快照覆盖。plan 没有记录 baseline 的 modifiedTime/哈希或写前二次 GET 一致性检查。S06–S16 又是同一 lab_rel_bpay 表单连续 11 次全量覆盖保存（每次靠上一状态成功回读才继续），中间失败会留下半途状态。",
  "evidence":["NEXT_EXECUTION_PLAN.json OP-S06..S16 requestBodyHydration.instructions（以最新 GET data 完整对象为 POST body）",
              "authorized_executor.py hydrate_request_body() / hydrate()（data + overrides merge，无并发检查）"],
  "affectedOperations": "OP-S01..OP-S16",
  "fix":"每次写前立刻 GET，记 modifiedTime+sha256；确认等于上一状态回读快照才 POST（乐观锁）。若不一致 → stop_and_preserve（禁止重试覆盖）。S06–S16 每次成功回读后都要记录 stateHash 与 expectedDiff 实测。"},
 {"id":"F-IDEMP-01","severity":"major","category":"idempotency_duplicate","title":"create 类操作非幂等，只靠 conflictCheck 一次；子表 6 子列无冲突键；失败重试可能重码/重复",
  "detail":"bizproperty/create、bizmodels/create、workflow/create 都没有服务端幂等键。现有 conflictCheck 只有单 key（子表 OP-F028 只查 field:lab_rel_bpay.lab_rel_bp_lines，6 个子列没有冲突键）。若 HTTP 超时但服务端已创建，执行器若重跑同 op 会造出重码或重复；preflight 的 'created' 集只存在于一次调用内。",
  "evidence":["NEXT_EXECUTION_PLAN.json conflictCheck（OP-F028 仅 1 key；6 子列无 key）",
              "authorized_executor.resource_conflicts() created 仅内存 in-call",
              "已存在同名冲突/重复码错误码证据：数据项编码唯一"],
  "affectedOperations": "OP-M01..05, OP-F001..F029, WF0-CREATE, OP-WF0-MODEL",
  "fix":"每个 create 前先 GET 存在性（按 code），存在且与预期一致→视为已完成；存在但不等→停；不存在才写。失败后先只读确认再决定是否继续，禁止盲重试。给 OP-F028 增加 6 子列的 additionalConflictChecks。ledger 用 (opId, idempotencyKey, requestSha) 做去重。"},
 {"id":"F-RUNTIME-01","severity":"major","category":"runtime_assertions","title":"运行时断言（20 条）不能在本次写批里验证；不得以保存回读冒充 runtime_verified",
  "detail":"acceptance matrix 有 runtime 类断言（关联查询有多条匹配、子表统计求值、只读联动等），v1 的 operations 没有任何 publish/产生业务数据步骤，也没有 runtime check。计划状态标 not_verified 是正确的。任何执行结果只能支持 config readback / save 类结论；运行时需另行授权（发布、业务数据测试）。",
  "evidence":["agents/07-relation-experiment/report.md §8 / §9 GAP-15：runtime 20 条 not_verified",
              "NEXT_EXECUTION_PLAN.json 各 op.validationStatus='not_verified'"],
  "affectedOperations": "all",
  "fix":"v2 明确 runtime_verified=not_verified/out_of_scope，不把 save 成功叫 runtime_verified；后续需单独授权发布与测试数据。"},
 {"id":"F-FAKE-01","severity":"info","category":"authorization_fake_transport","title":"现有 'preflightWithShapeValid=true' 用的是内存 fake authorization，不是授权",
  "detail":"integration/NEXT_EXECUTION_PLAN_VALIDATION.json 的 preflightWithShapeValid 由 check_next_plan.py 内存构造 {'confirmed':True,...}，未落盘、未调用网络。它只证明 plan 形貌和 fake 授权下的 gate 可过。不得当成用户授权证据；本轮审计也只读本地文件，未调用平台。",
  "evidence":["integration/NEXT_EXECUTION_PLAN_VALIDATION.json note 字段",
              "integration/check_next_plan.py: fake={'confirmed':True,...}",
              "authorized_executor.gate() 要求 confirmed is True + appCode + approvedPlanSha256 + approvedOperationIds"],
  "affectedOperations": "all",
  "fix":"授权记录必须绑定 v2 planSha256 和完整 allowedOperationIds；执行器只能从真实授权文件读 approvedPlanSha256。本审计产物全部 executed=false、validationOnly=true。"},
 {"id":"F-DIFF-01","severity":"minor","category":"expected_diff_missing","title":"S06–S16 notes 提到 expectedDiff，但 operation 里没有 expectedDiff 字段；且无机器可读的差分预期",
  "detail":"11 个状态 op 的 notes 说『见 expectedDiff』，实际 object 没有该键。人工复算（对 draftAttributesJson 归一化 diff）确认：S03→S06 到 S15→S16 每步恰好 1 条路径变化，与 assertions.expected 描述一致；但程序读不到该预期。",
  "evidence":["本审计复算：每个 S06–S16 与上一状态 draftAttributesJson 扁平 diff = 1 条路径",
              "NEXT_EXECUTION_PLAN.json OP-S06..S16 无 expectedDiff 键"],
  "affectedOperations": ["OP-S06","OP-S07","OP-S08","OP-S09","OP-S10","OP-S11","OP-S12","OP-S13","OP-S14","OP-S15","OP-S16"],
  "fix":"v2 给每个 op 加 machine.json expectedDiff {jsonPointer, from, to}；由独立 diff 断言复核（1 条且为该路径）。"},
]

# ---------- per-op audit records ----------
def op_record(o):
    oid = o["id"]
    issues = []
    if oid in NUM_FIX or oid in RADIO_FIX or oid in SUBTABLE_FIX: issues.append("F-PT-01")
    if oid in PROBEKEY_FIX: issues.append("F-KEY-01")
    if oid in PROBEKEY_FIX or oid in ("OP-F028",): issues.append("F-READBACK-01")
    if oid.startswith("OP-S01") or oid == "OP-S02": issues.append("F-90-01")
    if oid == "OP-S01": issues.append("F-SUBPATH-01")
    if oid.startswith("WF0"): issues += ["F-WF0-01","F-WF0-02"]
    if oid.startswith("OP-S") : issues += ["F-HYDRATE-01","F-OVERWRITE-01"]
    return

for a in findings:
    a.setdefault("status","open")
    if a["severity"].startswith("blocking"):
        a["status"]="open_blocking"

# build conflict / deps maps
depblock = {}
direct_block = set(NUM_FIX+RADIO_FIX+SUBTABLE_FIX+PROBEKEY_FIX)
# propagate blocked by dependency
blocked = set(direct_block)
changed=True
while changed:
    changed=False
    for o in ops1:
        if o["id"] in blocked: continue
        if any(d in blocked for d in o.get("dependsOn",[])):
            blocked.add(o["id"]); changed=True

# WF0 is needs_fix, so override the propagated blocked for WF0 group? keep conclusion needs_fix
# compute dependency-blocked exclusive list
blocked_not_wf0 = blocked - {"WF0-CREATE","WF0-UPDATE"}

records=[]
for o in ops1:
    oid=o["id"]
    issues=[]
    if oid in NUM_FIX or oid in RADIO_FIX or oid in SUBTABLE_FIX: issues.append("F-PT-01")
    if oid in PROBEKEY_FIX: issues.append("F-KEY-01")
    if oid in PROBEKEY_FIX or oid == "OP-F028": issues.append("F-READBACK-01")
    if oid in ("OP-S01","OP-S02"): issues.append("F-90-01")
    if oid == "OP-S01": issues.append("F-SUBPATH-01")
    if oid.startswith("WF0"): issues += ["F-WF0-01","F-WF0-02"]
    if oid.startswith("OP-S"): issues += ["F-HYDRATE-01","F-OVERWRITE-01"]
    if oid in ("OP-S01","OP-S02"): pass
    if oid.startswith("OP-S") or oid in ("WF0-CREATE","WF0-UPDATE"): pass
    if oid in direct_block or oid in blocked: issues.append("F-LIVE-01")
    if oid in ("OP-S01","OP-S02") or oid.startswith("OP-F"): pass
    if oid in diffs if False else False: pass
    if oid in direct_block: concl="blocked"
    elif oid in blocked and oid not in ("WF0-CREATE","WF0-UPDATE"): concl="blocked"
    elif oid in ("WF0-CREATE","WF0-UPDATE"): concl="needs_fix"
    else: concl="pass"
    # specific checks
    checks=[]
    if oid.startswith("OP-F"):
        rb=o.get("requestBody") or {}
        pt=rb.get("propertyType")
        check={"check":"propertyType_legal","result":"pass" if oid not in NUM_FIX+RADIO_FIX+SUBTABLE_FIX else "fail","detail":"propertyType=%s"%pt,"evidence":"control-creation-matrix.json"}
        checks.append(check)
        if rb.get("code"): checks.append({"check":"code_regex_and_length","result":"pass" if len(rb.get("code",""))<=28 and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,27}", rb.get("code","")) else "fail","detail":"len=%d code=%s"%(len(rb.get("code","")),rb.get("code")), "evidence":"20156.091644cf.js@25984"})
    if oid in ("OP-S01","OP-S02"):
        da=json.loads(o["requestBodyHydration"]["overrides"]["draftAttributesJson"])
        longs=[{"key":k,"len":len(k)} for k in da if len(k)>28]
        checks.append({"check":"draft_control_key_code_length","result":"fail" if longs else "pass","detail":"%d/%d keys >28 chars"%(len(longs),len(da)),"examples":longs[:5]})
    if oid.startswith("OP-S") or oid.startswith("WF0"):
        checks.append({"check":"readback_has_machine_predicates","result":"fail","detail":"readback[].expect empty","evidence":"authorized_executor.check_readback"})
    rec={"id":oid,"title":o.get("title",""),"kind":o.get("kind",""),"conclusion":concl,
         "localChecks":checks,"issues":issues,
         "blockedBy":sorted(d for d in o.get("dependsOn",[]) if d in blocked),
         "evidence":[e for e in (o.get("evidence") or [])][:6],
         "liveRefreshRequired": True,
         "note": ""}
    if concl=="blocked" and oid not in direct_block: rec["note"]="上游 blocked 传递（依赖未修）。修好上游后可执行。"
    records.append(rec)

# summary verification numbers
summary_counts={}
for r in records: summary_counts[r["conclusion"]]=summary_counts.get(r["conclusion"],0)+1
rb_total=sum(len(o.get("readback",[])) for o in ops1); rb_empty=sum(1 for o in ops1 for x in o.get("readback",[]) if not x.get("expect"))
assertion_types={}
for o in ops1:
    for a in o.get("assertions",[]):
        t=a.get("checkType","<none>"); assertion_types[t]=assertion_types.get(t,0)+1

# ---------- validation json ----------
validation={
 "schemaVersion":"1.0.0","kind":"independent_plan_audit","generatedAt":NOW,
 "auditor":"plan-audit (subagent)","validationOnly":True,"executed":False,"networkCalls":0,
 "verdict":"blocked_as_is__v2_draft_ready_for_authorization_review",
 "executableAsIs":False,"executableAfterV2Fixes":"conditionally: requires fresh live refresh + machine readback assertions (still open)",
 "scope":{"appCode":"cplab_exp_01","originalOperationCount":len(ops1),
          "originalPlanId":v1["planId"],"originalPlanSha256":v1_sha,"originalPlanFileSha256":v1_file_sha,
          "originalPlanUnchanged":True,"writeDomain":"migration-framework/experiments/ only"},
 "inputs":{
   "originalPlan":{"path":"cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN.json","fileSha256":v1_file_sha,"planSha256":v1_sha},
   "origValidation":{"path":"cloudpivot-export/lab-automation/integration/NEXT_EXECUTION_PLAN_VALIDATION.json","fileSha256":sha_file(INT/"NEXT_EXECUTION_PLAN_VALIDATION.json")},
   "oldState":{"path":"cloudpivot-export/lab-automation/integration/next-execution/state-resource-keys.json","capturedAt":oldstate.get("capturedAt"),"fileSha256":sha_file(INT/"next-execution"/"state-resource-keys.json")},
   "newState":{"path":"migration-framework/artifacts/runs/RUN-20261218-LIVE-REL/baseline.json.state.json","capturedAt":newstate.get("capturedAt"),"fileSha256":sha_file(NEWSNAP/"baseline.json.state.json")},
   "newSnapshot":{"path":"migration-framework/artifacts/runs/RUN-20261218-LIVE-REL/baseline.json","capturedAt":newbase.get("capturedAt"),"fileSha256":sha_file(NEWSNAP/"baseline.json")},
   "controlCreationLibrary":"cloudpivot-export/lab-automation/agents/01-controls/control-creation-library.json",
   "controlCreationMatrix":"cloudpivot-export/batch1-result/analysis/control-creation-matrix.json",
   "mainJs":"cloudpivot-export/batch1-result/frontend-source/main.af392519.js",
   "chunk20156":"cloudpivot-export/batch1-result/frontend-source/hits/20156.091644cf.js",
   "agent07Report":"cloudpivot-export/lab-automation/agents/07-relation-experiment/report.md",
   "agent08Report":"cloudpivot-export/lab-automation/agents/08-api-discovery/report.md"
 },
 "summary":{"summaryCounts":summary_counts,"findingsCount":len(findings),
   "blockingFindings":sum(1 for f in findings if f["severity"].startswith("blocking")),
   "blockingOperationIds":sorted(direct_block),
   "allBlockedOrNeedsFix":[r["id"] for r in records if r["conclusion"]!="pass"],
   "readbackEntries":rb_total,"readbackEntriesWithEmptyExpect":rb_empty,
   "assertionCheckTypes":assertion_types,
   "overlongProbeKeyCount": sum(1 for sid in ("OP-S01","OP-S02") for k in json.loads(byid1[sid]["requestBodyHydration"]["overrides"]["draftAttributesJson"]) if len(k)>28),
   "invariants":{"sha256FileEqualsStoredPlanSha":v1_sha==v1["planSha256"],"originalFileSha":v1_file_sha}},
 "liveState":{
   "oldSnapshot":{"capturedAt":oldstate.get("capturedAt"),"models":oldstate.get("models"),"forms":oldstate.get("forms")},
   "newSnapshot":newstate_obs,
   "verdict":"unchanged_models_forms_workflows; snapshot requires pre-write refresh",
   "newStateResourceKeyNote":"new state puts subtable children under field:lab_b1_missing.<child>; old state used field:lab_f_sheet.<child>. Do not use old state for conflictCheck.",
   "needs_live_refresh_operations":"all 52 before execution (conflictCheck + listCode discovery); see op.liveRefreshRequired=true",
   "canProceedAfterRefresh":True,
   "refreshMustCaptureAtLeast":["apppackage/get","apppackage/trees?expandAll=true","bizmodels/get_all","bizproperty/list","bizsheet/list","workflow/list"]
 },
 "findings":findings,
 "operations":records,
 "remediationPlan":[
   {"order":1,"change":"F-PT-01","affected":NUM_FIX+RADIO_FIX+SUBTABLE_FIX,"type":"mandatory blocking fix","how":"v2 draft already sets Number propertyType 2 and Radio propertyType 12 (top-level and subtable child)."},
   {"order":2,"change":"F-KEY-01","affected":PROBEKEY_FIX,"type":"mandatory blocking fix","how":"v2 draft renames 16 long probe keys, all <=28 valid codes."},
   {"order":3,"change":"F-LIVE-01","affected":"all","type":"mandatory preflight","how":"re-capture state immediately before execution; do not trust 15:09:06Z snapshot as lock."},
   {"order":4,"change":"F-READBACK-01","affected":"all","type":"mandatory acceptance fix","how":"add jsonPointer/equals predicates; empty expect cannot validate results."},
   {"order":5,"change":"F-90-01 / F-SUBPATH-01","affected":["OP-S01","OP-S02"],"type":"read-only confirm before save","how":"confirm default listCode and subtable fieldCode path; C2 baseline conditionally blocked."},
   {"order":6,"change":"F-WF0-01 / F-WF0-02","affected":["OP-WF0-MODEL","WF0-CREATE","WF0-UPDATE"],"type":"fix in v2 draft","how":"independent lab_wf0_model; template cleanup and readback still required."},
   {"order":7,"change":"F-OVERWRITE-01 / F-HYDRATE-01 / F-IDEMP-01 / F-DIFF-01","affected":"all S/create ops","type":"mandatory guard","how":"optimistic concurrency + own-value checks; no blind retry; add expectedDiff."}
 ],
 "whatV2DraftFixes":["F-PT-01","F-KEY-01","F-WF0-01","F-DIFF-01 (expectedDiff added)"],
 "whatV2DraftDoesNotFix":["F-READBACK-01","F-90-01","F-SUBPATH-01","F-WF0-02","F-HYDRATE-01","F-OVERWRITE-01","F-IDEMP-01","F-RUNTIME-01"],
 "artifacts":{
   "v2Draft":"migration-framework/experiments/NEXT_EXECUTION_PLAN_v2_draft.json",
   "v2DraftMd":"migration-framework/experiments/NEXT_EXECUTION_PLAN_v2_draft.md",
   "summaryMd":"migration-framework/experiments/PLAN_AUDIT_REPORT.md",
   "findings":"migration-framework/experiments/PLAN_AUDIT_FINDINGS.json",
   "generator":"migration-framework/experiments/PLAN_AUDIT_GENERATE.py"
 },
 "repro":{"command":"python migration-framework/experiments/PLAN_AUDIT_GENERATE.py","expectedCounts":{"operations":52,"readbackEntries":99,"readbackEmptyExpect":99,"overlongProbeKeys":16}}
}

# ---------- build v2 draft ----------
v2=copy.deepcopy(v1)
# CP1 property types
pt_after={}
for oid in NUM_FIX:
    r=v2["operations"][[x["id"] for x in v2["operations"]].index(oid)]["requestBody"]; pt_after[oid]=r["propertyType"]; r["propertyType"]=2
for oid in RADIO_FIX:
    r=v2["operations"][[x["id"] for x in v2["operations"]].index(oid)]["requestBody"]; pt_after[oid]=r["propertyType"]; r["propertyType"]=12
for o in v2["operations"]:
    if o["id"]=="OP-F028":
        for c in o["requestBody"]["subSchema"]["properties"]:
            if c["code"] in ("lab_rel_bpl_amount","lab_rel_bpl_received"): c["propertyType"]=2
            if c["code"]=="lab_rel_bpl_flag": c["propertyType"]=12

# CP2 rename long probe keys
rename={
"lab_rel_v90_listDisplayMode_tabs":"lab_rel_p90_ldm_tabs",
"lab_rel_v90_readonlyFormula_true":"lab_rel_p90_ro_true",
"lab_rel_v90_isAllowAdd_true":"lab_rel_p90_allow_true",
"lab_rel_v90_addByExtendLink_true":"lab_rel_p90_ext_true",
"lab_rel_v90_fieldCode_81probe":"lab_rel_p90_fc81probe",
"lab_rel_v90_fieldCode_subpathprobe":"lab_rel_p90_fcpathprobe",
"lab_rel_v90_listCode_emptyprobe":"lab_rel_p90_lcemptyprobe",
"lab_rel_v80_showField_array":"lab_rel_p80_showarr",
"lab_rel_v80_linkMode_false":"lab_rel_p80_linkfalse",
"lab_rel_v80_selectMode_array":"lab_rel_p80_selarr",
"lab_rel_v80_displayField_lab_rel_c_no":"lab_rel_p80_df_cno",
"lab_rel_v80_relativePropertyMatchCode_lab_rel_c_no":"lab_rel_p80_rpm_cno",
"lab_rel_v80_isAuthorize_false":"lab_rel_p80_authfalse",
"lab_rel_v80_treeStartFromRoot_false":"lab_rel_p80_treefalse",
"lab_rel_v80_readonlyFormula_true":"lab_rel_p80_ro_true",
"lab_rel_v81_showField_array":"lab_rel_p81_showarr",
"lab_rel_v81_linkMode_false":"lab_rel_p81_linkfalse",
"lab_rel_v81_selectMode_array":"lab_rel_p81_selarr",
"lab_rel_v81_displayField_lab_rel_c_no":"lab_rel_p81_df_cno",
"lab_rel_v81_relativePropertyMatchCode_lab_rel_c_no":"lab_rel_p81_rpm_cno",
"lab_rel_v81_readonlyFormula_true":"lab_rel_p81_ro_true",
"lab_rel_v82_virtualField_false":"lab_rel_p82_vf_false",
"lab_rel_v82_referenceField_lab_rel_c_amount":"lab_rel_p82_rf_amount",
}
# only the overlong ones were listed in rename above except some short ones (filter to actual needed)
for sid in ("OP-S01","OP-S02"):
    o=next(x for x in v2["operations"] if x["id"]==sid)
    ov=o["requestBodyHydration"]["overrides"]
    da=json.loads(ov["draftAttributesJson"]); dv=json.loads(ov["draftViewJson"])
    for k in list(da):
        if len(k)>28:
            assert k in rename, k
            nk=rename[k]; assert len(nk)<=28 and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,27}", nk), (nk,len(nk))
    # apply via text replacement on the JSON strings (keys + any embedded refs)
    for old,new in rename.items():
        ov["draftAttributesJson"]=ov["draftAttributesJson"].replace(old,new)
        ov["draftViewJson"]=ov["draftViewJson"].replace(old,new)
# replace everywhere in text fields for renamed identifiers
def strwalk(v, f):
    if isinstance(v,str): return f(v)
    if isinstance(v,list): return [strwalk(x,f) for x in v]
    if isinstance(v,dict): return {k:strwalk(x,f) for k,x in v.items()}
    return v
for o in v2["operations"]:
    if o["id"] in ("OP-S01","OP-S02"):
        o2=strwalk(o, lambda s: s)
        # global textual replace on assert text including old names
        o["assertions"]=strwalk(o["assertions"], lambda s: _replace_all(s,rename) if False else s)
# simpler: json dumps string replace entire v2 for the 16 names
s2=json.dumps(v2,ensure_ascii=False)
for old,new in rename.items(): s2=s2.replace(old,new)
v2=json.loads(s2)
# verify no key >28 in draft attrs
for sid in ("OP-S01","OP-S02"):
    o=next(x for x in v2["operations"] if x["id"]==sid); da=json.loads(o["requestBodyHydration"]["overrides"]["draftAttributesJson"]); assert max(map(len,da))<=28

# CP3 expectedDiff for S06-S16
diffs={
"OP-S06":("/lab_rel_bp_lines/statistics/0/options/statisticMode","sum","avg"),
"OP-S07":("/lab_rel_bp_lines/statistics/0/options/statisticMode","avg","min"),
"OP-S08":("/lab_rel_bp_lines/statistics/0/options/statisticMode","min","max"),
"OP-S09":("/lab_rel_bp_lines/statistics/0/options/statisticMode","max","none"),
"OP-S10":("/lab_rel_bp_lines/statistics/0/options/statisticMode","none","sum"),
"OP-S11":("/lab_rel_bp_lines/statistics/0/options/format","integer","tenths"),
"OP-S12":("/lab_rel_bp_lines/options/showTotal",True,False),
"OP-S13":("/lab_rel_bp_lines/options/rows",2,5),
"OP-S14":("/lab_rel_bp_lines/options/editable",True,False),
"OP-S15":("/lab_rel_bp_lines/options/mobileDisplayMode","page","table"),
"OP-S16":("/lab_rel_bp_lines/options/mobileSheetHidden",False,True),
}
for o in v2["operations"]:
    if o["id"] in diffs:
        p,fr,to=diffs[o["id"]]
        o["expectedDiff"]={"jsonPointer":p,"from":fr,"to":to,"semantics":"single-variable change vs previous op; compare parsed draftAttributesJson"}

# CP4 WF0 independent model
wfmodel={
 "id":"OP-WF0-MODEL","experimentId":"WF-0-00","batchId":"WF-0","sourcePlanId":"PLAN-AUDIT-FIX-WF0-INDEPENDENT",
 "title":"创建 WF0 独立模型 lab_wf0_model（不再挂在 Batch1 lab_b1_missing 上）",
 "kind":"write.model.create","api":"/api/api/app/bizmodels/create","method":"POST",
 "targetResourceCode":"model:lab_wf0_model","dependsOn":[],
 "plannedRequestCount":1,
 "readback":[
   {"api":"/api/api/app/apppackage/trees?appCode=cplab_exp_01&expandAll=true","method":"GET","expect":[]},
   {"api":"/api/api/app/bizmodels/get_all?schemaCode=lab_wf0_model","method":"GET","expect":[]},
   {"api":"/api/api/app/bizsheet/list?schemaCode=lab_wf0_model","method":"GET","expect":[]}],
 "assertions":[{"id":"AC-WF0-MODEL-01","statement":"lab_wf0_model 模型创建成功且位于默认分组 4942b04ec19847189c929bd956adece4","expected":"apppackage/trees 含 lab_wf0_model BizModel；bizmodels/get_all?schemaCode=lab_wf0_model 返回 code=lab_wf0_model","checkType":"readback"}],
 "acceptanceAssertionIds":["AC-WF0-MODEL-01"],"onFailure":"stop_and_preserve","validationStatus":"not_verified","designStatus":"designed_not_executed",
 "bodyConfidence":"exact_from_batch1_observed_create_body","requestBodyStatus":"complete_candidate",
 "evidence":["cloudpivot-export/batch1-result/batch1/round1-responses/01-model-create.json"],
 "notes":"v2 audit fix F-WF0-01: dedicated model for WF0 isolation; replaces the v1 coupling to lab_b1_missing.",
 "requestBody":{"appCode":"cplab_exp_01","name":"LAB_WF0_独立模型","parentId":"4942b04ec19847189c929bd956adece4","bizSchemaCode":"lab_wf0_model","icon":"h-icon-all-yingyong","name_i18n":"{\"zh\":\"LAB_WF0_独立模型\"}","pcAble":False,"mobileAble":False,"options":"{\"statisticEnabled\":false}","inheritedSchemaCode":""},
 "plannedHydrationReadCalls":0,"requestBodyCompleteness":"literal complete candidate JSON body","plannedHttpCallTotal":4,
 "conflictCheck":{"key":"model:lab_wf0_model","expect":"absent"},"experimentIds":["WF-0-00"],"sourceStepId":"WF-0-00"}

# insert after OP-M05 (index 5 to 5? find OP-M05)
idx=[x["id"] for x in v2["operations"]].index("OP-M05")
v2["operations"].insert(idx+1,wfmodel)

for o in v2["operations"]:
    if o["id"]=="WF0-CREATE":
        o["requestBody"]["schemaCode"]="lab_wf0_model"
        o["dependsOn"]=["OP-WF0-MODEL"]
        o["readback"][0]["api"]="/api/api/workflow/list?schemaCode=lab_wf0_model"
        o["notes"]="v2: 独立模型 lab_wf0_model（F-WF0-01）；不再依赖 OP-S16。"
        for a in o["assertions"]:
            a["statement"]=a["statement"].replace("lab_b1_missing","lab_wf0_model")
            a["expected"]=a.get("expected","").replace("lab_b1_missing","lab_wf0_model")
        o["evidence"]=o.get("evidence",[])+["migration-framework/experiments/PLAN_VALIDATION.json#F-WF0-01"]
    if o["id"]=="WF0-UPDATE":
        s=json.dumps(o,ensure_ascii=False).replace("lab_b1_missing","lab_wf0_model")
        n=json.loads(s)
        o.clear(); o.update(n)

# CP5 additional subtable conflict checks (6 child codes) - add list under OP-F028
for o in v2["operations"]:
    if o["id"]=="OP-F028":
        o["additionalConflictChecks"]=[{"key":"field:lab_rel_bpay."+c,"expect":"absent"} for c in ["lab_rel_bpl_contract","lab_rel_bpl_amount","lab_rel_bpl_received","lab_rel_bpl_date","lab_rel_bpl_flag","lab_rel_bpl_memo"]]

# CP6 metadata
v2.pop("planSha256",None)
v2["schemaVersion"]="2.0.0-draft"
v2["planId"]="NEXT-EXECUTION-PLAN-V2-DRAFT-2026-12-18"
v2["generatedAt"]=NOW
v2["status"]="draft_after_independent_audit_not_authorized"
v2["executed"]=False
v2["authorizationStatus"]="pending_new_single_batch_authorization_for_v2_planSha256 (v1 authorization sha superseded)"
v2["derivedFrom"]={"planId":v1["planId"],"planSha256":v1_sha,"fileSha256":v1_file_sha,"operationCount":len(ops1)}
v2["audit"]={"validationReport":"migration-framework/experiments/PLAN_VALIDATION.json","auditReport":"migration-framework/experiments/PLAN_AUDIT_REPORT.md",
 "fixesApplied":["F-PT-01 propertyType Number 4→2 / Radio 5→12","F-KEY-01 16 probe keys renamed ≤28","F-WF0-01 add OP-WF0-MODEL + WF0 schemaCode lab_wf0_model","F-DIFF-01 add expectedDiff to S06–S16","F-IDEMP-01 add subtable child additionalConflictChecks"],
 "stillOpen":["F-READBACK-01","F-LIVE-01","F-90-01","F-SUBPATH-01","F-WF0-02","F-HYDRATE-01","F-OVERWRITE-01","F-IDEMP-01","F-RUNTIME-01"],
 "changeLog":"migration-framework/experiments/NEXT_EXECUTION_PLAN_v2_draft.md",
 "notes":"DRAFT ONLY. Not authorized, not executed. Must not be used for writes until user re-authorizes this exact planSha256 and the open findings are closed."}
v2["currentState"]={"snapshot":"migration-framework/artifacts/runs/RUN-20261218-LIVE-REL/baseline.json","capturedAt":newstate.get("capturedAt"),
 "summary":"15:09:06Z 重新只读快照与 12:39:41Z 基线一致：仅 lab_b1_missing；18属性；无 lab_rel_*、无 lab_wf0_model、无 workflow；默认分组 4942b04ec19847189c929bd956adece4",
 "supersedes":"cloudpivot-export/lab-automation/integration/live-state/cplab_exp_01-readonly-2026-12-18T12-39-41_718Z.json",
 "requiresPreWriteRefresh":True}
v2["authorizationScope"]["allowedOperationIds"].append("OP-WF0-MODEL")
# dedupe and preserve order
ids=v2["authorizationScope"]["allowedOperationIds"]; v2["authorizationScope"]["allowedOperationIds"]=list(dict.fromkeys(ids))
# call budget
v2["callBudget"]={"includedConfigWriteOperations":53,"plannedConfigWriteCalls":53,"plannedHydrationReadCalls":17,
 "plannedReadbackCalls":102,"plannedPostWriteExportCalls":1,"plannedTotalHttpCalls":173,
 "note":"v2 recomputed: v1 52 writes/99 readback/17 hydration/1 export =169; +1 OP-WF0-MODEL (1 write +3 readback) => 53/102/17/1=173. Preflight/read-only confirmation GETs (RQ-01..07) excluded."}
# reorder allowed id? fine
# v2 fixes log summary for ops
for o in v2["operations"]:
    if o["id"] in NUM_FIX+RADIO_FIX: o["auditFix"]="F-PT-01 propertyType corrected"
    if o["id"]=="OP-F028": o["auditFix"]="F-PT-01 sub-schema child propertyTypes corrected (amount/received 4→2, flag 5→12)"
    if o["id"] in ("OP-S01","OP-S02"): o["auditFix"]="F-KEY-01 overlong probe keys renamed (≤28)"
    if o["id"] in diffs: o.setdefault("auditFix","F-DIFF-01 expectedDiff added")

# recalc sha after all edits; also update authorizationScope.planSha256
new_sha=ax.canonical_plan_sha(v2)
v2["planSha256"]=new_sha
v2["authorizationScope"]["planSha256"]=new_sha
v2["derivedFrom"]["v2OperationCount"]=len(v2["operations"])
v2["audit"]["planSha256ShaNote"]="canonical sha256_json({appCode,operations}) via authorized_executor.canonical_plan_sha; operation set changed -> old authorization invalid"

# verify
v2errs=ax.validate_operations(v2)
v2conf=ax.resource_conflicts(v2,newstate)
v2order=ax.topological_sort(v2["operations"])
fake={"confirmed":True,"appCode":"cplab_exp_01","approvedPlanSha256":new_sha,"approvedOperationIds":v2["authorizationScope"]["allowedOperationIds"]}
pf=ax.preflight(v2,newstate,fake)
pfno=ax.preflight(v2,newstate,None)

# write files
OUT.mkdir(parents=True,exist_ok=True)
(OUT/"PLAN_VALIDATION.json").write_text(json.dumps(validation,ensure_ascii=False,indent=2),encoding="utf-8")
(OUT/"PLAN_AUDIT_FINDINGS.json").write_text(json.dumps({"schemaVersion":"1.0.0","generatedAt":NOW,"findings":findings,"summary":validation["summary"]},ensure_ascii=False,indent=2),encoding="utf-8")
(OUT/"NEXT_EXECUTION_PLAN_v2_draft.json").write_text(json.dumps(v2,ensure_ascii=False,indent=2),encoding="utf-8")

# hashes for manifest
hashman={"generatedAt":NOW,"inputs":{"v1PlanFileSha256":v1_file_sha,"v1CanonicalPlanSha256":v1_sha,"v2CanonicalPlanSha256":new_sha},
 "outputs":{}}
for f in ["PLAN_VALIDATION.json","PLAN_AUDIT_FINDINGS.json","NEXT_EXECUTION_PLAN_v2_draft.json"]:
    hashman["outputs"][f]=sha_file(OUT/f)
(OUT/"PLAN_AUDIT_HASHES.json").write_text(json.dumps(hashman,ensure_ascii=False,indent=2),encoding="utf-8")

# diagnostic print (small)
print(json.dumps({"now":NOW,"v1_sha":v1_sha,"v2_sha":new_sha,"opCount":len(v2["operations"]),"summary":summary_counts,
 "readbackEmpty":rb_empty,"v2ValidateErrors":v2errs,"v2Conflicts":v2conf,"v2Order":len(v2order),"preflightFakeValid":pf["valid"],"preflightNoAuthValid":pfno["valid"],
 "newShaMatches":new_sha==ax.canonical_plan_sha(v2)},ensure_ascii=False,indent=1))
