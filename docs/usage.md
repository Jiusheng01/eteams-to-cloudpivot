# 安装与迁移

[返回首页](../README.md) · [下载当前交付版 Skill](https://github.com/Jiusheng01/eteams-to-cloudpivot/blob/main/delivery/v3.0.0-alpha.5/eteams-to-cloudpivot-v3.0.0-alpha.5.zip?raw=true)

## 安装

下载 `eteams-to-cloudpivot-v3.0.0-alpha.5.zip`，解压后确认目录下可见 `SKILL.md`、`scripts/`、`assets/`。在 Codex 中使用时，把整个 `eteams-to-cloudpivot-v3` 目录放到本机的 Codex skills 目录；Windows 默认是 `%USERPROFILE%\.codex\skills\`。刷新 Skill 列表或重启会话后，可使用 `$eteams-to-cloudpivot-v3`。其他支持 `SKILL.md` 的代理可将整个目录安装到其技能目录；能执行 Python 3.11+ 的代理也可以直接调用下列脚本。

下载校验（Windows PowerShell）：

```powershell
Get-FileHash .\eteams-to-cloudpivot-v3.0.0-alpha.5.zip -Algorithm SHA256
```

对照[当前版本的 SHA-256](../delivery/v3.0.0-alpha.5/SHA256SUMS.txt)。

## 统一采集和整包解析

告诉代理「导出应用完整配置」时，Skill 使用统一采集器。已有浏览器下载的采集 JSON 时，直接交给 Skill 检查或转换。

```sh
python scripts/export_application.py prepare --out eteams-app-capture.js
python scripts/run.py "eteams-capture-<formId>.json" --out audit
```

也可给 `scripts/run.py` 传入 `applications.json` 或完整导出目录。详细步骤见 [统一应用导出](../skills/eteams-to-cloudpivot-v3/references/application-export.md)。

## 准备表单配置

- 优先使用完整的[新版 API JSON](../skills/eteams-to-cloudpivot-v3/references/new-form.md)或[老版 API JSON](../skills/eteams-to-cloudpivot-v3/references/old-form.md)，也接受历史 WEF。
- 老版目录应含 `preview.json` 和 `fields.json`，可另附 `templates.json`。同一表单只保留一份输入；有关联的表单一起传入。
- 云枢配置用于对照。需要更换目标基包时，先查看[基包说明](../skills/eteams-to-cloudpivot-v3/references/native-templates.md)。

## 生成候选应用 ZIP

在能看到 `SKILL.md` 的目录中运行。替换输入路径，并为每次运行指定一个尚不存在的输出目录：

```sh
python -X utf8 scripts/run.py "source.json" --mode strict --out "../cloudpivot-output-01"
```

- 如 `summary.json` 显示 `candidate`，在输出目录的 `result/packages/` 查找候选应用 ZIP，并核对同目录 `migration-report.json` 中的 `readback` 和 `pending`。
- 如显示 `blocked`，先读 `summary.json` 的 `reason`。有 `selection-review.json` 时，按源表实际配置核对选人模式或关联，再用 `--decisions reviewed.json` 与新输出目录重跑。
- 若输出目录已存在，程序会在迁移开始前停止；不要把旧目录里的摘要或 ZIP 当成本次交付。

导入云枢的是生成的候选应用 ZIP，不是首页下载的 Skill 安装包。导入前核对目标编码、查询列表和跨表绑定；工具不自动发布。
