# 工具

[catalog/](catalog/) 提供模型目录生成与一致性校验。为兼容现有脚本，模型资产校验器仍位于 monster-models/，动作校验和导出器仍位于 community-actions/；不迁移这些已公开命令路径。

[rendering/](rendering/) 保存作者使用的着色器源文件；对应 Android 内置材质包由应用构建管理。

[source-intake/](source-intake/) 提供独立的本地源文件保全、转换追溯和投稿摘要工具；解包与转换推荐参阅外部 [MH-studio](https://github.com/OLYJNO/MH-studio)，不包含上游程序或游戏资源。

提交前参见 [贡献流程](../docs/CONTRIBUTING.md)、[自动化工作指引](../monster-models/CONTRIBUTING_AI.md) 与 [验收规范](../docs/VALIDATION.md)。

- [动作拆分 V2 工具](motion-split/README.md)：快速底模、VSM1、眨眼、固定主体显隐和原参数物理的独立校验与绑定。
