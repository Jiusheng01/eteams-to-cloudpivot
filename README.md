# e-teams → 云枢表单迁移工具

把泛微 e-teams 的表单配置转换成适用于奥哲云枢 **8.6.51** 的原生应用候选 ZIP。支持新旧版表单 API JSON 和历史 WEF，处理字段、选项、布局、子表和跨表关联，并生成差异报告。

**当前交付版：`v3.0.0-alpha.5`**

[下载 Skill 安装包](https://github.com/Jiusheng01/eteams-to-cloudpivot/blob/main/delivery/v3.0.0-alpha.5/eteams-to-cloudpivot-v3.0.0-alpha.5.zip?raw=true) · [安装与使用](docs/usage.md) · [SHA-256 校验值](delivery/v3.0.0-alpha.5/SHA256SUMS.txt)

下载的 ZIP 是 **Skill 安装包**，不能导入云枢；工具生成的**候选应用 ZIP**才是云枢的导入文件。

## 使用

1. 下载并安装新版 Skill。可直接提供统一采集 JSON、应用导出目录或单表配置。
2. 按[使用说明](docs/usage.md)生成候选应用包。缺少映射或目标依赖时，先按报告补齐。
3. 核对输出与差异报告，再安排导入。工具在本地运行，不会自动登录或发布云枢应用。

**不包含**审批流程、组织权限或历史业务数据迁移。

## 泛微应用完整配置导出

从泛微表单设计页发起一次只读采集，导出 V6 表单配置、关联审批流程、节点与审批人规则、出口条件及依赖关系。导出目录包含原始响应和完整性报告，可作为后续迁移的配置资料。

[查看统一导出器的使用步骤](engineering/eteams-app-export/README.md)
