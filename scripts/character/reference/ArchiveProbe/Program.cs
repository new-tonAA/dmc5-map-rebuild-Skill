using CUE4Parse;
using CUE4Parse.FileProvider;
using CUE4Parse.MappingsProvider;
using CUE4Parse.MappingsProvider.Usmap;
using CUE4Parse.UE4.Assets;
using CUE4Parse.UE4.Assets.Exports.Animation;
using CUE4Parse.UE4.Assets.Exports.Animation.ACL;
using CUE4Parse.UE4.Assets.Exports.SkeletalMesh;
using CUE4Parse.UE4.Objects.Core.Math;
using CUE4Parse.UE4.Versions;
using System.Runtime.InteropServices;
using Newtonsoft.Json;
using Serilog;

Log.Logger = new LoggerConfiguration().MinimumLevel.Error().WriteTo.Console().CreateLogger();
CUE4ParseLog.UseLogger(Log.Logger);
Globals.FatalObjectSerializationErrors = true;
if (args.Contains("tracks"))
    NativeLibrary.Load(Path.Combine(AppContext.BaseDirectory, "CUE4Parse-Natives.dll"));
if (args.Length == 0) throw new ArgumentException("Pass an output directory outside the skill");
var outputDirectory = Path.GetFullPath(args[0]);
Directory.CreateDirectory(outputDirectory);
var boundaries = new List<object>();
Globals.DeserializationBoundaryCallback = (label, actual, expected) => boundaries.Add(new
{
    Label = label, Actual = actual, Expected = expected, Remaining = expected - actual
});
var heavyTestMode = args.Length > 1 && args[1] == "heavytest";
var provider = new DefaultFileProvider(
    Environment.GetEnvironmentVariable(heavyTestMode ? "DMC5_TARGET_CONTENT" : "DMC5_REFERENCE_PAKS")
        ?? throw new ArgumentException("Set DMC5_TARGET_CONTENT or DMC5_REFERENCE_PAKS"),
    heavyTestMode ? SearchOption.AllDirectories : SearchOption.TopDirectoryOnly,
    new VersionContainer(EGame.GAME_UE5_8),
    StringComparer.OrdinalIgnoreCase);
provider.MappingsContainer = args.Contains("usmap")
    ? new FileUsmapTypeMappingsProvider(Path.Combine(outputDirectory, "..", "GuaMayCry_pdb_recovered.usmap"))
    : new LocalMappings(Path.Combine(outputDirectory, "..", "mappings.json"));
Console.WriteLine($"Mapping types: {provider.MappingsForGame?.Types.Count}; enums: {provider.MappingsForGame?.Enums.Count}");
provider.Initialize();
Console.WriteLine($"Mounted containers: {provider.Mount()}; files: {provider.Files.Count}");
Console.WriteLine($"Global script names: {provider.GlobalData?.GlobalNameMap.Length}");
File.WriteAllLines(Path.Combine(outputDirectory, "paths.txt"), provider.Files.Keys.Order());
var targets = provider.Files.Keys.Where(path =>
    path.EndsWith(".uasset", StringComparison.OrdinalIgnoreCase) && (
    path.Contains("/Gameplay/ActionTrees/", StringComparison.OrdinalIgnoreCase) ||
    path.Contains("/Gameplay/Animation/", StringComparison.OrdinalIgnoreCase) ||
    path.Contains("/Vergil_Default_UE_PBR/SkeletalMeshes/", StringComparison.OrdinalIgnoreCase) ||
    path.Contains("/Vergil/Animations/01_Core/Idle/Idle_Normal", StringComparison.OrdinalIgnoreCase) ||
    path.Contains("/Vergil/Animations/02_Movement/MoveSet_A/", StringComparison.OrdinalIgnoreCase) && (
        path.Contains("_SourceComplete", StringComparison.OrdinalIgnoreCase) ||
        path.EndsWith("/Walk_Loop.uasset", StringComparison.OrdinalIgnoreCase)) ||
    heavyTestMode && (path.EndsWith("_Skeleton.uasset", StringComparison.OrdinalIgnoreCase) ||
        path.Contains("/Anims/", StringComparison.OrdinalIgnoreCase) ||
        path.EndsWith("/SK_DMC5_Vergil.uasset", StringComparison.OrdinalIgnoreCase))));
