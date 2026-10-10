# 原游戏源数据与作者UE参考之间的切换

## 来源分工

- **DMC5原游戏安装/base+patch pak**：用于确认有效原始资源、版本及缺失依赖。
- **DMC5解包目录**：便于直接读取mesh/motlist/MDF/TEX/chain/prefab等；是解包快照，不保证与当前安装或补丁一致。
- **作者UE参考实现**：用于学习作者已经转换的动画、图、UE材质和运行组织；可能删除、简化、烘焙或重新创作部分系统，不是原游戏完整资源库。
- **工作目录/导出FBX/JSON/UE资产**：是派生结果。文件名相同不等于来源、版本、骨骼基和参数相同。

作者UE包缺少动画、物理/骨链、材质、碰撞或玩法数据，或者数据是常量但原游戏画面有明显动态时，直接读取本地原游戏相应资源。不要从“UE包没找到”推导“原游戏不存在”，也不要未经源检查就编造模拟参数。

## 调查顺序

1. 确认角色ID、外观变体、资源版本和待解决的具体系统。模型/动画/布料是分开的文件链；不要将同角色c00、普通版、污损版、魔人版混用。
2. 先从已提取的实际角色mesh、prefab/userdata和动画资源引用找到对应文件。骨链/碰撞/材料优先依据实际资源引用、骨名/hash和header，而非仅按文件名猜测。
3. 用本地现有正确版本解析器读取；确认magic、版本、offset/count、文件边界、节点/父链、引用hash和数值单位。工具未支持某格式时先记录已读prefix/未知字段并补充解析，不把不完整解码当源真值。
4. 解包目录缺依赖或版本疑似旧：查安装pak资源索引、base及patch覆盖关系。不能假设base包一定是最终值；确认索引/加载规则后选有效资源。
5. 必要时仅提取具体目标文件到当前workspace下新的研究目录。原安装、原解包文件、源视频、pak和导出历史只读保留，不为排查覆盖它们。
6. 记录每项来源绝对路径、hash、文件版本、变体、解析完整性，以及作者UE版本是否改造过。比较两者后再决定复用源参数还是明确使用UE近似。
7. 源参数转换到UE还需要核对单位/坐标、逐骨basis、碰撞体/约束方向、求解器语义和运行时实际结果。拿到chain文件不是已修复衣服。

如果两套来源都无法得到已验证参数，保留“未恢复”状态；可以提出或实现范围明确的UE近似，但不能宣称原游戏精确还原。

## 本机已确认入口（2026-10-10，使用前复核）

```text
游戏安装：D:\SteamLibrary\steamapps\common\Devil May Cry 5
原游戏exe：DevilMayCry5.exe
资源：re_chunk_000.pak，以及 re_chunk_000.pak.patch_001.pak ... patch_008.pak
解包根：D:\DMC5_Extract\natives\x64
作者UE参考：D:\GuaMayCry_Extract\paks
派生RE工作目录：D:\DMC5_Work
目标UE工程：D:\HeavyTest\MobileLightStudy.uproject
```

原游戏维吉尔body/hair链已找到：

```text
D:\DMC5_Extract\natives\x64\character\player\pl0300_vergil\pl0300_body\pl0300.chain.21
D:\DMC5_Extract\natives\x64\character\player\pl0300_vergil\pl0300_03_hair\pl0300_03.chain.21
```

身体链10808字节，头发链1672字节，header前DWORD为21。这里只证明文件存在并读过header，未验证参数解析或作者实际求解器。

衣摆下一步应读这些chain及其引用，核对节点对应Coat/Hair骨，再在独立UE衣摆测试配置里应用和运行。身体走路绑定已被用户确认，不能为了补衣摆重做或破坏它。

此处“只定位”是早期快照；后续已解析原身体22链/99节点、头发3链/6节点，并将9条大衣链独立适配到UE。当前证据与适配边界见 [character/secondary-motion.md](character/secondary-motion.md) 的“已实现的原游戏骨链适配”及本机`Saved/work/VergilChainResearch/chain_delivery_validation.json`。源文件仍只读，未应用的wind/其他服装链/flags不得当成已完成。
