---
name: eteams-to-cloudpivot
description: 将泛微 e-teams 新版或老版表单 API JSON 迁移为奥哲云枢 8.6.51 原生应用 ZIP 候选包，兼容历史 WEF 导出。用于导出、识别、检查、迁移和对比泛微及云枢表单配置，覆盖字段、控件、布局、选项、子表和跨表关联，并输出迁移差异报告。不用于通用文件压缩或普通业务流程设计。
---

# e-teams to CloudPivot

将泛微表单结构转换为可供奥哲云枢导入验收的应用包，保留原生控件语义并报告未验证的业务差异。

## Requirements

- Python 3.10+，转换脚本仅使用标准库，可在 Windows、macOS、Linux 上使用。运行环境须允许本地文件读写和 Python 脚本执行。
- 源文件：优先使用 V6 导出的泛微新/老版表单 API JSON，无需同步提供 WEF；仅兼容历史新版 WEF。若同一表单同时提供完整 API JSON 和 WEF，优先选 JSON，确认同一表单后不重复迁移。云枢 V2/V3/V3.1 配置 JSON 用于核对，不作为泛微迁移源。
- 目标基包：默认使用内置 `assets/cloudpivot_8.6.51/native_base_all_controls_8.6.51.zip`，无需用户重复上传。该包是用户批准的已发布全控件测试应用，不是空白干净模板；按 [原生资源说明](references/native-templates.md) 派生工作副本、替换编码并清理/映射测试引用。只有内置资源缺失或目标版本不符时才要求额外上传。
- 转换离线运行。导出脚本需在用户已授权且登录的表单设计页面运行，不读取登录凭据，不修改线上表单。

## Quick start

命令中的路径相对于本技能目录；把示例文件名替换为实际文件路径。Windows 可使用 `python` 或 `py -3`，Linux/macOS 可使用 `python3`。

识别文件：

```bash
python scripts/route_inputs.py source.json base.zip
```

生成迁移计划、预检及差异报告：

```bash
python scripts/migrate.py source.json --base base.zip --native controls.zip --out audit --mode inspect
```

转换（默认直接生成 ZIP，无需确认）：

```bash
python scripts/migrate.py source.json --base base.zip --native controls.zip --out output
```

若内置基包已包含所需控件，可省略 `--native`；需要显式指定其他基包时仍可使用 `--base`（可选；默认使用内置云枢 8.6.51 原生基包）。多表、预先审定的计划和其他参数见 [CLI 使用说明](references/cli.md)。如用户要求迁移，代理负责选择可用源文件、基包、样本并准备计划；不要求用户自行编写计划。已提供的文件按内容识别，不按扩展名猜测，不扫描无关业务文件。

## Workflow

1. **识别与盘点。** 根据用户意图选择导出、检查、比较或转换。仅检查时不打包。使用 `route_inputs.py`，再运行 `forms.py inspect CONFIG.json`；两端配置同时存在时，按模型/字段编码、明确名称和类型核对，歧义标记待确认。
2. **验证基包与样本。** 默认读取内置 8.6.51 全控件测试基包和 V3.1 控件 Schema。该基包含测试业务规则、打印模板及外部引用，必须按原生资源说明派生工作副本并逐项处理；不得把样本业务规则或外部引用直接复制到目标应用。发现未识别的非空依赖时停止并报告。
3. **规划与审计。** 通过 `migrate.py --mode inspect` 自动生成候选计划和审计报告。多表按明确依赖排序；对源字段、布局、选项、子表及关系进行核对。需要调整编码、公式、显示字段或经用户确认的选择模式时修改计划，再使用 `--plan`。应用编码未核实是否已占用；权限范围不得猜测。
4. **转换与读回。** 默认 convert，自动生成 ZIP；非阻断差异写入报告，不询问是否生成测试包，不等待用户确认。仅用户明确要求严格无差异时使用 strict。依据 [打包规则](references/chain-packaging.md) 保留原生元数据结构，独立读回校验字段、布局、子模型、选项编码与关联引用。
5. **交付与验收。** 直接交付以原表单名称命名的应用 ZIP 和独立差异报告，不另分测试包与正式包，不要求先确认。按依赖顺序在隔离云枢测试环境导入并验证新增、编辑、关联选择、子表显示及权限。未经授权不得导入或发布线上应用；本地读回通过不代表平台验证通过。

