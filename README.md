# 泛微 e-teams 应用配置导出与云枢表单迁移

从泛微只读导出表单、关联审批流程、节点、审批人规则和出口条件。Skill 可直接读取统一采集 JSON 或应用导出目录，将其中的表单配置检查并转换为云枢 **8.6.51** 原生候选应用 ZIP。

**当前版本 `v3.0.0-alpha.5`**

[下载 Skill 安装包](https://github.com/Jiusheng01/eteams-to-cloudpivot/blob/main/delivery/v3.0.0-alpha.5/eteams-to-cloudpivot-v3.0.0-alpha.5.zip?raw=true) · [安装与使用](docs/usage.md) · [SHA-256 校验值](delivery/v3.0.0-alpha.5/SHA256SUMS.txt)

## 安装 Skill

下载并解压安装包。在 Windows 上，把整个 `eteams-to-cloudpivot-v3` 目录放进 `%USERPROFILE%\.codex\skills\`，然后刷新 Skill 列表或开启新会话。Codex 可用 `$eteams-to-cloudpivot-v3` 显式调用；其他支持 `SKILL.md` 的 Agent 使用各自的技能目录。能运行 Python 3.11+ 的环境也可以在解压目录直接执行下面的命令。

## 导出泛微应用完整配置

在 Agent 中说「导出这个泛微应用的完整配置」，并打开目标应用的已登录表单设计页。手动使用时，在 Skill 根目录生成采集脚本。

```sh
python scripts/export_application.py prepare --out eteams-app-capture.js
```

在目标设计页的 **DevTools → Sources → Snippets** 运行脚本，得到 `eteams-capture-<formId>.json`。需要按表单和流程浏览配置时，用 `build` 生成 `applications.json`、`forms/`、`workflows/`、原始响应及完整性报告。 [完整导出步骤](skills/eteams-to-cloudpivot-v3/references/application-export.md)

## 直接检查或转换采集 JSON

把下载的采集 JSON 直接交给 Skill 即可。也支持 `applications.json`、完整导出目录、单表 API JSON 和历史 WEF。每次运行使用新的输出目录。

```sh
python scripts/run.py "eteams-capture-<formId>.json" --out audit
python scripts/run.py "eteams-capture-<formId>.json" --mode strict --out result
```

第一条默认检查配置并生成迁移计划。第二条在校验通过后生成云枢候选应用 ZIP。审批流程、节点权限及出口条件会保留在源配置中，供核对和后续实施；候选包转换的是表单。 [检查与出包说明](docs/usage.md#生成候选应用-zip)
