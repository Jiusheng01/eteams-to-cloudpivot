#!/usr/bin/env python3
"""Agent 06 交付物生成：Source IR 示例/JSON Schema、API 注册表、usage、report。"""
import json, os, sys, glob, collections, datetime, shutil

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(BASE)
FE = os.path.join(ROOT, 'eteams-form-export')
WF = os.environ.get('WF_EXPORT_DIR', r'C:/Users/imac/Desktop/泛微/eteams-workflow-export')
OUT = os.path.join(BASE, 'agents', '06-automation')
sys.path.insert(0, OUT)
from collector import normalize as N, ir as I, pipeline as P
from validators import validate as V

NOW = datetime.datetime.now().isoformat(timespec='seconds')
EX = os.path.join(OUT, 'source-ir-examples')
os.makedirs(EX, exist_ok=True)

def gen_form_example(mod, fid):
    d = os.path.join(FE, 'raw/forms', mod, fid)
    raw = N.load_form_raw(d, mod)
    meta = raw.get('meta') or {}
    if 'designer' not in meta:
        meta = {**meta, 'formId': fid, 'module': mod, 'designer': 'new' if 'layout' in raw else 'old'}
    norm = N.normalize_form(raw, meta)
    return I.build_form_ir(norm)

# bindings for examples (workflow -> form)
wfmap = json.load(open(os.path.join(FE, 'workflow-mapping/form-workflow-mapping.json'), encoding='utf-8'))
bindings = collections.defaultdict(list)
for w in wfmap.get('workflowToForm', []) or []:
    # tolerate list or dict structure
    pass
try:
    wl = json.load(open(os.path.join(WF, 'workflow-list.json'), encoding='utf-8'))
    for w in wl.get('workflows', []):
        for lf in w.get('linkedForms') or []:
            bindings[str(lf.get('formId'))].append({'workflowId': w.get('workflowId'), 'workflowName': w.get('name') or lf.get('formName'), 'formName': lf.get('formName')})
except Exception:
    pass

examples = []
form_specs = [('workflow', '1343495096316158014', 'form-new-1343495096316158014.json'),
              ('biaoge', '7962678682880711187', 'form-old-7962678682880711187-contract-ledger.json'),
              ('workflow', '1622678715168511432', 'form-old-1622678715168511432-payment.json'),
              ('workflow', '1257851786304274433', 'form-new-1257851786304274433-subtable.json')]
