"""Head-to-head benchmark on BTL-IT3160's own 73 fresh datasets (feasibility + quality).

Compares:
  1. Current project core: enhanced CSP (MRV+Degree+FC) + Hill Climbing (improve_schedule)
  2. Upgraded feasibility (dom/wdeg + LCV + FC + Restarts) + Hill Climbing
  3. Upgraded feasibility + Biased Simulated Annealing (LectureKick-inspired)
  4. Upgraded feasibility + Large Neighborhood Search (LNS: Destroy & MRV Cost Repair)
"""
from __future__ import annotations

import csv
import json
import math
import random
import statistics
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / 'du_an_xep_thoi_khoa_bieu'
sys.path.insert(0, str(APP_DIR))

from timetable_ai.core import (  # noqa: E402
    Problem,
    Session,
    Slot,
    conflict,
    domain,
    improve_schedule,
    load_directory,
    overlap,
    score,
    solve,
    validate_schedule,
)


def _luby(i: int) -> int:
    k = 1
    while (1 << k) - 1 < i:
        k += 1
    if i == (1 << k) - 1:
        return 1 << (k - 1)
    return _luby(i - (1 << (k - 1)) + 1)


def solve_dom_wdeg_lcv(problem: Problem, time_limit: float = 1.0, seed: int = 42) -> dict:
    """Complete-capable CSP with dom/wdeg + LCV + Forward Checking + Luby Restarts."""
    start = time.perf_counter()
    deadline = start + time_limit
    rng = random.Random(seed)
    sessions = {s.session_id: s for s in problem.sessions}
    ids = list(sessions)
    id_to_idx = {sid: i for i, sid in enumerate(ids)}
    n = len(ids)

    try:
        init_domains = [domain(problem, sessions[sid], deadline) for sid in ids]
    except TimeoutError:
        return {'status': 'TIMEOUT', 'assignment': None, 'elapsed_seconds': time.perf_counter() - start}

    if any(not d for d in init_domains):
        return {'status': 'UNSAT', 'assignment': None, 'elapsed_seconds': time.perf_counter() - start}

    possible_rooms = [{sl.room_id for sl in d} for d in init_domains]
    neighbors: list[list[int]] = [[] for _ in range(n)]
    for i in range(n):
        si = sessions[ids[i]]
        for j in range(n):
            if i == j:
                continue
            sj = sessions[ids[j]]
            if si.teacher_id == sj.teacher_id or si.group_id == sj.group_id or (possible_rooms[i] & possible_rooms[j]):
                neighbors[i].append(j)

    # Precompute fast conflict check via integer keys? Sessions are <= 100 so direct conflict() with pre-filtered neighbor domains is fast.
    wdeg: dict[tuple[int, int], float] = {}
    sess_list = [sessions[sid] for sid in ids]

    def edge(a: int, b: int) -> tuple[int, int]:
        return (a, b) if a < b else (b, a)

    class _Restart(Exception):
        pass

    restart_idx = 0
    nodes = 0
    while True:
        restart_idx += 1
        bt_limit = 40 * _luby(restart_idx)
        backtracks = 0
        domains = [list(d) for d in init_domains]
        assignment: list[Slot | None] = [None] * n
        unassigned = set(range(n))

        def _search() -> bool:
            nonlocal nodes, backtracks
            if time.perf_counter() >= deadline:
                raise TimeoutError
            if not unassigned:
                return True
            # Pick variable by dom/wdeg
            best_v = -1
            best_key = None
            for v in unassigned:
                dlen = len(domains[v])
                if dlen == 0:
                    return False
                wd = 1.0
                for u in neighbors[v]:
                    if u in unassigned:
                        wd += wdeg.get(edge(v, u), 1.0)
                key = (dlen / wd, dlen, v)
                if best_key is None or key < best_key:
                    best_key = key
                    best_v = v

            sv = sess_list[best_v]
            cand_slots = list(domains[best_v])
            if restart_idx > 1 and len(cand_slots) > 1:
                # LCV with mild randomized tie-breaking on restarts
                cand_slots.sort(key=lambda sl: (
                    sum(1 for u in neighbors[best_v] if u in unassigned and any(conflict(sv, sl, sess_list[u], osl) for osl in domains[u][:12])),
                    rng.random(),
                ))
            else:
                # LCV: count eliminated values in unassigned neighbors (sampled if huge)
                cand_slots.sort(key=lambda sl: (
                    sum(1 for u in neighbors[best_v] if u in unassigned for osl in domains[u] if conflict(sv, sl, sess_list[u], osl)),
                ))

            unassigned.remove(best_v)
            for sl in cand_slots:
                if time.perf_counter() >= deadline:
                    unassigned.add(best_v)
                    raise TimeoutError
                nodes += 1
                assignment[best_v] = sl
                saved: list[tuple[int, list[Slot]]] = []
                viable = True
                wipeout_u = -1
                for u in neighbors[best_v]:
                    if u not in unassigned:
                        continue
                    old_d = domains[u]
                    su = sess_list[u]
                    new_d = [osl for osl in old_d if not conflict(sv, sl, su, osl)]
                    if len(new_d) != len(old_d):
                        saved.append((u, old_d))
                        domains[u] = new_d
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
                    e = edge(best_v, wipeout_u)
                    wdeg[e] = wdeg.get(e, 1.0) + 1.0
            unassigned.add(best_v)
            backtracks += 1
            if backtracks >= bt_limit:
                raise _Restart
            return False

        try:
            found = _search()
            if found:
                res_map = {ids[i]: assignment[i] for i in range(n)}
                return {'status': 'FEASIBLE', 'assignment': res_map, 'elapsed_seconds': time.perf_counter() - start, 'nodes': nodes}
            # Finished full tree without restarting -> proven UNSAT!
            return {'status': 'UNSAT', 'assignment': None, 'elapsed_seconds': time.perf_counter() - start, 'nodes': nodes}
        except _Restart:
            if time.perf_counter() >= deadline:
                return {'status': 'TIMEOUT', 'assignment': None, 'elapsed_seconds': time.perf_counter() - start, 'nodes': nodes}
            continue
        except TimeoutError:
            return {'status': 'TIMEOUT', 'assignment': None, 'elapsed_seconds': time.perf_counter() - start, 'nodes': nodes}


