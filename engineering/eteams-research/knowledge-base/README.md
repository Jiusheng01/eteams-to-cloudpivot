# 泛微 e-teams 源端配置知识库

本知识库由主智能体基于六个子智能体研究成果、既有采集证据与独立复核汇总生成，面向后续 `eteams-to-cloudpivot` 迁移 Skill 升级提供**有真实配置证据**的源端依据。

## 阅读顺序

| 序号 | 文档 | 内容 |
| --- | --- | --- |
| 00 | `00-OVERVIEW.md` | 研究对象、方法、基线数字、验证等级、证据链 |
| 01 | `01-PLATFORM-CATALOG.md` | 泛微功能目录与模块结论（存在/可验证性） |
| 02 | `02-API-REGISTRY.md` | 只读 API 注册表与写接口黑名单 |
| 03 | `03-DESIGNER-SPEC.md` | 新旧版设计器配置规范与结构差异 |
| 04 | `04-CONTROL-SPEC.md` | 控件与属性注册表、默认值、未使用控件 |
| 05 | `05-FORM-CONFIG-SPEC.md` | 表单基础配置、字段、布局、系统字段 |
| 06 | `06-FORMULA-LOGIC-SPEC.md` | 公式、函数、字段引用、联动、校验、按钮、事件 |
| 07 | `07-RELATION-SPEC.md` | 关联字段、外部关联明细、跨表依赖 |
| 08 | `08-SUBTABLE-SPEC.md` | 子表与关联子表展示（SubTableControl） |
| 09 | `09-WORKFLOW-SPEC.md` | 审批流程配置结构、节点、连线、条件、参与者、权限、动作 |
| 10 | `10-VIEW-LIST-SPEC.md` | 视图、列表字段、筛选、排序、统计 |
| 11 | `11-AUTOMATION-SPEC.md` | 自动化、定时任务、通知、打印模板 |
| 12 | `12-PERMISSION-REF-SPEC.md` | 权限引用结构与使用范围 |
| 13 | `13-SOURCE-IR-SPEC.md` | 源端标准化中间模型（Source IR） |
| 14 | `14-EVIDENCE-INDEX.md` | 证据索引与原始响应定位 |
| 15 | `15-UNRESOLVED-AND-LIMITS.md` | 未解决项、已知限制、待平台实验清单 |
| 16 | `samples/` | 真实配置样本（脱敏） |
| 17 | `registries/` | 机器可读注册表/ Schema JSON 汇总 |

> 根目录同时提供最终验收文件：`FINAL_REPORT.md`、`SOURCE_CAPABILITY_MATRIX.json`、`SOURCE_IR_SCHEMA.json`、`API_REGISTRY.json`、`EVIDENCE_INDEX.json`、`VALIDATION_MATRIX.json`、`UNRESOLVED_ITEMS.json` 与 `eteams-source-knowledge-base.zip`。
