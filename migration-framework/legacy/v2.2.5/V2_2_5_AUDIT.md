# v2.2.5 旧版迁移框架审计（legacy）

- 审计时间：2026-12-18T15:59:46.523Z
- 源归档：`C:/Users/imac/Downloads/eteams-to-cloudpivot_v2.2.5.zip`
- 源归档 SHA-256：`c9b53333efb6abca2b0d9e6c64c746ac4a7c2612040bc5cd2091ae9f5bc1ecd8`；大小 257202 字节；mtime 2026-12-17T15:21:57+08:00
- 解压位置：`migration-framework/legacy/v2.2.5/eteams-to-cloudpivot/`（57 个文件，1324243 字节）
- 完整逐文件 SHA-256：`V2_2_5_FILE_MANIFEST.json`（每项 path/sha256/size/zipSha256/matchZipMember）；解压文件哈希与 ZIP 成员逐字节一致 = true
- 测试结果：`V2_2_5_TEST_RESULTS.json`；Python 日志：`V2_2_5_PYTHON_TEST_LOG.txt`；Node 原始日志：`_node_js_tests_raw.txt`。

## 1. 安全解压

- 只读打开源 zip，先做 CRC test；所有 57 个条目均在 `eteams-to-cloudpivot/` 前缀内，无绝对路径、无 `..`、无反斜杠、无符号链接；未发现加密条目。
- 仅写入独占写域 `migration-framework/legacy/v2.2.5/`；未修改 Downloads 源 zip，未覆盖任何原始证据。
- 内容模式扫描未发现 authorization/bearer/cookie/password/api_key/app_secret/access_token/refresh_token/client_secret/private_key 赋值或私钥块；`native_defaults.py` 含 1 处形似手机号的测试字面量（非凭据）。未输出/复制任何凭据。
- 解压后运行测试产生的 `__pycache__`/临时文件不纳入文件清单；清单 57 项与 zip 一一对应。
- 说明：早期直接运行 unittest 时，宿主机沙箱 ACL 令部分 tempfile 的 0o700 子目录（legacy/v2.2.5/_tmp 下）无法清理；它们只是测试临时目录、不是上游 zip 内容，也不在 57 文件清单内。最终运行通过 run_offline_tests.py 的 _tmp_run 并已清理；__pycache__ 已清理。

## 2. 测试数量与真实结果

环境：Python 3.12.14（`C:\Users\imac\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`）；Node v24.22.3（`C:/Users/imac/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/node/bin/node.exe`）；离线、无网络。

| 测试组 | 文件/方法 | 运行 | 通过 | 失败/错误 | 备注 |
| --- | ---: | ---: | ---: | ---: | --- |
| Python unittest（UTF-8 模式最终） | 15 文件 / 58 方法 | 58 | 58 | 0 | `-X utf8` / `PYTHONUTF8=1`；`allPassed=true`；15.075s |
| Python unittest（宿主默认 GBK） | 同上 | 58 | 56 | 2 errors | `read_text()` 未指定编码，GBK 解码 UTF-8 失败；非断言失败 |
| Node exporter mock 测试 | 4 文件 / 18 case | 18 | 18 | 0 | 4 个文件 exitCode 均为 0 |

- Python 静态 AST 定义测试方法数 = 58；unittest discover 实际发现并运行 = 58。没有把 58 当成无条件全绿：默认代码页下真实是 56/58 通过、2 errors。
- 最终 UTF-8 模式下 Python 58/58 + Node 18/18 = 76/76 个离线测试 case 通过（Node 的 18 是 4 个文件内测试输出自报的 mock case 数）。
- 默认 GBK 下 2 个 error：`test_new_api_pack.ApiPackTests.test_direct_json_zip`、`test_old_api_pack.OldApiPackTests.test_old_api_zip_and_strict_gate`，均为 `UnicodeDecodeError: 'gbk' codec...`。
- 宿主机沙箱把 `tempfile.mkdtemp()` 使用的 `os.mkdir(...,0o700)` 变成 confined token 不可写目录，前两次直接运行出现 PermissionError（不是产品断言失败）。最终用 `run_offline_tests.py` 在导入测试前忽略 `os.mkdir` 的 mode 参数（Windows 通常忽略该参数）；**未改任何上游测试源码**。
- 重要边界：以上只是 v2.2.5 自带离线 unittest / Node mock 测试结果。未导入云枢、未发布、未重导出、未做运行时验证；不能据此声称 import_verified / runtime_verified。

## 3. 文件 SHA-256 清单（57 文件）

