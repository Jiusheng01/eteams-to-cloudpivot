# 泛微表单布局识别与迁移
## 读取顺序
先运行 `python3 scripts/forms.py inspect SOURCE.json --template NATIVE.zip`。报告每个终端的 layout.rootRows 是独立的递归结构，counts 是实际节点类型计数。根节点按导出控件顺序，非根按 flow.nodes 或 flow.linkedNodes；列槽按数字键顺序、选项卡按 tabOptionTitle 顺序。验证 flow.parent、重复、孤立、循环、缺失节点，不通过 offsetTop 猜测父子归属。

- Collapse：显式分组，读取其 InternalContainer 内的行，保留组标题及 closeCollapse 原值（展开含义待运行确认）。分组内部可能同时有容器、多列和普通字段。不要将组后面的根字段归入分组。
- ColumnTwo/ColumnThree/MultiColumn：显式多列排版，linkedNodes 的每个 InternalContainer 是一个列槽，不是独立的业务容器。读取列数、每槽内的多行、空槽、嵌套分组/容器、列宽相关属性；不能仅按字段数推断列数。空列也必须计入。
- Container：显式业务容器，递归读取其内部行；不要把空容器当成无容器，也不要把 InternalContainer 当成 Container。
- 没有容器时：同一父节点下相邻普通控件，若有效 offsetTop 相同且无 singleRow/wrapped/hidden 等换行或隐藏信号，标记为同一行的候选列；再结合 columnRatio、表单 typeSetting.proportion 验证宽度。仅同一纵坐标不证明横向排列，缺宽度时不得声称等宽或自动补齐。单行、换行及结构控件独立处理，跨父节点不并行。
- TabControl：各标签页独立读取子树，不跨页合并。SubTable 的 tableField 是数据子表列，不是表单排版列。Paragraph、DivideLine 等不生成业务数据字段。

## 云枢布局表达
原生 8.6.51 表单的 draft/publishedViewJson 为二维控件 key 数组，options.span 是 24 栅格。一行两列候选 [12,12]，三列 [8,8,8]。只有各列一个控件且无特殊宽度时才可这样试配；带空列、多层列或多字段槽不可将列纵向展开并声称等价。现有 pack_chain 对复杂结构只做有差异报告的草稿，strict 不出包。
- 200 分组标题为独立栅格行；是否折叠恰好到源分组末尾，须实测，不能用标题推断作用域。
- 499 容器：样本有 controls、layout、prevFramework、options.tableLayout(rowCount,colCount,mergedCells)，但只有空容器，不能推断非空子控件 path/parentKey 或单元格序列化。
- 500 标签页：options.heads、panels(type=501,controls,layout,path)；现有样本仅空面板。非空嵌套布局待补原生样本。
- 497 分割线、498 网页嵌入：已识别组件类型；当前脚本仍作待确认的草稿占位。不可将嵌入的代码复制进应用。
坚持默认原生样式，不迁移源 CSS、颜色、背景和自定义脚本；结构与视觉样式分开核对。

## 实证与下一轮样本
合同台账（翻新）PC：1 个 Collapse（地址编号模块），5 个 ColumnTwo、8 个 ColumnThree、35 个 InternalContainer；其中 1 个三列结构的三个槽均为空，地址编号模块内有一行两列及另一个控件。根级与组内列须分开。全量控件测试 WEF 则只有空组、空容器和三个空标签页，普通控件为逐行排列。云枢全量控件草稿也仅空容器/标签页、全宽单列。
下一轮另建两端布局测试表：根级普通一/二/三列（含不等宽和换行），分组含直接字段、两列（每槽多个字段）、三列（中间留空）、嵌套容器、组后普通字段，标签页分别有字段与容器；发布后分别导出，验证真实列宽、边界、折叠及子控件引用。此后再实现原生复杂布局写入与读回验收。
