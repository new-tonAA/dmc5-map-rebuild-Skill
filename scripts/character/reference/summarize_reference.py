import json
import math
from collections import Counter
from pathlib import Path

from reference_config import reference_work

ROOT = reference_work()
DATA = ROOT / 'json_verified'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def native_export(name, type_name):
    return next(item for item in load(DATA / (name + '.json')) if item['Type'] == type_name)


def normalize(value):
    if isinstance(value, list):
        return [normalize(item) for item in value]
    if isinstance(value, dict):
        return {key: normalize(item) for key, item in value.items()}
    return value


def vector(value):
    return tuple(value[key] for key in ('X', 'Y', 'Z'))


def quat(value):
    return tuple(value[key] for key in ('X', 'Y', 'Z', 'W'))


def multiply(left, right):
    left_x, left_y, left_z, left_w = left
    right_x, right_y, right_z, right_w = right
    return (
        left_w * right_x + left_x * right_w + left_y * right_z - left_z * right_y,
        left_w * right_y - left_x * right_z + left_y * right_w + left_z * right_x,
        left_w * right_z + left_x * right_y - left_y * right_x + left_z * right_w,
        left_w * right_w - left_x * right_x - left_y * right_y - left_z * right_z,
    )


def rotate(rotation, value):
    inverse = (-rotation[0], -rotation[1], -rotation[2], rotation[3])
    return multiply(multiply(rotation, (*value, 0)), inverse)[:3]


def model_poses(reference):
    world = []
    output = {}
    for info, pose in zip(reference['FinalRefBoneInfo'], reference['FinalRefBonePose']):
        rotation = quat(pose['Rotation'])
        translation = vector(pose['Translation'])
        scale = vector(pose['Scale3D'])
        parent = info['ParentIndex']
        if parent >= 0:
            parent_rotation, parent_translation, parent_scale = world[parent]
            shifted = rotate(parent_rotation, tuple(value * factor for value, factor in zip(translation, parent_scale)))
            translation = tuple(value + shift for value, shift in zip(parent_translation, shifted))
            rotation = multiply(parent_rotation, rotation)
            scale = tuple(value * factor for value, factor in zip(scale, parent_scale))
        world.append((rotation, translation, scale))
        output[info['Name']] = {'rotation': rotation, 'translation': translation, 'scale': scale}
    return output


trees = {}
validation_errors = []
for path in sorted(DATA.glob('VergilActionTree_*.json')):
    if path.name.endswith(('.header.json', '.metadata.json')):
        continue
    asset = load(path)[0]
    properties = asset['Properties']
    nodes = properties['Nodes']
    by_id = {node['Id']: node for node in nodes}
    root = properties['RootNodeId']
    if len(by_id) != len(nodes):
        validation_errors.append(path.stem + ': duplicate node IDs')
    if root not in by_id:
        validation_errors.append(path.stem + ': missing root')
    visiting = set()
    visited = set()

    def walk(node_id):
        if node_id in visiting:
            validation_errors.append(path.stem + ': cycle at ' + node_id)
            return
        if node_id in visited:
            return
        if node_id not in by_id:
            validation_errors.append(path.stem + ': missing child ' + node_id)
            return
        visiting.add(node_id)
        for child in by_id[node_id]['Children']:
            walk(child)
        visiting.remove(node_id)
        visited.add(node_id)

    walk(root)
    unreachable = sorted(set(by_id) - visited)
    if unreachable:
        validation_errors.append(path.stem + ': unreachable nodes ' + ', '.join(unreachable))
    trees[path.stem] = {
        'package': asset['Package'], 'root': root, 'nodes': nodes,
        'nodeCount': len(nodes), 'reachableCount': len(visited), 'unreachableIds': unreachable,
        'typeCounts': dict(Counter(node['Type'].split('::')[-1] for node in nodes)),
    }
    (ROOT / 'actiontrees').mkdir(exist_ok=True)
    (ROOT / 'actiontrees' / path.name).write_text(json.dumps(trees[path.stem], ensure_ascii=False, indent=2), encoding='utf-8')

for tree_name, tree in trees.items():
    for node in tree['nodes']:
        subtree = node['Subtree'].get('AssetPathName', '')
        if subtree and subtree.rsplit('.', 1)[-1] not in trees:
            validation_errors.append(tree_name + ': missing subtree ' + subtree)

