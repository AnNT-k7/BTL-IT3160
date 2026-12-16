"""All 8 candidate algorithms from compar_algor.md implemented for CB-CTT (UD2).

Algorithms:
  1. current_csp_hc   - Project current core: Backtracking + MRV + Degree + FC + Hill Climbing
  2. ac3_lcv_hc       - IT3160 CSP upgrade: AC-3/MAC + MRV + Degree + LCV + Hill Climbing
  3. dom_wdeg_restart - Conflict-directed dom/wdeg + FC + Luby Restarts + Hill Climbing
  4. sa_lecture_kick  - Paper (Ceschia et al. 2026) Biased Simulated Annealing with LectureKick
  5. tabu_search      - Tabu Search with candidate Move/Swap/Kick neighborhood & aspiration
  6. lns              - Large Neighborhood Search (Violation/Related Destroy + MRV Cost Repair)
  7. cp_sat           - OR-Tools CP-SAT exact/anytime constraint programming solver
  8. milp             - OR-Tools MILP (HiGHS) exact/anytime 0/1 integer programming solver
"""
from __future__ import annotations

import math
import random
import time
from collections import deque

from .model import (
    CBCTTInstance,
    CBCTTState,
    WEIGHT_ISOLATED_LECTURES,
    WEIGHT_MIN_WORKING_DAYS,
    WEIGHT_ROOM_CAPACITY,
    WEIGHT_ROOM_STABILITY,
    verify_solution,
)


ALL_SOLVERS = (
    'current_csp_hc',
    'ac3_lcv_hc',
    'dom_wdeg_restart',
    'sa_lecture_kick',
    'tabu_search',
    'lns',
    'cp_sat',
    'milp',
)


def _finalize_result(
    solver_name: str,
    inst: CBCTTInstance,
    assignments: list[tuple[int, int, int]] | None,
    status: str,
    start_time: float,
    first_feasible_seconds: float | None,
    iterations: int,
    extra: dict | None = None,
) -> dict:
    elapsed = time.perf_counter() - start_time
    verification = None
    feasible = False
    soft_cost = None
    if assignments is not None:
        verification = verify_solution(inst, assignments)
        feasible = verification['feasible']
        soft_cost = verification['soft_total'] if feasible else None
        if not feasible and status == 'FEASIBLE':
            status = 'INFEASIBLE_BUG'
    res = {
        'solver': solver_name,
        'status': status,
        'feasible': feasible,
        'soft_cost': soft_cost,
        'elapsed_seconds': round(elapsed, 4),
        'first_feasible_seconds': round(first_feasible_seconds, 4) if first_feasible_seconds is not None else None,
        'iterations': iterations,
        'verification': verification,
        'assignments': assignments,
    }
    if extra:
        res.update(extra)
    return res


# ---------------------------------------------------------------------------
# Fast Stage-1 Feasibility Builder (Greedy + Conflict-Minimizing Move/Swap HC)
# ---------------------------------------------------------------------------

