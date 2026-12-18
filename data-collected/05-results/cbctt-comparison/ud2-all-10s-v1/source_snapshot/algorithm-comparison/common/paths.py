"""Filesystem anchors and import path for the existing project core.

The comparison package never copies the data model: it imports
``timetable_ai.core`` / ``timetable_ai.repair`` from ``du_an_xep_thoi_khoa_bieu``.
"""
from __future__ import annotations

import sys
from pathlib import Path

COMPARISON_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = COMPARISON_ROOT.parent
CORE_PROJECT = REPO_ROOT / 'du_an_xep_thoi_khoa_bieu'
WORKSPACE_ROOT = REPO_ROOT.parent


def ensure_core_importable() -> None:
    for path in (str(CORE_PROJECT), str(COMPARISON_ROOT)):
        if path not in sys.path:
            sys.path.insert(0, path)


ensure_core_importable()
