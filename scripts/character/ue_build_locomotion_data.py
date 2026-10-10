import json
import math
import traceback
from pathlib import Path

import unreal

from workflow_config import ue_context

ROOT = ue_context('author_work', writes=True)
DESTINATION = '/Game/DMC5/Vergil/Validation_20261010'
JOBS = {'idle': ('Idle_Normal', 'Idle'), 'walk': ('Walk_Loop_SourceComplete', 'Walk'),
        'jog': ('Jog_Loop_SourceComplete', 'Jog'), 'run': ('Run_Loop_SourceComplete', 'Run'),
        'walk_start': ('Walk_Start_SourceComplete', 'WalkStart'), 'run_start': ('Run_Start_SourceComplete', 'RunStart')}
REPORT = {'clips': [], 'exitPhaseCalibration': []}


def positions(sequence, sample_time, mesh):
    options = unreal.AnimPoseEvaluationOptions(evaluation_type=unreal.AnimDataEvalType.COMPRESSED,
                                              optional_skeletal_mesh=mesh, should_retarget=False)
    pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(sequence, sample_time, options)
    return {name: pose.get_bone_pose(name, unreal.AnimPoseSpaces.WORLD).translation
            for name in ('Hip', 'Head', 'L_Foot', 'R_Foot', 'L_Hand', 'R_Hand', 'L_Shin', 'R_Shin')}


def calibrate(start, loop, mesh):
    end = positions(start, start.get_play_length(), mesh)
    candidates = []
    for frame in range(241):
        phase = frame / 240
        pose = positions(loop, phase * loop.get_play_length(), mesh)
        squared = 0.0
        total_weight = 0.0
        for name in end:
            weight = 2.0 if name.endswith('Foot') else 1.0
            delta = pose[name] - end[name]
            squared += (delta.x * delta.x + delta.y * delta.y + delta.z * delta.z) * weight
            total_weight += weight
        candidates.append((squared / total_weight, phase))
    error, phase = min(candidates)
    REPORT['exitPhaseCalibration'].append({'start': start.get_path_name(), 'loop': loop.get_path_name(),
                                           'phase': phase, 'jointPositionRmsCm': math.sqrt(error),
                                           'method': 'minimum endpoint joint-position error over 241 loop phases'})
    return phase


def main():
    mesh = unreal.load_asset('/Game/DMC5/Vergil/Meshes/SK_DMC5_Vergil')
    asset_path = DESTINATION + '/DA_AuthorLocomotion'
    data = unreal.load_asset(asset_path)
    if not data:
        factory = unreal.DataAssetFactory()
        factory.set_editor_property('data_asset_class', unreal.DMC5LocomotionData)
        data = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            'DA_AuthorLocomotion', DESTINATION, unreal.DMC5LocomotionData, factory)
    if not data:
        raise RuntimeError('Cannot create locomotion data')
    sequences = {}
    for property_name, (source, name) in JOBS.items():
        payload = json.loads((ROOT / 'converted_author' / (source + '.json')).read_text(encoding='utf-8'))
        sequence = unreal.load_asset(DESTINATION + '/Anims/A_Author_' + name)
        if not sequence or sequence.get_editor_property('skeleton') != mesh.get_editor_property('skeleton'):
            raise RuntimeError('Locomotion sequence unavailable: ' + name)
        distances = payload['RootDistanceCurveCm']
        if len(distances) != payload['SampleCount'] or any(right < left for left, right in zip(distances, distances[1:])):
            raise RuntimeError('Invalid root distance curve: ' + source)
        data.set_editor_property(property_name, unreal.DMC5SourceGaitClip(sequence=sequence, root_distance_curve_cm=distances))
        sequences[property_name] = sequence
        REPORT['clips'].append({'name': name, 'source': payload['SourcePackage'], 'keys': len(distances),
                                'rootDistanceCm': distances[-1], 'duration': sequence.get_play_length()})
    data.set_editor_property('walk_start_exit_phase', calibrate(sequences['walk_start'], sequences['walk'], mesh))
    data.set_editor_property('run_start_exit_phase', calibrate(sequences['run_start'], sequences['run'], mesh))
    data.set_editor_property('transition_duration', 0.2)
    if not unreal.EditorAssetLibrary.save_loaded_asset(data, False):
        raise RuntimeError('Locomotion data save failed')
    bp_path = '/Game/DMC5/Vergil/BP_DMC5VergilCharacter'
    blueprint = unreal.load_asset(bp_path)
    character_class = unreal.load_class(None, bp_path + '.BP_DMC5VergilCharacter_C')
    default = unreal.get_default_object(character_class)
    old = default.get_editor_property('locomotion_data')
    REPORT['previousData'] = old.get_path_name() if old else None
    default.set_editor_property('locomotion_data', data)
    unreal.BlueprintEditorLibrary.compile_blueprint(blueprint)
    if not unreal.EditorAssetLibrary.save_loaded_asset(blueprint, False):
        raise RuntimeError('Character locomotion binding save failed')
    default = unreal.get_default_object(unreal.load_class(None, bp_path + '.BP_DMC5VergilCharacter_C'))
    if default.get_editor_property('locomotion_data') != data:
        raise RuntimeError('Locomotion data binding did not persist')
    REPORT['asset'] = data.get_path_name()
    REPORT['status'] = 'created_bound_verified'


try:
    main()
except Exception:
    REPORT['error'] = traceback.format_exc()
    unreal.log_error(REPORT['error'])
finally:
    (ROOT / 'ue_build_locomotion_data_result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf-8')
