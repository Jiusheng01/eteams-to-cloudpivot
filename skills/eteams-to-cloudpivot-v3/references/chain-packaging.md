# 多表打包与导入验收

## 准备转换计划

提供来自目标版本的干净、已发布单模型测试基包。先运行 `python3 scripts/preflight.py SOURCE.json --base APPLICATION.zip`；活动配置和未知非空依赖必须先在原生环境排查，不直接删除元数据。8.6.51 实测新建应用自带七项原生默认规则、默认创建时间筛选、空打印模板与字段最大长度检查：只有匹配 native_defaults.py 中精确结构签名才可接受；保留默认规则与系统查询条件，移除无业务内容的空打印壳及废弃样例字段的默认长度检查。保留系统字段行。下拉 optionProperty=true 时必须从原生 ZIP 取得配套 _key 原型，再在对应模型生成选项编码字段；子表同样处理。基包须具备原生应用清单、数据模型、表单、视图和依赖目录，且应用编码与唯一业务模型编码一致。用同版本的原生样本扩充控件类型。选择不影响既有业务的唯一应用编码。基包需保留可复用的原生标题、分组、文本控件和默认 name 列，不能使用完全没有这些结构的空应用。原生应用 ZIP 的 manifest、dm、form、view 为转换核心；空 dependencies、workflow、report、README.md 和 version.md 沿用原生成员，仅按必要的身份引用更新，不从零生成。独立迁移报告不放入应用 ZIP。自定义 CSS/HTML/JS 不参与转换。

示例 `plan.json` 如下。表单路径相对于计划文件，按依赖顺序排列。优先填新旧版 API JSON 的路径（无需 WEF 中转），也可填历史 WEF；老版按原始字段 ID 构建候选编码及可编辑明细表，详见 old-form.md。

```json
{
  "forms": [
    {
      "path": "categories.json",
      "code": "new_categories",
      "titleField": "category_name",
      "listFields": ["category_name"]
    },
    {
      "path": "records.json",
      "code": "new_records",
      "titleField": "full_no",
      "listFields": ["full_no", "status"],
      "multiRelations": ["related_categories"],
      "formulas": {
        "year_text": "\"[\"+YEAR(TODAY())+\"]\"",
        "full_no": "{year_text}+{serial}"
      },
      "options": {
        "status": [
          {"label": "可用", "value": "0", "default": false, "color": "#A7D974"}
        ]
      }
    }
  ]
}
```

补充公式前，在泛微设计器读取正文、字段 ID 和触发行为。用预览输入测试数据确认公式实际拼接的是标签还是内部值，验证空值、前导零、历史字段和子编号。公式引用使用目标字段编码。复核目标公式引擎中的函数支持和算术精度。

控件配置以原生 ZIP 为准。旧式下拉只用分号保存标签时，保留源值到审计结果。区分选项值映射和显示标签。原生关联多选样本缺失时，包中的 `WORK_SHEET + multi=true` 需要在目标环境验收。关系字段使用真实模型及视图编码，禁止随意挂到不相干的现有表。

如缺少原生控件，规划阶段记录候选替代控件及差异清单。`strict` 存在任何待处理项即停止出包，默认 `convert` 可输出有记录的非阻断差异（四种选项控件不得降级）。日期区间使用两个原生日期控件。使用说明占位表示来源为外部流程的子表。对没有目标的客户或流程关联保留字段占位，并记录源表名和 ID。需要完全一致时，用真正的目标表绑定和原生控件替换这些过渡配置。

## 执行模式与权限范围

计划对象可添加 `expectedVisibility`，其内容必须是用户在隔离测试基包中确认过的 `visibleType` 和 `mobileVisibleType` 原生值，不能猜测枚举值。未提供或不匹配时生成权限范围待核验项。该配置只核对值，不意味着权限隔离已经验证。

```bash
python3 scripts/pack_chain.py PLAN.json --base APPLICATION.zip --native CONTROL_EXAMPLES.zip --out audit --mode inspect
python3 scripts/pack_chain.py PLAN.json --base APPLICATION.zip --native CONTROL_EXAMPLES.zip --out candidates --mode strict
```

