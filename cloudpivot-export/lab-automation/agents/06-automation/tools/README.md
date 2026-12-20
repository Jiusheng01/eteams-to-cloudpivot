# Agent06 本地工具

所有工具只读本地文件，不导入网络库。

运行示例（使用 DSH 提供的 bundled Python）：
```
python experiment-runner.py self-test
python experiment-runner.py validate-plan ../01-controls/experiment-plan.json
python experiment-runner.py diff before.json after.json --expect-changed /meta/form/foo
python experiment-runner.py validate-zip ../../batch1-result/after-batch1.zip
```

无 apply 模式；任何平台写入需用户一次批量授权并由 Leader 另行实现。

