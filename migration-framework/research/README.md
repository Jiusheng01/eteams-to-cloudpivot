# migration-framework/research — v3 接管资产审计（权威入口）

- `ASSET_INVENTORY.json` — 唯一可信资产入口（2631 条文件记录，含 path/sha256/size/mtime/category/version/trustLevel/notes/duplicateGroup + archiveAnalysis）。
- `ASSET_INVENTORY.md` — 派生摘要。
- `EXISTING_CAPABILITY_AUDIT.md` — 历史声称核对与局限（Batch1 39/39 仅草稿保存/导出；52 计划未执行；源端口径）。
- `RESEARCH_GAPS.json` — 20 条 P0–P3 缺口（P0=3, P1=7, P2=6, P3=4），逐条引用证据路径/哈希。
- `REGRESSION_TEST_RESULTS.txt` — legacy 审计回归测试输出。

生成器：`../tools/audit_assets.py`；回归测试：`../tests/regression/legacy_audit_regression_test.py`。
v2.2.5 旧版源码解压与测试审计：`../legacy/v2.2.5/V2_2_5_AUDIT.md`。

`_work/` 是临时脚本与 py7zr 解析依赖（不在资产清单内，不是可信入口）。
