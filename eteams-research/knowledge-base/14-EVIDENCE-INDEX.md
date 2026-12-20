# 14 — 证据索引与原始响应定位

权威机器可读索引：根目录 `EVIDENCE_INDEX.json`（含 sources / items / gatewayCalls / perModuleEvidence）。

## 原始证据根（只读保留，不改动）

| 证据 | 路径 | 规模 |
| --- | --- | --- |
| 表单目录/分组/依赖/模板/标准化 | `eteams-form-export/{catalog,normalized,dependencies,workflow-mapping,reports}` | 180 表单 / 2655 字段 |
| 表单原始响应 | `eteams-form-export/raw/forms/<module>/<formId>/` 与 `raw/catalog`、`raw/dictionaries` | 1215 文件 / 11.64MB |
| 前端与抓包 | `eteams-form-export/evidence/{frontend,*.json,api-catalog.json}` | 14 个 JS + 3 个抓包 |
| 66 流程导出 | `C:/Users/imac/Desktop/泛微/eteams-workflow-export/` | 66 workflow JSON（53MB）+ api-catalog + dependency-map |
| 合同台账专项 | `C:/Users/imac/Desktop/泛微/eteams-7962678682880711187/` 与 `eteams-dependency-.../` | 原始配置/字段/子表/13 表单依赖/3 模板 |
| 本轮网关真实只读响应 | `evidence/api-calls/`（a02-formula / a03-unresolved / a05-eval / probe） | 见 `logs/api-calls.jsonl` |
| 基线复核与哈希 | `reports/baseline-verification.json`、`evidence/hashes/baseline-sha256.json` | 8 个基线文件 SHA-256 |

## 各模块证据定位

- 控件：`agents/01-controls/control-evidence-index.json`（每控件 → 字典 raw / 样本 normalized / 原始 layout|preview 路径）。
- 公式：`agents/02-form-logic/formula-registry.json`（rawFile 指向 `evidence/api-calls/a02-formula/details/fd-*.json`，evidenceFile 指向 normalized 样本）；函数证据 `evidence/api-calls/a02-formula/probe1/formula-funclist-empty.json`。
- 关联/未解决：`agents/03-relations/unresolved-dependencies.json`（含 apiEvidence 指向 `evidence/api-calls/a03-unresolved/getForm-*.json`）；`external-detail-schema.json`（每条引用 evidenceFile 指向 raw layout/preview）。
- 流程：`workflow ID` → `C:/Users/imac/Desktop/泛微/eteams-workflow-export/workflows/<id>.json`（内嵌 rawFiles 原始响应）。
- 平台模块：`agents/05-platform/platform-feature-catalog.json`（每功能 evidence/staticApis）。

## 脱敏与安全

- 所有交付物与索引不含 Cookie/Token/密码/认证头；人员姓名/ID 在流程参与者等交付物中已脱敏（原始证据文件除外，仅本地只读保留）。
- 审计：`reports/deliverable-audit.json`（敏感模式扫描 + 交付物存在性/JSON 合法性/验证等级枚举）。
