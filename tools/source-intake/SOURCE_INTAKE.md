# 模型源参数保全与导入流程

适用于 World、Rise/Sunbreak、Wilds 的 Valstrax 模型投稿。只在本地运行，不安装 MH-studio，不联网，不启动游戏，不修改原始文件。

## 使用方法

Python 3.11 或更新版本。在仓库根目录进入 `tools/source-intake/`（`cd tools/source-intake`）。以下路径均为示例，先由 [MH-studio](https://github.com/OLYJNO/MH-studio) 或其他有权使用的独立工具本地解包，将源文件保存为独立 ZIP 或目录；请遵循各工具的许可与说明。

    # 初次接收：文件、物理、材质、动作和事件清单
    python source_intake.py scan 原始源.zip source.private.json --game world --model em026
    # ZIP 解包：明确选择目标，输出必须不存在
    python source_intake.py scan 原始源.zip staged.private.json --game world --model em026 --prefix em026 --extract-to working-source
    # 重新核验
    python source_intake.py verify 原始源.zip source.private.json
    # 转换成 GLB 后追溯源身份
    python source_intake.py audit-glb source.private.json converted.glb glb-trace.private.json
    # 根据实际参数生成私有可编辑能力清单，不启用任何控件
    python realtime_controls.py source.private.json converted.glb realtime.private.json --source-main em026/00/mod/em026_00.mod3 --physics-profile validated-physics.json
    # 公开摘要：所有策略由转换者确认
    python source_intake.py public-trace source.private.json glb-trace.private.json public-trace.json --root-motion preserve --geometry documented-omissions --physics source-parameters-sidecar --units metres --source-basis declared-by-converter

--prefix 可多次指定，将实际共享素材纳入批次。源路径必须相对、没有上级跳转或链接，输出必须新建。异常中断保留工作目录，不视为交付。

转换前后还须执行 [原模型选择核验](PRIMARY_MODEL_GUARD.md)。MH-studio 自动扫描可能选择痕迹或独立部件，明确指定原主体文件及真实 EM 身份，不从整个目录任取第一个模型。

## 私人归档策略

- 原始文件必须保留。清单不替代原始文件；一同备份源ZIP/目录，逐文件比较SHA-256和字节数。
- World MOD3v237 索引原始骨骼、矩阵、蒙皮重映射、各部件条件、LOD、材料。原始蒙皮顶点数据由源文件保全。MRL3 保存纹理引用、原参数块及已验证Alpha字节，不猜未知shader布局。
- World LMT95/TIML 保留原槽号、动作帧数、循环标志、轨表与事件分组/轨/键位置及原始键数据SHA。FS、事件-only、空槽、重复动作与全身动作不能混算，未知事件保留类型和原始数据，不补动作。
- Rise 528 MOTLIST 按真实指针表逐槽保留；同地址为别名，mtre 树保留为数据记录而非动作。MDF2.23保存实际属性名、原始值位模式、纹理引用和参数块。Wilds/其他版本未验证的格式保留完整文件和哈希，不宣称已解析。
- CTC28保存完整头、链和节点记录、矩阵、已知重力/阻尼/角度/半径及未知字节；CCL、chain/chain2、碰撞、prefab、AI、特效、源材质贴图不丢失。未接入的引擎数据原样存档，不能称已运行。
- GLB 使用新文件名，保留真实根位移、时序、骨骼绑定与权重。无位移、修正姿态预览、平滑、毛发夹地、裁部件另作标识派生版，不修改基础资产。
- 每个GLB通过既有严格移动端投稿检查与主体SHA核验。本工具仅做源数据收件与追溯，不替代现有移动端验证。

公开只考虑 public-trace.json、已授权模型与配置。不要公开 source.private.json、GLB追溯报告、realtime私人报告、原始素材、专有着色器/EXE、用户绝对路径。公开摘要以GLB SHA和私人清单SHA绑定，使用 conversion-trace.schema.json校验。

## 转换验收与大型资源

完整 GLB 输出后检查原生 8 权重、材质 alpha、动作目标与独立物理链；有大量动作时按 [分离动作规范](../../docs/rendering/MOTION_SPLIT.md) 制作快速底模及 VSM1 分组。保留完整体作为旧客户端兼容资产。验证步骤、记录模板及未测要求见 [验收规范](../../docs/VALIDATION.md)。
