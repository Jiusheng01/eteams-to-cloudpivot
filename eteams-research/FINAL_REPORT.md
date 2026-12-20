# 泛微 e-teams 源端配置研究与知识库建设 — 最终验收报告

生成时间：2026-12-18T21:58:09（Asia/Shanghai）  
工作区：`D:/奥哲迁移/自动化/eteams-research/`  
研究边界：**只读**泛微源端；不涉及奥哲云枢配置修改、实验室建设或迁移包生成。

## 1. 执行摘要

- 已恢复并独立复核既有成果：**157 启用表单（workflow 64 + biaoge 93）/ 23 已删除表单 / 新版 115 老版 42 / 2655 字段 / 1215 原始响应 / 66 流程（339 节点 / 301 连线 / 34 条件连线）**。
- 六项并行研究任务全部形成可复算产物（6 个 `agents/` 目录，共 54+ 个 JSON/脚本/报告）；因平台子智能体 429 频率限制，六个后台子智能体运行约 19 分钟后失败，主智能体完整接管并沿用其探测成果（公式接口、未解决目标核查、前端 chunk、collector 基础代码）完成全部交付。
- **关键突破**：① 通过只读接口 `POST /api/excel/formula/detail` 获取 **50/50** 个公式正文（新版 ffExpress 引用正文缺失问题解决），`POST /api/excel/formula/funcList` 获取 **200 个函数 / 11 组**注册表；② 19 条未解决依赖全部只读核查定性（真实缺失 0：3 个停用表单 + 2 个目录外存在 + 14 个空配置占位）；③ 发现并修订既有口径：启用控件 43 类 vs 旧 46 类（AUD-01）、老版 7 个 SubTableControl 漏收（AUD-02）、条件连线 34 vs 35（AUD-03）。
- 建立 17 篇知识库规范文档、37 个机器可读注册表/Schema/验收 JSON 副本、10 个真实配置样本、Source IR（4 个示例，含新版/老版表单、关联子表展示、含条件流程）与离线采集工具链（12/12 测试通过）。

## 2. 最终验收分类

### 2.1 已发现的功能（平台功能目录，20 项评估）

| 结论 | 数量 | 模块 |
| --- | ---: | --- |
| api_verified（真实接口/响应验证） | 6 | 表单目录/分组、新旧设计器、组件字典、数据源模板、审批流程、组件级展示配置 |
| static_verified（仅前端 JS 路径发现） | 8 | cusapp、eBuilder 页面、字段模板库、子表卡片模板、报表统计接口、权限/范围线索、短信签名 |
| sample_verified（仅组件级/字段级样本） | 2 | 自定义按钮（无真实样本）、字段级校验、老版字段条件规则 |
| not_verified（未发现证据，不推断不存在） | 4 | 打印模板、全局视图/列表、自动化规则/定时任务、通知模板、外部接口、流程事件 |

### 2.2 已采集的配置

- 表单：180 个（启用 157 + 删除 23）全量原始响应与标准化；字段 2655；控件类型 46（启用 43）；新版 55 种组件 / 老版 41 种组件；属性名去重 281。
- 公式：50 个公式字段及正文（新 44 / 老 6）；200 个函数；116 条参数引用。
- 关联/子表：外部关联明细 235 字段；内嵌存储子表 30；关联子表展示 19（新 12 / 老 7）；CRM 等 other_relation 174；关联流程 14；数据源模板 8/72 选项；统一依赖图 795 边。
- 流程：66 个（complete 66）；节点 339；连线 301；条件明细 34；操作组 347 / 规则 507；字段权限节点 241；节点菜单 25 类固定项；流程↔表单映射 66 条。
- 网关真实只读响应：95 次 API 调用 + 3 次只读页面 JS 探测，全部落盘 `evidence/api-calls/` 与 `logs/api-calls.jsonl`。
- 工具与 IR：`agents/06-automation/`（collector 8 模块 / validators / tests 12 项 / API 注册表 52 端点）；`source-ir/`（Schema + 4 示例）。

### 2.3 已验证的配置（api_verified / sample_verified / cross_sample_verified）

