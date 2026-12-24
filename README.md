# Valstrax Model

Valstrax 的模型资源、动作与场景数据仓库。目录描述资源的身份、依赖、版本及校验信息；模型和贴图等二进制资源存放在 GitHub Releases 中。

[用户使用手册](docs/USER_GUIDE.md) · [资源接入规范](monster-models/CONTRIBUTING.md)

## 应用版本

软件发布由独立仓库 [WhiteFatalisx/Valstrax](https://github.com/WhiteFatalisx/Valstrax) 管理，根目录 [update.json](https://github.com/WhiteFatalisx/Valstrax/blob/main/update.json) 与 [正式 APK Releases](https://github.com/WhiteFatalisx/Valstrax/releases) 独立于模型目录。版本清单保留历史更新；APK 附件采用 `vYY.MM.DD.N/Valstrax-YY.MM.DD.N.apk` 命名。旧软件更新渠道仅用于迁移兼容；后续软件更新由独立 Valstrax 仓库提供。Model 仅维护模型资源。

## 目录

| 路径 | 内容 |
|---|---|
| [monster-models/](monster-models/) | 模型目录、EM 分组、资源协议及校验器 |
| [community-actions/](community-actions/) | 社区动作、按完整模型编号分类的动作文件及导出工具 |
| [community-scenes/](community-scenes/) | 社区场景目录、场景协议及示例 |
| [docs/](docs/) | 贡献指南、格式约定、材质、动画、物理及验收说明 |
| [tools/catalog/](tools/catalog/) | 目录拆分、组装、校验及兼容文件生成 |
| [tools/source-intake/](tools/source-intake/) | 离线源参数保全、导出追溯与公开摘要校验 |

模型信息和功能分别存放于 catalog/info/ 与 catalog/features/，是作者维护入口；v2/v1 索引、旧完整组和兼容目录均为生成文件。模型数据以真实 EM 编号组织。亚种、变种及关联形态保存在同一族文件；原始模型身份仍用于动作与资源缓存，不因展示编号变化而改变。

## 参与维护

先阅读 [贡献规范](docs/CONTRIBUTING.md) 与 [资源接入规范](monster-models/CONTRIBUTING.md)。修改目录后运行 [目录校验工具](tools/catalog/README.md)，将组文件、索引和旧客户端兼容文件在同一次提交中更新。

本地解包与 GLB 转换推荐参阅 [MH-studio](https://github.com/OLYJNO/MH-studio)；先保存完整源文件并按 [源参数保全流程](tools/source-intake/SOURCE_INTAKE.md) 核验，避免误删原骨骼、动作轨、材质及物理参数。

只提交有权使用和分发的资源。提交时保留来源、许可、实际资产 SHA-256 与验证结果。仓库不存放账号凭据、个人配置或临时转储。
