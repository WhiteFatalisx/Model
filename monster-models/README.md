# 模型目录

[用户使用手册](../docs/USER_GUIDE.md) · [完整资源接入规范](CONTRIBUTING.md) · [目录生成与校验](../tools/catalog/README.md)

本地解包及 GLB 转换推荐使用 [MH-studio](https://github.com/OLYJNO/MH-studio)。转换前先执行 [源参数保全流程](../tools/source-intake/SOURCE_INTAKE.md)，保留原始文件、真实模型身份、动作及功能参数；投稿仍须通过完整资产验证。

## 作者维护入口

- [catalog/info/](catalog/info/)：按 EM 的真实模型身份、显示信息和基础资产下载字段。
- [catalog/features/](catalog/features/)：与 info 精确对应的模型功能、换装、附件及原始动画等配置。

信息分区的 `title` 为游戏中文名，`detail` 为中文学名译名（例：黑龙 → 米拉波雷亚斯）；优先参考[萌娘百科怪物条目](https://moegirl.uk/index.php?title=%E6%80%AA%E7%89%A9%E7%8C%8E%E4%BA%BA%E7%B3%BB%E5%88%97%2F%E6%80%AA%E7%89%A9%E9%80%9F%E6%9F%A5%E8%A1%A8&variant=zh-cn)，无可靠译名不修改已有内容。不得在名称字段填写资源参数。

## 生成文件（请勿人工编辑）

- [catalog/index-v2.json](catalog/index-v2.json)：新版双分区轻量索引。
- [catalog/index.json](catalog/index.json)、[catalog/groups/](catalog/groups/)：兼容 v1 完整 EM 组。
- [catalog.json](catalog.json)：兼容旧客户端完整目录。

[自动化工作指引](CONTRIBUTING_AI.md) 规定收件、转换、校验与发布步骤；字段以完整资源接入规范为准。

独立目录：[随从](companions/README.md) · [背景音乐](music/README.md) · [快速底模与分离动作](../docs/rendering/MOTION_SPLIT.md)。

[全部技术文档](../docs/)。
