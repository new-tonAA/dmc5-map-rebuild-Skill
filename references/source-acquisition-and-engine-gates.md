# Source acquisition and engine gates (verified 2026-12-02)

Hard facts measured on a retail **Steam** install of DMC5 and on UE 5.6.1. Each item below
was confirmed by direct inspection; the negative results are recorded so nobody repeats them.

Placeholders: `<DMC5_INSTALL>` = Steam library folder of the game, `<UE_ROOT>` = engine install,
`<UE_PROJECT>` = target UE project.

# 1. What a Steam install actually gives you

`<DMC5_INSTALL>` contains:

- `re_chunk_000.pak` (about 31 GB in the retail build) — the base archive.
- `re_chunk_000.pak.patch_001..00N` — override layers. They must be applied **in numeric order
  on top of the base**, never read standalone. One patch can carry several GB of replacements.
- `re_dlc_000.pak` — may be an empty stub.
- Any mod framework output (`reframework/`, `natives/`, `dinput8.dll`, ...). This is **not** game
  source data; do not treat modded loose files as source truth.

There is no separate extraction folder. If `<DMC5_EXTRACT>` is referenced by an older report and
does not exist on the machine, the pipeline must be re-seeded from the archive above.

# 2. AKPK (RE Engine pak) header and entry table — measured layout

```
offset  size  field
0x00    4     magic "KPKA" (bytes 4B 50 4B 41)
0x04    2     version = 4 for DMC5/RE2-era builds
0x06    2     flags/reserved = 0
0x08    4     fileCount (u32)            e.g. 66948
0x0C    12    build/hash blob (opaque, do not interpret)
0x18    8     dataStart (u64)            == 0x10 + fileCount * 48
0x20    8     additional table field (opaque, e.g. 0x0D42)
0x28    8     additional table field (opaque, e.g. 0x55B0)
0x30    8     additional table field (opaque, e.g. 0x1402)
```

Entry table starts at `0x10`, **48 bytes per entry**:

```
+0x00  u64   index (descending counter, not a name)
+0x08  16B   opaque identity / hash field
+0x18  u64   file offset (absolute, first file lands right above dataStart)
+0x20  u64   file size
+0x28  u64   additional field
```

Sanity check that has to hold: `dataStart - 0x10 == fileCount * 48`. On a 66948-entry pak this is
`0x3108D0`; the first entry's offset (`0x311612` in the measured build) sits just above it.

# 3. Negative result: the archive stores no path names, and common Murmur3 does not match

- Scans of the first 16 MB, the last 8 MB, `DevilMayCry5.exe` (136 MB) and
  `re2_framework_log.txt` found **zero** occurrences of `location02`, `.scn.19`, `.tex.11` or
  `Prefab/`. Names are not recoverable from strings.
