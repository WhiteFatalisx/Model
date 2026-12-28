# 原参数物理投稿接口

当前接口与验收约束；下方保留参数语义，历史数值测试限定于所列资源。
# Source-parameter physics (optional)
A portable runtime reconstruction of **verified original game parameters**, not the original RE Engine solver. Do not label as authentic complete source physics.

## Submit the evidence before enabling
1. Keep exact game chain2 version and source filename/hash (do not merge v13 and v14), parser revision, source gravity/damping/angle limits/radii and constraints. No invented wind, no arbitrary sway.
2. Resolve terminal name hash uniquely against the exact distributed GLB, use verified parent closure and original group nodeCount. Confirm positive skin influence and immutable original rest length; list nonterminal driven names only when absent from all authored rotation, translation and scale channels. Independent body variants must additionally satisfy their nativeAux.restNodes / aux animation verifier. Never apply another outfit's chain.
3. Collision and link data require actual source bone mapping, shape/radii/transforms, filter semantics and matching attachment state. For unknown CLSP, collision filters, jiggle, link or unsupported native drivers, leave the group disabled. If physics engine equation/basis is unresolved, retain the data and document bounded approximation; don't claim exact original engine evaluation.
4. Test actual source animation samples, pose switch, pause, edit and large-dt reset, finite matrices, exact pin and rest-length errors. Inspect visual results and Android hardware when available. Default on only verified chains; user may turn off in playback settings. In pose edit/community/paused mode restore authored bones, do not bake physics.

## Remote descriptor
Top-level physics for standalone full-body GLBs, bodyProfiles.physics for base and bodyProfiles.variants[i].physics for independent body assets, or motionSplit.physics for a validated split revision:
{"schema":1,"assetSha":"<exact 64-char GLB sha256>","releaseTag":"<existing trusted release>","file":"<JSON basename>","size":1234,"sha":"<exact JSON sha256>","defaultEnabled":true}
Asset and config are immutable SHA-pinned. Use the existing trusted release downloader and offline bundled fallback only for exact matching assets. Unknown or mismatched config must disable simulation. Existing older clients may ignore optional references. Generic full models use the top-level descriptor. Split physics requires both full and split references, identical parameters except assetSha, matching defaults, static equivalence and no authored driven targets; see [motion split](../rendering/MOTION_SPLIT.md).

# Config schema v1
Required: schema=1; mode=source-parameter-reconstruction-v1; bodyId; assetSha; defaultEnabled; colliders=[] (this implementation only accepts proven no-collision groups); chains[] (1..32). Per-chain joints[] (ordered 2..16), anchorParent, pinIndex=0, lengths[n-1] positive metres, gravity[3], damping [0..1], gravityFactors[n], radius[n], angleLimits[n-1], retain source path/hash/version and original source data in evidence. Pinned first node to current authored FK is inferred portable behavior; original angle direction quaternion retained but not used as genuine cone basis. Explicit 20-degree safety cap and velocity cap are runtime portability bounds, not source parameters. Write rotations only and preserve local translations, no native physics data or particles invented.

Validation checklist: verify remote byte count + SHA and exact target GLB hash at read, parent hierarchy and rest length within calibrated tolerance, all driven names unanimated or verified auxiliary rest-only, bounded values, 120Hz fixed substeps, clear state on seek/form/action/pause, manual pose untouched. Source CLSP v3 / filter behavior not proven: preserve evidence, disabled groups. Historical Seikret forms (0000,0090,0100,0140) were verified with two actual source action stimuli, 976 solver frames; no Android GPU visual proof in this numerical test.

## Motion split V2

For fixed-body split resources, the [V2 contract](../rendering/MOTION_SPLIT.md) supports an exact source-parameter profile with splitSourceSha and per-decoded-clip arbitration. V1 keeps the strict no-overlap rule. Any unsupported translation/scale or length conflict suspends the affected chain only; bounded rotation corrections are not native game collider reproduction.
