# 本机原场景流程与历史修复记录

保留统一角色skill合并前本机场景流程，防止远程更新覆盖本地历史。这里的2026-09-10/11计数和状态属于对应工程快照，不能直接当当前工程实测结果；较新远程场景／灯光说明见skill根及arcade-lighting-status.md。角色任务不套场景actor／灯光验收门槛。

# Validated M2 Round-2 path

For a continuation where old parity or manifests are not trusted, read [references/round2-source-truth.md](round2-source-truth.md). The key invariants are:

- Parse DMC5 SCN directly with the DMC5/re2 header and `RSZUserDataInfo_TDB_LE_67` fixes; retain full parent chains and source object-table indices.
- Key MDF material mappings by complete source mesh/MDF/geo/LOD/mainmesh/submesh/material identity; never pair by canonical name or first submesh number.
- Enumerate StaticMeshes with AssetRegistry before judging source props missing; export missing source mesh/MDF pairs with REI into the selected UE project's `Saved/work`, then import them under a separate `PropsMissing` folder.
- For Arcade specifically, audit `l02_01_arcade_propslarge.scn.19` and `l02_01_arcade_propssmall.scn.19` separately from the old 440-actor Arcade main scene. The two props SCNs contain 554 mesh objects, 98 unique mesh/MDF pairs, 236 primary submesh/material rows, and can require 1029 source-derived UE submesh actors. Match imported GLB StaticMeshes by the full `(geo, lod, mainmesh, submesh)` suffix, not by pair basename alone.
- Keep Arcade source textures in a separate plan/import root (`ArcadeSourceTextures`) and create source MI bindings from the Arcade MDF map; do not treat Interchange GLB materials as source truth. A successful Arcade Props audit requires zero actor, mesh, material, transform, and BaseColor/Normal/ATOS/Emissive parameter gaps.
- After importing source textures, configure by role before judging the render: BaseColor/Emissive `sRGB=True + TC_DEFAULT`; Normal `sRGB=False + TC_NORMALMAP`; ATOS `sRGB=False + TC_MASKS`. A whitewashed Arcade result can be caused by Normal/ATOS default sRGB/compression even when the BaseColor file exists; audit the texture settings and a floor material such as `sm0045_arcadeground*` before changing light intensity.
- Rebuild one actor per source submesh row and use UE's native `unreal.Quat(...).rotator()` for rotation writes; validate by exact source-derived actor label rather than nearest position.
- Rebind active actor materials from source MDF/TEX data with dedicated source-truth MaterialInstances and per-actor overrides; eliminate glTF parents and fix legal Null texture compression before compiling.
- Treat 64-byte zero-payload `.rtex.4` files as unrecoverable render-target metadata, not failed ordinary textures; retain an explicit fallback and report the source limitation.
- For `l02_16` small, keep the scoped `ConditionInfoList` scalar patch file-specific and require anchor/mesh/MDF validation before including its counts.
- For lighting, inventory every `location02/light/*.scn.19` first and classify rows as `active_target` versus `other_location02`; report both totals. Do not present an active-set count as a whole-location count, and do not add lights from unassembled room geometry to the final level just to raise parity numbers.
- `l02_common.scn.19` may fail after a valid prefix. Preserve the partial result when the prefix contains the 2 shared `DirectionalLight`, 3 `IBL`, and 3 `LightProbes`; label the tail parse as unresolved rather than discarding the valid environment components.
- Audit `via.render.IESLight` separately from Point/Spot. DMC5 extracted `.ies.2` resources can be private binary profiles beginning with `IES\0`; UE Interchange may identify the translator but produce no asset. Never substitute a built-in UE IES profile and call it source-exact; keep `ies_texture=null` explicit until the binary profile is independently decoded.
- Save the map and create a fresh backup before every UE mutation, then create a post-repair backup and a machine-readable validation report.

# Recorded bounded baseline: 2026-09-10 M2 mesh/material/texture repair

This is a bounded success that is safe to reuse for the current M2 restoration, but it is **not** a claim that every RE shader is reconstructed:

