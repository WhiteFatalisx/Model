# EM 目录生成与校验

本工具以真实 EM 族为文件名迁移、组装、校验 v2 双分区和所有旧版派生文件。适用于 v2 目录接口；生成的 v1 与完整目录保留给兼容客户端。

## 文件与编辑规则

- **作者入口**：monster-models/catalog/info/emNNN.json 与 features/emNNN.json。每族必须双文件齐全，所有 info 与 features 对象的 id、sha 与嵌套 sourceForms 顺序精确匹配。新增未知功能字段写 features。
- `info` 内 `title` 为游戏中文名，`detail` 为中文学名译名；依对应怪物的萌娘百科条目核对，仅写生物学名，不增加形态修饰，未有明确译名不改旧值。名称调整不得变更 `id`、`sha`、`file`、功能分区或下载记录。
- **派生文件，禁止人工编辑**：catalog/index-v2.json、catalog/index.json、catalog/groups/emNNN.json、catalog.json。它们同时生成，分别适配新版、v1 与旧完整目录。
- 所有分区、组、摘要与旧完整目录实行 512 KiB 上限，文件的 SHA-256 以实际 UTF-8 字节计算。正文配置不嵌入大二进制图片或 GLB。

格式：info、features 及派生 groups 使用 UTF-8、LF、2 个空格缩进和末尾换行；info 遵循固定 ROW_ORDER，features 行 id、sha 优先，剩余键字典序，sourceForms 固定最后，递归同规则；任意通用嵌套对象键排序、数组保持原顺序。派生 v1/v2 索引和旧兼容文件保持紧凑。不同生成实现必须用各自实际输出字节重算全部指针。

## 命令

在仓库根目录执行：

首次迁移旧完整目录（输出为独立暂存目录）：

```sh
python tools/catalog/split_catalog.py split monster-models/catalog.json ./catalog-staging
python tools/catalog/split_catalog.py verify ./catalog-staging
```

日常维护只修改相应 info/features 对文件，然后：

```sh
python tools/catalog/split_catalog.py assemble monster-models
python tools/catalog/split_catalog.py verify monster-models
python monster-models/validate_submission.py monster-models/catalog.json --catalog-only
```

可为 assemble 指定独立输出目录。新增族同时新建合法 EM 名称的两个分区；删除族移除双分区，生成器清理对应派生旧组，不能删除无关资源。verify 拒绝缺分区、身份/SHA不匹配、顺序或层级变化、跨区字段重复、篡改字节及新旧目录漂移。未知功能字段完整保留。将双 canonical 分区与所有派生文件同一次仓库提交。

`python tools/catalog/test_catalog_v2.py monster-models` 可运行真实目录及负样本测试（测试在临时目录运行，不改仓库）；完整模型资产仍使用对应资源验证器。

随从与音乐目录不属于 EM 生成器输入，分别参见 [随从规范](../../monster-models/companions/README.md) 和 [音乐规范](../../monster-models/music/README.md)。快速加载、动作分组、物理与外观依赖写入 features，不在 info 增加技术字段。

## 校验例

直接使用 [EM080 信息文件](../../monster-models/catalog/info/em080.json)及[功能文件](../../monster-models/catalog/features/em080.json)了解当前结构。下载该族 Release 附件至独立 assets 文件夹后，运行 `python monster-models/validate_submission.py monster-models/catalog/groups/em080.json ./assets`。不要以单独 info 或 features 作为完整资产校验输入。

附加回归检查（仓库根目录）：

```sh
python tools/catalog/test_godot_skin8.py monster-models
python tools/catalog/test_skin_influence_audit.py
python tools/catalog/test_source_effect.py
```
