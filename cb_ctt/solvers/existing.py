from __future__ import annotations

import argparse
import time
from pathlib import Path

from ..evaluator import evaluate_ud2
from ..io_sol import write_sol
from ..models import CBCTTInstance, CBCTTSolution, SolveResult
from .base import load_processed_instance, write_meta


def solve_existing_as_is(
    instance: CBCTTInstance,
    time_limit: float = 60.0,
    seed: int = 0,
    max_passes: int = 10,
) -> tuple[CBCTTSolution | None, SolveResult]:
    """Faithful port of `timetable_ai/solver.py` (MRV + dynamic live_degree + FC + first-improvement LS) on UD2."""
    start = time.perf_counter()
    deadline = start + time_limit

    n_lec = instance.num_lectures
    n_periods = instance.total_periods
    n_rooms = instance.num_rooms
    unavail = set(instance.unavailable_pairs)
    conflict_sets = [set(adj) for adj in instance.course_conflicts]

    # Full (period, room) domain per lecture — mirroring timetable_ai/constraints.py:domain()
    domains: list[list[tuple[int, int]]] = []
    for lec in instance.lectures:
        c = lec.course_idx
        slots: list[tuple[int, int]] = []
        for p in range(n_periods):
            if (c, p) in unavail:
                continue
            for r in range(n_rooms):
                slots.append((p, r))
        domains.append(slots)

    # Neighbor graph mirroring timetable_ai/solver.py L86-L95:
    # conflict if same course, shared teacher/curriculum, OR shared possible room (which is all pairs in UD2).
    possible_rooms = [{r for _, r in domains[i]} for i in range(n_lec)]
    neighbors: list[set[int]] = []
    for a in range(n_lec):
        ca = instance.lectures[a].course_idx
        nbrs = set()
        for b in range(n_lec):
            if a == b:
                continue
            cb = instance.lectures[b].course_idx
            if ca == cb or cb in conflict_sets[ca] or bool(possible_rooms[a] & possible_rooms[b]):
                nbrs.add(b)
        neighbors.append(nbrs)

    def lec_conflict(a: int, av: tuple[int, int], b: int, bv: tuple[int, int]) -> bool:
        if av[0] != bv[0]:
            return False
        if av[1] == bv[1]:
            return True
        ca = instance.lectures[a].course_idx
        cb = instance.lectures[b].course_idx
        return ca == cb or cb in conflict_sets[ca]

    assignment: dict[int, tuple[int, int]] = {}
    metrics = {"nodes": 0, "backtracks": 0}

    class TimedOut(Exception):
        pass

    unassigned_set = set(range(n_lec))

    def search() -> bool:
        if time.perf_counter() >= deadline:
            raise TimedOut
        if not unassigned_set:
            return True
        sid = min(
            unassigned_set,
            key=lambda x: (len(domains[x]), -len(neighbors[x] & unassigned_set), x),
        )
        for slot in list(domains[sid]):
            if time.perf_counter() >= deadline:
                raise TimedOut
            metrics["nodes"] += 1
            if any(lec_conflict(sid, slot, other, other_slot) for other, other_slot in assignment.items()):
                continue
            assignment[sid] = slot
            unassigned_set.remove(sid)
            removed: dict[int, list[tuple[int, int]]] = {}
            viable = True
            for other in list(unassigned_set):
                if other not in neighbors[sid]:
                    continue
                old = domains[other]
                new = [cand for cand in old if not lec_conflict(sid, slot, other, cand)]
                if len(new) != len(old):
                    removed[other] = old
                    domains[other] = new
                if not new:
                    viable = False
                    break
            if viable and search():
                return True
            for other, old in removed.items():
                domains[other] = old
            unassigned_set.add(sid)
            del assignment[sid]
        metrics["backtracks"] += 1
        return False

    status = "TIMEOUT"
    try:
        found = search()
        status = "FEASIBLE" if found else "UNSAT"
    except TimedOut:
        status = "TIMEOUT"

    if status != "FEASIBLE":
        elapsed = time.perf_counter() - start
        return None, SolveResult(
            solver="existing_as_is",
            instance=instance.name,
            seed=seed,
            threads=1,
            status=status,
            feasible=False,
            hard_violations=instance.num_lectures,
            soft_cost=None,
            soft_breakdown=None,
            elapsed_seconds=elapsed,
            model_build_seconds=0.0,
            first_feasible_seconds=None,
            nodes_or_iters=metrics["nodes"],
            backtracks=metrics["backtracks"],
            restarts=0,
            history=[],
        )

    ttff = time.perf_counter() - start
    # Build solution & run Phase 2 local search (first-improvement 1-move + swap without delta eval)
    cur_p = [assignment[i][0] for i in range(n_lec)]
    cur_r = [assignment[i][1] for i in range(n_lec)]
    current_sol = CBCTTSolution(lecture_period=cur_p, lecture_room=cur_r)
    rep = evaluate_ud2(instance, current_sol)
    best_cost = rep.soft_cost
    history: list[list[float | int]] = [[round(ttff, 4), best_cost]]

    # Restore full unary domains for local search
    ls_domains: list[list[tuple[int, int]]] = []
    for lec in instance.lectures:
        c = lec.course_idx
        ls_domains.append([(p, r) for p in range(n_periods) if (c, p) not in unavail for r in range(n_rooms)])
    ls_domain_sets = [set(d) for d in ls_domains]

    current_slots = [assignment[i] for i in range(n_lec)]
    ls_moves = 0

    for _ in range(max_passes):
        if time.perf_counter() >= deadline:
            break
        changed = False
        # 1-move pass
        for sid in range(n_lec):
            if time.perf_counter() >= deadline:
                break
            cur_slot = current_slots[sid]
            for slot in ls_domains[sid]:
                if time.perf_counter() >= deadline:
                    break
                if slot == cur_slot:
                    continue
                if any(lec_conflict(sid, slot, other, current_slots[other]) for other in range(n_lec) if other != sid):
                    continue
                cand_p = [s[0] for s in current_slots]
                cand_r = [s[1] for s in current_slots]
                cand_p[sid], cand_r[sid] = slot
                cand_rep = evaluate_ud2(instance, CBCTTSolution(cand_p, cand_r))
                if cand_rep.soft_cost < best_cost:
                    current_slots[sid] = slot
                    best_cost = cand_rep.soft_cost
                    ls_moves += 1
                    changed = True
                    history.append([round(time.perf_counter() - start, 4), best_cost])
                    break
            if changed:
                break

        # Swap pass
        if not changed and time.perf_counter() < deadline:
            for a in range(n_lec):
                if time.perf_counter() >= deadline:
                    break
                for b in range(a + 1, n_lec):
                    if time.perf_counter() >= deadline:
                        break
                    first, second = current_slots[a], current_slots[b]
                    if second not in ls_domain_sets[a] or first not in ls_domain_sets[b]:
                        continue
                    if lec_conflict(a, second, b, first):
                        continue
                    if any(
                        lec_conflict(a, second, other, current_slots[other])
                        or lec_conflict(b, first, other, current_slots[other])
                        for other in range(n_lec)
                        if other not in (a, b)
                    ):
                        continue
                    cand_p = [s[0] for s in current_slots]
                    cand_r = [s[1] for s in current_slots]
                    cand_p[a], cand_r[a] = second
                    cand_p[b], cand_r[b] = first
                    cand_rep = evaluate_ud2(instance, CBCTTSolution(cand_p, cand_r))
                    if cand_rep.soft_cost < best_cost:
                        current_slots[a] = second
                        current_slots[b] = first
                        best_cost = cand_rep.soft_cost
                        ls_moves += 1
                        changed = True
                        history.append([round(time.perf_counter() - start, 4), best_cost])
                        break
                if changed:
                    break

        if not changed:
            break

    final_sol = CBCTTSolution(
        lecture_period=[s[0] for s in current_slots],
        lecture_room=[s[1] for s in current_slots],
    )
    final_rep = evaluate_ud2(instance, final_sol)
    elapsed = time.perf_counter() - start
    return final_sol, SolveResult(
        solver="existing_as_is",
        instance=instance.name,
        seed=seed,
        threads=1,
        status="FEASIBLE",
        feasible=final_rep.feasible,
        hard_violations=final_rep.hard_violations,
        soft_cost=final_rep.soft_cost,
        soft_breakdown=final_rep.soft_breakdown(),
        elapsed_seconds=elapsed,
        model_build_seconds=0.0,
        first_feasible_seconds=ttff,
        nodes_or_iters=metrics["nodes"] + ls_moves,
        backtracks=metrics["backtracks"],
        restarts=0,
        history=history,
        extra={"ls_moves": ls_moves},
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--time-limit", type=float, default=60.0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--out-sol", required=True)
    parser.add_argument("--out-meta", required=True)
    args = parser.parse_args()

    inst = load_processed_instance(args.input)
    sol, res = solve_existing_as_is(inst, time_limit=args.time_limit, seed=args.seed)
    if sol is not None:
        write_sol(args.out_sol, inst, sol)
    else:
        Path(args.out_sol).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_sol).write_text("", encoding="utf-8")
    write_meta(args.out_meta, res.to_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
