import importlib
import json
import math
import sys
import types
from pathlib import Path

import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workflow_config import settings, work_root

CONFIG = settings()
ROOT = work_root('chain_work')
sys.path.insert(0, CONFIG['rei_parent'])
from rei_addon.REEMeshFile import REEMesh

namespace = types.ModuleType('chain_hash')
namespace.__path__ = [CONFIG['reader_modules']]
sys.modules['chain_hash'] = namespace
hash_wide = importlib.import_module('chain_hash.pymmh3').hash_wide
source_path = Path(CONFIG['source_body_mesh'])
mesh = REEMesh(source_path.read_bytes())
names = [mesh.nameTable.nameList[index] for index in mesh.boneNameIndexBuffer]
source_world = [Matrix(matrix.transformMatrix.tolist()).transposed() for matrix in mesh.armature.globalBoneTransforms]
parents = [bone.parent for bone in mesh.armature.boneHierarchy]
target_data = json.loads(Path(CONFIG['target_metadata']).read_text(encoding='utf-8'))
reference = next(item['ReferenceSkeleton'] for item in target_data if item['Kind'] == 'SkeletalMesh')
target_infos = reference['FinalRefBoneInfo']
target_indexes = {bone['Name']: index for index, bone in enumerate(target_infos)}
target_world = []
for info, pose in zip(target_infos, reference['FinalRefBonePose']):
    rotation = pose['Rotation']
    local = Matrix.LocRotScale(Vector([pose['Translation'][axis] for axis in 'XYZ']),
                              Quaternion((rotation['W'], rotation['X'], rotation['Y'], rotation['Z'])),
                              Vector([pose['Scale3D'][axis] for axis in 'XYZ']))
    target_world.append(target_world[info['ParentIndex']] @ local if info['ParentIndex'] >= 0 else local)
source_points = np.array([list(source_world[index].translation) for index in range(len(names))])
target_points = np.array([list(target_world[target_indexes[name]].translation) for name in names])
source_center = source_points.mean(axis=0)
target_center = target_points.mean(axis=0)
left, singular, right = np.linalg.svd((source_points - source_center).T @ (target_points - target_center))
rotation = right.T @ left.T
scale = singular.sum() / np.square(source_points - source_center).sum()
translation = target_center - scale * rotation @ source_center
basis = Matrix(rotation.tolist())
position_error = float(np.linalg.norm((scale * (rotation @ source_points.T)).T + translation - target_points, axis=1).max())
if abs(scale - 100) > 0.01 or position_error > 0.01 or abs(abs(np.linalg.det(rotation)) - 1) > 0.0001:
    raise RuntimeError('Source mesh cannot align to target bind: ' + str((scale, position_error, rotation)))
hashes = {hash_wide(name): index for index, name in enumerate(names)}
if len(hashes) != len(names):
    raise RuntimeError('Bone hash collision')
chain = json.loads((ROOT / 'body_chain.json').read_text(encoding='utf-8'))
settings = {item['id']: item for item in chain['ChainSettingsList']}
groups = []
for group in chain['ChainGroupList']:
    if not group['terminateNodeName'].startswith('CoatCloth_'):
        continue
    index = names.index(group['terminateNodeName'])
    indexes = []
    for count in range(group['nodeCount']):
        if index < 0:
            raise RuntimeError('Group parent chain too short')
        indexes.append(index)
        index = parents[index]
    indexes.reverse()
    nodes = []
    for source_index, source_node in zip(indexes, group['nodeList']):
        name = names[source_index]
        target_index = target_indexes[name]
        target_rotation = target_world[target_index].to_quaternion()
        source_rotation = source_world[source_index].to_quaternion()
        limit_rotation = Quaternion((source_node['angleLimitDirectionW'], source_node['angleLimitDirectionX'],
                                     source_node['angleLimitDirectionY'], source_node['angleLimitDirectionZ']))
        limit_world = basis @ (source_rotation @ (limit_rotation @ Vector((1, 0, 0))))
        limit_local = target_rotation.inverted() @ limit_world
        hinge_world = basis @ (source_rotation @ (limit_rotation @ Vector((0, 0, 1))))
        hinge_local = target_rotation.inverted() @ hinge_world
        nodes.append({'bone': name, 'boneIndex': target_index, 'collisionRadiusCm': source_node['collisionRadius'] * scale,
                      'limitAxisLocal': list(limit_local.normalized()), 'angleLimitRadians': source_node['angleLimitRad'],
                      'hingeNormalLocal': list(hinge_local.normalized()),
                      'angleMode': source_node['angleMode'], 'sourceAttrFlags': source_node['attrFlags']})
    setting = settings[group['settingID']]
    hip_height = target_world[target_indexes['Hip']].translation.z
    pinned_count = 1
    for node_index in range(1, len(nodes) - 1):
        if target_world[nodes[node_index]['boneIndex']].translation.z >= hip_height + 5.0:
            pinned_count = node_index + 1
        else:
            break
    groups.append({'terminal': group['terminateNodeName'], 'nodes': nodes, 'pinnedNodeCount': pinned_count,
                   'anchorParent': names[parents[indexes[0]]], 'sourceSettingID': setting['id'],
                   'gravityCmPerSecondSquared': list((basis @ Vector((setting['gravityX'], setting['gravityY'], setting['gravityZ']))) * scale),
                   'sourceDamping': setting['damping'], 'sourceSpringForce': setting['springForce'],
                   'sourceHardness': setting['hardness'], 'velocityLimitCmPerSecond': setting['velocityLimit'] * scale,
                   'sourceFriction': setting['friction'], 'sourceAttrFlags': group['attrFlags']})
