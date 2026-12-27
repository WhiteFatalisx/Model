# 大型动作库拆分规范

## 1. 结构

保留原完整 GLB 与原资源目录身份。另输出快速 GLB，只含相同静态网格、节点层级、骨架、蒙皮、逆绑定矩阵、纹理与材质。移除动画数据而非隐藏动画列表，不能更改绑定、命名或单位。快速 GLB 的 `extras.valstraxMotionSplit` version=1 包含 sourceSha、原动作顺序及名称、目标节点并集、clips 与 groups 索引，按实际拆分工具输出生成。

在对应 EM features 行添加 `motionSplit`：

| 字段 | 要求 |
|---|---|
| version | 1 |
| baseSha | 完整 GLB SHA-256 |
| file, size, sha, releaseTag | 快速 GLB 文件名、实际字节数、SHA、公开附件标签；新 SHA 不同，大小小于完整 GLB |
| physics | 可选；完整与快速底模各自 SHA 锁定，字段与默认状态匹配 |

分离动作以 VSM1 二进制保存骨骼轨道，ZIP 只包含索引所列对应动作成员；每组最多 32 个条目、32 MiB。连续分组覆盖所有原动作且无重复、跳号或空额外成员。每个组和 VSM 成员均含实际大小和 SHA，动作目标节点、TRS 类型、顺序与源文件核对。不得附带一套重复网格贴图。

## 2. 兼容边界

当前拆分入口支持已验证的普通 TRS 模型；有局部 Mod、appearance、attachedSkins、bodyProfiles、bodyAttachments、bodyConfiguration、nativePhysics、sourceEffect、sourceEffectPack、eyeVisibility、godotSkin8/skin8、inlineDisplacement、previewScale、furCoverage、visibilityModes、motionUpgrade 或其他原 SHA 依赖配置时，保留完整底模，待专门适配后再启用。经验证的 VFM 独立位移表保留原发布标签及兼容关系。不得通用换 SHA。

原参数物理可同时保留顶层 physics 与 motionSplit.physics，链配置除 assetSha 外一致。拆分版本禁止 allowAnimatedSourceReference、allowConstantAuthored；所有驱动节点必须与分离动作目标并集无交集。Android 预检与 Godot 实际动作加载分别核对。

## 3. 发布与运行

1. 核对完整与快速资产静态访问器、节点、贴图字节和蒙皮；检查全部分离动作的轨道及目标。
2. 测试快速底模首帧、动作列表按索引显示、选中动作按需加载、相邻预取、重复下载与退出。
3. 先发布完整 GLB、快速 GLB、动作组及所需物理附件；核对附件后一次更新目录。旧客户端读取完整 GLB。
4. 记录冷启动、再次加载、首帧、动作加载耗时及内存；文件损坏或网络异常应显示阶段与重试/回退入口。

参阅 [资源接入规范](../../monster-models/CONTRIBUTING.md) 与 [验收规范](../VALIDATION.md)。
