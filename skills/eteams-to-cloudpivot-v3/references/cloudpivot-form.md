# 云枢 8.6.51 表单配置、Schema 与原生实例
## 导出与盘点
- 授权用户在自有已登录表单设计器运行 `scripts/export_cloudpivot_form.js`（V3.1），通过 Vue 的 form-design、当前表单 data-item.items 与 control-panel.groups 导出；无需页面切换、断点或主动请求。脚本限定已核实站点及路由，验证表单身份，不读取认证凭据、不保存、不发布。其他部署地址须先核实，不扩大到任意站点。
- `python3 scripts/forms.py inspect CONFIG.json` 接受 V2（原始接口响应，version 1）和 V3/V3.1（前端快照，version 2），复算字段、子表、布局、控件类型、绑定类型与 Schema 属性键；差异仅是诊断，不以属性键覆盖率认定功能一致。传 `--template NATIVE.zip` 可同时盘点 ZIP。
- V2 GET 原始接口：/api/api/app/folders/getByCode?schemaCode=...；/api/api/app/bizproperty/list?schemaCode=...&formCode=...&sortType=；/api/api/app/bizsheet/get?schemaCode=...&sheetCode=...。独立 fetch 曾 401；只在页面正常授权请求中捕获结果，不复制 Cookie/Token。V3 不复用认证请求或绕过授权。
- V3 fields 是转换后的前端状态：propertyType→type、defaultProperty→isSystem、repeated→noRepeat、subSchema.properties→properties（实测 79 个主字段和 49 个子字段匹配）。保留原始 V2 作为档案；V3 缺 propertyLength、dataLinkageJson 等 API 专有属性，不伪造。sheetBeta 与原始草稿控件一致（解析后），formData 对选项对象可能做序列化，liveDesigner 另存当前编辑状态；未保存修改不视作已发布。多个模型候选冲突则保留、不擅选，两个实测样本均为同 ID、appName_i18n 有差异。
- V3.1 内置 2026-12-16 已核实的 Schema 快照，并进行菜单目录比对；不是每次实时提取。另存 `schemas/cloudpivot-control-schema-8.6.51.json` 供 Python 读取；升级版本须重新采样。不要把这些配置 JSON 当作 WEF、应用 ZIP 或原生模板直接打包。

## 控件注册与默认属性
- Schema 注册库 51 种，面板 47 种（基础21、布局7、系统7、高级12），类型与 dataItemType 全部对应。额外内部类型 0 Label、14 地址、203 表单标题、300 子表汇总。dataItemType 为 API 数字编码，与 ZIP propertyType 字符串枚举不同，不能替换 ZIP 原型中的类型。
- `scripts/cloudpivot_form.py` 的 default_options(type) 实现已观察的空输入 FM+D 规则：Schema 属性 default 若 JS truthy 则深拷贝；空缺/假值回退到 boolean false、array []、其他 ""；注意数值 0 的行为与常规 JSON Schema 不同。保留原始 Schema，不直接调用站点构建器。5/6/7/19 选择控件默认选项为选项一/二、编码 option1/option2；关联 80/81 补主表匹配参数；82 补引用类型字段。
- 默认对象不是完整原生实例。仅用于属性核对、补全候选及差异说明；生成候选包仍须同版干净 ZIP 基包及类型一致的原生控件/数据项组合。禁止因 Schema 认识某控件就升级映射置信度或伪造原生 ID、字段、内部结构、依赖及权限。
- 2026-12-16 原生测试草稿 44 个控件（43种面板+203标题），39个数据项（26自定义/13系统）；33个控件绑定字段，类型均匹配。1,025 个推导属性键全部存在，856 个值完全相同；覆盖是结构证据不是行为等价。未实际创建 7下拉单选、19下拉多选、250文字识别、251电子签章。7 在已导入业务台账有实例，但不是干净原生初始化证据；许可证能力和运行行为仍待实测。标题、标签页子面板等内部控件不应视作源表字段。

## 二次初始化实证
- 普通实例补 name、name_i18n、remarks、span；全量测试单列 span 24。多列采用原生24栅格，不能照抄测试全宽；已发布业务样本无超24行，草稿4行超24需报告，不自动更改。
- 日期 format1=YYYY-MM-DD、数值 format1=integer（仅默认样本，按源精度和格式验收）；单选、复选同时具有 optionsSet 和 options 对象。V2/V3 可能在同字段序列化成字符串，选择目标 ZIP 原型的存储形式，不强行替换。
- 201 子表：columns=[]，headGroup=[]，rows 样本值字符串 "2"；测试子模型10个系统字段、无自定义列。定义 summary 可含父子字段编码，不复制样本绑定。既有打包规则中待绑定阶段 rows 数值0 不更改。需有填充列、数据项、子模型及行列行为的实际证据。
- 500 标签页：3 个 501 面板（tab1/2/3），首个激活、heads 带 changeFormula，均为空 controls/layout；不能据此证明多层嵌套可导入。
- 499 容器：controls={}、layout=[]、tableLayout={rowCount:3,colCount:1,mergedCells:[]}，样本 formFramework/prevFramework=5；必须另测真实子控件、合并格和嵌套路径。
- 498 网页嵌入 iframeLinkType=outer（不复制外部 URL）；81关联多选 selectMode 从 popup 转成 ["popup"]；82关联引用补 originalOptions、readonlyFormula；89公式补 format1。所有业务值、公式、跨表、字典、人员权限、许可证能力须另核对。
- 不使用样本业务表、用户 ID 或自定义业务 HTML/JS 作为技能资产；仅保存通用 Schema 与统计证据。默认值与真实表单配置不相等时，保留差异而非用默认值覆盖。严格打包及原生验收规则不放宽。
