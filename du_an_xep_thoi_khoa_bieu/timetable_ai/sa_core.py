"""New core timetable algorithm: dom/wdeg + LCV CSP feasibility & Biased SA (LectureKick).

Selected based on comparative empirical benchmarks on:
1. The CB-CTT (ITC 2007 / UD2) datasets from Ceschia, Da Ros, Di Gaspero & Schaerf (2026),
   "Revisiting local search for Curriculum-Based Course Timetabling",
   Computers & Operations Research 195, 107621.
2. The 73 fresh scheduling benchmark datasets of BTL-IT3160.

Zero external dependencies (Python standard library only), sound UNSAT proofs,
and full support for all project constraints (duration 1/2, room_type,
room_unavailability, locked_sessions, late_periods, student_gaps, preference_penalty).
"""
from __future__ import annotations

import math
import random
import time

from .core import Problem, Slot, conflict, domain, score, validate_schedule


def _luby(index: int) -> int:
    """Standard Luby sequence (1, 1, 2, 1, 1, 2, 4, ...) for universal restarts."""
    k = 1
    while (1 << k) - 1 < index:
        k += 1
    if index == (1 << k) - 1:
        return 1 << (k - 1)
    return _luby(index - (1 << (k - 1)) + 1)


def _fast_total_cost(problem: Problem, assignment: dict[str, Slot]) -> float:
    """Compute weighted soft-constraint total without full hard-constraint re-scan."""
    late = 0
    gaps = 0
    pref = 0
    late_set = problem.late_periods
    ppd = problem.periods_per_day
    group_periods: dict[tuple[str, str], set[int]] = {}
    prefs = problem.preferences
    for session in problem.sessions:
        slot = assignment[session.session_id]
        day = slot.day
        teacher = session.teacher_id
        grp_set = group_periods.setdefault((session.group_id, day), set())
        for p in range(slot.period, slot.period + session.duration):
            if late_set is None:
                if p > ppd - 2:
                    late += 1
            elif p in late_set:
                late += 1
            grp_set.add(p)
            pref += prefs.get((teacher, day, p), 0)
    for occupied in group_periods.values():
        gaps += max(occupied) - min(occupied) + 1 - len(occupied)
    w = problem.weights
    return (
        w.get('late_periods', 1.0) * late
        + w.get('student_gaps', 1.0) * gaps
        + w.get('preference_penalty', 1.0) * pref
    )