var results = new List<object>();
foreach (var path in targets.Order())
{
    try
    {
        var package = provider.LoadPackage(path);
        var header = new
        {
            Path = path,
            Names = package.NameMap.Select(entry => entry.Name),
            Imports = package.ImportMapLength,
            Exports = package.ExportMapLength,
            package.Summary.PackageFlags
        };
        var basename = Path.GetFileNameWithoutExtension(path);
        File.WriteAllText(Path.Combine(outputDirectory, basename + ".header.json"), JsonConvert.SerializeObject(header, Formatting.Indented));
        var exports = package.GetExports().ToArray();
        if (args.Contains("tracks"))
        {
            foreach (var animation in exports.OfType<UAnimSequence>())
                TrackExport.Write(animation, outputDirectory);
        }
        File.WriteAllText(Path.Combine(outputDirectory, basename + ".json"), JsonConvert.SerializeObject(exports, Formatting.Indented));
        var metadata = exports.Select(export => export switch
        {
            USkeleton skeleton => (object)new
            {
                Kind = "Skeleton", skeleton.Name, skeleton.BoneCount, skeleton.ReferenceSkeleton,
                skeleton.BoneTree, skeleton.Guid
            },
            USkeletalMesh mesh => new
            {
                Kind = "SkeletalMesh", mesh.Name, mesh.ReferenceSkeleton, mesh.ImportedBounds,
                MaterialCount = mesh.SkeletalMaterials.Length, LodCount = mesh.LODModels?.Length,
                mesh.Skeleton
            },
            UAnimSequence animation => new
            {
                Kind = "AnimSequence", animation.Name, animation.NumFrames,
                SequenceLength = animation.GetOrDefault<float>("SequenceLength"),
                RateScale = animation.GetOrDefault<float>("RateScale", 1),
                RootMotion = animation.GetOrDefault<bool>("bEnableRootMotion"),
                ForceRootLock = animation.GetOrDefault<bool>("bForceRootLock"),
                animation.CompressedTrackToSkeletonMapTable, animation.Skeleton,
                animation.TrackToSkeletonMapTable, animation.RawAnimationData,
                Codec = animation.CompressedDataStructure?.GetType().Name
            },
            _ => new { Kind = export.ExportType, export.Name }
        }).ToArray();
        File.WriteAllText(Path.Combine(outputDirectory, basename + ".metadata.json"), JsonConvert.SerializeObject(metadata, Formatting.Indented));
        results.Add(new { Path = path, Success = true, Exports = exports.Length });
        Console.WriteLine($"OK {path}");
    }
    catch (Exception exception)
    {
        results.Add(new { Path = path, Success = false, Error = exception.ToString() });
        Console.WriteLine($"FAIL {path}: {exception.GetBaseException().Message}");
    }
}
File.WriteAllText(Path.Combine(outputDirectory, "results.json"), JsonConvert.SerializeObject(results, Formatting.Indented));
File.WriteAllText(Path.Combine(outputDirectory, "boundaries.json"), JsonConvert.SerializeObject(boundaries, Formatting.Indented));
if (results.Any(result => Newtonsoft.Json.Linq.JObject.FromObject(result).Value<bool>("Success") == false))
    Environment.ExitCode = 1;

sealed class LocalMappings : JsonTypeMappingsProvider
{
    public LocalMappings(string path) => Load(path);
    public override void Load(string path, StringComparer? comparer = null)
    {
        var source = Newtonsoft.Json.Linq.JObject.Parse(File.ReadAllText(path));
        AddStructs(source["schemas"]!.ToString());
        foreach (var schema in MappingsForGame!.Types.Values)
        {
            foreach (var key in schema.Properties.Keys.ToArray())
            {
                var sourceProperty = schema.Properties[key];
                var property = (CUE4Parse.MappingsProvider.PropertyInfo)sourceProperty.Clone();
                property.Index = key - sourceProperty.Index;
                schema.Properties[key] = property;
            }
        }
        MappingsForGame!.Enums.Clear();
        foreach (var enumEntry in source["enums"]!.Children<Newtonsoft.Json.Linq.JProperty>())
        {
            MappingsForGame.Enums[enumEntry.Name] = enumEntry.Value.ToObject<Dictionary<long, string>>()!;
        }
    }
    public override void Load(byte[] bytes, StringComparer? comparer = null) => throw new NotSupportedException();
    public override void Reload() => throw new NotSupportedException();
}

