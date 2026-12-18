from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cb_ctt.models import CBCTTInstance
from cb_ctt.parser import parse_ectt
from cb_ctt.preprocess import compute_summary_row, instance_to_json_dict, write_canonical_in
from cb_ctt.solvers.cpsat_solver import solve_cpsat

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "cb_ctt" / "raw"
TIGHT_DIR = ROOT / "data" / "cb_ctt" / "tight"

SOURCE_INSTANCES = ("comp05", "comp07", "comp10", "comp11", "comp12", "comp18")


def build_tight_instances(verify_seconds: float = 30.0) -> list[dict]:
    """Create high-utilization (0.75 <= util <= 1.0) tight CSP variants verified FEASIBLE/UNSAT by CP-SAT."""
    TIGHT_DIR.mkdir(parents=True, exist_ok=True)
    for old in TIGHT_DIR.glob("*"):
        old.unlink()
    manifest: list[dict] = []

    for base_name in SOURCE_INSTANCES:
        base_inst = parse_ectt(RAW_DIR / f"{base_name}.ectt")
        best_feasible_inst: CBCTTInstance | None = None
        first_unsat_inst: CBCTTInstance | None = None

        cur_rooms = list(base_inst.rooms)
        cur_rooms_sorted = sorted(cur_rooms, key=lambda r: -r.capacity)
        for drop_r in range(1, len(cur_rooms_sorted)):
            kept_rooms = cur_rooms_sorted[: len(cur_rooms_sorted) - drop_r]
            from cb_ctt.models import Room

            reindexed = [Room(idx=i, room_id=r.room_id, capacity=r.capacity, building=r.building) for i, r in enumerate(kept_rooms)]
            cap_slots = base_inst.total_periods * len(reindexed)
            util = base_inst.num_lectures / cap_slots
            if util < 0.75:
                continue
            if util > 1.0:
                break

            cand = CBCTTInstance(
                name=f"{base_name}_tight_r{len(reindexed)}",
                days=base_inst.days,
                periods_per_day=base_inst.periods_per_day,
                courses=base_inst.courses,
                rooms=reindexed,
                curricula=base_inst.curricula,
                lectures=base_inst.lectures,
                unavailable_pairs=base_inst.unavailable_pairs,
                course_conflicts=base_inst.course_conflicts,
                course_curricula=base_inst.course_curricula,
                room_constraints_count=0,
            )
            _, res = solve_cpsat(cand, time_limit=verify_seconds, seed=0, threads=8, feasibility_only=True)
            if res.status in ("OPTIMAL", "FEASIBLE") and res.feasible:
                best_feasible_inst = cand
            elif res.status == "UNSAT":
                first_unsat_inst = cand
                break
            if util >= 1.0:
                break

        # Also try a period-trimmed tight variant if room-dropping didn't yield an UNSAT boundary
        if first_unsat_inst is None and base_inst.periods_per_day > 3:
            new_ppd = base_inst.periods_per_day - 1
            new_total = base_inst.days * new_ppd
            if base_inst.num_lectures <= new_total * base_inst.num_rooms:
                new_unavail = [
                    (c_idx, (p // base_inst.periods_per_day) * new_ppd + (p % base_inst.periods_per_day))
                    for c_idx, p in base_inst.unavailable_pairs
                    if (p % base_inst.periods_per_day) < new_ppd
                ]
                cand_p = CBCTTInstance(
                    name=f"{base_name}_tight_p{new_ppd}",
                    days=base_inst.days,
                    periods_per_day=new_ppd,
                    courses=base_inst.courses,
                    rooms=base_inst.rooms,
                    curricula=base_inst.curricula,
                    lectures=base_inst.lectures,
                    unavailable_pairs=sorted(set(new_unavail)),
                    course_conflicts=base_inst.course_conflicts,
                    course_curricula=base_inst.course_curricula,
                    room_constraints_count=0,
                )
                _, res_p = solve_cpsat(cand_p, time_limit=verify_seconds, seed=0, threads=8, feasibility_only=True)
                if res_p.status in ("OPTIMAL", "FEASIBLE") and res_p.feasible and best_feasible_inst is None:
                    best_feasible_inst = cand_p
                elif res_p.status == "UNSAT":
                    first_unsat_inst = cand_p

        chosen = best_feasible_inst if best_feasible_inst is not None else first_unsat_inst
        if chosen is None:
            continue
        label = "FEASIBLE" if chosen is best_feasible_inst else "UNSAT"
        (TIGHT_DIR / f"{chosen.name}.json").write_text(
            json.dumps(instance_to_json_dict(chosen), indent=2), encoding="utf-8"
        )
        write_canonical_in(chosen, TIGHT_DIR / f"{chosen.name}.in")
        row = compute_summary_row(chosen)
        row["verified_status"] = label
        manifest.append(row)
        print(f"Tight variant {chosen.name}: util={row['utilization']} status={label}")

        # Keep one genuine non-trivial UNSAT boundary too (util <= 1.0)
        if first_unsat_inst is not None and chosen is not first_unsat_inst:
            (TIGHT_DIR / f"{first_unsat_inst.name}.json").write_text(
                json.dumps(instance_to_json_dict(first_unsat_inst), indent=2), encoding="utf-8"
            )
            write_canonical_in(first_unsat_inst, TIGHT_DIR / f"{first_unsat_inst.name}.in")
            row_u = compute_summary_row(first_unsat_inst)
            row_u["verified_status"] = "UNSAT"
            manifest.append(row_u)
            print(f"Tight variant {first_unsat_inst.name}: util={row_u['utilization']} status=UNSAT")

    (TIGHT_DIR / "tight_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    build_tight_instances()