def solve_dom_wdeg_lcv(
    problem: Problem,
    time_limit: float | None = None,
    *,
    seed: int = 42,
    base_restart_backtracks: int = 128,
) -> dict:
    """Conflict-directed dom/wdeg + LCV + Forward Checking + Luby Restarts CSP solver.

    Soundness: UNSAT is returned ONLY if a complete search pass exhausts the
    entire search space without triggering a restart or hitting the deadline.
    """
    limit = problem.time_limit_seconds if time_limit is None else time_limit
    if not math.isfinite(limit) or limit < 0:
        raise ValueError('time_limit phải hữu hạn và không âm')

    start = time.perf_counter()
    deadline = start + limit
    rng = random.Random(seed)

    sessions = {s.session_id: s for s in problem.sessions}
    ids = list(sessions)
    sess_list = [sessions[sid] for sid in ids]
    n = len(ids)

    metrics = {
        'nodes': 0,
        'accepted_assignments': 0,
        'constraint_checks': 0,
        'backtracks': 0,
        'pruned': 0,
        'restarts': 0,
        'trace': [],
    }

    try:
        init_domains = [domain(problem, sess_list[i], deadline) for i in range(n)]
    except TimeoutError:
        return {
            'status': 'TIMEOUT',
            'assignment': None,
            'elapsed_seconds': time.perf_counter() - start,
            'value_attempts': 0,
            'heuristics': {'dom_wdeg': True, 'lcv': True, 'forward_checking': True, 'restarts': True},
            **metrics,
        }

    for i, dom in enumerate(init_domains):
        if not dom:
            if len(metrics['trace']) < 20:
                metrics['trace'].append(f'Miền {ids[i]} rỗng ngay từ ràng buộc đơn biến')
            return {
                'status': 'UNSAT',
                'assignment': None,
                'elapsed_seconds': time.perf_counter() - start,
                'value_attempts': 0,
                'heuristics': {'dom_wdeg': True, 'lcv': True, 'forward_checking': True, 'restarts': True},
                **metrics,
            }

    possible_rooms = [{slot.room_id for slot in dom} for dom in init_domains]
    neighbors: list[list[int]] = [[] for _ in range(n)]
    for i in range(n):
        if time.perf_counter() >= deadline:
            return {
                'status': 'TIMEOUT',
                'assignment': None,
                'elapsed_seconds': time.perf_counter() - start,
                'value_attempts': 0,
                'heuristics': {'dom_wdeg': True, 'lcv': True, 'forward_checking': True, 'restarts': True},
                **metrics,
            }
        si = sess_list[i]
        for j in range(n):
            if i == j:
                continue
            sj = sess_list[j]
            if (
                si.teacher_id == sj.teacher_id
                or si.group_id == sj.group_id
                or bool(possible_rooms[i] & possible_rooms[j])
            ):
                neighbors[i].append(j)

    wdeg: dict[tuple[int, int], float] = {}

    def _edge(a: int, b: int) -> tuple[int, int]:
        return (a, b) if a < b else (b, a)

    def _checked_conflict(sa, av, sb, bv) -> bool:
        metrics['constraint_checks'] += 1
        return conflict(sa, av, sb, bv)

    class _Restart(Exception):
        pass

    class _TimedOut(Exception):
        pass

    restart_idx = 0
    final_assignment: dict[str, Slot] | None = None
    status = 'TIMEOUT'

    while True:
        restart_idx += 1
        bt_limit = base_restart_backtracks * _luby(restart_idx)
        bt_this_run = 0
        domains = [list(d) for d in init_domains]
        assignment: list[Slot | None] = [None] * n
        unassigned = set(range(n))

        def _search() -> bool:
            nonlocal bt_this_run
            if time.perf_counter() >= deadline:
                raise _TimedOut
            if not unassigned:
                return True

            # Choose variable via dom/wdeg (minimum domain size / weighted degree)
            best_v = -1
            best_key = None
            for v in unassigned:
                dlen = len(domains[v])
                if dlen == 0:
                    return False
                wd = 1.0
                for u in neighbors[v]:
                    if u in unassigned:
                        wd += wdeg.get(_edge(v, u), 1.0)
                key = (dlen / wd, dlen, v)
                if best_key is None or key < best_key:
                    best_key = key
                    best_v = v

            if len(metrics['trace']) < 20:
                metrics['trace'].append(f'Chọn {ids[best_v]} (dom/wdeg): {len(domains[best_v])} giá trị còn lại')

            sv = sess_list[best_v]
            cand_slots = list(domains[best_v])
            if len(cand_slots) > 1:
                # Fast O(sum |D_u|) LCV scoring using period & room-period frequency buckets
                tg_count: dict[tuple[str, int], int] = {}
                rm_count: dict[tuple[str, int, str], int] = {}
                for u in neighbors[best_v]:
                    if u not in unassigned:
                        continue
                    su = sess_list[u]
                    same_tg = (sv.teacher_id == su.teacher_id) or (sv.group_id == su.group_id)
                    su_dur = su.duration
                    if same_tg:
                        for osl in domains[u]:
                            d = osl.day
                            for p in range(osl.period, osl.period + su_dur):
                                key = (d, p)
                                tg_count[key] = tg_count.get(key, 0) + 1
                    else:
                        for osl in domains[u]:
                            d = osl.day
                            r = osl.room_id
                            for p in range(osl.period, osl.period + su_dur):
                                key = (d, p, r)
                                rm_count[key] = rm_count.get(key, 0) + 1

                sv_dur = sv.duration
                if restart_idx == 1:
                    cand_slots.sort(
                        key=lambda sl: sum(
                            tg_count.get((sl.day, p), 0) + rm_count.get((sl.day, p, sl.room_id), 0)
                            for p in range(sl.period, sl.period + sv_dur)
                        )
                    )
                else:
                    cand_slots.sort(
                        key=lambda sl: (
                            sum(
                                tg_count.get((sl.day, p), 0) + rm_count.get((sl.day, p, sl.room_id), 0)
                                for p in range(sl.period, sl.period + sv_dur)
                            ),
                            rng.random(),
                        )
                    )

            unassigned.remove(best_v)
            for slot in cand_slots:
                if time.perf_counter() >= deadline:
                    unassigned.add(best_v)
                    raise _TimedOut
                metrics['nodes'] += 1
                assignment[best_v] = slot
                metrics['accepted_assignments'] += 1

                saved: list[tuple[int, list[Slot]]] = []
                viable = True
                wipeout_u = -1
                for u in neighbors[best_v]:
                    if u not in unassigned:
                        continue
                    old_d = domains[u]
                    su = sess_list[u]
                    new_d = [osl for osl in old_d if not _checked_conflict(sv, slot, su, osl)]
                    if len(new_d) != len(old_d):
                        saved.append((u, old_d))
                        domains[u] = new_d
                        metrics['pruned'] += len(old_d) - len(new_d)
                        if not new_d:
                            viable = False
                            wipeout_u = u
                            break

                if viable and _search():
                    return True

                for u, old_d in saved:
                    domains[u] = old_d
                assignment[best_v] = None
                if not viable and wipeout_u != -1:
                    e = _edge(best_v, wipeout_u)
                    wdeg[e] = wdeg.get(e, 1.0) + 1.0

            unassigned.add(best_v)
            metrics['backtracks'] += 1
            bt_this_run += 1
            if bt_this_run >= bt_limit:
                raise _Restart
            return False

        try:
            if _search():
                final_assignment = {ids[i]: assignment[i] for i in range(n) if assignment[i] is not None}
                status = 'FEASIBLE'
                break
            status = 'UNSAT'
            break
        except _Restart:
            metrics['restarts'] += 1
            if time.perf_counter() >= deadline:
                status = 'TIMEOUT'
                break
            continue
        except _TimedOut:
            status = 'TIMEOUT'
            break

    elapsed = time.perf_counter() - start
    result = {
        'status': status,
        'assignment': final_assignment if status == 'FEASIBLE' else None,
        'elapsed_seconds': elapsed,
        'value_attempts': metrics['nodes'],
        'heuristics': {'dom_wdeg': True, 'lcv': True, 'forward_checking': True, 'restarts': True},
        **metrics,
    }
    if status == 'FEASIBLE' and final_assignment is not None:
        errors = validate_schedule(problem, final_assignment)
        if errors:
            raise RuntimeError(f'Bộ giải sa_core tạo lịch sai: {errors}')
        result['score'] = score(problem, final_assignment)
    return result


