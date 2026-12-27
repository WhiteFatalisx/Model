# 原始根位移与完整动作资产升级 / Native root translation

`inlineDisplacement` is an optional feature for exact, SHA-bound native GLBs:
`{"baseSha":"<model SHA>","nodes":["Root"]}`. Nodes are actual Y-up local
unique authored translation-channel transforms that are actual skin-joint ancestors. The source root may be unweighted (as in Rise). Do not select balancing or unrelated limb joints. Enabled preserves the
authored native translation, rotation and scale; disabled holds local X/Z at
the actual clip's first sample, preserving Y and all rotation/scale. Do not
provide a separate additive VFM `rootMotion` for the same baked displacement.
Unconfigured models and old VFM assets remain unchanged.

The checked Fatalis revision uses the optional feature-only `motionUpgrade`
record {baseSha,sha,size,file,releaseTag,nodes}. The old canonical asset and
legacy MODE SHA remain in the catalog for older readers. A supporting client
validates both pinned revisions, resolves the full group under its original
index identity, and selects the new SHA-specific file/cache with root-lock
settings and legacy mode bases remapped only after verifying the same static
rig. An unsupported reader ignores the feature. A malformed upgrade preserves
the old config; a failed upgraded download reports an error, never combines
new configuration with the old cache. No duplicate new catalog model ID is
introduced. The source validator checks old/new actual files and exact
non-animation geometry, skins, material definitions and static bytes, as
well as the known root joints and all 649 direct-source actions.

当前 Godot 使用保持源 TRS 的根位移开关与适配的 VFM 资源。快速底模仅在兼容条件满足时迁移位移配置，参阅 [分离动作规范](MOTION_SPLIT.md)。历史资产更新记录保留为兼容依据。
