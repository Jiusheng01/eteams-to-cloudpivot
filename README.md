# 泛微 e-teams → 云枢

将泛微表单配置转换成云枢 8.6.51 原生应用候选包。先检查字段、布局、子表和关联依赖，再决定是否打包。转换在本地完成。

**[下载 Skill v3.0.0-alpha.4](delivery/v3.0.0-alpha.4/eteams-to-cloudpivot-v3.0.0-alpha.4.zip)** · [使用说明](skills/eteams-to-cloudpivot-v3/SKILL.md) · [验收范围](docs/verification.md) · [版本记录](CHANGELOG.md)

## 用两个示例试跑

需要 Python 3.11 或更高版本。无需安装第三方依赖。使用源码时从仓库根目录执行，使用安装包时解压后直接进入同名技能目录，从第二行开始。

```sh
cd skills/eteams-to-cloudpivot-v3
python -X utf8 scripts/run.py examples/old.json examples/new.json --out review
```

打开 `review/summary.json`，检查 `status` 是否为 `inspected`。这一步只做检查。每次运行使用新目录，以免覆盖已有结果。

| 你想做什么 | 从哪里开始 |
| --- | --- |
| 安装到 Codex，处理自己的表单 | [安装与迁移](docs/usage.md) |
| 查看字段映射和差异 | [控件映射](skills/eteams-to-cloudpivot-v3/references/control-mapping.md) |
| 测试或修改 Skill | [开发与测试](docs/development.md) |
| 研究导出、转换和平台能力 | [工程目录](engineering/README.md) |

## 当前能验证到哪一步

5 张人事表单通过本地转换和读回，其中 1 张在云枢完成独立导入及双端设计器对照。应用仍未发布。实际审批、角色权限、金额计算、签名保存和手机运行需要另行验收。

请勿提交登录会话、原始业务导出、运行目录或包含企业配置的候选 ZIP。历史实验与原始目录结构可在[整理前归档](https://github.com/Jiusheng01/eteams-to-cloudpivot/tree/archive/pre-cleanup-alpha4)查阅。