- A self-tested MurmurHash3 (x86_32 verified against `("hello", 0) == 0x248BFA47`,
  x64_128 verified against `("hello", 0) == 0xCBD8A7B341BD9B02 / 0x5B1E906A48AE1D19`) was run
  against 326 path variants:
  - base paths taken from parsed SCN truth, e.g.
    `Props/mesh/sm0038_storeWood01_01/sm0038_storeWood01_01.mesh`,
    `Props/mesh/sm0038_storeWood01_01/sm0038_storeWood01_01.mdf2`,
    `Prefab/Environments/StatickPropsHolder.pfb`,
    `location02/light/l02_common.scn.19`;
  - variants: lower/asis, with/without extension, leading `/`, `nativePC/` prefix, `\`
    separators, trailing `/`, `+".10"/".11"/".19"` suffixes;
  - seeds `0`, `0xFFFFFFFF`, `0x9747B28C`; compared against every aligned 4-byte word and every
    16-byte entry field.
  - **Result: 0 hits.** Do not assume an off-the-shelf Murmur3 variant maps these paths.

Consequence: you cannot extract "the file for path P" from a Steam pak without an external
name/hash mapping. Workable fallbacks, in cost order:

1. Import a community hash list / extraction tool that already carries the mapping, then extract
   only the resources you need.
2. Bruteforce by content magic: walk the entry table, pull each entry's header bytes, and classify
   by magic (SCN, MDF2, TEX, MESH, PFB). SCN and MDF payloads carry human-readable resource paths
   inside their RSZ user data, so a second pass over the candidates rebuilds the reference graph
   and lets you identify files by what they point at rather than by name.
3. Only if a variant hash is confirmed elsewhere, add it here with the exact string form used.

# 4. Reading a packaged Shipping build (cooked reference)

A collaborative build is usually delivered as `<Project>\Windows\<Name>_chunk\{Binaries,Content\Paks}`
plus `BuildInfo.json`. Read `BuildInfo.json` first — it carries `package`, `built`, `configuration`,
`git_head` and sometimes a `source_snapshot_sha256`. It does **not** carry the engine version.

Two independent probes give the engine floor, and only the second one is decisive:

1. **IoStore TOC version** — `.utoc` starts with the 16-byte magic `-==--==--==--==-` followed by a
   `u8` version. UE 5.6 tops out at `ReplaceIoChunkHashWithIoHash` (value 8), and newer engines reuse
   the same value, so a match here does **not** prove the build is 5.6.
2. **Pak footer version** — the last ~2 KB of the `.pak` contains the footer magic
   `E1 12 6F 5A` followed by an `int32` version. Ask the target engine's `UnrealPak.exe` to list the
   pak: if it answers `Invalid pak file version (N)`, the build is newer than that engine. Observed
   on UE 5.6.1: a 5.x project shipped a pak version `12` and 5.6 refused it, while the same build's
   `.utoc` reported version 8. The engine floor therefore has to be read from the pak footer.

Cross-check with cooked package headers when a reader is available: a cooked `.uasset` still starts
with `C1 83 2A 9E` and the `FileVersionUE5` word at `+0x10`, exactly like editor content.

Unpacking such a build without its matching engine:

- `retoc` (v0.1.5 tested) can enumerate raw chunks (`list`, `info`) — chunk ids and types
  (`ExportBundleData`, `BulkData`, `ShaderCode`) — and reports `compression_methods: [Oodle]`.
- It **cannot** recover package paths for a build newer than its supported container-header
  versions: `Failed to parse ContainerHeader ... Package metadata will be unavailable: failed to
  fill whole buffer`, then `packages: 0`, `container_header_version: None`. Placing
  `oo2core_9_win64.dll` next to the tool does not change that; the limitation is the header layout,
  not the decompressor.
- Do not spend time brute-forcing package names from cooked data. Either get the matching engine
  version, or use the build only as a runnable visual reference for A/B capture.

A Shipping build is still valuable as a *reference renderer*: it produces the collaborator's final
look, so it can serve as the B side of a G5 comparison without unpacking anything. Check free RAM
before launching it on a small-memory machine, and record its resolution and feature flags.

# 4b. Engine version gate — read it before opening a foreign backup

`.uasset` / `.umap` header layout (little endian, `LegacyFileVersion == -9`):

```
+0x00  4  package tag  C1 83 2A 9E
+0x04  4  LegacyFileVersion  (negative, e.g. -9)
+0x08  4  LegacyUE3Version
+0x0C  4  FileVersionUE4     (e.g. 522)
+0x10  4  FileVersionUE5     <-- the engine gate
```

- UE 5.6.1 supports `FileVersionUE5 <= 1017`
  (last enum in `Engine/Source/Runtime/Core/Public/UObject/ObjectVersion.h` is
  `OS_SUB_OBJECT_SHADOW_SERIALIZATION`).
- A backup authored in a newer engine shows `1018` or above and **will not load** in 5.6.
- Do not "fix" this by rewriting the version word to 1017. Tried on 4284 packages: the editor
  starts, then dies during asset discovery with a bogus multi-GB allocation
  (`Ran out of memory allocating 15534003664`), because the newer layout is parsed against older
  field rules and every subsequent offset shifts. Revert immediately if you already did it.
- Also strip plugins that do not exist in the target engine; a `.uproject` from a newer build may
  list `ModelContextProtocol`, `ToolsetRegistry`, `AllToolsets`, which 5.6 does not ship.
- Correct options: install the matching engine, or rebuild the content from source truth in the
  target engine. There is no byte-level downgrade path.
- **Verified on UE 5.8.4** (`5.8.4-58902052+++UE5+Release-5.8`): the object-version ceiling is
  `1018` (`IMPORT_TYPE_HIERARCHIES`). A headless Python commandlet opened the M2 backup, enumerated
  its asset registry (`SourceTruthMaterials=737`, `SourceTextures=786`, `PropsLarge=1056`,
  `PropsSmall=147`, `Maps=4`) and loaded one `Material` plus one `Texture2D` successfully. Gate 0
  evidence: `<UE_PROJECT>/Saved/work/gate0_v58.json`. The 1018 gate is therefore a real engine
  requirement, not a theory.

# 5. Windows Smart App Control blocks all UBT compilation

Symptom, from `Build.bat`:

```
Unhandled exception: FileLoadException: Could not load file or assembly
'<UE_PROJECT>\Intermediate\Build\BuildRules\<Project>ModuleRules.dll'.
应用程序控制策略已阻止此文件。 (0x800711C7)
```

Check with:

```powershell
(Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy').VerifiedAndReputablePolicyState
# 1 = enforced, 2 = evaluation, 0/absent = off
```

Measured effect of the policy (MSVC 14.38 on the same machine):

| step | result |
|---|---|
| `cl.exe` compile a plain C++ console program | **works** (`hello.obj` + `hello.exe` produced) |
| run that freshly built `hello.exe` | **blocked**: `An Application Control policy has blocked this file` |
| load a freshly built `.dll` into a signed host (UBT) | **blocked**: `FileLoadException 0x800711C7` |
| run a downloaded release binary of a known tool | works (reputation/signature path) |

So "it compiled" proves nothing about the code being runnable, and a local test harness built on this
machine cannot execute either. Verification has to fall back to: static consistency checks over the
port (declarations vs definitions, arity, generated-header placement), a runnable model in another
language as the behavioural oracle, and explicit "not executed" labels in the report.

Enforced value `1` blocks the dynamically compiled build-rule assemblies, so **no** C++ project
(and no C++ plugin such as a native MCP bridge) can be built, regardless of path or signature.
Practical consequences and workarounds:

- Keep the target project content-only (`"Modules": []`) while the policy is on, and drive the
  editor through Python instead of a game module.
- Python-only integrations still work: drop a plugin's `Content/Python` tree into
  `<UE_PROJECT>/Content/Python` and let `PythonScriptPlugin` run `init_unreal.py` on startup.
  This is how a C++-plugin-based MCP bridge can be used without compiling it.
- Turning the policy off is a machine-wide, irreversible user decision; never flip it silently.

# 6. Capture tooling for pixel-level parity

A RenderDoc-derived capture tool can be used without any hosted AI backend: its analysis server
speaks MCP over stdio and discovers a running GUI instance through
`%LOCALAPPDATA%\RenderTest\agent\ipc-v1\instances`. Register the bundled interpreter directly:

```jsonc
{
  "mcpServers": {
    "framecapture": {
      "command": "<FRAMECAPTURE_ROOT>\\runtime\\python\\python.exe",
      "args": ["-m", "rendertest_mcp.server"],
      "env": { "RENDERTEST_AGENT_ROOT": "%LOCALAPPDATA%\\RenderTest\\agent" }
    }
  }
}
```

The GUI must be open on the `.rdc`. The 35 tools include `pick_pixel`, `get_texture_stats`,
`pixel_history`, `debug_pixel`, `get_cbuffer`, `get_pass_resources`, `export_overlay` — enough to
trace one pixel's lighting samples and pass chain, which is what pixel-parity work needs.

# 7. Pixel-parity acceptance gates

Use these instead of "looks close". Freeze camera, resolution and post-process before comparing.

| Gate | Measure | Pass condition |
|---|---|---|
| G1 geometry | SCN-derived world transform per actor | position 0 cm, rotation < 1e-4, scale < 1e-4 |
| G2 materials | per-submesh ALBM/NRMR/ATOS/EMI binding and sampler | no glTF placeholder, no wrong Null, ATOS semantics verified |
| G3 lights | per-light position/direction/intensity/color/cone/falloff/IES | zero error on all source lights, IES assigned, IBL/probe/`.prb` reproduced |
| G4 post-process | `PZ_*` zone fields (AutoExposure, EV, LUT, tonemap) | field-for-field, no subjective exposure scaling |
| G5 pixels | same viewpoint A/B capture | 95% of pixels within ΔE2000 <= 2; every remaining diff attributed to a named pass |
| G6 pass structure | captured event tree | GBuffer/shadow/SSR/volumetric/post pass count and order match, diffs documented |
| G7 performance | per-pass GPU duration on the target machine | no regression at unchanged image quality |

Never report G3/G4 as passed because lights or a LUT exist, and never report G5 without an A/B
capture pair at a frozen viewpoint.

# 8. Hardware budget — match the settings to the machine, not to the ideal

Pixel parity is a *same-machine, same-resolution, same-settings* comparison. It is not a claim that
the target machine reproduces a console or high-end PC build. Measure the machine first, then pick
the comparison resolution from what it can sustain, and record both numbers next to every result.

Measure before the first launch:

```powershell
(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
(Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion)
(Get-CimInstance Win32_ComputerSystem).AutomaticManagedPagefile
Get-PSDrive C, D, E | Select-Object Name, @{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}}
```

`Win32_VideoController.AdapterRAM` is unreliable on integrated GPUs (it often reports 1 GB while the
GPU actually draws from system RAM). Treat the measured figure as an upper bound only.

Rules that follow from a shared-memory / integrated or small-VRAM target:

- **One region at a time.** Never open a whole-city overview, never load all prop families, never
  run a "select all + load" audit. Audit counts through the AssetRegistry, which does not load
  payloads, and only `load_asset` the single asset under test.
- **Never max out the renderer while iterating.** Lumen, Nanite, Virtual Shadow Maps, volumetric
  fog at high density, SSR at high quality, TSR at high quality all multiply cost on an iGPU. Do
  parity work with the cheapest feature set that reproduces the source pass structure, and record
  which features are off so the diff can be explained.
- **Cap streaming explicitly** instead of letting the engine guess: set a texture pool ceiling and a
  temp-memory ceiling, and apply a positive texture LOD bias during iteration. Reload the shader
  cache once, not per run.
- **Turn the editor into a viewer for audits.** Disable realtime viewport, use Unlit for texture
  review, and prefer commandlet/Python runs (`-NullRHI` where the task does not need rendering) so
  the editor is not holding a full scene in memory while a script walks assets.
- **Guarantee headroom before a heavy load.** On a 16 GB machine with other applications open,
  free physical memory is routinely under 2 GB. A system-managed pagefile may refuse to grow on a
  full volume, which is exactly how a 15 GB allocation turns into a hard editor crash with no
  diagnostic beyond `Ran out of memory allocating ...`. Check free RAM and free disk first, and
  close the editor between independent heavy validations.
- **Free the scene between areas.** Unload the level or restart the commandlet between regions
  rather than accumulating referenced assets; UE will not release them while the map holds actors.
- **Record the budget with the result.** Every G5/G7 number must state resolution, feature flags,
  pool sizes and the machine, otherwise it cannot be reproduced or compared later.

