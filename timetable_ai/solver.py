from __future__ import annotations

import math
import time

from .constraints import _compute_score, conflict, domain, validate_schedule
from .models import Problem, Slot


def solve(problem: Problem, solver: str = 'enhanced', time_limit: float | None = None) -> dict:
    """Solve the timetable CSP using baseline backtracking or MRV + degree + forward checking."""
    if solver not in ('baseline', 'enhanced'):
        raise ValueError('solver phải là baseline hoặc enhanced')
    limit = problem.time_limit_seconds if time_limit is None else time_limit
    if not math.isfinite(limit) or limit < 0:
        raise ValueError('time_limit phải hữu hạn và không âm')

    start = time.perf_counter()
    deadline = start + limit
    sessions = {s.session_id: s for s in problem.sessions}
    ids = list(sessions)
    order = {sid: idx for idx, sid in enumerate(ids)}
    domains: dict[str, list[Slot]] = {}
    assignment: dict[str, Slot] = {}
    metrics = {'nodes': 0, 'backtracks': 0, 'pruned': 0}
    neighbors: dict[str, set[str]] = {}

    class TimedOut(Exception):
        pass

    def search() -> bool:
        if time.perf_counter() >= deadline:
            raise TimedOut
        if len(assignment) == len(ids):
            return True
        unassigned = [sid for sid in ids if sid not in assignment]
        if solver == 'enhanced':
            unassigned_set = set(unassigned)
            sid = min(
                unassigned,
                key=lambda x: (len(domains[x]), -len(neighbors[x] & unassigned_set), order[x]),
            )
        else:
            sid = unassigned[0]

        for slot in list(domains[sid]):
            if time.perf_counter() >= deadline:
                raise TimedOut
            metrics['nodes'] += 1
            if any(conflict(sessions[sid], slot, sessions[other], other_slot) for other, other_slot in assignment.items()):
                continue
            assignment[sid] = slot
            removed: dict[str, list[Slot]] = {}
            viable = True
            if solver == 'enhanced':
                for other in unassigned:
                    if other == sid or other not in neighbors[sid]:
                        continue
                    old = domains[other]
                    new = [candidate for candidate in old if not conflict(sessions[sid], slot, sessions[other], candidate)]
                    if len(new) != len(old):
                        removed[other] = old
                        domains[other] = new
                        metrics['pruned'] += len(old) - len(new)
                    if not new:
                        viable = False
                        break
            if viable and search():
                return True
            for other, old in removed.items():
                domains[other] = old
            del assignment[sid]
        metrics['backtracks'] += 1
        return False

    try:
        domains = {sid: domain(problem, sessions[sid], deadline) for sid in ids}
        possible_rooms: dict[str, set[str]] = {}
        for sid in ids:
            if time.perf_counter() >= deadline:
                raise TimedOut
            possible_rooms[sid] = {slot.room_id for slot in domains[sid]}
        for a in ids:
            if time.perf_counter() >= deadline:
                raise TimedOut
            neighbors[a] = {
                b
                for b in ids
                if a != b
                and (
                    sessions[a].teacher_id == sessions[b].teacher_id
                    or sessions[a].group_id == sessions[b].group_id
                    or bool(possible_rooms[a] & possible_rooms[b])
                )
            }
        found = search()
        status = 'FEASIBLE' if found else 'UNSAT'
    except (TimedOut, TimeoutError):
        status = 'TIMEOUT'

    elapsed = time.perf_counter() - start
    result = {
        'status': status,
        'assignment': dict(assignment) if status == 'FEASIBLE' else None,
        'elapsed_seconds': elapsed,
        **metrics,
    }
    if status == 'FEASIBLE':
        errors = validate_schedule(problem, result['assignment'])
        if errors:
            raise RuntimeError(f'Bộ giải tạo lịch sai: {errors}')
        result['score'] = _compute_score(problem, result['assignment'])
    return result


def improve_schedule(
    problem: Problem,
    assignment: dict[str, Slot],
    time_limit: float = 2.0,
    max_passes: int = 10,
) -> dict:
    """Deterministic first-improvement local search over single-session moves and swaps."""
    if not math.isfinite(time_limit) or time_limit < 0 or max_passes < 0:
        raise ValueError('Giới hạn tối ưu không hợp lệ')
    if validate_schedule(problem, assignment):
        raise ValueError('Chỉ tối ưu lịch hợp lệ')

    current = dict(assignment)
    before = _compute_score(problem, current)
    best = before['total']
    deadline = time.perf_counter() + time_limit
    moves = 0

    try:
        domains = {s.session_id: domain(problem, s, deadline) for s in problem.sessions}
    except TimeoutError:
        return {'assignment': current, 'before': before, 'after': before, 'moves': 0}
    domain_sets = {sid: set(slots) for sid, slots in domains.items()}

    for _ in range(max_passes):
        changed = False
        for session in problem.sessions:
            if time.perf_counter() >= deadline:
                break
            sid = session.session_id
            for slot in domains[sid]:
                if time.perf_counter() >= deadline:
                    break
                if slot == current[sid]:
                    continue
                if any(
                    conflict(session, slot, other, current[other.session_id])
                    for other in problem.sessions
                    if other.session_id != sid
                ):
                    continue
                candidate = dict(current)
                candidate[sid] = slot
                cost = _compute_score(problem, candidate)['total']
                if cost < best:
                    current, best = candidate, cost
                    moves += 1
                    changed = True
                    break
            if changed:
                break

        if not changed:
            for index, a in enumerate(problem.sessions):
                if time.perf_counter() >= deadline:
                    break
                aid = a.session_id
                for b in problem.sessions[index + 1:]:
                    if time.perf_counter() >= deadline:
                        break
                    bid = b.session_id
                    first, second = current[aid], current[bid]
                    if second not in domain_sets[aid] or first not in domain_sets[bid]:
                        continue
                    if conflict(a, second, b, first):
                        continue
                    if any(
                        conflict(a, second, other, current[other.session_id])
                        or conflict(b, first, other, current[other.session_id])
                        for other in problem.sessions
                        if other.session_id not in (aid, bid)
                    ):
                        continue
                    candidate = dict(current)
                    candidate[aid] = second
                    candidate[bid] = first
                    cost = _compute_score(problem, candidate)['total']
                    if cost < best:
                        current, best = candidate, cost
                        moves += 1
                        changed = True
                        break
                if changed:
                    break

        if not changed:
            break

    errors = validate_schedule(problem, current)
    if errors:
        raise RuntimeError(f'Tối ưu tạo lịch sai: {errors}')
    return {'assignment': current, 'before': before, 'after': _compute_score(problem, current), 'moves': moves}
