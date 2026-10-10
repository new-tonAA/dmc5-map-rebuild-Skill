# 源动画正确绑定到模型的完整流程

本流程属于 `$dmc5-arcade` 的角色分支。作者UE导出缺内容时，先读 [../local-game-sources.md](../local-game-sources.md) 并查本地原游戏对应资源，不把参考包缺失或常量轨道误判成原游戏也没有该功能。

## 1. 建立源真值

先列出源mesh、Skeleton、动画及其版本、单位、骨骼层级、bind pose、导出脚本。不要把另一个角色的动画、同名但不同版本的Skeleton或首帧姿态当成网格bind pose。

来源分支：

- RE原游戏：使用已验证的mesh/mot解析器。DMC5本机RE-Engine-Lib版本枚举为Motlist85/Mot65，但仍检查文件header。位置与旋转压缩轨道的帧索引相互独立，不能以rotation key序号匹配translation key。保留各自frame/time再采样。
- 已授权参考UE打包版：CUE4Parse按实际UE版本解析IoStore。缺映射时根据PE反射表/PDB恢复usmap，确认所有目标export边界与映射回读。cooked uheader/uexp改扩展名不会成为可编辑资产。
- ACL：固定解析器及native ACL/RTM版本，校验compressed tracks hash、sample count/rate、track-to-skeleton map。从压缩数据解出完整骨轨道；wrap-optimized片段必要时附加首帧以恢复周期终点。记录哪个骨有显式track、哪个是参考姿态fallback，不能把fallback写入完整数组后谎称源动作确实录制了该骨。

实际工具源码、第三方固定版本、DIA/usmap/ACL构建与执行命令在 [toolkit.md](toolkit.md)；完整自写工具已随skill保存，不需要复制大型源数据进skill。

## 2. 固定目标网格的骨骼与蒙皮

目标以已经正确导入的SkeletalMesh的ReferenceSkeleton为准。保留原顶点权重、网格inverse bind和Skeleton身份；不能只替换Skeleton引用来修姿态。

建立每根骨的名称、父索引、local bind T/Q/S。骨名唯一、父级先于子级、矩阵可逆。逐层乘入父级得到model/component-space bind world。FBX额外armature容器根也必须参与；若其scale=100，不能再给动画平移全部乘100。

检查Hip/Head/两腿/两臂以及辅助骨的世界位置与完整轴向。若身体位置相同但局部rotation/roll不一样，问题是basis而不是权重或身高。相同Skeleton对象只能保证可解释骨名，不能证明动画local transform来自同一骨骼基。

优先在DCC用网格同一套rest/roll/单位导出动画。已存在导入网格且源参考轴不同，使用下面的逐骨变形矩阵转换，避免破坏原网格资产。

## 3. 转换骨骼基：保持相同蒙皮变形

以下为列向量约定，矩阵乘法右侧先执行；不能直接混用UE `FTransform`的乘法顺序。

- `Bs[i]`：源骨bind world。
- `As[i,t]`：源动画骨world，由源parent-local T/Q/S逐层组成。
- `Bt[i]`：目标网格骨bind world。
- `C`：已测量的源整体坐标/单位到目标坐标basis。

源骨蒙皮矩阵是 `Ds = As * inverse(Bs)`。要保持目标相同空间中的变形，求：

```text
Dt[i,t] = C * As[i,t] * inverse(Bs[i]) * inverse(C)
At[i,t] = Dt[i,t] * Bt[i]
Lt[i,t] = inverse(At[parent,t]) * At[i,t]
```

root没有parent时 `Lt=At`。目标多出的、已确认仅用于容器的根保持目标bind；其他目标-only骨必须逐个确认，不能默默冻结未知变形骨。

网格也处于相同源空间且权重对应同名骨时，`Dt`保留的是原动画对每个加权顶点的变形，而不是“让骨头看起来大致重合”。这不是针对不同人形比例/不同权重布局的万能重定向。

把Lt分解成T/Q/S并重组回world再验证。若非均匀scale导致shear，T/Q/S无法精确表示时必须失败并检查DCC导出；不能跳过重组误差。四元数归一化，相邻key点积为负时整四元数取反，防止符号翻转。

不要将动作第一帧减掉当成bind pose。Idle/Walk首帧的姿态本身是动作内容。

## 4. root只由一个系统负责移动

两个明确方案：

- RootMotion：保留原root动画，在UE明确启用提取/消费；不要再让CharacterMovement另外叠加同一位移。
- In-place：root锁源首帧，胶囊负责移动；原root位移另存路程曲线用于相位/速度匹配。

`convert_tracks.py --root-mode lock-first-transform`锁住**整个源root transform**，不只translation，适用于本例正向地面片段。转身/朝向动作应保留正确root rotation或另制定策略，不能直接锁掉。默认`preserve`防止偷偷移除根运动。

