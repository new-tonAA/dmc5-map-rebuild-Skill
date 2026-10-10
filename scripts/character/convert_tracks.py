import argparse
import json
import math
import sys
from pathlib import Path

from mathutils import Matrix, Quaternion, Vector


def transform(value):
    if 'T' in value:
        translation, rotation, scale = value['T'], value['Q'], value['S']
    else:
        translation = [value['Translation'][axis] for axis in ('X', 'Y', 'Z')]
        rotation = [value['Rotation'][axis] for axis in ('X', 'Y', 'Z', 'W')]
        scale = [value['Scale3D'][axis] for axis in ('X', 'Y', 'Z')]
    if not all(math.isfinite(number) for number in translation + rotation + scale):
        raise ValueError('Nonfinite transform')
    if min(abs(number) for number in scale) < 0.0000001:
        raise ValueError('Noninvertible bind scale')
    if sum(number * number for number in rotation) < 0.000000000001:
        raise ValueError('Invalid zero quaternion')
    quaternion = Quaternion((rotation[3], *rotation[:3]))
    quaternion.normalize()
    return Matrix.LocRotScale(Vector(translation), quaternion, Vector(scale))


def reference(value):
    if isinstance(value, list):
        value = next(item for item in value if item.get('Kind') == 'SkeletalMesh')
    return value.get('ReferenceSkeleton', value)


def hierarchy(skeleton):
    infos = skeleton['FinalRefBoneInfo']
    if len(infos) != len(skeleton['FinalRefBonePose']):
        raise ValueError('Reference pose count mismatch')
    if len({bone['Name'] for bone in infos}) != len(infos):
        raise ValueError('Duplicate bone names')
    for index, bone in enumerate(infos):
        if not -1 <= bone['ParentIndex'] < index:
            raise ValueError('Bones must be parent-first: ' + bone['Name'])
    return infos


def worlds(infos, locals_):
    output = []
    for bone, local in zip(infos, locals_):
        parent = bone['ParentIndex']
        output.append(output[parent] @ local if parent >= 0 else local)
    return output


def error(left, right):
    return max(abs(left[row][column] - right[row][column]) for row in range(4) for column in range(4))


