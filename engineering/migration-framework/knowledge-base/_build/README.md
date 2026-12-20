# _build — reproducible builders

这些脚本只读取工作区只读证据并写 migration-framework/knowledge-base/。

运行顺序（bundled python）:
1. build_features.py
2. build_indexes.py
3. build_remaining.py
4. build_docs.py
5. validate_kb.py

kb_common.py 提供 ROOT/KB 路径与证据路径存在性校验；kb_caps.py 是 65 条 capability feature 的输入定义。
