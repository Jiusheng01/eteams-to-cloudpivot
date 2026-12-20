# 13 — 源端标准化中间模型（Source IR）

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
