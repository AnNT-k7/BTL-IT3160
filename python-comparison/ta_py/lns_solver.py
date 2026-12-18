"""Plain Large Neighbourhood Search (LNS, Shaw 1998) for CB-CTT / UD2.

Unlike alns_solver.py (Adaptive LNS), this is the classic scheme from Pisinger & Ropke,
"Large Neighborhood Search", Handbook of Metaheuristics (2010), Algorithm 1:

    x   <- initial feasible solution;  x_b <- x
    repeat until time limit:
        x_t <- repair(destroy(x))
        if accept(x_t, x):      x   <- x_t
        if c(x_t) < c(x_b):     x_b <- x_t
    return x_b

Choices, all fixed (no adaptive operator weights, no simulated annealing):
- destroy: remove a fixed fraction DESTROY_FRACTION of the lectures, chosen uniformly at random;
- repair:  greedy, hardest lecture first (most conflicting courses), each lecture placed at the
           feasible (period, room) with the smallest increase of the UD2 soft cost; afterwards rooms
           of every touched period are re-optimised (Hungarian), as in alns_solver.py;
- accept:  only if the repaired solution is not worse than the current one (c(x_t) <= c(x)).
           Equal-cost moves are accepted so the search can cross plateaus.
If repair cannot place a lecture without breaking a hard constraint, the iteration is discarded.

Same CLI, initial construction and output format as the other ta_py solvers.
"""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ud2_core import (Instance, SoftBreakdown, UD2DeltaState, assign_all_rooms_hungarian,  # noqa: E402
                      construct_initial_periods, parse_cli, write_meta_json, write_sol_file)

INF = 1 << 60
DESTROY_FRACTION = 0.15  # degree of destruction: share of lectures removed per iteration
MIN_REMOVE = 3


def main(argv=None) -> int:
    args = parse_cli(argv)
    inst = Instance.load(args.input)
    t0 = time.perf_counter()
    elapsed = lambda: time.perf_counter() - t0  # noqa: E731
    rng = random.Random((args.seed + 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF)

    # Initial feasible solution: the same MRV + forward-checking construction as the other ta_py solvers.
    init_p = construct_initial_periods(inst, rng, min(5.0, args.time_limit * 0.25))
    if init_p is None:
        write_meta_json(args.out_meta, "lns", inst.name, args.seed, 1, "TIMEOUT", False, inst.L, 0, False,
                        SoftBreakdown(), elapsed(), 0.0, 0.0, False, 0, 0, 0, [])
        return 0
    ttff = elapsed()
    st = UD2DeltaState(inst)
    st.reset_from(init_p, assign_all_rooms_hungarian(inst, init_p))
    best_cost = st.total_soft_cost
    best_p, best_r = list(st.lec_p), list(st.lec_r)
    history = [(ttff, best_cost)]

    L, P, R = inst.L, inst.P, inst.R
    k_remove = min(L, max(MIN_REMOVE, round(DESTROY_FRACTION * L)))
    # Repair order key: lectures of courses with more conflicts are inserted first.
    hardness = [len(inst.course_conflicts[inst.lec_course[l]]) for l in range(L)]

    def best_placement(l):
        """Feasible (period, room) with the smallest soft-cost increase for unassigned lecture l."""
        best_d, best_pr = INF, (-1, -1)
        c = inst.lec_course[l]
        students = inst.students[c]
        has_room = st.course_distinct_rooms[c] > 0
        for p in range(P):
            if not st.can_place_period(l, p):
                continue
            # Cheapest free room in this period (capacity excess + room-stability penalty).
            loc_r, loc_score = -1, INF
            for r in range(R):
                if st.room_p_lec[p * R + r] != -1:
                    continue
                sc = max(0, students - inst.capacity[r]) + (1 if has_room and st.course_room_cnt[c * R + r] == 0 else 0)
                if sc < loc_score:
                    loc_score, loc_r = sc, r
            if loc_r < 0:
                continue
            d = st.delta_assign(l, p, loc_r)
            if d < best_d:
                best_d, best_pr = d, (p, loc_r)
        return best_pr

    it = 0
    accepted = 0
    while elapsed() < args.time_limit:
        it += 1
        saved_p, saved_r = list(st.lec_p), list(st.lec_r)
        cur_cost = st.total_soft_cost

        # destroy: random removal
        removed = rng.sample(range(L), k_remove)
        touched = [False] * P
        for l in removed:
            touched[st.lec_p[l]] = True
            st.unassign(l)

        # repair: greedy minimum-delta insertion, hardest lecture first (random tie-break)
        removed.sort(key=lambda l: (-hardness[l], rng.random()))
        repair_ok = True
        for l in removed:
            p, r = best_placement(l)
            if p < 0:
                repair_ok = False
                break
            st.assign(l, p, r)
            touched[p] = True
        if not repair_ok:
            st.reset_from(saved_p, saved_r)
            continue
        for p in range(P):
            if touched[p]:
                st.optimize_rooms_for_period(p)

        # accept: non-worsening only
        new_cost = st.total_soft_cost
        if new_cost <= cur_cost:
            accepted += 1
            if new_cost < best_cost:
                best_cost = new_cost
                best_p, best_r = list(st.lec_p), list(st.lec_r)
                history.append((elapsed(), best_cost))
        else:
            st.reset_from(saved_p, saved_r)

    total_elapsed = elapsed()
    write_sol_file(args.out_sol, inst, best_p, best_r)
    ver = UD2DeltaState(inst)
    ver.reset_from(best_p, best_r)
    hv = ver.count_hard_violations()
    bd = ver.full_recompute_cost()
    write_meta_json(args.out_meta, "lns", inst.name, args.seed, 1, "FEASIBLE" if hv == 0 else "ERROR", hv == 0,
                    hv, bd.total(), True, bd, total_elapsed, 0.0, ttff, True, it, 0, 0, history)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