- The source-derived actor set remains `3746` material slots: `3720` source prop slots plus `26` Street GLB geometry slots. The current source-prop parent split is bounded: `3184` ordinary slots on `M_SourceTruthPropPBR`, `474` slots on `M_SourceTruthPropPBR_EmissiveFix`, and `62` slots on `M_SourceTruthPropPBR_InteriorFallback`. Street geometry remains `12` standard plus `14` masked slots.
- Fresh source validation for the Street GLB geometry produced `26/26` matched mesh/MDF submesh rows, `76` source texture references, and `0` missing source texture files. The one repeated 64-byte `efd_03_e2d_000_00.rtex.4` normal-detail reference remains an explicit unresolved fallback.
- The validated TEX export path is byte-preserving and orientation-specific: call `Texture.dll.LoadTEX` with `floatMode=0`, `hFlip=0`, and `vFlip=0`; read the returned 8-bit RGBA bytes, swap RGBA to PNG's BGRA memory order only, and do not apply an additional sRGB/linear transform. The previous `floatMode=True -> Blender float PNG` path caused material washout, and the first byte-preserving `vFlip=1` path caused vertically reversed textures even when channel means matched.
- The corrected path re-exported/imported `501` SourceTruth textures with `vFlip=0` and `0` failures. Role settings remain: BaseColor/Emissive `sRGB=True + TC_DEFAULT`; Normal `sRGB=False + TC_NORMALMAP`; ATOS `sRGB=False + TC_MASKS`. Validate orientation against the Blender/REI high-quality export, not channel averages alone.
- The ordinary Street family was successfully bounded to `12` materials using only `BaseMetalMap + NormalRoughnessMap`. They use a separate test parent `M_StreetGeometryStandardPBR_Test` with BaseColor, Normal, and Normal alpha to Roughness; no ATOS/Transparent/InteriorMap rows were included.
- The ATOS Street family was successfully bounded to `14` materials using `BaseMetalMap + NormalRoughnessMap + AlphaTranslucentOcclusionSSSMap`. They use a separate masked test parent `M_StreetGeometryMaskedPBR_Test` with ATOS R to AO and ATOS A to Opacity Mask. The unavailable e2d detail is ignored and reported, not invented.
- After the bounded repair and revalidation, parent usage is separated as `3184` ordinary `M_SourceTruthPropPBR`, `474` `M_SourceTruthPropPBR_EmissiveFix`, `62` `M_SourceTruthPropPBR_InteriorFallback`, `12` ordinary Street materials, and `14` masked Street materials. Any future repair must preserve this separation.
- The successful implementation artifacts are `export_source_textures_byte_preserving_uv0.ps1`, `import_source_textures_uv0_batch.py`, `street_geometry_mdf_map.json`, `ordinary_street_geometry_rebind_plan.mjs`, `rebind_remaining_ordinary_street_materials.py`, `atos_street_geometry_plan.json`, and `rebind_atos_street_geometry_family.py` under the project `Saved/work` directory. Treat these as the reproducible bounded pipeline, not as permission to bulk-reparent other materials.
- The post-success local backup is `E:\MobileLightStudy_Backups\M2_ROUND3_POST_source_byte_and_street_families_20260910_124150` for the texture/material state, followed by `M2_ROUND3_POST_spatial_lights_priority_20260910_153055` for the later light state.

# Recorded failure: 2026-09-10 M2 Round-3 material regression

The following regression was caused by the assistant and must not be repeated:

- A repair intended for only 26 Street GLB geometry materials was expanded to all 3746 newly added actors. Reparenting 762 unique MaterialInstances to one new generic parent changed 3720 source-derived prop materials that had not been proven wrong. **Never broaden a material repair target beyond the exact actor/material set being repaired.**
- `M_SourceTruthPropPBR_Corrected` was used as a universal parent for RE materials containing `InteriorMap`, `Transparent`, `Forward`, dissolve, alpha-test, emissive-mask, or other shader-specific behavior. A generic UE PBR graph is not source-exact for those materials. Keep standard opaque PBR, masked, transparent, interior-map, fake-light, and video/render-target materials in separate validated graph families.
- The parent graph was mutated in place without a clean connection audit. The original `M_SourceTruthPropPBR` retained stale expressions and its Emissive connection was not reliably verified; the replacement graph was only checked after bulk reparenting. **Create a new parent, inspect every material-property input connection, compile it, test one representative instance, and only then rebind a bounded set.**
- Source MDF texture roles were collapsed into a filename heuristic. `InteriorMap`, `BaseMetalMap`, `BaseMap`, `MetalMap`, `RoughnessMap`, `BreakDeadspaceEmissivemaskMap`, private `.rtex`, and legal Null textures cannot all be forced into `BaseColorTexture/NormalTexture/OcclusionTexture/EmissiveTexture`. Require exact MDF shader/flag/channel handling before assigning a UE parameter.
- A PowerShell `Texture.dll` TEX-to-PNG path wrote raw decoded bytes into PNG without independently validating channel order, alpha interpretation, orientation, linear/sRGB behavior, and rendered appearance against the existing REI/Blender importer. **Do not use an ad-hoc raw-byte PNG writer as source truth.** Use the validated REI decoder/export path or prove the replacement decoder with per-role image and byte/channel checks first.
- The repair was declared successful from parent/parameter audits before proving the actual rendered result for the repaired GLB materials. Asset existence and parameter presence are insufficient; validate the exact graph output and a bounded representative render before scaling up.
- The safe recovery procedure used for this incident is: snapshot the bad state, stop UnrealEditor before file restoration, restore the last known-good backup with a verified mirror copy, restart the target level, then audit actor/material/light counts. The known-good rollback for this incident was `M2_ROUND3_PRE_street_geometry_material_fix_20260910_102732`; the bad state was preserved separately as `M2_ROUND3_BAD_STATE_PRE_ROLLBACK_20260910_110755`.
- Legal source `NullWhite` is not automatically a missing texture. In this incident, eight remaining BaseColor `NullWhite` cases were source-authorized or otherwise unresolved special materials; do not replace them with guessed images.

- Old trailer/legacy materials are a separate scope. The current level still has `33` old Material assets referencing `PropsLarge/MissingExactTextures`; do not treat those paths as proof of SourceTruth correctness or rebind them through the `3720` source-prop pipeline. Audit their graph outputs and source MDF/TEX independently.

# Recorded lighting boundary: 2026-09-10 M2 source environment test

- `l02_common.scn.19` source values are authoritative for the shared environment: both DirectionalLight records use intensity `700`, `IBL_M02_01` uses exposure `70` with AddBlend intensity `9000`, and `IBL_M02_00` uses exposure `7` with AddBlend intensity `150`. Do not replace these with subjective UE values such as `1.8/0.8` or `1/1` and call the result source-correct.
- The decoded `IBL_M02_01` 2D source has average linear RGB about `0.4173633834`, while its Add source averages about `0.0010900608`; an imported cubemap can therefore look ineffective when the SCN exposure/AddBlend parameters are omitted.
- The bounded UE source-environment test maps DirectionalLight `700/700` and SkyLight intensity `70`; the Add IBL asset remains assigned but its current calibrated UE PostProcess intensity is `0.0` because direct use of source `AddBlendIntensity=9000` was invalid. It does not touch the 3720 source-derived prop materials, local lights, meshes, or texture assets.
- This test is not final parity. `IBL_M02_00`/`IBL_M02_02` layer/trimming behavior, raw `.lprb.3` LightProbe fields, and `lp_m02_merge_net.prb.9` indirection still require source-format validation before claiming the environment-light field is complete.

# Recorded 2026-09-11 ground-gap and lighting boundary

- A perceived Street01 road/ground gap was not caused by a missing main environment mesh: source `l02_02_street01.scn.19` has one render mesh with five primary material slots, and UE contains all five corresponding geometry actors with valid meshes and source-derived textures.
- The visible holes were reproduced by the bounded Street geometry masked parent: pavement ATOS alpha was connected to `OpacityMask`, while source ATOS alpha was below `85` for about `51.37%` of `m02_pavement01` and `47.06%` of `m02_pavement02`; the user confirmed that the opaque diagnostic test removed the holes.
- The confirmed bounded state uses a new opaque test parent under `/Game/DMC5/M2/Materials/StreetGeometryTest/Street01OpaqueTest` on `11` non-dissolve pavement actors across Street01, Street02, and Street03. It excludes `pavement01_dissolve`, `l02_cliff_mat`, Arcade main geometry, and Arcade Props. Do not broaden it blindly: convert this diagnostic into a source-faithful graph only after ATOS semantic validation.
- The current lighting is not a game-light reproduction. `104/104` direct Point/Spot/IES actors have source-matched parameters, but `7` IES profiles remain unassigned; RE `IBL` AddBlend/trimming, LightProbe interpolation, `.prb.9` indirection, VLM behavior, and actual lit-render parity remain unresolved. Never summarize the current state as full lighting parity or compensate with broad helper lights.