static class TrackExport
{
    [DllImport("CUE4Parse-Natives", CallingConvention = CallingConvention.Cdecl)]
    private static extern unsafe void nReadACLData(IntPtr tracks, FTransform* referencePose, FTrackToSkeletonMap* mapping, FTransform* atoms);

    public static unsafe void Write(UAnimSequence animation, string directory)
    {
        if (animation.CompressedDataStructure is not FACLCompressedAnimData data)
            throw new InvalidOperationException("Animation has no ACL tracks: " + animation.Name);
        var skeleton = animation.Skeleton!.Load<USkeleton>()!;
        using var tracks = data.GetCompressedTracks();
        var validation = tracks.IsValid(true);
        if (validation != null) throw new InvalidOperationException(validation);
        var header = tracks.GetTracksHeader();
        var sampleCount = checked((int)header.NumSamples);
        var trackCount = checked((int)header.NumTracks);
        var mapping = animation.CompressedTrackToSkeletonMapTable;
        if (mapping.Length != trackCount) throw new InvalidOperationException("ACL track map length mismatch");
        var atoms = new FTransform[trackCount * sampleCount];
        var referencePose = skeleton.ReferenceSkeleton.FinalRefBonePose;
        fixed (FTransform* referencePointer = referencePose)
        fixed (FTrackToSkeletonMap* mappingPointer = mapping)
        fixed (FTransform* atomPointer = atoms)
        {
            nReadACLData(tracks.Handle, referencePointer, mappingPointer, atomPointer);
        }
        var keyCount = header.GetIsWrapOptimized() ? sampleCount + 1 : sampleCount;
        var boneToTrack = mapping.Select((value, index) => (value.BoneTreeIndex, index)).ToDictionary(value => value.BoneTreeIndex, value => value.index);
        var bones = skeleton.ReferenceSkeleton.FinalRefBoneInfo.Select((bone, boneIndex) => new
        {
            Name = bone.Name.Text,
            bone.ParentIndex,
            ExplicitCompressedTrack = boneToTrack.ContainsKey(boneIndex),
            Keys = Enumerable.Range(0, keyCount).Select(frame =>
            {
                var transform = boneToTrack.TryGetValue(boneIndex, out var trackIndex)
                    ? atoms[trackIndex * sampleCount + frame % sampleCount]
                    : referencePose[boneIndex];
                return new
                {
                    T = new[] { transform.Translation.X, transform.Translation.Y, transform.Translation.Z },
                    Q = new[] { transform.Rotation.X, transform.Rotation.Y, transform.Rotation.Z, transform.Rotation.W },
                    S = new[] { transform.Scale3D.X, transform.Scale3D.Y, transform.Scale3D.Z }
                };
            }).ToArray()
        }).ToArray();
        var payload = new
        {
            Name = animation.Name,
            SourcePackage = animation.Owner!.Name,
            SampleRate = header.SampleRate,
            SampleCount = keyCount,
            SequenceLength = animation.GetOrDefault<float>("SequenceLength"),
            ForceRootLock = animation.GetOrDefault<bool>("bForceRootLock"),
            RootMotionRootLock = animation.GetOrDefault<CUE4Parse.UE4.Objects.UObject.FName>("RootMotionRootLock").Text,
            ReferenceSkeleton = skeleton.ReferenceSkeleton,
            Bones = bones
        };
        File.WriteAllText(Path.Combine(directory, animation.Name + ".tracks.json"), JsonConvert.SerializeObject(payload));
        Console.WriteLine($"ACL {animation.Name}: {trackCount} tracks, {keyCount} keys at {header.SampleRate} fps, hash verified");
    }
}
