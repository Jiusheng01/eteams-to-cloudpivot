# 00 — 研究总览（Native e-teams Source Baseline）

生成时间：2026-12-18（Asia/Shanghai）
维护：主智能体（Lead）；证据复核见 `../reports/baseline-verification.json`、`../reports/lead-audit-notes.md`。

## 1. 研究对象与边界

- 对象：泛微 e-teams `weapp.eteams.cn` 租户 `tuo9wo06tr`（陕西众创空间商业运营有限公司）的**源端配置**：表单（新版/老版设计器）、控件、字段、子表、关联、公式与业务逻辑、审批流程，以及其他平台配置模块。
- 边界：全程只读。所有真实接口调用经 `../tools/eteams_api.mjs` 只读网关（文件锁、串行、限速、写接口拦截、原始响应落盘、调用日志）。未修改任何平台配置，未导出 Cookie/Token/密码，未采集历史业务数据与人员明细。
- 不涉及：奥哲云枢 8.6.51 平台配置修改、实验室建设、迁移包生成（由 DeepSeek Harness 负责）。

## 2. 基线数字（独立复核，2026-12-18T18:21）

| 维度 | 数值 | 验证等级 | 证据 |
| --- | --- | --- | --- |
| 表单管理目录总条目 | 180（启用 157 + 已删除 23） | sample_verified | `../reports/baseline-verification.json` |
| 启用表单按模块 | workflow 64 / biaoge 93 | sample_verified | 同上 |
| 启用表单按设计器 | 新版 115 / 老版 42；已删除新版 2 / 老版 21 | api_verified | `checkNewForm` 响应 + 复算 |
| 启用表单字段 | 2655（workflow 1211 / biaoge 1444） | sample_verified | `normalized/forms/*` 复算 |
| 启用表单控件类型（去重） | 43 类（旧注册表 46 类，多 3 类仅见于已删除表单） | sample_verified | 复算差异 AUD-01 |
| 子表条目 | 42 = DataTable 30（新 17/老 13）+ SubTableControl 12（新，5 表单）；老版另 7 个 SubTableControl 未入标准化（AUD-02） | sample_verified | 原始 `preview.json` / `layout.json` 复核 |
| 原始表单响应 | 1215 文件 / 11.64 MB | api_verified | `raw/forms/**`、`raw/dictionaries/**` |
| 依赖图（表单） | 272 节点 / 776 边；外部关联明细 235 边（去重 211 对、跨应用 76）；字段级依赖 386；未解决 19 | sample_verified | `dependencies/form-dependency-graph.json` |
| 数据源模板 | 8 模板 / 72 引用边 | sample_verified | `normalized/data-source-templates.json` |
| 审批流程 | 66（启用 60 / 停用 6），采集 complete 66 | api_verified | 桌面 `eteams-workflow-export/` |
| 流程结构 | 节点 339（发起 65/审批 183/确认 25/结束 66）；连线 301；条件连线 34（报告写 35，见 AUD-03） | api_verified | `workflows/*.json` |
| 流程↔表单 | 主表单解析 63/66（95.45%）；表单被流程绑定 63；独立 94；一表多流程 0；7 流程绑 biaoge；3 个上报卡片缺失 | sample_verified | `workflow-mapping/form-workflow-mapping.json` |

## 3. 设计器与数据获取路径

- **新版设计器**（115 启用）：`getBaseInfoForFormDesigner` + `getFormLayout`（`pageLayouts[].comps[]` 扁平组件树，含 `flow` 关系、字段属性、子表、选项、模板引用、关联字段、校验）。公式字段以 `ffExpress={name,id}` 引用出现，正文未随布局返回。
- **老版设计器**（42 启用）：`findPreviewFrom`（`formLayout.layoutDetail` 为 JSON 字符串嵌套树）+ `findFieldLayoutList`（`fieldLayoutList[].layoutDetail`，含 `express` 公式正文、`options`、`condition`、`relateField`、`jsCode`）。
- **模板/字典**：`queryDataSourcesByTemplateId/{id}`、`queryDataTemplateById`、`queryDateDetailsByDetails`、`/api/form/local/formComponent`、`/{module}/form/field/manage/list/all/fields`、`/{module}/business/listBusinessField`、`/api/ebuilder/coms/component/list`。
- **流程**：列表 `getBaseInfoListTree`、基础 `getEditForm`/`getAllVersionInfo`、`getXml`、节点 `getNodeSetForm`/`getWfpNodeMenuInfo`/`getDisplayLayoutForm`/`getNodeItems`/`getWfpNodeLinkTable`/`getFlowFields`、审批人 `getGroupList`/`getOperatorGroupList`、连线/条件 `getLinkSetForm`/`getLinkMoreSetForm`/`getConditionSet`/`getConditionList`（27 个只读接口已验证）。

## 4. 验证等级定义

`static_verified`（前端代码/静态配置）→ `api_verified`（真实 API 响应）→ `sample_verified`（真实业务配置样本）→ `cross_sample_verified`（多独立样本交叉）。未达以上证据的仅可标 `inferred` / `needs_dependency` / `not_verified`。禁止将推测标为已验证。

## 5. 知识库导航

见 `README.md`。机器可读注册表位于 `registries/`，样本位于 `samples/`，最终验收文件位于 `../`（根目录）。
