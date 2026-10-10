# 角色工具包：依赖、配置、可执行步骤

本次逐工具实跑／源码构建结果和明确的68字节bulk解析缺口见 [toolkit-validation-20261010.md](toolkit-validation-20261010.md)。这份skill包含完整解决步骤，但未声称全部RE服装功能已经复刻。

本skill自带自写工具和native参考源码。`scripts/character/`不是游戏资源包；JSON轨道／chain参数／模型／纹理／exe/PDB/DLL／录像仍由用户在本机提供，不随skill发布。完整绑定见 [binding-pipeline.md](binding-pipeline.md)，衣摆见 [chain-pipeline.md](chain-pipeline.md)，native合并见 [native-integration.md](native-integration.md)。

## 工具入口

| 阶段 | skill内文件 | 运行环境／作用 |
| --- | --- | --- |
| 作者包解析 | `scripts/character/reference/ArchiveProbe/Program.cs`、`.csproj` | .NET10+CUE4Parse，读取包边界、metadata及真实ACL T/Q/S |
| 缺usmap映射 | `reference/pdb_schema.cpp`、`build_mappings.py`、`write_usmap.py` | DIA读取PDB、PE反射表→JSON映射→usmap；只针对已验证作者构建 |
| 作者行为证据 | `reference/pdb_gait_symbols.cpp`、`pdb_secondary_symbols.cpp`、`summarize_reference.py`、`validate_outputs.py` | 窄查符号及结构回读；不是完整运行时算法反编译 |
| 身体转换 | `convert_tracks.py` | Blender，逐骨保持蒙皮变形，存root曲线，验证重组 |
| 衣料轨道审计 | `audit_tracks.py`、`ue_audit_clothing_binding.py` | 普通Python／UE，constant与explicit mapping、权重／运行系统分层诊断 |
| 动作导入 | `ue_import_tracks.py` | UE controller导入及全骨RAW/COMPRESSED验收，配置独立路径 |
| 连续步态 | `ue_build_locomotion_data.py`、`ue_validate_locomotion_final.py` | UE，建六段root曲线DataAsset、出口phase、PIE移动／过渡检查 |
| 材质回退 | `ue_repair_vergil_materials.py` | UE，仅复制专用父/MI修sampler、BP overrides |
| 原游戏chain | `parse_source_chains.py`、`map_source_chains.py` | 普通Python／Blender，边界回写验证、全骨basis/hash/顶点权重映射 |
| ChainData与实际模拟 | `ue_create_chain_data.py`、`ue_validate_chains.py` | UE+native，data/BP写入、Off/On/Turn/Teleport同pose蒙皮验证 |
| 交付复核 | `verify_chain_delivery.py`、`inspect_chain_images.ps1`、`inspect_locomotion_images.ps1` | Python+ffmpeg／PowerShell，源/保护hash、RGB、多phase、VFR和解码 |
| UE脚本入口 | `ue_run_tool.py`、`workflow_config.py` | 配置／项目门禁、脚本import路径；不自动编译或启动UE |
| 原生实现 | `assets/character/native/` | 11份h/cpp，locomotion／chain／validation及最小角色适配 |

## 第三方依赖与已验证版本

- UE5.8.1，使用本地Engine源码／PythonStub核对接口；仅自身模块源码入skill，不复制Engine代码。
- Blender4.5.4，内置mathutils与numpy。RE mesh解析器需本机`rei_addon.REEMeshFile.REEMesh`；在配置中指定它的父目录。这个本地REI副本没有在本次确认独立Git提交，换reader必须重新做全骨bind/权重验证，不能当成通用mesh API。
- CUE4Parse：`https://github.com/FabianFG/CUE4Parse`，commit `ed9897a1a3a8dba84a4b6d2119846e0502d74f19`。只在工作区单独clone；本工具需`assets/character/cue4parse-boundaries.patch`两行边界回调扩展，先`git apply --check`再apply；已扩展副本不重复套patch。
- ACL：`https://github.com/nfrechette/acl`，commit `414689d5cff4286a7898487a46dc5e48005d38da`；RTM：`https://github.com/nfrechette/rtm`，commit `d7982f2b2524feeb322f424b29cf43df30b5d5b7`。放到CUE4Parse-Natives的`ACL/external/acl`与其`external/rtm`，仅构建该快照的ACL/Features bridge。tracks导出必须有匹配的CUE4Parse-Natives.dll，不能用任意版本DLL；ACL hash校验不通过要停止。
- RE-Chain-Editor：`https://github.com/NSACloud/RE-Chain-Editor`，commit `54ed5d41a6360511b4b314c80e9b459032b32688`，读取`modules/file_re_chain.py`及`pymmh3.py`。上游LICENSE.GPL随上游保留，skill不转存reader代码；读取器结构不证明RE求解器语义完全已知。
- Windows x64 Visual Studio2022 DIA SDK（include+msdia140.dll）、CMake、.NET10、普通Python3.11+，本机ffmpeg带libx264。无需重新注册DIA COM，工具从用户指定DLL加载。