## Migration rules

- 迁移名称、编码、数据模型、原生控件属性、布局、标题/分组/说明、选项和子表。以原始控件类型和数据属性双重匹配，不把单选/复选替换成下拉框；支持已验证的等价选项编码 `_key` 字段。
- 保留系统默认字段与规则；使用原生默认样式。不迁移自定义 CSS、HTML、JS、审批流程、动作流、组织权限、报表和历史数据。
- 老版字段 ID 首先构造源候选键 `f_<fieldId>`，所有业务字段目标基础编码超过 15 字符时使用稳定哈希缩短（保留原键→目标键映射）；子表及其字段和衍生编码拼接 `子表编码-字段编码` 不得超过 40 字符，转换和 ZIP 读回硬校验，strict/draft 均不得绕过；老版 DataTable 为可编辑明细表；字段说明映射到 tips。新版外部记录子表的暂存结构与本表可编辑子表不是等价业务逻辑。
- 依据已确认的单多选设置执行迁移；老版 relateMultiple 不作为选择模式证据。Customer 与 FormData 优先保留原生关联控件，缺真实目标模型时清空绑定并报告，不降级为文本。Customer 的 dataCount=1 仅作待验收单选候选。未知模式、公式、外部数据源及权限需要确认；不使用样本的业务绑定。
- 对于 80/81 关联选择，使用真实目标模型和查询列表编码；缺少目标模型时保留原生 80/81 控件及字段属性，清空样本绑定，标记为未绑定草稿依赖。此类表单允许导入，但关联字段及模型保持未发布状态，待用户在云枢绑定目标模型/查询列表后再发布。关联查询（90）必须有明确关联字段和原生结构证据。外部记录子表的零行只读显示仍需实际验收。
- 未确认的降级、丢失或业务行为差异必须记录。默认 convert 继续出包；strict 可选。结构校验失败、基包不安全、选项控件精确签名缺失等硬错误仍阻断。不得声称已完成平台导入验收。

## Output

统一入口生成 `migration-plan.json`、`audit/migration-report.json`、执行日志，以及通过相应模式检查后的 `packages/*.zip` 和独立差异报告。多包按计划顺序导入，报告不放入应用 ZIP 内。输出目录须为空，不覆盖输入或既有结果。

## References

按任务选择引用文件，不必一次读取全部：

| Task | Reference |
| --- | --- |
| 统一 CLI、参数、跨平台用法 | [cli.md](references/cli.md) |
| 原生基包及控件样本准备 | [native-templates.md](references/native-templates.md) |
| 泛微新旧版 API JSON 导出与解析 | [old-form.md](references/old-form.md)、[new-form.md](references/new-form.md) |
| 云枢配置导出、默认选项与注册库 | [cloudpivot-form.md](references/cloudpivot-form.md) |
| 控件类型及属性 | [control-mapping.md](references/control-mapping.md)、[control-mapping.json](schemas/control-mapping.json) |
| 多列、分组和嵌套布局 | [layout-mapping.md](references/layout-mapping.md) |
| 转换计划、关联及子表 | [chain-packaging.md](references/chain-packaging.md) |
| 验收与差异分类 | [acceptance-rules.md](references/acceptance-rules.md) |

维护脚本后执行 `python -m unittest discover -s tests -v`。当前统一入口版本：2.2.5。

- 选项控件严格区分 Select (7/DROPDOWN_BOX)、SelectMultiple (19/DROPDOWN_MULTI_BOX)、RadioBox (5/RADIO)、CheckBox (6/CHECKBOX)。内置 native_dropdown_8.6.51.zip 补充原生下拉样本；缺少精确签名时即使 draft 也阻断，不允许降级。MultiSelect 是多级下拉，不等于 SelectMultiple。