root路程曲线应按目标地面平面提取；身体root若含垂直弹跳/转弯，不要把XYZ欧氏路程误当水平胶囊位移。`--root-plane XY/XZ/YZ`必须与目标坐标一致。

## 5. 独立转换并校验

`scripts/character/convert_tracks.py`输入：CUE4Parse mesh metadata数组或ReferenceSkeleton JSON；源payload含Name/SampleRate/SampleCount/ReferenceSkeleton/Bones，每bone有Name/ParentIndex/Keys，每key为Txyz/Qxyzw/Sxyz。

示例使用PowerShell的实际本机路径，其他项目改为已确认路径：

```powershell
& 'D:\tools\Blender45\blender-4.5.4-windows-x64\blender.exe' -b --python '<SKILL>\scripts\character\convert_tracks.py' -- `
  --target '<WORK>\json_target_mesh\SK_DMC5_Vergil.metadata.json' `
  --source '<WORK>\json_tracks\Walk_Loop_SourceComplete.tracks.json' `
  --output '<WORK>\converted_new' --basis-yaw-degrees -90 `
  --allow-target-extra DMC5_Vergil_Skeleton --root-mode lock-first-transform
```

`-90`仅是本例测量结果。helper仅支持yaw basis；需要镜像/任意轴交换时扩展为显式矩阵后再验证，不能用调角色mesh yaw绕过逐骨basis错误。

输出验证应包含全骨bind head差、deformation matrix误差、model recomposition误差、最小相邻quaternion dot、原root路程与fps。默认0.002cm位置/0.01矩阵阈值用于本例同源近似相同骨架，不能作为不同retarget工程的通用精度证明。

## 6. 导入目标Skeleton，不再经过不一致FBX

以现有目标Skeleton创建AnimSequence，直接写已转换parent-local轨道：

```python
factory = unreal.AnimSequenceFactory()
factory.set_editor_property('target_skeleton', skeleton)
controller = sequence.get_editor_property('controller')
controller.open_bracket('Write converted source tracks', False)
controller.set_frame_rate(unreal.FrameRate(fps, 1), False)
controller.set_number_of_frames(unreal.FrameNumber(key_count - 1), False)
controller.add_bone_curve(bone_name, False)
controller.set_bone_track_keys(bone_name, positions, quaternions, scales, False)
controller.close_bracket(False)
```

`frames=keys-1`，`length=(keys-1)/fps`；不是keys/fps。当前UE5.8 Python属性和controller接口以本地生成PythonStub/引擎源码为准。

压缩终结native helper必须调用 `Sequence->GetController().NotifyPopulated()`，再CacheDerivedDataForCurrentPlatform/WaitOnExistingCompression。否则源model60fps、平台仍30fps会少一半运行时keys。helper应限制可写验证资产目录。压缩验证阶段用BitwiseCompressOnly、不减关键帧，不能把数学源回读当作compressed播放验证。

`scripts/character/ue_import_tracks.py`读取环境变量 `DMC5_SKILL_IMPORT_CONFIG` 指向的JSON，字段如下：

```json
{
  "mesh": "/Game/DMC5/Vergil/Meshes/SK_DMC5_Vergil",
  "destination": "/Game/DMC5/Vergil/Validation_20261010/Anims",
  "native_library": "DMC5AnimationValidationLibrary",
  "root_motion_enabled": false,
  "allow_replace": false,
  "jobs": [{"source": "D:/HeavyTest/Saved/work/skill_validation/converted/Walk_Loop_SourceComplete.json", "asset_name": "A_Skill_Walk"}],
  "report": "D:/HeavyTest/Saved/work/skill_validation/ue_import_result.json"
}
```

native_library需要已经有`finalize_authored_sequence`。通用项目先在自己的模块增加等价助手、编译，helper名字与目录限制均按项目改。脚本不会自动编辑/构建C++。`root_motion_enabled=false`是胶囊移动分支；保留源root并要消费根运动时显式设true，不能给已锁root的payload设true。

## 7. 逐级验收，再接角色

1. 源矩阵→转换骨local→重组world的全骨验证。
2. UE RAW五个以上相位全骨T/Q/S对转换JSON；显式`should_retarget=False`。
3. RAW/COMPRESSED跨61均匀时刻全骨对比，并核对平台fps、keys、duration。
4. 同网格、新旧动作多相位侧面/斜面实际形变；检查身体、手指、靴子、衣摆，不仅socket数字。
5. BP默认属性回读后实际PIE：动画instance、地图/GameMode/玩家、世界位移、动画时间、混合权重、起停中断。
6. 材质和衣服二次运动分别验收；缺二次模拟不应否定已通过的身体绑定。

直到以上相应阶段通过才替换角色引用。保留旧资产和绑定前BP备份，写清未完成、来源是否经作者加工。
