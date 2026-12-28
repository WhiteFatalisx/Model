# 大型动作库拆分规范 V2

## 1. 资源结构

完整 GLB 仍为模型的规范身份，保留其原始 SHA、网格、骨架、材质、形态与完整动作。快速 GLB 与完整 GLB 保持完全相同的静态数据、节点顺序、命名、层级、蒙皮、逆绑定、纹理及材质，移除动画数据而非隐藏动作。禁止为了拆分删除眼睑、脱壳网格或物理骨骼。

快速 GLB 的 `extras.valstraxMotionSplit` 仍为内部版本 1，包含 sourceSha、原动作顺序及名称、目标节点并集、clips、groups、可选 inlineDefault。VSM1 二进制格式不变。每个连续 ZIP 分组最多 32 个动作、实际文件不超过 32 MiB；成员仅限该组索引指明的 VSM1 文件。每个组和成员有实际大小和 SHA，保留原始 TRS 帧、类型、插值、顺序及浮点字节。禁止重复网格、贴图、缺动作、跳号、重名 ZIP 成员。

## 2. 目录接口

`motionSplit.version=2` 表示固定底模功能兼容协议；不是全局 catalog 目录版本，也不是 VSM2。已有 version=1 条目继续兼容，不要求重建。

| 字段 | 要求 |
|---|---|
| version | 2 |
| baseSha | 原完整 GLB SHA-256 |
| file, size, sha, releaseTag | 快速底模文件名、实际字节、SHA、附件标签；快速底模必须更小，SHA 不同 |
| eyeVisibility | 可选；与完整模型同名字段逐值一致，仅 baseSha 绑定快速底模 |
| visibilityModes | 可选；各模式与完整模型一致，仅 baseSha 绑定快速底模 |
| physics | 可选；快速底模的原参数物理独立 JSON 描述符，assetSha 为快速底模 SHA |
| sourcePhysics | 可选；仅当有 physics 但完整模型没有可用的顶层 physics 时提供；用于绑定原始骨链、参数和来源证据，不直接启用旧客户端的物理 |

完整模型已有眼睛或显隐配置时，快速版必须提供对应的精确绑定；不得静默丢弃、重写事件或更改默认状态。完整模型已有 physics 时必须提供快速版 physics，默认开关一致。根位移 VFM 经原动作身份与顺序验证后保留原附件与 releaseTag。其他 SHA 绑定字段不得通用替换。

## 3. 眨眼 / 眼睑

- 原始眼睑网格需保留，openNodes 与 closedNodes 对应可唯一识别的模型节点；关闭眼睑节点默认隐藏，开眼网格默认可见。
- 仅从原游戏事件、已核实的时间轴或源参数生成 eyeVisibility。按原动作名称、sourceFps、首尾帧绑定；重名或不存在的动作、越界帧拒收。
- 切换动作、暂停、跳转、逐帧、循环按当前源动画时刻重新计算显隐；自然眨眼仅使用已核实的原始参数。不得通过猜测间隔或删除眼睑通过验收。
- 多实例独立保存眼睛状态；与其他模式的节点所有权互斥。

## 4. 脱壳与组件显隐

固定主体的脱壳、部件破坏或其他只需隐藏原有网格的形态可通过 visibilityModes 支持。

- 原始壳体、被覆盖的真实身体及相关网格均保留；不能用移除身体部位模拟脱壳。
- hideNodes 只能引用真实、唯一、可独立切换的渲染节点，不得命中永久隐藏、眼睑或其他模式拥有的节点。默认状态、恢复状态必须与完整模型一致。
- 需要替换骨架、添加网格、材质修改、原版逐动作形态事件（而非手动开关）的情况仍需专用接口和验证；不能把游戏事件未解码的形态标为已恢复。

## 5. 原参数物理

快速底模的 physics 引用独立 JSON，文件大小 2–65536 字节，SHA 必须对应实际内容。配置继续采用 schema=1、mode=source-parameter-reconstruction-v1，新增 splitSourceSha（原完整 GLB 的 SHA）。除 assetSha 和 splitSourceSha 之外，必须逐值与原始来源物理配置一致。

