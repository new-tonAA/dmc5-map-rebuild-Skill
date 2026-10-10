# 工具包发布前验证：2026-10-10

这是本机验证快照，不能替代其他工程／版本的复验。没有把游戏模型、轨道、chain JSON、exe/PDB/DLL、录像或引擎源码打包进skill。

## 本次实跑

- skill-creator quick_validate、Markdown相对引用、Python AST、JSON和PowerShell语法通过；原场景golden-case通过（444 actors/440 static mesh/34 trailer submesh，属于golden-case，不是本次新UE场景实测）。
- bundle的`parse_source_chains.py`在隔离目录读取本机身体／头发chain21，body22组/99节点、hair3组/6节点，已解字段回写一致。
- bundle的`map_source_chains.py`在Blender4.5.4实跑：9组/69节点/11colliders，58骨有权重；pin5,2,2,2,2,2,2,2,5和工程现有配置一致，bind最大位置误差0.00008626cm，basis det=-1。
- `audit_tracks.py`实跑Walk，89Coat骨均constant；新ArchiveProbe导出也明确标记全部89骨为显式轨道。
- bundle的`convert_tracks.py`实跑Walk/Run，442骨；bind差0.001075cm，deformation matrix max约0.00036621，非首帧归一化，源路程曲线保留。
- ArchiveProbe源码在隔离目录编译（0 warning/0 error），读取授权作者包26个、208个export边界Remaining=0，ACL hash与T/Q/S导出成功。对目标13包/141export读取成功，但有下面一处非目标数据残余，不能报“全部目标包完美解析”。
- 三份DIA工具源码编译并只读运行PDB；`build_mappings.py`／`write_usmap.py`实跑输出12027 schemas/2350 enums，15 unresolved类型明确保留；usmap长度1666243。映射不是完整作者源码或RE算法。
- `assets/character/native/`11份h/cpp复制到无游戏资产的临时UE5.8.1工程，Editor和Win64 Development游戏目标均Succeeded。最小ACharacter适配也编译通过；没有输入／相机实现，未cook/打包运行。
- bundle的`verify_chain_delivery.py`读取既有最终PIE报告，在新工作目录复核400samples/70组同pose衣料顶点/250frames，原文件保护hash通过；重新编码并解码原768×960 VFR视频。`inspect_chain_images.ps1`260图RGB检查通过。**本次没有重新执行400sample PIE**，这是既有运行证据复核。

## 明确的解析边界

目标mesh中的`SkeletalMeshDescriptionBulkData_0`读取后仍剩68字节，ReferenceSkeleton/SkeletalMesh主体／Skeleton／动画目标export边界正常；该bulk残余不用于本次bind mapping。原始边界JSON保留，不把它静默清零或泛化为可忽略所有残余。需要mesh编辑数据时必须解决这68字节或换可信读取路径，不能声称整个目标包完整反序列化。

## 未重复运行／未完成

打包后的UE脚本wrapper／项目门禁做syntax验证；数据写入、导入和PIE脚本来自已验证工程工具，本次没有在用户交互编辑器再次改BP或启动自动测试。原身体走路绑定保持不动。角色运行／服装限制见 [chain-pipeline.md](chain-pipeline.md) 和 [heavytest-20261010.md](heavytest-20261010.md)：头发／其余服装链／风／完整flags／自碰撞／脚底IK／cook与打包运行均未实现或未验收。

完整工具使用见 [toolkit.md](toolkit.md)，新工程需自行提供合法本地数据并按步骤验证，不使用这个快照冒充新的实测。
