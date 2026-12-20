# e-teams → 云枢表单迁移工具

将泛微 e-teams 的**表单配置**转换为奥哲云枢 **8.6.51** 原生应用候选包。在本地先检查控件、布局、子表和跨表依赖，再决定是否出包。它不是业务数据搬家工具，也不会登录云枢或自动发布应用。

**[下载 Skill v3.0.0-alpha.4](https://github.com/Jiusheng01/eteams-to-cloudpivot/blob/main/delivery/v3.0.0-alpha.4/eteams-to-cloudpivot-v3.0.0-alpha.4.zip?raw=true)** · [安装与使用](docs/usage.md) · [版本记录与 SHA-256](CHANGELOG.md) · [文档导航](docs/README.md)

> **不要把两个 ZIP 弄反。** 上面下载的是装在电脑上的工具，**不能导入云枢**。用工具处理表单并通过出包检查后得到的才是云枢候选应用 ZIP；候选不等于已经通过平台验收。

## 第一次使用：先检查示例，不出包

需要 Python 3.11+；这一步不需要第三方 Python 包、平台账号或 Codex。从**仓库根目录**执行：

```sh
cd skills/eteams-to-cloudpivot-v3
python -X utf8 scripts/run.py examples/old.json examples/new.json --mode inspect --out ../../../cloudpivot-review-01
```

用下载包时，解压后进入能看到 `SKILL.md` 的目录，只运行第二条，并把 `--out` 换成自己有权限的**新目录**。输出目录不能已存在。从源码按上例执行时，输出在仓库旁边的 `cloudpivot-review-01/`。

打开输出中的 `summary.json`：示例预期为 `status: inspected`。表示本地检查完成，**没有生成可导入包**；待复核项见 `result/audit/migration-report.json`。[更多模式与常见阻断](docs/usage.md)

## 输入、输出与边界

| 环节 | 工具处理什么 | 要另外确认什么 |
| --- | --- | --- |
| 读取 | 新旧版 API JSON、老版表单目录、历史 WEF；同次传入相关表单以检查依赖 | 同一源表不要重复传；缺失的目标模型、客户字段单多选不能靠猜 |
| 检查 | 字段、选项、布局、子表与跨表引用；`plan` 看依赖，`inspect` 看差异 | 手机端布局、人员语义、币种与精度要对照源表 |
| 出包 | `strict` 遇到待处理差异会阻断；`draft` 仅供明确的测试场景 | 本地读回成功不证明平台可导入，也不证明线上业务行为正确 |
| 不在范围 | 审批流程、组织权限、历史记录不由此 Skill 自动迁移 | 独立测试应用的实际导入、发布与端到端业务需另行授权和验收 |

**本版本已验证到哪一步？** 版本记录中有 5 份人事表单本地打包读回，其中 1 份导入独立测试应用并对照了 Web 和移动端设计器。该测试应用未发布；不能据此认定 5 份都能导入或审批、签名、金额和手机运行都已通过。[查看证据与未覆盖项](docs/verification.md)

## 仓库怎么找

| 目录 | 用途 |
| --- | --- |
| [`skills/eteams-to-cloudpivot-v3/`](skills/eteams-to-cloudpivot-v3/SKILL.md) | **可独立运行的 Skill**：CLI、合成示例、映射、原生模板及测试 |
| [`delivery/`](delivery/v3.0.0-alpha.4/) | 与版本对应的 **Skill 安装包**，不是客户表单或生成的云枢应用包 |
| [`docs/`](docs/README.md) | 安装、结果判读、验收范围、开发维护 |
| [`engineering/`](engineering/README.md) | 框架、导出工具和研究工程；普通使用者不需要安装整套工程 |

[提交映射差异](https://github.com/Jiusheng01/eteams-to-cloudpivot/issues/new?template=mapping-difference.md) · [参与维护](CONTRIBUTING.md) · [整理前归档](https://github.com/Jiusheng01/eteams-to-cloudpivot/tree/archive/pre-cleanup-alpha4)
