# 新版审批与业务台账 API 配置（V6）
在当前有权限的已登录表单设计器运行 scripts/export_old_form.js（V6，新旧统一，旧文件名保留），只读当前表单配置，不访问历史业务记录或凭据，不发送至其他域名。老版分支沿用 V4。新版实测 workflow 默认起始节点布局及 biaoge 默认 PC 布局；动态默认或独立节点布局尚未验证，不猜测接口和 ID。

## 实测接口
|路径|方式|用途|
|---|---|---|
|/api/bs/workflow/pathdef/formdesigner/getBaseInfoForFormDesigner|POST JSON|由当前 URL 的 formId/workflowId 等取默认布局、工作流及过滤规则|
|/api/workflow/core/form/builder/getFormLayout?formId=...|POST JSON|使用初始化数据构造 customParam，返回实际组件与布局|
|/api/formdatareport/form/builder/getFormLayout?formId=...|POST JSON|业务台账，从 /sp/formreport/designer/business/{formId} 取得表单 ID，直接查询默认布局（无初始化请求）|
|/api/form/datasources/queryDataSourcesByTemplateId/{templateId}|POST JSON|参数 templateId；formDataTemplate.detailsList 包含选项|
|/api/form/local/formComponent|POST JSON|needLayoutComponent:true；94 种表单组件目录|
|/api/ebuilder/coms/component/list|GET|pageId、module=WORKFLOW 或 FORMDATAREPORT、returnCompTmpl=1；审批 175 种、业务台账 154 种设计器组件目录|
|/api/workflow/core/form/field/manage/list/all/fields|POST JSON|414 种全平台组件目录，不是实际字段|
|/api/workflow/core/business/listBusinessField|POST JSON|15 个系统字段定义，不是普通自定义字段|
|/api/formdatareport/business/listBusinessField|POST JSON|module=biaoge、browserParam.module=biaoge、scenario=FORM_FIELD_QB_CODE；1 个系统字段|

业务台账请求 JSON 为 formId、module=biaoge、layoutId 空字符串、customParam 空对象、designerParam={onlyLayout:false,convert:false}、form={id:formId}；不添加猜测的 layoutMultiId，使用响应默认布局。具体请求参数以脚本为准。formId、workflowId、布局组 ID、布局版本 ID 必须区分，用字符串保存 ID，保留响应原文；默认布局、页面 ID、模块不一致则停止。按当前组件里的 templateId 去重，仅请求被引用的配置；数据源缺失、多级/关联语义未验证记录 issues。不要把三个目录或系统字段目录全部生成到目标表单。

## 实测与解析
合同审批单（翻新）V5 真实导出：179 个组件和同版本 WEF 的 ID、配置（API config 对应 WEF configMap）、prop、顺序一致；两个数据源共 34 项，分别被三个下拉字段引用，WEF 的这三个 options 均为空；issues 为空。API 增补 formBaseSetting、tableName 等内容，WEF 则保有若干额外版本及时间元数据，不能声称 API 是 WEF 的完全超集。
合同台账（翻新）V6 真实导出：95 个组件、ID、配置、排列顺序及布局树与同版本 WEF 一致，两个数据源共 34 项；表单组件 94、设计器目录 154、全局目录 414、业务系统字段 1，issues 为空。业务台账的 previewData、getCount 等涉及实际数据，不采集。
python3 scripts/forms.py inspect CONFIG.json：验证表单与默认布局 ID、组件数及类型，复用 WEF 的布局树和映射规则，sourceTemplates 保留有效选项、原始字符串值、顺序、默认值，过滤删除/归档项；逐控件输出 referenced_options。组件字典计数单列。原始 JSON 保留全部响应供核查，避免将配置中的内部组织/用户 ID直接复制到云枢。
## 新版 JSON 直接生成候选 ZIP（2026-12-16）
- 在 PLAN.json 的 forms[].path 中直接填写 V6 新版 JSON 文件名，通过 `migrate.py --plan PLAN.json` 或 `pack_chain.py`；无需 WEF 中转。读取经 read_new 验证的唯一 PC 布局，formId 从 API 外层取得，不补造 WEF 版本元数据。实际 179/95 个组件均通过读取及候选规划。
- 已获取且非复杂的 templateId 单层数据源自动补入选项，保留原始字符串编码和顺序；与内联选项冲突、缺失或多级时记录 pending，不猜测替代数据。源 API issues 原样传播到严格检查；不迁移流程与动作流。二维码/条形码无 dataKey 时仅授权草稿使用说明占位，严格模式阻止出包。
- 单行文本合成测试通过直接 JSON→ZIP→读回、引用选项测试通过。真实合同审批单、合同台账仅做本地规划，保守审计仍有大量未验证属性和布局差异，不宣称生成/导入成功。必须使用真实干净原生基包及控件样本，默认 convert 直接出包并报告差异；strict 仅按需启用。
- 老版也可直接打包，使用独立适配器及明细表规则（见 old-form.md），不套用新版关联子表规则。不要将接口未包含的审批流程、动作流和节点权限称为已迁移。