def convert(source, target, basis, args):
    source_reference = reference(source)
    source_infos = hierarchy(source_reference)
    target_infos = hierarchy(target)
    source_names = {bone['Name']: index for index, bone in enumerate(source_infos)}
    target_names = {bone['Name']: index for index, bone in enumerate(target_infos)}
    if set(source_names) - set(target_names):
        raise ValueError('Target is missing source bones: ' + str(sorted(set(source_names) - set(target_names))))
    extra = set(target_names) - set(source_names)
    if extra - set(args.allow_target_extra):
        raise ValueError('Unapproved target-only bones: ' + str(sorted(extra)))
    source_bind = worlds(source_infos, [transform(value) for value in source_reference['FinalRefBonePose']])
    target_bind = worlds(target_infos, [transform(value) for value in target['FinalRefBonePose']])
    target_bind_inverse = [value.inverted() for value in target_bind]
    source_bind_inverse = [value.inverted() for value in source_bind]
    bind_error = max((basis @ source_bind[index].translation - target_bind[target_names[bone['Name']]].translation).length
                     for index, bone in enumerate(source_infos))
    if bind_error > args.bind_tolerance_cm:
        raise ValueError(f'Bind head mismatch {bind_error} cm; inspect basis, units, skeleton identity')
    tracks = {bone['Name']: bone for bone in source['Bones']}
    if len(tracks) != len(source['Bones']) or set(tracks) != set(source_names):
        raise ValueError('Require one expanded track per source bone; distinguish missing tracks from reference fallback')
    count = int(source['SampleCount'])
    if count < 2 or float(source['SampleRate']) <= 0:
        raise ValueError('Invalid source sampling')
    if any(len(track['Keys']) != count for track in tracks.values()):
        raise ValueError('Track key count mismatch')
    root = source_infos[0]['Name']
    if source_infos[0]['ParentIndex'] != -1:
        raise ValueError('Missing source root')
    first_root = transform(tracks[root]['Keys'][0])
    root_distances = [0.0]
    plane = {'XY': (0, 1), 'XZ': (0, 2), 'YZ': (1, 2)}[args.root_plane]
    for previous, current in zip(tracks[root]['Keys'], tracks[root]['Keys'][1:]):
        delta = basis.to_3x3() @ (transform(current).translation - transform(previous).translation)
        root_distances.append(root_distances[-1] + math.hypot(delta[plane[0]], delta[plane[1]]))
    converted = [{'Name': bone['Name'], 'ParentIndex': bone['ParentIndex'], 'Keys': []} for bone in target_infos]
    basis_inverse = basis.inverted()
    deformation_error = 0.0
    recomposition_error = 0.0
    adjacent_dot = 1.0
    for frame in range(count):
        locals_ = [transform(tracks[bone['Name']]['Keys'][frame]) for bone in source_infos]
        if args.root_mode == 'lock-first-transform':
            locals_[0] = first_root.copy()
        source_world = worlds(source_infos, locals_)
        desired_world = []
        for index, bone in enumerate(target_infos):
            source_index = source_names.get(bone['Name'])
            desired_world.append(target_bind[index].copy() if source_index is None else
                                 basis @ source_world[source_index] @ source_bind_inverse[source_index] @ basis_inverse @ target_bind[index])
        recomposed = []
        for index, bone in enumerate(target_infos):
            parent = bone['ParentIndex']
            local = desired_world[parent].inverted() @ desired_world[index] if parent >= 0 else desired_world[index]
            translation, rotation, scale = local.decompose()
            rotation.normalize()
            if converted[index]['Keys']:
                previous = converted[index]['Keys'][-1]['Q']
                previous_rotation = Quaternion((previous[3], *previous[:3]))
                if rotation.dot(previous_rotation) < 0:
                    rotation.negate()
                adjacent_dot = min(adjacent_dot, rotation.dot(previous_rotation))
            key = {'T': list(translation), 'Q': [rotation.x, rotation.y, rotation.z, rotation.w], 'S': list(scale)}
            converted[index]['Keys'].append(key)
            rebuilt_local = transform(key)
            recomposed.append(recomposed[parent] @ rebuilt_local if parent >= 0 else rebuilt_local)
            recomposition_error = max(recomposition_error, error(desired_world[index], recomposed[index]))
        for source_index, bone in enumerate(source_infos):
            target_index = target_names[bone['Name']]
            expected = basis @ source_world[source_index] @ source_bind_inverse[source_index] @ basis_inverse
            actual = recomposed[target_index] @ target_bind_inverse[target_index]
            deformation_error = max(deformation_error, error(expected, actual))
    if max(deformation_error, recomposition_error) > args.matrix_tolerance or adjacent_dot < 0:
        raise ValueError('Conversion cannot preserve matrices; inspect shear/nonuniform scale and quaternion continuity')
    payload = {'Name': source['Name'], 'SampleRate': source['SampleRate'], 'SampleCount': count,
               'SequenceLength': (count - 1) / source['SampleRate'], 'InPlace': args.root_mode != 'preserve',
               'RootMode': args.root_mode, 'SourcePackage': source.get('SourcePackage'),
               'ReferenceSkeleton': target, 'Bones': converted, 'RootDistanceCurveCm': root_distances}
    report = {'name': source['Name'], 'bones': len(converted), 'keys': count, 'fps': source['SampleRate'],
              'bindHeadErrorCm': bind_error, 'deformationMatrixError': deformation_error,
              'modelRecompositionError': recomposition_error, 'minimumAdjacentQuaternionDot': adjacent_dot,
              'basisYawDegrees': args.basis_yaw_degrees, 'rootMode': args.root_mode, 'rootPlane': args.root_plane,
              'rootPathDistanceCm': root_distances[-1], 'averageRootSpeedCmPerSecond': root_distances[-1] / payload['SequenceLength'],
              'targetOnlyBones': sorted(extra)}
    return payload, report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--target', type=Path, required=True)
    parser.add_argument('--source', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--basis-yaw-degrees', type=float, default=0.0)
    parser.add_argument('--allow-target-extra', action='append', default=[])
    parser.add_argument('--root-mode', choices=('preserve', 'lock-first-transform'), default='preserve')
    parser.add_argument('--root-plane', choices=('XY', 'XZ', 'YZ'), default='XY')
    parser.add_argument('--bind-tolerance-cm', type=float, default=0.002)
    parser.add_argument('--matrix-tolerance', type=float, default=0.01)
    parser.add_argument('--overwrite', action='store_true')
    arguments = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    args = parser.parse_args(arguments)
    target = reference(json.loads(args.target.read_text(encoding='utf-8-sig')))
    basis = Matrix.Rotation(math.radians(args.basis_yaw_degrees), 4, 'Z')
    args.output.mkdir(parents=True, exist_ok=True)
    reports = []
    for path in args.source:
        source = json.loads(path.read_text(encoding='utf-8-sig'))
        if Path(source['Name']).name != source['Name'] or source['Name'] in ('.', '..'):
            raise ValueError('Unsafe clip name')
        destination = args.output / (source['Name'] + '.json')
        if destination.exists() and not args.overwrite:
            raise FileExistsError(destination)
        payload, report = convert(source, target, basis, args)
        destination.write_text(json.dumps(payload), encoding='utf-8')
        reports.append(report)
        print(json.dumps(report), flush=True)
    (args.output / 'validation.json').write_text(json.dumps(reports, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
