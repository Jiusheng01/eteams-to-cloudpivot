# 迁移框架与平台工具

[返回首页](../README.md) · [Skill 开发说明](../docs/development.md)

这里保留可复用的工程源码。运行独立 Skill 时无需安装此目录。

| 目录 | 用途 |
| --- | --- |
| [migration-framework](migration-framework/) | 中间模型、转换、校验、权限与实验框架。[源码](migration-framework/src/eteams_to_cloudpivot/) · [映射](migration-framework/mappings/) · [结构定义](migration-framework/schemas/) |
| [eteams-form-export](eteams-form-export/tools/) | 泛微表单导出及映射工具 |
| [eteams-workflow-export](eteams-workflow-export/) | 流程配置只读导出 |
| [cloudpivot-export](cloudpivot-export/tools/) | 云枢采集与控件分析 |
| [eteams-research](eteams-research/knowledge-base/) | 泛微平台知识库及能力说明 |

五个目录保留相邻关系。旧脚本中的绝对路径需要按本机环境设置。历史报告生成器和部分框架测试依赖未随仓库提供的采集数据，不能作为独立 Skill 的安装验证。在线采集需单独核对授权与环境，历史实验记录不授予操作权限。

旧实验、暂存脚本和 v2.2.5 基线保存在[完整快照](https://github.com/Jiusheng01/eteams-to-cloudpivot/tree/archive/pre-cleanup-alpha4)。回看旧任务时使用该快照内配套的路径和版本。