| 相对路径 | 字节 | SHA-256 |
| --- | ---: | --- |
| `SKILL.md` | 8108 | `2c09218db48c64c21351ba57591119de31b9e5b1f723989cb266c0d3a29f2fed` |
| `agents/openai.yaml` | 414 | `3fc0ca5b2bab9977e8c65239f2ce98792e53ad25606d9daa2de73155007e7064` |
| `assets/cloudpivot_8.6.51/cloudpivot_form_config_v3.1.json` | 416965 | `98468805323bc05d0226fd354fba69a12e6c2beed6599e2127cd778e3f159a43` |
| `assets/cloudpivot_8.6.51/manifest.json` | 1407 | `028a9f4b342cdbeeb8f3fab9da6cc2a484ccfb32c128ec6656b6b09f0c119794` |
| `assets/cloudpivot_8.6.51/native_base_all_controls_8.6.51.zip` | 30253 | `1d25aeaff07df418a6a8f221054bf8920a01f6a054123e54d2bd8d0734bb0cb6` |
| `assets/cloudpivot_8.6.51/native_dropdown_8.6.51.zip` | 13591 | `a4ee032038f5abad209c9dd578b652f1d1b7b1af5018f3f13aa220b56badcbcd` |
| `assets/icon.svg` | 1738 | `8936b24f674a1250d999e2c2b5901374fb4240426f32bd1ae340c352a90d617d` |
| `references/acceptance-rules.md` | 4099 | `607a09893e5834958633a8593d3a54edd0c37de3d0f39588835e51cddc571344` |
| `references/chain-packaging.md` | 12399 | `0d5bf8324b4cdc03741a6b8edd0b2ebbc94dce13fcac13863105132606fc5910` |
| `references/cli.md` | 5959 | `efaabf26fe9b95c243d6bc9c92d7d50ff06ea28a1891d984ef8d2413c958d920` |
| `references/cloudpivot-form.md` | 5470 | `9960d79e4fbb1170a15b41cf2f34892048a8c3d226c17270621fe0919d0b9ff9` |
| `references/control-mapping.md` | 7661 | `eb2939fe209e5a317aaea8a8f4bd36625c19a61ac336fe8ace5175d54d34ab86` |
| `references/layout-mapping.md` | 3776 | `fd1d428f980b9a6f0649c228ace9ea5ddf15f22282aaa6c96a77851aa749e10a` |
| `references/native-templates.md` | 4013 | `c04ddc68d3467f356c2e64fc6bb8a252ff7604712c2fbbe10252ac4d7cef4db2` |
| `references/new-form.md` | 4902 | `87c43069b7f7b41d86909ffde94abed694d51d87c46cbd2c25071eeec07078d9` |
| `references/old-form.md` | 5946 | `29359085fa13520ad895a48cad76b72ac23084370947278e5ca540732c6f147d` |
| `schemas/cloudpivot-control-schema-8.6.51.json` | 176752 | `4bebe75bc6e10e45e310947bda47d9124188a9240c645b59567c8ee9e2360c1a` |
| `schemas/control-mapping.json` | 36189 | `4f63279bb00940936eaf7243a29fb418d178234d6cc3d19b52e1db4065d47352` |
| `schemas/control_catalog.json` | 11605 | `d77ae948ca4c63213b43f0f8700925e3c5f256ce0e28057a457fe5655a719da3` |
| `schemas/control_defaults.json` | 37536 | `fc6f20fe0bb96064cce44786edd4b26e8b4664c522717418961f2a8446d77f09` |
| `schemas/control_schemas.json` | 176752 | `4bebe75bc6e10e45e310947bda47d9124188a9240c645b59567c8ee9e2360c1a` |
| `scripts/cloudpivot_form.py` | 8465 | `7ea27f5c0b23a1bdfbaad6e7e88952f7b5b7d8a6d5c9a8fad87efa2c4a8434d7` |
| `scripts/export_cloudpivot_form.js` | 117510 | `582282d50fd1990c99fa83b46f00d15c9929235a355fdb23601b85210c3b571f` |
| `scripts/export_old_form.js` | 17401 | `540d42ab96302e97682bc8b9ab0a85e29e99c370a306ce64541c3b8290b140c4` |
| `scripts/field_codes.py` | 3099 | `8284bd7da0f96b3044e0cac042e6cb065e426c090f5f879d34eb8bc4c38bab05` |
| `scripts/forms.py` | 16565 | `13894f3d5337f44ea599528f60ed2e3f1bb163c62d1635d5baf76dfcb7a6a907` |
| `scripts/layout.py` | 4851 | `c617e6a3ffef57885ccc246c8e5485e52eaab96cbf35e239656cbf8a9c77134a` |
| `scripts/migrate.py` | 8406 | `6e5f99e47032657c3d4af75f245aa48b31de04cdbc97dcb6025d1b7d098ea23b` |
| `scripts/migration_rules.py` | 5399 | `9a76c0deb2b4a401a68b3617c50d8092a40e4aed1a3cc2ac9ccd2284da93f699` |
| `scripts/native_defaults.py` | 3841 | `c7d6e1c694a8e9ea82dcf4ea7b085ae6cae686b68eab751bbd38a4d57020aa4e` |
| `scripts/new_form.py` | 4455 | `9584508a1832685c043d22d10c2325b4115ed5d5df0e2c7c70658fa120460f78` |
| `scripts/old_api_pack.py` | 5780 | `6b54feb8098365efe53c136157fbdae4ac4232c38f6197e7d465b2c86362c1b4` |
| `scripts/old_form.py` | 9503 | `1f0a91937bbcdf18e7c138cbe93ad43bb32dde6b5c7fd90f64227b0360150bcb` |
| `scripts/pack_chain.py` | 54430 | `dca63cb843fc6b39e3b33a3b527973760cd3e89bf2a6f61e8906190e536bcb39` |
| `scripts/preflight.py` | 8927 | `ba2f47ec58a4a7429a4012a2ec0504b843af25633f3219de14c66f0deb49543a` |
| `scripts/route_inputs.py` | 4181 | `627c43025bd849ce7649d2faa31a52ab5274a516a9ac436e30928236fa2ef481` |
| `scripts/validate_migration.py` | 4676 | `5a8e1e3c7a19767a2cb7e0eb0f74226db01329d45c96d222aa9367125699f116` |
| `scripts/wef_subtables.py` | 12059 | `964671bc2b6c7b4d290f846acbd9ce225979597c57e5e00146f2af323d4a7cfc` |
| `tests/test_builtin_base.py` | 937 | `76b9352cce25becaae51346b26d2f4822117bfc6b4c6941e019e97a577f54a24` |
| `tests/test_choice_identity.py` | 903 | `99b94c04fd437e1a0da26b4f3bb25cace86b0e5184aa4c1d5f0c787c09be2161` |
| `tests/test_cloudpivot_form.py` | 2781 | `a7405bc573b13f405f75de6dc0f25627dea7223c9cc1dbfdb7f58b2fe3f04eec` |
| `tests/test_export_business_form.js` | 3825 | `1d5b84db9e7c424c63d993dc01206db1062d21c0a7e356577395745985615461` |
| `tests/test_export_cloudpivot_form.js` | 2276 | `b6bdb790142652fe7ccf251f11e6cd8262ba7b6d28a1941bd69269b14810bc19` |
| `tests/test_export_new_form.js` | 5074 | `28b4fa183c527ef2c62c142df5392aca51de11e7e254cdc7b99191cba3f615ba` |
| `tests/test_export_old_form.js` | 3898 | `ed64bdc823c125b57bf1aad5b11a0dd6246faa635686fada580cdda8a790a6f9` |
| `tests/test_field_codes.py` | 2900 | `8f826d1a1411649b79882651bdc60e6a2ca4fcbfae3ac6f076e327ca337c0232` |
| `tests/test_field_help.py` | 1487 | `bbda95114fab4655ba810465c2fcc28ec3fb30495571060131abb6052ff93804` |
| `tests/test_layout_mapping.py` | 3276 | `bdc3e1408e164c7648fa551a67310cfc7b53b3a39531514883888842b4c39809` |
| `tests/test_migrate_cli.py` | 4235 | `fafa42b98d76910066c3e673728c1d5918383ca84f7361f82e7d809b0c5cb14a` |
| `tests/test_migration.py` | 14285 | `507a85f60f398b2496bb10370bd9a87547de0aaf2e914416babc637ee7550f83` |
| `tests/test_native_dropdown.py` | 3985 | `fd7bc743ec635b273868edf18d1e83bacea71a205c97722c392cc42b9a9ea257` |
| `tests/test_new_api_pack.py` | 3291 | `a36da23a9f8615d1f19435d672e24f72fc4efbe2f29b5387fc74f569f6215708` |
| `tests/test_new_form.py` | 2504 | `a95df97e112284aed6e2d43bd172f310caaa4110b5dc7115dcfe92274861b4e9` |
| `tests/test_old_api_pack.py` | 4499 | `0d73d27c2bcb0acc434d7535559577f41b8f84054b95d83d9317bff4cabe4071` |
| `tests/test_old_form.py` | 3396 | `3932ff0083c4f0c89d849a69b9a79d90e15c8a8facdaaf5de5198b7208ae8004` |
| `tests/test_route_inputs.py` | 3085 | `0604c72532b4da321e6ce02ff617e5c558c3c3247ea030f1a21ccb2f84e73beb` |
| `tests/test_selection_modes.py` | 2523 | `fc075fda141980ac23015e748e2ce3459851563ef2d4922eac4214a55d960128` |

## 4. 测试命令与复现

```
cd migration-framework/legacy/v2.2.5
$env:PYTHONUTF8='1'
C:/Users/imac/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe -X utf8 run_offline_tests.py
cd eteams-to-cloudpivot
node tests/test_export_business_form.js  # 以及另外 3 个 test_export_*.js
```

## 5. 已知限制/未验证

- v2.2.5 文档自述：本地读回通过不代表平台验证通过；导入/发布/运行时需隔离测试环境授权后验证。
- 本审计没有对 57 个文件做业务正确性的逐行审查，只做哈希/安全/离线测试实际运行。
- 7z 对照/资产清单见 `migration-framework/research/ASSET_INVENTORY.json`；v2.2.5 本体不在主清单中（migration-framework 为本次审计自身写域，不参与旧资产盘点）。