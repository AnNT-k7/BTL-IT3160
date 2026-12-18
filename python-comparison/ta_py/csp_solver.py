"""Python port of Trung Anh's cpp/src/csp_solver.cpp.

--heuristic mrv_degree -> csp_period_mrv (one complete MRV+degree+FC search, stops at the first schedule)
--heuristic dom_wdeg   -> dom_wdeg (dom/wdeg with Luby restarts, anytime: keeps restarting until the time limit)
"""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ud2_core import (Instance, SoftBreakdown, UD2DeltaState, assign_all_rooms_hungarian,  # noqa: E402
                      parse_cli, write_meta_json, write_sol_file)


def luby(i: int) -> int:
    k = 1
    while True:
        p = (1 << k) - 1
        if i == p:
            return 1 << (k - 1)
        if i < p:
            return luby(i - (1 << (k - 1)) + 1)
        k += 1


class Aborted(Exception):
    pass


def main(argv=None) -> int:
    args = parse_cli(argv)
    inst = Instance.load(args.input)
    solver_name = "csp_period_mrv" if args.heuristic == "mrv_degree" else "dom_wdeg"
    t0 = time.perf_counter()
    elapsed = lambda: time.perf_counter() - t0  # noqa: E731
    L, P, R, D, ppd = inst.L, inst.P, inst.R, inst.D, inst.ppd

    # Sparse conflict graph over lectures (same course, shared teacher, shared curriculum)
    edges = []
    adj = [[] for _ in range(L)]
    for i in range(L):
        ci = inst.conflict[inst.lec_course[i]]
        for j in range(i + 1, L):
            if inst.lec_course[j] in ci:
                eid = len(edges)
                edges.append((i, j))
                adj[i].append((j, eid))
                adj[j].append((i, eid))
    w_edge = [1.0] * len(edges)
    w_cap = [1.0] * P
    rng = random.Random((args.seed + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF)

    best = {"has": False, "cost": None, "bd": SoftBreakdown(), "p": [-1] * L, "r": [-1] * L}
    ttff = 0.0
    total = {"nodes": 0, "bt": 0}
    restarts = 0
    history = []
    proven_unsat = False
    use_dom_wdeg = args.heuristic != "mrv_degree"
    base_unit = max(512, L * 8)
    INF = float("inf")

    run_idx = 0
    while elapsed() < args.time_limit:
        run_idx += 1
        bt_limit = base_unit * luby(run_idx) if use_dom_wdeg else INF
        run = {"bt": 0, "aborted": False}
        dom = [inst.avail_mask[inst.lec_course[l]] for l in range(L)]
        assign = [-1] * L
        p_cnt = [0] * P
        c_day_cnt = [0] * (inst.C * D)
        c_days_present = [0] * inst.C
        q_dp_cnt = [0] * (inst.Q * P)
        unassigned = [True] * L
        remaining = [L]

        def select_var():
            best_v = -1
            if not use_dom_wdeg:
                best_sz, best_deg = 10000, -1
                for v in range(L):
                    if not unassigned[v]:
                        continue
                    sz = dom[v].bit_count()
                    if sz == 0:
                        return v
                    if sz < best_sz:
                        best_sz, best_v, best_deg = sz, v, -1
                    elif sz == best_sz:
                        if best_deg < 0:
                            best_deg = sum(unassigned[u] for u, _ in adj[best_v])
                        d = sum(unassigned[u] for u, _ in adj[v])
                        if d > best_deg:
                            best_deg, best_v = d, v
            else:
                best_ratio = 1e30
                for v in range(L):
                    if not unassigned[v]:
                        continue
                    sz = dom[v].bit_count()
                    if sz <= 1:
                        return v
                    wdeg = 0.0
                    for u, eid in adj[v]:
                        if unassigned[u]:
                            wdeg += w_edge[eid]
                    ratio = sz / max(1.0, wdeg)
                    if ratio < best_ratio - 1e-12:
                        best_ratio, best_v = ratio, v
            return best_v

        def dfs():
            if remaining[0] == 0:
                return True
            if run["bt"] >= bt_limit or elapsed() >= args.time_limit:
                run["aborted"] = True
                return False
            v = select_var()
            if v < 0 or dom[v] == 0:
                total["bt"] += 1
                run["bt"] += 1
                return False
            c, ord_ = inst.lec_course[v], inst.lec_order[v]
            lo_p, hi_p = 0, P - 1
            if ord_ > 0 and assign[inst.course_lectures[c][ord_ - 1]] >= 0:
                lo_p = assign[inst.course_lectures[c][ord_ - 1]] + 1
            if ord_ + 1 < inst.num_lectures[c] and assign[inst.course_lectures[c][ord_ + 1]] >= 0:
                hi_p = assign[inst.course_lectures[c][ord_ + 1]] - 1
            scored = []
            mask = dom[v]
            for p in range(lo_p, hi_p + 1):
                if not (mask >> p) & 1:
                    continue
                if not use_dom_wdeg or not best["has"]:
                    score = p_cnt[p] + 0.1 * w_cap[p]
                    if use_dom_wdeg and run_idx > 1:
                        score += rng.uniform(0.0, 2.0)
                else:
                    d, s = divmod(p, ppd)
                    score = 0.0
                    if c_day_cnt[c * D + d] == 0 and c_days_present[c] < inst.min_days[c]:
                        score -= 5.0
                    hits = 0
                    for q in inst.course_curricula[c]:
                        base = q * P + d * ppd
                        if (s > 0 and q_dp_cnt[base + s - 1] > 0) or (s + 1 < ppd and q_dp_cnt[base + s + 1] > 0):
                            hits += 1
                    score -= 2.0 * hits
                    score += 0.25 * w_cap[p] + 0.15 * p_cnt[p]
                    score += rng.uniform(0.0, 2.0)
                scored.append((score, p))
            scored.sort()
            unassigned[v] = False
            remaining[0] -= 1
            for _, p in scored:
                total["nodes"] += 1
                assign[v] = p
                p_cnt[p] += 1
                d = p // ppd
                if c_day_cnt[c * D + d] == 0:
                    c_days_present[c] += 1
                c_day_cnt[c * D + d] += 1
                for q in inst.course_curricula[c]:
                    q_dp_cnt[q * P + p] += 1
                saved = []
                ok = True
                clear_bit = ~(1 << p)
                # Same-course lecture ordering symmetry
                for u in inst.course_lectures[c]:
                    if u == v or not unassigned[u]:
                        continue
                    u_ord = inst.lec_order[u]
                    if u_ord < ord_:
                        max_u = p - (ord_ - u_ord)
                        allowed = ((1 << (max_u + 1)) - 1) if max_u >= 0 else 0
                    else:
                        min_u = p + (u_ord - ord_)
                        allowed = (((1 << P) - 1) >> min_u << min_u) if min_u < P else 0
                    nd = dom[u] & allowed
                    if nd != dom[u]:
                        saved.append((u, dom[u]))
                        dom[u] = nd
                        if nd == 0:
                            ok = False
                            break
                if ok:
                    for u, eid in adj[v]:
                        if unassigned[u] and (dom[u] >> p) & 1:
                            saved.append((u, dom[u]))
                            dom[u] &= clear_bit
                            if dom[u] == 0:
                                w_edge[eid] += 1.0
                                ok = False
                                break
                if ok and p_cnt[p] == R:
                    for u in range(L):
                        if unassigned[u] and (dom[u] >> p) & 1:
                            saved.append((u, dom[u]))
                            dom[u] &= clear_bit
                            if dom[u] == 0:
                                w_cap[p] += 1.0
                                ok = False
                                break
                if ok and dfs():
                    return True
                for u, old in reversed(saved):
                    dom[u] = old
                for q in inst.course_curricula[c]:
                    q_dp_cnt[q * P + p] -= 1
                c_day_cnt[c * D + d] -= 1
                if c_day_cnt[c * D + d] == 0:
                    c_days_present[c] -= 1
                p_cnt[p] -= 1
                assign[v] = -1
                if run["aborted"]:
                    break
            remaining[0] += 1
            unassigned[v] = True
            total["bt"] += 1
            run["bt"] += 1
            return False

        if dfs():
            now = elapsed()
            if not best["has"]:
                ttff = now
            rooms = assign_all_rooms_hungarian(inst, assign)
            st = UD2DeltaState(inst)
            st.reset_from(assign, rooms)
            bd = st.full_recompute_cost()
            cost = bd.total()
            if not best["has"] or cost < best["cost"]:
                best.update(has=True, cost=cost, bd=bd, p=assign, r=rooms)
                history.append((now, cost))
            if args.stop_first or not use_dom_wdeg:
                break
            restarts += 1
        else:
            if not run["aborted"]:
                proven_unsat = True
                break
            restarts += 1

    total_elapsed = elapsed()
    status = "TIMEOUT"
    if best["has"]:
        status = "FEASIBLE"
        write_sol_file(args.out_sol, inst, best["p"], best["r"])
    elif proven_unsat:
        status = "UNSAT"
    if best["has"]:
        check = UD2DeltaState(inst)
        check.reset_from(best["p"], best["r"])
        hv = check.count_hard_violations()
    else:
        hv = inst.L
    write_meta_json(args.out_meta, solver_name, inst.name, args.seed, 1, status, best["has"] and hv == 0, hv,
                    best["cost"], best["has"], best["bd"], total_elapsed, 0.0, ttff, best["has"],
                    total["nodes"], total["bt"], restarts, history)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