# Recorded 2026-09-10 lighting/material regression findings

- RE `AddBlendIntensity` is not a UE PostProcess `ambient_cubemap_intensity` value. Directly writing source `9000` into UE amplified the red-dominant Add cubemap and made the scene warm; keep the Add asset isolated and calibrate its UE scale separately.
- Source `IBL_M02_00/01` bodies are blue-dominant, while `IBL_M02_01_add` is a small red-dominant signal. A red result after Add isolation points first to intensity/unit scaling, not automatic R/B reversal.
- UE Python `unreal.Color` constructor order is `B,G,R,A`. When source SCN color arrays are treated as RGB, pass `[source B, source G, source R, 255]` to obtain UE fields `[R,G,B]`; do not reverse twice.
- `MaterialEditingLibrary.connect_material_property()` accepts the `Multiply` output name as the empty string in this UE build. Passing `"Output"` can silently leave `MP_EMISSIVE_COLOR` disconnected; always read back `get_material_property_input_node()` after compile.
- A stale special-material report may reference assets removed by a later rollback. Probe the current AssetRegistry and use current-project paths before rebind; current M2 fallback used existing `SourceTextures/Adjacent/*_interior`, not absent `SourceTextures/SpecialMaterial/*` assets.
- Current bounded special repair: `182` emissive MI assets use `M_SourceTruthPropPBR_EmissiveFix`; `8` InteriorMap MI assets use `M_SourceTruthPropPBR_InteriorFallback`. Do not broaden either parent to ordinary materials, and do not call the InteriorMap fallback source-exact.

# Recorded 2026-09-10 texture orientation regression

- The byte-preserving TEX export previously called `LoadTEX(... vFlip=1)` and validated only channel averages. That produced SourceTruth PNGs with image rows vertically reversed relative to the Blender/REI high-quality export, even though mesh UV numbers, texture paths, and channel means looked correct.
- The corrected export calls `LoadTEX(... vFlip=0)` for SourceTruth textures. Reimport all `501` textures with the existing role settings before judging UV/material parity.
- Do not infer a texture-orientation bug from actor transform data alone. For sampled `sm0001_building01_02/04`, source UV -> GLB UV -> UE StaticMesh UV values matched; the prior visible error was texture-image row orientation, not the UE world-basis quaternion conversion.
- Preserve the distinction between `MissingExactTextures` used by old trailer/legacy materials and SourceTruth texture assets. A valid-looking texture path or successful parameter audit does not prove the old trailer material is source-exact.

# Recorded 2026-09-11 legacy trailer texture correction

- The old trailer `MissingExactTextures` Material graphs were not universally disconnected: all `33` audited legacy Material assets had BaseColor and Normal property outputs connected, and their referenced texture assets loaded.
- Their earlier image extraction used Blender `floatMode=True + vFlip=True`, so the texture asset pixels could be vertically reversed or display-transformed even when the graph and asset paths looked valid.
- The bounded correction re-exported `53` unique trailer TEX resources from `props/mesh/sm7000_trailer` with `floatMode=0`, `hFlip=0`, `vFlip=0`, then replaced only the existing `MissingExactTextures` Texture2D assets in place. Import failures were `0`.
- Keep this legacy-trailer repair separate from the `3720` SourceTruth actor/material pipeline. Do not replace source-authorized NullWhite BaseColor or private movie `.rtex` payloads with guessed textures.

# Validation gates