def _fast_score_project(problem: Problem, assignment: dict[str, Slot]) -> float:
    late = gaps = pref = 0
    late_set = problem.late_periods
    ppd = problem.periods_per_day
    group_periods: dict[tuple[str, str], list[int]] = {}
    for s in problem.sessions:
        slot = assignment[s.session_id]
        for p in range(slot.period, slot.period + s.duration):
            late += (p > ppd - 2 if late_set is None else p in late_set)
            group_periods.setdefault((s.group_id, slot.day), []).append(p)
            pref += problem.preferences.get((s.teacher_id, slot.day, p), 0)
    for occ in group_periods.values():
        occ_set = set(occ)
        gaps += max(occ_set) - min(occ_set) + 1 - len(occ_set)
    w = problem.weights
    return w.get('late_periods', 1.0) * late + w.get('student_gaps', 1.0) * gaps + w.get('preference_penalty', 1.0) * pref


def _is_slot_valid_against(sessions_by_id, assignment, sid, slot, ignore_sids=()) -> bool:
    s = sessions_by_id[sid]
    for other_id, other_slot in assignment.items():
        if other_id == sid or other_id in ignore_sids:
            continue
        if conflict(s, slot, sessions_by_id[other_id], other_slot):
            return False
    return True


def improve_sa_project(problem: Problem, assignment: dict[str, Slot], time_limit: float = 1.0, seed: int = 42) -> dict:
    """Simulated Annealing with Move/Swap/Kick neighborhood on Project Problem."""
    rng = random.Random(seed)
    start = time.perf_counter()
    deadline = start + time_limit
    sessions_by_id = {s.session_id: s for s in problem.sessions}
    domains = {s.session_id: domain(problem, s, deadline) for s in problem.sessions}
    movable = [s.session_id for s in problem.sessions if s.session_id not in problem.locked_sessions and len(domains[s.session_id]) > 1]

    cur = dict(assignment)
    cur_cost = _fast_score_project(problem, cur)
    best = dict(cur)
    best_cost = cur_cost
    if not movable or time_limit <= 0:
        return {'assignment': best, 'before': score(problem, assignment), 'after': score(problem, best), 'moves': 0}

    t0 = max(3.0, cur_cost * 0.25)
    tf = 0.05
    log_r = math.log(tf / t0)
    moves = 0

    while time.perf_counter() < deadline:
        prog = min(1.0, (time.perf_counter() - start) / max(1e-6, time_limit))
        temp = t0 * math.exp(log_r * prog)
        for _ in range(32):
            sid = rng.choice(movable)
            old_slot = cur[sid]
            cand_slot = rng.choice(domains[sid])
            if cand_slot == old_slot:
                continue
            s = sessions_by_id[sid]
            # Find conflicting sessions at cand_slot
            clashes = [oid for oid, osl in cur.items() if oid != sid and conflict(s, cand_slot, sessions_by_id[oid], osl)]
            if not clashes:
                cur[sid] = cand_slot
                new_cost = _fast_score_project(problem, cur)
                delta = new_cost - cur_cost
                if delta <= 0 or rng.random() < math.exp(-delta / max(1e-9, temp)):
                    cur_cost = new_cost
                    moves += 1
                    if cur_cost < best_cost:
                        best_cost = cur_cost
                        best = dict(cur)
                else:
                    cur[sid] = old_slot
            elif len(clashes) == 1:
                oid = clashes[0]
                if oid in problem.locked_sessions:
                    continue
                other_old = cur[oid]
                # Try swap first, else kick
                if (
                    old_slot in domains[oid]
                    and not conflict(s, cand_slot, sessions_by_id[oid], old_slot)
                    and _is_slot_valid_against(sessions_by_id, cur, oid, old_slot, ignore_sids=(sid,))
                ):
                    cur[sid] = cand_slot
                    cur[oid] = old_slot
                    new_cost = _fast_score_project(problem, cur)
                    delta = new_cost - cur_cost
                    if delta <= 0 or rng.random() < math.exp(-delta / max(1e-9, temp)):
                        cur_cost = new_cost
                        moves += 1
                        if cur_cost < best_cost:
                            best_cost = cur_cost
                            best = dict(cur)
                    else:
                        cur[sid] = old_slot
                        cur[oid] = other_old
                else:
                    # Try a random kick destination for oid
                    k_slot = rng.choice(domains[oid])
                    if k_slot != other_old and not conflict(s, cand_slot, sessions_by_id[oid], k_slot) and _is_slot_valid_against(sessions_by_id, cur, oid, k_slot, ignore_sids=(sid,)):
                        cur[sid] = cand_slot
                        cur[oid] = k_slot
                        new_cost = _fast_score_project(problem, cur)
                        delta = new_cost - cur_cost
                        if delta <= 0 or rng.random() < math.exp(-delta / max(1e-9, temp)):
                            cur_cost = new_cost
                            moves += 1
                            if cur_cost < best_cost:
                                best_cost = cur_cost
                                best = dict(cur)
                        else:
                            cur[sid] = old_slot
                            cur[oid] = other_old
    return {'assignment': best, 'before': score(problem, assignment), 'after': score(problem, best), 'moves': moves}


