"""Python port of Trung Anh's cpp/src/lns_solver.cpp. Despite the C++ file name, this is ALNS (Adaptive LNS):
4 destroy x 3 repair operators chosen by adaptive roulette weights, simulated-annealing acceptance.
Registered as configuration `alns`. Plain LNS is in lns_solver.py."""
from __future__ import annotations

import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ud2_core import (Instance, SoftBreakdown, UD2DeltaState, assign_all_rooms_hungarian,  # noqa: E402
                      construct_initial_periods, parse_cli, write_meta_json, write_sol_file)

INF = 1 << 60


def main(argv=None) -> int:
    args = parse_cli(argv)
    inst = Instance.load(args.input)
    t0 = time.perf_counter()
    elapsed = lambda: time.perf_counter() - t0  # noqa: E731
    rng = random.Random((args.seed + 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF)
    init_p = construct_initial_periods(inst, rng, min(5.0, args.time_limit * 0.25))
    if init_p is None:
        write_meta_json(args.out_meta, "alns", inst.name, args.seed, 1, "TIMEOUT", False, inst.L, 0, False,
                        SoftBreakdown(), elapsed(), 0.0, 0.0, False, 0, 0, 0, [])
        return 0
    ttff = elapsed()
    st = UD2DeltaState(inst)
    st.reset_from(init_p, assign_all_rooms_hungarian(inst, init_p))
    best_cost = st.total_soft_cost
    best_p, best_r = list(st.lec_p), list(st.lec_r)
    history = [(ttff, best_cost)]

    L, P, R, D, ppd = inst.L, inst.P, inst.R, inst.D, inst.ppd
    N_DESTROY, N_REPAIR = 4, 3  # destroy: worst_penalty, curriculum_block, day_block, random
    d_weight, d_score, d_used = [1.0] * N_DESTROY, [0.0] * N_DESTROY, [0] * N_DESTROY
    r_weight, r_score, r_used = [1.0] * N_REPAIR, [0.0] * N_REPAIR, [0] * N_REPAIR  # greedy, regret_2, kempe

    def pick_weighted(w):
        x = rng.uniform(0.0, sum(w))
        acc = 0.0
        for i, wi in enumerate(w):
            acc += wi
            if x <= acc:
                return i
        return len(w) - 1

    def best_two_placements(l):
        """(p1, r1, d1, d2): best placement of unassigned lecture l and the second-best delta."""
        d1 = d2 = INF
        p1 = r1 = -1
        c = inst.lec_course[l]
        students = inst.students[c]
        for p in range(P):
            if not st.can_place_period(l, p):
                continue
            has = st.course_distinct_rooms[c] > 0
            loc_r, loc_score = -1, INF
            for r in range(R):
                if st.room_p_lec[p * R + r] != -1:
                    continue
                sc = max(0, students - inst.capacity[r]) + (1 if has and st.course_room_cnt[c * R + r] == 0 else 0)
                if sc < loc_score:
                    loc_score, loc_r = sc, r
            if loc_r < 0:
                continue
            dl = st.delta_assign(l, p, loc_r)
            if dl < d1:
                d2, d1, p1, r1 = d1, dl, p, loc_r
            elif dl < d2:
                d2 = dl
        return p1, r1, d1, d2

    def kempe_insert(l):
        c = inst.lec_course[l]
        p_order = list(range(P))
        rng.shuffle(p_order)
        conf = inst.conflict[c]
        for p in p_order:
            if p in inst.unavail[c]:
                continue
            blockers, free_r = [], -1
            for r in range(R):
                u = st.room_p_lec[p * R + r]
                if u < 0:
                    if free_r < 0:
                        free_r = r
                elif inst.lec_course[u] in conf:
                    blockers.append(u)
            if not blockers and free_r >= 0:
                st.assign(l, p, free_r)
                return True
            if len(blockers) == 1:
                b = blockers[0]
                br = st.lec_r[b]
                for p2 in p_order:
                    if p2 == p or not st.can_place_period(b, p2):
                        continue
                    for r2 in range(R):
                        if st.room_p_lec[p2 * R + r2] == -1:
                            st.apply_move(b, p2, r2)
                            st.assign(l, p, br)
                            return True
        return False

    it = 0
    start_temp = max(5.0, best_cost * 0.15)
    end_temp = 0.25
    while elapsed() < args.time_limit:
        it += 1
        progress = min(1.0, elapsed() / max(0.01, args.time_limit))
        temp = start_temp * (end_temp / start_temp) ** progress
        saved_p, saved_r = list(st.lec_p), list(st.lec_r)
        cur_cost = st.total_soft_cost
        d_op, r_op = pick_weighted(d_weight), pick_weighted(r_weight)
        d_used[d_op] += 1
        r_used[r_op] += 1
        k_remove = min(max(3, round(rng.uniform(0.10, 0.28) * L)), L)
        removed_flag = [False] * L
        removed = []
        if d_op == 0:  # worst_penalty
            scores = []
            for l in range(L):
                c = inst.lec_course[l]
                p, r = st.lec_p[l], st.lec_r[l]
                pen = float(max(0, inst.students[c] - inst.capacity[r]))
                if st.course_distinct_rooms[c] > 1:
                    pen += 2.0
                if st.course_days_present[c] < inst.min_days[c]:
                    pen += 5.0
                d, s = divmod(p, ppd)
                for q in inst.course_curricula[c]:
                    base = q * P + d * ppd
                    if not (s > 0 and st.curr_dp_cnt[base + s - 1] > 0) and not (s + 1 < ppd and st.curr_dp_cnt[base + s + 1] > 0):
                        pen += 2.0
                scores.append((pen + rng.uniform(0.0, 2.0), l))
            scores.sort(reverse=True)
            for _, l in scores[:k_remove]:
                removed_flag[l] = True
                removed.append(l)
        elif d_op == 1 and inst.Q > 0:  # curriculum_block
            guard = 0
            while len(removed) < k_remove and guard < 15:
                guard += 1
                q = rng.randrange(inst.Q)
                for c in inst.curricula[q]:
                    for l in inst.course_lectures[c]:
                        if not removed_flag[l] and len(removed) < k_remove:
                            removed_flag[l] = True
                            removed.append(l)
        elif d_op == 2:  # day_block
            d1 = rng.randrange(D)
            d2 = (d1 + 1) % D
            pool = [l for l in range(L) if st.lec_p[l] // ppd in (d1, d2)]
            rng.shuffle(pool)
            for l in pool[:k_remove]:
                removed_flag[l] = True
                removed.append(l)
        if len(removed) < k_remove:  # random fill
            pool = list(range(L))
            rng.shuffle(pool)
            for l in pool:
                if not removed_flag[l]:
                    removed_flag[l] = True
                    removed.append(l)
                    if len(removed) >= k_remove:
                        break
        touched = [False] * P
        for l in removed:
            touched[st.lec_p[l]] = True
            st.unassign(l)
        repair_ok = True
        if r_op in (0, 2):  # greedy_min_delta (hardest first); r_op 2 falls back to a Kempe push
            removed.sort(key=lambda l: -len(inst.course_conflicts[inst.lec_course[l]]))
            for l in removed:
                p1, r1, _, _ = best_two_placements(l)
                if p1 >= 0:
                    st.assign(l, p1, r1)
                    touched[p1] = True
                elif r_op == 2 and kempe_insert(l):
                    touched[st.lec_p[l]] = True
                else:
                    repair_ok = False
                    break
        else:  # regret_2
            rem = list(removed)
            while rem:
                best_idx, best_regret, bp, br = -1, -1, -1, -1
                for i, l in enumerate(rem):
                    p1, r1, d1, d2 = best_two_placements(l)
                    if p1 < 0:
                        best_idx, bp = i, -1
                        break
                    reg = 1000000 if d2 == INF else d2 - d1
                    if reg > best_regret:
                        best_regret, best_idx, bp, br = reg, i, p1, r1
                if best_idx < 0 or bp < 0:
                    if best_idx >= 0 and kempe_insert(rem[best_idx]):
                        touched[st.lec_p[rem[best_idx]]] = True
                        rem.pop(best_idx)
                        continue
                    repair_ok = False
                    break
                l = rem.pop(best_idx)
                st.assign(l, bp, br)
                touched[bp] = True
        if repair_ok:
            for p in range(P):
                if touched[p]:
                    st.optimize_rooms_for_period(p)
            new_cost = st.total_soft_cost
            delta = new_cost - cur_cost
            accept = False
            if new_cost < best_cost:
                accept = True
                best_cost = new_cost
                best_p, best_r = list(st.lec_p), list(st.lec_r)
                history.append((elapsed(), best_cost))
                d_score[d_op] += 5.0
                r_score[r_op] += 5.0
            elif delta <= 0:
                accept = True
                d_score[d_op] += 2.0
                r_score[r_op] += 2.0
            elif rng.random() < math.exp(-delta / max(0.05, temp)):
                accept = True
                d_score[d_op] += 0.5
                r_score[r_op] += 0.5
            if not accept:
                st.reset_from(saved_p, saved_r)
        else:
            st.reset_from(saved_p, saved_r)
        if it % 50 == 0:
            for w, sc, used in ((d_weight, d_score, d_used), (r_weight, r_score, r_used)):
                for i in range(len(w)):
                    if used[i] > 0:
                        w[i] = 0.7 * w[i] + 0.3 * (sc[i] / used[i] + 0.1)
                    sc[i] = 0.0
                    used[i] = 0

    total_elapsed = elapsed()
    write_sol_file(args.out_sol, inst, best_p, best_r)
    ver = UD2DeltaState(inst)
    ver.reset_from(best_p, best_r)
    hv = ver.count_hard_violations()
    bd = ver.full_recompute_cost()
    write_meta_json(args.out_meta, "alns", inst.name, args.seed, 1, "FEASIBLE" if hv == 0 else "ERROR", hv == 0,
                    hv, bd.total(), True, bd, total_elapsed, 0.0, ttff, True, it, 0, 0, history)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
