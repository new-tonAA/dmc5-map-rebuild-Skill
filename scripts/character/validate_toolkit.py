import ast
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
required = (
    'references/character/binding-pipeline.md',
    'references/character/ue-validation-and-playback.md',
    'references/character/secondary-motion.md',
    'references/character/chain-pipeline.md',
    'references/character/native-integration.md',
    'references/character/toolkit.md',
    'scripts/character/convert_tracks.py',
    'scripts/character/audit_tracks.py',
    'scripts/character/ue_import_tracks.py',
    'scripts/character/parse_source_chains.py',
    'scripts/character/map_source_chains.py',
    'scripts/character/ue_create_chain_data.py',
    'scripts/character/ue_validate_chains.py',
    'scripts/character/verify_chain_delivery.py',
    'scripts/character/reference/ArchiveProbe/Program.cs',
    'scripts/character/reference/build_mappings.py',
    'scripts/character/reference/write_usmap.py',
    'assets/character/native/DMC5ChainSimulation.cpp',
    'assets/character/native/DMC5LocomotionAnimInstance.cpp',
    'assets/character/native/DMC5AnimationValidationLibrary.cpp',
    'assets/character/config.sample.json',
)
for relative in required:
    if not (ROOT / relative).is_file():
        raise FileNotFoundError(relative)
forbidden = {'.exe', '.dll', '.pdb', '.obj', '.lib', '.pak', '.utoc', '.ucas',
             '.uasset', '.umap', '.fbx', '.mot', '.chain', '.tex', '.mp4', '.pyc'}
counts = {'python': 0, 'json': 0, 'markdown': 0}
for path in ROOT.rglob('*'):
    if not path.is_file() or '.git' in path.relative_to(ROOT).parts:
        continue
    if path.suffix.lower() in forbidden or path.stat().st_size > 2_000_000:
        raise ValueError('Forbidden payload: ' + str(path.relative_to(ROOT)))
    if path.suffix == '.py':
        ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
        counts['python'] += 1
    if path.suffix == '.json':
        json.loads(path.read_text(encoding='utf-8-sig'))
        counts['json'] += 1
    if path.suffix == '.md':
        counts['markdown'] += 1
        text = path.read_text(encoding='utf-8-sig')
        for target in re.findall(r'\[[^\]]+\]\(([^)]+)\)', text):
            if '://' in target or target.startswith('#') or '<' in target:
                continue
            target = target.split('#')[0]
            if not (path.parent / target).exists():
                raise FileNotFoundError(str(path.relative_to(ROOT)) + ': ' + target)
print('CHARACTER_TOOLKIT_VALID', json.dumps(counts))
