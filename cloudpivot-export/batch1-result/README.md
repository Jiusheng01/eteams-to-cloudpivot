# batch1-result 交付包说明（Batch 1 · 云枢 8.6.51）

- 打包时间：2026-12-18 15:28 +08:00
- 实验应用：`cplab_exp_01`（云枢全功能实验室）
- 模型/表单：`lab_b1_missing`（表单 `published=false`，草稿态）
- 本轮仅 2 次配置写入：`POST /api/api/app/bizproperty/create`（`lab_f_sheet`）、`POST /api/api/app/bizsheet/update`（草稿保存）；1 次 ZIP 导出；未发布、未删除、未操作数据库

## 目录

| 路径 | 内容 |
|---|---|
| `tools/analyze_control_registry.py` | 可复用前端控件注册表静态分析脚本（50 控件/1163 属性/校验/依赖/回读复核） |
| `frontend-source/` | 分析所用 8.6.51 管理端 JS 源码：`main.af392519.js`、`hits/26569.226b218c.js`（表单设计器/校验）、`hits/20156.091644cf.js`（SheetStatistic/新增控件分派）、`hits/32614.97ffc999.js`（数据模型设计器） |
| `inputs/` | 原始 `control_catalog.json`、`control_schemas.json`、`control_defaults.json` |
| `analysis/` | 50 控件创建方式矩阵 JSON/MD、非数据控件/插件控件/校验规则/依赖关系、既有字段复核、SheetStatistic 分析、ApprovalInfo 分析、修正 Batch1 计划、覆盖矩阵、1163 属性分类、`evidence/key-snippets.md/.json` 源码片段 |
| `batch1/round1-responses/` | 第一轮模型/字段创建原始请求响应（含 `07-prop-create-lab_f_appinfo` 失败响应 `未知类型:APPROVAL_INFO`）与中止现场回读 |
| `batch1/round2/` 与 `round2-responses/` | 本轮 2 次写入的请求体/响应、只读回读、`after-batch1.zip`、`verification.json`、`verification-report.md` |
| `after-batch1.zip`、`verification-report.md`、`batch2-plan.md` | 顶层副本（原生应用 ZIP / 验证报告 / Batch 2 批量实验计划） |

## 复现分析脚本

```bash
cd cloudpivot-export
python tools/analyze_control_registry.py --out batch1/batch1/diagnosis
```

> 脚本默认读取 `tools/probe/main.af392519.js`、`tools/probe/hits/26569.226b218c.js`、`tools/probe/hits/20156.091644cf.js`、`batch1/inputs/*`、`batch1/existing-samples-inventory.json`、`batch1/control-schema-audit.json`。在本交付包内复现需将 `frontend-source/` 对应文件放回上述路径。

## 关键文件 SHA-256

| 文件 | SHA-256 |
|---|---|
| `after-batch1.zip` | `7eb1cf0a1413967dc0b8addd80f43d77a6c7390174db8cbef1801da8b86fbdbe` |
| `tools/analyze_control_registry.py` | `a1109000c01fe1e237009ab6f4729583d382ae90ae3a6c7a74e8aafcf2580dde` |
| `frontend-source/main.af392519.js` | `39de94f139c3d9ee6863b72ae5fd75a8001dfe308e59854389e792ccb329afbb` |
| `frontend-source/hits/26569.226b218c.js` | `102410e79456c94fa6f3a35ae6041aa857a99aa048f223b0ea3c97a31d91593c` |
| `frontend-source/hits/20156.091644cf.js` | `78dd121cd4f9acb013a69eeb2077d9002be252c42fed7e8d90ab08a2beeae6b3` |
| `frontend-source/hits/32614.97ffc999.js` | `d8f4d2661d1e71859105e3089c6998b7178e15219fe0bd422ccd1a7d248258f1` |
| `inputs/control_catalog.json` | `d77ae948ca4c63213b43f0f8700925e3c5f256ce0e28057a457fe5655a719da3` |
| `inputs/control_schemas.json` | `4bebe75bc6e10e45e310947bda47d9124188a9240c645b59567c8ee9e2360c1a` |
| `inputs/control_defaults.json` | `fc6f20fe0bb96064cce44786edd4b26e8b4664c522717418961f2a8446d77f09` |

## 验证结论摘要

- 自动检查 39/39 通过（`verification.json`）：5 个顶层控件、2 个子表列、1 个 SheetStatistic 统计项、引用完整性、API 与 ZIP 草稿一致性、16 既有应用基线零差异。
- 表单未发布：ZIP 的 `draftAttributesJson` 完整包含草稿配置，但 `publishedAttributesJson`/`publishedViewJson` 为空；按门禁未自行发布，运行时效果标 `not_verified`。
- `lab_f_ocr` / `lab_f_esign` 为冗余数据项，保留未删除；表单使用不绑定数据项的 `lab_ctl_ocr` / `lab_ctl_esign`。
- ApprovalInfo(254) 标记 `needs_workflow_context`，延后 Workflow 批次。
