#!/usr/bin/env python3
"""汇总六个模块产物 → knowledge-base 文档、注册表副本与真实配置样本。"""
import json, os, glob, shutil, collections, datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(BASE)
FE = os.path.join(ROOT, 'eteams-form-export')
KB = os.path.join(BASE, 'knowledge-base')
NOW = datetime.datetime.now().isoformat(timespec='seconds')
def load(p, default=None):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except Exception: return default if default is not None else {}
def w(rel, text):
    p = os.path.join(KB, rel); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'w', encoding='utf-8').write(text)
def wj(rel, obj):
    p = os.path.join(KB, rel); os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(obj, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
def jdump(o, n=400):
    s = json.dumps(o, ensure_ascii=False, indent=1)
    return s if len(s) <= n else s[:n] + '…'

A = os.path.join(BASE, 'agents')
c01 = {k: load(os.path.join(A, '01-controls', k)) for k in ['control-registry.json', 'control-property-registry.json', 'control-defaults.json', 'designer-version-diff.json', 'control-evidence-index.json']}
c02 = {k: load(os.path.join(A, '02-form-logic', k)) for k in ['formula-registry.json', 'formula-function-registry.json', 'formula-field-mapping.json', 'form-event-registry.json', 'field-linkage-registry.json', 'validation-rule-registry.json']}
c03 = {k: load(os.path.join(A, '03-relations', k)) for k in ['relation-type-registry.json', 'relation-property-registry.json', 'subtable-schema.json', 'external-detail-schema.json', 'datasource-template-registry.json', 'dependency-graph.json', 'unresolved-dependencies.json']}
c04 = {k: load(os.path.join(A, '04-workflows', k)) for k in ['workflow-schema.json', 'workflow-node-registry.json', 'workflow-edge-schema.json', 'workflow-condition-schema.json', 'workflow-participant-registry.json', 'workflow-permission-schema.json', 'workflow-action-registry.json', 'workflow-form-mapping.json']}
c05 = {k: load(os.path.join(A, '05-platform', k)) for k in ['platform-feature-catalog.json', 'application-schema.json', 'view-schema.json', 'automation-schema.json', 'print-template-schema.json', 'permission-reference-schema.json']}
c06 = {k: load(os.path.join(A, '06-automation', k)) for k in ['api-registry.json', 'source-ir-schema.json']}
st = {d: load(os.path.join(A, d, '_status.json')) for d in os.listdir(A) if os.path.isdir(os.path.join(A, d))}

# ---------- registries copies ----------
reg_map = {
    '01-controls': ['control-registry.json', 'control-property-registry.json', 'control-defaults.json', 'designer-version-diff.json', 'control-evidence-index.json'],
    '02-form-logic': ['formula-registry.json', 'formula-function-registry.json', 'formula-field-mapping.json', 'form-event-registry.json', 'field-linkage-registry.json', 'validation-rule-registry.json'],
    '03-relations': ['relation-type-registry.json', 'relation-property-registry.json', 'subtable-schema.json', 'external-detail-schema.json', 'datasource-template-registry.json', 'dependency-graph.json', 'unresolved-dependencies.json'],
    '04-workflows': ['workflow-schema.json', 'workflow-node-registry.json', 'workflow-edge-schema.json', 'workflow-condition-schema.json', 'workflow-participant-registry.json', 'workflow-permission-schema.json', 'workflow-action-registry.json', 'workflow-form-mapping.json'],
    '05-platform': ['platform-feature-catalog.json', 'application-schema.json', 'view-schema.json', 'automation-schema.json', 'print-template-schema.json', 'permission-reference-schema.json'],
    '06-automation': ['api-registry.json', 'source-ir-schema.json'],
}
os.makedirs(os.path.join(KB, 'registries'), exist_ok=True)
for ag, files in reg_map.items():
    for fn in files:
        src = os.path.join(A, ag, fn)
        if os.path.exists(src): shutil.copyfile(src, os.path.join(KB, 'registries', fn))
# dependency graph 副本较大（718KB）保留在 registries；unresolved 另存副本

# ---------- samples ----------
os.makedirs(os.path.join(KB, 'samples'), exist_ok=True)
# 真实配置样本：脱敏后的小样本
ctrl_items = c01['control-registry.json'].get('items', [])
samples = {}
# 1. new field sample
new_form = load(os.path.join(FE, 'normalized/forms/workflow/1343495096316158014.json'))
samples['new-designer-field-sample.json'] = {'formId': new_form['formId'], 'formName': new_form['name'], 'designer': new_form['designer'], 'field': {k: new_form['fields'][0].get(k) for k in ('fieldId', 'name', 'code', 'controlType', 'typeRaw', 'required', 'readOnly', 'hidden', 'defaultValue', 'options', 'validation', 'conditions', 'relation')}}
old_form = load(os.path.join(FE, 'normalized/forms/biaoge/7962678682880711187.json'))
samples['old-designer-field-sample.json'] = {'formId': old_form['formId'], 'formName': old_form['name'], 'designer': old_form['designer'], 'field': {k: old_form['fields'][0].get(k) for k in ('fieldId', 'name', 'controlType', 'typeRaw', 'required', 'readOnly', 'hidden', 'defaultValue', 'options', 'optionCount')}}
# 2. relation sample
rel_fields = [f for f in new_form['fields'] if f.get('relation')]
if rel_fields: samples['external-related-detail-sample.json'] = {'formId': new_form['formId'], 'formName': new_form['name'], 'designer': new_form['designer'], 'fieldId': rel_fields[0]['fieldId'], 'fieldName': rel_fields[0]['name'], 'controlType': rel_fields[0]['controlType'], 'relation': rel_fields[0]['relation']}
# 3. contract ledger SubTableControl samples (from agent03)
ext = c03['external-detail-schema.json']
subs = ext.get('relationSubtableDisplay', [])
cl = [x for x in subs if x.get('formId') == '7962678682880711187']
samples['contract-ledger-subtable-controls.json'] = {'formId': '7962678682880711187', 'formName': '合同台账', 'note': '老版 SubTableControl（关联子表展示控件，不存储数据）；证据 raw/forms/biaoge/7962678682880711187/preview.json layoutDetail 与桌面 eteams-7962678682880711187/subtable-config.json', 'controls': cl}
# 4. formula sample
freg = c02['formula-registry.json']
fitems = freg.get('items', [])
pick = next((x for x in fitems if x.get('formulaBody') and x.get('designer') == 'new'), None) or (fitems[0] if fitems else None)
if pick:
    samples['formula-sample.json'] = {k: pick.get(k) for k in ('formulaId', 'formulaName', 'designer', 'module', 'formId', 'formName', 'fieldName', 'formulaBody', 'formulaBodyOld', 'returnType', 'functions', 'parameters', 'hasBodyFromApi', 'apiSource', 'verificationLevel')}
fns = c02['formula-function-registry.json'].get('items', [])
samples['formula-function-sample.json'] = {'note': '公式函数注册表样本（完整 200 个见 registries/formula-function-registry.json）', 'items': fns[:3]}
# 5. workflow samples
wone = load(os.path.join(os.environ.get('WF_EXPORT_DIR', r'C:/Users/imac/Desktop/泛微/eteams-workflow-export'), 'workflows', '1240798098937847812.json'))
if wone:
    samples['workflow-node-sample.json'] = {'workflowId': wone.get('workflowId'), 'workflowName': wone.get('workflowName'), 'node': next((n for n in wone.get('nodes', []) if n.get('nodeType') == '1'), None) and {k: next((n for n in wone.get('nodes', []) if n.get('nodeType') == '1'), {}).get(k) for k in ('nodeId', 'nodeName', 'nodeType', 'nodeTypeName', 'operatorNameStr', 'hasAddAction', 'operatorGroups')}}
    samples['workflow-edge-sample.json'] = {'workflowId': wone.get('workflowId'), 'workflowName': wone.get('workflowName'), 'link': wone.get('links', [None])[0]}
cond_items = c04['workflow-condition-schema.json'].get('items', [])
samples['workflow-condition-sample.json'] = {'items': cond_items[:3]}
# control placeholder sample (redact sample field names? samples already contain form/field names, no personal info)
samples['control-registry-sample.json'] = {'items': [x for x in ctrl_items if x['controlType'] in ('Text', 'NumberComponent', 'FormComponent', 'SubTableControl', 'DataTable', 'Money', 'Employee', 'DateComponent')][:8]}
for fn, obj in samples.items():
    wj(os.path.join('samples', fn), obj)

# ---------- docs ----------
w('01-PLATFORM-CATALOG.md', f'''# 01 — 泛微功能目录与平台模块结论

数据来源：`registries/platform-feature-catalog.json`（{len(c05['platform-feature-catalog.json'].get('items', []))} 个功能点评估）、`registries/application-schema.json`、`registries/view-schema.json`、`registries/automation-schema.json`、`registries/print-template-schema.json`、`registries/permission-reference-schema.json`。

## 结论分层

| 结论 | 模块 |
| --- | --- |
| **已读取验证（api_verified）** | 表单目录与分页、表单分组（workflow/biaoge）、表单设计器（新版/老版）、组件与字段字典（formComponent / allFields 414 / businessSystemFields workflow 15 + biaoge 1 / designerComponentList 175）、数据源模板（8 模板/72 选项/72 引用）、审批流程（66 流程/27 接口）、组件级展示配置（SubTableControl 显示列/排序/计数/筛选；FormComponent 关联筛选） |
| **仅静态代码发现（static_verified，未调真实接口）** | cusapp 自定义应用页面/菜单/权限表单（`/api/cusapp/app/listClassification`、`/api/cusapp/permissionForm/table/*`）；eBuilder 页面 (`/api/ebuilder/app/view/info`、`/api/bs/ebuilder/page/list`)；字段模板库 (`/api/form/field/template/*`)；子表卡片模板 (`/api/form/subform/card/template/*`)；报表/流程统计 (`/api/formdatareport/formreportdatastat/*`、`/api/workflow/flowdatastat/*`、`/api/workflow/report/appformstat/*`)；权限/范围线索 (`queryFormAllAuth`、`/api/form/menu/check-permission`、`getUserPathPermission`、`authResp`)；短信签名 (`/api/bs/sms/getDefaultSignForNotice`) |
| **仅存在部分组件级样本（sample_verified）** | 自定义按钮（normalized buttons 全 0；comButton 键存在 11 处但全空）、字段级校验（required/typeLen/maxLen/regular/unique/maxNum/minNum）、老版字段条件规则（73 字段） |
| **未发现证据 / 未验证（not_verified，不推断不存在）** | 打印模板、全局表单视图/业务列表字段配置、自动化规则/定时任务/触发器、通知模板/通知规则、外部接口/集成配置、仪表盘报表配置结构 |

## 模块结构

- 表单模块：`workflow`（工作流/流程表单，启用 64 / 删除 23）与 `biaoge`（业务台账/表单报表，启用 93 / 删除 0）。
- 表单分组：workflow 3 个具名分组（【业务申请】3、【财务相关】4、【行政办公】1，其余 56 未分组）；biaoge 4 个分组（业务通知协作 68、统计表 10、数据库 9、未分组 6）；流程分类 6 组（业务申请 8/财务相关 10/行政办公 11/华菁业务 17/测试 6/其它 14）。
- 前端静态接口路径共 {c05['platform-feature-catalog.json']['summary'].get('frontendStaticApiPaths', 0)} 条（位于 `platform-feature-catalog.json.frontendStaticApiPaths`，均未在真实请求中验证，除已列入 api-registry 的只读接口）。
- 受限：不采集组织/人员/权限明细；仅记录配置引用结构（见 12）。
''')

api_reg = c06['api-registry.json']
w('02-API-REGISTRY.md', f'''# 02 — 泛微只读 API 注册表

机器可读：`registries/api-registry.json`（根目录 `API_REGISTRY.json` 同内容，{api_reg.get('summary', {}).get('totalEndpoints')} 个端点：{json.dumps(api_reg.get('summary', {}).get('byArea', {}), ensure_ascii=False)}）。

## 调用与安全

- 所有真实只读调用统一经 `tools/eteams_api.mjs` 网关：文件锁（同一时刻仅一个进程使用浏览器页）、串行、默认 350ms 间隔、只允许 GET/POST + `/api/` 只读端点前缀、写动词黑名单、每次调用记录 `logs/api-calls.jsonl`、响应原样落盘 `evidence/api-calls/`；不保存 Cookie/Token/请求头。
- 禁止/规避的写接口（历史记录）：`saveForm`、`saveFormAndLayout`、`deleteForm`、`updateFormStatus`、`copyForm`、`xmlImport`、`publish`、`saveConditionSet`、`saveTemplate/editTemplate/deleteTemplate/importDataTemplate`、`chart/checkin` 等；`saveConditionSet` 曾在人工打开出口条件设计器时由前端自动触发过一次（未确认保存任何修改），批量采集器从未调用。
- 失败探测（历史记录）：6 项（GET 方法 405、缺 paramGroupId 500 等），详见 `agents/06-automation/api-registry.json.failedProbes`。

## 核心接口分组（全部 api_verified）

| 分组 | 接口 |
| --- | --- |
| 表单目录/分组 | `POST /api/workflow/core/form/formmanage/getFormPage`、`POST /api/formdatareport/form/formmanage/getFormPage`、`.../getFormCategories`、`POST /api/{{module}}/form/formmanage/getForm` |
| 新旧识别 | `POST /api/{{module}}/form/core/checkNewForm` → `data.newForm` |
| 新版设计器 | `POST /api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner`、`GET /api/{{workflow|formdatareport}}/form/builder/getFormLayout?formId=` |
| 老版设计器 | `POST /api/{{module}}/form/old/findPreviewFrom`（form-urlencoded）、`POST /api/{{module}}/form/old/findFieldLayoutList` |
| 模板 | `POST /api/form/datasources/queryDataSourcesByTemplateId/{{id}}`、`POST /api/form/datasources/queryDataTemplateById`、`POST /api/formdatareport/biaoge/queryDateDetailsByDetails` |
| 字典 | `POST /api/form/local/formComponent`、`POST /api/{{module}}/form/field/manage/list/all/fields`、`POST /api/{{module}}/business/listBusinessField`、`GET /api/ebuilder/coms/component/list?pageId=&module=WORKFLOW|FORMDATAREPORT&returnCompTmpl=1` |
| 公式（本轮新增） | `POST /api/excel/formula/detail {{formulaId}}`、`POST /api/excel/formula/funcList {{}}`、`POST /api/excel/formula/search/category/list {{}}` |
| 流程 | 27 个只读接口（列表/基础/XML/节点/菜单/布局/字段/权限/操作组/连线/条件），详见 `agents/04-workflows/workflow-schema.json.apiRegistryRef` 与 `eteams-workflow-export/api-catalog.json` |

## 本轮真实只读调用记录

- 网关调用日志：`logs/api-calls.jsonl`（含 `getFormPage` 连通性测试、50 个公式详情、公式函数列表与分类、4 个未解析目标 `getForm` 核查、2 次只读页面 JS 探测）。调用总数见 `EVIDENCE_INDEX.json.gatewayCalls`。
- 其他网络与前端静态证据：`eteams-form-export/evidence/*.json`（表单管理页/新版设计器抓包）与 `evidence/frontend/`（14 个前端 JS）。
''')

diff = c01['designer-version-diff.json']
w('03-DESIGNER-SPEC.md', r'''# 03 — 新旧版设计器配置规范

机器可读：`registries/designer-version-diff.json`、`registries/control-registry.json`、`registries/control-property-registry.json`。证据根：`eteams-form-export/raw/forms/`（1215 文件 / 11.64MB）与 `normalized/forms/`（180 个）。

## 1. 版本判定与规模

- 判定：`POST /api/{module}/form/core/checkNewForm {formId, module}` → `data.newForm`（与 `getBaseInfoForFormDesigner.data.newDesigner` 交叉校验）。
- 启用 157：**新版 115 / 老版 42**；已删除 23：新版 2 / 老版 21。新版 55 种组件类型（含容器），老版 41 种 componentKey。

## 2. 新版设计器（data.formLayout）

```text
data.formLayout
├── id / name / describe / formStyle{styleDetail,...} / multipleLayoutId / updateTimeStamp
└── pageLayouts[]  (layoutType=FLOW|..., terminalType=PC, pageId, comps[])
    └── comps[]  扁平数组
        ├── id, type, category, package (@weapp/formbuilder|@weapp/ebd...), prop, refModule,
        │   refBusinessId, applyStyle, isCover, tenantKey
        ├── flow: {parent, nodes[], linkedNodes{slot:nodeId}, nodeId}   ← 容器树
        └── config: { ...字段全部属性... }
             ├── fieldId, dataKey/columnName, name/title, type, componentKey, formId
             ├── required, readOnly/disableEdit, display, isHideTitle, layout{hidden,wrapped,selected}
             ├── maxLen, typeLen, defaultVal/isDefault/content, options[]
             ├── express | ffExpress (公式引用 {name,id}；正文用 /api/excel/formula/detail)
             ├── conditionOperate, filterParams, filterQueryParams, filterIsNull (关联筛选)
             ├── validation 键: required/typeLen/maxLen/isUnique/regular/customcheck...
             └── 组件级 eventGroup (11 处), comButton (键存在但全空)
```

- 字段属性计数：启用字段 rawConfig 顶层属性名去重 281 个；控件类型 ↔ typeRaw 精确映射表见 `control-registry.json.typeMapping`（如 `FormData→FormComponent`、`Number→NumberComponent`、`Date→DateComponent`、`DetailTable→DataTable`、`SubTable→SubTableControl`）。
- 布局容器：`InternalContainer`(1489)、`ColumnTwo`(280)、`ColumnThree`(147)、`Collapse`(60)、`MultiColumn`(26)、`Container`/`Frame`/`TabControl`/`CustomPage` 等；装饰：`Paragraph`(67)、`DivideLine`(11)、`SimpleText`(9)、`Monitor`(33)。

## 3. 老版设计器（findPreviewFrom / findFieldLayoutList）

```text
top: {formId, formLayout, form, isSubcompany}
formLayout: {id, form, name, describe, layoutType, colorScheme, layoutDetail(JSON string), operator,
             createTime, updateTime, multipleLayoutId, formLayoutMultiple, virtualLayout, formId, dataCrossLayout}
layoutDetail (JSON 解析后):
{jsCode, size, index, title, componentKey, order, layoutDetail[] 嵌套}
  └── 节点: componentKey (Text/Select/NumberComponent/DateComponent/FormComponent/DataTable/SubTableControl/ColumnPanel/Fold/Option/...)
           内联属性: fieldId, title, required("true"/"false" 字符串), isReadOnly, isMust, isDefault, content,
                     options[], express{...}, condition{...}, regular, customcheck, relateField, relateMultiple,
                     layoutDetail(子节点), titleLayout, ...
fields.json: {formId, fieldLayoutList[]: {id, fieldId, fieldType, layoutId, parentId, layoutDetail(JSON string)}}  ← 字段布局与 express 正文
```

- 关键差异：新版是**扁平 comps + flow 引用**、属性集中在 `config`、布尔为原生 boolean；老版是**嵌套 layoutDetail 树**、属性平铺、布尔多为字符串 `"true"/"false"`、`layoutDetail` 为转义 JSON 字符串、公式 `express` 部分内联 `formula` 正文。
- 老版权重表单：`合同台账`（biaoge 7962678682880711187）38 字段 + 4 个 `SubTableControl`（收款记录/批量收款记录/开票记录/退款记录，老版 normalized 漏收，见 07/08 与 `external-detail-schema.json`）。

## 4. 数据口径与已知缺口

- 表单目录：`getFormPage` pageSize=200 一次取全；workflow 含已删除（isDelete=1 共 23），biaoge 无已删除记录。
- 老版 `preview.json` 是 `{formId, formLayout, form, isSubcompany}` 无外层 code/msg；新版 `layout.json` 为 `{code,msg,status,data,fail}` 包裹。采集器需分别适配。
- 新版字段级显隐/必填联动条件未在布局响应中发现（`condition`/`displayFormula` 非空为 0），是否由独立接口保存：not_verified。
- 3 个已删除表单 layoutDetail 为空、2 个已删除表单 form=null（均非启用表单），见 15。
''')

reg = c01['control-registry.json']; propreg = c01['control-property-registry.json']; defaults = c01['control-defaults.json']
lv = reg.get('summary', {})
ctrl_items = reg.get('items', [])
used = sorted([x for x in ctrl_items if x.get('usedInEnabledForms')], key=lambda x: -x['usage']['enabledFieldCount'])
rows = '\n'.join(f"| {x['controlType']} | {'/'.join(x.get('names') or []) or '-'} | {x['behavior']} | {x['usage']['enabledFieldCount']} | {x['usage']['enabledFormCount']} | {','.join(x.get('designers') or [])} | {x['verificationLevel']} |" for x in used[:50])
w('04-CONTROL-SPEC.md', f'''# 04 — 控件与属性注册表

机器可读：`registries/control-registry.json`（{reg.get('summary', {}).get('totalEntries')} 条，含平台注册 414 组件）、`control-property-registry.json`（字段控件 46 类 rawConfig 属性 + 新版 55 类 / 老版 41 类组件属性）、`control-defaults.json`、`control-evidence-index.json`。

## 1. 口径

- **启用业务字段控件 43 类**（157 表单 2655 字段 `controlType` 去重）；**含已删除共 46 类**：仅已删除表单出现的 3 类为 `Switch`、`EinvoiceComponent`、`PositionComponent`（各 1 字段）。
- **设计器组件**：新版 `comps[].type` 55 类（含布局容器/装饰）、老版 `componentKey` 41 类。
- **平台注册**：`allFields.json` 414 个（prop=EB 244 / FORM 100 / 未标 70；含企业浏览器 EB 插件组件与容器）；`formComponent.json` 设计器组件池 12 组；`designerComponentList.json` 175 个 ebuilder 组件。已注册但未在业务表单字段出现的条目全部保留在 `control-registry.json`（`usedInDesignerOnlyNotInForms=true`）。
- **系统字段**：workflow 15 个（`REQUEST_ID` 流程ID 等，`formField=false` 仅查询/数据联动场景）、biaoge 1 个（`reportId` 上报id）。

## 2. 启用字段控件 Top 50（按字段数）

| 控件 controlType | 名称 | 行为类别 | 启用字段 | 启用表单 | 设计器 | 验证等级 |
| --- | --- | --- | ---: | ---: | --- | --- |
{rows}

## 3. 属性定义

- 语义属性（跨控件通用）：`required/isMust`、`readOnly/isReadOnly/disableEdit`、`hidden/display/isShow/isHide`、`defaultValue{{isDefault,content,defaultExtend}}`、`options[]{{name,valueKey,order,defOption,other,children}}`、`validation`（见 06）、`condition`（见 06）、`formula`（ffExpress/express，见 06）、`layout/titleLayout/columnRatio/columnName/labelObj/styles`、`templateId/dataTemplateId`、`relation`（见 07）。
- 逐控件属性出现频次/类型/样本值：`control-property-registry.json.items[]`（每个属性含 presentCount/presentRatio/dataTypes/examples/jsonPath/verificationLevel）。
- 新版布局组件属性：`newLayoutComponentProperties[]`（topLevelKeys / configKeys / sampleConfigValues / packages / categories / props）；老版 `oldLayoutComponentProperties[]`。
- 默认值：`control-defaults.json`（字段级 required/readOnly/hidden/hasDefault/option 统计 + rawConfig 标量属性占比≥60% 的主导默认值，标 sample_verified；**不是**平台 schema 出厂默认——出厂默认未获取，列 needs_experiment）。
- 验证等级分布（registry items）：{json.dumps({k: v for k, v in collections.Counter(x['verificationLevel'] for x in ctrl_items).items()}, ensure_ascii=False)}。

## 4. 已知限制

- 414 注册组件与 55/41 设计器组件仅按 type 精确匹配，EB 业务插件组件的表单字段语义未逐一验证（static_verified 仅注册存在）。
- 属性枚举值（category 码、applyStyle、displayType 等）未完整解析；前端默认 props 未逐组件抽取（后续可用 `evidence/frontend/newdesigner/*.js` 增强）。
- old 字符串布尔 `"true"/"false"` 在标准化时已归一化为布尔，但 rawConfig 保留原始字符串。
''')

w('05-FORM-CONFIG-SPEC.md', '''# 05 — 表单配置规范

机器可读：`registries/control-registry.json`、`registries/control-property-registry.json`、`registries/formula-registry.json`、`registries/relation-type-registry.json`、`registries/subtable-schema.json`。

## 1. 表单身份与基础信息

- 目录条目：`formId`、`name`、`module(workflow|biaoge)`、`status(enable/...)`、`deleted(bool)`、`designer(new|old)`、`designerLabel`、`categoryId/categoryName`、`formType`、`tableName`、`createTime`、`creator`（ID）、`layoutId/layoutMultiId`、`pageVersion`。
- `getForm`（`{module, form:{id}`）：`data.id/name/dataCount/systemTable/form.{name,status,describe,orgId,...}`；对停用/目录外表单也可查询（见 15）。
- 校验：`checkNewForm` → `newForm`。

## 2. 字段模型（标准化后统一表达）

`fields[]`：`fieldId`、`name`、`code`（新版 dataKey/columnName；老版字段无 code 时以 fieldId 兜底）、`controlType`、`typeRaw`、`required`、`readOnly`、`hidden`、`display`、`defaultValue{isDefault,content,defaultExtend}`、`options[]`、`optionCount`、`templateId`、`maxLen`、`format`、`placeholder`、`describe`、`subTableId`、`groupTitle`、`order`、`formula`、`conditions`、`validation`、`relation`、`rawConfig`（完整原始属性）。

- 启用表单字段 2655（workflow 1211 / biaoge 1444）；子表字段 216。
- 字段分组/布局：新版由 `comps[].flow` 容器树 + `Collapse/Fold` 标题节点表达；老版由 `layoutDetail` 嵌套与 `Fold/ColumnPanel` 表达；`normalized.pages[]` 与 `fields[].groupTitle` 是归一化后的分组表达。
- 字段级元数据（启用字段）：required 命中、readOnly、hidden、defaultValue、options 等统计见 `control-defaults.json.items[]`。

## 3. 系统字段与普通业务字段

| 维度 | 业务字段 | 系统字段（businessSystemFields） |
| --- | --- | --- |
| 来源 | 表单设计器字段（fields.json / layout comps） | `/api/{module}/business/listBusinessField` |
| 数量 | 2655（启用） | workflow 15 / biaoge 1 |
| 示例 | 合同类型/金额/客户等 | workflow：流程ID(REQUEST_ID)、流程名称、申请人、所属部门等；biaoge：上报id(reportId) |
| 可删除/可编辑 | 是（设计器） | 否（`delete=false`, `formField=false`，仅用于查询/数据联动场景） |
| 出现形态 | 字段控件 | 不在设计器字段列表中作为可编辑字段，仅作为查询/联动数据源 |

## 4. 表单↔流程绑定

- 绑定位于流程 `basic.baseSet.data.data.formId`（数组 `[{id,name,state,module,...}]`）与 `basic.relateForm.data.formId`；66 流程绑定 66 不同表单，63 在目录（56 workflow + 7 biaoge），3 个停用/上报卡片表单（见 15）。一表多流程 0；启用表单被绑定 63（40.13%）、独立 94。

## 5. 数据源模板（表单级选项集）

- 8 模板 / 72 选项 / 72 引用边，详见 07 与 `registries/datasource-template-registry.json`。
''')

freg = c02['formula-registry.json']; ffunc = c02['formula-function-registry.json']; fmap = c02['formula-field-mapping.json']; fev = c02['form-event-registry.json']; flink = c02['field-linkage-registry.json']; fval = c02['validation-rule-registry.json']
s = freg.get('summary', {})
w('06-FORMULA-LOGIC-SPEC.md', f'''# 06 — 公式、联动及表单业务逻辑规范

机器可读：`registries/formula-registry.json`（{s.get('formulaFields')} 公式，全部正文 api_verified）、`formula-function-registry.json`（{ffunc.get('summary', {}).get('functionCount')} 函数）、`formula-field-mapping.json`、`field-linkage-registry.json`、`validation-rule-registry.json`、`form-event-registry.json`。

## 1. 公式正文获取（关键结论）

- 新版布局只给引用：`comp.config.ffExpress = {{name, id}}`（部分字段用 `express` 同构）；老版 `node.express = {{excute, name, id, formula?, parameters[]}}`（4/6 内联正文）。
- **正文只读接口**：`POST /api/excel/formula/detail`，请求 `{{"formulaId":"<id>"}}`，响应 `resultJson.data`：
  - `expressSql`（新版规范化公式）、`expressSqlOld`（旧版兼容公式）
  - `parameters[]`：`fieldId, formId, properKey, title, name, module, parent, formulaParentVarList, ...`
  - `returnType`、`dataSources[]`、`module`、`name`、`id`
- 全部 **{s.get('formulaFields')}** 个公式字段（去重公式 ID {s.get('uniqueFormulaIds')} 个；新版 {s.get('byDesigner', {}).get('new')} / 老版 {s.get('byDesigner', {}).get('old')}）**{s.get('bodyFromApi')}/{s.get('formulaFields')} 获取到正文**；证据 `evidence/api-calls/a02-formula/details/fd-<id>.json`。
- 示例：`{{【华】业务台账（测试）.累计已收款}}/{{【华】业务台账（测试）.实际应收金额}}*100`（returnType=Number）。

## 2. 公式函数注册表

- `POST /api/excel/formula/funcList {{}}` → **{ffunc.get('summary', {}).get('functionCount')}** 个函数 / **{len(ffunc.get('summary', {}).get('groups', []))}** 组：{ '、'.join(f"{g['group']}({g['count']})" for g in ffunc.get('summary', {}).get('groups', [])) }。
- 字段：name、chineseName、description、example、result、formatString、paramDescs、paramCount、paramStatuses、returnType、type、validForm。
- 采集公式中实际使用：{ '、'.join(f"{x['name']}×{x['count']}" for x in ffunc.get('usageRanking', [])[:12]) }（全部命中注册表）。

## 3. 字段引用与映射

- 正文引用语法 `{{表单名.字段标题}}`（新版 expressSql）与 `{{当前数据.字段标题}}`/`{{流程表单名.字段标题}}`（旧版 expressSqlOld）；同时 parameters[] 提供精确 fieldId/formId/properKey。
- 参数引用 {fmap.get('summary', {}).get('parameterRefs')} 条：normalized 中可解析 {fmap.get('summary', {}).get('paramRefsResolvedInNormalized')}、目标字段不在目录/已删除 {fmap.get('summary', {}).get('paramRefsUnresolved')}、无 formId（当前数据）{fmap.get('summary', {}).get('paramRefsNoForm')}。支持子表/跨表/跨模块（workflow↔biaoge）引用。

## 4. 条件联动、校验、事件、按钮

- **老版字段条件规则**：`conditions.condition = {{ruleValue, operate(and/or), fields[{{fieldId, operate(in/eq/...), values[]/select}}]}}`，73 个字段（sample_verified）；操作符与样本见 `field-linkage-registry.json`。
- **关联筛选条件**：两版均大量存在 `conditions.filterParams / filterQueryParams`（JSON 字符串：`filterFormDatas[{{sourceType:variable|constant, term:eq|in..., sourceFile, fieldId, com_key, ids[]}}]`，新版 160 字段、老版 35 字段）。
- **新版字段级显隐/必填/只读条件**：117 个新版布局响应中未发现非空 `condition` / `displayFormula` / `displayFormulaHiddenEmpty` 配置；是否存在独立接口保存：**not_verified**。
- **校验**：`validation` 活跃规则计数见 `validation-rule-registry.json`（required/isMust、typeLen/maxLen/maxlen、regular/regx、customcheck（老版自定义校验串）、isUnique/unique、maxNum/minNum）。布尔在旧版为字符串。
- **按钮**：normalized `buttons` 全 0；新版布局 `config.comButton` 键存在 11 处但均为空数组；老版 `layoutDetail.jsCode` 非空 0 → 未发现真实自定义按钮配置样本（not_verified）。
- **事件**：新版组件 `config.eventGroup` 11 处（4 表单），结构 `[[{{type:"CLICKDATA", name:"单击每一条数据", events:[{{type:"NewPage", linkInfo:{{page:{{pageId:"ApprovalDetail",pageName:"流程详情",pageType:"SYSTEMPAGE",openMode:"5"}}, params:[...]}}]}}]]`；**未见表单级事件/业务规则对象**；前端 `form_button_config.js/form_config.js/form_builder.js` 仅为 UI 静态证据。
- 表单级业务规则接口：未发现（not_verified / needs_dependency）。
''')

rtype = c03['relation-type-registry.json']; ext = c03['external-detail-schema.json']; subt = c03['subtable-schema.json']; dg = c03['dependency-graph.json']; un = c03['unresolved-dependencies.json']
w('07-RELATION-SPEC.md', f'''# 07 — 关联字段配置规范

机器可读：`registries/relation-type-registry.json`、`relation-property-registry.json`、`external-detail-schema.json`、`datasource-template-registry.json`、`dependency-graph.json`、`unresolved-dependencies.json`。

## 1. 类型与行为判定（按真实 JSON 结构，不按名称）

| 类型 | 控件/编码 | 行为 | 存储数据 | 数量（启用） | 验证等级 |
| --- | --- | --- | --- | --- | --- |
| external_related_detail | FormComponent | 引用数据 + 动态过滤 + 字段映射 | 否（保存被引用记录 ID/展示值） | 235 字段（211 去重对，跨应用 76） | cross_sample_verified |
| relation_subtable_display | SubTable(新)/SubTableControl(老) | 动态查询展示多条记录列表 | 否 | 19 控件（新 12 / 老 7；11 表单） | api_verified |
| embedded_subtable | DetailTable(新)/DataTable(老) | 主表内嵌多行明细 | 是 | 30（新 17 / 老 13） | cross_sample_verified |
| other_relation | CustomerComponent/ContactComponent/Task/Document/Clue/Chance/... | 外部业务对象引用（CRM/协同） | 否 | 174 字段 | cross_sample_verified |
| related_workflow | Workflow | 引用审批流程/流程绑定表单 | 否 | 14 字段（4 目标为空） | sample_verified |
| datasource_template | DataSource / templateId | 动态查询选项模板 | 否 | 13 DataSource 字段；8 模板 | sample_verified |

## 2. 外部关联明细（FormComponent）

- `relation` 对象：`kind=external_related_detail`、`targetFormId/targetFormName`、`filterParams`、`filterQueryParams`、`conditionOperate(and/or)`、`isAllFormData`、`fieldIds`、`selectColumn`、`columnFields`、`relateField`、`dataTitle`、`isAddForRelation`。
- 过滤结构：`filterParams = {{"filterFormDatas":[{{"sourceType":"variable","term":"eq","sourceFile":"<本表字段>","fieldId":"<目标字段>","com_key":"Text"}}]}}`；常量过滤 `sourceType=constant, ids[]`。
- 语义：单条引用 + 动态过滤查询目标记录（不复制业务数据）；`dataTitle` 指定展示字段（如 name）。
- 目标 Top：地址池 3155597513032468371（88 引用）、合同台账 7962678682880711187（84）、代理商价格库 4742640425541872793（15）。
- 14 个字段目标为空 → 空配置占位（见 15）。

## 3. 合同台账（7962678682880711187）外部关联明细案例

- **4 个 SubTableControl**（关联子表展示，非内嵌子表、不存储数据）：
  - 收款记录 → 收款登记单 1622678715168511432
  - 批量收款记录 → 批量收款登记 5215406004536154952
  - 开票记录 → 发票申请 7412562138404652952
  - 退款记录 → 退款与业务支出申请表 798762169432637464
- 结构：`title, sformId, formName, smodule=workflow, workflowId, fieldIds[]("fieldId_标题" 显示列), filterParams, filterQueryParams, conditionOperate, filterIsNull, orderContent, showNumCount, isShow, isFilterSub`。
- 另 7 个 FormComponent 外部关联字段（地址编号新池/原池→地址池、关联原合同台账→自引用、待转让公司→转让公司 1476375813087611457、关联标准/中介/终端定价→代理商价格库）与 2 个 other_relation（关联客户/关联中介）。样本：`samples/contract-ledger-subtable-controls.json`、`samples/external-related-detail-sample.json`。

## 4. 数据源模板

- 8 个模板（如 地址池状态 11 选项），72 选项、72 字段引用边；三接口：`queryDataSourcesByTemplateId/{{id}}`、`queryDataTemplateById`、`queryDateDetailsByDetails`；模板可被字段 rawConfig `templateId/dataTemplateId` 引用。

## 5. 依赖图与循环

- 扩展图：{dg.get('summary', {}).get('totalEdgesExtended')} 边 = 基础 {dg.get('summary', {}).get('totalEdges')} + 新增 SubTableControl 展示边 {dg.get('summary', {}).get('relationSubtableDisplayEdges')}（解析目标 {dg.get('summary', {}).get('relationSubtableDisplayResolvedEdges')}）；自环 {len(dg.get('selfLoops', []))} 个（合同台账自引用）；检测到业务互引环路组 {dg.get('summary', {}).get('cycleCount')} 组。
- 既有依赖图未含 SubTableControl（AUD-02），本知识库已修订口径：内嵌存储子表 30 + 关联子表展示 19。
''')

w('08-SUBTABLE-SPEC.md', f'''# 08 — 子表配置规范

机器可读：`registries/subtable-schema.json`（内嵌存储子表 {subt.get('summary', {}).get('embeddedSubtables')} 个：新 {subt.get('summary', {}).get('new')} / 老 {subt.get('summary', {}).get('old')}，子表字段 {subt.get('summary', {}).get('totalSubFields')}）与 `registries/external-detail-schema.json`（关联子表展示 19 个）。

## 1. 两种“子表”必须区分

| 维度 | 内嵌存储子表（DataTable / DetailTable） | 关联子表展示（SubTableControl / SubTable） |
| --- | --- | --- |
| 数据存储 | 是，主表 1:N 子表字段随主记录存储 | 否，仅保存显示列/筛选条件，运行时动态查询其它流程表单提交记录 |
| 新版编码 | `type=DetailTable`, `componentKey=DataTable` | `type=SubTable`, `config.dataset={{id,text,type:LOGIC,module,groupId}}, componentKey=SubTableControl` |
| 老版编码 | `componentKey=DataTable` | `componentKey=SubTableControl`（仅存在于 preview.layoutDetail；老版 normalized 漏收 7 个） |
| 数量 | 30（新 17 / 老 13；涉及启用表单 28 个含两类子表） | 19（新 12 / 老 7；11 表单，其中合同台账 4 个） |
| 关键配置 | subFormId/subTableId、dataKey、thArray、defaultRows/maxRows、allowAdd/allowDelete、defaultPageSize/enablePaging、totalLine、frozenColumn、fieldWrites/fieldReads | sformId/dataset、fieldIds 显示列、filterParams/filterQueryParams、conditionOperate、orderContent 排序、showNumCount、isShow、eventGroup（行事件） |

## 2. 内嵌子表结构

- 主表 `formId` 与子表 `subFormId/subTableId` 关联；子表字段是独立字段定义（formId=子表 subFormId 或父表 fields[] 中 subTableId 指向），启用子表字段 216。
- 新版 DetailTable config 关键键：`showSerial, type, thArray, subFormId, layoutDetail, componentKey, flow, layout, name, dataKey, formId, showOrder, describe, placeholder, title, dataCount, order, tableName, isImport, allowDelete, defaultPageSize, duplicatedField, enableCardEdit, defaultRows, allowAdd, frozenColumn, totalLine, mergedFields, enablePaging, isNewVersion`。
- 老版 DataTable 节点属性：`showSreial/NOShow, defaultRows, totalLine, title, required, subFormId, thArray, maxRows, fieldWrites, componentKey, order, formId, fieldReads, relateMultiple, isImport, isDran, frozenColumn, isNewVersion, requiredRows, tempId`。

## 3. 关联子表展示（SubTableControl）

- 新版 SubTable 通过 `dataset` 指向 workflow 报告数据集（如 `{{id:"1258206572074639378", text:"【华】收款登记单", module:"workflow", type:"LOGIC"}}`），支持 `bindLinkToDataSet`、`customPage/customPageSize`、`hideDatasetTopBtns`、`hideForNoData`、`eventGroup`（如 CLICKDATA→NewPage 流程详情）。
- 老版 SubTableControl 详见 07 合同台账案例与 `samples/contract-ledger-subtable-controls.json`。
- 子表中“收款记录/批量收款记录/开票记录/退款记录”等属于关联子表展示，不是内嵌子表——迁移时必须按“关联列表/引用查询”语义处理，不能当明细表建子表模型。
''')

ws = c04['workflow-schema.json']; wn = c04['workflow-node-registry.json']; we = c04['workflow-edge-schema.json']; wcnd = c04['workflow-condition-schema.json']; wp = c04['workflow-participant-registry.json']; wperm = c04['workflow-permission-schema.json']; wact = c04['workflow-action-registry.json']; wfm = c04['workflow-form-mapping.json']
w('09-WORKFLOW-SPEC.md', f'''# 09 — 审批流程配置规范

机器可读：`registries/workflow-schema.json`、`workflow-node-registry.json`、`workflow-edge-schema.json`、`workflow-condition-schema.json`、`workflow-participant-registry.json`、`workflow-permission-schema.json`、`workflow-action-registry.json`、`workflow-form-mapping.json`。证据根：`C:/Users/imac/Desktop/泛微/eteams-workflow-export/`（66 workflow JSON，内嵌原始接口响应；27 个已验证只读接口）。

## 1. 规模（独立复核）

- 66 流程（启用 60 / 停用 6；6 分类；自由流程 7；wfSymbol 全空）；complete 66；单版本（getAllVersionInfo 仅 1 版本）。
- 节点 **339**：发起 65 / 审批 183 / 确认 25 / 结束 66；仅这 4 类节点类型（`nodeItems` 节点类型选项同）。
- 连线 **301**：条件连线 **34**（`hasCondition=true`，AUD-03 与旧报告“35”差 1，以 links 明细为准）、默认出口 {we.get('summary', {}).get('default', '-')}、退回出口 {we.get('summary', {}).get('reject', '-')}。
- 操作组 347 / 操作者规则 507；字段权限节点 241、无独立权限节点 98；节点菜单 topmenu 5 + moremenu 20（每节点模板，含 hidden 菜单共 56 类 menutype）；流程 4742760985896824065（日营业报告）`getXml` 缺失（0 节点 0 连线）。
- 流程↔表单：63/66 解析（95.45%）；biaoge 7 / workflow 56；一表多流程 0；3 个未解析表单均存在但停用（见 15）。

## 2. 流程 JSON 结构与基础配置

`workflowId, workflowName, listInfo{{workflowId,name,categoryId,categoryName,belongType,status(1启用/5停用),statusText,isFree,orderId,desc}}, collection, basic{{baseSet,versions,judgeHasHistory,refInfo,orgControl,relateForm}}, structure{{nodes,links}}, nodes[], links[], rawFiles[]`

- `basic.baseSet.response.data.data`：`workflowName, workflowDesc, workflowType, isFree, isLock, status, wfSymbol, formId:[{{id,name,state,module,formType}}], relateForm, relateFormMode, createPcShow/createMobileShow, stopFlowData, ...`。
- 表单绑定：`baseSet.data.formId[0].id`（主绑定表单），`relateForm.data.formId` 兼容；未绑定时为 '0'。

## 3. 节点

- 结构：`nodeId,nodeName,nodeType,nodeTypeName,nodeAttribute(0),operatorNameStr,hasAddAction,position,xmlAttrs,config{{nodeSet,nodeMenu,nodeLayout,nodeItems,nodeLinks,nodeFlowFields}},operatorGroups[],fieldPermission,fieldPermissionSummary`。
- 节点类型：0 发起（65）、1 审批（183）、2 确认（25）、3 结束（66）。**无独立抄送/自动执行/条件网关/并行网关节点**：条件分支由连线条件表达；并行由节点多出口/多入口表达；抄送/传阅/征询由节点菜单操作表达。
- 每节点固定六类配置响应；nodeSet.data 键集合（节点名称/审批人/超时/表单等）、nodeLayout（布局与权限绑定）见 `workflow-schema.json`。

## 4. 连线与条件

- `links[]`：`linkId, linkName, source, target, hasCondition, isDefault, isReject, orderId, conditionKey, raw, config, conditions[]`。
- `conditions[]`：`{{conditionId, conditionCn（中文表达式，如 "(印鉴需求 等于 '均不需要')" ), conditionName, sqlwhere, source}}`；`config.conditionSet/conditionList` 为原始响应（conditionList 表格 pageUid=condition）。
- 运算符统计：{wcnd.get('summary', {}).get('operatorsInExpressions', {})}；34 条条件明细见 `workflow-condition-schema.json.items`。

## 5. 参与者（操作者规则）

- 操作组 `{{groupId, groupName, ruleCount, detail(原始 getOperatorGroupList 响应)}}`；规则字段：`groupType, orSignType, orSignNum, executeOrders, isLastCycle, conditionId, objLevelType, excludeSet, ...`。
- groupType 分布：{wp.get('summary', {}).get('groupTypeDistribution', {})}。
- 动态：上级逐级审批 23、表单字段(人员) 4、指定部门(属于) 85、指定群组(属于) 29、指定岗位/职级/兼职岗位 8、流程发起人 67；静态：指定人 261、所有人 30。人员姓名/ID 已脱敏，仅保留类型与计数。

## 6. 字段权限与操作

- 字段权限：`formId, permissionId, allFieldIds[], writeFieldIds[], readFieldIds[], disabledWriteFieldIds[], defaultPropFieldIds[], readonlyFieldCount, fieldList[], initPermissionDetails`；98 节点 permissionid 为空（无独立配置）。
- 操作：`nodeMenu` 返回 topmenu/moremenu/hidemenu 菜单项（menutype/defaultName/useable/disable/...）；驳回由 `links[].isReject=true` 的退回出口表达；撤回/转办/加签/委托/抄送/传阅/征询/督办/催办/批示由菜单类型（FORWARD/FORWARD_BACK/AGENT_BACK/CC/CIRCULATE/CIRCULATE_BACK/REPLY/REMIND/SUPERVISE/INSTRUCTION 等）表达。菜单完整清单见 `workflow-action-registry.json.menuRegistry`。
''')

w('10-VIEW-LIST-SPEC.md', '''# 10 — 视图及列表配置规范

机器可读：`registries/view-schema.json`、`registries/application-schema.json`。

## 结论（诚实分级）

- **未发现全局“表单视图/业务列表字段/筛选/排序/统计分组”独立持久化配置对象或只读列表接口**（not_verified）。本轮采集的表单/流程 raw 响应、前端 JS 中均无表单视图配置结构。
- **已 api_verified 的仅有组件级展示配置**：
  - `SubTableControl`（新版 SubTable / 老版 SubTableControl）：`fieldIds[]` 显示列、`orderContent` 排序、`showNumCount` 计数、`filterParams/filterQueryParams` 筛选、`isShow` 显示、`eventGroup` 行事件、`comButton` 行按钮（键存在但全空）。
  - `FormComponent` 关联字段：`filterParams/filterQueryParams` 过滤目标数据。
- **仅前端静态线索（static_verified，未调用）**：报表/统计接口 `/api/formdatareport/formreportdatastat/{queryNumberFieldStats,findRowListStatForSubTableControl,queryScanFormDatas}`、`/api/workflow/flowdatastat/findRowListStatForSubTableControl`、`/api/workflow/report/appformstat/listWorkFlowStatData`；eBuilder 页面 `/api/ebuilder/app/view/info`、`/api/bs/ebuilder/page/list`；cusapp 应用页面/菜单。
- 应用/分组：表单模块 workflow/biaoge 与表单分组 8 组已验证（见 01）；应用包/菜单/使用范围 not_verified。

## Schema（组件级，api_verified）

| 属性 | 所属 | 类型 | 说明 |
| --- | --- | --- | --- |
| displayColumns(fieldIds) | SubTableControl | string[] | 显示列（老版为 "fieldId_标题" 字符串数组；含系统列 FRCREATOR/FRCREATETIME/FRSTATUS 等） |
| orderContent | SubTableControl(老) | string/object | 列表排序配置 |
| showNumCount | SubTableControl | boolean | 显示记录条数 |
| filterParams/filterQueryParams | SubTableControl / FormComponent | JSON 字符串 | 动态查询筛选条件（变量/常量） |
| conditionOperate | 关联/子表 | "and"/"or" | 多条件组合方式 |
''')

w('11-AUTOMATION-SPEC.md', '''# 11 — 自动化配置规范（自动化规则/定时任务/通知/打印）

机器可读：`registries/automation-schema.json`、`registries/print-template-schema.json`。

## 结论

- **自动化规则 / 定时任务 / 触发器 / 通知模板 / 打印模板**：在已采集的 180 表单+66 流程 raw 响应、29 个前端 JS 中均**未发现**独立配置对象或只读接口 → `not_verified`（未发现证据不等于平台不存在；可能位于未采集模块）。
- **已证实的相关配置（api_verified / sample_verified）**：
  1. 新版设计器**组件级事件** `config.eventGroup`：11 处 / 4 表单，布尔 `[[{{type:"CLICKDATA", name:"单击每一条数据", events:[{{type:"NewPage", linkInfo:{{page:{{pageId:"ApprovalDetail",pageName:"流程详情",pageType:"SYSTEMPAGE",openMode:"5"}}, openMode:"5", params:[{{name:"id", type:"FORMFIELDS", value:{{id:"id", content:"数据ID", type:"id"}}]}}]}}]]`（sample_verified）。
  2. 流程节点菜单通知相关项：`MESSAGE_SET`（消息接收设置）、`REMIND`（催办）、`SUPERVISE`（督办）等（api_verified，属于节点操作权限/菜单）。
  3. 表单字段级公式/条件/校验（见 06），属于表单业务逻辑，不是独立自动化引擎。
- **前端静态线索（未验证）**：`/api/bs/sms/getDefaultSignForNotice`（短信签名）；`/api/workflow/list/customset/flowOpenType`（流程列表自定义设置）。
- **待平台实验**：若需确认打印模板/视图/自动化，可在测试租户进行只读网络抓包或在实验应用新建配置后观察保存请求（本阶段不做写入）。
''')

w('12-PERMISSION-REF-SPEC.md', '''# 12 — 权限引用规范

机器可读：`registries/permission-reference-schema.json`。

## 原则

仅研究**配置引用结构**，不采集组织/人员/权限明细；交付物中人员姓名/ID 已脱敏（仅类型与计数）。

## 已 api_verified 的引用结构

- **流程节点字段权限**（`bridgeform/getFieldPermissionViewDataById`）：`formId, permissionId, allFieldIds[], writeFieldIds[], readFieldIds[], disabledWriteFieldIds[], defaultPropFieldIds[], readonlyFieldCount, fieldList[], initPermissionDetails`；241 节点有返回，98 节点无独立 permissionId。
- **流程参与者引用**（`getGroupList` / `getOperatorGroupList(paramGroupId)`）：`groupType` 枚举 11 类（指定人/指定部门(属于)/流程发起人/所有人/指定群组(属于)/上级逐级审批/指定岗位/表单字段(人员)/指定职级/指定兼职岗位(属于)/指定岗位(属于)）；部门/群组/岗位/职级以 ID 引用；或签/会签 `orSignType/orSignNum`、执行顺序 `executeOrders`、条件参与者 `conditionId`、排除 `excludeSet`。
- **系统字段引用**：workflow 15 个系统字段/ biaoge 1 个用于查询与数据联动（仅字段定义，不含人员明细）。

## 仅静态发现（static_verified，未调用，不采集明细）

- `/api/formdatareport/biaoge/queryFormAllAuth`、`/api/form/menu/check-permission`、`/api/workflow/pathdef/frame/getUserPathPermission`、`/api/bs/workflow/pathdef/authResp`、`/api/cusapp/permissionForm/table/{info,add,update,sort,deletePermission}`（权限表单配置）。
- 应用使用范围/数据权限规则配置结构：not_verified。

## 不采集清单

组织架构树明细、人员姓名/手机号/邮箱、角色成员清单、权限分配明细、应用使用范围用户清单。
''')

ir_s = c06['source-ir-schema.json']
w('13-SOURCE-IR-SPEC.md', r'''# 13 — 源端标准化中间模型（Source IR）

机器可读：`source-ir-schema.json`（研究级 `../source-ir/source-ir-schema.json`）、示例 `../source-ir/examples/`（4 个：新版表单、老版合同台账、老版收款登记单、含条件连线流程）。

## 设计原则

1. **源端无损**：不提前假定奥哲云枢字段类型/配置结构；不为了适配目标端丢失源端配置。每个字段保留 `extensions.eteams.rawConfig`（原始属性），每条原始响应经 `rawRefs` 定位。
2. **统一新旧版表达**：`designerVersion(new|old)` + `source.designerDetection` 标明版本；`fields[].control` 保留源端控件编码，`fields[].config` 为归一化语义属性（required/readOnly/hidden/default/options/validation/condition），`subforms[].kind` 区分 `embedded`（内嵌存储子表）与 `related_panel`（关联子表展示 SubTableControl）。
3. **流程同为文档**：`workflowDocument` 保留 basic/formBinding/nodes/edges/conditions/versions 与原始 `xmlAttrs`/collection。
4. **目标端映射解耦**：IR 不含任何“云枢 fieldType/controlType/bizPropertyType”假设；迁移映射由 eteams-to-cloudpivot Skill 独立完成（本阶段不修改该 Skill）。

## 文档信封（通用）

`irVersion("1.0"), documentType("form"|"workflow"), generatedAt, generator, identity{id,name,module/status/deleted/category...}, source{platform:"eteams", designerVersion, designerDetection, moduleApi}, versions{layoutId,layoutMultiId,pageVersion,updateTimeStamp,...}, designerVersion, capabilities{计数统计}, rawRefs[], extensions{eteams:{rawConfig,...}, verification{level,basis}`

## formDocument

- `form.fields[]`：`id(fieldId), name, code/dataKey, control{componentKey,type,typeRaw,controlType}, config{required,readOnly,hidden,defaultValue,options,maxLen,...}, validation, condition/formula, relation, extensions.eteams.rawConfig`
- `form.subforms[]`：`id, name, kind(embedded|related_panel), subTableId/subFormId, fieldIds/fields, displayColumns, filter, dataset, mode, pageSize, events, extensions.eteams.rawConfig`
- `form.relations[]`：源端关联引用（target/filter/mapping）
- `form.formulas[]`：`formulaId, name, declaredIn, expressionText(若可得), bodyAvailable, refOnly, parameters[], returnType`
- `form.validations[]`, `form.linkages[]`, `form.events[]`, `form.buttons[]`, `form.optionSets[]`, `form.bindings[]`（流程绑定）

## workflowDocument

- `workflow.basic`（baseSet 值，含 wfSymbol/isFree/relateFormMode/status）
- `workflow.formBinding{mainFormId, linkedForms[], binding, relateFormMode}`
- `workflow.nodes[]`：`id, name, type, typeName, attribute, operatorsSummary, participants[{groupName, groupTypeCounts, rules[]}], fieldPermission, raw{xmlAttrs}, extensions`
- `workflow.edges[]`：`id, name, source, target, flags{hasCondition,isDefault,isReject}, conditionKey, condition{...conditions}`
- `workflow.conditions[]`：`edgeId, conditionId, conditionCn, conditionName, sqlwhere, source`
- `workflow.orgControl / refInfo / judgeHasHistory`；`versions.workflowVersions[]`

## 示例与验证

- 示例全部通过 `validators.validate_ir_document`（必填键、capabilities 计数一致性、form/workflow 子结构完整性）；测试见 `agents/06-automation/tests/RESULTS.md`。
- 规范工具链：`agents/06-automation/usage.md`（normalize → ir → deps → snapshot/diff → validate → accept；在线采集仅经网关且默认离线）。
''')

# 14 evidence index doc & 15 unresolved doc are rebuilt with links to root files; write concise pointers here
w('14-EVIDENCE-INDEX.md', '''# 14 — 证据索引与原始响应定位

权威机器可读索引：根目录 `EVIDENCE_INDEX.json`（含 sources / items / gatewayCalls / perModuleEvidence）。

## 原始证据根（只读保留，不改动）

| 证据 | 路径 | 规模 |
| --- | --- | --- |
| 表单目录/分组/依赖/模板/标准化 | `eteams-form-export/{catalog,normalized,dependencies,workflow-mapping,reports}` | 180 表单 / 2655 字段 |
| 表单原始响应 | `eteams-form-export/raw/forms/<module>/<formId>/` 与 `raw/catalog`、`raw/dictionaries` | 1215 文件 / 11.64MB |
| 前端与抓包 | `eteams-form-export/evidence/{frontend,*.json,api-catalog.json}` | 14 个 JS + 3 个抓包 |
| 66 流程导出 | `C:/Users/imac/Desktop/泛微/eteams-workflow-export/` | 66 workflow JSON（53MB）+ api-catalog + dependency-map |
| 合同台账专项 | `C:/Users/imac/Desktop/泛微/eteams-7962678682880711187/` 与 `eteams-dependency-.../` | 原始配置/字段/子表/13 表单依赖/3 模板 |
| 本轮网关真实只读响应 | `evidence/api-calls/`（a02-formula / a03-unresolved / a05-eval / probe） | 见 `logs/api-calls.jsonl` |
| 基线复核与哈希 | `reports/baseline-verification.json`、`evidence/hashes/baseline-sha256.json` | 8 个基线文件 SHA-256 |

## 各模块证据定位

- 控件：`agents/01-controls/control-evidence-index.json`（每控件 → 字典 raw / 样本 normalized / 原始 layout|preview 路径）。
- 公式：`agents/02-form-logic/formula-registry.json`（rawFile 指向 `evidence/api-calls/a02-formula/details/fd-*.json`，evidenceFile 指向 normalized 样本）；函数证据 `evidence/api-calls/a02-formula/probe1/formula-funclist-empty.json`。
- 关联/未解决：`agents/03-relations/unresolved-dependencies.json`（含 apiEvidence 指向 `evidence/api-calls/a03-unresolved/getForm-*.json`）；`external-detail-schema.json`（每条引用 evidenceFile 指向 raw layout/preview）。
- 流程：`workflow ID` → `C:/Users/imac/Desktop/泛微/eteams-workflow-export/workflows/<id>.json`（内嵌 rawFiles 原始响应）。
- 平台模块：`agents/05-platform/platform-feature-catalog.json`（每功能 evidence/staticApis）。

## 脱敏与安全

- 所有交付物与索引不含 Cookie/Token/密码/认证头；人员姓名/ID 在流程参与者等交付物中已脱敏（原始证据文件除外，仅本地只读保留）。
- 审计：`reports/deliverable-audit.json`（敏感模式扫描 + 交付物存在性/JSON 合法性/验证等级枚举）。
''')
w('15-UNRESOLVED-AND-LIMITS.md', '''# 15 — 未解决项、已知限制与待平台实验清单

权威机器可读：根目录 `UNRESOLVED_ITEMS.json`、`VALIDATION_MATRIX.json`、`reports/lead-audit-notes.md`。

## 1. 未解决依赖（19 条，已逐条只读核查）

- 流程引用但不在目录的 3 个表单（4742760985896824065 日营业报告、4742762768484394776 周营收报表、4745114955914066589 外勤协助申请表）：`getForm(biaoge)` 返回存在且 `form.status=disable` → **已停用表单引用**（api_verified）。
- 表单字段关联目标 1262952712939282433【华】差旅制度（2 条：出差审批单-费用查询、出差报销单-差旅补贴标准）：`getForm(biaoge)` 返回 enable 但不在表单管理目录 → **目录外存在**（api_verified；为何未在目录未确认）。
- 其余 14 条 targetFormId 为空 → **empty_config_placeholder**（控件已放置未选目标，不是数据缺失；sample_verified）。
- 结论：在可查询范围内“找不到目标表单”的真实缺失依赖为 **0**。逐条见 `registries/unresolved-dependencies.json`。

## 2. 无法读取 / 缺失

- 流程 4742760985896824065（日营业报告）`getXml` 无 xml（停用+自由流程）→ 流程图节点/连线无法解析（not_verified）。
- 5 个已删除表单：3 个 layoutDetail 为空 + 2 个 getForm 返回 form=null（均非启用表单）。
- 新版字段级显隐/必填/只读联动条件：117 个新版布局无该配置对象；是否存在独立接口未验证（not_verified）。
- 表单级事件/业务规则/按钮真实配置：未发现任何样本（not_verified）。
- 流程历史版本：getAllVersionInfo 仅 1 个版本，无历史版本样本。

## 3. 观测差异与修订（见 reports/lead-audit-notes.md）

- AUD-01：启用字段 controlType 43 类；旧注册表 46 类含仅已删除表单出现的 Switch/EinvoiceComponent/PositionComponent。
- AUD-02：旧 normalized 42 子表 = DataTable 30 + 新版 SubTableControl 12；**老版 7 个 SubTableControl 漏收**（合同台账 4、收款登记单 2、退款与业务支出申请表 1），既有依赖图未含 SubTableControl 边；本知识库已在 Agent 03/06 补齐并修订口径。
- AUD-03：流程条件连线按 links[].hasCondition 复算 34（旧完整性报告写 35），以 34 为准。

## 4. 需要平台实验的配置（不自行写入）

- 控件出厂默认属性/枚举（新建控件时不改任何值观察保存请求）。
- 新版字段条件联动、表单级事件/按钮的保存结构与运行时行为。
- 打印模板、视图/列表字段配置、自动化规则/定时任务/通知模板是否存在及保存结构（需在实验应用新建后只读观察导出/抓包）。
- 关联字段 selectColumn/columnFields 字段映射、SubTableControl 展示/统计运行时行为、条件表达式运行时求值。
- 公式函数运行时计算验证（200 函数注册表已 api_verified，行为未逐一运行验证）。
- 应用包/菜单/使用范围/权限表单（cusapp）配置结构。

## 5. 尚未验证但可能存在的配置（not_verified）

- 新视图/列表/打印/自动化模块（未发现证据，不等于不存在）。
- 流程触发条件/流程事件自动化配置。
- allFields 414 注册组件与设计器 55/41 组件类型的语义映射（EB 组件多数未在业务字段出现）。
''')
print('kb docs & registries & samples writte''')

reg = c01['control-registry.json']; propreg = c01['control-property-registry.json']; defaults = c01['control-defaults.json']
lv = reg.get('summary', {})
ctrl_items = reg.get('items', [])
used = sorted([x for x in ctrl_items if x.get('usedInEnabledForms')], key=lambda x: -x['usage']['enabledFieldCount'])
rows = '\n'.join(f"| {x['controlType']} | {'/'.join(x.get('names') or []) or '-'} | {x['behavior']} | {x['usage']['enabledFieldCount']} | {x['usage']['enabledFormCount']} | {','.join(x.get('designers') or [])} | {x['verificationLevel']} |" for x in used[:50])
w('04-CONTROL-SPEC.md', f'''# 04 — 控件与属性注册表

机器可读：`registries/control-registry.json`（{reg.get('summary', {}).get('totalEntries')} 条，含平台注册 414 组件）、`control-property-registry.json`（字段控件 46 类 rawConfig 属性 + 新版 55 类 / 老版 41 类组件属性）、`control-defaults.json`、`control-evidence-index.json`。

## 1. 口径

- **启用业务字段控件 43 类**（157 表单 2655 字段 `controlType` 去重）；**含已删除共 46 类**：仅已删除表单出现的 3 类为 `Switch`、`EinvoiceComponent`、`PositionComponent`（各 1 字段）。
- **设计器组件**：新版 `comps[].type` 55 类（含布局容器/装饰）、老版 `componentKey` 41 类。
- **平台注册**：`allFields.json` 414 个（prop=EB 244 / FORM 100 / 未标 70；含企业浏览器 EB 插件组件与容器）；`formComponent.json` 设计器组件池 12 组；`designerComponentList.json` 175 个 ebuilder 组件。已注册但未在业务表单字段出现的条目全部保留在 `control-registry.json`（`usedInDesignerOnlyNotInForms=true`）。
- **系统字段**：workflow 15 个（`REQUEST_ID` 流程ID 等，`formField=false` 仅查询/数据联动场景）、biaoge 1 个（`reportId` 上报id）。

## 2. 启用字段控件 Top 50（按字段数）

| 控件 controlType | 名称 | 行为类别 | 启用字段 | 启用表单 | 设计器 | 验证等级 |
| --- | --- | --- | ---: | ---: | --- | --- |
{rows}

## 3. 属性定义

- 语义属性（跨控件通用）：`required/isMust`、`readOnly/isReadOnly/disableEdit`、`hidden/display/isShow/isHide`、`defaultValue{{isDefault,content,defaultExtend}}`、`options[]{{name,valueKey,order,defOption,other,children}}`、`validation`（见 06）、`condition`（见 06）、`formula`（ffExpress/express，见 06）、`layout/titleLayout/columnRatio/columnName/labelObj/styles`、`templateId/dataTemplateId`、`relation`（见 07）。
- 逐控件属性出现频次/类型/样本值：`control-property-registry.json.items[]`（每个属性含 presentCount/presentRatio/dataTypes/examples/jsonPath/verificationLevel）。
- 新版布局组件属性：`newLayoutComponentProperties[]`（topLevelKeys / configKeys / sampleConfigValues / packages / categories / props）；老版 `oldLayoutComponentProperties[]`。
- 默认值：`control-defaults.json`（字段级 required/readOnly/hidden/hasDefault/option 统计 + rawConfig 标量属性占比≥60% 的主导默认值，标 sample_verified；**不是**平台 schema 出厂默认——出厂默认未获取，列 needs_experiment）。
- 验证等级分布（registry items）：{json.dumps({k: v for k, v in collections.Counter(x['verificationLevel'] for x in ctrl_items).items()}, ensure_ascii=False)}。

## 4. 已知限制

- 414 注册组件与 55/41 设计器组件仅按 type 精确匹配，EB 业务插件组件的表单字段语义未逐一验证（static_verified 仅注册存在）。
- 属性枚举值（category 码、applyStyle、displayType 等）未完整解析；前端默认 props 未逐组件抽取（后续可用 `evidence/frontend/newdesigner/*.js` 增强）。
- old 字符串布尔 `"true"/"false"` 在标准化时已归一化为布尔，但 rawConfig 保留原始字符串。
''')

w('05-FORM-CONFIG-SPEC.md', '''# 05 — 表单配置规范

机器可读：`registries/control-registry.json`、`registries/control-property-registry.json`、`registries/formula-registry.json`、`registries/relation-type-registry.json`、`registries/subtable-schema.json`。

## 1. 表单身份与基础信息

- 目录条目：`formId`、`name`、`module(workflow|biaoge)`、`status(enable/...)`、`deleted(bool)`、`designer(new|old)`、`designerLabel`、`categoryId/categoryName`、`formType`、`tableName`、`createTime`、`creator`（ID）、`layoutId/layoutMultiId`、`pageVersion`。
- `getForm`（`{module, form:{id}}`）：`data.id/name/dataCount/systemTable/form.{name,status,describe,orgId,...}`；对停用/目录外表单也可查询（见 15）。
- 校验：`checkNewForm` → `newForm`。

## 2. 字段模型（标准化后统一表达）

`fields[]`：`fieldId`、`name`、`code`（新版 dataKey/columnName；老版字段无 code 时以 fieldId 兜底）、`controlType`、`typeRaw`、`required`、`readOnly`、`hidden`、`display`、`defaultValue{isDefault,content,defaultExtend}`、`options[]`、`optionCount`、`templateId`、`maxLen`、`format`、`placeholder`、`describe`、`subTableId`、`groupTitle`、`order`、`formula`、`conditions`、`validation`、`relation`、`rawConfig`（完整原始属性）。

- 启用表单字段 2655（workflow 1211 / biaoge 1444）；子表字段 216。
- 字段分组/布局：新版由 `comps[].flow` 容器树 + `Collapse/Fold` 标题节点表达；老版由 `layoutDetail` 嵌套与 `Fold/ColumnPanel` 表达；`normalized.pages[]` 与 `fields[].groupTitle` 是归一化后的分组表达。
- 字段级元数据（启用字段）：required 命中、readOnly、hidden、defaultValue、options 等统计见 `control-defaults.json.items[]`。

## 3. 系统字段与普通业务字段

| 维度 | 业务字段 | 系统字段（businessSystemFields） |
| --- | --- | --- |
| 来源 | 表单设计器字段（fields.json / layout comps） | `/api/{module}/business/listBusinessField` |
| 数量 | 2655（启用） | workflow 15 / biaoge 1 |
| 示例 | 合同类型/金额/客户等 | workflow：流程ID(REQUEST_ID)、流程名称、申请人、所属部门等；biaoge：上报id(reportId) |
| 可删除/可编辑 | 是（设计器） | 否（`delete=false`, `formField=false`，仅用于查询/数据联动场景） |
| 出现形态 | 字段控件 | 不在设计器字段列表中作为可编辑字段，仅作为查询/联动数据源 |

## 4. 表单↔流程绑定

- 绑定位于流程 `basic.baseSet.data.data.formId`（数组 `[{id,name,state,module,...}]`）与 `basic.relateForm.data.formId`；66 流程绑定 66 不同表单，63 在目录（56 workflow + 7 biaoge），3 个停用/上报卡片表单（见 15）。一表多流程 0；启用表单被绑定 63（40.13%）、独立 94。

## 5. 数据源模板（表单级选项集）

- 8 模板 / 72 选项 / 72 引用边，详见 07 与 `registries/datasource-template-registry.json`。
''')

freg = c02['formula-registry.json']; ffunc = c02['formula-function-registry.json']; fmap = c02['formula-field-mapping.json']; fev = c02['form-event-registry.json']; flink = c02['field-linkage-registry.json']; fval = c02['validation-rule-registry.json']
s = freg.get('summary', {})
w('06-FORMULA-LOGIC-SPEC.md', f'''# 06 — 公式、联动及表单业务逻辑规范

机器可读：`registries/formula-registry.json`（{s.get('formulaFields')} 公式，全部正文 api_verified）、`formula-function-registry.json`（{ffunc.get('summary', {}).get('functionCount')} 函数）、`formula-field-mapping.json`、`field-linkage-registry.json`、`validation-rule-registry.json`、`form-event-registry.json`。

## 1. 公式正文获取（关键结论）

- 新版布局只给引用：`comp.config.ffExpress = {{name, id}}`（部分字段用 `express` 同构）；老版 `node.express = {{excute, name, id, formula?, parameters[]}}`（4/6 内联正文）。
- **正文只读接口**：`POST /api/excel/formula/detail`，请求 `{{"formulaId":"<id>"}}`，响应 `resultJson.data`：
  - `expressSql`（新版规范化公式）、`expressSqlOld`（旧版兼容公式）
  - `parameters[]`：`fieldId, formId, properKey, title, name, module, parent, formulaParentVarList, ...`
  - `returnType`、`dataSources[]`、`module`、`name`、`id`
- 全部 **{s.get('formulaFields')}** 个公式字段（去重公式 ID {s.get('uniqueFormulaIds')} 个；新版 {s.get('byDesigner', {}).get('new')} / 老版 {s.get('byDesigner', {}).get('old')}）**{s.get('bodyFromApi')}/{s.get('formulaFields')} 获取到正文**；证据 `evidence/api-calls/a02-formula/details/fd-<id>.json`。
- 示例：`{{【华】业务台账（测试）.累计已收款}}/{{【华】业务台账（测试）.实际应收金额}}*100`（returnType=Number）。

## 2. 公式函数注册表

- `POST /api/excel/formula/funcList {{}}` → **{ffunc.get('summary', {}).get('functionCount')}** 个函数 / **{len(ffunc.get('summary', {}).get('groups', []))}** 组：{ '、'.join(f"{g['group']}({g['count']})" for g in ffunc.get('summary', {}).get('groups', [])) }。
- 字段：name、chineseName、description、example、result、formatString、paramDescs、paramCount、paramStatuses、returnType、type、validForm。
- 采集公式中实际使用：{ '、'.join(f"{x['name']}×{x['count']}" for x in ffunc.get('usageRanking', [])[:12]) }（全部命中注册表）。

## 3. 字段引用与映射

- 正文引用语法 `{{表单名.字段标题}}`（新版 expressSql）与 `{{当前数据.字段标题}}`/`{{流程表单名.字段标题}}`（旧版 expressSqlOld）；同时 parameters[] 提供精确 fieldId/formId/properKey。
- 参数引用 {fmap.get('summary', {}).get('parameterRefs')} 条：normalized 中可解析 {fmap.get('summary', {}).get('paramRefsResolvedInNormalized')}、目标字段不在目录/已删除 {fmap.get('summary', {}).get('paramRefsUnresolved')}、无 formId（当前数据）{fmap.get('summary', {}).get('paramRefsNoForm')}。支持子表/跨表/跨模块（workflow↔biaoge）引用。

## 4. 条件联动、校验、事件、按钮

- **老版字段条件规则**：`conditions.condition = {{ruleValue, operate(and/or), fields[{{fieldId, operate(in/eq/...), values[]/select}}]}}`，73 个字段（sample_verified）；操作符与样本见 `field-linkage-registry.json`。
- **关联筛选条件**：两版均大量存在 `conditions.filterParams / filterQueryParams`（JSON 字符串：`filterFormDatas[{{sourceType:variable|constant, term:eq|in..., sourceFile, fieldId, com_key, ids[]}}]`，新版 160 字段、老版 35 字段）。
- **新版字段级显隐/必填/只读条件**：117 个新版布局响应中未发现非空 `condition` / `displayFormula` / `displayFormulaHiddenEmpty` 配置；是否存在独立接口保存：**not_verified**。
- **校验**：`validation` 活跃规则计数见 `validation-rule-registry.json`（required/isMust、typeLen/maxLen/maxlen、regular/regx、customcheck（老版自定义校验串）、isUnique/unique、maxNum/minNum）。布尔在旧版为字符串。
- **按钮**：normalized `buttons` 全 0；新版布局 `config.comButton` 键存在 11 处但均为空数组；老版 `layoutDetail.jsCode` 非空 0 → 未发现真实自定义按钮配置样本（not_verified）。
- **事件**：新版组件 `config.eventGroup` 11 处（4 表单），结构 `[[{{type:"CLICKDATA", name:"单击每一条数据", events:[{{type:"NewPage", linkInfo:{{page:{{pageId:"ApprovalDetail",pageName:"流程详情",pageType:"SYSTEMPAGE",openMode:"5"}}, params:[...]}}}}]}}]]`；**未见表单级事件/业务规则对象**；前端 `form_button_config.js/form_config.js/form_builder.js` 仅为 UI 静态证据。
- 表单级业务规则接口：未发现（not_verified / needs_dependency）。
''')

rtype = c03['relation-type-registry.json']; ext = c03['external-detail-schema.json']; subt = c03['subtable-schema.json']; dg = c03['dependency-graph.json']; un = c03['unresolved-dependencies.json']
w('07-RELATION-SPEC.md', f'''# 07 — 关联字段配置规范

机器可读：`registries/relation-type-registry.json`、`relation-property-registry.json`、`external-detail-schema.json`、`datasource-template-registry.json`、`dependency-graph.json`、`unresolved-dependencies.json`。

## 1. 类型与行为判定（按真实 JSON 结构，不按名称）

| 类型 | 控件/编码 | 行为 | 存储数据 | 数量（启用） | 验证等级 |
| --- | --- | --- | --- | --- | --- |
| external_related_detail | FormComponent | 引用数据 + 动态过滤 + 字段映射 | 否（保存被引用记录 ID/展示值） | 235 字段（211 去重对，跨应用 76） | cross_sample_verified |
| relation_subtable_display | SubTable(新)/SubTableControl(老) | 动态查询展示多条记录列表 | 否 | 19 控件（新 12 / 老 7；11 表单） | api_verified |
| embedded_subtable | DetailTable(新)/DataTable(老) | 主表内嵌多行明细 | 是 | 30（新 17 / 老 13） | cross_sample_verified |
| other_relation | CustomerComponent/ContactComponent/Task/Document/Clue/Chance/... | 外部业务对象引用（CRM/协同） | 否 | 174 字段 | cross_sample_verified |
| related_workflow | Workflow | 引用审批流程/流程绑定表单 | 否 | 14 字段（4 目标为空） | sample_verified |
| datasource_template | DataSource / templateId | 动态查询选项模板 | 否 | 13 DataSource 字段；8 模板 | sample_verified |

## 2. 外部关联明细（FormComponent）

- `relation` 对象：`kind=external_related_detail`、`targetFormId/targetFormName`、`filterParams`、`filterQueryParams`、`conditionOperate(and/or)`、`isAllFormData`、`fieldIds`、`selectColumn`、`columnFields`、`relateField`、`dataTitle`、`isAddForRelation`。
- 过滤结构：`filterParams = {{"filterFormDatas":[{{"sourceType":"variable","term":"eq","sourceFile":"<本表字段>","fieldId":"<目标字段>","com_key":"Text"}}]}}`；常量过滤 `sourceType=constant, ids[]`。
- 语义：单条引用 + 动态过滤查询目标记录（不复制业务数据）；`dataTitle` 指定展示字段（如 name）。
- 目标 Top：地址池 3155597513032468371（88 引用）、合同台账 7962678682880711187（84）、代理商价格库 4742640425541872793（15）。
- 14 个字段目标为空 → 空配置占位（见 15）。

## 3. 合同台账（7962678682880711187）外部关联明细案例

- **4 个 SubTableControl**（关联子表展示，非内嵌子表、不存储数据）：
  - 收款记录 → 收款登记单 1622678715168511432
  - 批量收款记录 → 批量收款登记 5215406004536154952
  - 开票记录 → 发票申请 7412562138404652952
  - 退款记录 → 退款与业务支出申请表 798762169432637464
- 结构：`title, sformId, formName, smodule=workflow, workflowId, fieldIds[]("fieldId_标题" 显示列), filterParams, filterQueryParams, conditionOperate, filterIsNull, orderContent, showNumCount, isShow, isFilterSub`。
- 另 7 个 FormComponent 外部关联字段（地址编号新池/原池→地址池、关联原合同台账→自引用、待转让公司→转让公司 1476375813087611457、关联标准/中介/终端定价→代理商价格库）与 2 个 other_relation（关联客户/关联中介）。样本：`samples/contract-ledger-subtable-controls.json`、`samples/external-related-detail-sample.json`。

## 4. 数据源模板

- 8 个模板（如 地址池状态 11 选项），72 选项、72 字段引用边；三接口：`queryDataSourcesByTemplateId/{{id}}`、`queryDataTemplateById`、`queryDateDetailsByDetails`；模板可被字段 rawConfig `templateId/dataTemplateId` 引用。

## 5. 依赖图与循环

- 扩展图：{dg.get('summary', {}).get('totalEdgesExtended')} 边 = 基础 {dg.get('summary', {}).get('totalEdges')} + 新增 SubTableControl 展示边 {dg.get('summary', {}).get('relationSubtableDisplayEdges')}（解析目标 {dg.get('summary', {}).get('relationSubtableDisplayResolvedEdges')}）；自环 {len(dg.get('selfLoops', []))} 个（合同台账自引用）；检测到业务互引环路组 {dg.get('summary', {}).get('cycleCount')} 组。
- 既有依赖图未含 SubTableControl（AUD-02），本知识库已修订口径：内嵌存储子表 30 + 关联子表展示 19。
''')

w('08-SUBTABLE-SPEC.md', f'''# 08 — 子表配置规范

机器可读：`registries/subtable-schema.json`（内嵌存储子表 {subt.get('summary', {}).get('embeddedSubtables')} 个：新 {subt.get('summary', {}).get('new')} / 老 {subt.get('summary', {}).get('old')}，子表字段 {subt.get('summary', {}).get('totalSubFields')}）与 `registries/external-detail-schema.json`（关联子表展示 19 个）。

## 1. 两种“子表”必须区分

| 维度 | 内嵌存储子表（DataTable / DetailTable） | 关联子表展示（SubTableControl / SubTable） |
| --- | --- | --- |
| 数据存储 | 是，主表 1:N 子表字段随主记录存储 | 否，仅保存显示列/筛选条件，运行时动态查询其它流程表单提交记录 |
| 新版编码 | `type=DetailTable`, `componentKey=DataTable` | `type=SubTable`, `config.dataset={{id,text,type:LOGIC,module,groupId}}, componentKey=SubTableControl` |
| 老版编码 | `componentKey=DataTable` | `componentKey=SubTableControl`（仅存在于 preview.layoutDetail；老版 normalized 漏收 7 个） |
| 数量 | 30（新 17 / 老 13；涉及启用表单 28 个含两类子表） | 19（新 12 / 老 7；11 表单，其中合同台账 4 个） |
| 关键配置 | subFormId/subTableId、dataKey、thArray、defaultRows/maxRows、allowAdd/allowDelete、defaultPageSize/enablePaging、totalLine、frozenColumn、fieldWrites/fieldReads | sformId/dataset、fieldIds 显示列、filterParams/filterQueryParams、conditionOperate、orderContent 排序、showNumCount、isShow、eventGroup（行事件） |

## 2. 内嵌子表结构

- 主表 `formId` 与子表 `subFormId/subTableId` 关联；子表字段是独立字段定义（formId=子表 subFormId 或父表 fields[] 中 subTableId 指向），启用子表字段 216。
- 新版 DetailTable config 关键键：`showSerial, type, thArray, subFormId, layoutDetail, componentKey, flow, layout, name, dataKey, formId, showOrder, describe, placeholder, title, dataCount, order, tableName, isImport, allowDelete, defaultPageSize, duplicatedField, enableCardEdit, defaultRows, allowAdd, frozenColumn, totalLine, mergedFields, enablePaging, isNewVersion`。
- 老版 DataTable 节点属性：`showSreial/NOShow, defaultRows, totalLine, title, required, subFormId, thArray, maxRows, fieldWrites, componentKey, order, formId, fieldReads, relateMultiple, isImport, isDran, frozenColumn, isNewVersion, requiredRows, tempId`。

## 3. 关联子表展示（SubTableControl）

- 新版 SubTable 通过 `dataset` 指向 workflow 报告数据集（如 `{{id:"1258206572074639378", text:"【华】收款登记单", module:"workflow", type:"LOGIC"}}`），支持 `bindLinkToDataSet`、`customPage/customPageSize`、`hideDatasetTopBtns`、`hideForNoData`、`eventGroup`（如 CLICKDATA→NewPage 流程详情）。
- 老版 SubTableControl 详见 07 合同台账案例与 `samples/contract-ledger-subtable-controls.json`。
- 子表中“收款记录/批量收款记录/开票记录/退款记录”等属于关联子表展示，不是内嵌子表——迁移时必须按“关联列表/引用查询”语义处理，不能当明细表建子表模型。
''')

ws = c04['workflow-schema.json']; wn = c04['workflow-node-registry.json']; we = c04['workflow-edge-schema.json']; wcnd = c04['workflow-condition-schema.json']; wp = c04['workflow-participant-registry.json']; wperm = c04['workflow-permission-schema.json']; wact = c04['workflow-action-registry.json']; wfm = c04['workflow-form-mapping.json']
w('09-WORKFLOW-SPEC.md', f'''# 09 — 审批流程配置规范

机器可读：`registries/workflow-schema.json`、`workflow-node-registry.json`、`workflow-edge-schema.json`、`workflow-condition-schema.json`、`workflow-participant-registry.json`、`workflow-permission-schema.json`、`workflow-action-registry.json`、`workflow-form-mapping.json`。证据根：`C:/Users/imac/Desktop/泛微/eteams-workflow-export/`（66 workflow JSON，内嵌原始接口响应；27 个已验证只读接口）。

## 1. 规模（独立复核）

- 66 流程（启用 60 / 停用 6；6 分类；自由流程 7；wfSymbol 全空）；complete 66；单版本（getAllVersionInfo 仅 1 版本）。
- 节点 **339**：发起 65 / 审批 183 / 确认 25 / 结束 66；仅这 4 类节点类型（`nodeItems` 节点类型选项同）。
- 连线 **301**：条件连线 **34**（`hasCondition=true`，AUD-03 与旧报告“35”差 1，以 links 明细为准）、默认出口 {we.get('summary', {}).get('default', '-')}、退回出口 {we.get('summary', {}).get('reject', '-')}。
- 操作组 347 / 操作者规则 507；字段权限节点 241、无独立权限节点 98；节点菜单 topmenu 5 + moremenu 20（每节点模板，含 hidden 菜单共 56 类 menutype）；流程 4742760985896824065（日营业报告）`getXml` 缺失（0 节点 0 连线）。
- 流程↔表单：63/66 解析（95.45%）；biaoge 7 / workflow 56；一表多流程 0；3 个未解析表单均存在但停用（见 15）。

## 2. 流程 JSON 结构与基础配置

`workflowId, workflowName, listInfo{{workflowId,name,categoryId,categoryName,belongType,status(1启用/5停用),statusText,isFree,orderId,desc}}, collection, basic{{baseSet,versions,judgeHasHistory,refInfo,orgControl,relateForm}}, structure{{nodes,links}}, nodes[], links[], rawFiles[]`

- `basic.baseSet.response.data.data`：`workflowName, workflowDesc, workflowType, isFree, isLock, status, wfSymbol, formId:[{{id,name,state,module,formType}}], relateForm, relateFormMode, createPcShow/createMobileShow, stopFlowData, ...`。
- 表单绑定：`baseSet.data.formId[0].id`（主绑定表单），`relateForm.data.formId` 兼容；未绑定时为 '0'。

## 3. 节点

- 结构：`nodeId,nodeName,nodeType,nodeTypeName,nodeAttribute(0),operatorNameStr,hasAddAction,position,xmlAttrs,config{{nodeSet,nodeMenu,nodeLayout,nodeItems,nodeLinks,nodeFlowFields}},operatorGroups[],fieldPermission,fieldPermissionSummary`。
- 节点类型：0 发起（65）、1 审批（183）、2 确认（25）、3 结束（66）。**无独立抄送/自动执行/条件网关/并行网关节点**：条件分支由连线条件表达；并行由节点多出口/多入口表达；抄送/传阅/征询由节点菜单操作表达。
- 每节点固定六类配置响应；nodeSet.data 键集合（节点名称/审批人/超时/表单等）、nodeLayout（布局与权限绑定）见 `workflow-schema.json`。

## 4. 连线与条件

- `links[]`：`linkId, linkName, source, target, hasCondition, isDefault, isReject, orderId, conditionKey, raw, config, conditions[]`。
- `conditions[]`：`{{conditionId, conditionCn（中文表达式，如 "(印鉴需求 等于 '均不需要')" ), conditionName, sqlwhere, source}}`；`config.conditionSet/conditionList` 为原始响应（conditionList 表格 pageUid=condition）。
- 运算符统计：{wcnd.get('summary', {}).get('operatorsInExpressions', {})}；34 条条件明细见 `workflow-condition-schema.json.items`。

## 5. 参与者（操作者规则）

- 操作组 `{{groupId, groupName, ruleCount, detail(原始 getOperatorGroupList 响应)}}`；规则字段：`groupType, orSignType, orSignNum, executeOrders, isLastCycle, conditionId, objLevelType, excludeSet, ...`。
- groupType 分布：{wp.get('summary', {}).get('groupTypeDistribution', {})}。
- 动态：上级逐级审批 23、表单字段(人员) 4、指定部门(属于) 85、指定群组(属于) 29、指定岗位/职级/兼职岗位 8、流程发起人 67；静态：指定人 261、所有人 30。人员姓名/ID 已脱敏，仅保留类型与计数。

## 6. 字段权限与操作

- 字段权限：`formId, permissionId, allFieldIds[], writeFieldIds[], readFieldIds[], disabledWriteFieldIds[], defaultPropFieldIds[], readonlyFieldCount, fieldList[], initPermissionDetails`；98 节点 permissionid 为空（无独立配置）。
- 操作：`nodeMenu` 返回 topmenu/moremenu/hidemenu 菜单项（menutype/defaultName/useable/disable/...）；驳回由 `links[].isReject=true` 的退回出口表达；撤回/转办/加签/委托/抄送/传阅/征询/督办/催办/批示由菜单类型（FORWARD/FORWARD_BACK/AGENT_BACK/CC/CIRCULATE/CIRCULATE_BACK/REPLY/REMIND/SUPERVISE/INSTRUCTION 等）表达。菜单完整清单见 `workflow-action-registry.json.menuRegistry`。
''')

w('10-VIEW-LIST-SPEC.md', '''# 10 — 视图及列表配置规范

机器可读：`registries/view-schema.json`、`registries/application-schema.json`。

## 结论（诚实分级）

- **未发现全局“表单视图/业务列表字段/筛选/排序/统计分组”独立持久化配置对象或只读列表接口**（not_verified）。本轮采集的表单/流程 raw 响应、前端 JS 中均无表单视图配置结构。
- **已 api_verified 的仅有组件级展示配置**：
  - `SubTableControl`（新版 SubTable / 老版 SubTableControl）：`fieldIds[]` 显示列、`orderContent` 排序、`showNumCount` 计数、`filterParams/filterQueryParams` 筛选、`isShow` 显示、`eventGroup` 行事件、`comButton` 行按钮（键存在但全空）。
  - `FormComponent` 关联字段：`filterParams/filterQueryParams` 过滤目标数据。
- **仅前端静态线索（static_verified，未调用）**：报表/统计接口 `/api/formdatareport/formreportdatastat/{queryNumberFieldStats,findRowListStatForSubTableControl,queryScanFormDatas}`、`/api/workflow/flowdatastat/findRowListStatForSubTableControl`、`/api/workflow/report/appformstat/listWorkFlowStatData`；eBuilder 页面 `/api/ebuilder/app/view/info`、`/api/bs/ebuilder/page/list`；cusapp 应用页面/菜单。
- 应用/分组：表单模块 workflow/biaoge 与表单分组 8 组已验证（见 01）；应用包/菜单/使用范围 not_verified。

## Schema（组件级，api_verified）

| 属性 | 所属 | 类型 | 说明 |
| --- | --- | --- | --- |
| displayColumns(fieldIds) | SubTableControl | string[] | 显示列（老版为 "fieldId_标题" 字符串数组；含系统列 FRCREATOR/FRCREATETIME/FRSTATUS 等） |
| orderContent | SubTableControl(老) | string/object | 列表排序配置 |
| showNumCount | SubTableControl | boolean | 显示记录条数 |
| filterParams/filterQueryParams | SubTableControl / FormComponent | JSON 字符串 | 动态查询筛选条件（变量/常量） |
| conditionOperate | 关联/子表 | "and"/"or" | 多条件组合方式 |
''')

w('11-AUTOMATION-SPEC.md', '''# 11 — 自动化配置规范（自动化规则/定时任务/通知/打印）

机器可读：`registries/automation-schema.json`、`registries/print-template-schema.json`。

## 结论

- **自动化规则 / 定时任务 / 触发器 / 通知模板 / 打印模板**：在已采集的 180 表单+66 流程 raw 响应、29 个前端 JS 中均**未发现**独立配置对象或只读接口 → `not_verified`（未发现证据不等于平台不存在；可能位于未采集模块）。
- **已证实的相关配置（api_verified / sample_verified）**：
  1. 新版设计器**组件级事件** `config.eventGroup`：11 处 / 4 表单，布尔 `[[{{type:"CLICKDATA", name:"单击每一条数据", events:[{{type:"NewPage", linkInfo:{{page:{{pageId:"ApprovalDetail",pageName:"流程详情",pageType:"SYSTEMPAGE",openMode:"5"}}, openMode:"5", params:[{{name:"id", type:"FORMFIELDS", value:{{id:"id", content:"数据ID", type:"id"}}]}}]}}]]`（sample_verified）。
  2. 流程节点菜单通知相关项：`MESSAGE_SET`（消息接收设置）、`REMIND`（催办）、`SUPERVISE`（督办）等（api_verified，属于节点操作权限/菜单）。
  3. 表单字段级公式/条件/校验（见 06），属于表单业务逻辑，不是独立自动化引擎。
- **前端静态线索（未验证）**：`/api/bs/sms/getDefaultSignForNotice`（短信签名）；`/api/workflow/list/customset/flowOpenType`（流程列表自定义设置）。
- **待平台实验**：若需确认打印模板/视图/自动化，可在测试租户进行只读网络抓包或在实验应用新建配置后观察保存请求（本阶段不做写入）。
''')

w('12-PERMISSION-REF-SPEC.md', '''# 12 — 权限引用规范

机器可读：`registries/permission-reference-schema.json`。

## 原则

仅研究**配置引用结构**，不采集组织/人员/权限明细；交付物中人员姓名/ID 已脱敏（仅类型与计数）。

## 已 api_verified 的引用结构

- **流程节点字段权限**（`bridgeform/getFieldPermissionViewDataById`）：`formId, permissionId, allFieldIds[], writeFieldIds[], readFieldIds[], disabledWriteFieldIds[], defaultPropFieldIds[], readonlyFieldCount, fieldList[], initPermissionDetails`；241 节点有返回，98 节点无独立 permissionId。
- **流程参与者引用**（`getGroupList` / `getOperatorGroupList(paramGroupId)`）：`groupType` 枚举 11 类（指定人/指定部门(属于)/流程发起人/所有人/指定群组(属于)/上级逐级审批/指定岗位/表单字段(人员)/指定职级/指定兼职岗位(属于)/指定岗位(属于)）；部门/群组/岗位/职级以 ID 引用；或签/会签 `orSignType/orSignNum`、执行顺序 `executeOrders`、条件参与者 `conditionId`、排除 `excludeSet`。
- **系统字段引用**：workflow 15 个系统字段/ biaoge 1 个用于查询与数据联动（仅字段定义，不含人员明细）。

## 仅静态发现（static_verified，未调用，不采集明细）

- `/api/formdatareport/biaoge/queryFormAllAuth`、`/api/form/menu/check-permission`、`/api/workflow/pathdef/frame/getUserPathPermission`、`/api/bs/workflow/pathdef/authResp`、`/api/cusapp/permissionForm/table/{info,add,update,sort,deletePermission}`（权限表单配置）。
- 应用使用范围/数据权限规则配置结构：not_verified。

## 不采集清单

组织架构树明细、人员姓名/手机号/邮箱、角色成员清单、权限分配明细、应用使用范围用户清单。
''')

ir_s = c06['source-ir-schema.json']
w('13-SOURCE-IR-SPEC.md', r'''# 13 — 源端标准化中间模型（Source IR）

机器可读：`source-ir-schema.json`（研究级 `../source-ir/source-ir-schema.json`）、示例 `../source-ir/examples/`（4 个：新版表单、老版合同台账、老版收款登记单、含条件连线流程）。

## 设计原则

1. **源端无损**：不提前假定奥哲云枢字段类型/配置结构；不为了适配目标端丢失源端配置。每个字段保留 `extensions.eteams.rawConfig`（原始属性），每条原始响应经 `rawRefs` 定位。
2. **统一新旧版表达**：`designerVersion(new|old)` + `source.designerDetection` 标明版本；`fields[].control` 保留源端控件编码，`fields[].config` 为归一化语义属性（required/readOnly/hidden/default/options/validation/condition），`subforms[].kind` 区分 `embedded`（内嵌存储子表）与 `related_panel`（关联子表展示 SubTableControl）。
3. **流程同为文档**：`workflowDocument` 保留 basic/formBinding/nodes/edges/conditions/versions 与原始 `xmlAttrs`/collection。
4. **目标端映射解耦**：IR 不含任何“云枢 fieldType/controlType/bizPropertyType”假设；迁移映射由 eteams-to-cloudpivot Skill 独立完成（本阶段不修改该 Skill）。

## 文档信封（通用）

`irVersion("1.0"), documentType("form"|"workflow"), generatedAt, generator, identity{id,name,module/status/deleted/category...}, source{platform:"eteams", designerVersion, designerDetection, moduleApi}, versions{layoutId,layoutMultiId,pageVersion,updateTimeStamp,...}, designerVersion, capabilities{计数统计}, rawRefs[], extensions{eteams:{rawConfig,...}}, verification{level,basis}`

## formDocument

- `form.fields[]`：`id(fieldId), name, code/dataKey, control{componentKey,type,typeRaw,controlType}, config{required,readOnly,hidden,defaultValue,options,maxLen,...}, validation, condition/formula, relation, extensions.eteams.rawConfig`
- `form.subforms[]`：`id, name, kind(embedded|related_panel), subTableId/subFormId, fieldIds/fields, displayColumns, filter, dataset, mode, pageSize, events, extensions.eteams.rawConfig`
- `form.relations[]`：源端关联引用（target/filter/mapping）
- `form.formulas[]`：`formulaId, name, declaredIn, expressionText(若可得), bodyAvailable, refOnly, parameters[], returnType`
- `form.validations[]`, `form.linkages[]`, `form.events[]`, `form.buttons[]`, `form.optionSets[]`, `form.bindings[]`（流程绑定）

## workflowDocument

- `workflow.basic`（baseSet 值，含 wfSymbol/isFree/relateFormMode/status）
- `workflow.formBinding{mainFormId, linkedForms[], binding, relateFormMode}`
- `workflow.nodes[]`：`id, name, type, typeName, attribute, operatorsSummary, participants[{groupName, groupTypeCounts, rules[]}], fieldPermission, raw{xmlAttrs}, extensions`
- `workflow.edges[]`：`id, name, source, target, flags{hasCondition,isDefault,isReject}, conditionKey, condition{...conditions}`
- `workflow.conditions[]`：`edgeId, conditionId, conditionCn, conditionName, sqlwhere, source`
- `workflow.orgControl / refInfo / judgeHasHistory`；`versions.workflowVersions[]`

## 示例与验证

- 示例全部通过 `validators.validate_ir_document`（必填键、capabilities 计数一致性、form/workflow 子结构完整性）；测试见 `agents/06-automation/tests/RESULTS.md`。
- 规范工具链：`agents/06-automation/usage.md`（normalize → ir → deps → snapshot/diff → validate → accept；在线采集仅经网关且默认离线）。
''')

# 14 evidence index doc & 15 unresolved doc are rebuilt with links to root files; write concise pointers here
w('14-EVIDENCE-INDEX.md', '''# 14 — 证据索引与原始响应定位

权威机器可读索引：根目录 `EVIDENCE_INDEX.json`（含 sources / items / gatewayCalls / perModuleEvidence）。

## 原始证据根（只读保留，不改动）

| 证据 | 路径 | 规模 |
| --- | --- | --- |
| 表单目录/分组/依赖/模板/标准化 | `eteams-form-export/{catalog,normalized,dependencies,workflow-mapping,reports}` | 180 表单 / 2655 字段 |
| 表单原始响应 | `eteams-form-export/raw/forms/<module>/<formId>/` 与 `raw/catalog`、`raw/dictionaries` | 1215 文件 / 11.64MB |
| 前端与抓包 | `eteams-form-export/evidence/{frontend,*.json,api-catalog.json}` | 14 个 JS + 3 个抓包 |
| 66 流程导出 | `C:/Users/imac/Desktop/泛微/eteams-workflow-export/` | 66 workflow JSON（53MB）+ api-catalog + dependency-map |
| 合同台账专项 | `C:/Users/imac/Desktop/泛微/eteams-7962678682880711187/` 与 `eteams-dependency-.../` | 原始配置/字段/子表/13 表单依赖/3 模板 |
| 本轮网关真实只读响应 | `evidence/api-calls/`（a02-formula / a03-unresolved / a05-eval / probe） | 见 `logs/api-calls.jsonl` |
| 基线复核与哈希 | `reports/baseline-verification.json`、`evidence/hashes/baseline-sha256.json` | 8 个基线文件 SHA-256 |

## 各模块证据定位

- 控件：`agents/01-controls/control-evidence-index.json`（每控件 → 字典 raw / 样本 normalized / 原始 layout|preview 路径）。
- 公式：`agents/02-form-logic/formula-registry.json`（rawFile 指向 `evidence/api-calls/a02-formula/details/fd-*.json`，evidenceFile 指向 normalized 样本）；函数证据 `evidence/api-calls/a02-formula/probe1/formula-funclist-empty.json`。
- 关联/未解决：`agents/03-relations/unresolved-dependencies.json`（含 apiEvidence 指向 `evidence/api-calls/a03-unresolved/getForm-*.json`）；`external-detail-schema.json`（每条引用 evidenceFile 指向 raw layout/preview）。
- 流程：`workflow ID` → `C:/Users/imac/Desktop/泛微/eteams-workflow-export/workflows/<id>.json`（内嵌 rawFiles 原始响应）。
- 平台模块：`agents/05-platform/platform-feature-catalog.json`（每功能 evidence/staticApis）。

## 脱敏与安全

- 所有交付物与索引不含 Cookie/Token/密码/认证头；人员姓名/ID 在流程参与者等交付物中已脱敏（原始证据文件除外，仅本地只读保留）。
- 审计：`reports/deliverable-audit.json`（敏感模式扫描 + 交付物存在性/JSON 合法性/验证等级枚举）。
''')
w('15-UNRESOLVED-AND-LIMITS.md', '''# 15 — 未解决项、已知限制与待平台实验清单

权威机器可读：根目录 `UNRESOLVED_ITEMS.json`、`VALIDATION_MATRIX.json`、`reports/lead-audit-notes.md`。

## 1. 未解决依赖（19 条，已逐条只读核查）

- 流程引用但不在目录的 3 个表单（4742760985896824065 日营业报告、4742762768484394776 周营收报表、4745114955914066589 外勤协助申请表）：`getForm(biaoge)` 返回存在且 `form.status=disable` → **已停用表单引用**（api_verified）。
- 表单字段关联目标 1262952712939282433【华】差旅制度（2 条：出差审批单-费用查询、出差报销单-差旅补贴标准）：`getForm(biaoge)` 返回 enable 但不在表单管理目录 → **目录外存在**（api_verified；为何未在目录未确认）。
- 其余 14 条 targetFormId 为空 → **empty_config_placeholder**（控件已放置未选目标，不是数据缺失；sample_verified）。
- 结论：在可查询范围内“找不到目标表单”的真实缺失依赖为 **0**。逐条见 `registries/unresolved-dependencies.json`。

## 2. 无法读取 / 缺失

- 流程 4742760985896824065（日营业报告）`getXml` 无 xml（停用+自由流程）→ 流程图节点/连线无法解析（not_verified）。
- 5 个已删除表单：3 个 layoutDetail 为空 + 2 个 getForm 返回 form=null（均非启用表单）。
- 新版字段级显隐/必填/只读联动条件：117 个新版布局无该配置对象；是否存在独立接口未验证（not_verified）。
- 表单级事件/业务规则/按钮真实配置：未发现任何样本（not_verified）。
- 流程历史版本：getAllVersionInfo 仅 1 个版本，无历史版本样本。

## 3. 观测差异与修订（见 reports/lead-audit-notes.md）

- AUD-01：启用字段 controlType 43 类；旧注册表 46 类含仅已删除表单出现的 Switch/EinvoiceComponent/PositionComponent。
- AUD-02：旧 normalized 42 子表 = DataTable 30 + 新版 SubTableControl 12；**老版 7 个 SubTableControl 漏收**（合同台账 4、收款登记单 2、退款与业务支出申请表 1），既有依赖图未含 SubTableControl 边；本知识库已在 Agent 03/06 补齐并修订口径。
- AUD-03：流程条件连线按 links[].hasCondition 复算 34（旧完整性报告写 35），以 34 为准。

## 4. 需要平台实验的配置（不自行写入）

- 控件出厂默认属性/枚举（新建控件时不改任何值观察保存请求）。
- 新版字段条件联动、表单级事件/按钮的保存结构与运行时行为。
- 打印模板、视图/列表字段配置、自动化规则/定时任务/通知模板是否存在及保存结构（需在实验应用新建后只读观察导出/抓包）。
- 关联字段 selectColumn/columnFields 字段映射、SubTableControl 展示/统计运行时行为、条件表达式运行时求值。
- 公式函数运行时计算验证（200 函数注册表已 api_verified，行为未逐一运行验证）。
- 应用包/菜单/使用范围/权限表单（cusapp）配置结构。

## 5. 尚未验证但可能存在的配置（not_verified）

- 新视图/列表/打印/自动化模块（未发现证据，不等于不存在）。
- 流程触发条件/流程事件自动化配置。
- allFields 414 注册组件与设计器 55/41 组件类型的语义映射（EB 组件多数未在业务字段出现）。
''')
print('kb docs & registries & samples written')
