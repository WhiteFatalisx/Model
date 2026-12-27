# 原模型选择核验

在转 GLB 前，明确指定所选物种、变体、原始主体文件。不能从整个怪物目录递归取首个模型文件。独立断尾、痕迹、破坏数据和部件需要另外核实真实用途。预检不替代正式的 GLB 移动端验证，也不保证动作、物理或材质等价。

    python source_primary_guard.py --root unpacked --main chunk/em/em026/00/mod/em026_00.mod3 --identity em026_00 --game world

转换完毕再核验：

    python source_primary_guard.py --root unpacked --main chunk/em/em026/00/mod/em026_00.mod3 --identity em026_00 --game world --glb translated.glb

Rise / Wilds 的源骨骼数应通过已核验源解析器提供 --expected-skin-joints，不能根据待审核GLB自报数值推断。确有共用动作时以 --allow-shared-motion 明确声明已核验的来源 EM。当前入口针对明确的 EM 编号主体；非 EM 来源身份须另核验；多调色板用实际唯一关节并集与源骨数对照，每个 palette 最大 256；保留原生八权重，第二组必须完整配对，禁止第三组和 COLOR_1。主体预检仅校验结构，权重数值与总和由完整资产验证器检查。任何 REJECT 禁止发布，不自动更改文件。

## MH-studio 推荐操作

源模型下拉虽显示具体 mod3，实际源码只提交父目录，后端随后又扫描目录与一层子目录，选择首个 .mod3。因此原模型文件夹必须明确选 `chunk/em/em026/00/mod` 或 `chunk/em/em027/00/mod`，不要选择 `trace/mod`。主体文件示例：`chunk/em/em026/00/mod/em026_00.mod3`、`chunk/em/em027/00/mod/em027_00.mod3`。解包根目录不同则按真实相对层级填写，不凭文件名猜。按下“检测”，必须看到主模型名（如 em026_00，而非 em026_00_tr00）；预览原模型，确认真实主体、骨骼、材料。转换用新的输出文件名。

动画平滑设置为 0、保留缩放。注意工坊转换器另有默认循环尾部调整，不能仅凭UI配置保证原始轨完全不变；保留原文件和真实事件数据。世界原版眼皮保留真实部件，不猜眨眼时间。

本防护工具独立编写，仅依据已核验的源格式和实际错误样本，不调用或复制 MH-studio 实现。
