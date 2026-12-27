# 模型源参数接入工具

推荐在本地使用独立项目 [MH-studio](https://github.com/OLYJNO/MH-studio) 进行解包和 GLB 转换；仅处理有权使用、转换及分发的资源。请先参阅上游的操作说明和许可。此目录是 Valstrax 独立的本地源参数保全及投稿检查工具，不内嵌 MH-studio 的代码、程序、界面或游戏资源，也不联网。

- [原模型选择核验](PRIMARY_MODEL_GUARD.md)：避免工具自动选错痕迹、断尾、破坏部件或其他模型。
- [源参数保全与导入流程](SOURCE_INTAKE.md)：初检、完整源文件复核、GLB 来源追溯、公开摘要生成。
- [上游转换参考及注意事项](UPSTREAM_REFERENCE.md)：源参数、原动作、物理、材质的保留及已知近似限制。
- [公开摘要 Schema](conversion-trace.schema.json)：只用于明确可发布、经审查的摘要。
- `source_intake.py`：本地文件清单、校验及追溯；`realtime_controls.py`：私有可编辑能力清单，不启动任何运行时功能。

从本目录运行 `python -m unittest -v test_intake.py test_primary_guard.py` 执行本地测试。实际 GLB 仍须通过 [资源投稿验证器](../../monster-models/validate_submission.py) 和 [移动端资源规范](../../monster-models/CONTRIBUTING.md)，不得以此处源库存替代资产验证。原始 ZIP、全部私有报告、未经授权的资源和任何凭据不提交到公开仓库。

原生八权重保留：主体预检允许完整第二组，实际数据、权重总和及辅助链正权重集合另由完整模型和权重审计校验器检查，参见 [防复发规范](../../docs/REGRESSION_RULES.md)。
