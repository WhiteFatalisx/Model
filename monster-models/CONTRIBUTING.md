# Valstrax 模型资源接入规范

协议：`schema: 1`｜目录接口：v2｜运行时：Godot

本文件为唯一字段、容量及校验规范。操作流程见 [贡献指南](../docs/CONTRIBUTING.md)，测试要求见 [验收规范](../docs/VALIDATION.md)。

## 接口兼容性

| 目录接口 | 支持范围 |
|---|---|
| v2 | 信息与功能双分区、按需载入、派生兼容文件。 |
| v1 | 完整 EM 组与轻量索引，保留给不支持双分区的客户端。 |
| 完整目录 | 为只支持完整目录的客户端保留。修改目录后重新执行迁移及一致性校验，不单独发布过期派生文件。 |

客户端按照实际支持的接口读取兼容目录；未支持的可选模型功能不会因单独刷新配置自动启用。Model 仅维护模型及相关资源。旧渲染器条款仅用于兼容既有资产；新资源须以 Godot 实际导入为验收条件。

## 1. 交付清单

| 文件 | 必须 | 格式 |
|---|---|---|
| 基础模型 | 是 | `<Monster>_All_Actions.glb`，glTF 2.0，≤384 MiB |
| 图标 | 是 | `<Monster>_Icon.png`，宽高均为 1–512 像素（建议 256×256），透明底，≤256 KiB |
| 每项可选 MOD | 按需 | `<Monster>_<Mode>.glb`，≤128 MiB |
| 独立水平位移轨道 | 按需 | `<Monster>_Displacement.vfm`，≤20 MiB |
| 目录条目 | 是 | `entry.json`，UTF-8 |
| 验证结果 | 是 | 动作数、骨骼数、文件大小、SHA-256、检测结果 |

每个文件名单独命名，不得重名。文件基本名只允许 ASCII 字母、数字、下划线和连字符，长度 1–100。资源保存在 GitHub Release 附件中。仅纳入提交者有权使用及分发的模型、贴图、动作与图标；不在模型文件、日志或提交说明中包含账号、令牌或个人信息。

**资源清点：** 在开始转换前记录作品、EM 编号和子编号、模型/骨架/动作来源、LOD 网格分组、材质及遮罩、形态触发信息、完整体与损伤替换件。缺失的资源应列为缺项，不得以未核实的自制内容冒充原始文件。

## 2. 基础 GLB 导出

