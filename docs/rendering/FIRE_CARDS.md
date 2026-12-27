# Godot 火焰材质规范

适用：有独立火焰网格并已获取原纹理与源参数的装扮。当前 Godot 使用固定内置火焰着色器；目录仅发布数据引用。

## 卡片配置与验收

在匹配的身体配置中填写 `fireCards`，1–4 项，每项指定 `node` 与 `primitive`（0–31），内嵌 `baseImage/noiseImage`（0–255 且不同）、`baseSha/noiseSha`，及 `tile`（0.01–8）、`rate`（−2–2）、`intensity`（0–8）、`alpha`（0–4）、`cutoff`（0–1）。节点与 primitive 唯一，基础色图必须是该 primitive 的 UV0 贴图，禁止任意外链、着色器程序或重复图像引用造成预算超限。内嵌 PNG 边长 2–1024、每图 ≤4 MiB、不同图片合计 ≤2,097,152 像素；对应 GLB JSON ≤8 MiB。检查实际节点、材质、图片字节和 SHA。

## 当前表现

基础卡片按源 alpha、噪声滚动、速率及阈值计算覆盖。零覆盖丢弃片元，避免在透明区域显示不透明色块。基础模式使用原颜色和滚动遮罩；可用的源层升级以 UV1（Godot UV2）线性数据遮罩配合 R/B 源色层，支持源颜色/发光因子和噪声调制。自定义颜色更新不得替换原透明遮罩、滚动噪声与风场。

源层数据须与实际身体 SHA、卡片 baseSha/noiseSha 绑定，采用经核验的 mask PNG（≤1 MiB，边长≤1024）、width/height、uv=1、native 参数。验证源色层、发光值、原贴图哈希、UV。没有可靠源层或绑定失败时保留基础纹理效果并记录 fallback；不应给缺少数据的部件套用统一颜色。

可选 `windReconstruction` 使用已核验的 BC1 UNORM 64×64×64 源体积向量场；64 个切片按 8×8 排列，512×512 向量场区置于原色层右侧，RGB*2−1 还原有符号向量；原 G 遮罩作为 UV0 风场权重。核对 `source-vectorfield-wind-v2`、atlas 位置、维度 [64,64,64]、tiles [8,8]、DXGI71、原样本 SHA、card 的 primitive、direction、speed（0–4）、waveScale（0–8）、push（0–1）、maskMode（white/packedG）与 vertexColorOffset=0。Godot 顶点位移安全上限 0.20 模型单位。原始专有风算法、碰撞与事件不等同该重建。

## 防复发

- 对火片、羽毛/身体、眼睛与不透明装备分别检查源材料和遮罩；不将整个身体改为火片或统一发光。原 alpha=0 不产生覆盖；非零边缘检查黑块及断片。
- 以静止、原生动作及不同时间相位对照，测试实际火片运动、原图纹理、颜色以及替换身体后的骨架；验证关掉装扮恢复原材质。
- 在 Godot 实际导入并记录 shader 绑定、fallback 或失败。结构通过、数值模拟、渲染截图、Android 真机测试分别记录。
