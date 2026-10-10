import json
import traceback
from pathlib import Path

import unreal

from workflow_config import ue_context

ROOT = ue_context('author_work')
REPORT = {}


try:
    mesh = unreal.load_asset('/Game/DMC5/Vergil/Meshes/SK_DMC5_Vergil')
    physics = mesh.get_editor_property('physics_asset')
    post_process = mesh.get_editor_property('post_process_anim_blueprint')
    clothing = mesh.get_editor_property('mesh_clothing_assets')
    REPORT['mesh'] = mesh.get_path_name()
    REPORT['physicsAsset'] = physics.get_path_name() if physics else None
    REPORT['postProcessAnimBlueprint'] = post_process.get_path_name() if post_process else None
    REPORT['clothingAssets'] = [asset.get_path_name() for asset in clothing]
    bp_path = '/Game/DMC5/Vergil/BP_DMC5VergilCharacter'
    default = unreal.get_default_object(unreal.load_class(None, bp_path + '.BP_DMC5VergilCharacter_C'))
    component = default.get_editor_property('mesh')
    REPORT['component'] = component.get_path_name()
    override = component.get_editor_property('physics_asset_override')
    REPORT['componentPhysicsAssetOverride'] = override.get_path_name() if override else None
    REPORT['disablePostProcessBlueprint'] = bool(component.get_editor_property('disable_post_process_blueprint'))
    REPORT['disableRigidBodyAnimNode'] = bool(component.get_editor_property('disable_rigid_body_anim_node'))
    data = default.get_editor_property('locomotion_data')
    REPORT['locomotionData'] = data.get_path_name() if data else None
    sequence = unreal.load_asset('/Game/DMC5/Vergil/Validation_20261010/Anims/A_Author_Walk')
    options = unreal.AnimPoseEvaluationOptions(evaluation_type=unreal.AnimDataEvalType.COMPRESSED,
                                              optional_skeletal_mesh=mesh, should_retarget=False)
    bones = ('Hip', 'CoatCloth_00_01', 'CoatCloth_00_06', 'CoatCloth_08_03')
    samples = []
    for fraction in (0.0, 0.25, 0.5, 0.75):
        pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(sequence, sequence.get_play_length() * fraction, options)
        sample = {'fraction': fraction, 'bones': {}}
        for bone in bones:
            local = pose.get_bone_pose(bone, unreal.AnimPoseSpaces.LOCAL)
            component_pose = pose.get_bone_pose(bone, unreal.AnimPoseSpaces.WORLD)
            sample['bones'][bone] = {'localTranslation': [local.translation.x, local.translation.y, local.translation.z],
                                    'localRotation': [local.rotation.x, local.rotation.y, local.rotation.z, local.rotation.w],
                                    'componentTranslation': [component_pose.translation.x, component_pose.translation.y, component_pose.translation.z]}
        samples.append(sample)
    REPORT['walkCompressedSamples'] = samples
    REPORT['status'] = 'read_only_audited'
except Exception:
    REPORT['error'] = traceback.format_exc()
    unreal.log_error(REPORT['error'])
finally:
    (ROOT / 'ue_clothing_binding_audit.json').write_text(json.dumps(REPORT, indent=2), encoding='utf-8')
