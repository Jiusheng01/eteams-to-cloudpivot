# 11 — 自动化配置规范（自动化规则/定时任务/通知/打印）

机器可读：`registries/automation-schema.json`、`registries/print-template-schema.json`。

## 结论

- **自动化规则 / 定时任务 / 触发器 / 通知模板 / 打印模板**：在已采集的 180 表单+66 流程 raw 响应、29 个前端 JS 中均**未发现**独立配置对象或只读接口 → `not_verified`（未发现证据不等于平台不存在；可能位于未采集模块）。
- **已证实的相关配置（api_verified / sample_verified）**：
  1. 新版设计器**组件级事件** `config.eventGroup`：11 处 / 4 表单，布尔 `[[{{type:"CLICKDATA", name:"单击每一条数据", events:[{{type:"NewPage", linkInfo:{{page:{{pageId:"ApprovalDetail",pageName:"流程详情",pageType:"SYSTEMPAGE",openMode:"5"}}, openMode:"5", params:[{{name:"id", type:"FORMFIELDS", value:{{id:"id", content:"数据ID", type:"id"}}]}}]}}]]`（sample_verified）。
  2. 流程节点菜单通知相关项：`MESSAGE_SET`（消息接收设置）、`REMIND`（催办）、`SUPERVISE`（督办）等（api_verified，属于节点操作权限/菜单）。
  3. 表单字段级公式/条件/校验（见 06），属于表单业务逻辑，不是独立自动化引擎。
- **前端静态线索（未验证）**：`/api/bs/sms/getDefaultSignForNotice`（短信签名）；`/api/workflow/list/customset/flowOpenType`（流程列表自定义设置）。
- **待平台实验**：若需确认打印模板/视图/自动化，可在测试租户进行只读网络抓包或在实验应用新建配置后观察保存请求（本阶段不做写入）。