| 能力 | 覆盖 | 验证等级 |
| --- | --- | --- |
| 表单目录（启用/已删除、分页、分组） | 180/180 | api_verified |
| 新版设计器表单配置（完整字段/布局/属性/选项/关联） | 115/115 | api_verified |
| 老版设计器表单配置 | 42/42 | api_verified |
| 启用表单字段 | 2655/2655 | sample_verified |
| 启用表单控件类型（含已删除共 46 类；平台注册 414 组件） | 43/43 | cross_sample_verified |
| 控件属性定义（rawConfig 属性名统计 + 新版55/老版41组件属性） | 281/281 | cross_sample_verified |
| 公式字段正文（/api/excel/formula/detail） | 50/50 | api_verified |
| 公式函数注册表（/api/excel/formula/funcList） | 200/200 | api_verified |
| 字段条件规则与关联筛选条件 | 268 | sample_verified |
| 字段校验规则（required/typeLen/regular/unique/maxNum/minNum/customcheck） | 11 | sample_verified |
| 组件级事件 eventGroup / comButton / 表单级事件 | 11 | sample_verified |
| 外部关联明细 FormComponent 字段（引用+过滤+映射） | 235/235 | cross_sample_verified |
| 内嵌存储子表 DataTable/DetailTable | 30/30 | cross_sample_verified |
| 关联子表展示 SubTableControl（新12/老7） | 19/19 | api_verified |
| 数据源模板（8 模板/72 选项/72 引用） | 8/8 | api_verified |
| 统一依赖图（含 SubTableControl 展示边与环检测） | 795 | sample_verified |
| 19 条未解决依赖逐条核查 | 19/19 | api_verified |
| 流程基础配置/版本/绑定 | 66/66 | api_verified |
| 流程节点（4 类节点） | 339/339 | api_verified |
| 流程连线与条件明细（34 条件连线/34 条件明细） | 301/301 | api_verified |
| 操作组/操作者规则（11 类 groupType，已脱敏） | 507/507 | api_verified |
| 节点字段权限 | 241/339 | api_verified |
| 节点操作菜单（25 项固定菜单/56 menutype，含 hidden） | 16247 | api_verified |
| 流程↔表单主绑定解析 | 63/66 | api_verified |
| 功能目录评估（20 项功能点） | 20/20 | static_verified |
| Source IR 模型 + 示例 + 工具链 + 离线测试 | 4/4 | sample_verified |

### 2.4 尚未验证的配置（not_verified）

- 新版设计器字段级显隐/动态必填/动态只读条件（布局响应无该对象，独立接口未验证）。
- 表单级事件/业务规则/真实自定义按钮配置（仅组件级 eventGroup 11 处；comButton 全空；buttons 全 0；jsCode 全空）。
- 打印模板、全局表单视图/业务列表字段配置、自动化规则/定时任务、通知模板/规则、外部接口配置、流程触发条件/流程事件/历史版本（未发现证据）。
- 平台应用包/菜单/使用范围/权限表单（cusapp）配置结构（仅前端静态路径 static_verified）。
- allFields 414 注册组件与设计器组件类型语义映射（仅 type 精确匹配）；属性枚举与出厂默认值。

### 2.5 无法读取的配置

- 流程 4742760985896824065（日营业报告）：`getXml` 无 xml（停用+自由流程），0 节点 0 连线，流程图不可解析。
- 5 个已删除表单的部分配置：退款申请、地址逾期通知、税务关网报解异常（layoutDetail 空）；员工健康日报、还款（getForm form=null）——均非启用表单。

### 2.6 需要平台实验的配置（needs_platform_experiment，未自行写入）

- 控件出厂默认属性/枚举；新版字段条件联动保存结构与运行时；200 个公式函数运行时计算；关联字段映射/带回与 SubTableControl 动态查询/统计运行时；条件表达式求值。
- 打印模板/视图/自动化/通知模板是否存在及保存结构；流程事件自动化；自定义按钮；应用使用范围/数据权限规则。

## 3. 审计修订（独立复核发现）

- **AUD-01 控件计数**：启用字段 `controlType` 去重 43 类；旧登记表 46 类多出的 `Switch`/`EinvoiceComponent`/`PositionComponent` 各只在 1 个已删除表单出现 1 个字段。知识库已按“启用/含已删除/平台注册 414”三分口径重写。
- **AUD-02 子表口径**：旧 normalized 的 42 个子表条目 = `DataTable` 30（新17/老13）+ 新版 `SubTableControl` 12；**老版 7 个 SubTableControl（合同台账 4：收款记录/批量收款记录/开票记录/退款记录；收款登记单 2；退款与业务支出申请表 1）未收录**，既有依赖图亦无 SubTableControl 边。Agent 03 已补齐结构 schema 与 19 条展示依赖边，Agent 06 的 collector 已用 `relatedPanels` 正确还原。
- **AUD-03 条件连线**：旧完整性报告“含条件连线 35 / 出口条件明细 34”；按 66 个 workflow JSON `links[].hasCondition` 与 `links[].conditions` 复算均为 **34**，以 34 为准。

