# eteams → CloudPivot 8.6.51 机器可读映射库与公式转换

本目录是 `migration-framework` 的映射库（JSON，全部 UTF-8、确定性、可解析）。只读研究依据来自 `eteams-research/agents/**`、`cloudpivot-export/lab-automation/agents/**` 与 `migration-framework/legacy/v2.2.5/`（v2.2.5 zip 已解包到该目录）。本库不执行任何平台/网络写调用。

## 1. 文件清单

| 文件 | 内容 |
|---|---|
| control-mapping.json | eteams 控件（43 个启用表单控件 + 有实际使用计数的布局控件 = 76 条）→ CloudPivot 控件；并附 50 个 CloudPivot 注册控件 targetControls 参考 |
| property-type-mapping.json | eteams typeRawKey → CloudPivot propertyType / dataItemType（65 条） |
| control-property-mapping.json | eteams 控件属性 → CloudPivot control option（39 条） |
| layout-mapping.json | 布局组件/样式 → 24 栅格/容器/分组/标签页等（17 条） |
| relation-mapping.json | 6 类 eteams 关联 + 合同台账 4 条专用实例（不得当通用规则）（10 条） |
| formula-mapping.json | 50 个公式字段实例 + 200 个 eteams 函数 + 12 个操作符（converter 读取函数策略） |
| workflow-node-mapping.json | eteams 4 类节点 + CIRCULATE 候选（5 条） |
| workflow-action-mapping.json | eteams 56 个 nodeMenu 操作 → permittedAction/btnConfigList 候选 |
| permission-mapping.json | 工作流字段权限、发起权限、未暴露的列表权限等（11 条） |
| organization-mapping-schema.json | 参与人规则/组织引用结构映射（12 条，仅 ID/类型，不含个人信息） |
| view-mapping.json | eteams 视图/组件展示配置 → CloudPivot 视图；含目标地址池样本观察（12 条） |
| business-rule-mapping.json | 表单联动/事件/条件路由 → businessRule 候选；目标仅 7 条系统默认规则（10 条） |
| data-rule-mapping.json | eteams 校验规则 → 控件 options / dataRule 候选（8 条） |
| action-mapping.json | 自动化/通知/定时任务/动作流/自定义按钮（8 条） |
| unsupported-mapping.json | 从上述文件汇总的所有 unsupported/unknown/needs_manual_review 条目（不包含仍需依赖的 needs_dependency；它们留在原文件） |

每条映射条目都包含：`mappingId/sourceType/sourceProperty/targetType/targetProperty/transformation/prerequisites/dependencies/limitations/confidence/verificationStatus/evidence/testCases/testedPlatformVersion/classification`。`classification` 只能取 `direct/transformed/composite/needs_dependency/needs_manual_review/unsupported/unknown`；`verificationStatus` 只使用统一验证状态（`static_verified/sample_verified/needs_dependency/not_verified` 等），绝不写 `passed`。

### 证据与验证口径

- `static_verified`：仅表示前端 JS / schema / 样本结构静态对应，不是保存/导出/导入/运行验证。
- `sample_verified`：只读样本中确实观察到该目标结构（例如地址池的 propertyPermissions、7 条默认业务规则、8 条数据规则、视图列）；不代表迁移后保存或运行通过。
- `needs_dependency` / `not_verified`：候选或未验证；`targetProperty` 为 `null` 时，候选目标只放在 `candidateTargetProperty` / `candidateTargetControlTypes` 等附加字段中，不冒充已确定映射。
- `unsupported` / `unknown`：不自动转换；源配置保留并记录原因。
- 所有证据都是本工作区现有文件路径；没有用外部 URL 当已证事实。
- 合同台账 4 条外部关联明细仅为实例（`REL-INST-*`），不得当通用子表规则。

## 2. Python API

将 `migration-framework/src` 加入 `sys.path`（或在 `migration-framework` 下安装 `pip install -e .`，依赖仅标准库）：

```python
import sys
sys.path.insert(0, r"migration-framework/src")
from eteams_to_cloudpivot.mappings import load_mapping, available_mappings, validate_mapping
from eteams_to_cloudpivot.converters.formula_converter import (
    convert_formula, context_from_registry_record, is_converted,
)

# load_mapping(name: str) -> dict
cm = load_mapping("control-mapping")           # 或不带 .json 的名字
fm = load_mapping("formula-mapping.json")
assert validate_mapping(cm, "control-mapping.json") == []
assert "formula-mapping" in available_mappings()

# convert_formula(formula_text: str, context: dict | None) -> dict
result = convert_formula(
    "{【华】业务台账.累计已收款}/{【华】业务台账.实际应收金额}*100",
    {"formula_id": "demo", "form_id": "1257851786304274433",
     "field_map": {
         "{【华】业务台账.累计已收款}": {"targetCode": "received", "formId": "1257851786304274433", "sameForm": True},
         "{【华】业务台账.实际应收金额}": {"targetCode": "receivable", "formId": "1257851786304274433", "sameForm": True},
     }},
)
assert result["status"] == "converted"
print(result["cloudpivotExpression"]["formula"])  # (({received}/{receivable})*100)
```

### `load_mapping(name, validate=True)`

- 参数：文件名或去掉 `.json` 的 stem；只从 `migration-framework/mappings/` 解析，忽略目录前缀并拒绝目录穿越。未知名字抛 `KeyError`，结构损坏抛 `ValueError`。
- 返回全新 `dict`（调用方修改不会污染缓存/其他调用方）。
- `validate_mapping(obj, source)` 检查所有条目必需字段、唯一 mappingId、枚举值、evidence 为非空列表等。
- `available_mappings()` 列出所有可加载映射 stem。

