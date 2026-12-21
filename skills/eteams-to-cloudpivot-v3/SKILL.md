---
name: eteams-to-cloudpivot-v3
description: 只读导出泛微 e-teams 应用完整配置，包括表单、审批流程、节点和条件。可直接解析统一采集 JSON 或 applications.json，也支持单表 API JSON、旧版目录和历史 WEF。将表单配置离线检查或转换为云枢 8.6.51 候选应用包。
---

# 泛微到云枢 · 3.0.0-alpha.5

使用 Python 3.11+ 标准库。命令以技能目录为起点，使用实际输入绝对路径和工作区内尚不存在的输出目录。若 python 指向 Windows 占位程序，选可用的 Python 解释器。只读取指定配置，输出包含源配置、路径和业务元数据，留在受控目录。

## 执行流程

用户说「导出应用完整配置」「导出表单和审批流程」或明确要求节点、审批人、出口条件时，走 [统一应用导出](references/application-export.md)，从目标应用的已登录设计页采集，再组装配置包。用户提供采集 JSON 或应用导出目录并要求检查或转换时，直接把该文件或目录传给 `scripts/run.py`，由它解析并选出表单。

1. 按内容识别输入。优先完整 API JSON，同表已有 JSON 就不重复用 WEF。老版目录须含 preview.json 和 fields.json，可选 templates.json（键为模板 ID）。多表一次传入，按引用排序。云枢配置仅用于对照。需要导出时按下方对应参考操作，仅在已授权的已登录设计页面执行只读导出。
2. 默认检查，指定只要清单时用 plan。对照 inventory.json、plan.json、老版 layout-N.json 和 summary.json。若有 selection-review.json，逐项从可靠配置或用户确认取得客户字段模式，在副本中仅将 mode 改为 single 或 multi，再加 --decisions 已核对.json 重跑。不可猜测、擅自绑定样本客户或把关联改为文本。
3. 要求出包时使用 strict；有待处理项会阻断。用户明确要求测试草稿时可用 draft，逐项披露差异。缺控件时用 --native 补充真实同版本样本；--base 可覆盖内置测试基包。视分配范围、审批或模型编码为未验证，除非有独立依据。核对可见范围后若需自定义编码、公式、选项或列表，使用兼容入口及审定计划。
4. 读 result/audit/migration-report.json。老版按字段 ID 绑定子表和控件，布局引擎按 24 栅格编译。layoutAudit.engine 为 legacy 时，新版 API 和 WEF 使用兼容转换，老版则核对回退原因，不得声称 v3 还原成功。Money、规则、权限和业务语义须独立验证。失败时先看 summary.json 和 result 下日志，绝不交付失败运行残留的包。
5. 交付时区分已规划、已审计、候选包读回、平台导入与业务运行。检查 result/packages/migration-report.json 中每个 outputs 的 readback 和 pending，说明未解决的差异。ZIP 本地读回不能证明云枢导入、审批、规则、权限或运行通过。未经授权不操作远端。

## 原生控件复核

老版 SignatureComponent、Mobile 使用手写签名和电话。旧版 Employee 和 Department 的 isUnique 表示是否单选，其他类型保留原语义。Department 未指定单多选时仅以部门单选作草稿，核实后在计划 selectionModes 中指定 single 或 multi。金额将源币种写入主表和子表字段标题，保留数值控件；精度、舍入、上下限和大写金额仍需验证。说明文字以安全纯文本跨端呈现，复核原有富文本样式差异。原生包未携带的审批、权限及规则须独立验收。

老版明细表编码按目标应用和源子表 ID 共同生成。同一源表并列导入时须指定不同目标应用编码。已有应用升级前核对新旧子表映射，避免在生产中直接替换。

## 常用命令

~~~bash
python -X utf8 scripts/run.py examples/old.json examples/new.json --out audit
python -X utf8 scripts/run.py source-directory --mode plan --out planning
python -X utf8 scripts/run.py source.json --mode strict --out release
python -X utf8 scripts/run.py examples/old.json --mode draft --out trial
python -X utf8 scripts/migrate.py --plan reviewed-plan.json --mode strict --out checked
python -X utf8 scripts/permission_audit.py snapshot.json --out permissions.json
~~~

兼容入口 scripts/migrate.py 的 convert 默认行为仅供旧调用方；本技能明确传模式。审批快照筛查递归检查 PARTICIPANT 节点和子字段，按出现次数计数，可能含发起人和重复记录。退出码 2 表示缺少可核对节点或存在需复核风险。即使筛查通过，也需对照源审批人、字段权限、条件、退回与实际运行。

## References

按任务选择引用文件，不必一次读取全部：

| Task | Reference |
| --- | --- |
| 统一 CLI、参数、跨平台用法 | [cli.md](references/cli.md) |
| 统一应用导出、采集 JSON 和整包转换 | [application-export.md](references/application-export.md) |
| 原生基包及控件样本准备 | [native-templates.md](references/native-templates.md) |
| 泛微新旧版 API JSON 导出与解析 | [old-form.md](references/old-form.md)、[new-form.md](references/new-form.md) |
| 云枢配置导出、默认选项与注册库 | [cloudpivot-form.md](references/cloudpivot-form.md) |
| 控件类型及属性 | [control-mapping.md](references/control-mapping.md)、[control-mapping.json](schemas/control-mapping.json) |
| 多列、分组和嵌套布局 | [layout-mapping.md](references/layout-mapping.md) |
| 转换计划、关联及子表 | [chain-packaging.md](references/chain-packaging.md) |
| 验收与差异分类 | [acceptance-rules.md](references/acceptance-rules.md) |