def build_initial_feasible_state(
    inst: CBCTTInstance,
    rng: random.Random,
    deadline: float,
) -> tuple[CBCTTState | None, int]:
    """Build a hard-feasible CB-CTT state quickly (paper Stage-1 BHC style)."""
    iterations = 0
    nc = inst.num_courses
    nr = inst.num_rooms
    np = inst.periods

    # Order courses: hardest first (fewest available periods, highest conflict degree)
    course_order = sorted(
        range(nc),
        key=lambda c: (len(inst.available_periods[c]) - inst.courses[c].lectures, -len(inst.conflict_list[c])),
    )

    attempt = 0
    while time.perf_counter() < deadline:
        attempt += 1
        state = CBCTTState(inst)
        failed_place = False

        # Slight randomization after attempt 1
        order = list(course_order)
        if attempt > 1:
            # Perturb order locally
            for i in range(len(order) - 1):
                if rng.random() < 0.25:
                    order[i], order[i + 1] = order[i + 1], order[i]

        # Phase 1a: Greedy placement prioritizing zero conflicts, adequate room, free slot
        for c in order:
            if time.perf_counter() >= deadline:
                return None, iterations
            avail_p = list(inst.available_periods[c])
            rng.shuffle(avail_p)
            ad_rooms = inst.adequate_rooms[c]
            all_rooms = list(range(nr))
            for _ in range(inst.courses[c].lectures):
                best_p = -1
                best_r = -1
                best_key = (10**9, 10**9, 10**9)
                for p in avail_p:
                    if state.course_period_room[c][p] != -1:
                        continue
                    conf = state.course_period_conflicts[c][p]
                    if conf > best_key[0]:
                        continue
                    # Pick best free room in period p
                    occ = state.room_period_course[p]
                    r_choice = -1
                    r_excess = 10**9
                    # Try adequate rooms first (prefer already-used room for stability)
                    for r in ad_rooms:
                        if occ[r] == -1:
                            r_choice = r
                            r_excess = 0
                            if state.course_room_count[c][r] > 0:
                                break
                    if r_choice == -1:
                        for r in all_rooms:
                            if occ[r] == -1:
                                ex = state._cap_excess[c][r]
                                if ex < r_excess:
                                    r_excess = ex
                                    r_choice = r
                    if r_choice == -1:
                        continue
                    day_pen = 1 if state.course_day_count[c][p // inst.periods_per_day] > 0 else 0
                    key = (conf, r_excess, day_pen)
                    if key < best_key:
                        best_key = key
                        best_p = p
                        best_r = r_choice
                        if key == (0, 0, 0):
                            break
                if best_p == -1:
                    failed_place = True
                    break
                state.add_lecture(c, best_p, best_r)
                iterations += 1
            if failed_place:
                break

        if failed_place:
            continue
        if state.conflicts == 0:
            return state, iterations

        # Phase 1b: Conflict-minimizing Min-Conflicts / Hill Climbing (Move + Swap)
        max_steps = max(4000, inst.total_lectures * 40)
        stagnant = 0
        for _ in range(max_steps):
            if state.conflicts == 0:
                return state, iterations
            if (iterations & 255) == 0 and time.perf_counter() >= deadline:
                return None, iterations
            iterations += 1

            # Pick a conflicting lecture
            conf_lectures = []
            for c in range(nc):
                for p in state.course_periods[c]:
                    if state.course_period_conflicts[c][p] > 0:
                        conf_lectures.append((c, p))
            if not conf_lectures:
                break
            c1, p1 = rng.choice(conf_lectures)
            r1 = state.course_period_room[c1][p1]
            cur_conf1 = state.course_period_conflicts[c1][p1]

            # Try best move or swap for (c1, p1)
            best_action = None
            best_delta = 0  # accept <= 0 (sideways allowed to escape plateaus)
            avail1 = inst.available_periods[c1]
            sample_p = avail1 if len(avail1) <= 25 else rng.sample(avail1, 25)
            for p2 in sample_p:
                if p2 == p1 or state.course_period_room[c1][p2] != -1:
                    continue
                new_conf1 = state.course_period_conflicts[c1][p2]
                # Check free room at p2
                occ2 = state.room_period_course[p2]
                free_r = -1
                for r in inst.adequate_rooms[c1]:
                    if occ2[r] == -1:
                        free_r = r
                        break
                if free_r == -1:
                    for r in range(nr):
                        if occ2[r] == -1:
                            free_r = r
                            break
                if free_r != -1:
                    delta = new_conf1 - cur_conf1
                    if delta < best_delta or (delta == 0 and best_action is None and rng.random() < 0.35):
                        best_delta = delta
                        best_action = ('move', c1, p1, r1, p2, free_r)
                else:
                    # Try swapping with a lecture at p2
                    r2 = rng.randrange(nr)
                    c2 = occ2[r2]
                    if (
                        c2 != -1
                        and c2 != c1
                        and inst.availability[c2][p1]
                        and state.course_period_room[c2][p1] == -1
                    ):
                        old_c = state.conflicts
                        state.remove_lecture(c1, p1)
                        state.remove_lecture(c2, p2)
                        state.add_lecture(c1, p2, r2)
                        state.add_lecture(c2, p1, r1)
                        delta = state.conflicts - old_c
                        state.remove_lecture(c1, p2)
                        state.remove_lecture(c2, p1)
                        state.add_lecture(c1, p1, r1)
                        state.add_lecture(c2, p2, r2)
                        if delta < best_delta or (delta == 0 and best_action is None and rng.random() < 0.35):
                            best_delta = delta
                            best_action = ('swap', c1, p1, r1, c2, p2, r2)

            if best_action is not None:
                if best_action[0] == 'move':
                    _, c1, p1, _, p2, r2 = best_action
                    state.remove_lecture(c1, p1)
                    state.add_lecture(c1, p2, r2)
                else:
                    _, c1, p1, r1, c2, p2, r2 = best_action
                    state.remove_lecture(c1, p1)
                    state.remove_lecture(c2, p2)
                    state.add_lecture(c1, p2, r2)
                    state.add_lecture(c2, p1, r1)
                if best_delta < 0:
                    stagnant = 0
                else:
                    stagnant += 1
            else:
                stagnant += 1
            if stagnant > 250:
                break

        if state.conflicts == 0:
            return state, iterations

    return None, iterations


# ---------------------------------------------------------------------------
# Deterministic Hill Climbing (Faithful adaptation of timetable_ai/core.py)
# ---------------------------------------------------------------------------

def _hill_climbing_improve(
    state: CBCTTState,
    deadline: float,
    max_passes: int = 50,
) -> int:
    """First-improvement Hill Climbing over single-lecture moves and swaps."""
    inst = state.inst
    nc = inst.num_courses
    nr = inst.num_rooms
    moves = 0

    for _ in range(max_passes):
        if time.perf_counter() >= deadline:
            break
        changed = False

        # Single-lecture moves
        for c in range(nc):
            if time.perf_counter() >= deadline:
                break
            periods_copy = list(state.course_periods[c])
            for p1 in periods_copy:
                if time.perf_counter() >= deadline:
                    break
                r1 = state.course_period_room[c][p1]
                cur_cost = state.soft_cost
                # Try moving to another (p2, r2)
                best_move = None
                for p2 in inst.available_periods[c]:
                    if p2 != p1:
                        if state.course_period_room[c][p2] != -1:
                            continue
                        if state.course_period_conflicts[c][p2] > 0:
                            continue
                    occ2 = state.room_period_course[p2]
                    # Check candidate rooms: adequate rooms first, else all
                    cand_rooms = inst.adequate_rooms[c]
                    for r2 in cand_rooms:
                        if p2 == p1 and r2 == r1:
                            continue
                        if occ2[r2] != -1:
                            continue
                        state.remove_lecture(c, p1)
                        state.add_lecture(c, p2, r2)
                        new_cost = state.soft_cost
                        if new_cost < cur_cost:
                            best_move = (p2, r2)
                            moves += 1
                            changed = True
                            break
                        state.remove_lecture(c, p2)
                        state.add_lecture(c, p1, r1)
                    if best_move is not None:
                        break
                if best_move is not None:
                    break

        # Pairwise lecture swaps (if no single move improved)
        if not changed and time.perf_counter() < deadline:
            lectures = [(c, p) for c in range(nc) for p in state.course_periods[c]]
            for i in range(len(lectures)):
                if time.perf_counter() >= deadline:
                    break
                c1, p1 = lectures[i]
                r1 = state.course_period_room[c1][p1]
                for j in range(i + 1, len(lectures)):
                    if (j & 63) == 0 and time.perf_counter() >= deadline:
                        break
                    c2, p2 = lectures[j]
                    if c1 == c2:
                        continue
                    r2 = state.course_period_room[c2][p2]
                    if not inst.availability[c1][p2] or not inst.availability[c2][p1]:
                        continue
                    if p1 != p2:
                        if state.course_period_room[c1][p2] != -1 or state.course_period_room[c2][p1] != -1:
                            continue
                        c1_conf = state.course_period_conflicts[c1][p2] - (1 if inst.conflict_matrix[c1][c2] else 0)
                        c2_conf = state.course_period_conflicts[c2][p1] - (1 if inst.conflict_matrix[c1][c2] else 0)
                        if c1_conf > 0 or c2_conf > 0:
                            continue
                    old_cost = state.soft_cost
                    state.remove_lecture(c1, p1)
                    state.remove_lecture(c2, p2)
                    state.add_lecture(c1, p2, r2)
                    state.add_lecture(c2, p1, r1)
                    if state.soft_cost < old_cost:
                        moves += 1
                        changed = True
                        break
                    state.remove_lecture(c1, p2)
                    state.remove_lecture(c2, p1)
                    state.add_lecture(c1, p1, r1)
                    state.add_lecture(c2, p2, r2)
                if changed:
                    break

        if not changed:
            break
    return moves


# ---------------------------------------------------------------------------
# CSP Backtracking Engine (supports current_csp_hc, ac3_lcv_hc, dom_wdeg_restart)
# ---------------------------------------------------------------------------

def _csp_find_feasible(
    inst: CBCTTInstance,
    deadline: float,
    *,
    use_ac3: bool = False,
    use_lcv: bool = False,
    use_dom_wdeg: bool = False,
    use_restarts: bool = False,
    seed: int = 42,
) -> tuple[CBCTTState | None, str, int]:
    """CSP solver for CB-CTT period+room feasibility.

    Models each lecture as a variable choosing a period p (with symmetry breaking
    p_{c,0} < p_{c,1} < ... < p_{c,L-1}), while maintaining room-capacity counts
    per period (<= num_rooms lectures per period) and assigning rooms greedily
    (preferring adequate rooms & room stability) once periods are feasible or
    jointly via slot domains.
    Note: Because UD2 treats room capacity as soft, ANY period assignment where
    each period has <= num_rooms lectures can be assigned distinct rooms in O(1)!
    This makes the CSP formulation mathematically exact & dramatically cleaner
    than multiplying domains by num_rooms!
    """
    rng = random.Random(seed)
    nc = inst.num_courses
    nr = inst.num_rooms
    np = inst.periods

    # Build lecture variables: (course_idx, lecture_idx)
    var_course: list[int] = []
    var_lec_idx: list[int] = []
    course_vars: list[list[int]] = [[] for _ in range(nc)]
    for c in range(nc):
        for l in range(inst.courses[c].lectures):
            vid = len(var_course)
            var_course.append(c)
            var_lec_idx.append(l)
            course_vars[c].append(vid)
    nvars = len(var_course)

    # Precompute neighbor variables (same course or conflicting course)
    neighbors: list[list[int]] = [[] for _ in range(nvars)]
    for v in range(nvars):
        c = var_course[v]
        nb = [u for u in course_vars[c] if u != v]
        for oc in inst.conflict_list[c]:
            nb.extend(course_vars[oc])
        neighbors[v] = nb

    # Initial period domains (with symmetry-breaking bounds per lecture index)
    init_domains: list[set[int]] = []
    for v in range(nvars):
        c = var_course[v]
        l = var_lec_idx[v]
        L = inst.courses[c].lectures
        avail = inst.available_periods[c]
        if len(avail) < L:
            return None, 'UNSAT', 0
        # Lecture l cannot be earlier than avail[l] or later than avail[len(avail) - (L - l)]
        lo = avail[l]
        hi = avail[len(avail) - (L - l)]
        init_domains.append({p for p in avail if lo <= p <= hi})

    # Constraint weights for dom/wdeg
    wdeg_weights: dict[tuple[int, int], float] = {}

    def _edge(u: int, v: int) -> tuple[int, int]:
        return (u, v) if u < v else (v, u)

    def _ac3_prune(domains: list[set[int]], unassigned: set[int], queue: deque[tuple[int, int]]) -> tuple[bool, list[tuple[int, int]]]:
        """Binary arc consistency on inequality & symmetry-breaking arcs."""
        removed_log: list[tuple[int, int]] = []
        while queue:
            if time.perf_counter() >= deadline:
                raise TimeoutError
            xi, xj = queue.popleft()
            if xi not in unassigned or xj not in unassigned:
                continue
            dj = domains[xj]
            if not dj:
                return False, removed_log
            ci, cj = var_course[xi], var_course[xj]
            to_remove = []
            if ci == cj:
                # Ordering constraint: if var_lec_idx[xi] < var_lec_idx[xj], xi < xj
                if var_lec_idx[xi] < var_lec_idx[xj]:
                    max_j = max(dj)
                    for val in domains[xi]:
                        if val >= max_j:
                            to_remove.append(val)
                else:
                    min_j = min(dj)
                    for val in domains[xi]:
                        if val <= min_j:
                            to_remove.append(val)
            else:
                # Inequality constraint xi != xj: only prunes when |dj| == 1
                if len(dj) == 1:
                    only_val = next(iter(dj))
                    if only_val in domains[xi]:
                        to_remove.append(only_val)
            if to_remove:
                for val in to_remove:
                    domains[xi].remove(val)
                    removed_log.append((xi, val))
                if not domains[xi]:
                    return False, removed_log
                if len(domains[xi]) == 1 or ci == cj:
                    for xk in neighbors[xi]:
                        if xk != xj and xk in unassigned:
                            queue.append((xk, xi))
        return True, removed_log

    def _luby(i: int) -> int:
        k = 1
        while (1 << k) - 1 < i:
            k += 1
        if i == (1 << k) - 1:
            return 1 << (k - 1)
        return _luby(i - (1 << (k - 1)) + 1)

    total_nodes = 0
    restart_idx = 0

    while True:
        restart_idx += 1
        bt_limit = 64 * _luby(restart_idx) if use_restarts else 10**12
        backtracks_this_run = 0
        domains = [set(d) for d in init_domains]
        assignment: list[int] = [-1] * nvars
        unassigned: set[int] = set(range(nvars))
        period_occ = [0] * np
        restarted = False

        # Initial AC-3 pass
        if use_ac3:
            q = deque()
            for v in range(nvars):
                for u in neighbors[v]:
                    q.append((v, u))
            try:
                ok, _ = _ac3_prune(domains, unassigned, q)
            except TimeoutError:
                return None, 'TIMEOUT', total_nodes
            if not ok:
                return None, 'UNSAT', total_nodes

        # Iterative backtracking stack to avoid Python recursion depth limit on large instances
        # Frame: [var, ordered_values, next_idx, saved_removed_list]
        class _Restart(Exception):
            pass

        def _pick_var() -> int:
            best_v = -1
            best_key = None
            for v in unassigned:
                dlen = len(domains[v])
                if dlen == 0:
                    return v
                if use_dom_wdeg:
                    wd = 1.0
                    for u in neighbors[v]:
                        if u in unassigned:
                            wd += wdeg_weights.get(_edge(v, u), 1.0)
                    key = (dlen / wd, dlen, v)
                else:
                    # MRV + Degree
                    deg = sum(1 for u in neighbors[v] if u in unassigned)
                    key = (dlen, -deg, v)
                if best_key is None or key < best_key:
                    best_key = key
                    best_v = v
            return best_v

        def _order_values(v: int) -> list[int]:
            vals = list(domains[v])
            if use_lcv:
                # Count how many domain entries in unassigned neighbors contain p
                vals.sort(key=lambda p: (
                    sum(1 for u in neighbors[v] if u in unassigned and p in domains[u]),
                    period_occ[p],
                    p,
                ))
            elif use_restarts and restart_idx > 1:
                rng.shuffle(vals)
            else:
                vals.sort()
            return vals

        try:
            stack: list[list] = []
            while unassigned:
                if (total_nodes & 127) == 0 and time.perf_counter() >= deadline:
                    return None, 'TIMEOUT', total_nodes
                v = _pick_var()
                vals = _order_values(v)
                stack.append([v, vals, 0, []])
                placed = False

                while stack:
                    frame = stack[-1]
                    cur_v, cur_vals, idx, prev_removed = frame
                    # Undo previous trial for cur_v if any
                    if idx > 0:
                        old_p = assignment[cur_v]
                        if old_p != -1:
                            assignment[cur_v] = -1
                            unassigned.add(cur_v)
                            period_occ[old_p] -= 1
                        for u, rem_p in prev_removed:
                            domains[u].add(rem_p)
                        frame[3] = []

                    # Find next viable value for cur_v
                    while idx < len(cur_vals):
                        if (total_nodes & 127) == 0 and time.perf_counter() >= deadline:
                            return None, 'TIMEOUT', total_nodes
                        p = cur_vals[idx]
                        idx += 1
                        total_nodes += 1
                        if period_occ[p] >= nr:
                            continue

                        # Assign cur_v = p
                        assignment[cur_v] = p
                        unassigned.remove(cur_v)
                        period_occ[p] += 1
                        removed: list[tuple[int, int]] = []
                        viable = True
                        wipeout_var = -1

                        c = var_course[cur_v]
                        l_idx = var_lec_idx[cur_v]

                        # Forward checking on conflicting neighbors + same-course ordering
                        for u in neighbors[cur_v]:
                            if u not in unassigned:
                                continue
                            du = domains[u]
                            if var_course[u] == c:
                                if var_lec_idx[u] > l_idx:
                                    bad = [vp for vp in du if vp <= p]
                                else:
                                    bad = [vp for vp in du if vp >= p]
                                for vp in bad:
                                    du.remove(vp)
                                    removed.append((u, vp))
                            elif p in du:
                                du.remove(p)
                                removed.append((u, p))
                            if not du:
                                viable = False
                                wipeout_var = u
                                break

                        # Room occupancy capacity pruning if period p is now full
                        if viable and period_occ[p] == nr:
                            for u in unassigned:
                                if p in domains[u]:
                                    domains[u].remove(p)
                                    removed.append((u, p))
                                    if not domains[u]:
                                        viable = False
                                        wipeout_var = u
                                        break

                        # MAC / AC-3 propagation
                        if viable and use_ac3:
                            q = deque()
                            touched = {u for u, _ in removed}
                            for u in touched:
                                if u in unassigned and len(domains[u]) == 1:
                                    for w in neighbors[u]:
                                        if w in unassigned:
                                            q.append((w, u))
                            if q:
                                ok, ac_rem = _ac3_prune(domains, unassigned, q)
                                removed.extend(ac_rem)
                                if not ok:
                                    viable = False

                        if viable:
                            frame[2] = idx
                            frame[3] = removed
                            placed = True
                            break
                        else:
                            if use_dom_wdeg and wipeout_var != -1:
                                e = _edge(cur_v, wipeout_var)
                                wdeg_weights[e] = wdeg_weights.get(e, 1.0) + 1.0
                            # Undo immediately
                            assignment[cur_v] = -1
                            unassigned.add(cur_v)
                            period_occ[p] -= 1
                            for u, rem_p in removed:
                                domains[u].add(rem_p)

                    if placed:
                        break
                    else:
                        # Exhausted all values for cur_v -> backtrack
                        stack.pop()
                        backtracks_this_run += 1
                        if use_restarts and backtracks_this_run >= bt_limit:
                            raise _Restart
                        if not stack:
                            return None, 'UNSAT', total_nodes

            # Period assignment complete! Assign rooms per period to minimize capacity excess & improve stability
            state = CBCTTState(inst)
            rooms_by_cap = sorted(range(nr), key=lambda r: inst.rooms[r].capacity, reverse=True)
            for p in range(np):
                courses_at_p = [var_course[v] for v in range(nvars) if assignment[v] == p]
                # Sort courses at period p by student count descending -> match largest rooms first
                courses_at_p.sort(key=lambda c: inst.courses[c].students, reverse=True)
                for c, r in zip(courses_at_p, rooms_by_cap):
                    state.add_lecture(c, p, r)
            return state, 'FEASIBLE', total_nodes

        except _Restart:
            restarted = True
            if time.perf_counter() >= deadline:
                return None, 'TIMEOUT', total_nodes
            continue
        except TimeoutError:
            return None, 'TIMEOUT', total_nodes


# ---------------------------------------------------------------------------
# Solver 1, 2, 3: CSP + Hill Climbing Variants
# ---------------------------------------------------------------------------

def solve_current_csp_hc(inst: CBCTTInstance, time_limit: float, seed: int = 42) -> dict:
    start = time.perf_counter()
    deadline = start + time_limit
    state, status, nodes = _csp_find_feasible(
        inst, deadline, use_ac3=False, use_lcv=False, use_dom_wdeg=False, use_restarts=False, seed=seed
    )
    if state is None:
        return _finalize_result('current_csp_hc', inst, None, status, start, None, nodes)
    first_t = time.perf_counter() - start
    hc_moves = _hill_climbing_improve(state, deadline)
    return _finalize_result(
        'current_csp_hc', inst, state.export_assignments(), 'FEASIBLE', start, first_t, nodes + hc_moves
    )


def solve_ac3_lcv_hc(inst: CBCTTInstance, time_limit: float, seed: int = 42) -> dict:
    start = time.perf_counter()
    deadline = start + time_limit
    state, status, nodes = _csp_find_feasible(
        inst, deadline, use_ac3=True, use_lcv=True, use_dom_wdeg=False, use_restarts=False, seed=seed
    )
    if state is None:
        return _finalize_result('ac3_lcv_hc', inst, None, status, start, None, nodes)
    first_t = time.perf_counter() - start
    hc_moves = _hill_climbing_improve(state, deadline)
    return _finalize_result(
        'ac3_lcv_hc', inst, state.export_assignments(), 'FEASIBLE', start, first_t, nodes + hc_moves
    )


def solve_dom_wdeg_restart(inst: CBCTTInstance, time_limit: float, seed: int = 42) -> dict:
    start = time.perf_counter()
    deadline = start + time_limit
    state, status, nodes = _csp_find_feasible(
        inst, deadline, use_ac3=False, use_lcv=True, use_dom_wdeg=True, use_restarts=True, seed=seed
    )
    if state is None:
        return _finalize_result('dom_wdeg_restart', inst, None, status, start, None, nodes)
    first_t = time.perf_counter() - start
    hc_moves = _hill_climbing_improve(state, deadline)
    return _finalize_result(
        'dom_wdeg_restart', inst, state.export_assignments(), 'FEASIBLE', start, first_t, nodes + hc_moves
    )


# ---------------------------------------------------------------------------
# LectureKick Sampler (Paper: Ceschia et al., 2026)
# ---------------------------------------------------------------------------

def _sample_lecture_kick(
    state: CBCTTState,
    rng: random.Random,
    *,
    mwd_bias: float = 0.202,
    critical_bias: float = 0.122,
    stability_bias: float = 0.146,
    swap_bias: float = 0.803,
) -> tuple | None:
    """Sample a hard-feasible LectureKick move (Move, Swap, or 2-step Kick)."""
    inst = state.inst
    nc = inst.num_courses
    nr = inst.num_rooms
    ppd = inst.periods_per_day

    for _attempt in range(15):
        u = rng.random()
        mtype = 'unbiased'
        c1 = -1
        p1 = -1

        # Select move bias type & first lecture (c1, p1)
        if u < mwd_bias and state.mwd_raw > 0:
            # Find a course violating MinWorkingDays
            mwd_viol = [
                c for c in range(nc)
                if state.course_working_days[c] < inst.courses[c].min_working_days
            ]
            if mwd_viol:
                c1 = rng.choice(mwd_viol)
                # Pick a lecture on a day with >= 2 lectures of c1
                cands = [p for p in state.course_periods[c1] if state.course_day_count[c1][p // ppd] >= 2]
                if cands:
                    p1 = rng.choice(cands)
                    mtype = 'mwd'
        elif u < mwd_bias + critical_bias and inst.critical_courses:
            c1 = rng.choice(inst.critical_courses)
            if state.course_periods[c1]:
                p1 = rng.choice(state.course_periods[c1])
                mtype = 'critical'
        elif u < mwd_bias + critical_bias + stability_bias and state.stab_raw > 0:
            stab_viol = [c for c in range(nc) if state.course_distinct_rooms[c] > 1]
            if stab_viol:
                c1 = rng.choice(stab_viol)
                p1 = rng.choice(state.course_periods[c1])
                mtype = 'stability'

        if c1 == -1 or p1 == -1:
            c1 = rng.randrange(nc)
            while not state.course_periods[c1]:
                c1 = rng.randrange(nc)
            p1 = rng.choice(state.course_periods[c1])
            mtype = 'unbiased'

        r1 = state.course_period_room[c1][p1]
        avail1 = inst.available_periods[c1]
        if not avail1:
            continue

        # Select target period p2 with <= 1 conflict
        p2 = -1
        for _ in range(30):
            cand_p = rng.choice(avail1)
            if mtype == 'mwd':
                if state.course_day_count[c1][cand_p // ppd] > 0:
                    continue
                if state.course_period_conflicts[c1][cand_p] > 1:
                    continue
                p2 = cand_p
                break
            else:
                if cand_p != p1 and state.course_period_room[c1][cand_p] != -1:
                    continue
                if state.course_period_conflicts[c1][cand_p] > 1:
                    continue
                p2 = cand_p
                break
        if p2 == -1:
            continue

        # Select target room r2 & possibly displaced course c2
        if p2 != p1 and state.course_period_conflicts[c1][p2] == 1:
            c2 = state.find_conflicting_course(c1, p2)
            if c2 == -1:
                continue
            r2 = state.course_period_room[c2][p2]
        else:
            if mtype == 'stability':
                used_rooms = [r for r in range(nr) if state.course_room_count[c1][r] > 0 and (p2 != p1 or r != r1)]
                if not used_rooms:
                    continue
                r2 = rng.choice(used_rooms)
            else:
                ad1 = inst.adequate_rooms[c1]
                if p2 == p1:
                    ad_other = [r for r in ad1 if r != r1]
                    if not ad_other:
                        if nr <= 1:
                            continue
                        r2 = rng.randrange(nr - 1)
                        if r2 >= r1:
                            r2 += 1
                    else:
                        r2 = rng.choice(ad_other)
                else:
                    r2 = rng.choice(ad1)
            c2 = state.room_period_course[p2][r2]

        # Pure MoveLecture
        if c2 == -1:
            return ('move', c1, p1, r1, p2, r2)

        if c2 == c1:
            continue

        # Swap vs 2-step Kick for displaced c2
        want_swap = rng.random() < swap_bias
        if want_swap and inst.availability[c2][p1] and (p1 == p2 or state.course_period_room[c2][p1] == -1):
            c2_conf_at_p1 = state.course_period_conflicts[c2][p1] - (1 if inst.conflict_matrix[c1][c2] else 0)
            if p1 == p2 or c2_conf_at_p1 == 0:
                return ('swap', c1, p1, r1, c2, p2, r2)

        # 2-step Kick: relocate c2 from (p2, r2) to a free, conflict-free (p3, r3)
        avail2 = inst.available_periods[c2]
        ad2 = inst.adequate_rooms[c2]
        for _ in range(30):
            p3 = rng.choice(avail2)
            if p3 == p2:
                if inst.conflict_matrix[c1][c2]:
                    continue
            elif state.course_period_room[c2][p3] != -1:
                continue
            conf2_p3 = state.course_period_conflicts[c2][p3]
            if conf2_p3 > 1:
                continue
            if conf2_p3 == 1 and not (inst.conflict_matrix[c1][c2] and p3 == p1):
                continue
            r3 = rng.choice(ad2)
            if (p3 == p1 and r3 == r1) or state.room_period_course[p3][r3] == -1:
                return ('kick', c1, p1, r1, c2, p2, r2, p3, r3)
    return None


def _apply_kick_move(state: CBCTTState, move: tuple) -> None:
    kind = move[0]
    if kind == 'move':
        _, c1, p1, _, p2, r2 = move
        state.remove_lecture(c1, p1)
        state.add_lecture(c1, p2, r2)
    elif kind == 'swap':
        _, c1, p1, r1, c2, p2, r2 = move
        state.remove_lecture(c1, p1)
        state.remove_lecture(c2, p2)
        state.add_lecture(c1, p2, r2)
        state.add_lecture(c2, p1, r1)
    else:  # kick
        _, c1, p1, _, c2, p2, r2, p3, r3 = move
        state.remove_lecture(c1, p1)
        state.remove_lecture(c2, p2)
        state.add_lecture(c1, p2, r2)
        state.add_lecture(c2, p3, r3)


def _undo_kick_move(state: CBCTTState, move: tuple) -> None:
    kind = move[0]
    if kind == 'move':
        _, c1, p1, r1, p2, _ = move
        state.remove_lecture(c1, p2)
        state.add_lecture(c1, p1, r1)
    elif kind == 'swap':
        _, c1, p1, r1, c2, p2, r2 = move
        state.remove_lecture(c1, p2)
        state.remove_lecture(c2, p1)
        state.add_lecture(c1, p1, r1)
        state.add_lecture(c2, p2, r2)
    else:  # kick
        _, c1, p1, r1, c2, p2, r2, p3, _ = move
        state.remove_lecture(c1, p2)
        state.remove_lecture(c2, p3)
        state.add_lecture(c1, p1, r1)
        state.add_lecture(c2, p2, r2)


# ---------------------------------------------------------------------------
# Solver 4: Biased Simulated Annealing with LectureKick (Paper: Ceschia et al. 2026)
# ---------------------------------------------------------------------------

def solve_sa_lecture_kick(inst: CBCTTInstance, time_limit: float, seed: int = 42) -> dict:
    start = time.perf_counter()
    deadline = start + time_limit
    rng = random.Random(seed)

    # Stage 1: Initial feasible solution (up to 30% of budget)
    stage1_deadline = min(deadline, start + max(0.5, time_limit * 0.3))
    state, init_iters = build_initial_feasible_state(inst, rng, stage1_deadline)
    if state is None:
        return _finalize_result('sa_lecture_kick', inst, None, 'TIMEOUT', start, None, init_iters)
    first_t = time.perf_counter() - start

    # Brief Stage 1b quick warm-start
    best_cost = state.soft_cost
    best_assign = state.export_assignments()

    # Stage 2: Time-based Simulated Annealing with Cut-off Cooling & LectureKick
    sa_start = time.perf_counter()
    remaining = max(0.01, deadline - sa_start)
    t0 = 18.0
    tf = 0.12
    log_ratio = math.log(tf / t0)

    # Cut-off mechanism parameters (adapted to wall-clock progress)
    temp = t0
    samples_at_temp = 0
    accepted_at_temp = 0
    max_samples = max(400, inst.total_lectures * 4)
    cutoff_accepted = max(80, int(max_samples * 0.12))

    # Full-occupancy special case (e.g., test4)
    full_occ = inst.total_lectures >= inst.periods * inst.num_rooms
    swap_bias = 1.0 if full_occ else 0.803

    iters = init_iters
    while True:
        now = time.perf_counter()
        if now >= deadline:
            break
        progress = min(1.0, (now - sa_start) / remaining)
        # Blend wall-clock geometric temperature with cut-off cooling
        target_t = t0 * math.exp(log_ratio * progress)
        if temp > target_t * 1.15 or samples_at_temp >= max_samples or accepted_at_temp >= cutoff_accepted:
            temp = max(tf, min(temp * 0.96, target_t))
            samples_at_temp = 0
            accepted_at_temp = 0

        # Inner batch to reduce perf_counter overhead
        for _ in range(64):
            iters += 1
            samples_at_temp += 1
            move = _sample_lecture_kick(state, rng, swap_bias=swap_bias)
            if move is None:
                continue
            old_cost = state.soft_cost
            _apply_kick_move(state, move)
            delta = state.soft_cost - old_cost
            if delta <= 0 or (temp > 1e-9 and rng.random() < math.exp(-delta / temp)):
                accepted_at_temp += 1
                if state.soft_cost < best_cost:
                    best_cost = state.soft_cost
                    best_assign = state.export_assignments()
                    if best_cost == 0:
                        return _finalize_result(
                            'sa_lecture_kick', inst, best_assign, 'FEASIBLE', start, first_t, iters
                        )
            else:
                _undo_kick_move(state, move)

    return _finalize_result('sa_lecture_kick', inst, best_assign, 'FEASIBLE', start, first_t, iters)


# ---------------------------------------------------------------------------
# Solver 5: Tabu Search
# ---------------------------------------------------------------------------

def solve_tabu_search(inst: CBCTTInstance, time_limit: float, seed: int = 42) -> dict:
    start = time.perf_counter()
    deadline = start + time_limit
    rng = random.Random(seed)

    stage1_deadline = min(deadline, start + max(0.5, time_limit * 0.3))
    state, init_iters = build_initial_feasible_state(inst, rng, stage1_deadline)
    if state is None:
        return _finalize_result('tabu_search', inst, None, 'TIMEOUT', start, None, init_iters)
    first_t = time.perf_counter() - start

    best_cost = state.soft_cost
    best_assign = state.export_assignments()
    tabu_until: dict[tuple[int, int], int] = {}

    full_occ = inst.total_lectures >= inst.periods * inst.num_rooms
    swap_bias = 1.0 if full_occ else 0.803

    step = 0
    iters = init_iters
    cand_size = 36

    while time.perf_counter() < deadline:
        step += 1
        best_move = None
        best_delta = 10**9
        cur_cost = state.soft_cost

        for _ in range(cand_size):
            iters += 1
            move = _sample_lecture_kick(state, rng, swap_bias=swap_bias)
            if move is None:
                continue
            c1, p1, p2 = move[1], move[2], move[4] if move[0] == 'move' else move[5]
            is_tabu = tabu_until.get((c1, p2), 0) > step

            _apply_kick_move(state, move)
            new_cost = state.soft_cost
            delta = new_cost - cur_cost
            _undo_kick_move(state, move)

            # Aspiration criterion: override tabu if strictly improves global best
            if is_tabu and new_cost >= best_cost:
                continue
            if delta < best_delta:
                best_delta = delta
                best_move = move

        if best_move is None:
            continue

        _apply_kick_move(state, best_move)
        # Mark old position(s) tabu
        tenure = rng.randint(12, 28)
        c1, p1 = best_move[1], best_move[2]
        tabu_until[(c1, p1)] = step + tenure
        if best_move[0] in ('swap', 'kick'):
            c2, p2 = best_move[4], best_move[5]
            tabu_until[(c2, p2)] = step + tenure

        if state.soft_cost < best_cost:
            best_cost = state.soft_cost
            best_assign = state.export_assignments()
            if best_cost == 0:
                break

    return _finalize_result('tabu_search', inst, best_assign, 'FEASIBLE', start, first_t, iters)


# ---------------------------------------------------------------------------
# Solver 6: Large Neighborhood Search (Destroy & Cost-Guided MRV Repair)
# ---------------------------------------------------------------------------

def solve_lns(inst: CBCTTInstance, time_limit: float, seed: int = 42) -> dict:
    start = time.perf_counter()
    deadline = start + time_limit
    rng = random.Random(seed)

    stage1_deadline = min(deadline, start + max(0.5, time_limit * 0.3))
    state, init_iters = build_initial_feasible_state(inst, rng, stage1_deadline)
    if state is None:
        return _finalize_result('lns', inst, None, 'TIMEOUT', start, None, init_iters)
    first_t = time.perf_counter() - start

    best_cost = state.soft_cost
    best_assign = state.export_assignments()
    nc = inst.num_courses
    nr = inst.num_rooms
    ppd = inst.periods_per_day

    iters = init_iters
    lns_start = time.perf_counter()
    remaining = max(0.01, deadline - lns_start)
    t0 = 12.0
    tf = 0.2
    log_ratio = math.log(tf / t0)

    while time.perf_counter() < deadline:
        iters += 1
        progress = min(1.0, (time.perf_counter() - lns_start) / remaining)
        temp = t0 * math.exp(log_ratio * progress)

        old_cost = state.soft_cost
        # Choose destroy size k
        k = rng.randint(3, min(14, max(4, inst.total_lectures // 12)))

        # Choose destroy strategy: violation-focused (60%) or related cluster (40%)
        removed: list[tuple[int, int, int]] = []
        removed_set: set[tuple[int, int]] = set()

        def _try_remove(c: int, p: int) -> bool:
            if (c, p) in removed_set:
                return False
            r = state.remove_lecture(c, p)
            removed.append((c, p, r))
            removed_set.add((c, p))
            return True

        strategy = rng.random()
        if strategy < 0.45:
            # Violation-driven destroy: courses violating MWD, stability, or capacity
            bad_courses = [
                c for c in range(nc)
                if state.course_working_days[c] < inst.courses[c].min_working_days
                or state.course_distinct_rooms[c] > 1
                or any(state._cap_excess[c][state.course_period_room[c][p]] > 0 for p in state.course_periods[c])
            ]
            if not bad_courses:
                bad_courses = list(range(nc))
            rng.shuffle(bad_courses)
            for c in bad_courses:
                if len(removed) >= k:
                    break
                ps = list(state.course_periods[c])
                rng.shuffle(ps)
                for p in ps[:2]:
                    _try_remove(c, p)
                    if len(removed) >= k:
                        break
        elif strategy < 0.80:
            # Related cluster destroy: pick a seed curriculum or course + conflicting neighbors
            seed_c = rng.randrange(nc)
            cluster = [seed_c] + list(inst.conflict_list[seed_c])
            rng.shuffle(cluster)
            for c in cluster:
                if len(removed) >= k:
                    break
                if state.course_periods[c]:
                    p = rng.choice(state.course_periods[c])
                    _try_remove(c, p)
        else:
            # Random day/period slice destroy
            day = rng.randrange(inst.days)
            p_start = day * ppd
            p_end = p_start + ppd
            cands = [
                (c, p)
                for c in range(nc)
                for p in state.course_periods[c]
                if p_start <= p < p_end
            ]
            rng.shuffle(cands)
            for c, p in cands[:k]:
                _try_remove(c, p)

        if not removed:
            continue

        # Repair: MRV order (fewest conflict-free available periods first) + greedy min-soft-cost slot
        to_place = [c for c, _, _ in removed]
        placed_now: list[tuple[int, int]] = []
        repair_ok = True

        # Dynamic MRV selection among remaining unplaced lectures
        pending = list(to_place)
        while pending:
            if time.perf_counter() >= deadline:
                repair_ok = False
                break
            # Choose most constrained lecture
            best_idx = 0
            best_cnt = 10**9
            for idx_p, c in enumerate(pending):
                cnt = 0
                for p in inst.available_periods[c]:
                    if state.course_period_room[c][p] == -1 and state.course_period_conflicts[c][p] == 0:
                        cnt += 1
                if cnt < best_cnt:
                    best_cnt = cnt
                    best_idx = idx_p
            c = pending.pop(best_idx)

            best_slot = None
            best_slot_cost = 10**9
            # Evaluate feasible (p, r) placements
            avail_c = inst.available_periods[c]
            ad_c = inst.adequate_rooms[c]
            for p in avail_c:
                if state.course_period_room[c][p] != -1 or state.course_period_conflicts[c][p] > 0:
                    continue
                occ = state.room_period_course[p]
                # Try best rooms: already-used room for c, then one adequate room, then largest free room
                cand_rooms = []
                for r in ad_c:
                    if occ[r] == -1:
                        if state.course_room_count[c][r] > 0:
                            cand_rooms.append(r)
                            break
                for r in ad_c:
                    if occ[r] == -1 and r not in cand_rooms:
                        cand_rooms.append(r)
                        break
                if not cand_rooms:
                    # Fallback to largest free room
                    best_r = -1
                    best_ex = 10**9
                    for r in range(nr):
                        if occ[r] == -1 and state._cap_excess[c][r] < best_ex:
                            best_ex = state._cap_excess[c][r]
                            best_r = r
                    if best_r != -1:
                        cand_rooms.append(best_r)

                for r in cand_rooms:
                    state.add_lecture(c, p, r)
                    sc = state.soft_cost
                    state.remove_lecture(c, p)
                    # Small random tie-break noise
                    if sc < best_slot_cost or (sc == best_slot_cost and rng.random() < 0.25):
                        best_slot_cost = sc
                        best_slot = (p, r)

            if best_slot is None:
                repair_ok = False
                break
            p_new, r_new = best_slot
            state.add_lecture(c, p_new, r_new)
            placed_now.append((c, p_new))

        if repair_ok:
            delta = state.soft_cost - old_cost
            if delta <= 0 or (temp > 1e-9 and rng.random() < math.exp(-delta / temp)):
                if state.soft_cost < best_cost:
                    best_cost = state.soft_cost
                    best_assign = state.export_assignments()
                    if best_cost == 0:
                        break
                continue

        # Revert repair & restore removed lectures
        for c, p_new in reversed(placed_now):
            state.remove_lecture(c, p_new)
        for c, p_old, r_old in removed:
            state.add_lecture(c, p_old, r_old)

    return _finalize_result('lns', inst, best_assign, 'FEASIBLE', start, first_t, iters)


# ---------------------------------------------------------------------------
# Solver 7: OR-Tools CP-SAT
# ---------------------------------------------------------------------------

def solve_cp_sat(inst: CBCTTInstance, time_limit: float, seed: int = 42) -> dict:
    from ortools.sat.python import cp_model

    start = time.perf_counter()
    deadline = start + time_limit
    nc = inst.num_courses
    nr = inst.num_rooms
    np = inst.periods
    ppd = inst.periods_per_day
    nd = inst.days

    # Guard against enormous dense y[c,p,r] models on giant instances (e.g., Erlangen)
    est_y = sum(len(inst.available_periods[c]) * nr for c in range(nc))
    if est_y > 350_000:
        return _finalize_result(
            'cp_sat', inst, None, 'TIMEOUT', start, None, 0,
            extra={'note': f'model_too_large_for_budget (y_vars={est_y})'},
        )

    model = cp_model.CpModel()
    x: dict[tuple[int, int], cp_model.IntVar] = {}
    y: dict[tuple[int, int, int], cp_model.IntVar] = {}

    for c in range(nc):
        if time.perf_counter() >= deadline:
            return _finalize_result('cp_sat', inst, None, 'TIMEOUT', start, None, 0)
        for p in inst.available_periods[c]:
            xv = model.NewBoolVar(f'x_{c}_{p}')
            x[(c, p)] = xv
            y_list = []
            for r in range(nr):
                yv = model.NewBoolVar(f'y_{c}_{p}_{r}')
                y[(c, p, r)] = yv
                y_list.append(yv)
            model.Add(sum(y_list) == xv)
        # H1: exact number of lectures
        model.Add(sum(x[(c, p)] for p in inst.available_periods[c]) == inst.courses[c].lectures)

    # H2: room occupancy
    for p in range(np):
        if time.perf_counter() >= deadline:
            return _finalize_result('cp_sat', inst, None, 'TIMEOUT', start, None, 0)
        for r in range(nr):
            terms = [y[(c, p, r)] for c in range(nc) if (c, p, r) in y]
            if len(terms) > 1:
                model.AddAtMostOne(terms)

    # H3a: teacher cliques
    teacher_courses: dict[str, list[int]] = {}
    for c in range(nc):
        teacher_courses.setdefault(inst.courses[c].teacher, []).append(c)
    for courses_t in teacher_courses.values():
        if len(courses_t) > 1:
            for p in range(np):
                terms = [x[(c, p)] for c in courses_t if (c, p) in x]
                if len(terms) > 1:
                    model.AddAtMostOne(terms)

    # H3b: curriculum cliques + S3 IsolatedLectures
    obj_terms = []
    for q_idx, curr in enumerate(inst.curricula):
        if time.perf_counter() >= deadline:
            return _finalize_result('cp_sat', inst, None, 'TIMEOUT', start, None, 0)
        q_occ: list[cp_model.IntVar | int] = [0] * np
        for p in range(np):
            terms = [x[(c, p)] for c in curr.courses if (c, p) in x]
            if len(terms) > 1:
                model.AddAtMostOne(terms)
            if terms:
                qv = model.NewBoolVar(f'q_{q_idx}_{p}')
                model.Add(qv == sum(terms))
                q_occ[p] = qv
        for d in range(nd):
            base = d * ppd
            for t in range(ppd):
                cur_v = q_occ[base + t]
                if isinstance(cur_v, int):
                    continue
                iso = model.NewBoolVar(f'iso_{q_idx}_{base+t}')
                left_v = q_occ[base + t - 1] if t > 0 else 0
                right_v = q_occ[base + t + 1] if t + 1 < ppd else 0
                model.Add(iso >= cur_v - left_v - right_v)
                obj_terms.append(WEIGHT_ISOLATED_LECTURES * iso)

    # S1 RoomCapacity
    for (c, p, r), yv in y.items():
        ex = inst.courses[c].students - inst.rooms[r].capacity
        if ex > 0:
            obj_terms.append(WEIGHT_ROOM_CAPACITY * ex * yv)

    # S2 MinWorkingDays & S4 RoomStability
    for c in range(nc):
        if time.perf_counter() >= deadline:
            return _finalize_result('cp_sat', inst, None, 'TIMEOUT', start, None, 0)
        mwd = inst.courses[c].min_working_days
        if mwd > 0:
            day_vars = []
            for d in range(nd):
                base = d * ppd
                d_terms = [x[(c, p)] for p in range(base, base + ppd) if (c, p) in x]
                if d_terms:
                    dv = model.NewBoolVar(f'day_{c}_{d}')
                    model.AddMaxEquality(dv, d_terms)
                    day_vars.append(dv)
            short = model.NewIntVar(0, mwd, f'mwd_{c}')
            model.Add(short >= mwd - sum(day_vars))
            obj_terms.append(WEIGHT_MIN_WORKING_DAYS * short)

        if inst.courses[c].lectures > 1:
            r_vars = []
            for r in range(nr):
                r_terms = [y[(c, p, r)] for p in inst.available_periods[c]]
                if r_terms:
                    rv = model.NewBoolVar(f'ru_{c}_{r}')
                    model.AddMaxEquality(rv, r_terms)
                    r_vars.append(rv)
            stab = model.NewIntVar(0, nr, f'stab_{c}')
            model.Add(stab >= sum(r_vars) - 1)
            obj_terms.append(WEIGHT_ROOM_STABILITY * stab)

    model.Minimize(sum(obj_terms))

    rem = deadline - time.perf_counter()
    if rem <= 0.02:
        return _finalize_result('cp_sat', inst, None, 'TIMEOUT', start, None, 0)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = rem
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = seed

    class _FirstSolCallback(cp_model.CpSolverSolutionCallback):
        def __init__(self):
            super().__init__()
            self.first_t: float | None = None
            self.sol_count = 0

        def on_solution_callback(self):
            self.sol_count += 1
            if self.first_t is None:
                self.first_t = time.perf_counter() - start

    cb = _FirstSolCallback()
    status_code = solver.Solve(model, cb)
    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        assigns = [(c, p, r) for (c, p, r), yv in y.items() if solver.Value(yv) == 1]
        status_str = 'OPTIMAL' if status_code == cp_model.OPTIMAL else 'FEASIBLE'
        return _finalize_result(
            'cp_sat', inst, assigns, status_str, start, cb.first_t, int(solver.NumBranches()),
            extra={'best_bound': round(solver.BestObjectiveBound(), 2)},
        )
    if status_code == cp_model.INFEASIBLE:
        return _finalize_result('cp_sat', inst, None, 'UNSAT', start, None, int(solver.NumBranches()))
    return _finalize_result('cp_sat', inst, None, 'TIMEOUT', start, None, int(solver.NumBranches()))


# ---------------------------------------------------------------------------
# Solver 8: OR-Tools MILP (HiGHS)
# ---------------------------------------------------------------------------

def solve_milp(inst: CBCTTInstance, time_limit: float, seed: int = 42) -> dict:
    from ortools.linear_solver import pywraplp

    start = time.perf_counter()
    deadline = start + time_limit
    nc = inst.num_courses
    nr = inst.num_rooms
    np = inst.periods
    ppd = inst.periods_per_day
    nd = inst.days

    est_y = sum(len(inst.available_periods[c]) * nr for c in range(nc))
    if est_y > 180_000:
        return _finalize_result(
            'milp', inst, None, 'TIMEOUT', start, None, 0,
            extra={'note': f'model_too_large_for_budget (y_vars={est_y})'},
        )

    solver = pywraplp.Solver.CreateSolver('HIGHS')
    if solver is None:
        solver = pywraplp.Solver.CreateSolver('CBC')
    if solver is None:
        return _finalize_result('milp', inst, None, 'ERROR', start, None, 0)
    solver.SuppressOutput()
    solver.SetNumThreads(1)

    x: dict[tuple[int, int], pywraplp.Variable] = {}
    y: dict[tuple[int, int, int], pywraplp.Variable] = {}

    for c in range(nc):
        if time.perf_counter() >= deadline:
            return _finalize_result('milp', inst, None, 'TIMEOUT', start, None, 0)
        for p in inst.available_periods[c]:
            xv = solver.BoolVar(f'x_{c}_{p}')
            x[(c, p)] = xv
            y_list = []
            for r in range(nr):
                yv = solver.BoolVar(f'y_{c}_{p}_{r}')
                y[(c, p, r)] = yv
                y_list.append(yv)
            solver.Add(sum(y_list) == xv)
        solver.Add(sum(x[(c, p)] for p in inst.available_periods[c]) == inst.courses[c].lectures)

    for p in range(np):
        if time.perf_counter() >= deadline:
            return _finalize_result('milp', inst, None, 'TIMEOUT', start, None, 0)
        for r in range(nr):
            terms = [y[(c, p, r)] for c in range(nc) if (c, p, r) in y]
            if len(terms) > 1:
                solver.Add(sum(terms) <= 1)

    teacher_courses: dict[str, list[int]] = {}
    for c in range(nc):
        teacher_courses.setdefault(inst.courses[c].teacher, []).append(c)
    for courses_t in teacher_courses.values():
        if len(courses_t) > 1:
            for p in range(np):
                terms = [x[(c, p)] for c in courses_t if (c, p) in x]
                if len(terms) > 1:
                    solver.Add(sum(terms) <= 1)

    objective = solver.Objective()
    objective.SetMinimization()

    # Curricula & IsolatedLectures
    for q_idx, curr in enumerate(inst.curricula):
        if time.perf_counter() >= deadline:
            return _finalize_result('milp', inst, None, 'TIMEOUT', start, None, 0)
        q_exprs: list = [None] * np
        for p in range(np):
            terms = [x[(c, p)] for c in curr.courses if (c, p) in x]
            if len(terms) > 1:
                solver.Add(sum(terms) <= 1)
            if terms:
                q_exprs[p] = sum(terms)
        for d in range(nd):
            base = d * ppd
            for t in range(ppd):
                cur_e = q_exprs[base + t]
                if cur_e is None:
                    continue
                iso = solver.NumVar(0.0, 1.0, f'iso_{q_idx}_{base+t}')
                lhs = cur_e
                if t > 0 and q_exprs[base + t - 1] is not None:
                    lhs = lhs - q_exprs[base + t - 1]
                if t + 1 < ppd and q_exprs[base + t + 1] is not None:
                    lhs = lhs - q_exprs[base + t + 1]
                solver.Add(iso >= lhs)
                objective.SetCoefficient(iso, WEIGHT_ISOLATED_LECTURES)

    # S1 RoomCapacity
    for (c, p, r), yv in y.items():
        ex = inst.courses[c].students - inst.rooms[r].capacity
        if ex > 0:
            objective.SetCoefficient(yv, WEIGHT_ROOM_CAPACITY * ex)

    # S2 MinWorkingDays & S4 RoomStability
    for c in range(nc):
        if time.perf_counter() >= deadline:
            return _finalize_result('milp', inst, None, 'TIMEOUT', start, None, 0)
        mwd = inst.courses[c].min_working_days
        if mwd > 0:
            d_vars = []
            for d in range(nd):
                base = d * ppd
                d_terms = [x[(c, p)] for p in range(base, base + ppd) if (c, p) in x]
                if d_terms:
                    dv = solver.NumVar(0.0, 1.0, f'day_{c}_{d}')
                    solver.Add(dv <= sum(d_terms))
                    d_vars.append(dv)
            short = solver.NumVar(0.0, float(mwd), f'mwd_{c}')
            solver.Add(short >= mwd - sum(d_vars))
            objective.SetCoefficient(short, WEIGHT_MIN_WORKING_DAYS)

        if inst.courses[c].lectures > 1:
            r_vars = []
            for r in range(nr):
                r_terms = [y[(c, p, r)] for p in inst.available_periods[c]]
                if r_terms:
                    rv = solver.NumVar(0.0, 1.0, f'ru_{c}_{r}')
                    for yv in r_terms:
                        solver.Add(rv >= yv)
                    r_vars.append(rv)
            stab = solver.NumVar(0.0, float(nr), f'stab_{c}')
            solver.Add(stab >= sum(r_vars) - 1)
            objective.SetCoefficient(stab, WEIGHT_ROOM_STABILITY)

    rem = deadline - time.perf_counter()
    if rem <= 0.05:
        return _finalize_result('milp', inst, None, 'TIMEOUT', start, None, 0)

    solver.SetTimeLimit(int(rem * 1000))
    status_code = solver.Solve()
    if status_code in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        assigns = [(c, p, r) for (c, p, r), yv in y.items() if yv.solution_value() > 0.5]
        status_str = 'OPTIMAL' if status_code == pywraplp.Solver.OPTIMAL else 'FEASIBLE'
        return _finalize_result(
            'milp', inst, assigns, status_str, start, None, int(solver.nodes()),
            extra={'best_bound': round(objective.BestBound(), 2)},
        )
    if status_code == pywraplp.Solver.INFEASIBLE:
        return _finalize_result('milp', inst, None, 'UNSAT', start, None, int(solver.nodes()))
    return _finalize_result('milp', inst, None, 'TIMEOUT', start, None, int(solver.nodes()))


SOLVER_REGISTRY = {
    'current_csp_hc': solve_current_csp_hc,
    'ac3_lcv_hc': solve_ac3_lcv_hc,
    'dom_wdeg_restart': solve_dom_wdeg_restart,
    'sa_lecture_kick': solve_sa_lecture_kick,
    'tabu_search': solve_tabu_search,
    'lns': solve_lns,
    'cp_sat': solve_cp_sat,
    'milp': solve_milp,
}


def run_solver(solver_name: str, inst: CBCTTInstance, time_limit: float, seed: int = 42) -> dict:
    if solver_name not in SOLVER_REGISTRY:
        raise ValueError(f'Unknown solver: {solver_name}. Available: {list(SOLVER_REGISTRY)}')
    return SOLVER_REGISTRY[solver_name](inst, time_limit, seed=seed)
