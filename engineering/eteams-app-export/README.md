# 泛微应用完整配置导出器

从已登录的泛微表单设计页选择一个应用。工具复用 V6 表单采集和审批流程采集，按表单 ID 与模块找到当前账号可见的公司流程，再采集这些流程直接绑定的其他表单。每个文件都可用清单中的相对路径查找。

## 使用方法

需要 Python 3.10 或更新版本，以及已登录 `https://weapp.eteams.cn` 的 Chrome 或 Edge。下载或克隆仓库，在仓库根目录执行以下命令。

```powershell
cd engineering/eteams-app-export
python export_application.py prepare --out eteams-app-capture.js
```

1. 在泛微打开目标应用的默认表单设计页。支持新版审批表单、老版审批表单和业务台账的 V6 已核验入口。
2. 在该页面的 DevTools 中打开 **Sources → Snippets**，新建片段，贴入生成的 `eteams-app-capture.js` 并运行。保持页面打开，下载完成后会得到 `eteams-capture-<formId>.json`。
3. 将下载文件路径和新的输出目录代入以下命令。重复组装同一采集文件时，指定另一个输出目录。

```powershell
python export_application.py build "$env:USERPROFILE/Downloads/eteams-capture-<formId>.json" --out app-export
```

退出码 `0` 表示采集范围内未发现缺项。退出码 `2` 表示已生成可用的部分导出，明细在完整性报告中。退出码 `1` 表示生成失败。

## 输出文件

| 路径 | 内容 |
| --- | --- |
| `applications.json` | 应用入口表单、涉及的表单和审批流程清单、各文件相对路径 |
| `forms/<module>/<formId>.json` | V6 兼容表单配置，含原始布局、字段、组件和可取得的数据源 |
| `workflow-list.json` | 流程基础信息、版本摘要、表单绑定和采集状态 |
| `workflows/<workflowId>.json` | 当前流程图、节点配置、审批人操作组、字段权限、连线及出口条件 |
| `form-workflow-mapping.json` | 表单与流程多对多映射及其证据 |
| `dependency-map.json` | 表单与流程、选项数据源、已识别的跨表引用、流程节点及子流程引用索引 |
| `raw/workflows/batch/<workflowId>/` | 本次选中流程的原始响应，保留流程图 XML 的原始响应正文 |
| `api-catalog.json` | 原流程采集器的接口目录 |
| `completeness-report.md` 和 `completeness.json` | 接口失败、版本或布局限制、未解析绑定和待核对依赖 |

应用范围以当前设计页为入口，流程发现以当前登录账号可见的公司流程目录为准。历史流程版本仅保留版本摘要。跨表控件引用和子流程引用会留下可核对的线索，范围外的配置会在报告中标记。遇到停用表单、动态布局或权限不足，采集器保留已取得的配置。浏览器采集只调用查询接口，下载文件和导出结果均保存在本地。

## 本地验证

在本目录运行 `node --test tests/application-export.test.js`。测试使用模拟泛微响应，覆盖完整采集、流程图失败、流程目录失败和 19 位 ID 的原样保留。测试通过 `python` 调用组装器，也可通过环境变量 `PYTHON` 指定解释器。