def improve_lns_project(problem: Problem, assignment: dict[str, Slot], time_limit: float = 1.0, seed: int = 42) -> dict:
    """Large Neighborhood Search (Destroy & MRV Cost-Guided Repair) on Project Problem."""
    rng = random.Random(seed)
    start = time.perf_counter()
    deadline = start + time_limit
    sessions_by_id = {s.session_id: s for s in problem.sessions}
    domains = {s.session_id: domain(problem, s, deadline) for s in problem.sessions}
    movable = [s.session_id for s in problem.sessions if s.session_id not in problem.locked_sessions and len(domains[s.session_id]) > 1]

    cur = dict(assignment)
    cur_cost = _fast_score_project(problem, cur)
    best = dict(cur)
    best_cost = cur_cost
    if not movable or time_limit <= 0:
        return {'assignment': best, 'before': score(problem, assignment), 'after': score(problem, best), 'moves': 0}

    t0 = max(2.0, cur_cost * 0.2)
    tf = 0.05
    log_r = math.log(tf / t0)
    moves = 0

    while time.perf_counter() < deadline:
        prog = min(1.0, (time.perf_counter() - start) / max(1e-6, time_limit))
        temp = t0 * math.exp(log_r * prog)

        max_k = min(len(movable), max(2, min(8, len(movable) // 2 + 1)))
        k = rng.randint(min(2, max_k), max_k)
        # Destroy: mix of penalty-contributing sessions and related group/day sessions
        if rng.random() < 0.5:
            seed_sid = rng.choice(movable)
            seed_s = sessions_by_id[seed_sid]
            related = [
                sid for sid in movable
                if sid == seed_sid
                or sessions_by_id[sid].group_id == seed_s.group_id
                or sessions_by_id[sid].teacher_id == seed_s.teacher_id
                or cur[sid].day == cur[seed_sid].day
            ]
            rng.shuffle(related)
            destroyed = related[:k]
        else:
            destroyed = rng.sample(movable, k)

        backup = {sid: cur[sid] for sid in destroyed}
        partial = {sid: sl for sid, sl in cur.items() if sid not in backup}

        # Repair: MRV + cost-guided greedy placement
        pending = list(destroyed)
        ok = True
        while pending:
            if time.perf_counter() >= deadline:
                ok = False
                break
            # Compute viable slots for each pending session
            best_sid = None
            best_viable = None
            for sid in pending:
                s = sessions_by_id[sid]
                viable = [sl for sl in domains[sid] if all(not conflict(s, sl, sessions_by_id[o], osl) for o, osl in partial.items())]
                if not viable:
                    ok = False
                    break
                if best_viable is None or len(viable) < len(best_viable):
                    best_viable = viable
                    best_sid = sid
            if not ok or best_sid is None:
                ok = False
                break
            pending.remove(best_sid)
            # Pick best slot by immediate partial objective (late + pref + group gap proxy)
            s = sessions_by_id[best_sid]
            best_sl = None
            best_val = float('inf')
            late_set = problem.late_periods
            ppd = problem.periods_per_day
            w_late = problem.weights.get('late_periods', 1.0)
            w_pref = problem.weights.get('preference_penalty', 1.0)
            w_gap = problem.weights.get('student_gaps', 1.0)

            # Group existing periods per day for s.group_id
            g_by_day: dict[str, set[int]] = {}
            for oid, osl in partial.items():
                os = sessions_by_id[oid]
                if os.group_id == s.group_id:
                    g_by_day.setdefault(osl.day, set()).update(range(osl.period, osl.period + os.duration))

            for sl in best_viable:
                ps = range(sl.period, sl.period + s.duration)
                c_late = sum(p > ppd - 2 if late_set is None else p in late_set for p in ps)
                c_pref = sum(problem.preferences.get((s.teacher_id, sl.day, p), 0) for p in ps)
                occ = set(g_by_day.get(sl.day, ()))
                before_gap = (max(occ) - min(occ) + 1 - len(occ)) if occ else 0
                occ.update(ps)
                after_gap = max(occ) - min(occ) + 1 - len(occ)
                val = w_late * c_late + w_pref * c_pref + w_gap * (after_gap - before_gap)
                if val < best_val or (val == best_val and rng.random() < 0.25):
                    best_val = val
                    best_sl = sl
            partial[best_sid] = best_sl

        if ok:
            new_cost = _fast_score_project(problem, partial)
            delta = new_cost - cur_cost
            if delta <= 0 or rng.random() < math.exp(-delta / max(1e-9, temp)):
                cur = partial
                cur_cost = new_cost
                moves += 1
                if cur_cost < best_cost:
                    best_cost = cur_cost
                    best = dict(cur)
                    if best_cost == 0:
                        break

    return {'assignment': best, 'before': score(problem, assignment), 'after': score(problem, best), 'moves': moves}


def main():
    catalog_path = REPO_ROOT / 'data-collected/04-algorithm-comparison/datasets/dataset-catalog.json'
    entries = json.loads(catalog_path.read_text(encoding='utf-8'))['entries']
    fresh_entries = [e for e in entries if e['task_type'] == 'fresh']

    rows = []
    out_csv = Path(__file__).resolve().parents[1] / 'reports/project_datasets_results.csv'
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    print(f'[Project Datasets Benchmark] {len(fresh_entries)} fresh instances (1.0s solve + 0.5s optimize)', flush=True)
    for e in fresh_entries:
        inst_dir = (REPO_ROOT / 'algorithm-comparison' / e['input_path']).resolve()
        problem = load_directory(inst_dir)

        # 1. Current: enhanced + hill climbing
        r_old = solve(problem, 'enhanced', 1.0)
        old_before = r_old['score']['total'] if r_old['assignment'] else None
        old_after = None
        if r_old['assignment']:
            imp = improve_schedule(problem, r_old['assignment'], time_limit=0.5, method='hill_climbing')
            old_after = imp['after']['total']

        # 2. Integrated new core: sa_core (dom/wdeg + fast LCV + Luby Restarts) + Biased SA vs LNS
        r_new = solve(problem, 'sa_core', 1.0)
        new_before = r_new['score']['total'] if r_new['assignment'] else None
        sa_after = None
        lns_after = None
        if r_new['assignment']:
            sa_after = improve_schedule(
                problem, r_new['assignment'], time_limit=0.5, method='simulated_annealing', seed=42
            )['after']['total']
            lns_after = improve_lns_project(problem, r_new['assignment'], time_limit=0.5, seed=42)['after']['total']

        rows.append({
            'instance_id': e['instance_id'],
            'family': e['family'],
            'expected': e['expected'],
            'sessions': len(problem.sessions),
            'old_status': r_old['status'],
            'old_time': round(r_old['elapsed_seconds'], 4),
            'old_score_before': old_before if old_before is not None else '',
            'old_score_hc': old_after if old_after is not None else '',
            'new_status': r_new['status'],
            'new_time': round(r_new['elapsed_seconds'], 4),
            'new_score_before': new_before if new_before is not None else '',
            'new_score_sa': sa_after if sa_after is not None else '',
            'new_score_lns': lns_after if lns_after is not None else '',
        })

    with out_csv.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # Print summary
    exp_feas = [r for r in rows if 'FEASIBLE' in r['expected']]
    exp_unsat = [r for r in rows if 'UNSAT' in r['expected']]
    old_feas = sum(1 for r in exp_feas if r['old_status'] == 'FEASIBLE')
    new_feas = sum(1 for r in exp_feas if r['new_status'] == 'FEASIBLE')
    old_unsat = sum(1 for r in exp_unsat if r['old_status'] == 'UNSAT')
    new_unsat = sum(1 for r in exp_unsat if r['new_status'] == 'UNSAT')
    both = [r for r in exp_feas if r['old_status'] == 'FEASIBLE' and r['new_status'] == 'FEASIBLE']
    print(f'Feasible instances solved : old(enhanced)={old_feas}/{len(exp_feas)} | new(dom/wdeg+LCV+restarts)={new_feas}/{len(exp_feas)}')
    print(f'UNSAT instances proven    : old(enhanced)={old_unsat}/{len(exp_unsat)} | new(dom/wdeg+LCV+restarts)={new_unsat}/{len(exp_unsat)}')
    print(f'Common feasible ({len(both)}):')
    print(f'  old_before mean = {statistics.mean(r["old_score_before"] for r in both):.2f}')
    print(f'  old_hc     mean = {statistics.mean(r["old_score_hc"] for r in both):.2f}')
    print(f'  new_sa     mean = {statistics.mean(r["new_score_sa"] for r in both):.2f}')
    print(f'  new_lns    mean = {statistics.mean(r["new_score_lns"] for r in both):.2f}')
    lns_wins = sum(1 for r in both if r['new_score_lns'] < r['old_score_hc'])
    sa_wins = sum(1 for r in both if r['new_score_sa'] < r['old_score_hc'])
    lns_vs_sa = sum(1 for r in both if r['new_score_lns'] < r['new_score_sa'])
    sa_vs_lns = sum(1 for r in both if r['new_score_sa'] < r['new_score_lns'])
    print(f'  vs old_hc wins  : LNS={lns_wins}/{len(both)}, SA={sa_wins}/{len(both)}')
    print(f'  LNS vs SA       : LNS wins={lns_vs_sa}, SA wins={sa_vs_lns}, ties={len(both)-lns_vs_sa-sa_vs_lns}')
    print(f'Saved -> {out_csv}')


if __name__ == '__main__':
    main()
