# 快速底模与动作组转换

遵循 [V2 拆分规范](../../docs/rendering/MOTION_SPLIT.md)。

```sh
python tools/motion-split/build_feature_split.py source.glb entry.json output Model_QuickLoad_v2 release-tag --source-physics source-physics.json
```

原 GLB 与 entry.json 不被修改。原始模型完整保留；生成快速底模、VSM1 分组、精确绑定的眼睛/显隐/可选物理配置、动作和物理覆盖审计。无物理时省略 --source-physics。已有 V1 可继续使用 split_glb.py 与 pack_remote_groups.py。输出须由投稿校验器与客户端共同验证，转换脚本不替代实际材质、动作或碰撞视觉验收。

测试（合成资源，不含游戏资产）：

```sh
python tools/motion-split/test_feature_split.py -q
```