获取／恢复第三方依赖和联网安装需要当前授权；不会由脚本暗中下载。保留各上游许可证，不把其代码、构建产物或用户游戏数据上传到skill。

## 统一本机配置

复制`assets/character/config.sample.json`到工作区，将路径改为已核实本机路径，设置：

```powershell
$skill = '<SKILL>'
$work = '<WORK>'
$python = '<PYTHON_EXE>'
$blender = '<BLENDER_EXE>'
$env:DMC5_CHARACTER_CONFIG = "$work\character-config.json"
```

这是HeavyTest／Vergil已验证案例配置，不是其他角色自动重定向配置。`output_root`必须包含`author_work`／`chain_work`，且位于skill与原游戏目录之外。所有脚本输出都进入工作目录，不写skill自身。`allow_asset_writes`与`allow_automated_pie`默认false：前者允许明确BP/验证资产写入，后者允许独立自动PIE；只读审计不需要开启它们。运行UE工具会核对`project`与实际uproject一致。

当前UE数据创建／材质／PIE脚本及native finalize仍保留明确的`/Game/DMC5/Vergil/...`路径与case门槛。换项目必须先适配它们、native API宏和角色cast，不能只改JSON就修改任意项目。

## A. 作者UE包与ACL真实轨道

有可信映射可跳过恢复；缺映射才编译DIA工具：

```powershell
& "$skill\scripts\character\reference\build_reference_tools.ps1" -WorkRoot "$work\tools" -VCVars '<VS>\VC\Auxiliary\Build\vcvars64.bat' -DiaSdk '<VS>\DIA SDK'
& "$work\tools\pdb_schema.exe" '<AUTHOR_PDB>' "$work\author\pdb_schema.json" '<VS>\DIA SDK\bin\amd64\msdia140.dll'
```

将授权exe的只读副本放`author_work/reference_binary/GuaMayCry.exe`，再运行`reference/build_mappings.py`与`write_usmap.py`；此PE/PDB布局是该作者构建特定的，记录exe/PDB SHA256、errors列表，失败不猜offset。PDB gait/secondary工具参数同schema工具。`summarize_reference.py`／`validate_outputs.py`消费`json_verified`／`json_usmap_verified`／`json_heavytest`来比较包和动作树，不替代轨道与PIE验收。

```powershell
& $python "$skill\scripts\character\reference\build_mappings.py"
& $python "$skill\scripts\character\reference\write_usmap.py"
Copy-Item -LiteralPath "$skill\scripts\character\reference\ArchiveProbe" -Destination "$work\ArchiveProbe" -Recurse
& '<DOTNET>' build "$work\ArchiveProbe\ArchiveProbe.csproj" -c Release -p:CUE4ParseProject='<CUE4PARSE>\CUE4Parse\CUE4Parse.csproj' -p:CUE4PARSE_SKIP_NATIVE=true
```

实际使用时把ArchiveProbe源码复制到工作区再build，避免bin/obj写入skill；以上展示csproj参数。`CUE4PARSE_SKIP_NATIVE`只跳bridge构建，不免除tracks需要DLL。CMake例：`cmake -S <CUE4PARSE>/CUE4Parse-Natives -B <WORK>/acl-build -A x64`，再`cmake --build <WORK>/acl-build --config Release`，把产生的DLL放ArchiveProbe输出旁。只需ACL时不补Oodle私有源码；依赖缺失时明确失败。

```powershell
$env:DMC5_REFERENCE_PAKS = '<AUTHOR_PAK_ROOT>'
$env:DMC5_TARGET_CONTENT = '<UE_PROJECT_DIR>\Content\DMC5\Vergil'
& '<DOTNET>' '<PROBE_OUTPUT>\ArchiveProbe.dll' "$work\author\json_tracks" usmap tracks
& '<DOTNET>' '<PROBE_OUTPUT>\ArchiveProbe.dll' "$work\author\json_target_mesh" heavytest usmap
```

