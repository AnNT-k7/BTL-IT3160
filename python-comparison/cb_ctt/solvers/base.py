from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..models import CBCTTInstance, Course, Curriculum, Lecture, Room


def load_processed_instance(json_path: str | Path) -> CBCTTInstance:
    """Load a canonical preprocessed `.json` file into a `CBCTTInstance`."""
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    return CBCTTInstance(
        name=data["name"],
        days=data["days"],
        periods_per_day=data["periods_per_day"],
        courses=[Course(**c) for c in data["courses"]],
        rooms=[Room(**r) for r in data["rooms"]],
        curricula=[Curriculum(idx=q["idx"], curriculum_id=q["curriculum_id"], course_indices=tuple(q["course_indices"])) for q in data["curricula"]],
        lectures=[Lecture(**lec) for lec in data["lectures"]],
        unavailable_pairs=[(int(a), int(b)) for a, b in data["unavailable_pairs"]],
        course_conflicts=data["course_conflicts"],
        course_curricula=data["course_curricula"],
        room_constraints_count=data.get("room_constraints_count", 0),
        min_daily_lectures=data.get("min_daily_lectures"),
        max_daily_lectures=data.get("max_daily_lectures"),
    )


def write_meta(path: str | Path, payload: dict[str, Any]) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
