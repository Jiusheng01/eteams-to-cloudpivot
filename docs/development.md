# 开发与测试

[返回首页](../README.md) · [工程目录](../engineering/README.md)

日常维护以 [skills/eteams-to-cloudpivot-v3](../skills/eteams-to-cloudpivot-v3/) 为准。这个目录可以单独复制和打包。

| 模块 | 职责 |
| --- | --- |
| [run.py](../skills/eteams-to-cloudpivot-v3/scripts/run.py) | 读入配置、生成清单和摘要，默认只检查 |
| [bridge.py](../skills/eteams-to-cloudpivot-v3/scripts/bridge.py) 与 [layouts](../skills/eteams-to-cloudpivot-v3/scripts/layouts/) | 按字段 ID 对接旧版表单与 24 栅格布局 |
| [pack_chain.py](../skills/eteams-to-cloudpivot-v3/scripts/pack_chain.py) | 原生控件映射、候选包生成与读回 |
| [permission_audit.py](../skills/eteams-to-cloudpivot-v3/scripts/permission_audit.py) | 离线筛查权限快照，不修改权限 |

## 在仓库根目录运行

```sh
cd skills/eteams-to-cloudpivot-v3
python -X utf8 -m unittest discover -s tests
node tests/test_export_business_form.js
node tests/test_export_cloudpivot_form.js
node tests/test_export_new_form.js
node tests/test_export_old_form.js
```

Node.js 仅用于这些导出器测试。布局改动要检查子表列、重复标题和移动端显示，新增控件映射要同时测试缺失原生样本的情况。

## 发布检查

1. 同步 SKILL.md、scripts/migrate.py 和根目录变更记录的版本号。
2. 从仓库根目录运行 `python engineering/eteams-app-export/package_skill.py --out <安装包路径>`。打包器同时收录原生模板和独立运行所需的统一采集器。
3. 在新目录解压并跑首页示例与测试。核对无误后更新首页下载链接和校验值，首页只展示当前安装包。
