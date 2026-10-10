# UE导入、播放与画面验证的已知陷阱

## 采样与压缩

- 源fps、数据model fps、platform sampling fps是不同检查点。检查keys、frames和sequence length，一次`set_frame_rate`成功不等于平台60fps。
- `FinalizeAuthoredSequence`的已验证实现：独立UAnimBoneCompressionSettings + UAnimCompress_BitwiseCompressOnly，T/Q/S `ACF_None`，`NotifyPopulated()`后cache/wait，检查model与平台fps、keys一致。验证codec不是最终优化codec。
- 本例61时刻全骨最大compressed rotation差约0.0795度（Idle）/0.0265度（Walk/Jog/Run），这些是本例结果，不是UE默认压缩的普遍保证。不要在没有检查性能/体积时称此codec最优。

## 避免静止/黑图假验证

- Editor中PlayAnimation/SetPosition可能没刷新render pose。已验证助手依次SetForceRefPose(false)、SingleNode、PlayAnimation、SetPosition、PlayRate0、TickAnimation0、RefreshBoneTransforms、CompleteParallelAnimationEvaluation、MarkRenderDynamicDataDirty、FlushRenderingCommands。它只供确定时间预览，不用它冒充运行时移动。
- UE Python Rotator构造顺序与C++易混淆；使用 `unreal.Rotator(yaw=90)` 关键字，不写模糊位置参数。
- 深色衣服用独立分槽伪彩/法线调制Unlit材质、component overrides诊断，不要修改公共父材质或资产槽。不从黑图/过曝图宣称形变正确。
- SceneCapture FinalColorLDR的手动曝光偏置需要EyeAdaptation show flag及持久渲染状态；否则本例曾拍全白受光图。调整仅限临时相机，不改环境光源解释模型问题。
- 浮点PF_FloatRGBA/PF_A32B32G32R32F在ImageWrite只支持EXR；PNG选择RGBA8。SceneColorHDRNoAlpha得到有效RGB但alpha可能0，System.Drawing SourceOver拼图会变黑。仅拼图内存副本alpha设255，或按RGB/SourceCopy处理；原图保持不变。
- 检查PNG分辨率、RGB可见像素/饱和比例、动作相位图片hash差异。不要因深色源材质把可见RGB误判空图。视频必须检查解码帧，不能仅文件存在/大小。

## 真实移动与步态

已正确绑定后才做步态，不用播放补丁掩盖bind basis错误：

- Walk/Jog/Run用同一归一phase采样，按相邻动作权重混合；需要使用同脚接触相位或校准循环。不同length对应各自时间`phase*duration`。
- 本例平均源root速度约185.537/356.879/601.767cm/s；500cm/s若固定1倍Run会速度不匹配。现用实际胶囊水平路程反求混合源根路程曲线，按速度连续权重。
- 变速不重置phase；状态切换缓存上一次最终输出local pose，blend到新姿态；起步可打断，停步平滑进Idle，不虚构不存在的Stop源动作。
- 起步root曲线有平台段时距离反求时间可能跳过无位移预备动作。应明确这个行为；若要求作者完整节奏，还需恢复预备动画与胶囊起步延迟，而不是谎称完全还原。
- 动画proxy PreUpdate在game thread读取movement和资产数据；Evaluate在动画线程只用快照。跨更新初始化要清空phase、累计距离和cached pose；LOD改变须让cache匹配bone container。
- 验证速度、实际world location、phase/animation clock、权重之和、EvaluationCount、状态中断。仅验证`matchedDistance==traveledDistance`证明的是时钟匹配，不是无滑步；脚掌contact/IK是另一个系统。

## 材质与运行环境

- BaseColor色彩采样，Normal normal-map采样，Roughness/Opacity按实际texture compression/sRGB选LinearColor或Masks，不照文件名一刀切。
- 本例共享父材质flat_rough/flat_white与Color sampler不匹配导致DefaultMaterial回退。复制角色专用4个父材质+16个MI，只修sampler，逐槽保留纹理/标量，以BP组件override绑定；不改共享父材质。
- 临时测试从`/Engine/Maps/Entry`开始，显式实验地图，不保存原关卡。XGE worker缺失可用`-noxgeshadercompile`；DDC置本工程目录，避免sandbox外Zen权限错误。
- 离屏PIE world time不动时读日志再检查Slate节流。仅本测试进程用`Slate.bAllowThrottling 0`，不要持久改用户设置。
- 本机SemanticSearch依赖链退出崩溃时，测试进程可临时`-DisablePlugins=AllToolsets,SemanticSearchToolset,SemanticSearch`；其他工程不要盲禁插件。源码构建和结果JSON成功、退出崩溃必须分别说明。
- 验证Editor和非Editor Development目标编译；后者不是cook/打包运行验收。启动演示前确认完整uproject命令行，保留其他UE进程。

## 输出分类

身体蒙皮正确、压缩播放正确、步态切换正确、材质回退修复、衣摆未接模拟、残余脚滑、特殊shader近似分别报告。使用原分辨率截图和拼图；不缩放/拉伸原视频来隐藏问题。
