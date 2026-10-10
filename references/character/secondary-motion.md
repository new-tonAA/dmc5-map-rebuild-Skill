# 衣摆/头发不飘：先查数据，不猜动画

可执行的完整原游戏chain→UE模拟→顶点／画面验收步骤见 [chain-pipeline.md](chain-pipeline.md)，工具实物／参数在 [toolkit.md](toolkit.md)，native集成在 [native-integration.md](native-integration.md)。下列“入口定位”保留为历史阶段；当前九条大衣链已实现，其他服装／头发仍有明确待办。

作者UE包没有模拟参数/完整衣服动画时，按 [../local-game-sources.md](../local-game-sources.md) 直接查本地原游戏的角色资源和骨链数据。参考UE实现不是原游戏资源完整性的证明，也不应因它缺参数就停止调查或猜UE物理值。

“衣服动画”可能指三类不同内容：

1. 主动画已经带可变化的衣摆骨local轨道：绑定/转换正确后应该按轨道动。
2. 主动画衣摆local轨道恒定、骨骼继承Hip等父级动作：衣服跟身体移动，但没有独立滞后/弹性/摆动。
3. 二次运动：骨骼链物理、AnimDynamics/RigidBody/post-process或Chaos Cloth在主动画之后修改骨骼/顶点。动画导入不会自动迁移这些运行时系统。

## 分层检查

1. 源轨道：`scripts/character/audit_tracks.py --pattern '^Coat' --metadata ...`分别看local T/Q/S；查compressed mapping确认显式track还是参考pose fallback。local常量不等于world不动。
2. 网格权重：定位衣摆实际加权bone，不能只看到Coat骨名就说权重正确。确认mesh vertex influence、parent chain、运行时LOD骨剔除。验证特定衣摆bone旋转是否真能带动对应顶点。
3. 运行时基础姿态：同phase回读转换前/后衣摆local及component pose。主动画basis正确时不要重定向身体来修衣服。
4. 二次系统：mesh `physics_asset` / `post_process_anim_blueprint` / `mesh_clothing_assets`；component `physics_asset_override` / `disable_post_process_blueprint` / `disable_rigid_body_anim_node` / cloth simulation开关；AnimGraph/C++是否真的有solver且输出未被后续pose覆盖。
5. 骨骼物理与ClothingAsset不是同一种东西。PhysicsAsset的capsules/constraints可以服务ragdoll/collision或骨骼secondary motion；有资产没有运行节点仍不飘。禁用标志False只代表没有禁，不代表已创建系统。

## 本例实际结论（2026-10-10）

- 作者Idle/Walk/Jog/Run每段441骨中，89个`Coat*` local T/Q/S均恒定；125个cloth候选也均恒定。Walk compressed mapping明确包含89个Coat骨，不是因为提取漏轨道。
- 本工程转换后的Walk `CoatCloth_00_06`等local rotation四相位相同，component位置随父级身体动作改变，说明“跟着走”与“独立飘”是不同效果。
- 作者mesh绑定`Vergil_Default_UE_PBR_PhysicsAsset`，47个body中21个在CoatCloth骨上。没有在已解析主AnimGraph中发现RigidBody/AnimDynamics；不能因此说作者从来不用物理，也不能说这21body已经证明实际运行方式。
- 接衣摆前HeavyTest UE只读回读：physics_asset=null，component override=null，post-process=null，mesh_clothing_assets为空。当时原生DMC5LocomotionAnimInstance只评估/混合source poses，没有secondary solver。这能解释初次实测“走路好、衣服没独立动”；后续自定义solver接入后mesh没有ClothingAsset不再等于无模拟。
- PDB窄查只发现YamatoClothPostProcess字段，不能把武器布料后处理当成人物大衣算法。作者大衣实际运行方案仍需进一步核对其原游戏chain数据/角色组件/运行代码。

## 原游戏入口已定位（2026-10-10）

本地原游戏解包目录已有身体 `character/player/pl0300_vergil/pl0300_body/pl0300.chain.21`（10808字节）和头发 `character/player/pl0300_vergil/pl0300_03_hair/pl0300_03.chain.21`（1672字节）。路径根为 `D:\DMC5_Extract\natives\x64`。这些是待解析的原始骨链资源，不是已验证过的UE模拟参数。

下一阶段先从正确版本的角色prefab/mesh/chain引用建立对应关系，解析chain节点、挂点、物理参数和碰撞引用，再对照实际Coat/Hair骨名或hash。若解包快照遗漏依赖，回查本地游戏base pak及patch pak的有效资源，不用UE reference里的缺项代替调查。

