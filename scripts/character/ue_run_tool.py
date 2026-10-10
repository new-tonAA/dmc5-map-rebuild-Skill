import os
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOOLS = {
    'ue_import_tracks', 'ue_build_locomotion_data', 'ue_create_chain_data',
    'ue_repair_vergil_materials', 'ue_audit_clothing_binding',
    'ue_validate_locomotion_final', 'ue_validate_chains',
}
tool = os.environ.get('DMC5_CHARACTER_TOOL')
if tool not in TOOLS:
    raise ValueError('Set DMC5_CHARACTER_TOOL to a bundled UE tool name')
sys.path.insert(0, str(ROOT))
if tool == 'ue_import_tracks':
    from workflow_config import ue_context
    ue_context('author_work', writes=True)
runpy.run_path(str(ROOT / (tool + '.py')), run_name='__main__')
