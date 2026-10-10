# 从原游戏骨链到UE衣摆：完整步骤

适用：身体蒙皮和步态已正确，衣摆缺独立运动。先读 [secondary-motion.md](secondary-motion.md) 分清常量local轨道、继承父骨运动和真正二次模拟。本流程是源参数驱动的UE适配，不是RE求解器完整复刻。工具与运行命令见 [toolkit.md](toolkit.md)，native接入见 [native-integration.md](native-integration.md)。

## 1. 保留已正确身体，建立可回滚实验

记录项目路径、引擎版本、角色BP、mesh/Skeleton、六段动作、目标关卡和渲染配置。备份Source、相关BP和模块二进制，给原mesh/动作/地图/配置/共享材质做SHA256清单。只使用独立数据asset和实验地图；不打开整个人物SimulatePhysics，不为修衣服重新绑定身体。

对源Idle/Walk/Jog/Run运行`audit_tracks.py`，同时读取metadata的CompressedTrackToSkeletonMapTable。确认衣摆是否显式压缩轨道、local T/Q/S是否常量；缺轨道与bind fallback不能混淆。UE用`ue_audit_clothing_binding.py`检查实际physics asset、post-process、clothing assets和多相位衣摆local/world pose。PhysicsAsset存在或禁用标志为False都不能证明solver已运行。

## 2. 从正确原游戏资源读取参数

作者包缺数据时读本机原游戏；核对角色variant、prefab/mesh/chain引用和base/patch有效覆盖，见 [../local-game-sources.md](../local-game-sources.md)。维吉尔已验证身体文件版本为`.chain.21`，mesh为`.mesh.1808282334`，头发有独立chain；其他版本不能直接套。

把`assets/character/config.sample.json`复制到工作目录，确认原文件只读、输出在工作区。指定第三方reader modules后运行`parse_source_chains.py`。它验证read/seek边界、实际version、记录size/重叠、group settingID以及已解字段decode/reencode；body/hair JSON和报告只写`chain_work`。

源Header masterSize=0可以合法，不能强行当file size。保留padding/reserved/string字节的roundtrip不等于未知语义已解。记录每份源hash和reader固定提交；更换版本需要重新验证。

本例身体22组/99节点/3设置/11碰撞/3风/11link，含7个link collision子节点；头发3组/6节点/3设置/3风。它们不是所有DMC5角色的通用计数。

## 3. 绑定到真实目标网格骨架

用Blender运行`map_source_chains.py`：原RE mesh的row-major bind矩阵先转置；目标取SkeletalMesh真实ReferenceSkeleton，完整乘入多出的FBX容器根。对全部同名骨bind位置拟合source→target坐标，不仅三根骨看着对就接受。

本例单位比例约100、basis det=-1、全骨最大位置差约0.00008626cm。反射不是四元数rotation；向量、重力、碰撞端点、角限制轴和hinge normal必须经完整矩阵及逐骨bind轴转换。验证尺度、正交性和拟合误差，无法对齐则停止，不调角色yaw遮盖。

按group terminal name与nodeCount沿真实父链回溯，不按字符串排序拼链。Murmur wide hash需使用reader的`hash_wide`（seed0xffffffff）；检查hash冲突及全部collider骨hash对应。检查实际LOD0顶点influence，本例9条Coat链69节点，58根有真实权重；没有加权顶点则骨头动不证明衣料动。

输出`ue_chain_config.json`保存source hash、basis/scale、节点/角限制/半径、source damping/spring/gravity/velocity、胶囊offset和跨链shrink/expand/mode。当前mapper明确只选择CoatCloth、只支持本例shape2胶囊；其他衣物/shape应扩展并验证，不静默套用。

## 4. 导入独立数据并接入主动画之后

先集成并编译`assets/character/native/`，再启用配置`allow_asset_writes=true`。在明确的目标工程执行`ue_create_chain_data.py`，创建`DA_VergilSourceCoatChain`，绑定BP的`chain_data`，保存并回读group/node/collider/link数量。该case脚本会修改BP引用，必须先备份；不是只读审计。

solver在body采样和起停过渡之后运行：PreUpdate在game thread读取组件transform/DeltaSeconds，Evaluate在动画线程处理快照。`LastPose`必须在chain模拟前缓存，避免下次body过渡反馈衣摆。真实权重不改，骨输出只修改衣摆链。

实现位置粒子链、原角限制与胶囊半径/offset、跨链方向与距离约束、有限值校验、长度恢复、速度限幅和collider子步插值。enable切换、瞬移、长帧和LOD/bone-container重绑需要reset，重复Evaluate不能重复积分同一update。

本例参考60Hz damping/spring映射、120Hz最大子步和腰部挂点pin（长前襟5节点，其余2）是UE适配选择，**不是源fixed-node flags已恢复**。保留来源／适配参数边界。不要宣称读取源值就自动得到相同RE动态效果。

## 5. 同一evaluation验证衣料顶点与身体隔离

在独立测试编辑器启用`allow_automated_pie=true`，运行`ue_validate_chains.py`。检查真实实验地图/GameMode/玩家/AnimInstance；Off/On Idle→Walk→Run→Stop以及Turn/Teleport都采样。报告检查phase、权重和、实际移动、root路程时钟、EvaluationCount、69节点、链长、碰撞残余、reset和有限值。

关键证据是**同一时刻、同一身体pose**的pre-chain/post-chain蒙皮矩阵乘真实LOD0权重。`DMC5AnimationValidationLibrary`提供对照；每组抽样cloth与非Coat身体顶点。Off位移应接近0，On衣料应真实变化，非Coat身体应不受影响。任意两张不同phase截图不是定量Off/On比较。

UE5.8本地`GetSkinnedVertexPosition`缓存矩阵重载曾实际忽略传入矩阵，两次均读current pose导致假0差；使用bundle里按指定矩阵与weights直接计算的实现。发现0差先排查验证本身，不立即判断衣服不动。

`verify_chain_delivery.py`重验源hash/保护清单、各阶段样本和顶点数、时钟、链长及有限值，按world time编码VFR并解码检查；`inspect_chain_images.ps1`检查原768×960 RGB和多phase拼图。PNG alpha0不能误判空RGB，拼图只改内存副本，不缩放、不改原PNG。

## 6. 交付与未完成边界

分别报告身体绑定、步态、衣料独立变化、节点碰撞、画面和构建结果。2026-10-10本例：400样本/70组顶点/250帧，链长max约0.00000954cm；reset首帧节点穿透约3.47cm，稳定0.25秒后max约0.2211cm。root时钟误差不是foot slip，节点穿透也不是cloth triangle穿插误差。

当前仍无完整self-collision／衣料三角形碰撞；头发、靴子、拉链、领口和风未接；部分attr flags/hardness/friction/link collision已解析但未全部应用。Editor与Development目标编译不是cook/打包运行。必须保留这些限制，不能称“完整RE服装等价”。完整步骤和工具已收录，不代表所有待办已解决。
