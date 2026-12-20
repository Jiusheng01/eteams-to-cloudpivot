# 15 — 未解决项、已知限制与待平台实验清单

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
