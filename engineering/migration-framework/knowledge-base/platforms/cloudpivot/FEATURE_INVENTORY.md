# 奥哲云枢 8.6.51 — FEATURE INVENTORY

> 生成时间: 2026-12-19T00:02:33+08:00 · applicableVersion: 8.6.51 · 机器可读: [FEATURE_INVENTORY.json](FEATURE_INVENTORY.json)

## 版本依据
- cloudpivot-export/batch1-result/verification-report.md: 奥哲云枢 8.6.51（ZIP version.md = 8.6.51）
- cloudpivot-export/research/phase3/completeness-report.md: 奥哲云枢 8.6.51
- 所有条目标 applicableVersion: 8.6.51；未引用其他版本能力。

## 计数与验证分布
- feature 总数: 115 = 50 control + 65 capability
- byCategory: {"control": 50, "form": 12, "data-model": 6, "relation": 5, "workflow": 15, "view": 6, "rule": 8, "action": 3, "permission": 4, "zip": 6}

| verificationStatus | count |
|---|---:|
| static_verified | 8 |
| sample_verified | 71 |
| save_verified | 12 |
| export_verified | 2 |
| import_verified | 0 |
| runtime_verified | 0 |
| needs_dependency | 13 |
| not_verified | 9 |

import_verified=0, runtime_verified=0。Batch1 的 save_verified / export_verified 仅适用特定草稿对象 lab_b1_missing (published=false)。

### 类别 x 状态
| category | total | static | sample | save | export | needs_dependency | not_verified |
|---|---:|---:|---:|---:|---:|---:|---:|
| control | 50 | 0 | 43 | 6 | 0 | 1 | 0 |
| form | 12 | 4 | 5 | 2 | 0 | 1 | 0 |
| data-model | 6 | 0 | 2 | 3 | 0 | 1 | 0 |
| relation | 5 | 0 | 1 | 1 | 0 | 3 | 0 |
| workflow | 15 | 2 | 9 | 0 | 0 | 4 | 0 |
| view | 6 | 0 | 4 | 0 | 0 | 0 | 2 |
| rule | 8 | 1 | 2 | 0 | 0 | 3 | 2 |
| action | 3 | 1 | 0 | 0 | 0 | 0 | 2 |
| permission | 4 | 0 | 2 | 0 | 0 | 0 | 2 |
| zip | 6 | 0 | 3 | 0 | 2 | 0 | 1 |

## 独立复算
从 control_schemas.json 复算: 51 schema; schema.properties 合计 1163; 不同属性名 188; catalog 47; registry 50 (补 14,203,300); 未注册 Label(0) 9 属性。matrix 1163 行与 schema 一致。

## 控件 features (50)
| featureId | control name | status |
|---|---|---|
| CP-CTL-001 | 单行文本 | sample_verified |
| CP-CTL-002 | 长文本 | sample_verified |
| CP-CTL-003 | 日期 | sample_verified |
| CP-CTL-004 | 数值 | sample_verified |
| CP-CTL-005 | 单选框 | sample_verified |
| CP-CTL-006 | 复选框 | sample_verified |
| CP-CTL-007 | 下拉单选框 | sample_verified |
| CP-CTL-008 | 逻辑 | sample_verified |
| CP-CTL-009 | 附件 | sample_verified |
| CP-CTL-010 | 图片 | sample_verified |
| CP-CTL-011 | 地址 | sample_verified |
| CP-CTL-014 | 地址 | save_verified |
| CP-CTL-015 | 手写签名 | sample_verified |
| CP-CTL-017 | 超链接 | sample_verified |
| CP-CTL-019 | 下拉多选框 | save_verified |
| CP-CTL-024 | 电话 | sample_verified |
| CP-CTL-028 | 时间 | sample_verified |
| CP-CTL-050 | 人员单选 | sample_verified |
| CP-CTL-051 | 人员多选 | sample_verified |
| CP-CTL-060 | 部门单选 | sample_verified |
| CP-CTL-061 | 部门多选 | sample_verified |
| CP-CTL-062 | 混合选人 | sample_verified |
| CP-CTL-080 | 关联单选 | sample_verified |
| CP-CTL-081 | 关联多选 | sample_verified |
| CP-CTL-082 | 关联引用 | sample_verified |
| CP-CTL-089 | 计算公式 | sample_verified |
| CP-CTL-090 | 关联查询 | sample_verified |
| CP-CTL-100 | 单据号 | sample_verified |
| CP-CTL-101 | 创建人 | sample_verified |
| CP-CTL-102 | 创建人部门 | sample_verified |
| CP-CTL-103 | 修改人 | sample_verified |
| CP-CTL-104 | 创建时间 | sample_verified |
| CP-CTL-105 | 修改时间 | sample_verified |
| CP-CTL-106 | 拥有者 | sample_verified |
| CP-CTL-109 | 拥有者部门 | sample_verified |
| CP-CTL-200 | 分组标题 | sample_verified |
| CP-CTL-201 | 子表 | save_verified |
| CP-CTL-202 | 描述说明 | sample_verified |
| CP-CTL-203 | 表单标题 | sample_verified |
| CP-CTL-249 | 按钮 | sample_verified |
| CP-CTL-250 | 文字识别 | save_verified |
| CP-CTL-251 | 电子签章 | save_verified |
| CP-CTL-252 | AI控件 | sample_verified |
| CP-CTL-253 | AI智能填充 | sample_verified |
| CP-CTL-254 | 审批信息 | needs_dependency |
| CP-CTL-300 | 子表汇总 | save_verified |
| CP-CTL-497 | 分割线 | sample_verified |
| CP-CTL-498 | 网页嵌入 | sample_verified |
| CP-CTL-499 | 容器 | sample_verified |
| CP-CTL-500 | 标签页 | sample_verified |