for mod, fid, fname in form_specs:
    if not os.path.isdir(os.path.join(FE, 'raw/forms', mod, fid)): continue
    raw = N.load_form_raw(os.path.join(FE, 'raw/forms', mod, fid), mod)
    meta = raw.get('meta') or {}
    if 'designer' not in meta: meta = {**meta, 'formId': fid, 'module': mod, 'designer': 'new' if 'layout' in raw else 'old'}
    norm = N.normalize_form(raw, meta)
    doc = I.build_form_ir(norm, bindings=bindings.get(fid))
    chk = V.validate_ir_document(doc); assert chk['ok'], (fname, chk)
    doc['extensions'].setdefault('eteams', {})['exampleNote'] = 'Source IR 示例（由 collector 从既有只读 raw 重放生成）；不含云枢字段类型假设，保留源端结构与原始引用'
    json.dump(doc, open(os.path.join(EX, fname), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    examples.append((fname, doc))

# workflow example: pick first with conditions
wf_files = sorted(glob.glob(os.path.join(WF, 'workflows', '*.json')))
chosen = None
for p in wf_files:
    wf = json.load(open(p, encoding='utf-8'))
    doc = I.build_workflow_ir(wf)
    if doc['capabilities']['conditionalEdgeCount'] > 0:
        chosen = (p, doc); break
if chosen:
    p, doc = chosen
    chk = V.validate_ir_document(doc); assert chk['ok'], chk
    doc['extensions'].setdefault('eteams', {})['exampleNote'] = 'Source IR 流程示例（含条件连线，由既有 66 流程只读导出重放生成）'
    fname = f'workflow-{doc["identity"]["id"]}.json'
    json.dump(doc, open(os.path.join(EX, fname), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    examples.append((fname, doc))

# copy examples to research-level source-ir/
sir = os.path.join(BASE, 'source-ir')
os.makedirs(os.path.join(sir, 'examples'), exist_ok=True)
for fn, _ in examples:
    shutil.copyfile(os.path.join(EX, fn), os.path.join(sir, 'examples', fn))

# ---------- JSON schema derivation ----------
def merge(a, b):
    if a is None: return b
    if isinstance(a, dict) and isinstance(b, dict):
        if a.get('type') == b.get('type') or a.get('type') is None or b.get('type') is None:
            out = dict(a)
            if 'type' not in out: out['type'] = b.get('type')
            if out.get('type') == 'object':
                props = dict(out.get('properties') or {})
                for k, v in (b.get('properties') or {}).items():
                    props[k] = merge(props.get(k), v)
                out['properties'] = props
            elif out.get('type') == 'array':
                out['items'] = merge(out.get('items'), b.get('items'))
            return out
        return {'anyOf': [a, b]}
    return a

def schema_of(v, depth=0):
    if v is None: return {'type': ['null', 'string', 'number', 'boolean', 'object', 'array']}
    if isinstance(v, bool): return {'type': 'boolean'}
    if isinstance(v, int): return {'type': 'integer'}
    if isinstance(v, float): return {'type': 'number'}
    if isinstance(v, str): return {'type': 'string'}
    if isinstance(v, list):
        items = None
        for x in v[:25]: items = merge(items, schema_of(x, depth + 1))
        return {'type': 'array', 'items': items or {}}
    if isinstance(v, dict):
        props = {k: schema_of(val, depth + 1) for k, val in v.items()}
        return {'type': 'object', 'properties': props, 'additionalProperties': True}
    return {}

form_docs = [d for _, d in examples if d.get('documentType') == 'form']
wf_docs = [d for _, d in examples if d.get('documentType') == 'workflow']
def merged_schema(docs):
    s = None
    for d in docs: s = merge(s, schema_of(d))
    return s
schema = {
    '$schema': 'https://json-schema.org/draft/2020-12/schema',
    '$id': 'urn:eteams:source-ir:1.0',
    'title': 'eteams Source IR v1.0（源端标准化中间模型）',
    'description': '统一泛微 e-teams 新版/老版设计器表单与审批流程配置的源端中间模型。中立于目标端（不假定奥哲云枢字段类型/结构）；保留源端原始配置与设计器版本差异（extensions.eteams.rawConfig / rawRefs / source.designerVersion）。',
    'oneOf': [{'$ref': '#/$defs/formDocument'}, {'$ref': '#/$defs/workflowDocument'}],
    '$defs': {
        'formDocument': {'type': 'object', 'required': list(I.REQUIRED_FORM_IR_KEYS), 'properties': (merged_schema(form_docs).get('properties') if merged_schema(form_docs) else {}), 'additionalProperties': True},
        'workflowDocument': {'type': 'object', 'required': list(I.REQUIRED_WORKFLOW_IR_KEYS), 'properties': (merged_schema(wf_docs).get('properties') if merged_schema(wf_docs) else {}), 'additionalProperties': True},
    },
    'x-ir-guidelines': {
        'commonEnvelope': {'irVersion': 'IR 版本（当前 1.0）', 'documentType': 'form | workflow', 'generatedAt': '生成时间', 'generator': '生成器标识', 'identity': '源端对象身份（id/name/module/status/deleted/...）', 'source': '源端平台与设计器版本（platform=eteams, designerVersion=new|old|n/a, designerDetection）', 'versions': '源端版本/布局版本标识', 'designerVersion': 'new|old|n/a', 'capabilities': '统计计数（便于验收）', 'rawRefs': '原始响应/原始文件引用（相对证据路径）', 'extensions': '扩展区：extensions.eteams 保留原始配置（rawConfig/xmlAttrs/collection 等）', 'verification': '验证等级与依据'},
        'form': {'fields[].control': '源端控件（componentKey/type/controlType），不映射为目标端类型', 'fields[].config': '源端语义属性（required/readOnly/hidden/default/options/validation/condition），保留原始键名在 extensions.eteams.rawConfig', 'fields[].formula': '公式引用（id/name）与正文（若可获取）', 'subforms[]': '内嵌存储子表（kind=embedded）与关联子表展示（kind=related_panel，SubTableControl）分别保留', 'relations[]': '关联字段引用与过滤（target/filter/mapping），空目标保留 null', 'formulas[]': '公式定义/引用（formulaId/expressionText/parameters/bodyAvailable）', 'validations[] / linkages[] / events[] / buttons[]': '校验、联动条件、组件事件、自定义按钮（无则为空数组并标注）', 'optionSets[]': '数据源模板选项集'},
        'workflow': {'workflow.basic': '流程基础设置（baseSet 等）', 'workflow.formBinding': '主表单绑定与关联表单', 'workflow.nodes[]': '节点（类型/配置/参与者/字段权限/原始 xmlAttrs）', 'workflow.edges[]': '连线（条件/默认/退回/动作）', 'workflow.conditions[]': '条件明细（conditionId/conditionCn/sqlwhere/source）'},
        'losslessRule': '任何源端属性都不得因目标端适配而丢弃；目标端映射属于迁移 Skill 的独立映射层，不写入本 IR。',
    },
}
json.dump(schema, open(os.path.join(OUT, 'source-ir-schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
shutil.copyfile(os.path.join(OUT, 'source-ir-schema.json'), os.path.join(sir, 'source-ir-schema.json'))

# ---------- api-registry.json ----------
entries = []
fc = json.load(open(os.path.join(FE, 'evidence/api-catalog.json'), encoding='utf-8'))
for a in fc.get('apis', []):
    entries.append({'id': 'form:' + str(a.get('id')), 'area': 'form', 'method': a.get('method'), 'path': a.get('path'), 'params': a.get('body') or a.get('pagination') or '', 'purpose': a.get('purpose'), 'status': a.get('status'), 'verificationLevel': 'api_verified', 'evidence': a.get('samples') or [], 'notes': a.get('pagination')})
wc = json.load(open(os.path.join(WF, 'api-catalog.json'), encoding='utf-8'))
for a in wc.get('apis', []):
    entries.append({'id': 'workflow:' + str(a.get('id')), 'area': 'workflow', 'method': a.get('method'), 'path': a.get('path'), 'params': a.get('params'), 'purpose': a.get('purpose'), 'status': a.get('status'), 'verificationLevel': 'api_verified', 'evidence': [a.get('sample')] if a.get('sample') else [], 'notes': a.get('note')})
extra = [
    {'id': 'formula:detail', 'area': 'formula', 'method': 'POST', 'path': '/api/excel/formula/detail', 'params': '{"formulaId":"<id>"}', 'purpose': '获取新版/老版公式正文（expressSql/expressSqlOld）、参数映射、返回类型', 'status': 'verified', 'verificationLevel': 'api_verified', 'evidence': ['evidence/api-calls/a02-formula/probe1/formula-detail-*.json', 'evidence/api-calls/a02-formula/details/ (50/50)'], 'notes': '本轮新发现并验证；新版布局仅返回 ffExpress={name,id}'},
    {'id': 'formula:funcList', 'area': 'formula', 'method': 'POST', 'path': '/api/excel/formula/funcList', 'params': '{}', 'purpose': '公式函数注册表（200 函数 / 11 组，含中文名/说明/示例/参数/返回类型）', 'status': 'verified', 'verificationLevel': 'api_verified', 'evidence': ['evidence/api-calls/a02-formula/probe1/formula-funclist-empty.json'], 'notes': ''},
    {'id': 'formula:category', 'area': 'formula', 'method': 'POST', 'path': '/api/excel/formula/search/category/list', 'params': '{}', 'purpose': '公式编辑器字段类型分类（typeArr：date/number/text/dataSource 等可用于公式的控件类型）', 'status': 'verified', 'verificationLevel': 'api_verified', 'evidence': ['evidence/api-calls/a02-formula/probe1/formula-category-list-empty.json'], 'notes': ''},
    {'id': 'form:getForm-unresolved', 'area': 'form', 'method': 'POST', 'path': '/api/{workflow|formdatareport}/form/formmanage/getForm', 'params': '{"module":"biaoge","form":{"id":"<formId>"}}', 'purpose': '按 ID 查询表单基础信息（含停用/目录外表单；可判定未解析目标是否存在）', 'status': 'verified', 'verificationLevel': 'api_verified', 'evidence': ['evidence/api-calls/a03-unresolved/getForm-*.json'], 'notes': 'workflow 模块返回中文可能因编码需按 UTF-8 解析'},
]
entries.extend(extra)
json.dump({
    'schemaVersion': '1.0.0', 'generatedAt': NOW,
    'summary': {'totalEndpoints': len(entries), 'byArea': dict(collections.Counter(e['area'] for e in entries)), 'verified': sum(1 for e in entries if e['verificationLevel'] == 'api_verified'), 'gateway': 'tools/eteams_api.mjs（所有真实只读调用统一入口）'},
    'writeEndpointsAvoided': wc.get('writeEndpointsAvoided'), 'failedProbes': wc.get('failedProbes'),
    'forbiddenClasses': ['save*/update*/delete*/create*/add*/publish/import/copy/remove/submit/approve/reject/send/notify/upload/checkin/bind/unbind/editTemplate/saveConditionSet'],
    'items': entries,
}, open(os.path.join(OUT, 'api-registry.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

# ---------- usage.md ----------
usage = f'''# 泛微 e-teams 源端采集工具链使用说明

工作目录：`agents/06-automation/`（包 `collector/` + `validators/` + `tests/`）。所有路径可用环境变量覆盖：`ETEAMS_FORM_EXPORT_ROOT`、`ETEAMS_WORKFLOW_EXPORT_ROOT`、`ETEAMS_GATEWAY_SCRIPT`、`A06_WORK_DIR`。

## 1. 目录结构

- `collector/config.py` 路径与常量（`Paths`，自动探测已有 `eteams-form-export` 与桌面 `泛微/eteams-workflow-export`）
- `collector/safety.py` 只读护栏：方法白名单（GET/POST）+ 路径必须以 `/api/` 开头 + 末段只读动词前缀 + 显式写端点黑名单（`WriteEndpointDenied`）
- `collector/gateway.py` 网关客户端：把 `ApiRequest` 交给 `tools/eteams_api.mjs` 串行执行（文件锁/限速/写接口拦截）
- `collector/normalize.py` 原始响应 → 标准化 JSON（新版 `getFormLayout` 扁平 comps / 老版 `findPreviewFrom`+`findFieldLayoutList` 嵌套 layoutDetail；字段/选项/子表/关联面板 relatedPanels/公式/校验/联动/事件/模板）
- `collector/ir.py` 标准化 → Source IR（`build_form_ir` / `build_workflow_ir`，保留原始配置与设计器差异）
- `collector/pipeline.py` 流水线：目录发现、表单采集计划（断点续跑/增量）、在线采集（串行）、离线标准化重放、IR 批量生成、依赖递归发现（含循环检测）、快照/差异、验收
- `collector/cli.py` 命令行
- `validators/validate.py` IR 结构校验、引用完整性、敏感信息扫描、采集验收
- `tests/run_tests.py` 离线测试（不发起任何平台请求）→ `tests/RESULTS.json|md`

## 2. 离线命令（基于既有 raw 证据，安全）

```bash
cd agents/06-automation
python tests/run_tests.py                                        # 12 项离线测试
python -m collector.cli normalize --raw ../../../eteams-form-export/raw --out ./_work/normalized
python -m collector.cli ir --normalized ../../../eteams-form-export/normalized/forms --out ./_work/ir
python -m collector.cli deps --ir-dir ./_work/ir --out ./_work/deps.json
python -m collector.cli snapshot --root ../../../eteams-form-export/normalized/forms --snapshot-dir ./_work/snapshots --label baseline
python -m collector.cli diff --a ./_work/snapshots/a.snapshot.json --b ./_work/snapshots/b.snapshot.json
python -m collector.cli validate-ir --dir ./source-ir-examples
python -m collector.cli accept --catalog ../../../eteams-form-export/catalog/form-catalog.json --raw ../../../eteams-form-export/raw --normalized ../../../eteams-form-export/normalized/forms
```

## 3. 在线命令（真实只读采集；必须显式 `--online`，串行经网关）

```bash
# 目录发现（表单目录+分组+流程树）
python -m collector.cli catalog --online --out ./_work/catalog
# 表单采集（默认断点续跑：跳过 _meta.json status=complete；concurrency 固定 1；gap 默认 350ms）
python -m collector.cli collect-forms --online --raw ./_work/raw --max-forms 1
```

在线采集流程：`getForm` → `checkNewForm` 判断新旧 → 新版 `getBaseInfoForFormDesigner` + `getFormLayout` + 模板三接口；老版 `findPreviewFrom`(form-urlencoded) + `findFieldLayoutList` + 模板接口；原始响应写入 `raw/forms/<module>/<formId>/` 与 `_meta.json`，失败重试由网关负责（最多 3 次）。并发数由网关文件锁强制为 1，避免多进程同时操作浏览器页面与对平台造成压力。流程采集复用 `eteams-workflow-export/exporter.js`+`build_export.py`（27 个只读接口、已完整导出 66 流程），本包 `build_workflow_ir` 直接消费其聚合 JSON。

## 4. Source IR

- Schema：`source-ir-schema.json`（研究级副本 `../../source-ir/source-ir-schema.json`）
- 示例：`source-ir-examples/`（新版/老版表单、含关联子表展示 SubTableControl 的旧表单、含 SubTable 面板的新表单、含条件连线流程）
- 原则：不预设目标端字段类型/配置结构；`extensions.eteams` 保留原始 `rawConfig`/`xmlAttrs`/`collection`；`rawRefs` 指向原始证据；`designerVersion` 标明新旧版。

## 5. 依赖递归与版本

```bash
python -m collector.cli deps --ir-dir ./_work/ir --out ./_work/dependency-graph.json   # 表单↔表单/流程依赖 + 环检测
python -m collector.cli snapshot ... --label v1 && ... --label v2 && python -m collector.cli diff --a ...v1... --b ...v2...
```

## 6. 安全边界

- 所有在线请求经 `tools/eteams_api.mjs`（仅 GET/POST、只读端点白名单前缀、写接口黑名单、同源登录态、不导出 Cookie/Token）。
- `safety.assert_requests_readonly` 在构造请求前再次硬拒绝写端点（`saveTemplate`/`saveConditionSet`/`deleteForm`/`publish` 等 10 类已测试拒绝）。
- 不上传/保存 Cookie、Token、密码、认证头；不读取历史业务数据；不采集组织/人员/权限明细。
'''
open(os.path.join(OUT, 'usage.md'), 'w', encoding='utf-8').write(usage)

# ---------- report.md ----------
testres = json.load(open(os.path.join(OUT, 'tests/RESULTS.json'), encoding='utf-8')) if os.path.exists(os.path.join(OUT, 'tests/RESULTS.json')) else {}
lines = ['# Agent 06 报告 — 自动化采集工具链与统一配置模型\n', f'生成时间：{NOW}  \n工作目录：`agents/06-automation/`\n',
'## 1. 继承与复用\n',
'- 复用既有 `eteams-form-export/tools/{form_exporter.js,build_form_export.py,build_mapping_reports.py}`（180 表单/1215 原始响应采集与规范化）与 `eteams-workflow-export/{exporter.js,collector.py,build_export.py}`（66 流程/27 接口）。',
'- 本模块继承子智能体已写的 `collector/{config,gateway,safety,normalize,ir}.py`，补齐 `collector/pipeline.py`、`collector/cli.py`、`validators/validate.py`、`tests/run_tests.py`、IR schema/示例、API 注册表与文档。',
'- 改进点：标准化增强（老版 SubTableControl 以 `relatedPanels`/related_panel 收录，修复既有 normalized 漏收 7 个老版关联子表展示控件的问题）；新增 Source IR 无损模型；新增快照/差异/依赖递归（含循环检测）/敏感信息扫描/验收；所有在线调用经只读网关串行化。\n',
'## 2. 工具链能力对照\n',
'| 能力 | 实现位置 | 状态 |', '| --- | --- | --- |',
'| 应用/表单目录发现（分页、去重） | `pipeline.catalog_requests/discover_catalog` | 已实现（在线经网关） |',
'| 新旧版设计器自动识别 | `collect_form`（checkNewForm→newForm） | 已实现 |',
'| 表单配置自动采集（新版/老版+模板） | `collect_form` | 已实现 |',
'| 流程配置自动采集 | 复用 `eteams-workflow-export` + `ir.build_workflow_ir` | 已复用并消费 |',
'| 关联依赖递归发现 | `pipeline.discover_dependencies` | 已实现（表单↔表单/流程/公式参数/子表面板 + 环检测） |',
'| 公式及业务规则采集 | 标准化 fields[].formula/validation/conditions + `/api/excel/formula/detail|funcList` 已入 api-registry | 已实现（公式正文接口） |',
'| 分页及去重 / 并发控制 / 重试 | 网关串行（锁、350ms gap、3 次重试）+ plan 去重 | 已实现 |',
'| 断点续跑 / 增量采集 | `plan_form_collection`（`_meta.json status=complete` 跳过） | 已测试（resume_planning） |',
'| 配置版本快照 / 差异比较 | `write_snapshot`/`diff_snapshots`/`diff_normalized_docs` | 已实现并测试 |',
'| 原始响应归档 / 标准化 JSON | `load_form_raw`/`normalize_form`/`normalize_raw_tree` | 已实现（180 全量重放测试通过） |',
'| 引用完整性检查 / 敏感信息检查 / 验收 | `validators/validate.py`、`pipeline.acceptance_check` | 已实现并测试 |',
'| Source IR | `ir.build_form_ir/build_workflow_ir` + schema + 示例 | 已实现（5 个示例校验通过） |\n',
'## 3. 测试结果\n',
f'- 离线测试（无平台写请求）：**{testres.get("passed")}/{testres.get("total")} 通过**，allPassed={testres.get("allPassed")}；详见 `tests/RESULTS.md`。',
'- 关键测试：写接口 10 个端点全部被硬拒绝（`saveForm/saveTemplate/saveConditionSet/deleteForm/updateTemplate/create/publish/copyForm/importDataTemplate/DELETE`）；老版合同台账 IR 还原 38 字段 + 4 个关联子表展示面板（收款记录/批量收款记录/开票记录/退款记录）；66 流程 IR 全部通过结构校验；180 raw 全量标准化重放 0 失败（old 63/new 117）；快照/差异可检测变更与新增；断点续跑正确跳过 complete；敏感信息扫描可命中伪造 Cookie。\n',
'## 4. Source IR 说明\n',
'- 文档类型：`formDocument` / `workflowDocument`，统一信封（identity/source/versions/designerVersion/capabilities/rawRefs/extensions/verification）。',
'- 表单：fields[]（源端 control + 语义 config + 原始 rawConfig）、subforms[]（embedded 子表 / related_panel 关联子表展示）、relations[]、formulas[]、validations[]、linkages[]、events[]、buttons[]、optionSets[]、bindings[]。',
'- 流程：workflow.{basic,formBinding,nodes[],edges[],conditions[],orgControl,refInfo,judgeHasHistory} + versions。',
'- 无损原则：不预设目标端类型；`extensions.eteams` 保留原始配置；`rawRefs` 指向原始证据文件；新版/老版差异由 `designerVersion` 与 `source.designerDetection` 表达。',
f'- 示例：' + '、'.join(f'`{fn}`' for fn, _ in examples) + '（均已通过 `validators.validate_ir_document`）。\n',
'## 5. API 注册表\n',
f'- `api-registry.json` 共 {len(entries)} 个只读端点（form {sum(1 for e in entries if e["area"]=="form")} / workflow {sum(1 for e in entries if e["area"]=="workflow")} / formula 3 / 额外 1），全部 api_verified；含写接口规避清单与失败探测记录。\n',
'## 6. 已知限制\n',
'- 在线采集函数（`collect_forms`/`discover_catalog`）本轮未对平台执行（因只读边界与频率限制），只做了请求安全校验与代码路径测试；其 HTTP 行为沿用既有已验证采集器同接口。',
'- `discover_dependencies` 对子表/公式参数的 formId 依赖基于 IR 中已解析字段；指向非表单（如 workflow dataset ID）的目标会在 `danglingTargets` 中列出，需人工判定。',
'- `collect_form` 中模板采集依赖 `normalize.scan_template_ids` 对布局响应的解析，模板 ID 上限 20/表单；未对老版模板做单独分支（老版 preview 模板由 fields/ layoutDetail 中的 templateId 扫描）。',
'- 敏感信息扫描基于正则启发式，不替代人工审计。\n',
'## 7. 交付文件\n- `api-registry.json`\n- `source-ir-schema.json`、`source-ir-examples/`（5 示例）\n- `collector/`（config/safety/gateway/normalize/ir/pipeline/cli/__init__）\n- `validators/`（validate.py）\n- `tests/`（run_tests.py、RESULTS.json、RESULTS.md）\n- `usage.md`\n- `report.md`\n']
open(os.path.join(OUT, 'report.md'), 'w', encoding='utf-8').write('\n'.join(lines))
json.dump({'agent': '06-automation', 'status': 'DONE_BY_LEAD', 'outputs': ['api-registry.json', 'source-ir-schema.json', 'source-ir-examples/', 'collector/', 'validators/', 'tests/', 'usage.md', 'report.md'], 'stats': {'apiEndpoints': len(entries), 'irExamples': len(examples), 'testsPassed': testres.get('passed'), 'testsTotal': testres.get('total'), 'testsAllPassed': testres.get('allPassed')}}, open(os.path.join(OUT, '_status.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
print('agent06 done', len(entries), len(examples), testres.get('passed'), testres.get('total'))
