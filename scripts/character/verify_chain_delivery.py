import hashlib
import json
import math
import subprocess
from pathlib import Path

from workflow_config import settings, work_root

CONFIG = settings()
ROOT = work_root('chain_work')
FFMPEG = Path(CONFIG['ffmpeg'])
RESULT_FILE = ROOT / CONFIG['chain_result']
runtime = json.loads(RESULT_FILE.read_text(encoding='utf-8'))
if runtime.get('error') or runtime.get('status') != 'chain_runtime_motion_verified':
    raise RuntimeError('Final runtime verification incomplete: ' + str(runtime.get('error')))
config = json.loads((ROOT / 'ue_chain_config.json').read_text(encoding='utf-8'))
if len(config['groups']) != 9 or len(config['colliders']) != 11:
    raise RuntimeError('Source chain mapping incomplete')
sources = []
for part in ('body', 'hair'):
    payload = json.loads((ROOT / (part + '_chain.json')).read_text(encoding='utf-8'))
    source = Path(payload['source'])
    actual_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    if actual_hash != payload['sha256'] or not payload['validation']['roundtripIdentical']:
        raise RuntimeError('Original source changed or parse roundtrip failed')
    sources.append({'part': part, 'path': str(source), 'sha256': actual_hash,
                    'groups': len(payload['ChainGroupList']),
                    'nodes': sum(group['nodeCount'] for group in payload['ChainGroupList']),
                    'settings': len(payload['ChainSettingsList']), 'colliders': len(payload['ChainCollisionList']),
                    'links': len(payload['ChainLinkList']), 'recordRoundtripIdentical': True})
protected = []
if not CONFIG.get('protected_manifests'):
    raise RuntimeError('Protected-file manifests are required for delivery verification')
for manifest in map(Path, CONFIG['protected_manifests']):
    for entry in json.loads(manifest.read_text(encoding='utf-8-sig')):
        digest = hashlib.sha256(Path(entry['Path']).read_bytes()).hexdigest()
        if digest.lower() != entry['Hash'].lower():
            raise RuntimeError('Protected file changed: ' + entry['Path'])
        if entry['Path'] not in {item['path'] for item in protected}:
            protected.append({'path': entry['Path'], 'unchanged': True})
if len(runtime['captures']) != 10 or len(runtime['sourceMaterials']) != 16:
    raise RuntimeError('Missing captures or original material overrides')
stage_results = []
for name in dict.fromkeys(sample['stage'] for sample in runtime['samples']):
    samples = [sample for sample in runtime['samples'] if sample['stage'] == name]
    vertices = [sample for sample in runtime['vertexSamples'] if sample['stage'] == name]
    if len(samples) < 20 or len(vertices) < 4:
        raise RuntimeError('Insufficient state samples: ' + name)
    enabled = name.startswith('On_')
    if any(sample['chainNodes'] != (69 if enabled else 0) for sample in samples):
        raise RuntimeError('Runtime chain node count mismatch')
    if any(not math.isfinite(sample['chainDisplacementCm']) or sample['chainDisplacementCm'] > 150 for sample in samples):
        raise RuntimeError('Simulation is unstable')
    if max(sample['chainLengthErrorCm'] for sample in samples) > 0.001:
        raise RuntimeError('Simulation changed segment lengths')
    if any(abs(sum(sample['weights']) - 1) > 0.001 for sample in samples):
        raise RuntimeError('Ground animation blend invalid')
    if any(abs(sample['matchedDistanceCm'] - sample['traveledDistanceCm']) > 0.05 for sample in samples):
        raise RuntimeError('Ground locomotion distance clock changed')
    if any(sample['coatVertexCount'] <= 0 or sample['maxBodyOffsetCm'] > 0.01 for sample in vertices):
        raise RuntimeError('Body vertices are affected by coat simulation')
    if enabled and max(sample['maxCoatOffsetCm'] for sample in vertices) < 1:
        raise RuntimeError('Coat bones changed but vertices did not')
    if not enabled and max(sample['maxCoatOffsetCm'] for sample in vertices) > 0.01:
        raise RuntimeError('Disabled coat simulation still changes vertices')
    stable = [sample for sample in samples if sample['elapsed'] > 0.25]
    stage_results.append({'stage': name, 'samples': len(samples), 'vertexSamples': len(vertices),
                          'maxChainDisplacementCm': max(sample['chainDisplacementCm'] for sample in samples),
                          'maxSegmentLengthErrorCm': max(sample['chainLengthErrorCm'] for sample in samples),
                          'maxNodePenetrationCm': max(sample['chainPenetrationCm'] for sample in samples),
                          'maxNodePenetrationAfterFirstQuarterSecondCm': max(sample['chainPenetrationCm'] for sample in stable),
                          'sampledCoatVertexCount': vertices[0]['coatVertexCount'],
                          'maxCoatVertexOffsetCm': max(sample['maxCoatOffsetCm'] for sample in vertices),
                          'maxBodyVertexOffsetCm': max(sample['maxBodyOffsetCm'] for sample in vertices)})
