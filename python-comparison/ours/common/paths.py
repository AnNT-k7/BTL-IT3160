"""Import path for the group's code, vendored into python-comparison/ours.

``timetable_ai`` (the project core, copied unchanged from du_an_xep_thoi_khoa_bieu) and the
comparison packages ``common``, ``algorithms``, ``adapters`` (copied from algorithm-comparison)
all live in this folder.
"""
from __future__ import annotations

import sys
from pathlib import Path

COMPARISON_ROOT = Path(__file__).resolve().parents[1]
CORE_PROJECT = COMPARISON_ROOT


def ensure_core_importable() -> None:
    if str(COMPARISON_ROOT) not in sys.path:
        sys.path.insert(0, str(COMPARISON_ROOT))


ensure_core_importable()
