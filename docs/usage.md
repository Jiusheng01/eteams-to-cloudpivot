# 安装与迁移

[返回首页](../README.md) · [技能说明](../skills/eteams-to-cloudpivot-v3/SKILL.md)

## 安装

下载首页的 ZIP，解压后把整个 `eteams-to-cloudpivot-v3` 目录放到 Codex 的 skills 目录。Windows 默认位置为 `%USERPROFILE%\.codex\skills\`。确认技能目录下直接可见 `SKILL.md`、`scripts` 和 `assets`。也可以只解压并运行命令行。

在 Codex 中可以这样提出请求。

> 使用 $eteams-to-cloudpivot-v3 检查我提供的泛微表单，列出字段、跨表依赖和缺失映射。先不要生成应用包。

**下载后先确认文件。** 解压工具 ZIP 后应有 `SKILL.md`；候选应用 ZIP 是运行后的输出，两者用途不同。校验下载包时可在 Windows PowerShell 执行以下命令，与[版本记录](../CHANGELOG.md)中的 SHA-256 对照：

```powershell
Get-FileHash .\eteams-to-cloudpivot-v3.0.0-alpha.4.zip -Algorithm SHA256
```

## 选择输入

- 优先使用完整的[新版 API JSON](../skills/eteams-to-cloudpivot-v3/references/new-form.md) 或[老版 API JSON](../skills/eteams-to-cloudpivot-v3/references/old-form.md)。历史 WEF 也可以用于转换。
- 老版目录输入应含 `preview.json` 和 `fields.json`，可另附 `templates.json`。多表一次传入，每个源表仅选一个版本。
- 云枢配置用于对照。原生样本与补充方式见[基包说明](../skills/eteams-to-cloudpivot-v3/references/native-templates.md)。

## 从计划到候选包

下面示范从**源码仓库的技能目录**运行，输出建在仓库旁边。将 `source.json` 换成获准使用的源表单配置；若从独立解压包运行，换为自己的受控输出位置。每次换一个尚不存在的目录。

```sh
python -X utf8 scripts/run.py source.json --mode plan --out ../../../cloudpivot-plan-01
python -X utf8 scripts/run.py source.json --mode inspect --out ../../../cloudpivot-audit-01
python -X utf8 scripts/run.py source.json --mode strict --out ../../../cloudpivot-strict-01
```

| 模式 | 结果 |
| --- | --- |
| `plan` | 清单和依赖顺序，查看 inventory.json 与 plan.json |
| `inspect` | 默认模式，查看 result/audit/migration-report.json 的 pending 和 layoutAudit |
| `strict` | 待处理差异会阻断出包，退出码 2 时先读 summary.json |
| `draft` | 仅用于明确的测试需求。存在差异也可能生成候选 ZIP，硬性错误仍会阻断 |

出现 `selection-review.json` 时复制该文件，按已核对的客户字段配置将 mode 填为 single 或 multi，再加 `--decisions reviewed.json` 重跑。不要猜测客户绑定或可见范围。

出包后核对 `result/packages/migration-report.json` 中每个输出的 readback。首次导入使用独立应用编码；并列导入或自定义编码请查阅[兼容 CLI](../skills/eteams-to-cloudpivot-v3/references/cli.md)，明确指定模式。完成[验收](verification.md)前保持测试应用未发布。

## 结果判读

| `summary.json` 的状态 | 表示什么 | 接下来怎么做 |
| --- | --- | --- |
| `planned` | 只生成清单和计划 | 看 `inventory.json` 与 `plan.json`，确认外部依赖是否齐全 |
| `inspected` | 已执行本地检查，未生成候选安装包 | 看审计报告的 `pending`、`layoutAudit`；不要拿审计目录当 ZIP |
| `blocked` | 本次未正常完成 | 先读 `reason`；如有 `selection-review.json`，按源配置核对后用新目录重跑。不要交付失败运行的残留文件 |
| `candidate` | 生成了候选结果 | 读 `result/packages/migration-report.json` 中每个输出的 `readback` 和 `pending`；草稿不等于严格验收通过 |

若指定的输出目录已存在，程序会在创建工作区时停止，此时不会写入新的 `summary.json`，不要把旧目录里的摘要误认成本次结果。以上状态描述的都是本地操作，不是云枢发布状态。
