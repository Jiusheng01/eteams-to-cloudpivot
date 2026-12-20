# Native CloudPivot 8.6.51 resources

## Bundled user-approved reference base

The skill bundles `assets/cloudpivot_8.6.51/native_base_all_controls_8.6.51.zip`, supplied by the user from their CloudPivot 8.6.51 deployment. It is the default native reference/base candidate and the authoritative source for native package envelopes and control samples in this workspace. Do not ask the user to upload this same archive again for routine work.

This archive is a published full-control test application (`all_001`), not a pristine blank template. It contains one published default sheet plus a draft print sheet, a print-template reference, two view queries, 11 data-rule samples, and 7 business-rule entries. Some controls refer to other test models. These are intentional reference evidence, not automatically safe business configuration to copy into a derived app.

Before building a target app, the packager must:

1. Clone the archive into a working copy; never modify the bundled asset.
2. Replace the application code, model/sheet codes, IDs, and all internal references consistently.
3. Keep native envelope/default entries required by the 8.6.51 importer.
4. Treat the 11 data-rule entries as control/default-rule samples. Copy only rules whose field binding is remapped and whose semantics are understood; otherwise report them as samples and omit from the target model.
5. Treat the 7 business-rule entries as platform-default candidates. Preserve only entries proven to be platform defaults by exact signature; do not copy test/business-specific rules blindly.
6. Remove or remap the draft print sheet, print-template reference, view queries, buttons, and external relation references unless the target migration plan explicitly needs them.
7. Run `preflight.py`, `validate_migration.py`, and ZIP read-back checks. If any unknown active configuration remains, stop and report it rather than silently deleting it.

## Bundled V3.1 designer JSON and schemas

- `assets/cloudpivot_8.6.51/cloudpivot_form_config_v3.1.json`: full designer-state export from the user's test application.
- `schemas/control_catalog.json`: four groups of control catalogue entries.
- `schemas/control_schemas.json`: control property schemas.
- `schemas/control_defaults.json`: captured default property values.
- `schemas/cloudpivot-control-schema-8.6.51.json` and `schemas/control-mapping.json`: normalized migration references.

These JSON resources explain control types/defaults; the native ZIP remains the source for actual application-package envelopes. They are not interchangeable.

## Runtime status

The bundled archive and JSON were inspected locally. The archive is user-approved as the migration base/reference, but target-environment import/runtime behavior and all external relation bindings are not thereby verified. Keep these distinctions in the migration report.


## 内置全控件基包（v2.2.4）

`assets/cloudpivot_8.6.51/native_base_all_controls_8.6.51.zip` 是用户批准的控件原型库。预检通过精确内容摘要识别该内置包，不会把相同文件名的外部 ZIP 自动信任。生成客户应用时，复制原生控件默认结构，清除样本业务规则、按钮、打印模板和查询条件，并按目标字段重建视图。原包中的 11 项数据规则仅作为参考样本保留在资源 ZIP，不会直接复制到客户应用；平台默认业务规则按白名单保留。

## v2.2.4 基包预检修复

内置全控件 ZIP 通过固定的成员内容摘要识别。只有与随包资源完全一致的内置 ZIP 才走内置基包白名单；任何修改过的副本或用户外部 ZIP 仍走原严格预检。生成目标应用时：保留云枢原生 DM/Form/View/Workflow 外壳及控件原型；移除样本 `bizDataRuleModels`、自定义按钮、打印模板引用和样本查询条件；仅保留明确标记为平台默认的业务规则；按目标字段重建查询列。内置 ZIP 中的 11 项字段规则保留作参考，不复制到迁移目标。
