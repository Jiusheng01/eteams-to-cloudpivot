# 安装与迁移

[返回首页](../README.md) · [技能说明](../skills/eteams-to-cloudpivot-v3/SKILL.md)

## 安装

下载首页的 ZIP，解压后把整个 `eteams-to-cloudpivot-v3` 目录放到 Codex 的 skills 目录。Windows 默认位置为 `%USERPROFILE%\.codex\skills\`。确认技能目录下直接可见 `SKILL.md`、`scripts` 和 `assets`。也可以只解压并运行命令行。

在 Codex 中可以这样提出请求。

> 使用 $eteams-to-cloudpivot-v3 检查我提供的泛微表单，列出字段、跨表依赖和缺失映射。先不要生成应用包。

## 选择输入

- 优先使用完整的[新版 API JSON](../skills/eteams-to-cloudpivot-v3/references/new-form.md) 或[老版 API JSON](../skills/eteams-to-cloudpivot-v3/references/old-form.md)。历史 WEF 也可以用于转换。
- 老版目录输入应含 `preview.json` 和 `fields.json`，可另附 `templates.json`。多表一次传入，每个源表仅选一个版本。
- 云枢配置用于对照。原生样本与补充方式见[基包说明](../skills/eteams-to-cloudpivot-v3/references/native-templates.md)。

## 从计划到候选包

在技能目录中执行。把示例文件替换为实际源文件路径，输出位置选在仓库外。

```sh
python -X utf8 scripts/run.py source.json --mode plan --out ../plan-run
python -X utf8 scripts/run.py source.json --mode inspect --out ../audit-run
python -X utf8 scripts/run.py source.json --mode strict --out ../strict-run
```

| 模式 | 结果 |
| --- | --- |
| `plan` | 清单和依赖顺序，查看 inventory.json 与 plan.json |
| `inspect` | 默认模式，查看 result/audit/migration-report.json 的 pending 和 layoutAudit |
| `strict` | 待处理差异会阻断出包，退出码 2 时先读 summary.json |
| `draft` | 仅用于明确的测试需求。存在差异也可能生成候选 ZIP，硬性错误仍会阻断 |

出现 `selection-review.json` 时复制该文件，按已核对的客户字段配置将 mode 填为 single 或 multi，再加 `--decisions reviewed.json` 重跑。不要猜测客户绑定或可见范围。

出包后核对 `result/packages/migration-report.json` 中每个输出的 readback。首次导入使用独立应用编码；并列导入或自定义编码请查阅[兼容 CLI](../skills/eteams-to-cloudpivot-v3/references/cli.md)，明确指定模式。完成[验收](verification.md)前保持测试应用未发布。