colliders = []
for collision in chain['ChainCollisionList']:
    if collision['jointNameHash'] not in hashes or collision['pairJointNameHash'] not in hashes:
        raise RuntimeError('Unmapped source collision hash')
    if collision['chainCollisionShape'] != 2:
        raise RuntimeError('Unsupported source collision shape')
    endpoints = []
    for hash_name, prefix in (('jointNameHash', ''), ('pairJointNameHash', 'pair')):
        source_index = hashes[collision[hash_name]]
        target_index = target_indexes[names[source_index]]
        raw_position = Vector([collision[prefix + ('Pos' if prefix else 'pos') + axis] for axis in 'XYZ'])
        source_position = source_world[source_index] @ raw_position
        target_position = basis @ source_position * scale + Vector(translation)
        offset = target_world[target_index].to_quaternion().inverted() @ (target_position - target_world[target_index].translation)
        endpoints.append({'bone': names[source_index], 'offsetCm': list(offset)})
    colliders.append({'first': endpoints[0], 'second': endpoints[1], 'radiusCm': collision['radius'] * scale,
                      'sourceCollisionFilterFlags': collision['collisionFilterFlags']})
links = []
terminal_hashes = {hash_wide(group['terminal']): index for index, group in enumerate(groups)}
for link in chain['ChainLinkList']:
    if link['terminateNodeNameHashA'] not in terminal_hashes or link['terminateNodeNameHashB'] not in terminal_hashes:
        continue
    links.append({'groupA': terminal_hashes[link['terminateNodeNameHashA']], 'groupB': terminal_hashes[link['terminateNodeNameHashB']],
                  'nodeCount': link['nodeCount'], 'mode': link['linkMode'], 'sourceShrinkCoefficient': link['distanceShrinkLimitCoef'],
                  'sourceExpandCoefficient': link['distanceExpandLimitCoef']})
result = {'source': str(source_path), 'sourceChain': chain['source'], 'sourceChainSha256': chain['sha256'],
          'sourceToTargetBasis': [list(row) for row in basis], 'sourceToTargetScale': scale,
          'bindPositionMaxErrorCm': position_error, 'basisDeterminant': float(np.linalg.det(rotation)),
          'groups': groups, 'colliders': colliders, 'links': links,
          'simulationAdapter': 'world-space constrained chain particles after body animation; RE solver flags and update semantics are not claimed identical'}
influence_counts = {node['bone']: 0 for group in groups for node in group['nodes']}
for mainmesh in mesh.mainModel.lodGroups[0].mainmeshes:
    for submesh in mainmesh.submeshes:
        for weights in submesh.boneInfo:
            if weights is not None:
                influenced = set()
                for skin_index, weight in zip(weights.indices, weights.weights):
                    name = names[mesh.armature.skinBoneMap[int(skin_index)]]
                    if weight > 0 and name in influence_counts:
                        influenced.add(name)
                for name in influenced:
                    influence_counts[name] += 1
result['sourceVertexInfluenceCounts'] = influence_counts
if sum(influence_counts.values()) == 0:
    raise RuntimeError('No source mesh vertices weighted to chain bones')
(ROOT / 'ue_chain_config.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print('ALIGN', scale, position_error, 'basis', rotation.tolist())
for group in groups:
    print('CHAIN', group['terminal'], group['anchorParent'], 'pinned', group['pinnedNodeCount'], [node['bone'] for node in group['nodes']])
    for first, second in zip(group['nodes'], group['nodes'][1:]):
        bind_direction = (target_world[second['boneIndex']].translation - target_world[first['boneIndex']].translation).normalized()
        limit_direction = target_world[first['boneIndex']].to_quaternion() @ Vector(first['limitAxisLocal'])
        print('LIMIT', first['bone'], math.degrees(bind_direction.angle(limit_direction)), math.degrees(first['angleLimitRadians']))
print('COLLIDERS', [(item['first']['bone'], item['second']['bone'], item['radiusCm']) for item in colliders])
print('LINKS', links)
print('GEOMETRY', vars(mesh.mainModel).keys())
