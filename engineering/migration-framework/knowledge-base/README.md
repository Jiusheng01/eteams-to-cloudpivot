# 迁移知识库 — 索引

> 奥哲云枢 8.6.51 · 生成 2026-12-19T00:02:33+08:00

## 快速入口

- [INDEX.json](INDEX.json) — 机器可读总索引
- [platforms/cloudpivot/FEATURE_INVENTORY.json](platforms/cloudpivot/FEATURE_INVENTORY.json) — 云枢功能清单 (115 features)
- [platforms/cloudpivot/FEATURE_INVENTORY.md](platforms/cloudpivot/FEATURE_INVENTORY.md) — 可读版
- [platforms/eteams/FEATURE_INVENTORY.json](platforms/eteams/FEATURE_INVENTORY.json) — 泛微源端清单

## 知识域
| 目录 | 机器可读 | 内容 |
|---|---|---|
| api | [API_INDEX.json](api/API_INDEX.json) | API 只读注册表（73）与 18 个 discovery operation；含 16 个 writeEndpointsExcluded、10 failedProbes。 |
| controls | [CONTROLS_INDEX.json](controls/CONTROLS_INDEX.json) | 50 注册控件，含 51 schema / 1163 实例 / 188 属性名独立复算；目录 47，registry 补 3 (14,203,300)。 |
| properties | [PROPERTIES_INDEX.json](properties/PROPERTIES_INDEX.json) | 188 个属性名的出现次数、controlTypes、dataTypes、categories；按 controlType 汇总。 |
| layouts | [LAYOUTS_INDEX.json](layouts/LAYOUTS_INDEX.json) | 表单布局 draftViewJson、24 栅格、地址池 7 行、Batch1 draftViewJson 样例。 |
| relations | [RELATIONS_INDEX.json](relations/RELATIONS_INDEX.json) | 关联控件 80/81/82/90 (125 属性)、子表 201 / 统计 300、泛微四类外部明细缺口。 |
| formulas | [FORMULAS_INDEX.json](formulas/FORMULAS_INDEX.json) | 公式控件 89 的 formulaConfig 样本 ABS(8)、公式/校验/联动字段摘要。 |
| workflows | [WORKFLOWS_INDEX.json](workflows/WORKFLOWS_INDEX.json) | 地址池 5 节点/4 连线/0 条件分支；泛微 66 流程统计；workflow API 清单。 |
| permissions | [PERMISSIONS_INDEX.json](permissions/PERMISSIONS_INDEX.json) | 流程节点字段权限、发起范围、管理员、listPermissions (not_exposed)。 |
| views | [VIEWS_INDEX.json](views/VIEWS_INDEX.json) | PC/APP 视图列数、11 查询动作、条件/排序/自定义按钮、listPermissions。 |
| rules | [RULES_INDEX.json](rules/RULES_INDEX.json) | 业务规则 7 条系统默认、数据规则 8 条 CHECK_RULE、计算规则 needs_dependency。 |
| actions | [ACTIONS_INDEX.json](actions/ACTIONS_INDEX.json) | 动作流 not_verified (未发现不等于不存在)、平台 AI 编排 static_verified、定时任务 not_verified。 |
| zip-format | [ZIP_FORMAT.json](zip-format/ZIP_FORMAT.json) | Batch1 after-batch1.zip 10 条目/SHA-256；ZIP vs API 表示差异；draft vs published。 |
| experiments | [EXPERIMENTS_INDEX.json](experiments/EXPERIMENTS_INDEX.json) | 27 个实验批次全部 designed_not_authorized/executed=false；NEXT_EXECUTION_PLAN 52 操作/planSha256。 |
| compatibility | [COMPATIBILITY_INDEX.json](compatibility/COMPATIBILITY_INDEX.json) | 泛微到云枢 workflow 映射表、四类外部明细、wfSymbol 全空等兼容性边界。 |
| known-issues | [KNOWN_ISSUES.json](known-issues/KNOWN_ISSUES.json) | 19 条已知问题与证据缺口 (severity + evidence + relatedFeatures)。 |

## 计数口径
- 云枢 features: 115 = 50 控件 + 65 能力
- 验证分布: {"static_verified": 8, "sample_verified": 71, "save_verified": 12, "export_verified": 2, "import_verified": 0, "runtime_verified": 0, "needs_dependency": 13, "not_verified": 9}
- 独立复算: 50 注册控件 / 51 schema / 1163 属性实例 / 188 不同属性名（control_schemas.json 直接复算，含未注册 Label(0) 9 属性）
- import_verified=0, runtime_verified=0
- 27 个源实验批次全部 designed_not_authorized, executed=false

## 边界
- 仅本地只读证据；未调用平台写接口、未联网、未发布。
- not_confirmed 表示证据缺失，不表示平台不存在。
