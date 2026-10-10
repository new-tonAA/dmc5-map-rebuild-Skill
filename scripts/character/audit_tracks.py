import argparse
import json
import math
import re
from pathlib import Path


def angle(left, right):
    norm = math.sqrt(sum(number * number for number in left) * sum(number * number for number in right))
    if norm == 0:
        raise ValueError('Invalid quaternion')
    return math.degrees(2 * math.acos(min(1.0, abs(sum(first * second for first, second in zip(left, right))) / norm)))


def audit(payload, pattern, metadata=None):
    mapping = None
    if metadata is not None:
        animation = next(item for item in metadata if item.get('Kind') == 'AnimSequence')
        mapping = {entry['BoneTreeIndex'] for entry in animation['CompressedTrackToSkeletonMapTable']}
    infos = payload['ReferenceSkeleton']['FinalRefBoneInfo']
    indexes = {bone['Name']: index for index, bone in enumerate(infos)}
    results = []
    for bone in payload['Bones']:
        if not re.search(pattern, bone['Name'], re.I):
            continue
        first = bone['Keys'][0]
        translation = max(math.dist(first['T'], key['T']) for key in bone['Keys'])
        rotation = max(angle(first['Q'], key['Q']) for key in bone['Keys'])
        scale = max(math.dist(first['S'], key['S']) for key in bone['Keys'])
        results.append({'name': bone['Name'], 'maxLocalTranslationFromFirst': translation,
                        'maxLocalRotationFromFirstDegrees': rotation, 'maxLocalScaleFromFirst': scale,
                        'constant': translation < 0.00001 and rotation < 0.001 and scale < 0.00001,
                        'explicitCompressedTrack': None if mapping is None else indexes[bone['Name']] in mapping})
    return {'name': payload['Name'], 'bonePattern': pattern, 'matchingBones': len(results),
            'constantBones': sum(bone['constant'] for bone in results), 'bones': results,
            'interpretation': 'Constant local tracks still inherit parent motion. A missing compressed track can be bind-pose fallback; inspect metadata before calling it authored.'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('tracks', type=Path)
    parser.add_argument('--metadata', type=Path)
    parser.add_argument('--pattern', default='Coat|Cloth|Skirt|HairCloth|BootsCloth')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    metadata = json.loads(args.metadata.read_text(encoding='utf-8-sig')) if args.metadata else None
    report = audit(json.loads(args.tracks.read_text(encoding='utf-8-sig')), args.pattern, metadata)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'bones'}, indent=2))


if __name__ == '__main__':
    main()
