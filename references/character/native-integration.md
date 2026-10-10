# Native参考模块接入

源码位于`assets/character/native/`，是本工程自行实现的动画／衣摆适配与验证助手，不含UE Engine源文件或游戏资产。经验证环境为UE5.8.1；新引擎／其他Skeleton需编译和运行复验，不是二进制插件。

## 文件与依赖

- `DMC5LocomotionData.h/.cpp`：六段动作、root distance曲线、起步出口phase和连续权重所需数据。
- `DMC5LocomotionAnimInstance.h/.cpp`：native proxy、实际胶囊路程时钟、共享phase、可打断过渡、衣摆后处理与只读诊断属性。
- `DMC5ChainData.h`：节点／group／collider／link DataAsset结构。
- `DMC5ChainSimulation.h/.cpp`：world-space粒子链、长度／角约束、胶囊碰撞、跨链距离、子步和reset。
- `DMC5AnimationValidationLibrary.h/.cpp`：目录受限动画finalize、确定时间预览、PIE capture、同pose衣料/身体蒙皮对照。
- `DMC5NeroCharacter.h/.cpp`：最小角色适配示例，基类仅ACharacter，不带项目第三人称模板代码；没有输入／相机实现。已有角色只合并对应字段和BeginPlay，不替换用户角色类。

复制或合并到自己模块，替换`MOBILELIGHTSTUDY_API`为模块API宏，保留generated头/UCLASS名称一致。Build.cs需要Core/CoreUObject/Engine，PrivateDependency加RenderCore；Engine提供AnimInstanceProxy/AnimSequence API。WITH_EDITOR封装finalize，游戏目标不能依赖UnrealEd。

当前proxy显式Cast到`ADMC5NeroCharacter`并调用`GetLocomotionData()`／`GetChainData()`；换角色类必须一并改cast/include/getters，而不是仅改文件名。数据作为UPROPERTY保存；BeginPlay仅在data/Skeleton有效时设置AnimInstanceClass。配置自有CharacterMovement、输入和相机，不把示例无输入角色当完整玩家。

## 接入顺序

1. 备份目标Source/BP，核对正确项目进程；在用户已打开预览时只整理源码，不要热重建替换已加载DLL。
2. 集成native并构建Editor，检查模块BuildId、UHT和编译日志。没有现成测试时不为此引入无关框架。
3. 使用`ue_import_tracks.py`导入独立动作；finalize路径硬限制`/Game/DMC5/Vergil/Validation_20261010/Anims/`。自有项目改成自己的明确验证路径，不能直接移除限制。
4. `NotifyPopulated()`后cache/wait compression，核对model/platform sampling fps、keys、duration；BitwiseCompressOnly/ACF_None只用于基线验证，不声称运行最优。
5. 建立LocomotionData，先验证body，再建立ChainData并绑定角色。代理缓存LastPose在chain前；只处理已明确的加权衣摆骨。
6. 完成真实PIE、同evaluation顶点对照和画面验证，再构建非Editor Development目标；另行cook/packaged运行，不把两者等同。

## 数据和控制

`locomotion_data`与`chain_data`是角色BP默认属性。`enable_chain_simulation`在运行AnimInstance上可开关；`chain_simulated_nodes`、`chain_max_displacement_cm`、`chain_max_length_error_cm`、`chain_max_penetration_cm`、`chain_reset_count`可回读。开关切换需下一次evaluate生效，不能只看BP属性写成功。

循环phase速度匹配的是胶囊水平路程，不是foot contact。没有chain资产不会自动创建Chaos Cloth/PhysicsAsset；有独立solver时没有ClothingAsset也不代表无衣摆模拟。

完整限制见 [chain-pipeline.md](chain-pipeline.md)。此模块未实现原RE风/全flags/cloth self-collision/脚底IK/战斗锁定状态机；不得把源码可编译描述成这些功能已完成。