## 已实现的原游戏骨链适配（2026-10-10）

研究目录`D:\HeavyTest\Saved\work\VergilChainResearch`，`README.md`与`chain_delivery_validation.json`记录当前证据，旧“只有定位”笔记不可当成当前状态。

- 读取器`RE-Chain-Editor`固定提交`54ed5d41a6360511b4b314c80e9b459032b32688`支持version21；身体22链/99节点/11碰撞/11link，头发3链/6节点均解析。已知记录边界、size、字段回写一致；padding/reserved保留不代表未知标志语义已破解。原header masterSize0合法，不等于损坏。
- 原mesh row-major矩阵先转置。源到目标厘米basis含反射det=-1，bind位置差最大0.00008626cm。碰撞shape/向量/角度轴经完整basis和逐骨bind旋转转换，不能把反射用quaternion替代。
- group的terminal name+nodeCount沿真实父级回溯；9条CoatCloth链69节点全部匹配，58骨有源顶点权重。11碰撞hash通过hash_wide（Murmur wide seed0xffffffff）匹配；链间linkMode区分TopToBottom/BottomToTop，不可全按末端连接。
- 独立`DA_VergilSourceCoatChain`通过角色ChainData引用，主动画之后运行`FDMC5ChainSimulation`。缓存body过渡pose在模拟前，防止cloth反馈污染身体。数据本身无PhysicsAsset也能有自定义solver，不用全人物ragdoll。
- 使用原gravity/damping/spring/radius/angle/link参数，但阻尼与弹簧映射、120Hz子步及腰部挂点固定属于UE适配，非RE solver语义证明。腰部以上保持body动画；只实现9条大衣链，不扩展hair/boots/zipper/collar/wind或未知flags。

### 验证中重要的纠错

1. 只看socket变化不够；同一evaluation用pre-chain pose与post-chain pose按网格实际weights计算顶点。UE5.8 `USkinnedMeshComponent::GetSkinnedVertexPosition`带缓存矩阵重载在本源码仍实例化`GetTypedSkinnedVertexPosition<false>`，传入matrix会被忽略。直接按weights与矩阵计算，不能把两次current pose的0差当通过。
2. first-node位置固定但rotation自由会把上衣拉皱；限制模拟范围应明确哪些挂点属于UE选择而非源固定flags。此例两条长前襟pin5、其余pin2，body顶点检查仍独立做。
3. 变帧率Verlet错误使用新dt除旧位置差会改变速度；此例使用显式速度、子步collider interpolation、长帧/瞬移reset，实际视频检测需区别固定模拟步长与采样频率。
4. 碰撞投影把节点推走可能拉长链；需在链段球面上约束或重复长度解算，并记录无法满足的角度/碰撞误差。原半径对应节点不代表全cloth三角形不会穿插。
5. 最终固定60Hz10阶段400样本、70组顶点对照、250视频帧；每组1161抽样cloth顶点开启有偏移、非Coat身体偏移0。链长误差最大约1e-5cm，稳态节点penetration约0.2211cm，reset首帧约3.47cm，不能报告零穿插。Editor/游戏目标已build，但未cook/打包。

可复核`parse_source_chains.py`、`map_source_chains.py`、`ue_create_chain_data.py`、`ue_validate_chains.py`、`verify_chain_delivery.py`、`inspect_chain_images.ps1`。视频位于该研究目录`delivery/Vergil_Coat_SourceMaterials_OffOn.mp4`；原分辨率768x960、按模拟world time编码，不作为性能测试。

## 下一阶段方案与验收

在用户同意实现二次运动时，保留已通过身体动画：先选一条真实受衣摆顶点权重影响的Coat chain，建立独立衣摆测试数据/PhysicsAsset或post-process。固定挂点，模拟子链，按目标骨local basis转换shape/constraint；碰撞只覆盖身体所需胶囊。不能把全人物SimulatePhysics打开导致玩家变ragdoll。

如果作者/原游戏是骨链模拟，优先复用chain/碰撞参数而非新做Chaos Cloth网格。如果没有源参数，可选UE近似方案，但标明不是源精确还原，不随意给所有Cloth名字骨全启模拟。

测试至少包含Idle重力、起步/急停、转向、跑步、腿部碰撞、LOD、瞬移reset。对比simulation off/on相同移动路径，回读衣摆相对父级rotation变化并查看衣摆顶点视频；身体/脚动画仍通过才可接入主角色。PhysicsAsset赋值成功不构成这一验收。