推荐在本地使用独立项目 [MH-studio](https://github.com/OLYJNO/MH-studio) 完成有权使用的游戏资源解包及 GLB 转换，亦可使用其他已获授权且可靠的转换器。首先执行 [源参数保全流程](../tools/source-intake/SOURCE_INTAKE.md)，记录原始源身份及每个文件的 SHA，并保存实际原始文件；[上游参考与边界](../tools/source-intake/UPSTREAM_REFERENCE.md) 说明源动画、骨骼、权重、材质及物理的保留条件。基础资产不得启用原地播放、删原始眼皮、随意平滑或尾端强制回环等会修改真实内容的选项；这些效果只能作为明确标识的派生预览。源事件、参数未知项和物理文件应原样保全，未经实际核验不称原版运行时行为。不得公开私有原始素材与原始参数报告。

**主体预检：** 使用 [原模型选择核验](../tools/source-intake/PRIMARY_MODEL_GUARD.md)。MH-studio 自动扫描可能取到 trace、独立断尾和破坏部件；必须选择实际主体目录并核对检测结果。例如炎妃龙主体是 `chunk/em/em026/00/mod/em026_00.mod3`，炎王龙主体是 `chunk/em/em027/00/mod/em027_00.mod3`，而非痕迹子目录。导出后核对真实来源、骨骼、材质和动作身份；预检失败不得发布，也不能用该工具代替完整移动端验证。

按以下顺序处理转换后的 Blender/GLB 源文件：

1. 选择 LOD0、未破坏的初始形态；排除断尾、断角、破损翼以及强化形态的重复网格。必须保留原版完整尾、角、翼和睁眼状态。不要通过随意删除身体网格解决重叠。必须核对独立完整部位组与损伤替换组：不能仅因组号大于基础身体组就将其视为损伤件。用完整角、翼刃、尾尖、原版贴图及原始模型局部对照确认实际分组，再做正面、侧面预览。
2. 保留原始骨架、骨名、顺序、层级、逆绑定矩阵、UV、贴图和蒙皮权重。通常仅一个 skin，单个 skin 1–256 根关节，Godot 客户端单顶点允许最多 8 个源骨骼权重；保留原权重，并成对提供 JOINTS_1 / WEIGHTS_1。两组权重合计须归一化，索引均在实际 skin 的关节范围内。兼容旧 Filament 的资产仍使用 4 权重或独立校验的八权重补丁；渲染节点名称唯一。无局部 mesh MOD 的完整模型若原始加权骨骼超过 256 根，允许为各渲染网格分配独立 skin 骨骼调色板（最多 64 个），每个调色板仍不超过 256 根。不得删除骨骼层级、改变实际权重或合并不相同的关节；应重映射 JOINTS_0 与对应逆绑定矩阵，同一骨在不同调色板中的逆绑定矩阵必须一致。当前局部 MOD 仍仅支持单 skin。
3. 导出所有真实存在的独立原版动作为 glTF animations。动画名称使用原内部名称、保持唯一，关键帧时间单调且有限，旋转四元数归一化。所有动画 sampler 必须至少有两个严格递增的时间点；即使骨骼值固定，也必须在 0 秒和动作结尾重复该值。为兼容历史 Filament 1.56 客户端，固定通道至少包含两个采样点。保留原版位移、旋转、骨骼缩放及源采样时序，不人为更改动作轨迹。相同原始动作块的重复别名可以去重；仅为面部、材质、事件或运动树使用的附属数据不可混作独立骨骼动作。按原坐标系和骨骼空间作转换，禁止通过强制旋转、归零骨骼或随意改权重掩盖扭曲。若使用 VFM，基础动画应已经移除对应水平位移。
4. 使用 glTF PBR 材质：Base Color 为 sRGB；Normal、Metallic/Roughness 为线性，G 通道为粗糙度、B 通道为金属度。保留必要的 Emissive、Alpha Mask。翼膜按原材质需要设置 doubleSided；透明可使用 KHR_materials_transmission 与 KHR_materials_ior。历史 Filament 1.56 兼容资产避免 clearcoat 与 transmission/IOR 同时使用；Godot 需按实际渲染器检查透射、透明排序与发光。专有着色器、粒子与物理不能等价导入时，注明近似项。
5. 导出单个 GLB，图片和二进制缓冲区全部嵌入，禁止外部 URI。所有渲染网格必须蒙皮，含 POSITION、JOINTS_0、WEIGHTS_0；禁止 COLOR_1、JOINTS_2 及更高组、WEIGHTS_2 及更高组。JOINTS_1 与 WEIGHTS_1 必须成对存在，检查两组访问器和合计权重。投稿验证器限定单 skin 基础 GLB JSON 块 ≤64 MiB；无局部 MOD 的多调色板基础 GLB JSON 块 ≤192 MiB；MOD JSON 块 ≤8 MiB。所有完整 GLB 文件仍须 ≤384 MiB。

## 3. 可切换形态、MOD 与材质

### 3.1 形态识别与分类

| 类型 | 接入方式 |
|---|---|
| 基础完整体 | 单一基础 GLB，包含原始动作。 |
| 附加部件、装甲、部位显隐 | 独立 mesh MOD，按节点添加或替换。 |
| 属性切换、发光、充能、变色及材质变化 | 独立 mesh MOD，使用对应的原始贴图、遮罩、状态参数与相同骨架。 |
| 骨架、体型或动作库独立的完整形态 | 独立基础 GLB 条目；只有同 EM 且确需归入主条目时设置 `variantOf`。 |

每个形态必须能追溯到实际的源网格、材质名称、贴图、遮罩或原始状态曲线。仅根据外观参考重建的静态形态必须明确标注为近似；没有证据支持的形态不应凭空添加。

### 3.2 材质与发光转换

1. 确定源材质的基础色、法线、RMT、EM/Emissive、部位遮罩、颜色遮罩及其他被使用的贴图。记录每个通道的意义：不能将任意遮罩直接当成基础颜色或排除所有透明度。对 UV 方向、镜像、纹理坐标通道及贴图采样点进行核验。
2. 对属性、强化及能量状态，优先读取原始材质状态参数、着色器或状态曲线，记录实际变化的材质、部位、颜色、发光强度及透明/粗糙度。仅替换受影响的网格和材质，使未受影响的皮肤、眼睛、尾部、角、翼及其他结构不变。
3. 用 glTF PBR 自发光贴图和 `emissiveFactor` 表示发光；强度超过 1 时可使用 `KHR_materials_emissive_strength`。发光区域通过原始 EM/部位遮罩限制，避免将全身无依据地染成单色或将贴图高亮误写成真实光源。若源文件缺少特定部位的状态贴图，允许在可验证的网格位置和原参考基础上重建静态遮罩，须在交付记录注明重建范围。保留原基础色因子、法线、金属度及粗糙度；不要用提高全身底色或整体自发光替代发光部位。超过 1 的强度需确认目标渲染器支持，并在同一视角、动作、光照下比较普通与强化形态，同时检查较高曝光时是否过曝、丢失纹理或产生错误色偏。
4. 对薄片、膜、冰晶及半透明部位区分 OPAQUE、MASK、BLEND 与 transmission。只有需要透射/折射的附件设置 `refraction: true`，并测试所有角度，避免多层透明网格叠加、背面消失和过强塑料反光。
5. 原游戏实时粒子、材质 UV 流动、屏幕光晕、专有着色器、动态材质曲线和物理模拟并不等同于 glTF 静态材质。客户端当前以 mesh 附件进行外观切换；不能直接执行原游戏专有代码。未实现的动态效果必须具体说明，不得宣称完整复刻。保留原始材质与曲线作为后续适配依据，但不将其误作为可播放骨骼动画。

### 3.3 附件结构与互斥

每个独立开关对应独立的 MOD GLB，`kind` 固定为 `mesh`。客户端在「Mod 设置」显示 `title`。

- 附加外观（如冰铠）：`showNodes` 填写附件内需要显示的网格节点；`hideNodes: []`。
- 替换外观或材质：新网格和纹理写入 MOD GLB；`showNodes` 填写新网格，`hideNodes` 填写要暂时隐藏的基础网格。关闭开关即可恢复原版。
- 多件外观：需要同时出现的多个网格可放在同一个 MOD GLB。互斥开关使用相同的 `exclusiveGroup`。支持互斥组接口的客户端中，开启组内任意模式自动关闭其余同组模式；下载或启用失败时保留原状态。属性或状态互不兼容时必须设置同一组，并建议所有模式 `defaultEnabled: false`，确保基础状态随时可恢复；不同组若替换相同基础节点，默认仍视为冲突；只有双方都提供完整的显式替换映射与不同优先级时才允许叠加。
- 默认永久隐藏的重复网格写入模型级 `hiddenNodes`；不得再将这些节点写入 MOD 的 `hideNodes`。
- 仅单 skin 基础模型支持局部 mesh MOD。MOD 必须与基础模型的单一骨架完全一致：关节数量、名称、顺序、逆绑定矩阵一致；逆绑定矩阵数值误差 ≤1e-5。保留相同根节点、单位、骨骼姿态及网格相对骨架坐标。不要导出 MOD 独立动画。
- 仅限维护者兼容既有黑龙资源使用 `legacyFatalisEye` / `legacyFatalisMesh`。新资源不得使用这两种类型。

### 3.4 网格替换优先级（可选）

用于需要独立开启且可能覆盖同一基础网格的外观。不要为互斥状态使用优先级；火/冰等只能择一的状态仍使用 `exclusiveGroup`。只有实际需要叠加时才添加以下两个字段：

```json
{
  "meshPriority": 100,
  "meshReplacements": [
    {"base":"BASE_BODY", "show":["MOD_BODY", "MOD_EXTRA_PART"]}
  ],
  "hideNodes":["BASE_BODY"],
  "showNodes":["MOD_BODY", "MOD_EXTRA_PART"]
}
```

- `meshPriority` 为 0–100 的整数，值越大优先级越高；两份 MOD 的同一基础网格不得同优先级。字段必须与 `meshReplacements` 成对出现。
- `meshReplacements` 明确每个基础渲染节点对应的一组替换节点，可以一对多。所有 `base` 的集合必须与 `hideNodes` 完全一致；所有 `show` 的并集必须与 `showNodes` 完全一致，且每个节点只能出现一次。禁止使用其他 MOD 输出节点作为基础节点或复用同名输出。
- 多个已启用模式替换同一基础节点时，只显示优先级最高的替换组；每个低优先级模式仅隐藏相冲突的替换组，其余部分继续显示。关闭高优先级模式时必须恢复已启用的低优先级组，最后一个模式关闭时恢复基础节点。
- 不能仅依据节点序号推断映射；必须通过实际网格拓扑、绑定矩阵、权重、UV 或制作过程验证。不能分组的整体替换应设置为互斥，或提交经过验证的一体化替换附件。
- 旧版本客户端不识别优先级字段，仍会拒绝重叠模式。不得通过删减 hideNodes、重复渲染网格等方式绕过。


### 3.5 附加网格自发光控制（可选）

`disableEmissive` 为布尔值（默认 `false`），仅用于 `kind: "mesh"` 的附加网格。设为 `true` 时，客户端将该附件显示网格材质实例的自发光系数设为零，包括原有发光强度扩展的作用。不会修改基础模型、其他形态、贴图、骨骼或全局照明。无需为关闭自发光另行导出 GLB。

旧版客户端仅刷新目录不会应用本字段。

### 3.6 独立自发光继承（可选）

较高优先级的 mesh 模式可声明 `"inheritEmissiveFrom": "<较低优先级的模式 ID>"`。仅当两个模式都已启用时生效。重叠网格仍由较高优先级的模式控制；查看器仅在相同替换基节点下、坐标/法线/UV0/关节/权重/索引完全一致且基础色贴图哈希相同的不透明标准表面继承自发光贴图、自发光因子及强度，不改变其余材质、任何网格或动画。两个模式必须使用显式 `meshReplacements`，且源模式优先级低于接收模式；不能形成链式继承，不能与 `disableEmissive` 同时设置。已有发光贴图、材质不透明度异常、使用额外UV通道或纹理变换的表面不适用。退出任一模式即恢复原有材质。

旧客户端不会应用继承字段。

可选 `inheritSharedAtlas: true`（可选扩展接口）：当普通不透明网格重新蒙皮或轻度修改几何但沿用同一基础色 PNG 与 UV 图集时，允许按同一基础替换节点继承发光。双方须使用 UV0、至少 64 个不同 UV 坐标，且双向至少三分之一 UV 坐标重合。不同图集、非标准不透明表面、已有发光纹理以及不满足匹配条件的独立附件不参与。未配置时仍执行原有严格几何比对。发光强度随原版材质完整继承，其他材质参数保持接收者原值。

### 3.7 形态材质继承

适用于网格形状变更与普通身体材质/状态分离。指定 `inheritSurfaceNodes`（不超过 128 个节点，属于模式的 `showNodes`，具有明确的替换基础节点），可选 `surfaceStateFrom`（较低优先级的 mesh 模式 ID）。未启用状态时使用基础模型对应材质；启用状态时，仅状态覆盖的相同基础节点使用状态材质，其余沿用基础材质。保持接收网格、骨骼与动画，仅借用材质实例。独立且未列入的节点不参与。必须保持材质内部名、alphaMode、顶点属性集合、相同 UV 图集（严格相同或双向至少三分之一 UV 重合且至少 64 个唯一坐标），并保持一对一 primitive。禁止与 `inheritEmissiveFrom` 同时配置接收模式，禁止循环和同互斥组状态。退出时先恢复材质，再释放源资源。仅支持此接口的客户端应用该字段。

### 3.8 自发光颜色映射

`emissiveTint` 为三个 0–1 的 sRGB 数值，例如 `[0.72, 0.18, 1.0]` 为紫色。仅适用于 mesh 模式已有 UV0 的 PNG 自发光贴图；取原贴图每像素最大 RGB 通道作为强度蒙版，再乘指定颜色。保留发光纹路、纯黑区域、原材质发光强度和基础色。不得与 `disableEmissive: true`、`inheritEmissiveFrom` 或 `inheritSurfaceNodes` 同时配置；不改变网格或模型文件。仅支持此接口的客户端应用该字段。

## 4. 目录字段

### 4.1 目录结构和 v2 分区协议

| 路径 | 维护方式 |
|---|---|
| [catalog/info/](./catalog/info/) 下的 `emNNN.json` | **作者入口：模型信息。**身份、形态关系、名称、作品、物种、描述、基础 GLB、图标下载字段。
| [catalog/features/](./catalog/features/) 下的 `emNNN.json` | **作者入口：功能。**真实的 MOD、换装、外观、附件、灯光、原版动作、视线跟随、物理及其他模型功能。 |
| [catalog/index-v2.json](./catalog/index-v2.json) | **生成文件**，schema 2；轻量列表与双分区指针。 |
| [catalog/index.json](./catalog/index.json) + [catalog/groups/](./catalog/groups/) 下的 `emNNN.json` | **生成文件**，v1 完整 EM 组与索引，用于兼容 v1 目录接口。 |
| [catalog.json](./catalog.json) | **生成文件**，旧版完整目录；紧凑编码，业务数据与双分区相等。 |
| [index-v2.schema.json](./catalog/index-v2.schema.json) / [info.schema.json](./catalog/info.schema.json) / [features.schema.json](./catalog/features.schema.json) | v2 索引及独立分区结构。 |

每族的 info 和 features 文件均为 `{"schema":1,"models":[...]}`。二者的顶层模型顺序、真实 ID、GLB SHA 及 sourceForms 嵌套顺序必须逐项对应。info 仅容许下列字段：

`id em sourceId title nameEn nameJa game games species detail detailEn icon iconFile iconSha iconSize file size sha releaseTag pendingKey variantOf sourceFormPrimary`，以及递归 `sourceForms`。

features 每行必须重复 `id`（实际身份）与 `sha`（实际基础 GLB SHA）；所有未列入 info 允许字段的功能字段原样保存在 features。没有功能的模型行也必须包含 id 和 sha。sourceForms 递归拆分：双方应同结构、同成员、同顺序；禁止有一方缺成员、重复、其他身份或哈希不一致。除 id、sha、sourceForms 外不得有字段重复或跨区覆盖；未知新功能字段保留在 features，不丢弃。只有完整双区合并并验证通过才交给模型解析器。

索引 v2：`schema` 固定为 2，`models` 为与 info 同样的列表摘要（最多 256 个顶层条目，含所有子形态总身份≤256）；`groups` 1–256 项；`legacySha`、`legacySize`、`legacyBlob` 分别为兼容完整目录的实际 SHA-256、实际字节数及 Git blob SHA-1。每组包含 `id`（`em[0-9]{3,5}`）、`ids`（组内全部真实身份，非空且唯一）、`info`、`features` 两个引用。每项引用仅含 `path`（固定 `info/<id>.json` 或 `features/<id>.json`）、`size`（2–524288 实际字节）、`sha`（64 位小写 SHA-256）。不接受完整网址、跨目录、混合版本或配置自引用。索引、每个分区、派生的完整组与旧兼容完整目录各限 512 KiB。原有大型换装 sidecar 继续使用独立经校验的引用。

客户端优先 v2 索引，仅在实际选择模型时按需取得所需分区，校验精确路径、实际大小、SHA、成员、摘要及嵌套身份后合并。缓存按配置文件内容身份，完整组失败回退经验证的 v1 或旧兼容目录，不以单一区域当作完整模型。发布前后如有旧编辑器只修改兼容目录，重新迁移并统一生成发布文件。该兼容策略不允许以修改哈希掩盖不一致。

所有新/改/删 info 与 features 必须成对编辑；v1 groups、index、index-v2、legacy 全部由生成器派生，并在同一次提交更新。禁止在派生旧组或索引中人工新增能力、改哈希或单独编辑。

### 4.2 模型条目字段

| 字段 | 类型和要求 |
|---|---|
| id | 唯一稳定身份。真实 EM 条目使用 `em[0-9]{3,5}_[a-z0-9]{1,20}`，非 EM 子形态见 sourceId。 |
| em | EM 条目必填真实怪物编号，与 id 前缀一致；非 EM 子形态省略，不得虚构。 |
| sourceId / sourceForms / sourceFormPrimary | 真实非 EM 源编号和跨来源形态关系；仅独立 EM 锚点可声明 1–8 项 sourceForms，primary 必须是锚点或成员的真实 ID。 |
| variantOf | 可选；另一个完整模型条目的 ID，必须同 EM、存在且不是另一个形态。 |
| title | 中文名，1–38 字符 |
| nameEn / nameJa | 可选真实英文、日文名称，各 ≤96 字符。 |
| game / games | 单作品名称 / 作品名称数组 |
| species | 物种名称 |
| detail / detailEn | 简要备注，各 ≤100 字符。注明未移植功能。 |
| releaseTag | 真实已发布或待创建的 Release 标签；`[A-Za-z0-9][A-Za-z0-9_.-]{0,79}` |
| file / size / sha | GLB 文件名 / 实际字节数 / 64 位小写 SHA-256 |
| iconFile / iconSize / iconSha | PNG 文件名 / 实际字节数 / SHA-256；三项同时提供；实际宽高均≤512 像素 |
| hiddenNodes | 永久隐藏的基础渲染节点数组，最多 32 项 |
| cameraAnchor | 可选实际骨骼名，≤120 字符；缺省使用根节点 |
| cameraHome | 可选三个归一化坐标，向量长度 0.5–30；缺省 `[2.7,1.2,4.0]` |
| keyLux / fillLux / ambientLux | 可选 0–150000；默认 55000 / 24000 / 38000 |
| defaultAnimation | 可选完整且实际存在的动作内部名，≤160 字符 |
| loopDefault / displacementDefault / cameraFollowDefault | 可选布尔；默认 true / true / false |
| mods | 通常≤16 项；存在 appearance 的真实嵌套源形态≤64 项。无 MOD 建议填 `[]`。 |
| rootMotion | 可选位移文件对象；无文件时省略 |
| appearance / attachedSkins | 可选外观与附加装备，须绑定实际资源身份及骨架，见对应章节。 |
| bodyConfiguration | 可选独立换装配置引用，见鹭鹰龙换装章节。 |
| noShadowNodes | 可选，≤32 个真实唯一可见渲染节点，仅用于确认存在局部假黑块的网格。 |
| previewScale | 可选，绑定基础 GLB 的 SHA、唯一整模根节点及 1–32 个真实动作内部名；见第 7 节。 |

完整模型形态使用 `variantOf` 指向同一 EM 下的真实主条目 ID。每种形态仍单独上传 GLB、图标、动作及 SHA-256；图鉴仅显示主条目，查看器允许切换形态。此字段不可用于只有局部网格的 MOD，也不可形成多级或循环引用。

每种完整形态使用自己的稳定 ID、GLB、图标、真实动作名称、默认动作及 `mods`，不继承主模型骨架或局部网格配置；原版与亚种允许不同骨骼和动作数量。各形态按 SHA 独立下载、校验和更新，切换在同一查看页完成，下载/校验期间锁定操作，验证成功后替换；失败恢复原状态。若同一族有多个变种，均直接指向主模型（如 `em001_01`、`em001_02` 的 `variantOf` 均为 `em001_00`）。提交独立资产时执行原有 GLB 校验；合并目录时执行第 5 节分组生成与目录校验命令，拒绝缺父项、跨 EM、重复 ID、多级关系或重复的整模型文件名。

MOD 对象：`id`（唯一，`[a-z0-9][a-z0-9_-]{0,31}`）、`title`（功能显示名，≤48 字符）、`kind`（mesh）、`baseSha`（基础 GLB 的 SHA-256）、`releaseTag/file/size/sha`（附件实际数据）、`jointCount`（1–256）、`showNodes`（1–128 项）、`hideNodes`（0–128 项）、`refraction`（默认 false）、`defaultEnabled`（默认 false）、`exclusiveGroup`（可选，同 ID 格式）、`meshPriority` 和 `meshReplacements`（可选，成对出现，见 3.4）、`disableEmissive`（可选，见 3.5）、`inheritEmissiveFrom`、`inheritSharedAtlas`（可选，见 3.6）、`inheritSurfaceNodes`、`surfaceStateFrom`（可选，见 3.7）、`emissiveTint`（可选，见 3.8）。节点名大小写敏感；每个 MOD 节点名 ≤120 字符。


### 视角跟随部位

「相机 → 跟随指定骨骼」列出当前骨架可绑定的部位。选中任一部位自动开启视角跟随；关闭或回退模型中心不会重置用户缩放、旋转或拖动后的偏移。跟随摄像机不等于让怪物的眼睛或头颈看向摄像机。

**目录字段**

模型版本条目可使用可选对象 `cameraFollowTargets`。每个键对应该 GLB 中**唯一、可解的**节点精确名称；有 Skin 时仅接受源 Skin 的 joint。示例（只对经查验的特定 GLB）：

```json
{
  "cameraFollowTargets": {
    "head": "Head_00",
    "neck": "Neck_01",
    "leftWing": "L_Wing_01",
    "rightWing": "R_Wing_01",
    "tail": "Tail_02"
  }
}
```

支持 `head`, `neck`, `body`, `waist`, `hip`, `tail`, `leftWing`, `rightWing`, `leftArm`, `rightArm`, `leftLeg`, `rightLeg`, `leftFoot`, `rightFoot`, `leftClaw`, `rightClaw`。模型中心仍由现有 `cameraAnchor` 配置，版本没有字段也能打开。配置失效时只回退已验证的其他候选，不编造部位；切换到无对应部位的模型后临时退回中心，不修改之前保存的偏好。

**维护规则**

- 源模型可以有名字不带语义的数字骨，数字不是跨模型通用证据。先核对目录 SHA，再根据原始 GLB 的父子、世界坐标和蒙皮选择每侧的代表关节。左右按怪物自身方位；胸腹、骨盆在同一模型上可没有各自独立关节，这种情况只出有证据的项。
- 示例：已验证的雌火龙 `cd37558f…` 中，`MhBone_023` / `027` 是镜像翼中段并分别连接翼膜枝；`014` / `018` 是朝地面运行的腿链, `016` / `020` 是各自脚链上游；`143` 位于沿后轴的 140→146 尾链；`102` 位于 `003`（头）的颈链上游。不能仅凭节点名复制到同系列其他导出。
- 命名明确的 Rise/Wilds/本地骨架可省略字段；不匹配的 IK 控制器、眼、装饰及重复节点不会作为猜测项展示。
- 何时核验：换 GLB / 重新导出、替换骨架、改变资产 SHA 时重新读取实际文件；没有明确证据的部位不写入。

### 现行 v2 条目示例

以下使用已发布的斩龙资源，展示同一 ID 和基础 SHA 的两个分区。完整 EM 族包含斩龙与硫斩龙，参见 [info/em080.json](catalog/info/em080.json)、[features/em080.json](catalog/features/em080.json)。下方只摘录原种，展示写法；维护完整族时保留亚种行及顺序。以线上当前文件为准，不要复制现有 ID 作为新条目。

#### 1. 模型信息（info/em080.json）

```json
{
  "schema": 1,
  "models": [
    {
      "id": "em080_00",
      "em": "em080",
      "title": "斩龙",
      "nameEn": "Glavenus",
      "nameJa": "ディノバルド",
      "game": "怪物猎人：世界",
      "games": [
        "怪物猎人：世界"
      ],
      "species": "兽龙种",
      "detail": "完整体 · 原版骨骼动作",
      "detailEn": "Intact model · source skeletal motions",
      "iconFile": "Glavenus_Icon.png",
      "iconSize": 29269,
      "iconSha": "36ad9b54aca7ca30fcf6a444624496570528523bcbce910aff008d09399741fd",
      "releaseTag": "glavenus-world-2026-12-27",
      "file": "Glavenus_All_Actions.glb",
      "size": 101958176,
      "sha": "49139cfa75efbf7de52d73bb433662eb836c7b0f35a048556eceeb8445676495"
    }
  ]
}
```

#### 2. 模型功能（features/em080.json）

基础模型保留完整动作和原参数物理，快速底模提供独立动作组及匹配的物理引用。无 Mod 时保留空数组。字段值均来自已发布资源。

```json
{
  "schema": 1,
  "models": [
    {
      "id": "em080_00",
      "sha": "49139cfa75efbf7de52d73bb433662eb836c7b0f35a048556eceeb8445676495",
      "cameraAnchor": "MhBone_000",
      "defaultAnimation": "MAIN | em080_00 | 0001",
      "hiddenNodes": [
        "LOD0_G90_I3_Ch_EM080_Mt__2"
      ],
      "mods": [],
      "motionSplit": {
        "baseSha": "49139cfa75efbf7de52d73bb433662eb836c7b0f35a048556eceeb8445676495",
        "file": "em080_00_QuickLoad_v1.glb",
        "physics": {
          "assetSha": "7d1816da5e39bd9d4edd6d3f707809f1c3d89a2a68dcb8b48c1da9af21d7afed",
          "defaultEnabled": true,
          "file": "Glavenus_CTC_Physics_QuickLoad.json",
          "releaseTag": "glavenus-world-2026-12-27",
          "schema": 1,
          "sha": "3edc8fac8eed65324d2e9b9fe0e368f496a6b008ee9c142e26cd844429361ba3",
          "size": 770
        },
        "releaseTag": "glavenus-world-2026-12-27",
        "sha": "7d1816da5e39bd9d4edd6d3f707809f1c3d89a2a68dcb8b48c1da9af21d7afed",
        "size": 56406212,
        "version": 1
      },
      "physics": {
        "assetSha": "49139cfa75efbf7de52d73bb433662eb836c7b0f35a048556eceeb8445676495",
        "defaultEnabled": true,
        "file": "Glavenus_CTC_Physics.json",
        "releaseTag": "glavenus-world-2026-12-27",
        "schema": 1,
        "sha": "79647107b974000beff022bc92353ba12d9f69d9d7858d1e35c40e51abdfae3e",
        "size": 770
      }
    }
  ]
}
```

#### 3. 可选 Mod

以下为 [冰呪龙现行功能分区](catalog/features/em124.json) 中一个 Mod 对象，位于对应模型的 `mods` 数组。model ID、baseSha、骨架、节点及附件必须匹配，不得将此对象套用到其他怪物。

```json
{
  "baseSha": "85d25ec264b48c027c3dbf7ff4e5819cb3295c4de7e9aec6063770c5a69583f1",
  "defaultEnabled": false,
  "file": "Velkhana_Mesh_Mode_V2.glb",
  "hideNodes": [
    "LOD_0_Group_0_Sub_4__Ch_EM024_Mt__2_body"
  ],
  "id": "mesh",
  "jointCount": 157,
  "kind": "mesh",
  "releaseTag": "velkhana-mesh-v2",
  "sha": "0a44d8ecdcf83fb85812f91b1f4cd2d7c83c232ee59523393056a1aac5e2f900",
  "showNodes": [
    "Velkhana_MeshV2_Body",
    "Velkhana_MeshV2_Part"
  ],
  "size": 67009640,
  "title": "龙缝模式"
}
```

#### 4. 组装与实际资产校验

在仓库根目录运行。请先将该族实际 Release 附件下载至独立 assets 目录；以下为已发布 EM080 的验证命令：

```sh
python tools/catalog/split_catalog.py assemble monster-models
python tools/catalog/split_catalog.py verify monster-models
python monster-models/validate_submission.py monster-models/catalog/groups/em080.json ./assets
python monster-models/validate_submission.py monster-models/catalog.json --catalog-only
```

[合并组 em080.json](catalog/groups/em080.json) 是生成文件，可作为完整资产校验输入，不作作者编辑入口。单模型收件的 `entry.json` 是校验暂存文件（信息与功能合并后的模型对象），不直接上传替代 v2 配置。新增族时将自己的信息、功能文件成对放入作者目录后生成。

### VFM1（可选）

`rootMotion` 包含 `baseSha/releaseTag/file/size/sha`，`file` 扩展名为 .vfm。二进制采用大端编码：4 字节 magic 0x56464d31；u16 SHA 文本长度及 UTF-8 SHA；u16 动作数；每动作 u16 名称长度及 UTF-8 名称、f32 采样间隔、u16 采样数、u8 轨道数；每轨道 u16 骨名长度及 UTF-8 骨名、samples×3 个 f32 位置偏移。第一组偏移固定为 0。仅用于在已移除水平位移的基础动画上还原原版位移。

## 5. 校验、投稿与发布

1. 计算每个实际文件的字节数和 SHA-256，不使用估算值。保存 `entry.json` 与资源文件。
2. 下载同目录的 [`validate_submission.py`](./validate_submission.py)，使用 Python 3.11+ 执行：
   ```sh
   python validate_submission.py entry.json ./assets
   ```
3. 确认校验通过；在同一视角、同一原版动作和相同灯光下预览基础状态与所有可选形态。核对头、眼、角、尾、四肢、翼膜、身体与部件的完整性，检查开关前后恢复、互斥切换、连续切换、动画位移、旋转和骨骼变形。至少测试正面、侧面、背面、放大及一段展翼/伸展动作。没有 Android 真机测试时明确注明。
4. 提交验证记录应列出原始材料清单、来源文件与通道映射、真实动作及骨骼数量、可切换状态的名称与证据、所有改动的显示/隐藏节点、近似或未移植项目、每个附件的实际字节数及 SHA-256。原始源文件、转换脚本、预览及最终 GLB 分开保存。
5. 维护者审核后将资源上传至 Model 仓库的 Release，以真实文件元数据编辑相应 EM 的 info 或 features 源文件；从仓库根目录执行：
   ```sh
   python tools/catalog/split_catalog.py assemble monster-models
   python tools/catalog/split_catalog.py verify monster-models
   python monster-models/validate_submission.py monster-models/catalog.json --catalog-only
   ```
   同一次提交更新双 canonical 分区、v2 索引、派生 v1 完整组/索引、旧兼容完整目录。不能删改无关模型；文件内容变更使用新文件名及实际大小和 SHA，基础 GLB 变化时重新校验 MOD 的 baseSha、骨架、外观、挂载、原参数物理及预览缩放。
6. 独立资产从仓库根目录执行 `python monster-models/validate_submission.py entry.json ./assets`，assets 必须包含实际引用资源。首次迁移旧完整目录使用 `python tools/catalog/split_catalog.py split <legacy-file> <staging-dir>`；完成后执行 verify，不将索引作为完整目录输入。
7. 客户端刷新模型列表后按需下载，SHA 变更生成新缓存。支持自动模型更新的客户端会检测已下载的同 ID 基础模型更新：默认在不计流量的网络下载新版，先核验大小与 SHA-256 并原子写入，再清理对应旧缓存；失败保留原文件。启用移动数据更新后也可自动下载。附件按需下载，兼容模型或通用 MOD 无须修改 APK。

## 6. 故障排查

| 现象 | 检查项 |
|---|---|
| 下载失败 | Release 标签、文件名、大小、SHA-256、访问权限 |
| 骨架校验失败 | 每 skin 关节上限、索引重映射、名称、顺序、逆绑定矩阵；局部 MOD 仅支持单 skin |
| MOD 切换失败 | baseSha、showNodes/hideNodes、附件 JSON 大小、是否有额外动画 |
| 模型异常 | LOD、默认隐藏网格、材质参数、骨骼/网格坐标 |
| 形态发光不正确 | EM 与各通道遮罩、UV 方向、材质状态颜色、发光强度、纹理色彩空间、潜在未移植的专有 shader |
| 部件僵硬或错位 | 单关键帧轨道、关节绑定顺序、缺失常量的旋转或缩放、部分动作的基础姿态 |
| 切换形态时重叠 | 检查 show/hide、exclusiveGroup、meshPriority、meshReplacements，以及是否错误保留原版 mesh |
| 动作异常 | 动画名称、关键帧、四元数、原始位移与 VFM 是否重复 |

客户端模型列表或模型查看页的「更多 → 模型日志」可复制、导出 TXT 或清空。日志只在设备本地保存。反馈时附客户端版本、模型 ID、MOD ID 和相关日志。


### 附加柔性骨链及物理

附加尾须、鬃毛或触角等网格应优先保留源绑定骨链、逐顶点蒙皮权重和明确的主模型挂点。不要将本应柔性运动的部件整体绑定到单根骨骼。若源文件提供 CTC/Chain/物理参数，按实际重力、质量、阻尼、弹性、角度限制读取；可离线烘焙为合法 glTF 动画轨道，但不得宣称已复现游戏实时求解器、碰撞或粒子。为移动端每个 skin 的关节上限重新编号时，仅从 skin.joints 中移除确认无顶点权重的槽位，并保持原场景节点、父子层级和原始动作轨道；重映射后的身体顶点、绑定姿态及多帧动画位置须与原资产一致。对柔性链提供多时点、多视角对照，确认惯性滞后和回弹自然、没有异常摆幅；使用双关键帧规则及标准模型校验，重新计算 SHA-256 与文件大小。


### RE Engine 源文件与骨骼约束

- 资源清单应区分逻辑 EM 编号与实际模型路径。部分作品的网格/材质使用另一套模型编号，动作仍使用 EM 编号；必须通过实际文件清单和模型、骨名及动作匹配确认，不能仅按文件名前缀推测。《荒野》如 `Art/Model/Character/ch90/<编号>/<形态>` 与 `Motion/Enemy/em<四位编号>/<形态>`；高精度流式资源位于 `streaming/Art/Model/Character/...`，需同时提取。保留原目录结构。
- 模型 `.mesh`、材质 `.mdf2`、贴图 `.tex`、流式网格和贴图应配套。动作 `.motlist` 可能包含独立 `.mot` 引用及基础动作库继承。解析引用、继承和覆盖后逐个导出真实骨骼动作，不将 motion tree、事件或材质曲线计为独立完整动作；不可仅凭动作容器数量推算动作数。原生 `.jcns` 关节约束、`.chain2` 物理链与其他辅助骨骼驱动应按实际版本判断是否需要烘焙。原始骨骼约束能解析时，按真实骨哈希和父子关系进行评价、烘焙并核对最终姿态；未复刻的实时物理链、碰撞、粒子须单独声明。
- 大骨架按实际顶点使用的骨骼划分渲染调色板，再核验每个 JOINTS_0 数据及绑定矩阵；同一关节变换应驱动所有共享该关节的调色板。多 skin 分别映射骨矩阵；局部 mesh MOD 骨架校验仍要求单 skin，故多调色板仅用于无局部 MOD 的基础/完整变种模型。
- 控制体积时优先去重完全相同的动画时间/值缓冲区、重复引用与无引用资源；必要时对连续曲线做有误差上界的关键帧缩减，核对压缩前后多个采样时点的位移、四元数与骨骼缩放。保留材质透明通道和原始贴图分辨率，不用删除有效动作或网格来满足 384 MiB 限制。VFM1 位移侧车绑定最终压缩 GLB 的 SHA-256，并逐动作检查可还原的水平位移。


## 局部动作的完整体预览

`previewLayers` 是模型级可选数组，每项声明 `baseAnimation`（完整静止站姿的动作原名）、`clips`（精确局部动作原名列表）、`replaceNodes`（仅覆盖列出的骨骼局部矩阵）及可选 `additiveRotationNodes`（相对绑定姿态旋转，叠加至基础动作）。两类节点不得重叠，局部动作只允许归入一个组，基础动作不得属于任何局部组。用原 GLB 的真实骨骼名和动作名，不得猜测或使用整骨架掩码。适用于眨眼、面部、颈部等局部动作，不应修改四肢等无关通道。预览保留源动作名称、时长、循环控制，未指定动作按原样完整播放。发布前对照源动画检查掩码范围和全身姿势。



### 视线跟随

视线跟随为本地可配置选项，默认关闭，不使用手机摄像头。客户端优先采用 `gazeEyes` 中经过校准的独立眼球关节；没有可用眼球时使用 `gazeHead` 指定的头部关节。左右眼的前向轴可能不同，不得根据骨骼命名或其他模型猜测。

```json
"gazeEyes": [
  {"node":"L_EyeBall","forward":[0,0,1],"maxDegrees":30},
  {"node":"R_EyeBall","forward":[0,0,1],"maxDegrees":30}
]
```

或当眼球不能独立移动时：

```json
"gazeEyes": [],
"gazeHead": {"node":"Head","forward":[0,0,1],"maxDegrees":35}
```

字段定义：

- `node`：GLB 中唯一存在、真实参与蒙皮的关节名。眼球关节应通过 JOINTS_0/WEIGHTS_0 验证只控制眼球及其角膜等眼球附属；头部必须为真实头骨，不能使用颈部主链、LookAt 虚拟节点、根或身体控制骨骼。
- `forward`：在原始绑定姿势下以逆绑定矩阵转换到该关节局部坐标的真实前向单位向量。可通过眼球半球网格的几何轴或眼部中心与头部关节的位置差确定。必须针对左右眼分别校准。
- `maxDegrees`：眼球允许的最大偏转角（默认 30°，1–35°）；仅支持早期标量接口的客户端头部兼容上限为 35°；支持方向包络的客户端优先使用下一节的模型专属配置。不得修改颈部、身体、眼皮或平移通道。
- 关闭后恢复原始动作；在每一帧先求值动画再叠加跟随，防止累计偏转。无可验证眼球或头骨时不配置，不虚构节点。

提交前校验模型正面、侧面、远近、眨眼、极限角度回正以及关闭后恢复原动作；验证剩余关节姿势不变。


### 眼球／头部的方向包络

在既有 `gazeEyes` 单项或 `gazeHead` 中增加四个字段，必须全部存在：

```json
"gazeHead": {
  "node":"Head",
  "forward":[0,0,1],
  "maxDegrees":35,
  "neutralForward":[0,0,1],
  "neutralUp":[0,1,0],
  "yaw":[-72,85],
  "pitch":[-24,49]
}
```

- `forward` 为真实关节的局部解剖前向轴；`neutralForward`、`neutralUp` 均为**父关节坐标系**中标定中立方向的单位正交向量。右向轴为 `neutralUp × neutralForward`，正 yaw 朝右，正 pitch 朝上。
- `yaw`、`pitch` 分别为相对以上中立姿势的负／正角度限界（度），必须包含 0。头部 yaw 最大 ±179°，pitch 最大 ±89.9°；眼球每个方向最大 ±35°。提交数值必须来自对应模型真实动作采样，并根据眼窝几何限制眼球允许方向，不能复制示例数值。
- 头部中立方向取已配置的默认动作首帧；没有显式默认动作时取实际查看器默认动作首帧。采样原始头骨局部旋转键帧及其间隔：测量 yaw 极值时仅保留 |pitch|≤25° 的样本，测量 pitch 极值时仅保留 |yaw|≤25° 的样本，排除近 ±180° 的角度环绕奇异点及孤立尖峰，取持续存在的原动作转角限界。头部按原始动作实际测量包络计算绝对角度，不把新转角叠加到已转头的原动画上。客户端使用分方向椭圆避免将两个独立极值同时叠加；在边界最后约 10% 降低跟随权重，超限平滑恢复当帧原动作。原始动画本身超出测量的方向限界时保留原动作。
- 眼球中立方向允许相对原始瞳孔朝向微调：在默认站姿网格中，从眼球中心沿径向射线计算与不透明头部／眼睑几何的遮挡情况，选择最接近原始瞳孔且可见的眼窝中心，拟合带内缩余量的安全方向椭圆。此限界针对默认姿势保守估计；播放眨眼或其他动作时眼睑仍按原始动画遮住瞳孔。眼球在面对可见相机时最多转至安全椭圆边界，超出方向包络则保持边界而非继续旋转，不修改眼皮与眨眼动画。相机位于眼球后方时平滑恢复原动作。
- 兼容旧版客户端须保留旧 `maxDegrees` 原值（不超过 35°）。新客户端优先使用上述方向包络。
- 只有独立眼球或已校准头部关节可用于跟随，禁止把颈部根、全身骨骼或眼皮当作目光关节。


### 头颈及眼球联合跟随

所有具有已校准头部关节的模型均可提交 `gazeNeckChain`，即使没有独立眼球。数组最多四项，按离头部最远的真实颈骨祖先到最近祖先排序。每项使用上一节完整的方向包络字段，另可指定 `share`（默认 0.35，允许 0.05–0.5，表示颈骨之间的相对分配权重）。

必须使用原模型中真实蒙皮加权、独立活动的颈关节，不使用根、躯干、眼皮、LookAt 辅助等无关节点。每一颈关节必须为下一级颈骨或头部的实际祖先，有独立眼球时头部也应是两眼的骨骼祖先。运行时校验整条层级，不应用不完整链。以默认动作首帧校准各关节，将默认头部朝向转换到每个颈关节的局部坐标，再依据实际源动作采样计算中立方向及局部安全角度包络。

每帧先求值原动作，再按颈部链、头部、眼球顺序求解。颈部采用相对权重分配绝对朝向，不叠加原头颈动画的反向转动；无约束时多个颈关节合计承担约 65% 朝向，单颈关节约 55%，实际贡献受各自原始方向包络限制。后续关节仅承担残差，并读取上游写入后更新的世界变换。颈骨使用头部到相机的同方向射线，避免近距离查看时各关节看向不同方向。头部和眼球仍瞄准实际相机位置。保留原始局部平移、尺度、滚转及眨眼等其他动画；进出范围和关闭跟随时平滑回到原动作。此为受限骨骼姿势控制，不是完整蒙皮碰撞求解，投稿时仍应实际检查颈部和头部转向是否出现穿模。

原 `gazeNeck` 仅供兼容旧客户端，非空时仍需同时配置 `gazeHead` 与 `gazeEyes`。新客户端优先读取 `gazeNeckChain`；未提供时才使用原 `gazeNeck`。可为同一模型保留两版数组，但各自必须完整、无重复关节，不能使用一个字段补齐另一个字段。旧客户端忽略新字段，不影响模型目录加载。

### 视线抬头角度

可选 `gazeLookUpDegrees` 为当前怪物独立默认抬头量，整数 0–30（度），必须已有有效 `gazeHead`。依据原始模型头部转向轴与真实眼球可见方向／眼部几何法线，在默认动作测量视线朝向相机时是否因头骨枢轴和眼睛方向不同而低头遮挡。只有实际几何、关节或眼面证据充分时才提交有限修正值，否则省略或设为 0。不得为所有模型复制同一个经验角度，也不要把正常眨眼误判为跟随错误。

客户端将头颈共同瞄准的相机方向抬高指定角度，保持距离与水平朝向；独立眼球仍瞄准真实相机且服从原眼窝范围。若抬高可能使原本有效的头部跟随超出已校准包络，客户端缩减抬高量，不突破原头颈、眼部限界。用户可在视角设置中按模型调节抬头量并恢复默认，单帧或手动姿势不受自动跟随干预。验收须检查不同距离、俯仰角及动作切换，并注明实际几何与渲染验证范围。

### 闭眼、眨眼与睡眠事件

- 原始动作资源除骨骼／形变通道之外，还须检查关联的动作事件轨道。RE Engine《崛起》可在 MOTLIST 内嵌 CLIP 查找 `snow.enemy.EnemyEyeCloseTrack`；《荒野》可查 `app.motion_track.EmMotionTrack.EyeClose`。以该轨道的实际启止帧、循环与范围标志为准，不能凭动作编号、中文名称或睡眠姿势推断闭眼时点。注意个别 CLIP 事件时长与导出的骨骼动作时长不同；只播放实际动作范围内的事件，不擅自延长原动作。
- 有独立眼睑／瞬膜骨骼的模型，应通过真实蒙皮权重及源闭眼姿态验证后，将事件范围内的 eyelid/membrane 局部旋转烘焙回对应 glTF 动作。只替换明确属于眼睑／瞬膜的通道，保留原眼球、头颈、全身、位移与时长；闭眼循环首尾必须一致，睁眼动作恢复原姿态。
- 对采用专用 FakeEye 材质、无眼睑骨骼的模型，先检查原始材质参数和网格结构。在正面及侧面验证移除眼部覆层时确有完整、正确的源闭眼表面，方可用受事件驱动的 GLB morph target 调整覆层显示。不得留下眼窝空洞、用伪造的关节覆盖头部或宣称复现未移植的专有 shader。每个动作应显式包含默认睁眼权重或原事件权重，避免从睡眠切换后残留闭眼。不存在可验证的原始闭眼几何或姿态时，单独注明限制。
- 检查开始睡眠、循环睡眠、醒来及任何短时眨眼；对比前后视图和实际动画采样，确保开启视线跟随时不覆盖眼睑与瞬膜。GLB 变更后重新绑定 MOD 的 `baseSha`、按规定重写 VFM1 文件内的基础 SHA 并更新其 SHA-256；若动作顺序、名称与位移不变，VFM1 采样负载应逐字节保持不变。

### 不同来源编号的一组完整形态

不要把真实非 EM 角色伪造为 EM。目录 schema 1 的现有独立 EM 条目可声明
`sourceForms`（1–8 项）和 `sourceFormPrimary`（须为自身或其中一项的 ID）。
顶层 EM 仍是旧客户端的回退卡与收藏组 ID；它的名称、GLB、摘要仍只描述该形态。
新端折叠成一张卡，以 `sourceFormPrimary` 为代表，从同一查看页切换。
子项不得再嵌套或使用 `variantOf`。有实际 EM 时向子项填写真实 `id`/`em`；
非 EM 子形态的 `id=sourceId`，匹配 `ch[0-9]{2,5}(?:_[a-z0-9]{1,20}){0,2}`，省略 em。
现有鹭鹰龙信息位于 `catalog/info/em1164.json`，功能位于 `catalog/features/em1164.json`；旧 `catalog/groups/em1164.json` 为生成的完整兼容组：护鹭鹰龙锚点 `em1164_50`，普通鹭鹰龙 `ch07`，小鹭鹰龙 `ch04_900_0000`，`sourceFormPrimary=ch07`。列表按锚点 EM 族编号显示；内部实际来源、动作和缓存身份不变。
每项必须提供独立 GLB 文件、SHA、体积、发布标签，动作/骨骼/预设不继承。
各模型仍参与独立缓存、动作和姿势保存；非 EM 动作只走本地，经真实来源 ID 和
骨架指纹共同验证，不进入现有远程 EM 社区库。拒绝重复 ID 或 GLB 文件名。
集成前执行第 5 节完整目录生成及校验，
提交源素材时对每个完整形态用同一验证器验证资产。旧端 Schema 1 会忽略整个
额外组，继续读取其余目录，不把新角色误标成原 EM。

### 角色可定制外观

只为实际拥有配装/颜色数据的完整形态新增 `appearance`，绑定这份 GLB 的
`baseSha`，每个固定/配置展示词均有中文 `title` 和英文 `titleEn`。
`equipment` 每组必须有真实原样（id 为 original，不填 mode）和至少一个已验证的
`mods` 网格替换；选项共享一个 exclusiveGroup，以真实装备预制体组合为准，
不猜测同编号装备相同。要求行带原部件名、准确 show/hide、rig、SHA 并通过校验。
`colours` 写真实色彩默认值；配置有限允许色时给出 `allowed` 且包含默认值，
客户端只显示有限选项，不人为添加游戏不允许的自定义颜色。无约束组可输入颜色值。
`textureLayers` 引用真实节点和 primitive，`base` 与 `mask` 要为独立公开 PNG
附件（8 位无损 RGBA、同纵横比，可为不同分辨率）；`rgba` 严格按原通道映射，
不参与的填 null。UV0/UV1 必须与 GLB 目标材质 baseColorTexture.texCoord 一致；
源 UV1 遮罩不可随意烘到有多片重叠的 UV0。重烘底色到 UV1 时保留法线和 alpha。
中性 `base` 附件须未乘颜色；默认 GLB 的 baseColorTexture 必须已经烘好相同
默认颜色，未修改外观时不替换该材质。运行时用 linear RGB 按原工具的
`base * ∏ lerp(1, channelColour, channelMask)` 连乘，保留原透明和未蒙版区域；
这是客户端近似而非经证实的原游戏 shader。MDF 线性默认需转为 sRGB hex 供用户使用。
`eyes` 明确指定真正独立的左右眼材质节点或 primitive，不整模型调色或重写发光。
`palettePresets` 用实证源 MMI 对应材质的颜色集合；既定颜色只作用在对应材质/通道，
未指定的颜色恢复该形态的原值，不向其他皮肤或羽毛通道传播。源额外项如遮罩软化范围、
阈值及专有叠加公式尚未精确复现，不声称是游戏完全一致外观。
重新引用不同 GLB 后需重新验目标、SHA 和遮罩。本机外观设置按当前模型及装扮范围保存。可分享外观码采用稳定模型、装扮及色槽身份指纹，而非模型 SHA；
默认和恢复原样不触碰原始贴图，不会修改其他形态。非原生数据 不新增选项。

### 独立骨架挂载装备

配件有独立骨架时，**不要**塞进共享骨架网格 MOD，也不能删去未知的原权重。
完整形态可填 `attachedSkins`（schema 1、baseSha 对应当前真实 GLB）。每件配件需
验证并独立发布 skinned GLB（每皮肤≤256骨），`assets` 中给出实际稳定 id、
文件、SHA、长度、原预制体 parent、列主序 4×4 的局部 matrix、实际 nodes。只有原
prefab 无 socket 且 relative transform 真等于原根坐标时，才可写 parent 为
`@asset-root`（主模型的归一化根只作用一次）；目录值不接受猜测位置/比例。
`links` 每项 `from/to/bind`：从真实主模型关节世界矩阵到真实独立配件目标关节
世界矩阵，bind 使用来源的 rest 变换修正，公式 `W_target = W_from × bind`；
目标关节再变换为自身 parent 局部。优先按配件真实层级从父到子处理。无源依据不得
加链接走近似；可保留独立附件原层级和未驱动关节。只有确认存在的真实动作可在
`clips` 中写入“主动作原名 → 配件动作原名”，不会为未知物理生成伪动作。
`sets` 列合法原预制体组合，最多8件且总和≤128MiB；确有原配件时 `hideNodes`
才允许隐藏其真实默认网格，不得与局部 MOD 或永久隐藏部件争夺。原样用 `defaultSet`
指向能够完成验证的默认集合；失败/断网保留旧装备或基础模型。缺失链条物理、约束、
真实止点的绳带不要出现在目录中；显示的部分须明确其范围，不能声称整套已复现。每件附件另需真实 `role`：
`saddle` 鞍具、`rein` 缰绳、`weaponBag` 武器袋、`body` 已验证的独立装备部件、
`decoration` 其它装饰。客户端只为实际装具生成各自开关，并按形态和角色保持显隐独立。

#### 已验证的缰绳静态近似

只有真实缰绳原 GLB、原关节与 pin 对应、实际参考外观均验证过才可加 role=rein。
配件局部矩阵必须是所验证原 prefab 的根恒等方式；`chain` 包含真实原始
`joints`、相邻 `lengths`、从零起的 ordered `pins`（实际主骨及真实局部
`offset`）和经过原来源碰撞/模型表面及前侧两视角检查的 `restPreviewPositions`。
不得把游戏未求值的原直线链加入目录。客户端以可验静态形状配合真正锚点位移做
有限长度约束，隐藏鞍具不影响基体锚点。保留原网格与绳的长度分布，但**不是**
原游戏碰撞或动态物理。未知 runtime pin、动画过程额外穿模和多动作动态效果未移植。

不同真实组合可引用同一个附件 GLB 字节，但每个配置可以有不同源挂点和链约束；相同文件名必须同 release、size 及 SHA。禁止把一个鞍具的缰绳参考形状套到未经验证的另一鞍具。

外观的两类远程素材均可放独立 release：`appearance.releaseTag` 作用于外观 PNG；`attachedSkins.assets[].releaseTag` 只作用于该附件 GLB。没有显式 tag 时才回退为该形态 GLB 的原 release。三个形态资源各用自己真实的发布和校验配置，不复用、伪造 SHA 或定位。

### 鹭鹰龙及独立身体换装
换装身体不是一个可隐藏的网格 MOD。完整身体保留自己的 GLB、骨架、逆绑定矩阵、独立材质和真实颜色蒙版。把它与真实同套鞍具配置写入 `bodyProfiles` 与独立 `bodyAttachments`；原 `attachedSkins` 只保留普通身体用的装备，不得把特殊鞍具混入。两段用原主体 SHA 锁定；完整候选目录以紧凑 UTF-8 序列化后必须不超过 512 KiB，预留至少 32 KiB 容量。

- `bodyProfiles.schema:1` 只允许同绑定的 exact 复用。逐一核对有正权重的目标关节、原主体的实际同名节点、父子关系和原始逆绑定证据。原主体关节不必在原主体蒙皮调色板中，但必须是实际唯一变换；若只随父节点继承，不宣称恢复其独立物理。
- `schema:2` 可声明 `motionMode:local-rest-v1`、`rootJoint`、`translationJoints` 与 `attachmentCalibrationSha`。转移经验证的本地静止基准旋转差，保留目标原节长和缩放；只复制已证等绑坐标系的实际动画根位移，不猜位移比例。配件链接及缰绳 pin 以该目标身体的真实绑定基准校准，运行时从它的实时世界矩阵取变换。校准 SHA 必须等于目标身体 SHA。无来源依据的新增权重骨、不同父链、缺少物理或动画时不自动套原骸。
- `originalNodes` 为原身体可见且独立管理的网格。各 `variants` 仅列真实可见目标网格、完整正权重关节、该体特有配色和允许搭配的原生装备。每个真实套装都必须有唯一原配置与可核对文件。单文件限 96 MiB，完整一套连同身体限 128 MiB。切勿提供无匹配鞍具后产生断尾的假组合。
- `requiredNodes` 只记录实证保留的结构性外观（如遮住原剪裁的头尾护甲），用真实鞍具资源 ID → 网格名数组。关掉鞍具时只隐藏非结构鞍具；适用的缰绳与背袋仍独立。通过挂接前后正、侧图与代表动作抽帧确认鞍座真正消失，身体仍完整。静态/有限近似的缰绳不要标成游戏原版动态。
- 对每件真实资源保存大小、SHA256、来源与预览。提交前同时跑作者校验器、旧客户端/新版真解析器以及 GLB 实际骨架/正权重审计。无正权重证明或查不到真实套来源则留待适配，不给猜测的配置。

- `bodyProfiles.schema:3` 才能接真实额外动作。目标完整 GLB 中仅允许 `nativeAux.animatedNodes` 的原生 TRS 轨道，动作名与主角色的原始动作逐字对应；`nativeAux.restNodes` 只保留实际绑定姿态、挂点和原真实父链，不得冒充动态。不要改写主骨或把 650 份主动画复制进目标。可先烘游戏真实 JCNS 的额外局部骨结果，再由客户端在共享骨驱动前应用；这种烘焙仅随已验证的原动作，手调姿势时使用绑定姿态，不对外宣称交互实时物理。不能确认的正权重骨不得忽略或随意接到 root。

- 装备清单增长时，采用 `bodyConfiguration` 指向同项目公开 Release 中的真实 JSON 小文件，而不是任意远程网址。主目录指针须给 `schema:1, baseSha, releaseTag, file, size, sha`；独立文件根仅含 `schema:1, baseSha, bodyProfiles, bodyAttachments`。索引、每个 EM 组与兼容完整目录各限 512 KiB，独立换装文件限 768 KiB；旧客户端忽略指针并保留 11 套普通装备；加载失败不损坏已有模型或普通目录。验证 SHA 后再发布主指针，别将大 GLB、Base64 图片或私密材料塞进 JSON。


### 薄毛片、Alpha Cutoff 与局部阴影
先查原始 MDF 的 `BaseTwoSideEnable`、`BaseAlphaTestEnable` / `AlphaTest_Ref`、原始透明遮罩通道（例如 ATOS）与 AO 通道。不要以一套固定 cutoff 批量替代所有材质。真正的 alpha test 用 glTF `MASK` 和来源参数；需要渐变透明的眼盖或贴花保留 `BLEND`，不要把透明处误绘成实心黑片。AO 若因原材质语义和 glTF 默认 AO 不等价而严重过深，先检查原正确通道与着色公式；仅对确认错误的材质调整/关闭 glTF occlusion 强度，保留实际纹理与其他材质，注明近似。

材质修好后若仍有重叠羽片或几何薄片自遮挡，固定相机/动作/光线输出“保留阴影”和“精确节点去阴影”两张图。只给在对比中证实有假黑块的真实唯一 renderable 加 `noShadowNodes`（最多 32 个、逐字匹配真实 GLB 节点名、必须有可见 mesh primitive）。这个字段与全局场景阴影开关无关；该节点不再投射/接收阴影，其他角色和皮肤仍照常。独立替换身体按 `bodyProfiles.variants[].noShadowNodes` 指定自身精确节点，不借用原身体名称。若一个节点合并全身，先证实局部设置可接受或保持问题待修，不虚称按羽毛粒度关闭。

仅修改材质 JSON 的更新也会产生新 GLB SHA。应验证 BIN、动画、骨架和几何不变，使用新的独立 Release 文件名和实际字节 SHA/长度，更新依赖原 SHA 的外观／装备／换装清单和 sidecar 指针；不要覆盖已发附件或沿用过期哈希。新旧客户端能同时读普通主目录，旧客户端忽略精确阴影选项。

### 较多配色材质的移动端预算
可登记至多 12 个真实纹理绑定（每个 mesh 节点 / primitive 均唯一），不等于 12 张纹理总能同时完整解码。先核对原 PNG 长宽、UV 和 RGBA 遮罩，保留原尺寸以及模型内的原始完整材质；默认未染色不生成任何覆盖纹理。编辑或应用色盘时，只有改色的绑定计入总输出预算 6,291,456 像素（RGBA 约 24 MiB；不含 GPU mipmap）。未超过时保留源尺寸；超过时保持纵横比和归一 UV，优先限制较大贴图最大边长，较小贴图不降级。控制的实际色层增减与解析后的纹理尺寸是不同限制，不要通过复制绑定、错用 UV 或篡改源遮罩绕过。测试同时改所有色道，确认实际材质槽数量、alpha 边缘不跑偏，并检查内存。

- bodyProfiles.schema:3 可明确标注源预制体没有可见独立鞍具：saddleMode:none（没有独立可见鞍具）或 integrated（真实骑乘座并入该身体，不能独立隐藏）；省略默认为 separate，必须有真实同套 saddle 资源。仅凭空引用／微型占位网格不要虚造开关。none/integrated 下不接受 saddle 资源，实际存在的缰绳、武器袋等继续独立显隐。

## 目录维护

分别编辑 EM 的 info 身份数据及 features 功能数据，使用 [目录生成和校验工具](../tools/catalog/README.md) 重建索引及兼容目录。着色、物理和预览规范见 [文档总览](../docs/README.md)。

补充接口：

- [原始纹理火焰材质](../docs/rendering/FIRE_CARDS.md)
- [源参数物理](../docs/physics/SOURCE_PHYSICS.md)及[投稿配置](../docs/physics/PHYSICS_CONTRIBUTOR_ADDENDUM.md)
- [预览根缩放校正](../docs/rendering/PREVIEW_SCALE.md)
- [动作验收](../docs/validation/VALIDATION_20261224_ACTIONS.md)
- [鹭鹰龙材质](../docs/validation/SEIKRET_MATERIALS.md)与[物理验收](../docs/validation/SEIKRET_PHYSICS.md)

外观自定义组合按本文色槽、原始 UV、遮罩及配件校准规范提交；不因文件重排改变现有外观码或原资源身份。


## 7. 功能接口

### 7.1 原参数物理

在独立换装配置内，基础体使用 `bodyProfiles.physics`，特殊身体使用 `bodyProfiles.variants[].physics`。引用字段必须恰好为：

| 字段 | 类型及要求 |
|---|---|
| schema | 整数 1 |
| assetSha | 当前实际 GLB 的 64 位小写 SHA-256 |
| releaseTag | 已验证 Release 标签，长度 1–80 |
| file | 合法 JSON 文件基本名，不含路径或外部 URL |
| size | 整数 2–65536，配置实际字节数 |
| sha | 配置实际 64 位小写 SHA-256 |
| defaultEnabled | 布尔，必填，仅验证通过的链组可默认启用 |

独立配置 `schema=1`、`mode=source-parameter-reconstruction-v1`，必须绑定实际 bodyId 与 assetSha；chains 1–32 组，每组实际节点 2–16，非末端驱动节点不得重复。仅对经原始层级、正权重和动画通道校验的骨链启用，不覆盖原动作骨骼；独立身体要求已核实的辅助静止骨。详细字段、阈值、原源文件版本、120Hz 求解及边界见 [物理投稿规范](../docs/physics/PHYSICS_CONTRIBUTOR_ADDENDUM.md)。下载、SHA、身份或骨架校验失败不应用；仅完全匹配的内置配置可作为后备。播放设置可关闭物理；暂停、姿势编辑、切换动作或模型及异常时间间隔时重置。当前仅已验证的普通体、0090、0100、0140，八组链。其他未证实的碰撞、布料、链接及专用引擎算法不宣称复刻。

### 7.2 火焰材质及原始动作缩放

`fireCards` 为可选 1–4 项数组，每项 `node`（实际可见节点）、`primitive`（0–31）、`baseImage/noiseImage`（0–255 且不同）、`baseSha/noiseSha`（64 位小写 SHA-256）、`tile`（0.01–8）、`rate`（−2–2）、`intensity`（0–8）、`alpha`（0–4）、`cutoff`（0–1）。原 primitive 的 UV0 与 baseColorTexture 必须精确对应；图像为内嵌 PNG，单边 2–1024 像素、每图≤4 MiB，不同图总解码量≤2,097,152 像素。仅作用于真实原纹理绑定，错误配置或设备不支持时保留静态外观。原纹理滚动是近似材质公式，和独立物理链不是同一功能。

`previewScale` 可选对象包含 `baseSha`（实际 GLB）、`root`（唯一整模根骨）、`clips`（1–32 个唯一原动作内部名）。仅在源 glTF 可证明极端且恒定的整模缩放时使用；运行时要求正行列式、绑定相对均匀比例 0.005–0.02，仅预览恢复绑定缩放，保持原位移和旋转。「播放设置 → 原始动作缩放」开启停用校正，不修改文件、其他动作、社区动作或姿势。

### 7.3 外观码 VCP1

仅承载真实色槽，不传模型文件、装备、动作或个人信息。先选择匹配模型、身体及装备，再打开自定义外观的配色管理。码前缀 `VCP1-`，后为无填充 Base64URL，最长 110 字符（导入允许最多 8 个额外首尾空白字符）。

二进制：12 字节身份指纹；1–20 个按色槽 ID 字典序排列的三字节 RGB；4 字节大端 CRC32。指纹为 SHA-256 的前 12 字节；依次处理固定字串 `Valstrax/VCP1`、实际模型 ID、当前身体/装备选择身份字串、排序后的色槽 ID；每段 UTF-8 前写 4 字节大端长度。仅资源 SHA 更新不失效。CRC32 用于检错，不是签名。导入必须符合当前身份、全部实际色槽和允许色限制；无效字符、非规范编码、错位或异常长度不会应用。

本机配色 JSON 版本 1，包含 `version/model/revision/outfit/outfitRevision/colours` 六字段；revision 为 64 位十六进制 SHA，独立身体缺省时 outfitRevision 可为空；colours 为全部实际颜色槽的 `#RRGGBB`，无额外字段，最大 16384 字符。原始贴图、当前身体与装备不因默认颜色恢复而被修改。配色仅在真实外观控制配置存在时提供。

实际转换与验证见 [渲染规范](../docs/rendering/FIRE_CARDS.md)、[物理规范](../docs/physics/SOURCE_PHYSICS.md)、[预览缩放](../docs/rendering/PREVIEW_SCALE.md)、[动作验证](../docs/validation/VALIDATION_20261224_ACTIONS.md)、[材质验证](../docs/validation/SEIKRET_MATERIALS.md)。普通用户操作见 [使用手册](../docs/USER_GUIDE.md)。

## 可选原始模型功能

- `eyeVisibility` 绑定当前 GLB 的 `baseSha`。`openNodes` 和 `closedNodes` 仅填原模型的独立眼睑网格；闭眼网格同时列入 `hiddenNodes`，旧客户端保持默认睁眼。两个集合不得重叠或与 MOD、换装及其他状态控制冲突。按源动画完整名称、原始帧率 `sourceFps` 和闭眼帧区间 `clips` 编写；区间不得超过实际动画。不得推测未验证的动画名称、闭眼时机或眼睑结构。可选 `blinkPattern` 仅接受原游戏已验证的两组时长参数，由用户主动开启，默认不替代原始动画状态。
- `visibilityModes` 适用于基础 GLB 已有的可移除网格。每项使用 `id/title/baseSha/hideNodes/defaultEnabled`；SHA 等于当前基础 GLB，隐藏集合包含 1–128 个唯一实际网格。不得隐藏静态隐藏节点、动态眼部、其他 MOD 或可替换身体控制的部件。切换仅改变原模型网格的可见性，可恢复原部件；不增加虚构模型附件。旧客户端忽略此独立功能字段。
- 独立模型可使用顶层 `physics` 描述符：`schema:1, assetSha, releaseTag, file, size, sha, defaultEnabled`。配置为同仓库 Release 内不超过 65536 字节的 JSON，须完整校验后再更新指针。拒绝模型 SHA、骨架关系、源配置或动画通道不匹配。带 `allowConstantAuthored` 的独立配置须校验原动画所有目标骨骼含终端的旋转与缩放键在各个动作内恒定、无平移通道；不得覆盖变化的原始动作。源参数重建不等于复制原游戏物理解算器，碰撞及未知参数不得编造。
- 功能描述符均位于对应 EM 的 features JSON，不更改信息索引字段、不新增不兼容的 `mods.kind`。基础 GLB 变更后必须重新验证各项 SHA 绑定的功能。
- 具有 `motionSplit` 的模型如需启用物理，保留顶层完整 GLB 的 `physics`，并在 `motionSplit.physics` 提供独立描述符，`assetSha` 为快速加载底模 SHA，默认开关与完整模型一致。配置仅允许同一原始骨链的精确重绑定；逐项核对静态骨架、网格、材质、贴图、全部分离动作目标与 SHA，不允许驱动骨骼覆盖已存在的动作轨道。旧客户端回退完整 GLB 及原物理配置；不支持此接口的其他功能仍不得自动迁移。
- 同一怪物的不同作品模型保持各自真实模型 ID、SHA、下载缓存与同作品变种关系。`editions.json` 是独立展示分组文件，`schema:1`、`models` 数组项含 `id/family/edition`。family 为已存在且自映射的稳定根模型 ID，不按名称或外观推断作品来源；新增作品版本不得覆盖旧模型 ID。旧客户端忽略该文件。使用 `python monster-models/validate_editions.py monster-models/catalog.json monster-models/editions.json` 校验。

## 毛发覆盖材质

`furCoverage` 为可选的本地渲染能力声明，只填写 schema=1、实际 GLB 的 baseSha 以及 1–8 个唯一、真实的标记材质名称。标记材质使用 `valstrax.furCoverage.v1.` 前缀、extras.valstraxFurCoverage=1、MASK/alphaCutoff=0.5；覆盖值保留于内嵌 RGBA PNG 的 alpha，不把透明范围扩大为普通不透明材质。验证实际 GLB 材质参数、UV1 覆盖贴图、UV0 法线、受支持的顶点和内嵌纹理。仅调用客户端预编译的固定实现；不从远程加载 shader 代码或任意着色参数。旧客户端按原 MASK 处理。不推测未还原的源游戏动态特效。资产更新必须重新校验 SHA 绑定的物理、位移与覆盖配置，保持其它目录信息。


## 8. 快速底模、分离动作与随从

- [大型动作库拆分规范](../docs/rendering/MOTION_SPLIT.md)：完整 GLB 保留兼容，快速 GLB 内置动作索引，独立 VSM1 ZIP 分组按需下载；提供双 SHA 锁定的物理描述符。
- [随从资源规范](companions/README.md)：非 EM 随从使用独立稳定身份、独立 feature 文件、槽位化装备与色层校验。
- [背景音乐配置](music/README.md)：独立音频目录、格式校验与怪物绑定。
- [故障排查与回归](../docs/TROUBLESHOOTING.md)：按源数据、转换、下载校验、运行时和交互分阶段定位。
