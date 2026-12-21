# 版本记录

[返回首页](README.md) · [整理前完整快照](https://github.com/Jiusheng01/eteams-to-cloudpivot/tree/archive/pre-cleanup-alpha4)

## 3.0.0-alpha.5

- Skill 可按应用完整配置导出，并直接读取统一采集 JSON、应用清单和导出目录。
- 转换继续使用已有表单适配器。摘要记录关联流程数及缺失表单。
- 独立安装包包含采集与转换入口。查看 [安装包](delivery/v3.0.0-alpha.5/eteams-to-cloudpivot-v3.0.0-alpha.5.zip) 和 [校验值](delivery/v3.0.0-alpha.5/SHA256SUMS.txt)。

## [3.0.0-alpha.4](https://github.com/Jiusheng01/eteams-to-cloudpivot/commit/7a4a38739e332f224963b4000d68899b3b8ccc05)

根据泛微旧版设计器的实际配置解析人员与部门的单多选选项。新增选择模式冲突测试。

[安装包](delivery/v3.0.0-alpha.4/eteams-to-cloudpivot-v3.0.0-alpha.4.zip) 的 SHA-256 为 `ec38c642e2cdde7409a2ad6ea2a83a486520f4975922c604583bf03fc322b76b`。

## [3.0.0-alpha.3](https://github.com/Jiusheng01/eteams-to-cloudpivot/commit/1d279705aa463cef37a11ccc9db42226c1d93ddb)

子表编码同时使用目标应用编码和源表标识，解决同一表单并列导入时的编码冲突。

## [3.0.0-alpha.2](https://github.com/Jiusheng01/eteams-to-cloudpivot/commit/47e2abc6b12a58d3d1072e4f93848b06481fdfb3)

修复手写签名、电话与部门控件降级，补充主表和子表币种，移除移动端显示的 HTML 包装标签。

## [3.0.0-alpha.1](https://github.com/Jiusheng01/eteams-to-cloudpivot/commit/3aef930127d07ca3fb09d730517452a9fb023bbd)

整合表单转换与布局编译，提供独立运行入口、合成示例及权限快照筛查。
