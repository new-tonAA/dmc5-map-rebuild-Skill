import json
import os
from pathlib import Path


def settings():
    filename = os.environ.get('DMC5_CHARACTER_CONFIG')
    if not filename:
        raise RuntimeError('Set DMC5_CHARACTER_CONFIG to a local configuration JSON; see toolkit.md')
    return json.loads(Path(filename).read_text(encoding='utf-8-sig'))


def work_root(key):
    config = settings()
    root = Path(config[key]).resolve()
    allowed = Path(config['output_root']).resolve()
    skill = Path(__file__).resolve().parents[2]
    if not root.is_relative_to(allowed) or root.is_relative_to(skill):
        raise ValueError('Work directory must be inside output_root and outside the skill')
    for source_key in ('game_root', 'extract_root', 'reference_archive_root'):
        if config.get(source_key) and root.is_relative_to(Path(config[source_key]).resolve()):
            raise ValueError('Cannot write outputs inside original source directories')
    root.mkdir(parents=True, exist_ok=True)
    return root


def ue_context(key, writes=False, validation=False):
    import unreal

    config = settings()
    actual = Path(unreal.Paths.get_project_file_path()).resolve()
    expected = Path(config['project']).resolve()
    if actual != expected:
        raise RuntimeError('Configured project does not match the running UE project')
    if writes and config.get('allow_asset_writes') is not True:
        raise RuntimeError('Asset-writing tools require allow_asset_writes=true and a prior backup')
    if validation and config.get('allow_automated_pie') is not True:
        raise RuntimeError('Automated PIE requires allow_automated_pie=true in a separate test editor')
    return work_root(key)
