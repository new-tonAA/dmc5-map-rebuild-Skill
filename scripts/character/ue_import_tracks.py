import json
import math
import os
import re
import traceback
from pathlib import Path

import unreal


def components(pose):
    return {'T': [pose.translation.x, pose.translation.y, pose.translation.z],
            'Q': [pose.rotation.x, pose.rotation.y, pose.rotation.z, pose.rotation.w],
            'S': [pose.scale3d.x, pose.scale3d.y, pose.scale3d.z]}


def rotation_error(left, right):
    norm = math.sqrt(sum(value * value for value in left) * sum(value * value for value in right))
    if not math.isfinite(norm) or norm <= 0:
        raise ValueError('Invalid quaternion')
    return math.degrees(2 * math.acos(min(1.0, abs(sum(first * second for first, second in zip(left, right))) / norm)))


def main(config, report):
    mesh = unreal.load_asset(config['mesh'])
    if not mesh:
        raise RuntimeError('Target mesh missing')
    skeleton = mesh.get_editor_property('skeleton')
    native = getattr(unreal, config.get('native_library', 'DMC5AnimationValidationLibrary'), None)
    if native is None or not hasattr(native, 'finalize_authored_sequence'):
        raise RuntimeError('Compile scoped native finalize_authored_sequence helper before importing')
    destination = config['destination'].rstrip('/')
    if not re.fullmatch('/Game/(?:[A-Za-z0-9_]+/)+Anims', destination):
        raise RuntimeError('Use explicit independent /Game validation Anims destination')
    jobs = []
    seen_assets = set()
    for job in config['jobs']:
        name = job['asset_name']
        if not re.fullmatch('[A-Za-z][A-Za-z0-9_]*', name):
            raise ValueError('Invalid asset name')
        path = destination + '/' + name
        if path in seen_assets:
            raise ValueError('Duplicate import destination: ' + path)
        seen_assets.add(path)
        if unreal.EditorAssetLibrary.does_asset_exist(path) and not config.get('allow_replace', False):
            raise RuntimeError('Existing asset requires explicit allow_replace and backup: ' + path)
        payload = json.loads(Path(job['source']).read_text(encoding='utf-8-sig'))
        if payload['SampleCount'] < 2 or not math.isfinite(float(payload['SampleRate'])) or payload['SampleRate'] <= 0 or not float(payload['SampleRate']).is_integer():
            raise ValueError('Invalid sampling')
        if len({bone['Name'] for bone in payload['Bones']}) != len(payload['Bones']):
            raise ValueError('Duplicate bone tracks')
        if any(len(bone['Keys']) != payload['SampleCount'] for bone in payload['Bones']):
            raise ValueError('Track key count mismatch')
        for bone in payload['Bones']:
            for key in bone['Keys']:
                if len(key['T']) != 3 or len(key['Q']) != 4 or len(key['S']) != 3:
                    raise ValueError('Malformed key: ' + bone['Name'])
                if not all(math.isfinite(value) for value in key['T'] + key['Q'] + key['S']):
                    raise ValueError('Nonfinite key: ' + bone['Name'])
                if sum(value * value for value in key['Q']) <= 0:
                    raise ValueError('Zero quaternion: ' + bone['Name'])
        expected_length = (payload['SampleCount'] - 1) / payload['SampleRate']
        if abs(expected_length - payload['SequenceLength']) > 0.00001:
            raise ValueError('Source sequence length mismatch')
        jobs.append((name, path, payload))
    for name, path, payload in jobs:
        sequence = unreal.load_asset(path)
        if not sequence:
            factory = unreal.AnimSequenceFactory()
            factory.set_editor_property('target_skeleton', skeleton)
            sequence = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, destination, unreal.AnimSequence, factory)
        if not sequence or sequence.get_editor_property('skeleton') != skeleton:
            raise RuntimeError('Sequence skeleton mismatch')
        controller = sequence.get_editor_property('controller')
        controller.open_bracket('Write validated bone basis conversion', False)
        try:
            controller.remove_all_bone_tracks(False)
            controller.set_frame_rate(unreal.FrameRate(int(payload['SampleRate']), 1), False)
            controller.set_number_of_frames(unreal.FrameNumber(payload['SampleCount'] - 1), False)
            for bone in payload['Bones']:
                if not controller.add_bone_curve(bone['Name'], False):
                    raise RuntimeError('Cannot add bone: ' + bone['Name'])
                if not controller.set_bone_track_keys(bone['Name'], [unreal.Vector(*key['T']) for key in bone['Keys']],
                                                       [unreal.Quat(*key['Q']) for key in bone['Keys']],
                                                       [unreal.Vector(*key['S']) for key in bone['Keys']], False):
                    raise RuntimeError('Cannot write bone: ' + bone['Name'])
        finally:
            controller.close_bracket(False)
        root_motion_enabled = bool(config.get('root_motion_enabled', False))
        if payload.get('InPlace') and root_motion_enabled:
            raise ValueError('Do not consume root motion from already locked display animation')
        sequence.set_editor_property('enable_root_motion', root_motion_enabled)
        sequence.set_editor_property('force_root_lock', False)
        sequence.set_editor_property('rate_scale', 1.0)
        if not native.finalize_authored_sequence(sequence):
            raise RuntimeError('Platform fps/keys finalization failed')
        if sequence.get_editor_property('number_of_sampled_keys') != payload['SampleCount']:
            raise RuntimeError('Compressed key count differs from source')
        raw_options = unreal.AnimPoseEvaluationOptions(evaluation_type=unreal.AnimDataEvalType.RAW,
                                                      optional_skeletal_mesh=mesh, should_retarget=False)
        compressed_options = unreal.AnimPoseEvaluationOptions(evaluation_type=unreal.AnimDataEvalType.COMPRESSED,
                                                             optional_skeletal_mesh=mesh, should_retarget=False)
        raw_error = {'T': 0.0, 'Q': 0.0, 'S': 0.0}
        frames = sorted({0, payload['SampleCount'] // 4, payload['SampleCount'] // 2,
                         payload['SampleCount'] * 3 // 4, payload['SampleCount'] - 1})
        for frame in frames:
            pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(sequence, frame / payload['SampleRate'], raw_options)
            names = {str(name) for name in pose.get_bone_names()}
            if names != {bone['Name'] for bone in payload['Bones']}:
                raise RuntimeError('Evaluated bone identity/count mismatch')
            for bone in payload['Bones']:
                actual = components(pose.get_bone_pose(bone['Name'], unreal.AnimPoseSpaces.LOCAL))
                expected = bone['Keys'][frame]
                for axis in ('T', 'S'):
                    raw_error[axis] = max(raw_error[axis], max(abs(first - second) for first, second in zip(actual[axis], expected[axis])))
                raw_error['Q'] = max(raw_error['Q'], rotation_error(actual['Q'], expected['Q']))
        compressed_error = {'T': 0.0, 'Q': 0.0, 'S': 0.0}
        for frame in range(61):
            sample_time = sequence.get_play_length() * frame / 60
            raw = unreal.AnimPoseExtensions.get_anim_pose_at_time(sequence, sample_time, raw_options)
            compressed = unreal.AnimPoseExtensions.get_anim_pose_at_time(sequence, sample_time, compressed_options)
            for bone in payload['Bones']:
                first = components(raw.get_bone_pose(bone['Name'], unreal.AnimPoseSpaces.LOCAL))
                second = components(compressed.get_bone_pose(bone['Name'], unreal.AnimPoseSpaces.LOCAL))
                for axis in ('T', 'S'):
                    compressed_error[axis] = max(compressed_error[axis], max(abs(left - right) for left, right in zip(first[axis], second[axis])))
                compressed_error['Q'] = max(compressed_error['Q'], rotation_error(first['Q'], second['Q']))
        if raw_error['T'] > 0.002 or raw_error['Q'] > 0.05 or raw_error['S'] > 0.001:
            raise RuntimeError('Raw source roundtrip exceeds tolerance: ' + str(raw_error))
        if compressed_error['T'] > 0.002 or compressed_error['Q'] > 0.15 or compressed_error['S'] > 0.001:
            raise RuntimeError('Compressed playback exceeds tolerance: ' + str(compressed_error))
        if abs(sequence.get_play_length() - payload['SequenceLength']) > 0.00001:
            raise RuntimeError('Sequence duration mismatch')
        if not unreal.EditorAssetLibrary.save_loaded_asset(sequence, False):
            raise RuntimeError('Cannot save validated sequence')
        report['jobs'].append({'asset': path, 'bones': len(payload['Bones']), 'keys': payload['SampleCount'],
                                'rawError': raw_error, 'compressedError': compressed_error,
                                'rootMode': payload.get('RootMode', 'unknown'),
                                'rootMotionEnabled': root_motion_enabled})
    report['status'] = 'import_source_and_compressed_verified'


configuration_path = os.environ.get('DMC5_SKILL_IMPORT_CONFIG')
if not configuration_path:
    raise RuntimeError('Set DMC5_SKILL_IMPORT_CONFIG to an explicit JSON configuration path')
configuration = json.loads(Path(configuration_path).read_text(encoding='utf-8-sig'))
result = {'jobs': [], 'config': str(configuration_path)}
try:
    main(configuration, result)
except Exception:
    result['error'] = traceback.format_exc()
    unreal.log_error(result['error'])
finally:
    output = Path(configuration['report'])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding='utf-8')