1. 从 CTC/SPN2 或经核实的原始物理配置记录骨链、顺序、父子关系、原单位、链长、重力、半径、角度限制与阻尼。校验真实蒙皮权重、静态骨架及 rest pose。未提取的数据不得补造。
2. V1 保持严格旧规则：不允许 allowConstantAuthored、allowAnimatedSourceReference，驱动节点与全部动作目标无交集。
3. V2 在每次选中动作之后，检查实际解码且已通过 SHA 校验的 VSM 骨骼轨道，不使用空占位动画判断。
   - 未被动作驱动的骨链依原参数求解。
   - 已经明确记录 allowConstantAuthored 的配置允许恒定 TRS 参考；链长仍须与原始标定一致。
   - 已明确记录 allowAnimatedSourceReference 时允许使用动态旋转作为参考，叠加有界的次级旋转（单次最大 12°，且不超过原角限制），始终依据本帧原动作，不累积覆盖。
   - 存在不允许的动态平移、缩放、其他轨道或链长异常时，仅暂停冲突骨链，保留原始动作；其他骨链继续。切换到兼容动作时恢复。对未加载、损坏片段不得启用物理。
4. 按实例隔离求解器；切换动作、跳转、退出及姿势编辑恢复原始姿势并重置求解。骨链冲突或长度异常须在验收报告列出。不能把部分可用写成所有动作完整支持。
5. 当前实现仍为源参数重建，不等同游戏引擎原生求解。碰撞器、布料、特殊绑定、穿模防护需专用适配与视觉验收；禁止因 V2 而宣称已复刻游戏碰撞。

原配置仅用于来源证据但旧客户端不支持时，使用 sourcePhysics；旧完整模型仍以安全原动画播放，不自动加载无法验证的物理。

## 6. 转换、检查、交付

在仓库根目录执行：

```sh
python tools/motion-split/build_feature_split.py source.glb entry.json output Model_QuickLoad_v2 release-tag --source-physics source-physics.json
```

entry.json 为完整模型单条信息与功能合并后的 JSON，数据须来自真实资源。无物理时省略参数。原文件不修改，输出新目录；提供快速 GLB、分组 ZIP、独立物理文件（如有）、motionSplit.json、更新后的 entry.json、release.json 与 physics-audit.json（有物理时）。仅需要旧版拆分仍可使用 split_glb.py 和 pack_remote_groups.py。表内数值由工具计算。

将完整 GLB、原图标及完整资源所引用的其他文件放到独立验收目录，再运行：

```sh
python monster-models/validate_submission.py entry.json ./assets
python tools/catalog/split_catalog.py assemble monster-models
python tools/catalog/split_catalog.py verify monster-models
python monster-models/validate_submission.py monster-models/catalog.json --catalog-only
```

验收须比较全部静态访问器、纹理字节、材质、蒙皮、节点；所有动作的真实帧字节、目标、顺序、插值、组及成员 SHA；逐项确认眼睑、脱壳、实际物理、独立实例、加载中退出、动作切换、损坏回退。记录真机首帧、动作加载时间及内存，非真机测试明确标注。

## 7. 兼容及启用顺序

V2 工具、验证器和客户端测试均通过后，再启用正式目录对应模型。老客户端仍读取未改变的完整 GLB，已发布 V1 不受影响。V2 测试资源可先交维护者验收；当前 26.12.28.6 不能视为已安装 V2 客户端。尚未完成真机验证的资源不得作为正式全功能版发布。

涉及 appearance、attachedSkins、bodyProfiles、bodyAttachments、bodyConfiguration、nativePhysics、sourceEffect、sourceEffectPack、godotSkin8/skin8、inlineDisplacement、previewScale、furCoverage、motionUpgrade、资产 Mod 或其他未适配配置须保留完整模式。新增兼容功能需先实现接口及验收，再更新规则。

参阅 [投稿规范](../../monster-models/CONTRIBUTING.md) 与 [验收规范](../VALIDATION.md)。
