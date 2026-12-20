# 03 — 新旧版设计器配置规范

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
