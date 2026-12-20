# eteams → 云枢迁移工具

当前工程快照为 **v3.0.0-alpha**。从 [安装指南](delivery/INSTALLATION_GUIDE.md)、[使用指南](delivery/USER_GUIDE.md) 和 [框架说明](migration-framework/README.md) 开始。

| 目录 | 内容 |
| --- | --- |
| [migration-framework](migration-framework/) | Python 3.11+ 迁移框架、映射、测试和旧版 Skill |
| [eteams-form-export](eteams-form-export/) | 表单导出工具 |
| [eteams-workflow-export](eteams-workflow-export/) | 流程导出工具 |
| [eteams-research](eteams-research/) | 源平台知识库、结构定义和研究脚本 |
| [cloudpivot-export](cloudpivot-export/) | 目标平台导出和实验工具 |
| [delivery](delivery/) | 安装、使用、验收和迁移报告 |

## 快照范围

工程保留原有目录层级。浏览器会话、私有证据、原始业务导出、第三方前端包、运行产物及部分环境配置未收录。历史报告中的本地路径和证据索引可能指向仓库外文件。

目标站点使用占位域名 `cloudpivot.example.invalid`，部分疑似联系方式也已替换。使用前请在本地核对环境配置和授权范围，勿提交凭据。报告记录的是既有执行结果，本次归档未重新运行测试或迁移。
