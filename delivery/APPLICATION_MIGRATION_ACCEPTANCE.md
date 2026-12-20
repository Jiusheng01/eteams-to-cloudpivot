# 应用迁移验收结论 — 入职/转正/转岗（hr_flow_mig_01 / hrv1）

日期：2026-12-20  
版本：v3.0.0-alpha  
**最终结论：未通过完整迁移闭环验收；布局 P0 与部分属性/工作流泄漏修复已通过独立回读。**

## 状态定义

- `PASS_VERIFIED_READBACK`：真实保存并发布后，独立回读与设计器 DOM 证据通过。
- `PARTIAL`：部分修复/部分等价，仍有未解决属性。
- `FAIL_OPEN`：已识别高风险差异，未修复。
- `NOT_VERIFIED` / `BLOCKED`：未执行/条件不满足，不计通过。

| 门禁 | 状态 | 证据/说明 |
|---|---|---|
| 检查点恢复/不重复创建 | PASS | 复用 hr_flow_mig_01；未创建新应用；无重复模型/字段 |
| 五张表单源布局/非数据控件/固定标签 | PASS_VERIFIED_READBACK（PC） | 220/220 节点、18/18 Paragraph、61 行/30 多列行；296/296 checks；截图 `evidence/screenshots/` |
| 同名控件唯一 code 绑定 | PASS_VERIFIED_READBACK | 按 source fieldId→code；`FORM_LAYOUT_MAPPING.json`、`FORM_LAYOUT_TARGET_VERIFICATION.json` |
| 保存→发布→独立回读 | PASS_VERIFIED_READBACK | 五表 draft/published 与 Target IR 逐字符串相等；`published=true` |
| 长描述不裁剪 | PASS（设计器 DOM） | ds06 200/200 clip=false；其余 202 clip=false |
| 表单级配置全量 | PARTIAL | 转岗说明、handover styleConfig 等仍缺失；105 项分类见 A1 |
| 字段属性全量 | PARTIAL | 91 字段最终等价/变换 83、unsupported 7(Money)、missing 1(relateField)；schema propertyLength 8 残差 |
| 子表配置 | PARTIAL | rows/showTotal/importable/widths 已修；名称/maxRows/showSreial 等 unknown/生成 |
| 128 条规则 | FAIL_OPEN（语义不足） | 128=91 validation+37 duplicate maxlen；0 行为条件；目标规则对象空；required 26/26、widget maxlen 37/37 |
| 5 个流程审批图 | PASS（顺序/边） | 24/24 源边 1:1；审批顺序 5/5；源 0 条件无线性化 |
| 流程节点字段权限/动作/审批人语义 | FAIL_OPEN | 450 条 propertyPermissions 全 false；审批人映射冲突；上级链静态化；退回/菜单动作未迁移 |
| 工作流模板残留 containerCode | PASS_VERIFIED_READBACK | 29 处改绑真实模型；177/177 checks；图/参与者/规则/权限语义未变 |
| 列表/视图/报表 | NOT_VERIFIED | 源配置 not_collected；目标自定义配置 unknown；运行 0 条未覆盖 |
| 关系 | PASS（无关系）/1 hint missing | 5 表单 relations=[]；handover 部门 relateField 未映射 |
| 三账号最小权限/越权负例 | NOT_VERIFIED | 目标权限基线 0 读/0 写 unknown；未配置；221 用例未执行 |
| 虚构数据运行时/审批/移动端 | NOT_VERIFIED | 管理列表可加载 0 条；新增未打开表单；0 条记录提交/审批；无移动端 |
| L5 原生 ZIP 导入/往返 | BLOCKED | 未构建/未导入/未导出往返；无原生编译器与导入执行器；无可信干净目的地 |
| 安全门禁/正式应用保护 | PARTIAL | PlanExecutor final-body SecurityGate 启用并通过本轮写入；正式应用仅 app-list 元数据证据，非深度全量；bizsheet 更新无 schema validator/expectedRevision |
| 测试回归 | PASS（本轮） | 261/261；CLI smoke 8/8 rc0；见 `reports/TEST_REPORT.json` |
| 第二应用通用性 | NOT_VERIFIED | 仅新增通用模块 + 5 表真实布局编译，未跑第二应用完整链路 |
| 新版 Skill 独立安装/调用 | NOT_VERIFIED | 未封包/未安装；旧 alpha ZIP 是 pre-round3 快照 |
| 总体验收 | **NOT_PASSED** | 不得宣称 v3.0.0-beta.1/GA 或 L7/L8/L5 通过 |

## 真实落盘/执行

- 布局计划 01/02、工作流容器续跑计划全部经 PlanExecutor 哈希绑定授权、预检、SecurityGate；运行目录 `closure/runs/RUN-20261220-HR-R3-*`。
- 本轮有一次读取 bug 导致的 stopped run：`RUN-20261220-HR-R3-WF-CONTAINER-REPAIR-01`。服务端 handover 更新成功，回读 pointer 写错；独立回读确认后由续跑计划完成其余四项 + 发布；未盲重试，未重复重建资源。
- 详细问题/下一步：`FINAL_COMPARISON_REPORT.md` §7；实际待办见 `ROUND3_FINAL_STATUS.json.blockingReasons`。