mapping/usmap放输出父目录。确认`results.json`成功、`boundaries.json`各目标export Remaining=0，不能仅exit0。tools当前按作者动作／Vergil目标路径筛选，别声称支持任意包扫描。wrap优化追加周期首帧，payload标明ExplicitCompressedTrack；fallback仍是bind，不是源显式动画。

## B. 绑定、导入与步态

```powershell
& $blender -b --python "$skill\scripts\character\convert_tracks.py" -- --target '<TARGET_METADATA>' --source '<IDLE_TRACKS>' '<WALK_TRACKS>' '<JOG_TRACKS>' '<RUN_TRACKS>' '<WALKSTART_TRACKS>' '<RUNSTART_TRACKS>' --output "$work\author\converted_author" --basis-yaw-degrees -90 --allow-target-extra DMC5_Vergil_Skeleton --root-mode lock-first-transform
& $python "$skill\scripts\character\audit_tracks.py" '<WALK_TRACKS>' --metadata '<WALK_METADATA>' --pattern '^Coat' --output "$work\coat-audit.json"
```

`-90`／extra根／lock-first仅为本例经过测量的值。读全骨bind与matrix误差，不调yaw猜绑定；保留首帧动作。源root路程单独保留供胶囊相位匹配。

配置`DMC5_SKILL_IMPORT_CONFIG`，格式见binding-pipeline，第六段动作都指定独立asset名；`allow_replace=false`默认不覆盖现有动作。native先构建。其他UE工具用wrapper：

```powershell
$env:DMC5_CHARACTER_TOOL = 'ue_import_tracks'
& '<UE_EDITOR>' '<UE_PROJECT>' /Engine/Maps/Entry "-ExecutePythonScript=$skill\scripts\character\ue_run_tool.py" -NoLiveCoding -noxgeshadercompile
```

必须在单独测试进程运行，不控制用户交互编辑器。视需要显式`-RenderOffscreen -unattended`以及本地DDC；本机工具插件退出问题只临时加`-DisablePlugins=AllToolsets,SemanticSearchToolset,SemanticSearch`，不改工程配置。结束看报告与日志，不把进程exit当唯一成功证据。

原生动作导入RAW与compressed验收后，启用`allow_asset_writes`，换tool为`ue_build_locomotion_data`；需要材质修复才运行`ue_repair_vergil_materials`。`ue_audit_clothing_binding`为只读。自动步态验证tool为`ue_validate_locomotion_final`，需独立进程和`allow_automated_pie`。

## C. 原游戏chain→衣摆→验证

```powershell
& $python "$skill\scripts\character\parse_source_chains.py"
& $blender -b --python "$skill\scripts\character\map_source_chains.py"
```

先检查body/hair JSON回写、basis/scale、全骨误差、collider hashes和实际顶点influence；再在已构建native的正确UE工程执行`ue_create_chain_data`。已有正确角色不重导mesh或body动画。

自动验证：tool=`ue_validate_chains`，`DMC5_CHAIN_CAPTURE_STYLE=source`，`DMC5_CHAIN_RUN_TAG=final60_retry`。要复现实例固定60Hz，测试进程显式`-UseFixedTimeStep -FPS=60`并核对worldTime；未传固定设置则不能称固定60Hz。该脚本会加载实验map、进入PIE、临时capture并退出测试进程，不能跑进用户预览窗口。

```powershell
& $python "$skill\scripts\character\verify_chain_delivery.py"
& "$skill\scripts\character\inspect_chain_images.ps1" -WorkRoot '<CHAIN_WORK>' -ResultFile 'ue_chain_source_result_final60_retry.json'
& "$skill\scripts\character\inspect_locomotion_images.ps1" -WorkRoot '<AUTHOR_WORK>'
```

复核器需要完整报告／原图和`protected_manifests`；会在工作目录生成delivery视频、拼图、解码检查，不删除原图。诊断视频报告`ue_chain_video_result_fixed60.json`目前也供对照拼图，可在缺诊断报告时仅跳该组，不能跳源材质运行验收。保持768×960，VFR按模拟world time，不是实时性能录像。

## 发布前验证

用skill-creator quick_validate检查frontmatter；运行`validate_toolkit.py`检查引用、脚本语法、JSON、工具／native齐全及禁止游戏／二进制payload；再运行场景golden-case，确保角色合并没有损坏原场景资料。真实parser/converter和源码构建应在隔离工作区实跑，最终记录哪些仅syntax验证、哪些运行验证。远程上传需用户本轮授权，备份安装skill和发布仓库，保留远程新提交，普通fast-forward发布并读回HEAD，不force push。
