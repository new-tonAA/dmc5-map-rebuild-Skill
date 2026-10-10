import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workflow_config import settings, work_root


def reference_work():
    return work_root('author_work')
