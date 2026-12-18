from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from .models import CBCTTInstance
from .parser import parse_ectt


def instance_to_json_dict(inst: CBCTTInstance) -> dict:
    """Serialize a `CBCTTInstance` to a JSON-friendly dictionary."""
    return {
        "name": inst.name,
        "days": inst.days,
        "periods_per_day": inst.periods_per_day,
        "total_periods": inst.total_periods,
        "courses": [asdict(c) for c in inst.courses],
        "rooms": [asdict(r) for r in inst.rooms],
        "curricula": [asdict(q) for q in inst.curricula],
        "lectures": [asdict(lec) for lec in inst.lectures],
        "unavailable_pairs": [list(pair) for pair in inst.unavailable_pairs],
        "course_conflicts": inst.course_conflicts,
        "course_curricula": inst.course_curricula,
        "room_constraints_count": inst.room_constraints_count,
        "min_daily_lectures": inst.min_daily_lectures,
        "max_daily_lectures": inst.max_daily_lectures,
    }


def write_canonical_in(inst: CBCTTInstance, path: str | Path) -> None:
    """Write flat integer-indexed `.in` file for zero-dependency C++ loaders."""
    lines: list[str] = [
        inst.name,
        f"{inst.num_courses} {inst.num_rooms} {inst.days} {inst.periods_per_day} {inst.num_curricula} {len(inst.unavailable_pairs)}",
    ]
    for c in inst.courses:
        lines.append(f"{c.course_id} {c.teacher_idx} {c.num_lectures} {c.min_working_days} {c.num_students}")
    for r in inst.rooms:
        lines.append(f"{r.room_id} {r.capacity}")
    for q in inst.curricula:
        members = " ".join(str(idx) for idx in q.course_indices)
        lines.append(f"{len(q.course_indices)} {members}".strip())
    for c_idx, p_idx in inst.unavailable_pairs:
        lines.append(f"{c_idx} {p_idx}")
    for c_idx in range(inst.num_courses):
        nbrs = inst.course_conflicts[c_idx]
        nbr_str = " ".join(str(u) for u in nbrs)
        lines.append(f"{len(nbrs)} {nbr_str}".strip())

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def compute_summary_row(inst: CBCTTInstance) -> dict:
    """Compute true instance statistics directly from parsed structure."""
    c_cnt = inst.num_courses
    max_pairs = c_cnt * (c_cnt - 1) // 2
    num_edges = sum(len(adj) for adj in inst.course_conflicts) // 2
    conflict_density = (num_edges / max_pairs) if max_pairs > 0 else 0.0
    capacity_slots = inst.total_periods * inst.num_rooms
    utilization = (inst.num_lectures / capacity_slots) if capacity_slots > 0 else 0.0

    if inst.name.startswith("toy") or inst.num_lectures <= 170:
        size_tier = "S"
    elif inst.num_lectures <= 290 and inst.num_courses <= 90:
        size_tier = "M"
    else:
        size_tier = "L"

    return {
        "name": inst.name,
        "courses": inst.num_courses,
        "lectures": inst.num_lectures,
        "rooms": inst.num_rooms,
        "days": inst.days,
        "periods_per_day": inst.periods_per_day,
        "total_periods": inst.total_periods,
        "curricula": inst.num_curricula,
        "unavail": len(inst.unavailable_pairs),
        "conflict_edges": num_edges,
        "conflict_density": round(conflict_density, 4),
        "utilization": round(utilization, 4),
        "room_constraints": inst.room_constraints_count,
        "size_tier": size_tier,
    }


def preprocess_directory(
    raw_dir: str | Path = "data/cb_ctt/raw",
    out_dir: str | Path = "data/cb_ctt/processed",
    summary_csv: str | Path = "data/cb_ctt/instances_summary.csv",
) -> list[dict]:
    """Parse all `.ectt`/`.ctt` files in `raw_dir`, emit `.json`/`.in`, and write `instances_summary.csv`."""
    raw_path = Path(raw_dir)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    files = sorted(
        [*raw_path.glob("*.ectt"), *raw_path.glob("*.ctt")],
        key=lambda p: (0 if p.stem == "toy" else 1, p.stem),
    )
    if not files:
        raise FileNotFoundError(f"No .ectt/.ctt files found in {raw_path}")

    rows: list[dict] = []
    for f in files:
        inst = parse_ectt(f)
        json_path = out_path / f"{inst.name}.json"
        in_path = out_path / f"{inst.name}.in"
        json_path.write_text(json.dumps(instance_to_json_dict(inst), indent=2), encoding="utf-8")
        write_canonical_in(inst, in_path)
        rows.append(compute_summary_row(inst))

    summary_path = Path(summary_csv)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with summary_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    summary = preprocess_directory()
    print(f"Preprocessed {len(summary)} instances -> data/cb_ctt/processed/ and instances_summary.csv")
