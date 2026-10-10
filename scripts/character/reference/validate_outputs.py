import json
from pathlib import Path

from reference_config import reference_work

ROOT = reference_work()


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


json_root = ROOT / 'json_verified'
usmap_root = ROOT / 'json_usmap_verified'
files = sorted(path.name for path in json_root.glob('*.json')
               if path.name not in ('results.json', 'boundaries.json'))
differences = [name for name in files if load(json_root / name) != load(usmap_root / name)]
results = load(json_root / 'results.json')
summary = load(ROOT / 'reference_summary.json')
usmap_boundaries = load(usmap_root / 'boundaries.json')
heavytest_results = load(ROOT / 'json_heavytest' / 'results.json')
failures = [item for item in results + heavytest_results if not item['Success']]
boundary_errors = [item for item in usmap_boundaries if item['Remaining'] != 0]
assert len(results) == 26, f'Expected 26 reference packages, got {len(results)}'
assert len(usmap_boundaries) == 197, f'Expected 197 export boundaries, got {len(usmap_boundaries)}'
assert len(heavytest_results) == 4, f'Expected four HeavyTest packages, got {len(heavytest_results)}'
assert summary['actionTreeCount'] == 8
assert summary['actionNodeCount'] == 290
assert not failures, failures
assert not differences, differences
assert not boundary_errors, boundary_errors
assert not summary['treeValidationErrors'], summary['treeValidationErrors']
validation = {
    'referencePackages': len(results),
    'heavytestReadOnlyPackages': len(heavytest_results),
    'exportBoundaries': len(usmap_boundaries),
    'boundaryMismatches': len(boundary_errors),
    'jsonAndUsmapComparedFiles': len(files),
    'jsonAndUsmapDifferences': differences,
    'actionTrees': summary['actionTreeCount'],
    'actionNodes': summary['actionNodeCount'],
    'missingReferencesOrCycles': summary['treeValidationErrors'],
    'scope': 'Serialization and graph integrity; not in-game animation or renderer validation',
}
(ROOT / 'validation.json').write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(validation, ensure_ascii=False, indent=2))