## 4. 未解决依赖核查结论（19 条）

- 分类：empty_config_placeholder=14、exists_outside_manage_catalog=2、exists_disabled_form_outside_manage_catalog=3。
- 3 个流程引用表单（日营业报告 4742760985896824065、周营收报表 4742762768484394776、外勤协助申请表 4745114955914066589）经 `getForm(biaoge)` 核实均存在且停用（上报卡片形态）。
- 【华】差旅制度 1262952712939282433 存在且启用但不在表单管理目录（出差审批单/出差报销单 2 条引用）。
- 其余 14 条为控件已放置但未选择目标的空配置占位（非数据依赖缺失）。逐条见根目录 `UNRESOLVED_ITEMS.json` 与 `agents/03-relations/unresolved-dependencies.json`。

## 5. 交付物清单

### 根目录验收文件
- `FINAL_REPORT.md`（本文件）、`SOURCE_CAPABILITY_MATRIX.json`、`SOURCE_IR_SCHEMA.json`、`API_REGISTRY.json`、`EVIDENCE_INDEX.json`、`VALIDATION_MATRIX.json`、`UNRESOLVED_ITEMS.json`、`eteams-source-knowledge-base.zip`

### 知识库与源端模型
- `knowledge-base/`：README + 00~15 共 17 篇规范文档 + `registries/`（37 个机器可读 JSON 副本）+ `samples/`（10 个真实样本）。
- `source-ir/`：`source-ir-schema.json` + `examples/`（新版表单 1343495096316158014、老版合同台账 7962678682880711187、老版收款登记单 1622678715168511432、含条件流程 1257493985564024841）。

### 六路子智能体交付（均已完成并通过审计）

- `agents/01-controls/`：control-registry.json、control-property-registry.json、control-defaults.json、designer-version-diff.json、control-evidence-index.json、report.md
- `agents/02-form-logic/`：formula-registry.json、formula-function-registry.json、formula-field-mapping.json、form-event-registry.json、field-linkage-registry.json、validation-rule-registry.json、report.md
- `agents/03-relations/`：relation-type-registry.json、relation-property-registry.json、subtable-schema.json、external-detail-schema.json、datasource-template-registry.json、dependency-graph.json、unresolved-dependencies.json、report.md
- `agents/04-workflows/`：workflow-schema.json、workflow-node-registry.json、workflow-edge-schema.json、workflow-condition-schema.json、workflow-participant-registry.json、workflow-permission-schema.json、workflow-action-registry.json、workflow-form-mapping.json、report.md
- `agents/05-platform/`：platform-feature-catalog.json、application-schema.json、view-schema.json、automation-schema.json、print-template-schema.json、permission-reference-schema.json、report.md
- `agents/06-automation/`：api-registry.json、source-ir-schema.json、source-ir-examples/、collector/、validators/、tests/、usage.md、report.md

### 工具与测试
- `tools/eteams_api.mjs`（只读网关）、`tools/verify_baseline.py`、`tools/build_agent0*.py`、`tools/build_kb.py`、`tools/build_final.py`、`tools/audit_deliverables.py`。
- `agents/06-automation/tests/`：12/12 离线测试通过；`reports/deliverable-audit.json`（存在性/JSON/验证等级/敏感信息扫描）。

## 6. 已知限制

- 六个后台子智能体因平台 429 频率限制失败后由主智能体接管完成；因此部分模块（尤其 01/02/03 的深层前端 JS 静态分析、05 的全站模块枚举）深度有限，已在各报告“已知限制/未验证”中逐项列明。
- 在线采集函数未在本轮对平台执行（只读边界 + 频率限制），仅完成离线测试与既有证据重放；真实 API 调用均为经网关的只读探测（已全部记录）。
- 未发现证据的模块（打印/视图/自动化/通知模板等）不等于平台不存在，需在测试租户更全面抓包或平台实验确认。
- 原始证据 root 的 `eteams-form-export/raw` 曾在 17:35 左右被外部采集进程写入（已结束），本知识库基于 18:21 独立复核的快照数字与哈希。

## 7. 复现与安全声明

- 复算：`python tools/verify_baseline.py`、`python agents/06-automation/tests/run_tests.py`、`python tools/audit_deliverables.py`。
- 安全：全程未调用任何写接口、未发布/删除/修改表单与流程、未触发审批或通知、未导出 Cookie/Token/密码/登录凭据、未采集历史业务数据；组织/人员信息在交付物中脱敏为类型与计数；未操作奥哲云枢。
