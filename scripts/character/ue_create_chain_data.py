import json
import traceback
from pathlib import Path

import unreal

from workflow_config import ue_context

ROOT = ue_context('chain_work', writes=True)
REPORT = {}


try:
    config = json.loads((ROOT / 'ue_chain_config.json').read_text(encoding='utf-8'))
    destination = '/Game/DMC5/Vergil/Validation_20261010'
    path = destination + '/DA_VergilSourceCoatChain'
    data = unreal.load_asset(path)
    if not data:
        factory = unreal.DataAssetFactory()
        factory.set_editor_property('data_asset_class', unreal.DMC5ChainData)
        data = unreal.AssetToolsHelpers.get_asset_tools().create_asset('DA_VergilSourceCoatChain', destination, unreal.DMC5ChainData, factory)
    groups = []
    for source in config['groups']:
        nodes = [unreal.DMC5ChainNode(bone=node['bone'], limit_axis_local=unreal.Vector(*node['limitAxisLocal']),
                                     hinge_normal_local=unreal.Vector(*node['hingeNormalLocal']),
                                     angle_limit_radians=node['angleLimitRadians'], collision_radius_cm=node['collisionRadiusCm'],
                                     angle_mode=node['angleMode']) for node in source['nodes']]
        groups.append(unreal.DMC5ChainGroup(nodes=nodes, pinned_node_count=source['pinnedNodeCount'], gravity_cm_per_second_squared=unreal.Vector(*source['gravityCmPerSecondSquared']),
                                           source_damping=source['sourceDamping'], source_spring_force=source['sourceSpringForce'],
                                           velocity_limit_cm_per_second=source['velocityLimitCmPerSecond'], friction=source['sourceFriction']))
    colliders = [unreal.DMC5ChainCollider(first_bone=source['first']['bone'], second_bone=source['second']['bone'],
                                         first_offset_cm=unreal.Vector(*source['first']['offsetCm']),
                                         second_offset_cm=unreal.Vector(*source['second']['offsetCm']), radius_cm=source['radiusCm'])
                 for source in config['colliders']]
    links = [unreal.DMC5ChainLink(group_a=source['groupA'], group_b=source['groupB'], node_count=source['nodeCount'],
                                mode=source['mode'], shrink_coefficient=source['sourceShrinkCoefficient'],
                                expand_coefficient=source['sourceExpandCoefficient']) for source in config['links']]
    data.set_editor_property('groups', groups)
    data.set_editor_property('colliders', colliders)
    data.set_editor_property('links', links)
    data.set_editor_property('source_chain_sha256', config['sourceChainSha256'])
    if not unreal.EditorAssetLibrary.save_loaded_asset(data, False):
        raise RuntimeError('Chain data save failed')
    bp_path = '/Game/DMC5/Vergil/BP_DMC5VergilCharacter'
    blueprint = unreal.load_asset(bp_path)
    character_class = unreal.load_class(None, bp_path + '.BP_DMC5VergilCharacter_C')
    default = unreal.get_default_object(character_class)
    original = default.get_editor_property('chain_data')
    REPORT['before'] = original.get_path_name() if original else None
    default.set_editor_property('chain_data', data)
    unreal.BlueprintEditorLibrary.compile_blueprint(blueprint)
    if not unreal.EditorAssetLibrary.save_loaded_asset(blueprint, False):
        raise RuntimeError('Chain data BP binding save failed')
    default = unreal.get_default_object(unreal.load_class(None, bp_path + '.BP_DMC5VergilCharacter_C'))
    if default.get_editor_property('chain_data') != data:
        raise RuntimeError('Chain data binding did not persist')
    REPORT.update({'asset': data.get_path_name(), 'groups': len(groups), 'nodes': sum(len(source['nodes']) for source in config['groups']),
                   'colliders': len(colliders), 'links': len(links), 'status': 'source_chain_data_bound_verified'})
except Exception:
    REPORT['error'] = traceback.format_exc()
    unreal.log_error(REPORT['error'])
finally:
    (ROOT / 'ue_chain_data_result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf-8')
