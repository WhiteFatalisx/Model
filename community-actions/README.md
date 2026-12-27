# Valstrax 社区动作库

本目录存放与怪猎模型图鉴兼容的独立骨骼动作与静态姿势。动作使用 VMA 1 格式，按怪物的**完整模型 ID**分类；不同变种分别使用对应目录。模型素材仍在 Model 仓库的 Release，社区动作不应附带完整模型、纹理、MOD 或 Blender 工程。

## 目录

- catalog.json：软件读取的社区动作目录，初始可为空。
- <monsterId>/<id>.vma：单一独立动作。例如 em086_05/rest_pose.vma。
- action.schema.json、catalog.schema.json：数据接口定义。
- valstrax_action_export.py：Blender 导出插件（4.2+）及命令行骨架签名、动作校验。
- validate_catalog.py：提交前检查文件路径、元数据和 SHA-256。

## 使用 Blender 制作动作

1. 从 [模型目录](../monster-models/catalog.json) 找到目标模型完整 ID，下载对应 Release 中的基础 GLB（不是可选 MOD）。
2. 在 Blender 中导入该 GLB，选择其骨架。保留原关节名称及父子关系；可自由制作动作、调整骨骼姿势或使用会被烘焙到骨骼的约束。对其他 .blend 工程，先将动作重定向到该 GLB 的骨架。
3. 在 Blender「偏好设置 → 插件 → 从磁盘安装」安装 [valstrax_action_export.py](./valstrax_action_export.py)，启用 Valstrax 动作导出插件。
4. 选中目标骨架（多骨架模型选中所有相关骨架），使用「文件 → 导出 → Valstrax 动作 (.vma)」。输入同一个基础 GLB 的路径、完整模型 ID、动作名称、作者与采样设置。默认 30 FPS，普通动画按所选帧范围烘焙；选择「仅导出当前姿势」将输出单帧静态姿势。
5. 在单怪或沙盒观察页打开「动作 → 导入动作」选择 .vma。可保存并重复使用，选择原版动作可退出自定义姿势；社区文件不会覆盖基础模型或原版动作。

Android 不读取 .blend 运行 Blender 驱动器。导出插件对选定帧进行求值，将约束产生的骨骼结果转换回原始 GLB 骨骼局部坐标系。导出时不编辑原有动作、骨架或网格。材质、形变顶点、特效、模拟或其他非骨骼通道不在 VMA 1 范围内。

## 手机制作与导入

姿势工具支持调整骨骼、保存姿势、动作录制和关键帧预览；导出 VMA 后可通过动作入口导入。分享前使用目标完整基础 GLB 校验骨架指纹；快速底模必须保持相同静态骨架。恢复原生动作前保存编辑结果。

## VMA 1 接口

UTF-8 JSON，不包含脚本或可执行代码。以秒为时间单位。duration: 0 表示单帧定格。loop 是初始循环选项。骨骼的旋转为 xyzw 单位四元数；平移、旋转、缩放均为原基础 GLB 的**绝对局部 TRS**（父级坐标系），不是 Blender matrix_basis、世界坐标或相对叠加值。每个通道可有独立时间轴。不提供的骨骼或通道使用基础 GLB 的绑定局部姿态。

示例结构（签名、骨名和数值需替换为真实导出结果）：

~~~json
{
  "schema": 1,
  "monsterId": "em086_05",
  "rigSha256": "REPLACE_WITH_ACTUAL_RIG_SHA256",
  "title": "自定义姿势",
  "author": "作者",
  "duration": 1.0,
  "loop": true,
  "tracks": [{
    "bone": "REPLACE_WITH_ACTUAL_JOINT_NAME",
    "rotation": {
      "times": [0.0, 1.0],
      "values": [0, 0, 0, 1, 0, 0.2, 0, 0.9797959]
    }
  }]
}
~~~

校验约束：

- 同一骨骼仅出现一次，只允许基础 GLB 的真实 skin joint。每个轨道至少一个通道。
- 时间必须严格递增，位于 [0, duration]，通道值数组长度分别为时间键数的 3、4、3 倍。平移和缩放线性插值；旋转使用最短弧四元数插值。单键或端点外保持端点姿态。
- 数值必须有限；四元数平方模在 0.98–1.02 之间；绝对平移分量不超过 100000；缩放绝对值介于 1e-6 与 1000，相邻缩放键不得异号。
- 单文件最大 16 MiB；最多 1024 个骨骼轨道、总计 200000 个时间键、最长 600 秒。建议 30 FPS 并去除未改变通道；不够时缩短或降低采样率。
- 严禁复制未知骨骼名、使用不兼容模型指纹、提供额外网格、路径穿越或可执行脚本。

### 骨架指纹

rigSha256 不使用整个 GLB 文件的 SHA-256。模型仅更新材质、动画或闭眼修复而骨架不变时，已投稿动作仍兼容。

对以下精确二进制流计算 SHA-256：

1. ASCII VMA-RIG-1 后跟一个零字节；uint32 LE 写入所有 skin.joints 节点索引去重后的数量。
2. 每个真实关节必须有非空且全模型唯一的名称。按照关节名 UTF-8 字节无符号字典序排列。
3. 对每个关节，写 uint32 LE 根到关节的节点路径长度（含首尾）。按此路径写各节点：uint32 LE 名称 UTF-8 字节长度，名称原始 UTF-8 字节（无名祖先可为空）。
4. 若节点使用 glTF matrix，写 ASCII M 及原始列主序 16 个 float32 LE；否则写 ASCII T 及 translation 3、rotation xyzw 4、scale 3 个 float32 LE，缺省值分别为 0、单位四元数和 1。-0 统一为 +0，不归一化源旋转值。拒绝多父节点、循环、不合法索引及非有限值。

## 投稿与目录更新

1. 使用实际基础 GLB 校验动作：

   ~~~sh
   python3 valstrax_action_export.py --base <base.glb> --action <id.vma>
   ~~~

   不带 --action 可输出该基础模型的骨架指纹。

2. 将动作文件放入 <monsterId>/<id>.vma。ID 只能包含 ASCII 字母、数字、下划线与连字符，长度 1–80；不得覆盖别人的动作 ID。

3. 在 catalog.json 的 actions 增加条目。只有目录中列出且 SHA-256 和大小匹配的文件会被客户端识别。示例：

   ~~~json
   {
     "id": "rest_pose",
     "monsterId": "em086_05",
     "title": "自定义姿势",
     "author": "作者",
     "file": "em086_05/rest_pose.vma",
     "size": 1024,
     "sha256": "REPLACE_WITH_ACTUAL_FILE_SHA256",
     "rigSha256": "REPLACE_WITH_ACTUAL_RIG_SHA256"
   }
   ~~~

4. 运行 python3 validate_catalog.py 检查实际文件、目录记录、路径、元数据和校验值。提交前在软件内验证单帧、播放、循环、暂停、回到原版动作及对应模型的所有可选形态。不支持直接重写其他用户的投稿；提交 PR 或交由仓库维护者审核。

5. 公开投稿前确保作者有权分享该动作；提交不包含原始游戏素材、凭证、个人本地路径或任意外部下载地址。维护者合并后，在软件中刷新社区动作列表即可。
