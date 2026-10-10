# 本机经过验证的工作链与可复现入口

本机流程已并入 `$dmc5-arcade`，角色脚本位于该skill的 `scripts/character`。来源切换及原游戏路径见 [../local-game-sources.md](../local-game-sources.md)。

这是2026-10-10快照，不是其他工程默认路径/当前运行状态保证。

- 工程 `D:\HeavyTest\MobileLightStudy.uproject`，UE `D:\UE_5.8` 5.8.1，Blender `D:\tools\Blender45\blender-4.5.4-windows-x64\blender.exe`。
- 源作者 `D:\GuaMayCry_Extract\paks`与PDB/exe只读；原游戏安装 `D:\SteamLibrary\steamapps\common\Devil May Cry 5`，原游戏解包 `D:\DMC5_Extract\natives\x64`，RE派生工作目录 `D:\DMC5_Work`。工作目录不是原游戏资源完整性的保证，三者不得混同。
- 研究根 `D:\HeavyTest\Saved\work\GuaMayCryResearch`，目标 `/Game/DMC5/Vergil/Meshes/SK_DMC5_Vergil`及原Skeleton。
- 只使用实验 `/Game/Maps/M2_Arcade_Vergil`。`M2_Arcade_Final`、143灯、环境父材质、光追/SkinCache/MegaLights配置禁止改。`D:\MLtest`是无关UE，操作前完整命令行核对。
- 作者441骨、目标442骨，多出FBX容器`DMC5_Vergil_Skeleton`带scale100；源整体到目标yaw -90度是测量结果。旧动画曾让Idle Hip Z达11113cm并扭曲，不要靠角色scale补偿。

## 已有工具、版本和顺序

### A. 提取真值与轨道

`CUE4Parse`固定提交 `ed9897a`；`GuaMayCry_pdb_recovered.usmap`根据PE/PDB恢复，26包/197export边界、78份JSON/usmap回读验证一致，15个非目标类型未恢复。`build_mappings.py`、`write_usmap.py`、`ArchiveProbe/Program.cs`保留。不要声称映射恢复等于完整源码恢复。

ACL native固定 `414689d5cff4286a7898487a46dc5e48005d38da`，RTM `d7982f2b2524feeb322f424b29cf43df30b5d5b7`。已编译 `CUE4Parse-Natives.dll`，在ArchiveProbe输出目录也有副本。

```powershell
$dotnet = 'D:\UE_5.8\Engine\Binaries\ThirdParty\DotNet\10.0\win-x64\dotnet.exe'
$work = 'D:\HeavyTest\Saved\work\GuaMayCryResearch'
& $dotnet ($work + '\ArchiveProbe\bin\Release\net10.0\ArchiveProbe.dll') ($work + '\json_tracks_new') usmap tracks
```

保持mapping在output上级，先核查工具现有参数和文件。输出所有bone，记录fallback和wrap sample；读取target时工具`heavytest`模式输出`json_target_mesh`，不保存UE资产。

### B. 骨骼基转换

本机 `convert_author_tracks.py`已经用公式转换六段，输出`converted_author`；本skill的通用`convert_tracks.py`在独立`Saved/work/skill_validation/converted`对Walk/Run再次验证，442骨、bind差约0.001075cm、max matrix差约0.000367，未覆盖工程正在使用的动作。

六段：Idle53keys/30fps、Walk65/60、Jog47/60、Run35/60、WalkStart35/60、RunStart30/60。原root先存路径曲线，display root锁首帧；动作首帧不归一成bind。

### C. 导入UE动作及compressed验收

`ue_author_tracks.py`导入到 `Validation_20261010/Anims/A_Author_*`；native `DMC5AnimationValidationLibrary`提供目录受限finalize、确定时间预览刷新、PIE capture生成。`NotifyPopulated`是实际修过的fps同步根因。

`ue_author_tracks_result.json`全骨源回读，`ue_render_diagnostic_result.json`61时刻RAW/COMPRESSED及新旧56图。旧视图需要100倍正交宽度显示尺寸错误，必须标注camera x100，不缩放PNG掩盖尺寸差异。

### D. 角色与步态

`ue_bind_author.py`绑定四段，`ue_build_locomotion_data.py`建立 `DA_AuthorLocomotion`，根曲线/两段起步引用并回读。WalkStart接WalkLoop phase0 RMS0.028558cm；RunStart接RunLoop phase1 RMS0.041575cm。

`Source/MobileLightStudy/DMC5LocomotionData.*`、`DMC5LocomotionAnimInstance.*`、`DMC5NeroCharacter.cpp`采用原生proxy，PreUpdate读取实际移动，Evaluate共享phase/缓存过渡。源步态函数反汇编见`source_gait_findings.md`。方法是适配，不是作者动作系统逐字节还原。

