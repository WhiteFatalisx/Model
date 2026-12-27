# 随从资源

艾露猫、牙猎犬等非 EM 来源资源采用独立目录。以原始资源身份（如 otairou、otdog）登记，不虚构 EM 编号。

- catalog.json：schema=1，models 为轻量信息，features 为按完整 ID 键控的功能文件实际长度和 SHA-256。
- features/<id>.json：schema=1，models 中对应同一模型 ID、基础 SHA 以及完整功能描述。该分区独立于 EM 目录的 512 KiB 规则，必须核对当前客户端随从专用解析限额。
- appearance：原色槽、色层/配色预设、花纹、实际眼形与可用部位；材质绑定、UV、遮罩、默认色和允许色必须与源文件对应。
- attachedSkins：slotted=true，assets 与 sets 按槽位及适用组合定义，独立附件须核验 SHA、绑定骨骼、挂点矩阵、节点显隐和权重。套装、原身体与其他装备的互斥必须逐项测试，避免双重显示、颜色错误、脚浮空；不可复用错误身体配置。
- 原参数物理须独立核验围巾、尾部、毛发及装饰辅助链，区分源动画已经驱动和可额外重建的骨骼。

发布前验收每种默认外观、单槽换装、整套组合、颜色、动作、重进恢复和下载校验，再更新 features 与 catalog 同一提交。具体材质、附件及基础 GLB 契约见 [模型接入规范](../CONTRIBUTING.md)。

## 结构与容量

features[id] 仅含 `sha` 和 `size`；每份目录/功能文件独立上限 16 MiB。随从 ID 使用 otairou（兽人种）、otdog（牙兽种），省略 em 与变体字段。摘要字段逐项与 fullRow 一致。随从基础 GLB 可包含经过适配的内嵌分离动作索引，所有功能仍绑定实际基础 SHA。

`attachedSkins` 的 schema=1、baseSha、slotted=true、assets、sets 必填。每条 asset 保留独立蒙皮、visible nodes、父级、矩阵及来源，能映射的共有骨骼链接主体，独立辅助骨留在附件骨架。普通套装按 head、face、body、weapon、ear、tail、eye、fur、decoration 或既有装备角色归入 slot；整身 outfit 的 covers 列出实际占用槽位。hideSlots 隐藏其他槽位而保留选择状态，hideNodes 只填需隐藏的原模型网格。目录最多 1024 assets/1024 sets，每套至多 8 个 GLB、128 MiB；实际组合至多 16 个 GLB、256 MiB，并满足设备资源预算。

`appearance.patterns` 可声明 7 个 `{id,title,titleEn,maskIndex}`（0–6），相关 textureLayers 的 patternMasks 依次提供 7 张 PNG 引用，第 0 张与 mask 一致。每个主体/附件最多 32 个 textureLayers，使用现行像素预算。tintMode: sequential 按 R/G/B/A 依次插值；sequentialLinear 将源 RGB 字节解释为线性材质值，原始底图仍按 sRGB；省略保留 multiply。未映射色槽使用 null，保留底图 alpha。附件可有绑定自身 SHA 的独立 appearance。

`appearance.eyeShapes` 支持艾露猫 1–8 号源眼形，每项包含 id、title、titleEn、bones、textureOverrides、requiresTexture。骨骼数据为 parent、localDeltaTranslation、localDeltaRotation（xyzw）、sourceRestTranslation、sourceRestRotation；不能以动画首帧替代绑定姿态。纹理替换逐 node/primitive 指定 albedo PNG pin、可选 normal pin；需要纹理时 requiresTexture=true。缺少原动作帧的第九类型不纳入。

测试：逐槽、整套互斥、隐藏后恢复、原色/花纹/眼形、关闭重进还原、独立实例，以及附件/素材下载失败。仅有元数据的测试夹具不可作为正式资源发布。