## 能力 features
### form (12)
| featureId | featureName | status |
|---|---|---|
| CP-FORM-01 | 表单草稿保存（bizsheet/update） | save_verified |
| CP-FORM-02 | 表单读取（bizsheet/get） | sample_verified |
| CP-FORM-03 | 表单发布（bizsheet/publish） | static_verified |
| CP-FORM-04 | 表单布局 draftViewJson（24 栅格行） | save_verified |
| CP-FORM-05 | 字段显隐（displayFormula / visible） | static_verified |
| CP-FORM-06 | 必填校验（requiredFormula） | static_verified |
| CP-FORM-07 | 只读条件（readonlyCondition / readonlyFormula） | static_verified |
| CP-FORM-08 | 字段默认值（defaultValue） | sample_verified |
| CP-FORM-09 | 计算公式控件 formulaConfig（type 89） | sample_verified |
| CP-FORM-10 | 数据填充 fillDataItems | sample_verified |
| CP-FORM-11 | 表单前端事件 frontEndEvents | needs_dependency |
| CP-FORM-12 | 表单 PC/移动/打印标志（mobileIsPc, printIsPc） | sample_verified |

### data-model (6)
| featureId | featureName | status |
|---|---|---|
| CP-DM-01 | 业务模型创建（bizmodels/create） | save_verified |
| CP-DM-02 | 数据项创建（bizproperty/create） | save_verified |
| CP-DM-03 | 数据模型读取 API（bizmodels/get_all, bizproperty/list） | sample_verified |
| CP-DM-04 | 子表数据项 subSchema.properties（内嵌列） | save_verified |
| CP-DM-05 | 数据模型系统默认字段与字段统计口径 | sample_verified |
| CP-DM-06 | ApprovalInfo(254) 数据项创建 | needs_dependency |

### relation (5)
| featureId | featureName | status |
|---|---|---|
| CP-REL-01 | 关联控件样本与属性（80/81/82/90） | sample_verified |
| CP-REL-02 | 关联查询过滤条件 conditions/mobileConditions/searchFormula | needs_dependency |
| CP-REL-03 | 关联字段映射与数据范围（mappings / mapFieldsWhenAdding） | needs_dependency |
| CP-REL-04 | 子表统计 SheetStatistic 挂载（stat-<columnKey>） | save_verified |
| CP-REL-05 | 泛微四类外部明细的云枢等价（非普通子表 201） | needs_dependency |

### workflow (15)
| featureId | featureName | status |
|---|---|---|
| CP-WF-01 | 流程创建（workflow/create） | static_verified |
| CP-WF-02 | 流程草稿保存（workflow/update） | needs_dependency |
| CP-WF-03 | 流程草稿读取（workflow/get_draft） | sample_verified |
| CP-WF-04 | 流程列表 / 头（workflow/list, get_header） | sample_verified |
| CP-WF-05 | 流程 validate / publish 端点 | static_verified |
| CP-WF-06 | 流程节点（START/PARTICIPANT/CIRCULATE/END） | sample_verified |
| CP-WF-07 | 审批节点按钮与 permittedAction | sample_verified |
| CP-WF-08 | 审批参与者配置（expression / specifiedUsers） | sample_verified |
| CP-WF-09 | 条件分支 / 流转条件 ruleConditionGroup | needs_dependency |
| CP-WF-10 | 流程通知与超时设置 | sample_verified |
| CP-WF-11 | 流程生命周期事件（beforeActivate/afterActivate bizActions） | needs_dependency |
| CP-WF-12 | 流程原生 ZIP 表示（processTemplateMetadas） | sample_verified |
| CP-WF-13 | Workflow 高级设置 / 管理员 / 运行时活动读取 | sample_verified |
| CP-WF-14 | 流程发起范围（workflow/list_permission） | sample_verified |
| CP-WF-15 | 审批动作扩展（加签/转办/撤回/驳回/并行） | needs_dependency |