`ue_validate_locomotion_pie_result.json`664份采样；最终`ue_validate_locomotion_final_result.json`271采样、11静态图/263视频帧；基线`ue_validate_locomotion_baseline_result.json`726份原硬切临时测试。累计root时钟误差0.001953125cm不等于foot slip误差，基线脚socket比较需看均值/中位数及contact限制。

### E. 材质和演示

`ue_repair_vergil_materials.py`复制4父/16MI，修LinearColor sampler，BP component override，不改共享材质/网格/纹理。

`ue_render_materials_result.json`40张原贴图Unlit/Lit，`inspect_locomotion_images.ps1`314图含视频帧检查；最终视频 `ue_pie_locomotion_final/Vergil_Locomotion_SourceMaterials.mp4`768x960、VFR采样时间保留。264解码帧包括concat尾部重复帧；视频不是游戏FPS录像。

Editor/Win64 Development目标已编译，不等于已cook/打包。当前作者版body走路经用户实机认可；以下初次衣摆审计是接模拟前的历史证据，后续独立大衣solver见G节。不能将历史“衣摆跟随身体”当成飘动验收。

### F. 接模拟前的衣摆审计

`audit_clothing_tracks.py`/`clothing_track_audit.json`：四段每段89Coat骨local常量，Walk mapping89骨全部显式包含。作者PhysicsAsset47body/21Coat body；本机`ue_audit_clothing_binding.py`/`ue_clothing_binding_audit.json`只读确认mesh/override/postprocess都空、ClothingAsset0。

本轮审计未改主工程Source/Content/Config，也没有设置PhysicsAsset或启动衣服solver。

合并skill时新增只读定位：原游戏`pl0300.chain.21`身体骨链10808字节、`pl0300_03.chain.21`头发骨链1672字节。原游戏根pak及patch001到008也存在；未在这一合并任务中解析链参数，衣摆模拟仍未完成。缺作者UE内容时从这些源资源继续。

### G. 原游戏骨链解析与衣摆模拟接入

后续任务已解析并接入，研究目录`D:\HeavyTest\Saved\work\VergilChainResearch`；操作前核对该目录最新`README.md`、`chain_delivery_validation.json`和工程交接第十七节，而不是按F节恢复无模拟状态。

- `parse_source_chains.py`使用固定版本公开reader，身体22链/99节点/11碰撞/11连接，头发3链/6节点；字段边界/回写验证通过，源文件不改。未知标志和RE求解器语义仍有缺口。
- `map_source_chains.py`对原mesh/当前bind做坐标拟合，100倍单位及det=-1反射；9条CoatCloth链69节点、58根有顶点权重，全部碰撞hash匹配，原始参数写入`ue_chain_config.json`。
- `DMC5ChainData.h`、`DMC5ChainSimulation.*`与`DA_VergilSourceCoatChain`在主动画之后求解衣摆。pin5/2为UE侧腰部挂点选择，damping/spring时间语义适配，非RE精确实现。body的LastPose必须在chain模拟前保存。
- 最终`ue_chain_source_result_final60_retry.json`记录10阶段400样本、70组顶点对照、250原贴图视频帧。每组1161个cloth抽样顶点有独立偏移，抽样非Coat身体顶点偏移0，原动作/网格/地图/Config哈希不变。
- `delivery/Vergil_Coat_SourceMaterials_OffOn.mp4`约23秒，原768x960、先关后开。固定60Hz模拟的采样录像不是性能测试；reset首帧节点重叠约3.47cm，稳态0.25秒后最大约0.2211cm，不能称零穿插。
- `verify_chain_delivery.py`、`inspect_chain_images.ps1`复核报告/视频/260图。Editor与Development游戏目标最终构建成功；尚未cook/打包。头发、靴子、拉链、领口、风和完整cloth三角形自碰撞未实现。

源码/二进制/角色BP备份在`Backups/vergil_before_chain_sim_20261010`。保留新数据和历史失败日志，不把零差的旧顶点验证结果当成有效证据；本引擎缓存矩阵GetSkinnedVertexPosition重载忽略传入矩阵，现改直接按weights与pre/post矩阵计算。

## 运行环境与回滚

离屏可靠参数：`/Engine/Maps/Entry -ExecutePythonScript=... -RenderOffscreen -unattended -noxgeshadercompile -ddc=InstalledNoZenLocalFallback -LocalDataCachePath=D:\HeavyTest\DerivedDataCache -SharedDataCachePath=None`。必要时测试进程禁AllToolsets/SemanticSearch依赖链，Slate节流问题只临时进程处理。每次读结果JSON和日志，不因exit0就说成功。

备份 `Backups/vergil_validation_native_20261010`、`Backups/vergil_author_binding_20261010`、`Backups/vergil_locomotion_before_20261010`。项目根`HANDOFF_DMC5_Vergil.md`第十三/十四节记录完整动作交付，后续衣摆状态单独更新。回滚前停正确HeavyTest编辑器且核对绝对路径，保留无关工程及原文件。
