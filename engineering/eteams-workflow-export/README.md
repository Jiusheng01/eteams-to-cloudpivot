# 泛微 eteams 审批流程只读批量导出器

可重复使用的流程配置采集工具包：在已登录的 eteams 页面内调用只读接口，批量遍历流程列表 → 流程图 → 节点配置 → 审批人规则 → 连线/出口条件，最后汇总为可迁移的 JSON 与完整性报告。

## 组成

| 文件 | 作用 |
| --- | --- |
| `collector.py` | 仅监听 `127.0.0.1` 的本地文件中转服务：`POST /save?name=...` 落盘、`GET /get?path=...` 读回、`GET /ping` 存活检查 |
| `exporter.js` | 浏览器端批量采集器（注入 eteams 页面运行，只调用只读 API，支持断点续跑） |
| `build_export.py` | 汇总器：把原始响应整理为 `workflow-list.json`、`workflows/<id>.json`、`api-catalog.json`、`dependency-map.json`、`completeness-report.md` |
| `tools/`（导出目录内） | 上述工具随导出结果一同留存，便于复用 |

## 使用步骤

### 1. 启动本地采集服务

```bash
python collector.py 8766
# 默认把收到的内容写到 collector.py 同级的 ./raw 目录
# 已验证：GET http://127.0.0.1:8766/ping -> pong
```

### 2. 在已登录的 eteams 页面注入采集器

打开并保持流程管理列表页（例如）：

```
https://weapp.eteams.cn/workflow/workflow_setting/pathdef/list/company
```

方式 A（Chrome DevTools MCP `evaluate_script`，推荐沿用本项目已验证方式）：

1. 将 `exporter.js` 复制到采集服务可读取的位置（`<raw 的上一级>/raw/exporter.js`）。
2. 把流程清单（`[{ "id": "...", "name": "..." }, ...]`）写入 `<raw 的上一级>/raw/_wf_items.json`。可从 `getBaseInfoListTree` 返回的 `data.datas[].children[]` 生成（`id` + `title`）。
3. 在列表页执行（`pageId` 为列表页）：

```js
async () => {
  const code = await (await fetch('http://127.0.0.1:8766/get?path=raw/exporter.js')).text();
  (new Function(code))();
  const items = await (await fetch('http://127.0.0.1:8766/get?path=raw/_wf_items.json')).json();
  const exp = window.__eteamsWfExporter.make({ root: 'batch' });
  window.__wfExp = exp;
  return await exp.start(items); // 立即返回 {started:true,total:N}，后台持续执行
}
```

方式 B（直接内联）：把 `exporter.js` 全文拼进 `evaluate_script` 的 `async () => { ...; return window.__eteamsWfExporter.make(...).start(items); }`，无需 `new Function`。

> 提示：保持该标签页处于前台可避免后台定时器节流；采集过程只发查询请求，不会点任何保存/发布按钮。

### 3. 观察进度

```bash
cat raw/batch/_progress.json   # running / done / failed / skipped / current
ls raw/batch/<workflowId>/     # 每流程原始响应 + _structure.json + _meta.json
```

- 每个流程完成后写入 `_meta.json`（`status: complete | partial | error`，含逐接口 errors/warnings）。
- 重新调用 `start(items)` 会跳过 `_meta.json` 中 `status=complete` 的流程，实现断点续跑；`partial` 会重新采集。

### 4. 生成导出文件

```bash
python build_export.py --raw <采集 raw 目录> --out <导出目录>
# 例：python build_export.py --raw D:\奥哲迁移\自动化\_wf_export\raw --out C:\Users\imac\Desktop\eteams-workflow-export
```

产出：

- `workflow-list.json`：流程清单（分类、状态、编码 `wfSymbol`、关联表单、版本、节点/连线计数、采集状态）
- `workflows/<workflowId>.json`：单流程完整配置（基础设置、流程图结构、逐节点配置、操作者规则、连线与出口条件、原始响应）
- `api-catalog.json`：只读接口目录、参数、用途、失败探测与规避的写接口
- `dependency-map.json`：流程 → 表单/节点/操作组/条件 依赖索引、合同台账优先流程
- `completeness-report.md`：完整性报告与已知缺口

## 采集接口清单（只读）

流程基础：`getEditForm`、`getAllVersionInfo`、`judgeHasHistory`、`workflowRefInfo`、`orgControl/getConfig`、`getRelateForm`
流程图：`chart/getXml`
节点：`getNodeSetForm`、`getWfpNodeMenuInfo`、`getDisplayLayoutForm`、`getNodeItems`、`getWfpNodeLinkTable`、`getFlowFields`、`bridgeform/getFieldPermissionViewDataById`
审批人：`getGroupList`、`getOperatorGroupList`（必须带 `paramGroupId`）
连线/条件：`getLinkSetForm`、`getLinkMoreSetForm`、`getConditionSet`、`getConditionList`

严格禁止：`saveConditionSet` 及任何 save/update/delete/publish 接口。

## 只读与安全边界

- 复用浏览器登录态（same-origin fetch），不读取、不导出 Cookie / Token / 密码。
- 不读取历史审批业务记录，只读取流程定义配置。
- 所有响应原样落盘，汇总器只做结构化整理，不猜测、不补造字段。
- 无法获取或探测失败的接口记录在 `_meta.json` 与 `completeness-report.md` 中。