def simulated_annealing_improve(
    problem: Problem,
    assignment: dict[str, Slot],
    time_limit: float = 2.0,
    *,
    seed: int = 42,
    swap_bias: float = 0.803,
) -> dict:
    """Biased Simulated Annealing with LectureKick (Move / Swap / 2-step Kick) & cut-off cooling.

    Preserves 100% hard-constraint feasibility on every move, respects locked sessions,
    and never returns a schedule worse than the input schedule.
    """
    if not math.isfinite(time_limit) or time_limit < 0:
        raise ValueError('Giới hạn tối ưu không hợp lệ')
    if validate_schedule(problem, assignment):
        raise ValueError('Chỉ tối ưu lịch hợp lệ')

    before = score(problem, assignment)
    current = dict(assignment)
    cur_cost = before['total']
    best = dict(current)
    best_cost = cur_cost

    if time_limit == 0 or cur_cost == 0:
        return {'assignment': best, 'before': before, 'after': before, 'moves': 0}

    start = time.perf_counter()
    deadline = start + time_limit
    rng = random.Random(seed)

    sessions_by_id = {s.session_id: s for s in problem.sessions}
    try:
        domains = {s.session_id: domain(problem, s, deadline) for s in problem.sessions}
    except TimeoutError:
        return {'assignment': best, 'before': before, 'after': before, 'moves': 0}

    domain_sets = {sid: set(slots) for sid, slots in domains.items()}
    movable = [
        s.session_id
        for s in problem.sessions
        if s.session_id not in problem.locked_sessions and len(domains[s.session_id]) > 1
    ]
    if not movable:
        return {'assignment': best, 'before': before, 'after': before, 'moves': 0}

    # Precompute per-slot unary soft cost (late + preference) for violation-driven biasing
    late_set = problem.late_periods
    ppd = problem.periods_per_day
    w_late = problem.weights.get('late_periods', 1.0)
    w_pref = problem.weights.get('preference_penalty', 1.0)
    w_gap = problem.weights.get('student_gaps', 1.0)
    prefs = problem.preferences

    def _unary_cost(sid: str, slot: Slot) -> float:
        s = sessions_by_id[sid]
        c_late = 0
        c_pref = 0
        for p in range(slot.period, slot.period + s.duration):
            if late_set is None:
                if p > ppd - 2:
                    c_late += 1
            elif p in late_set:
                c_late += 1
            c_pref += prefs.get((s.teacher_id, slot.day, p), 0)
        return w_late * c_late + w_pref * c_pref

    # Pre-sort good unary slots per session for biased target sampling
    low_unary_slots: dict[str, list[Slot]] = {}
    for sid in movable:
        costs_s = [(_unary_cost(sid, sl), sl) for sl in domains[sid]]
        min_u = min(c for c, _ in costs_s)
        good = [sl for c, sl in costs_s if c <= min_u + 1e-9]
        low_unary_slots[sid] = good if good else domains[sid]

    def _valid_against(cur_map: dict[str, Slot], sid: str, slot: Slot, ignore_a: str, ignore_b: str = '') -> bool:
        s = sessions_by_id[sid]
        for oid, osl in cur_map.items():
            if oid == ignore_a or oid == ignore_b:
                continue
            if conflict(s, slot, sessions_by_id[oid], osl):
                return False
        return True

    moves = 0

    # Quick deterministic polish for tiny instances (e.g. exact 2-session swap)
    if len(movable) <= 6 and time.perf_counter() < deadline:
        for i, sid in enumerate(movable):
            for sl in domains[sid]:
                if sl == current[sid]:
                    continue
                if _valid_against(current, sid, sl, sid):
                    old_sl = current[sid]
                    current[sid] = sl
                    c_new = _fast_total_cost(problem, current)
                    if c_new < cur_cost:
                        cur_cost = c_new
                        moves += 1
                        if cur_cost < best_cost:
                            best_cost = cur_cost
                            best = dict(current)
                            if best_cost == 0:
                                return {'assignment': best, 'before': before, 'after': score(problem, best), 'moves': moves}
                    else:
                        current[sid] = old_sl
            for oid in movable[i + 1:]:
                s1, s2 = sessions_by_id[sid], sessions_by_id[oid]
                sl1, sl2 = current[sid], current[oid]
                if (
                    sl2 in domain_sets[sid]
                    and sl1 in domain_sets[oid]
                    and not conflict(s1, sl2, s2, sl1)
                    and _valid_against(current, sid, sl2, sid, oid)
                    and _valid_against(current, oid, sl1, sid, oid)
                ):
                    current[sid], current[oid] = sl2, sl1
                    c_new = _fast_total_cost(problem, current)
                    if c_new < cur_cost:
                        cur_cost = c_new
                        moves += 1
                        if cur_cost < best_cost:
                            best_cost = cur_cost
                            best = dict(current)
                            if best_cost == 0:
                                return {'assignment': best, 'before': before, 'after': score(problem, best), 'moves': moves}
                    else:
                        current[sid], current[oid] = sl1, sl2

    # Main Simulated Annealing loop with LectureKick neighborhood & cut-off cooling
    sa_start = time.perf_counter()
    sa_budget = max(1e-4, deadline - sa_start)
    t0 = max(3.0, cur_cost * 0.25)
    tf = 0.05
    log_ratio = math.log(tf / t0)
    temp = t0
    samples_at_t = 0
    accepted_at_t = 0
    max_samples = max(150, len(movable) * 8)
    cutoff_accepted = max(30, int(max_samples * 0.15))

    while True:
        now = time.perf_counter()
        if now >= deadline or best_cost == 0:
            break
        progress = min(1.0, (now - sa_start) / sa_budget)
        target_t = t0 * math.exp(log_ratio * progress)
        if temp > target_t * 1.15 or samples_at_t >= max_samples or accepted_at_t >= cutoff_accepted:
            temp = max(tf, min(temp * 0.95, target_t))
            samples_at_t = 0
            accepted_at_t = 0

        # Identify soft-constraint-violating sessions once per temperature batch for O(1) biased sampling
        unary_viol = [sid for sid in movable if _unary_cost(sid, current[sid]) > 0]
        gap_viol: list[str] = []
        if w_gap > 0:
            grp_days: dict[tuple[str, str], list[tuple[str, int, int]]] = {}
            for sid in movable:
                s = sessions_by_id[sid]
                sl = current[sid]
                grp_days.setdefault((s.group_id, sl.day), []).append((sid, sl.period, sl.period + s.duration - 1))
            for items in grp_days.values():
                if len(items) >= 2:
                    all_p = {p for _, lo, hi in items for p in range(lo, hi + 1)}
                    if max(all_p) - min(all_p) + 1 > len(all_p):
                        gap_viol.extend(sid for sid, _, _ in items)

        for _ in range(32):
            samples_at_t += 1
            u = rng.random()
            if u < 0.30 and unary_viol:
                sid = rng.choice(unary_viol)
                cand_slot = rng.choice(low_unary_slots[sid])
            elif u < 0.55 and gap_viol:
                sid = rng.choice(gap_viol)
                cand_slot = rng.choice(domains[sid])
            else:
                sid = rng.choice(movable)
                cand_slot = rng.choice(domains[sid])

            old_slot = current[sid]
            if cand_slot == old_slot:
                continue

            s = sessions_by_id[sid]
            clashes = [
                oid for oid, osl in current.items()
                if oid != sid and conflict(s, cand_slot, sessions_by_id[oid], osl)
            ]

            if not clashes:
                # Leg 1: Pure MoveLecture
                current[sid] = cand_slot
                new_cost = _fast_total_cost(problem, current)
                delta = new_cost - cur_cost
                if delta <= 0 or (temp > 1e-9 and rng.random() < math.exp(-delta / temp)):
                    cur_cost = new_cost
                    moves += 1
                    accepted_at_t += 1
                    if cur_cost < best_cost:
                        best_cost = cur_cost
                        best = dict(current)
                        if best_cost == 0:
                            break
                else:
                    current[sid] = old_slot
            elif len(clashes) == 1:
                oid = clashes[0]
                if oid in problem.locked_sessions:
                    continue
                other_s = sessions_by_id[oid]
                other_old = current[oid]
                want_swap = rng.random() < swap_bias
                # Leg 2a: Conditional Swap
                if (
                    want_swap
                    and old_slot in domain_sets[oid]
                    and not conflict(s, cand_slot, other_s, old_slot)
                    and _valid_against(current, oid, old_slot, sid, oid)
                ):
                    current[sid] = cand_slot
                    current[oid] = old_slot
                    new_cost = _fast_total_cost(problem, current)
                    delta = new_cost - cur_cost
                    if delta <= 0 or (temp > 1e-9 and rng.random() < math.exp(-delta / temp)):
                        cur_cost = new_cost
                        moves += 1
                        accepted_at_t += 1
                        if cur_cost < best_cost:
                            best_cost = cur_cost
                            best = dict(current)
                            if best_cost == 0:
                                break
                    else:
                        current[sid] = old_slot
                        current[oid] = other_old
                else:
                    # Leg 2b: 2-step Kick (relocate displaced session oid to a free conflict-free slot)
                    oid_dom = domains[oid]
                    if len(oid_dom) <= 1:
                        continue
                    k_slot = rng.choice(oid_dom)
                    if (
                        k_slot != other_old
                        and not conflict(s, cand_slot, other_s, k_slot)
                        and _valid_against(current, oid, k_slot, sid, oid)
                    ):
                        current[sid] = cand_slot
                        current[oid] = k_slot
                        new_cost = _fast_total_cost(problem, current)
                        delta = new_cost - cur_cost
                        if delta <= 0 or (temp > 1e-9 and rng.random() < math.exp(-delta / temp)):
                            cur_cost = new_cost
                            moves += 1
                            accepted_at_t += 1
                            if cur_cost < best_cost:
                                best_cost = cur_cost
                                best = dict(current)
                                if best_cost == 0:
                                    break
                        else:
                            current[sid] = old_slot
                            current[oid] = other_old

    after = score(problem, best)
    return {'assignment': best, 'before': before, 'after': after, 'moves': moves}