### view (6)
| featureId | featureName | status |
|---|---|---|
| CP-VIEW-01 | PC 视图配置（app/query/get?clientType=PC） | sample_verified |
| CP-VIEW-02 | APP 视图配置（clientType=APP） | sample_verified |
| CP-VIEW-03 | 视图列配置（columns） | sample_verified |
| CP-VIEW-04 | 视图查询动作（11 个 action） | sample_verified |
| CP-VIEW-05 | 视图查询条件/排序/查询层/自定义按钮 | not_verified |
| CP-VIEW-06 | 列表权限（listPermissions） | not_verified |

### rule (8)
| featureId | featureName | status |
|---|---|---|
| CP-RULE-01 | 业务规则 7 条系统默认（Available/Cancel/Create/Delete/GetList/Load/Update） | sample_verified |
| CP-RULE-02 | 业务规则写 API（businessrule create/update/publish） | static_verified |
| CP-RULE-03 | 业务规则自定义动作 / 条件路由 / 字段映射 | not_verified |
| CP-RULE-04 | 数据规则 CHECK_RULE（checkType=4, maxLength=200） | sample_verified |
| CP-RULE-05 | 计算规则 CALCULATE_RULE | needs_dependency |
| CP-RULE-06 | 数据规则写 API（bizdatarule write） | needs_dependency |
| CP-RULE-07 | 业务规则调度 / 定时任务 scheduler | needs_dependency |
| CP-RULE-08 | 规则运行时执行（业务/数据规则） | not_verified |

### action (3)
| featureId | featureName | status |
|---|---|---|
| CP-ACT-01 | 独立动作流（actionflow） | not_verified |
| CP-ACT-02 | 平台 AI 编排（/api/ai/workflow/*） | static_verified |
| CP-ACT-03 | 自动化任务 / 触发器 | not_verified |

### permission (4)
| featureId | featureName | status |
|---|---|---|
| CP-PERM-01 | 流程节点字段权限（propertyPermissions） | sample_verified |
| CP-PERM-02 | 流程管理员（list_workflow_admin） | sample_verified |
| CP-PERM-03 | 应用包 manifest 权限（manifest.permissions） | not_verified |
| CP-PERM-04 | 表单/数据权限配置 | not_verified |

### zip (6)
| featureId | featureName | status |
|---|---|---|
| CP-ZIP-01 | 应用包导出（apppackage/export） | export_verified |
| CP-ZIP-02 | 原生 ZIP 结构（10 条目）与草稿表示 | export_verified |
| CP-ZIP-03 | 应用包导入（apppackage/import） | not_verified |
| CP-ZIP-04 | 应用读取（apppackage/get, trees, folders, dependencies） | sample_verified |
| CP-ZIP-05 | ZIP↔API 语义对应与表示差异 | sample_verified |
| CP-ZIP-06 | ZIP version.md 版本标记 8.6.51 | sample_verified |

## 重要未确认项
- 表单 published=false; publishedAttributesJson/publishedViewJson 为空; runtime_verified=0
- import_verified=0: apppackage/import 未调用
- ApprovalInfo(254) 创建失败 -> needs_dependency
- listPermissions 未暴露; manifest.permissions=null -> not_verified
- 动作流未发现不等于不存在 -> not_verified
- workflow/update body、frontEndEvents、计算规则 write API、scheduler 结构未确认
- 关联 conditions/mappings/searchFormula/sheetFiters 无非空样本; 四类 eteams 外部明细无云枢等价证据

## 字段约定
必需字段: featureId, featureName, category, designer, configurationEntry, relatedApis, configurationSchema, defaults, dependencies, constraints, creationMethod, updateMethod, saveValidation, publishValidation, runtimeBehavior, zipRepresentation, importBehavior, verificationStatus, evidence, correspondingTests
未知写字符串 not_confirmed；evidence 为 {path,pointer?,note?} 且 path 相对工作区根、生成时验证存在；correspondingTests 可为数组或 not_confirmed。