- Blender render shows recognizable building, ground, and walls without checker/noise artifacts.
- Every active StaticMeshActor has a valid mesh and intended material slot.
- Base Color points to an ALBM-like texture and Normal points to an NRMR-like texture unless intentionally untextured or emissive-only.
- PropsLarge and architecture both exist; the scene has at least 30 valid StaticMesh actors/instances.
- Actors are distributed at SCN-derived positions rather than stacked at one origin.
- No `Video memory exhausted` or bulk texture duplication occurs.
- Source-truth actor validation reports zero missing actors, mesh mismatches, position errors, rotation errors, scale errors, and degenerate bounds before declaring the transform stage passed.

# Recorded 2026-09-11 lighting and emissive correction

- The active light labels are not one global source-file enumeration. The validated label offsets are Arcade `0-38`, Street01 `0-5`, Street02 `6-43`, Street03 `44-55`, and `l02_16` has its own `0-8` sequence. Use the explicit offsets when auditing or mutating lights; the old all-light audit falsely reported 30 missing actors because it used the wrong per-file sequence.
- With the corrected offsets, all `104/104` source Point/Spot/IES light actors are present. Do not spawn another full light batch from the false missing count.
- Source SpotLight and IESLight `v15_Falloff` was previously never written to UE: all `60` spot actors had UE defaults `light_falloff_exponent=8` and `use_inverse_squared_falloff=True`. The bounded repair maps source `v15_Falloff`/`v15` to UE `light_falloff_exponent` and sets `use_inverse_squared_falloff=False`; validation is `60/60` exact.
- The source IES resources are private `IES\0` `.ies.2` binaries containing `256` profile samples. UE `TextureFactory` rejected the generated standard-text IES conversion in this project, and exporting a `TextureLightProfile` through `TextureExporterPNG` crashed the editor with `SupportsTexture(Texture)`. Keep IES assignment explicitly unresolved; never bind a built-in UE profile as if it were source-exact.
- The first ATOS emissive approximation was wrong for color: it emitted `ATOS.A` as white. The bounded replacement parent `M_SourceTruthPropPBR_ATOS_EmissiveColorFix` uses `BaseColor RGB * OcclusionTexture A * EmissiveStrength` for Emissive and preserves BaseColor, Normal/Roughness, AO, and OpacityMask. It is bound only to the `23` `AlphaTranslucentOcclusionEmissiveMap` material instances; validation is `23/23` parent, BaseColor, Normal, ATOS, and strength matches.
- An emissive actor is not proof that a real light should be added. Current coverage audit found `92/100` audited emissive actor rows inside a source-light radius and only `8` boundary rows. Add fallback lights only after source fixture and color/range validation; do not flood the room to compensate for unresolved shaders.
- The failed IES import and the `TextureLightProfile` export crash are implementation failures to record, not reasons to alter ordinary material parents or replace source data with guessed assets.
- These checks prove only source-to-UE parameter application and graph connections, not final rendered parity. Do not summarize the whole light state as "光已 ok" while IES assignment, environment/light-probe/VLM behavior, and actual lit-result validation remain incomplete.
- A second light loss source was found: `51` active light radii were offset from source and `42` of `53` normal SpotLights had `inner_cone_angle=0` despite source `Cone/Spread`. The bounded repair writes source radius exactly and maps normal Spot `inner_cone=max(0, Cone-Spread)`; validation is `104/104` found with zero intensity/color/radius/inner-cone/outer-cone/shadow mismatches. This is still a parameter result, not final render parity.
- The current source-environment test adds only `M2_Arcade_IBL00_SourceBase_Test`, an unbound PostProcessVolume using `/Game/DMC5/M2/Lighting/IBLTest/IBL00_Cube_HDR` at the source `IBL_M02_00` exposure value `7`, priority `11` above the existing Add-IBL test volume. Keep it explicitly labeled as a test until actual lit-result validation confirms that it improves dark regions without recreating the earlier whitewash.

For the portable debugging history, read [references/arcade-case-study.md](arcade-case-study.md).

For a one-pass reusable implementation, read [references/arcade-quickstart.md](arcade-quickstart.md), then compare against [references/arcade-golden-result.json](arcade-golden-result.json). Run `scripts/validate_arcade_case.py` before touching a UE project and `scripts/ue_arcade_validation.py` inside UE after assembly.
