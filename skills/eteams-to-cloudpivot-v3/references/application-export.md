# 泛微应用完整配置

用户要求导出应用、表单加审批流程、节点、审批人或出口条件时，使用统一采集器。在有权限的已登录泛微表单设计页运行，先确认当前页是用户指定的应用。生成脚本和组装包使用 Python 3.11+，在线采集复用浏览器会话并只调用查询接口。

```sh
python scripts/export_application.py prepare --out eteams-app-capture.js
```

有可操作的浏览器时，在目标应用设计页的 **Sources → Snippets** 运行生成的脚本并等待下载。如果宿主无法运行浏览器片段，请让用户在目标页运行一次，并使用下载的 `eteams-capture-<formId>.json` 继续处理。

```sh
python scripts/export_application.py build "eteams-capture-<formId>.json" --out app-export
```

导出目录中的 `applications.json` 是清单入口，`forms/` 是表单配置，`workflows/` 是审批流程，`raw/` 保留流程原始响应。查看 `completeness-report.md` 核对无法采集的接口及关联。组装退出码 2 表示生成了部分导出。

## 直接检查或转换

在 Skill 根目录运行下列任一命令，输出路径使用新目录。

```sh
python scripts/run.py "eteams-capture-<formId>.json" --out audit
python scripts/run.py "app-export/applications.json" --out audit
python scripts/run.py "app-export" --mode strict --out result
```

默认执行 `inspect`。使用 `strict` 生成正式候选包，有缺失表单或待处理的转换差异时会阻断。转换器按标识读取输入里所有已采集表单，保留旧版及新版表单响应结构，沿用跨表排序与布局校验。审批流程 JSON 用于核对，`summary.json` 的 `applicationExports` 记录关联流程数量、采集状态及缺失表单。

单表 V6 JSON、旧版 `preview.json`／`fields.json` 目录和历史 WEF 可继续直接传给 `scripts/run.py`。
