# M2 Round-2 Source-Truth Workflow

Use this reference for the M2 Street01/Street02/Street03 props rebuild after old parity or manifests have become suspect.

## 1. Establish the target

- Inspect every `UnrealEditor.exe` command line before any UE operation.
- Select the node whose `project_root` is exactly the target project; do not use the first discovered node.
- Use `unreal-remote-execution` through a runner that explicitly matches `project_root`.
- Never operate, close, or restart an unrelated UE project such as a MegaLights test project.
- Save the final map before every UE mutation and create a new pre-mutation backup under the selected backup root.

## 2. Parse SCN independently

Do not use an old parity report or manifest as source truth. Parse the original SCN files and retain:

- source scene and kind;
- object table index, object id, parent id, and complete parent chain;
- source local transform and composed world transform;
- every `via.render.Mesh` path and MDF path;
- prefab references and unresolved PFB paths.

For DMC5, preserve the parser fixes that made the six Street props SCNs parse correctly:

- `GameVersion.dmc5 == GameVersion.re2`;
- SCN header order is `userdataCount` then `prefabCount`;
- use `RSZUserDataInfo_TDB_LE_67` with the 24-byte embedded-RSZ layout;
- never fall back to the old 16-byte userdata/header reader.

The validated source-to-UE basis is `UE=(source X, source Z, source Y)`. Convert source quaternion `(qx,qy,qz,qw)` to `(qx,qz,qy,-qw)` and compose all parents before conversion.

For the `l02_16` Street03 small variant, a scoped class correction is required: `app.GimmickCondition.ConditionGroup.ConditionInfoList` is stored as a single Object reference in the failing file, not an array. Changing only that field from array to scalar parses the file as 423 objects / 403 mesh components with zero anchor errors, parent cycles, or source mesh/MDF misses. Keep this patch file-specific until other SCNs are independently validated.

## 3. Build the source material key

Parse every unique MDF2.10 referenced by the current source records. Do not pair by canonical material name, lexicographic order, or the first submesh number.

The stable key is:

`source mesh + source MDF + geo index + LOD index + mainmesh index + submesh index + MDF material index`

For mesh asset names, preserve the full sanitized tuple, for example `Submesh_-_0__0_0_1_0_`. The first submesh number alone is insufficient for multi-mainmesh assets.

Use these source roles:

- `ALBM/ALB` or semantic base-map types -> Base Color, sRGB on;
- `NRMR/NORM` or semantic normal types -> Normal, sRGB off, `TC_NORMALMAP`;
- `ATOS/AO` or semantic alpha/transmission/occlusion types -> Masks, sRGB off, `TC_MASKS`;
- `EMI/ALP/ALBA` and MDF-explicit emissive roles -> Emissive;
- never connect packed ATOS directly to Emissive;
- only use `NullWhite`, `NullNormalRoughness`, and `NullATOS` as legal Nulls.

Record shader type, MDF flags, inferred blend mode, opacity/mask role, source texture paths, resolved files, and unresolved texture reasons.

## 4. Resolve assets before actors

Use the UE AssetRegistry to enumerate all StaticMesh assets under the selected Adjacent folders; current actors are not a complete asset inventory.

For missing source pairs:

1. export the exact mesh/MDF pair with the Blender REI add-on;
2. write GLBs and export manifests under the selected UE project's `Saved/work` directory;
3. import them into a separate `PropsMissing` folder;
4. audit imported StaticMeshes and parse their complete `(geo,lod,mainmesh,submesh)` tuple;
5. rebuild the repair plan using pair identity, not only basename.

## 5. Rebuild actor instances

Replace only the old prop actors whose labels identify `AdjacentProp_*` or `AdjacentSmallProp_*`. Preserve lights, LocalCubemaps, geometry actors, and unrelated folders.

Create one StaticMeshActor per source submesh row using:

- source scene and kind;
- sequential source component index;
- source object id and parent chain;
- source mesh/MDF/material key;
- source-derived UE world transform.

In UE Python, `unreal.Transform` and `unreal.Rotator` do not accept a `Quat` in the same way as the mathematical source representation. For exact rotations use the native conversion:

```python
rotation = unreal.Quat(qx, qy, qz, qw).rotator()
actor.set_actor_rotation(rotation, False)
```

Do not hand-roll an Euler conversion unless it has been independently checked against UE's native `Quat.rotator()` result. A wrong positional `Rotator` constructor order can rotate many arbitrary props while leaving locations correct.

Validate by exact actor label/source-plan key, not nearest position or mesh basename. Required gates are actor present, StaticMesh present, mesh path match, position error, rotation error, scale error, and bounds.

## 6. Rebind materials without trusting imported GLB materials

Audit both StaticMesh slots and MaterialInstance parent/texture parameters. A populated slot can still point to glTF defaults.

The reliable sequence is:

1. export unique source TEX images with the REI TEX decoder;
2. import them in small UE batches and set role-specific sRGB/compression settings;
3. build a source-material rebind plan from the MDF key;
4. create source-truth MaterialInstances under a dedicated folder;
5. use per-actor material overrides so different source variants cannot share one wrong MI;
6. remove glTF parent/texture references from active actor overrides;
7. audit all active actors after rebinding.

If the old PBR parent produces sampler compile warnings, create a fresh parent with explicit `TextureSampleParameter2D` sampler types and matching legal Null defaults. Configure `NullATOS` as `TC_MASKS` and sRGB off before recompiling. Keep RE shader/blend differences documented when the UE graph is only an approximation.

Some `.rtex.4` files are render-target metadata only. If the file is a 64-byte RTEX header with zero payload, there are no source pixels to recover; record an explicit fallback instead of inventing a texture.

## 7. Lights and VLM

- Match source lights by `(source_scene, source_object_table_index)`; source object-table index must be retained in the extraction output.
- Compare source/UE position, rotation, type, intensity, color, shadow state, and retain raw range/cone/falloff/IES fields when semantic conversion is uncertain.
- UE Python `unreal.Color` uses channel ordering that can reverse source RGB when passed positionally; validate the stored color and correct the constructor order from source raw values.
- Keep l02_05 and l02_16 Street03 counts separate.
- Audit VLM actor presence, LightmassImportanceVolume, LocalCubemap assets, render-active state, bounds, and brick/indirection/ambient validity separately. Presence alone is not proof of valid VLM data.

## 8. Stop conditions

Do not claim complete restoration while any of these remain:

- unresolved source TEX/rtex files;
- source material rows without a source-truth target;
- glTF parent or placeholder texture on an active actor;
- missing actor, mesh mismatch, transform error, or degenerate bounds;
- unresolved PFB/nested-object limitation;
- l02_16 variant parse failure;
- unverified light semantics or VLM data.