master = trees['VergilActionTree_Master']
master_nodes = {node['Id']: node for node in master['nodes']}
selector = master_nodes[master_nodes[master['root']]['Children'][0]]
priority = [{'displayName': master_nodes[node_id]['DisplayName']['CultureInvariantString'],
             'subtree': master_nodes[node_id]['Subtree']['AssetPathName']}
            for node_id in selector['Children']]
boundaries = load(DATA / 'boundaries.json')
reference_skeleton = native_export('Vergil_Default_UE_PBR_Skeleton', 'Skeleton')['ReferenceSkeleton']
heavytest_skeleton = next(item for item in load(ROOT / 'json_heavytest' / 'SK_DMC5_Vergil_Skeleton.metadata.json')
                         if item['Kind'] == 'Skeleton')['ReferenceSkeleton']
reference_world = model_poses(reference_skeleton)
heavytest_world = model_poses(heavytest_skeleton)
bone_checks = []
for name in ('root', 'Hip', 'Head', 'L_Thigh', 'L_Shin', 'L_UpperArm'):
    reference_pose = reference_world[name]
    heavytest_pose = heavytest_world[name]
    reference_location = reference_pose['translation']
    heavytest_location = heavytest_pose['translation']
    error = math.sqrt(sum((left - right) ** 2 for left, right in zip(reference_location, heavytest_location)))
    dot = abs(sum(left * right for left, right in zip(reference_pose['rotation'], heavytest_pose['rotation'])))
    angle = math.degrees(2 * math.acos(min(1, dot)))
    aligned_location = (heavytest_location[1] * -1, heavytest_location[0], heavytest_location[2])
    aligned_error = math.sqrt(sum((left - right) ** 2 for left, right in zip(reference_location, aligned_location)))
    bone_checks.append({'name': name, 'referenceWorldCm': reference_location,
                        'heavytestWorldCm': heavytest_location, 'directPositionErrorCm': error,
                        'positionErrorAfterYawAlignmentCm': aligned_error,
                        'directWorldRotationDifferenceDegrees': angle})

animations = []
for path in sorted(DATA.glob('*.metadata.json')):
    for item in load(path):
        if item['Kind'] != 'AnimSequence':
            continue
        animations.append({key: item[key] for key in ('Name', 'NumFrames', 'SequenceLength', 'RateScale',
                                                      'RootMotion', 'ForceRootLock', 'Codec')})

runtime = native_export('ABP_Vergil_ActionRuntime', 'ABP_Vergil_ActionRuntime_C')['Properties']
gait_nodes = {key: value for key, value in runtime.items() if key.startswith('AnimGraphNode_SourceGait')}
summary = {
    'parsedPackages': len(load(DATA / 'results.json')),
    'failedPackages': [item for item in load(DATA / 'results.json') if not item['Success']],
    'checkedExportBoundaries': len(boundaries),
    'boundaryMismatches': [item for item in boundaries if item['Remaining']],
    'actionTreeCount': len(trees), 'actionNodeCount': sum(tree['nodeCount'] for tree in trees.values()),
    'treeValidationErrors': validation_errors,
    'trees': [{key: value for key, value in tree.items() if key != 'nodes'} for tree in trees.values()],
    'masterPriority': priority, 'animations': animations, 'sourceGaitNodes': gait_nodes,
    'referenceBoneCount': len(reference_skeleton['FinalRefBoneInfo']),
    'heavytestBoneCount': len(heavytest_skeleton['FinalRefBoneInfo']),
    'heavytestOnlyBones': sorted(set(heavytest_world) - set(reference_world)),
    'referenceOnlyBones': sorted(set(reference_world) - set(heavytest_world)),
    'boneComparison': bone_checks,
}
(ROOT / 'reference_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({key: summary[key] for key in ('parsedPackages', 'checkedExportBoundaries', 'actionTreeCount',
                                              'actionNodeCount', 'treeValidationErrors', 'referenceBoneCount',
                                              'heavytestBoneCount', 'heavytestOnlyBones')}, ensure_ascii=False, indent=2))
for check in bone_checks:
    print(check)
if summary['failedPackages'] or summary['boundaryMismatches'] or validation_errors:
    raise SystemExit(1)