### `convert_formula(formula_text, context) -> dict`

纯本地确定性转换（stdlib only，不使用 `eval`、不调用平台）。`context` 字段：

| 字段 | 说明 |
|---|---|
| `formula_id` / `formulaId` | 可选，eteams 公式 ID，仅追踪与确定性 editorMark |
| `form_id` / `formId` | 可选，所属表单 ID，用于同表判断 |
| `field_map` | `{源引用原文: {"targetCode": "目标数据项code", "formId": "...", "sameForm": true}}`；descriptor 也可直接是目标 code 字符串 |
| `fields` | 同义列表：`[{"ref": "{表单.字段}", "targetCode": "...", ...}]` |
| `allowCrossForm` | 默认 `false`。跨表引用（sameForm=false）会被阻断为 unsupported，需显式人工/实验确认后才可传 true |

`context_from_registry_record(record)` 可针对 formula-registry 的单条记录生成覆盖上下文：使用 `parameters[].title` 匹配引用（116/116 命中），目标 code 为临时占位 `pending_<sourceFieldId>`（不是可用的最终 CloudPivot 字段编码）；同表由 `parameter.formId == record.formId` 判断。

返回结构（均为 JSON 可序列化）：`status` (`"converted"` / `"unsupported"`)、`supported`、`classification`、`confidence`、`verificationStatus`、`sourceFormula`、`sourcePreserved`（永远保留原始输入，包括空白/换行）、`sourceSha256`、`ast`（解析失败为 null）、`ir`（FormulaIR v1：AST、字段引用决策、函数决策、unsupported、resultingExpression）、`fieldReferences`、`functions`、`unsupported`（阻断原因数组）、`unresolved`（未解析引用/标识符子集）、`warnings`、`mappingRefs`、`cloudpivotExpression`、`cloudpivotFormulaConfigDraft`。

**成功条件（严格）**：
1. 词法/递归下降解析成功（数字、字符串、`{表单.字段}`、函数调用、括号、`+ - * /` 等，含旧式 `['D']` 数组字面量）；
2. 每个字段引用在 context 中有目标 code 且为同表（`sameForm=true` 或 formId 相同）；跨表/缺失均阻断；
3. 每个函数在 formula-mapping.json 的 `functionMappings` 中有 `classification ∈ {direct,transformed,composite}`、`verificationStatus` 属于已验证集合且 `targetProperty` 非空；当前 200 个函数全部未知/未验证，所以含函数的公式一律 unsupported；
4. 操作符仅为静态已验证的 `+ - * /`（及一元正负号）；比较/逻辑运算符、数组字面量阻断。

成功时输出：
- `cloudpivotExpression = {"formula": "...", "editorText": "<field-xxxxxxxx>targetCode</field-xxxxxxxx> ...", "editorMark": "field-xxxxxxxx"}`：CloudPivot `formulaConfig.expression` 候选 JSON 对象；`editorText` 用确定性 editorMark 标记字段（来自 JS 前端 `parseFormulaFromEditorText` 的 `<mark>id</mark>` 约定）；
- `cloudpivotFormulaConfigDraft = {"formulaType":"EXPRESSION","expression":"<上面对象的 JSON 字符串>","resultType":null,"resultFormat":"","draftOnly":true,...}`：`resultType` 枚举尚未验证，故意留空，需保存/导出探针确认；
- `verificationStatus="static_verified"` 只覆盖语法/结构，**不是** save/export/import/runtime verified；`confidence="medium"`。

失败时：`status="unsupported"`、`supported=false`、`cloudpivotExpression=null`、`cloudpivotFormulaConfigDraft=null`、`sourcePreserved` 与输入完全一致，`unsupported` 给出机器可读 code（如 `FUNCTION_MAPPING_UNVERIFIED`、`CROSS_FORM_REFERENCE_UNVERIFIED`、`OPERATOR_MAPPING_UNVERIFIED`、`UNRESOLVED_FIELD_REF`）。绝不会用空串/常量冒充成功。

## 3. 覆盖与限制（详见 reports/FORMULA_COVERAGE.json）

- 50/50 eteams 公式正文确定性解析并产生结果；17 个仅含同表字段引用/字面量/四则运算的公式输出 CloudPivot 表达式候选（`static_verified`，字段 code 为 `pending_<sourceFieldId>` 占位）；
- 33 个 unsupported，全部保留原文且不输出表达式：31 个含函数（200 函数无已证实的目标函数目录；CloudPivot `dataRuleApi.getFuncList` 响应未采集），2 个旧版 `当前数据` 引用跨表/无 formId 未证实；
- 116 个字段引用全部匹配到源参数并生成目标占位 code，其中 105 个同表；9 个跨表引用阻断；未解析引用/标识符计数 0；
- 200 个函数映射全部 `not_verified`（9 个实际使用为 `needs_dependency`，其余 `unknown`）；同名 target 仅假设，不写入 `targetProperty`；
- 未做任何 CloudPivot 保存、导出、重导入或运行时计算验证。

## 4. 测试

在 `migration-framework` 目录或工作区根：

```
python -m unittest migration-framework/tests/unit/test_mappings_formula.py -v
# 或在 migration-framework 下：
python -m unittest tests.unit.test_mappings_formula -v
```

`mappings/_build_formula_artifacts.py` 可重建 formula-mapping.json / FORMULA_COVERAGE.json / UNSUPPORTED_FORMULAS.json（纯本地）。
