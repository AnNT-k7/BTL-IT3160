"""Python port of Trung Anh's cpp/src/tabu_solver.cpp (Tabu search over move / room-move / swap / Kempe chain)."""
from __future__ import annotations

import random
import sys
import time
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ud2_core import (Instance, SoftBreakdown, UD2DeltaState, assign_all_rooms_hungarian,  # noqa: E402
                      construct_initial_periods, hungarian_min_cost, parse_cli, write_meta_json,
                      write_sol_file)


def kempe(st: UD2DeltaState, inst: Instance, l: int, p2: int, apply: bool):
    """Kempe-chain move of lecture l from its period to p2. Returns the cost delta, or None if invalid."""
    p1 = st.lec_p[l]
    if p1 == p2:
        return None
    R = inst.R
    p1_lecs = [u for u in st.room_p_lec[p1 * R:(p1 + 1) * R] if u >= 0]
    p2_lecs = [u for u in st.room_p_lec[p2 * R:(p2 + 1) * R] if u >= 0]
    in1, in2 = {l}, set()
    q = deque([(l, 1)])
    while q:
        u, s = q.popleft()
        cu = inst.lec_course[u]
        conf = inst.conflict[cu]
        if s == 1:
            if p2 in inst.unavail[cu]:
                return None
            for v in p2_lecs:
                if v not in in2 and inst.lec_course[v] in conf:
                    in2.add(v)
                    q.append((v, 2))
        else:
            if p1 in inst.unavail[cu]:
                return None
            for v in p1_lecs:
                if v not in in1 and inst.lec_course[v] in conf:
                    in1.add(v)
                    q.append((v, 1))
    if len(p1_lecs) - len(in1) + len(in2) > R or len(p2_lecs) - len(in2) + len(in1) > R:
        return None
    before = st.total_soft_cost
    saved1 = [(u, st.lec_r[u]) for u in p1_lecs]
    saved2 = [(v, st.lec_r[v]) for v in p2_lecs]
    for u in p1_lecs:
        st.unassign(u)
    for v in p2_lecs:
        st.unassign(v)
    np1 = [u for u in p1_lecs if u not in in1] + [v for v in p2_lecs if v in in2]
    np2 = [u for u in p1_lecs if u in in1] + [v for v in p2_lecs if v not in in2]
    for p, lecs in ((p1, np1), (p2, np2)):
        if lecs:
            chosen = hungarian_min_cost(len(lecs), R, st.room_cost_matrix(lecs))
            for x, r in zip(lecs, chosen):
                st.assign(x, p, r)
    delta = st.total_soft_cost - before
    if not apply:
        for u in np1:
            st.unassign(u)
        for v in np2:
            st.unassign(v)
        for u, r in saved1:
            st.assign(u, p1, r)
        for v, r in saved2:
            st.assign(v, p2, r)
    return delta


