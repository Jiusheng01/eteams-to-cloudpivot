# 01 — 泛微功能目录与平台模块结论

数据来源：`registries/platform-feature-catalog.json`（20 个功能点评估）、`registries/application-schema.json`、`registries/view-schema.json`、`registries/automation-schema.json`、`registries/print-template-schema.json`、`registries/permission-reference-schema.json`。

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
- 前端静态接口路径共 0 条（位于 `platform-feature-catalog.json.frontendStaticApiPaths`，均未在真实请求中验证，除已列入 api-registry 的只读接口）。
- 受限：不采集组织/人员/权限明细；仅记录配置引用结构（见 12）。
