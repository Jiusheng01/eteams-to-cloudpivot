# 老版 eteams 审批与业务台账表单配置
老版没有 WEF 导出入口（已在报销申请实测）。用浏览器已有登录会话读取，不要求用户提供账号、密码、Cookie、授权请求头或 HAR。只在用户有权限的当前老版审批或业务台账页面运行 export_old_form.js（V6 统一导出，老版仍使用 V4 响应格式）；检查代码后用 DevTools Sources / Snippets 运行。识别 workflow 与 biaoge，其他模块仍须核实接口。每表导出一次 JSON，不枚举未知 ID。

## 实测接口（同源 POST，仅查询）
|路径|参数|格式|
|---|---|---|
|/api/workflow/core/form/old/findPreviewFrom|formId,module,layoutMultiId|URL encoded|
|/api/workflow/core/form/old/findFieldLayoutList|formId,module|JSON|
|/api/formdatareport/form/old/findPreviewFrom|formId,module=biaoge,layoutMultiId（默认布局允许省略，地址池实测）|URL encoded|
|/api/formdatareport/form/old/findFieldLayoutList|formId,module=biaoge|JSON|
|/api/form/datasources/queryDataTemplateById|templateId|JSON|
|/api/formdatareport/biaoge/queryDateDetailsByDetails|templateId,detailsLevel:"1"|JSON|

从当前 form_builder iframe 的 /formapp/freeform/edit/{formId}/workflow?layoutMultiId=...（审批）或 /formapp/freeform/edit/{formId}/biaoge?apiModule=formdatareport（业务台账）获得 formId 和模块，坚持 ID 为字符串。布局 ID 不存在时，业务台账优先检查实际加载的 iframe URL，再以 formId/module 请求默认预览；仅接受同表、同模块且 formLayoutMultiple.isDefault=true、terminalType=PC、versionId 与当前 layoutId 一致的结果。默认布局自动取得已在地址池真实验证；若返回不匹配，提示用户从当前预览请求 Payload 复制 layoutMultiId，不推算、不枚举。V4 保留 layoutIdSource、activeLayoutId、module 和原响应；非默认或其他设计器尚未普遍验证。原响应正文以字符串保存，规避 JS 舍入 19 位数字。配置可能含创建者等内部元数据；本机文件按公司规则保管。请求异常时明确停止或在 issues 记录未补齐的模板，不称完整。多级/关联模板仅一级已确认，不猜测子级请求参数。

## 解析
执行 forms.py inspect OLD.json 或 old_form.py OLD.json。验证 formId、multipleLayoutId、layoutId、fieldId、parentId、layoutDetail 两份完全一致；字段接口可能含其他布局版本记录（业务台账地址池实测 12 条中 11 条属于当前布局），先按 preview.formLayout.id 精确筛选，其他版本单列 otherLayoutRecords，不迁移也不误报为当前布局字段；主树结构保留 ColumnPanel size/子槽、DataTable 子字段、列宽和默认行数。带 templateId 时查定义与选项，校验 ID、层级、删除/归档状态，保留原值及顺序；静态选项读取 selectionId 或 valueKey，字符串 false 不能转真。字段 ID 不等于字段编码，源候选 f_{id} 及报告返回的目标编码必须在真实目标中验收。
- 审批报销申请样本 11 个字段及一个 DataTable，12 条记录一致；一级模板 14、19 个选项。业务台账地址池 V4 实测 layoutIdSource=server_default_layout，11 个当前字段全部匹配，另 1 条其他布局记录；5 行两列 + 1 行单列，无分组，静态选项 12 / 3 个，引用模板 14 个选项，issues 和 pending 均为空。不要据此声称其他表单或流程配置全部支持。
- 老版 DataTable 是可编辑明细表，不能套用 WEF SubTable 关联展示、只读、rows=0 规则；使用独立原生可编辑子表生成器，基于 201 + CHILD_TABLE 样本，保留子模型及列、默认行数，权限及联动仍须导入验收。
- 复用 schemas/control-mapping.json 的 WEF 数字类型映射作为目标候选；老版 DateComponent、FileComponent、Money、FormComponent 等先归一化，Money 格式及关联目标实际绑定待确认。非实测老版类型不宣称等价。
- ## 老版 JSON 直接打包
- `pack_chain.py` 现在直接读取老版 API JSON，无需 WEF，内部 `old_api_pack.py` 归一化已验证的布局树及字段。源候选键统一为 `f_<fieldId>`，转换时按长度规则生成目标短编码，报告保留完整源键及映射，不声称是源库真实字段编码。
- ColumnPanel 映射列结构，Fold 映射原生分组候选，说明和分割线保留为静态展示；无法保持复杂列槽的布局会明确报告。数据项使用共同映射，选项以真实选项 ID 与名称构建；缺少原生下拉样本时只能授权降级为单选框。未知字段类型、旧联动、公式、货币格式及外部表关系列入差异报告。
- DataTable 使用原生子表，独立子模型与子字段编码、列顺序、宽度候选、必填、只读、默认行数；子表与子模型引用及列序在 ZIP 读回时独立检查。默认不执行源 JS、不自动绑定子表跨表引用、批量添加和合计规则。
- 同新版的计划格式、干净原生基包、原生样本要求、convert/inspect/strict/draft 和输出路径一致。老版候选编码未验证，默认 convert 直接出包并报告差异。10 份真实样本通过规划，合成回归生成 ZIP 并读回通过；真实部署导入未验证。

- 2026-12-16 真实验收：Employee 和 FormComponent 的 relateMultiple=false 与实际均可多选矛盾；禁止推断该属性就是单多选开关。只有显式 isSingle 或实际设计器/用户证据才确认；缺失则报告 old_selection_mode_unverified。用计划 selectionModes 按目标候选字段编码记录 single/multi，不能将个案普遍强制多选。

- 字段 describe 是填写提示，不是默认值或输入框占位符。原生控件样本有 tips 时迁移纯文本到 options.tips（转义 HTML），同时保留 placeholder；缺少 tips 报告 field_help_unmapped，不凭空生成脚本/CSS。真实显示位置待导入验收。