frames = runtime['videoFrames']
if len(frames) < 100:
    raise RuntimeError('Video capture incomplete')
for frame in runtime['captures'] + frames:
    header = Path(frame['path']).read_bytes()[:24]
    if header[:8] != b'\x89PNG\r\n\x1a\n' or (int.from_bytes(header[16:20], 'big'), int.from_bytes(header[20:24], 'big')) != (768, 960):
        raise RuntimeError('PNG capture invalid or resolution changed')
output = ROOT / 'delivery'
output.mkdir(exist_ok=True)
concat = output / 'coat_source_frames.concat.txt'
lines = ['ffconcat version 1.0']
for index, frame in enumerate(frames):
    duration = frames[index + 1]['worldTime'] - frame['worldTime'] if index + 1 < len(frames) else 1 / 12
    if duration <= 0:
        raise RuntimeError('Video sample times out of order')
    lines += ["file '" + Path(frame['path']).as_posix() + "'", 'duration ' + str(duration)]
lines.append("file '" + Path(frames[-1]['path']).as_posix() + "'")
concat.write_text('\n'.join(lines) + '\n', encoding='utf-8')
video = output / 'Vergil_Coat_SourceMaterials_OffOn.mp4'
subprocess.run([str(FFMPEG), '-hide_banner', '-loglevel', 'warning', '-y', '-f', 'concat', '-safe', '0', '-i', str(concat),
                '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-fps_mode', 'vfr', str(video)], check=True)
subprocess.run([str(FFMPEG), '-hide_banner', '-loglevel', 'error', '-i', str(video), '-f', 'null', 'NUL'], check=True)
frame_jobs = []
reports = [('source', runtime)]
diagnostic_path = ROOT / 'ue_chain_video_result_fixed60.json'
if diagnostic_path.exists():
    reports.append(('diagnostic', json.loads(diagnostic_path.read_text(encoding='utf-8'))))
for style, report in reports:
    for name in ('Off_Walk', 'On_Walk', 'Off_Run', 'On_Run', 'On_Stop', 'On_Turn'):
        candidates = [frame for frame in report['videoFrames'] if frame['stage'] == name]
        start = candidates[0]['worldTime']
        for offset in (0.5, 0.9, 1.3, 1.7):
            frame = min(candidates, key=lambda item: abs(item['worldTime'] - start - offset))
            frame_jobs.append({'style': style, 'stage': name, 'relativeTime': frame['worldTime'] - start,
                               'path': frame['path']})
(output / 'contact_sheet_jobs.json').write_text(json.dumps(frame_jobs, indent=2), encoding='utf-8')
for time_seconds in (3, 5.5, 12, 14.5, 17, 19):
    screenshot = output / ('video_check_' + str(time_seconds).replace('.', '_') + '.png')
    subprocess.run([str(FFMPEG), '-hide_banner', '-loglevel', 'error', '-y', '-ss', str(time_seconds), '-i', str(video),
                    '-frames:v', '1', '-update', '1', str(screenshot)], check=True)
result = {'status': 'source_chain_parse_and_coat_runtime_verified', 'date': '2026-10-10', 'runtimeReport': str(RESULT_FILE),
          'sourceData': sources, 'targetGroups': len(config['groups']), 'targetNodes': sum(len(group['nodes']) for group in config['groups']),
          'sourceWeightedChainBones': sum(count > 0 for count in config['sourceVertexInfluenceCounts'].values()),
          'sourceTargetBindMaxPositionErrorCm': config['bindPositionMaxErrorCm'], 'sourceTargetBasisDeterminant': config['basisDeterminant'],
          'runtimeSamples': len(runtime['samples']), 'vertexChecks': len(runtime['vertexSamples']), 'stages': stage_results,
          'video': str(video), 'videoFrames': len(frames), 'videoDurationOfSamplesSeconds': frames[-1]['worldTime'] - frames[0]['worldTime'],
          'protectedFiles': protected,
          'limitations': ['UE solver adapter is not the original RE solver, damping/spring update semantics are adapted',
                         'Pinned nodes above the waist are UE reproduction choices, not source chain fixed-node flags',
                         'Residual node collision overlap includes reset frames; no zero-penetration or self-collision claim',
                         'Node collision constraints do not prove every cloth triangle avoids clipping',
                         'Only nine coat chains are simulated; hair, boots, zipper, collars and wind remain unimplemented',
                         'Per-link collision nodes and source flags are decoded but not all applied by the solver',
                         'Fixed60 simulation and irregular image capture are validation, not frame-rate or performance measurement',
                         'Development target built; cooking and packaged game runtime are not verified']}
(ROOT / 'chain_delivery_validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps({key: value for key, value in result.items() if key not in ('stages', 'protectedFiles')}, indent=2))
