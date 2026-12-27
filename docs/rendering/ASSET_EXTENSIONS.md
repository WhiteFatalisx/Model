# Godot 资源扩展接口

新资源优先在 GLB 直接保留源数据。下列附件接口只在当前客户端支持、源模型及用例通过验证时登记。字段位于对应 EM 的 features 文件，不能写入 info。

## 八权重补丁（VSK8）

首选原生 JOINTS_0/WEIGHTS_0 + JOINTS_1/WEIGHTS_1，两个集合必须成对，总权重归一化。对于已经发布且需恢复原八权重的资产，使用独立 `godotSkin8`：

- `schema:1, assets:[...]`，1–17 项；每项 `sourceSha,sourceSize,targetSha,targetSize,sidecar`。
- source 必须对应现行基础 GLB 或同基底 mesh Mod；target 是补丁应用后的实际 GLB，SHA 不同、size 大于 source，且 ≤384 MiB。
- sidecar 使用独立 `file,size,sha,releaseTag`，扩展名 .vsk8，≤16 MiB。二进制头 `VSK8`、uint32 LE manifest 长度、uint32 LE zlib 长度；manifest schema=1、joints=8、joints_type=uint8、weights_type=float32le、encoding=zlib、source_sha256、target_sha256、raw_bytes（≤64 MiB）、payload_sha256。
- 校验源及附件实际字节、解压上限、目标 SHA、实际拓扑/骨骼与两组权重。当前 Godot 缓存补丁后的新身份，不改原下载文件。不得借此修改源骨骼或材质。

[现有煌黑龙资源配置](../../monster-models/catalog/features/em050.json) 可核对实际字段和大小，`validate_godot_skin8.py` 核验附件和清单。对所有新模型直接输出原生八权重，无须制作补丁。

## 原版状态效果附件

`sourceEffect` 绑定具体基础模型和经适配的状态效果，当前已配置冥灯龙：

- `schema:1, baseSha, index, previewEnergyScale`；baseSha 匹配基础模型，能量换算须实测且满足 0 < scale ≤0.1。
- index 为 {file,size,sha,releaseTag}，JSON ≤512 KiB。
- index 根包含 schema=1、manifest（{path,size,sha}，路径固定 source_state.json，≤16 MiB）、packs（1–8 项）；每项 {asset,entries}，asset 是 ≤100 MiB ZIP 的精确引用，entries 是 {path,size,sha} 列表。
- 每项文件 ≤32 MiB；总下载和总解压各≤256 MiB，最多 256 个文件。仅接受受限相对路径，不能有重复、大小写冲突、绝对地址或路径穿越；解包逐一校验，索引清单必须包含对应 manifest。
- 状态文件基底和模式 ID、模式 SHA、源材质/灯光/粒子及 UV 映射须与实际模型一致。当前 Godot 执行内置数据重建，不接收远程脚本。未接入的原版状态、纹理或动力学列为缺项。

[现有冥灯龙功能配置](../../monster-models/catalog/features/em105.json)。`validate_source_effect.py` 自提交校验器检查目录、索引、ZIP 及成员 SHA 后，源效果下载及解包仍需在 Godot/Android 验收，不能只凭目录结构判定运行正常。