两次执行使用独立目录。默认直接转换使用 `--mode convert` 或省略 mode，仍然需要通过基包检查。每次成功规划生成 `migration-report.json`；如果基包、解析或样本不符合要求，脚本可能在规划完成前报错，此时不要绕过检查。按报告顺序导入。

## 导入及复查

1. 先验证 ZIP 所有成员完整。比对字段编码与类型、表单草稿和发布布局、显示与只读、列表字段、引用模型和视图。每个目标都应先于引用方导入。
2. 从云枢应用管理导入到测试环境。在被关联表填少量临时记录，验收上层表的选择窗口、回填、多选、查看详情与数据权限。
3. 对照选项标签、实际存储值和顺序，核查原生单选、日期、时间、默认值与唯一性。按相同输入对比泛微和云枢公式，覆盖缺省值、前导零、跨年与金额精度。
4. 测试后通过云枢再次导出，比较原生结构。明确哪些是本地检查结果，哪些已经在云枢实际验证。保留发现的问题和未迁移的数据集。

## 检查 PC 多列布局

优先读取显式多列容器。泛微也可能使用同级字段的垂直偏移和列宽占比记录一行布局，即使源配置内没有一行两列容器。同级、相邻、垂直偏移一致且列宽合计为 12 的可见字段，可以放入同一云枢行。将泛微 12 栅格的列宽换算到云枢 24 栅格。缺少足够信息时保持原顺序，在设计器中复核。

验收时逐行对照原表与目标的字段顺序、列数和列宽，区分行列布局、字段标题位置和边框底色。页面预览用于验收真实显示效果。

## 先搭子表列，再绑定数据源

如果用户明确要求先呈现子表格式，使用 `--mode draft`，并在对应表单的计划对象中启用 `"stageSubTables": true`。如需修正标题，使用 `"subTableAliases": {"源标题": "目标标题"}`。传入包含子表、日期、数值、文本和人员选择器的同版本原生样本。

生成子表时从源配置的 `tableField` 读取显示列顺序，按字段 ID 到 `field` 查找列标题和类型。使用原生的 `CHILD_TABLE` 数据模型、子模型和带 `columns` 的表单控件。流程状态和当前节点暂用只读文本。日期和时间精度按源配置转换。此阶段的子表默认只读，不写入来源、过滤条件或测试数据。后续按真实目标模型验证动态查询或同步，避免把源流程记录当成本表本地明细重复录入。

如果已有一个包含待绑定文字占位的迁移 ZIP，且用户只要求改子表，使用下列命令保留已确认的其他布局、应用编码和对象 ID。

```bash
python3 scripts/wef_subtables.py SOURCE.json STAGED.zip \
  --native CONTROL_EXAMPLES.zip --out STAGED_SUBTABLES.zip
```

可重复传入 `--native`，需要修改子表标题时可选 `--rename '源标题=目标标题'`。逐一验收列顺序、列名、父子模型编码、草稿与发布表单中的位置，以及数据源是否留空。导入前复核权限，导入后在设计器及运行页面检查空子表的实际显示效果。

## 零行子表和门户验收

1. 在草稿和发布控件属性中核对 `options.rows` 为数值 `0`。保持原生子表、列定义、列顺序和模型字段编码。保留原可见性、只读、权限与数据源配置；只对明确需要后续绑定的子表留空数据源。
2. 不生成 CSS 或 JS，使用云枢原生默认显示效果。在设计器和门户新增页确认空子表能保留列头、列名及空记录提示。未实测则列为待验收。

## 原生空配置的参考结构

根据用户提供的 8.6.51 原生业务应用导出，以下成员是合法的空配置外壳（仅结构证据，不是已验收的干净基包）：

- `dependencies/platform/environment/environment.json`：`{"recordList":[],"schemaVersion":"1.0"}`。
- `meta/report/<code>.report.json`：包含原生 `id`、`schemaVersion: "1.0"`、`type: "Report"`，报表模型及导入导出模型为空。
- `meta/form/PageRefFile/PageRefFile.json`：空对象。其他依赖成员为空数组、空对象或 null 时沿用原包。
- `manifest.json` 的 `permissions` 可能为 null；保持原生表示，从清单顶层读取可见范围，不能据此认定权限已隔离。旧的对象型权限结构也继续支持。

