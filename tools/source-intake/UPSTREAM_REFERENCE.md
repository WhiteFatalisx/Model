# 转换参考核查与作者规范补充

参考项目：https://github.com/OLYJNO/MH-studio ，目标 commit 334d0d294952f20f1180b07d605cc0950e947900，tree 68bf69c061afa09aecb9a0af0c870e6475eb8f19。未发现项目根 LICENSE；此次仅作格式和工作流参考，不搬运源码、程序、游戏素材或UI。使用现有已获授权的转换器及各自许可组件。

## 参考实现和边界

- World: [convert.py](https://github.com/OLYJNO/MH-studio/blob/334d0d294952f20f1180b07d605cc0950e947900/tools/re_convert/convert.py) blob 82d4dc52f356a5cc06b6d82690f57360c450bc64，MOD3/MRL3/TEX、LMT 到 GLB。可选挖眼洞、丢眼皮、原位播放、尾部回循环和曲线滤波不能用于无损基础资产。眼皮应保存原几何并在确证条件下默认隐藏/可选显隐；保存 visibleCondition 原值、不猜所有怪物；100区段正常补片不能误删。[lmt.py](https://github.com/OLYJNO/MH-studio/blob/334d0d294952f20f1180b07d605cc0950e947900/tools/re_convert/lmt.py) blob baf7f94d4f2bd5834ad870845bf2dec37567d438 读取动画路径和帧数，未看到原版TIML显隐语义解码。
- 眨眼：[gltf-pet.ts](https://github.com/OLYJNO/MH-studio/blob/334d0d294952f20f1180b07d605cc0950e947900/src/preview/gltf-pet.ts) blob ad4a2893b59e6e5dc5b4b5c413e9a852fb0c86f4 第563–573行是编辑器随机3–9秒、0.14秒显眼皮，不代表原游戏周期；motion.ts的150ms手动预览也不是原版。不得标注原版眨眼或睡眠。
- Rise: [motion_studio.py](https://github.com/OLYJNO/MH-studio/blob/334d0d294952f20f1180b07d605cc0950e947900/tools/motion_studio.py) blob fdbaca0bd9aeac81e46679308b63fdceb57093fe 2624–2749 行为几何→动作→可选物理 staging；[mot_glb.py](https://github.com/OLYJNO/MH-studio/blob/334d0d294952f20f1180b07d605cc0950e947900/tools/re_rise/mot_glb.py) blob 09784cc30a63514e5a35a7d4be50fa0d2828c14c 默认剥离根位移；显式保留也涉及相对化/Y锁定等策略，不能当完全原始。现有可靠原动画转换为主。
- Wilds: [convert_batch.py](https://github.com/OLYJNO/MH-studio/blob/334d0d294952f20f1180b07d605cc0950e947900/tools/re_rise/convert_batch.py) blob 1ce4a21be0a5873f91163cbedee4c58c76326bd9 针对.mesh.241111606 和 chain2.14。依实际类别ch90/ch91/ch07寻找几何、streaming、MDF/纹理及动作，共用动作须声明来源及骨骼匹配；不能凭EM号拼路径猜模型文件。
- [ctc.py](https://github.com/OLYJNO/MH-studio/blob/334d0d294952f20f1180b07d605cc0950e947900/tools/re_rise/ctc.py) blob e13244412be6972d7deff0fdd20572e0252e72d2 及 legacy_chain_bake 是离线重建，不是原引擎移植。保留所有原始参数，重建限定有证据的骨骼与当前动作轨覆盖状态。
- 借鉴私有完整源库存、几何/动作/物理逐阶段验收、失败保留独立候选但不能发布、最终文件原子更新、显示实际模型身份和轨匹配报告。不执行或导入第三方工作坊。

## 实时参数

[运动页面源码 motion.ts](https://github.com/OLYJNO/MH-studio/blob/334d0d294952f20f1180b07d605cc0950e947900/src/motion.ts) blob 8e0aa5fd0e10f323aafcc855c97ed091abc64e20 与 [motion.html](https://github.com/OLYJNO/MH-studio/blob/334d0d294952f20f1180b07d605cc0950e947900/motion.html) 实际支持：

- 叠加层浓度0–1（仅真实叠加层）、法线强度0–2.5、金属/粗糙度0–1、透射倍率0–1.5（仅有透射材质）、双面渲染。加载快照作为对照；导出参数与预览绝对值不可混用，原值接近零不做除法。
- 原物理参数独立；编辑器强度0–150%。地面碰撞和毛发顶点夹地是非原版辅助（默认关）。依当前动作轨判定可用链，不覆盖原始变化轨。
- 动画平滑σ0–250ms可选预览，不覆盖原始轨。腿IK、脚锁、脚底闭环、脚掌限幅等属于预览重建，默认关闭，不能称原游戏默认。地形/网格/光照是展示环境，不是怪物源参数。
- 私有 realtime_controls.py 只生成实际材质参数、可验证部件、校验物理 profile 的能力清单。每控件存目标、实际GLB值、单位、安全范围、证据和待实现状态；现有客户端已实现经校验物理开关等，其他slider是后续建议。未能建立材质和原始参数映射时明确未解，不标成原始值；无透射的模型不生成透射控件。所有控制属于派生预览，不覆盖原始值。
 
## 验证要求

使用合成测试核验安全解包、SHA复核、真实 MOTLIST 别名和运动树分类，以及公开摘要字段白名单。实际投稿须在本地保留完整原始文件和源清单，以真实模型身份、原始动作指针及导出 GLB 的 SHA 建立映射；未映射的源动作槽应逐项区分别名、事件、局部动作或缺项。私人核验记录不得随公开摘要一同提交。