def main(argv=None) -> int:
    args = parse_cli(argv)
    inst = Instance.load(args.input)
    t0 = time.perf_counter()
    elapsed = lambda: time.perf_counter() - t0  # noqa: E731
    rng = random.Random((args.seed + 0x517CC1B727220A95) & 0xFFFFFFFFFFFFFFFF)
    init_p = construct_initial_periods(inst, rng, min(5.0, args.time_limit * 0.25))
    if init_p is None:
        write_meta_json(args.out_meta, "tabu", inst.name, args.seed, 1, "TIMEOUT", False, inst.L, 0, False,
                        SoftBreakdown(), elapsed(), 0.0, 0.0, False, 0, 0, 0, [])
        return 0
    ttff = elapsed()
    st = UD2DeltaState(inst)
    st.reset_from(init_p, assign_all_rooms_hungarian(inst, init_p))
    best_cost = st.total_soft_cost
    best_p, best_r = list(st.lec_p), list(st.lec_r)
    history = [(ttff, best_cost)]

    L, P, R = inst.L, inst.P, inst.R
    tabu_until = [-1] * (inst.C * P)
    base_tenure = max(5, min(25, L // 10))
    tenure_span = 10
    it = 0
    last_improve = 0
    stagnation_limit = max(1500, L * 15)
    sample_candidates = min(96, max(32, L // 2))
    swap_samples = max(24, sample_candidates // 2)
    INF = 1 << 60

    while elapsed() < args.time_limit:
        it += 1
        best_type, best_l1, best_l2, best_np, best_nr, best_delta = 0, -1, -1, -1, -1, INF
        # 1. LectureMove + RoomMove candidates
        for k in range(sample_candidates):
            l = rng.randrange(L)
            c = inst.lec_course[l]
            old_p, old_r = st.lec_p[l], st.lec_r[l]
            if (k & 3) == 0:
                for r in range(R):
                    if r == old_r or st.room_p_lec[old_p * R + r] != -1:
                        continue
                    d = st.delta_move(l, old_p, r)
                    if d < best_delta:
                        best_type, best_delta, best_l1, best_np, best_nr = 0, d, l, old_p, r
            else:
                np_ = rng.randrange(P)
                if np_ == old_p or not st.can_place_period(l, np_):
                    continue
                is_tabu = tabu_until[c * P + np_] > it
                loc_r, loc_score = -1, INF
                students, has = inst.students[c], st.course_distinct_rooms[c] > 0
                for r in range(R):
                    if st.room_p_lec[np_ * R + r] != -1:
                        continue
                    sc = max(0, students - inst.capacity[r]) + (1 if has and st.course_room_cnt[c * R + r] == 0 else 0)
                    if sc < loc_score:
                        loc_score, loc_r = sc, r
                if loc_r < 0:
                    continue
                d = st.delta_move(l, np_, loc_r)
                if is_tabu and st.total_soft_cost + d >= best_cost:
                    continue
                if d < best_delta:
                    best_type, best_delta, best_l1, best_np, best_nr = 0, d, l, np_, loc_r
        # 2. LectureSwap candidates
        for _ in range(swap_samples):
            l1, l2 = rng.randrange(L), rng.randrange(L)
            if l1 == l2 or st.lec_p[l1] == st.lec_p[l2]:
                continue
            c1, c2 = inst.lec_course[l1], inst.lec_course[l2]
            if c1 == c2:
                continue
            p1, r1, p2, r2 = st.lec_p[l1], st.lec_r[l1], st.lec_p[l2], st.lec_r[l2]
            if p2 in inst.unavail[c1] or p1 in inst.unavail[c2]:
                continue
            st.unassign(l1)
            st.unassign(l2)
            ok = st.can_place(l1, p2, r2) and st.can_place(l2, p1, r1)
            st.assign(l1, p1, r1)
            st.assign(l2, p2, r2)
            if not ok:
                continue
            d = st.delta_swap(l1, l2)
            is_tabu = tabu_until[c1 * P + p2] > it and tabu_until[c2 * P + p1] > it
            if is_tabu and st.total_soft_cost + d >= best_cost:
                continue
            if d < best_delta:
                best_type, best_delta, best_l1, best_l2 = 1, d, l1, l2
        # 3. KempeChain candidates
        for _ in range(6):
            l, np_ = rng.randrange(L), rng.randrange(P)
            c = inst.lec_course[l]
            if np_ == st.lec_p[l]:
                continue
            is_tabu = tabu_until[c * P + np_] > it
            kd = kempe(st, inst, l, np_, False)
            if kd is not None:
                if is_tabu and st.total_soft_cost + kd >= best_cost:
                    continue
                if kd < best_delta:
                    best_type, best_delta, best_l1, best_np = 2, kd, l, np_
        # Apply best move
        if best_l1 >= 0:
            tenure = base_tenure + rng.randint(0, tenure_span)
            if best_type == 0:
                tabu_until[inst.lec_course[best_l1] * P + st.lec_p[best_l1]] = it + tenure
                st.apply_move(best_l1, best_np, best_nr)
            elif best_type == 1:
                tabu_until[inst.lec_course[best_l1] * P + st.lec_p[best_l1]] = it + tenure
                tabu_until[inst.lec_course[best_l2] * P + st.lec_p[best_l2]] = it + tenure
                st.apply_swap(best_l1, best_l2)
            else:
                tabu_until[inst.lec_course[best_l1] * P + st.lec_p[best_l1]] = it + tenure
                kempe(st, inst, best_l1, best_np, True)
            if st.total_soft_cost < best_cost:
                best_cost = st.total_soft_cost
                best_p, best_r = list(st.lec_p), list(st.lec_r)
                last_improve = it
                history.append((elapsed(), best_cost))
        # Diversification kick
        if it - last_improve > stagnation_limit:
            for _ in range(4):
                kempe(st, inst, rng.randrange(L), rng.randrange(P), True)
            last_improve = it
            if st.total_soft_cost < best_cost:
                best_cost = st.total_soft_cost
                best_p, best_r = list(st.lec_p), list(st.lec_r)
                history.append((elapsed(), best_cost))

    total_elapsed = elapsed()
    write_sol_file(args.out_sol, inst, best_p, best_r)
    ver = UD2DeltaState(inst)
    ver.reset_from(best_p, best_r)
    hv = ver.count_hard_violations()
    bd = ver.full_recompute_cost()
    write_meta_json(args.out_meta, "tabu", inst.name, args.seed, 1, "FEASIBLE" if hv == 0 else "ERROR", hv == 0,
                    hv, bd.total(), True, bd, total_elapsed, 0.0, ttff, True, it, 0, 0, history)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