原生样本的业务表含已有规则与自定义内容，不能直接作为干净基包，也不打包进 Skill。空报表、空依赖、版本及说明沿用基包；不要删除未证实可省略的原生成员。

## 受限的同名文本快捷分支

仅在用户已有同名、已发布、字段编码与顺序完全相同的单行文本原生模板，且不需要新应用身份时，使用：

```bash
python3 scripts/forms.py convert SOURCE.wef --template NATIVE.zip --output MIGRATED.zip
```

此分支只更新文本标签、长度、占位符及模型属性，保留原生应用编码。仍须通过干净基包检查；若列表、权限等引用自定义字段会停止。不要用于跨表、子表、复杂布局或新应用编码生成。

- 实际验收确认的单多选可用 `"selectionModes":{"field_code":"multi"}`（也支持 single）；不得用字段名称猜测。关联表未迁移或未识别目标时保留原生关联类型 80/81 及 WORK_SHEET/MULT_WORK_SHEET，清空绑定并报告 relation_binding_required；原生样本缺失时停止，不降级短文本或单选。

- 8.6.51 已发布样本验证：单选框 5/RADIO 和下拉单选 7/DROPDOWN_BOX 的 _key 均为 SHORT_TEXT，复选框 6/CHECKBOX 和下拉多选 19/DROPDOWN_MULTI_BOX 均为 LONG_TEXT，除身份与时间字段外相同。复用同版等价 _key 并保持真实控件类型。已发布控件若存在 code，同步改为新 key，子表 summary 清除原型字段引用。原生 80/81 的 schemaCode/queryCode/displayField/relativePropertyMatchCode 与数据属性 relativeCode/relativePropertyCode 一致；选择模式由控件类型区分，不添加未经验证的 multi/authorize 属性。90 关联查询的 schemaCode/listCode/fieldCode 等须有真实关系样本；只有选定模型而 fieldCode 为空不能证明绑定有效。


## 未绑定关联的导入与发布状态（v2.2.4）

- FormData / Customer 无法确认真实目标模型时，保留云枢原生关联单选(80)/多选(81)及 WORK_SHEET / MULT_WORK_SHEET 属性，不降级为文本或普通选项控件。
- 清空从样本继承的 schemaCode、queryCode、displayField、relativeCode 等业务绑定，避免引用不存在的模型。差异报告记录 `relation_binding_required` 或 `customer_model_binding_required`。
- 对存在未绑定关联的模型，将关联属性和模型标记为未发布；表单 Sheet 保持草稿/未发布状态，使应用先导入，再由管理员绑定目标模型和查询列表，完成后再发布。
- 这是导入阶段策略，不代表关联已可运行；不得将未绑定关联标记为已完成。

## 字段编码长度保护（v2.2.5）

8.6.51 保存子表数据联动时会把子表编码和字段编码用连字符拼接，ORM 的 propertyCode 最大 40 字符。两条 21 字符的源候选键会拼为 43 字符并报服务异常。不要修改数据库列长度绕过 ORM。

- 业务字段、子表基础编码最长 15 字符；合法短编码原样保留，长编码使用 `f_` + 源键 SHA-256 前 13 位；碰撞立即停止，不截断或覆盖。派生 `_key`、`_end` 预留 4 字符。
- 在组装元数据之前转换编码，保留源计划中的键写法；同时转换计划的标题、列表、选择模式、选项和公式的精确字段引用，禁止全局替换业务文本。并在 migration-report.json 的 fieldCodeMapping 中写出源候选键→目标编码，以便后续迁移数据。
- 生成前递归检查所有业务属性及子表路径，打包后对读回的数据模型独立检查。任何超过 40 字符的组合都阻断出包（包括 draft）。
- 已导入的旧包不会自动更新。未发布测试应用应在确认引用和依赖后重新迁移；已上线应用需要单独制定编码/数据迁移计划，不直接覆盖。仍需隔离环境验证数据联动保存、发布及选择后自动填充。
