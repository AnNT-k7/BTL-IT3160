"""Complete branch-and-bound repair, retaining the best verified incumbent."""
import math
import time

from .core import InputError, Slot, conflict, domain, build_domains, score, validate_schedule


DEFAULT_COSTS = {'day': 3, 'period': 2, 'room': 1}


def _check_costs(costs):
    costs = DEFAULT_COSTS if costs is None else costs
    try:
        ok = (set(costs) == {'day', 'period', 'room'}
              and all(not isinstance(v, bool) and math.isfinite(v) and v >= 0 for v in costs.values()))
    except (TypeError, AttributeError):
        ok = False
    if not ok:
        raise ValueError('Chi phí đổi phải hữu hạn, không âm và đủ day/period/room')
    return costs


def change_summary(previous, assignment, costs=None):
    """Per-session change table. A session that changes several components pays
    the sum of their costs; added/removed sessions are reported with cost 0 and are
    not counted in ``changed_sessions``."""
    costs = _check_costs(costs)
    rows = []
    for sid in sorted(previous.keys() | assignment.keys()):
        old, new = previous.get(sid), assignment.get(sid)
        changes = {key: bool(old and new and getattr(old, attr) != getattr(new, attr))
                   for key, attr in (('day', 'day'), ('period', 'period'), ('room', 'room_id'))}
        rows.append({'session_id': sid, 'before': old, 'after': new,
                     'kind': 'added' if old is None else 'removed' if new is None else 'changed' if old != new else 'unchanged',
                     **changes, 'cost': sum(costs[k] * v for k, v in changes.items())})
    return {'changed_sessions': sum(r['kind'] == 'changed' for r in rows),
            'change_cost': sum(r['cost'] for r in rows), 'rows': rows}


def _fixed_utility(problem, sessions, assignment):
    """Weighted late+preference penalty of assigned sessions: a lower bound on the
    final utility, because both terms only grow and student gaps are non-negative."""
    if problem.formulation == 'ud2':
        capacity = {r.room_id: r.capacity for r in problem.rooms}
        return sum(max(0, sessions[sid].size - capacity[slot.room_id]) for sid, slot in assignment.items())
    late = pref = 0
    for sid, slot in assignment.items():
        session = sessions[sid]
        for p in range(slot.period, slot.period + session.duration):
            late += (p > problem.periods_per_day - 2 if problem.late_periods is None else p in problem.late_periods)
            pref += problem.preferences.get((session.teacher_id, slot.day, p), 0)
    return problem.weights.get('late_periods', 1.0) * late + problem.weights.get('preference_penalty', 1.0) * pref


def repair_schedule(problem, previous, time_limit=None, costs=None):
    """Lexicographic objective (moved retained sessions, change cost, utility).

    Search is complete over the full domains, so UNSAT is a proof and ``optimal``
    is True only when the search finished with an incumbent."""
    limit = problem.time_limit_seconds if time_limit is None else time_limit
    try:
        bad_limit = isinstance(limit, bool) or not math.isfinite(limit) or limit < 0
    except TypeError:
        bad_limit = True
    if bad_limit:
        raise ValueError('time_limit phải hữu hạn và không âm')
    if not isinstance(previous, dict):
        raise InputError('Lịch cũ phải là ánh xạ session_id -> Slot')
    if any(not isinstance(sid, str) or not sid or not isinstance(slot, Slot)
           or not isinstance(slot.day, str) or not slot.day
           or type(slot.period) is not int or slot.period < 1
           or not isinstance(slot.room_id, str) or not slot.room_id
           for sid, slot in previous.items()):
        raise InputError('Lịch cũ có cấu trúc không hợp lệ')
    costs = _check_costs(costs)  # Validate costs even when no incumbent exists.
    start = time.perf_counter()
    deadline = start + limit
    sessions = {s.session_id: s for s in problem.sessions}
    best = None
    objective = None
    first_seconds = None
    attempts = accepted = backtracks = checks = pruned = bound_prunes = 0
    timed_out = False

    def evaluate(assignment):
        summary = change_summary(previous, assignment, costs)
        return (summary['changed_sessions'], summary['change_cost'], score(problem, assignment)['total'])

    # A valid old timetable is already an incumbent, including at a zero budget.
    if not validate_schedule(problem, previous):
        best, objective, first_seconds = dict(previous), evaluate(previous), 0.0
    assignment = {}
    domains = {}
    usable_old = set()  # sessions whose old position is still unary-valid
    phase_deadline = deadline

    class PhaseTimeout(Exception):
        """Budget of a local (incumbent-only) phase ran out; not a global timeout."""

    def check_time():
        now = time.perf_counter()
        if now >= deadline:
            raise TimeoutError
        if now >= phase_deadline:
            raise PhaseTimeout

    def move_cost(sid, slot):
        old = previous.get(sid)
        if old is None:
            return 0
        return (costs['day'] * (old.day != slot.day) + costs['period'] * (old.period != slot.period)
                + costs['room'] * (old.room_id != slot.room_id))

    def search():
        nonlocal best, objective, first_seconds, attempts, accepted, backtracks, checks, pruned, bound_prunes
        check_time()
        if len(assignment) == len(sessions):
            if validate_schedule(problem, assignment):
                raise RuntimeError('Repair produced invalid schedule')
            value = evaluate(assignment)
            if objective is None or value < objective:
                best, objective = dict(assignment), value
                if first_seconds is None:
                    first_seconds = time.perf_counter() - start
            return
        # Count only retained sessions: additions/removals are reported separately.
        partial = change_summary({sid: previous[sid] for sid in assignment if sid in previous}, assignment, costs)
        if objective is not None:
            moved = (partial['changed_sessions'], partial['change_cost'])
            # Change terms never decrease as sessions are added, and utility is at
            # least the fixed late/preference penalty: prune only provably no-better.
            if moved > objective[:2] or (moved == objective[:2]
                                         and _fixed_utility(problem, sessions, assignment) >= objective[2]):
                bound_prunes += 1
                return
        viable = {}
        for sid in sorted(sessions.keys() - assignment.keys()):
            check_time()
            viable[sid] = []
            for slot in domains[sid]:
                check_time()
                clash = False
                for other, pos in assignment.items():
                    checks += 1
                    if conflict(sessions[sid], slot, sessions[other], pos):
                        clash = True
                        break
                if clash:
                    pruned += 1
                else:
                    viable[sid].append(slot)
            if not viable[sid]:
                backtracks += 1
                return
        if objective is not None:
            # Look-ahead bound: a retained session whose old slot is no longer viable
            # must move and pay at least its cheapest viable move. Componentwise
            # larger tuples are lexicographically no smaller, so this is sound.
            forced = [key for key in viable if key in previous and previous[key] not in viable[key]]
            moved = (partial['changed_sessions'] + len(forced),
                     partial['change_cost'] + sum(min(move_cost(key, pos) for pos in viable[key]) for key in forced))
            if moved > objective[:2] or (moved == objective[:2]
                                         and _fixed_utility(problem, sessions, assignment) >= objective[2]):
                bound_prunes += 1
                return
        sid = min(viable, key=lambda key: (len(viable[key]), key))
        # Value order (heuristic only, never prunes): old slot first, then slots that
        # displace fewest still-valid old positions of unassigned sessions, then
        # cheapest move. This makes the first incumbents close to the old timetable.
        pending = [(sessions[o], previous[o]) for o in viable if o != sid and o in usable_old]
        values = sorted(viable[sid], key=lambda pos: (
            pos != previous.get(sid),
            sum(conflict(sessions[sid], pos, other, old) for other, old in pending),
            move_cost(sid, pos), problem.days.index(pos.day), pos.period, pos.room_id))
        for slot in values:
            check_time()
            attempts += 1
            assignment[sid] = slot
            accepted += 1
            try:
                search()
            finally:
                del assignment[sid]

    def run(fixed, phase_end):
        nonlocal phase_deadline
        phase_deadline = phase_end
        assignment.clear()
        assignment.update(fixed)
        try:
            search()
        except PhaseTimeout:
            pass
        finally:
            assignment.clear()
            phase_deadline = deadline

    try:
        domains = dict(zip(sessions, build_domains(problem, sessions.values(), deadline)))
        usable_old.update(sid for sid in sessions if previous.get(sid) in set(domains[sid]))
        # Local phases: fix a conflict-free subset of still-valid old positions and
        # search only the affected sessions, widening the region to neighbours when it
        # fails. They only supply incumbents (bounds); a local failure proves nothing.
        kept = {}
        for session in problem.sessions:
            sid = session.session_id
            if sid in usable_old and not any(conflict(session, previous[sid], sessions[o], pos) for o, pos in kept.items()):
                kept[sid] = previous[sid]
        while kept and len(kept) < len(sessions) and best is None:
            run(kept, time.perf_counter() + 0.25 * (deadline - time.perf_counter()))
            if best is not None:
                break
            released = sessions.keys() - kept.keys()
            rooms = {slot.room_id for sid in released for slot in domains[sid]}
            widened = {sid: pos for sid, pos in kept.items() if not any(
                sessions[sid].teacher_id == sessions[r].teacher_id or sessions[sid].group_id == sessions[r].group_id
                for r in released) and pos.room_id not in rooms}
            if len(widened) == len(kept):
                break
            kept = widened
        # Complete branch-and-bound over all sessions: the only phase allowed to
        # conclude UNSAT or optimality.
        run({}, deadline)
    except TimeoutError:
        timed_out = True
    elapsed = time.perf_counter() - start
    status = 'FEASIBLE' if best is not None else 'TIMEOUT' if timed_out else 'UNSAT'
    return {'status': status, 'assignment': best, 'optimal': best is not None and not timed_out,
            'timed_out': timed_out, 'objective': objective,
            'changes': change_summary(previous, best, costs) if best is not None else None,
            'score': score(problem, best) if best is not None else None,
            'elapsed_seconds': elapsed, 'first_solution_seconds': first_seconds,
            'optimization_seconds': max(0, elapsed - first_seconds) if first_seconds is not None else 0,
            'nodes': attempts, 'value_attempts': attempts, 'accepted_assignments': accepted,
            'backtracks': backtracks, 'constraint_checks': checks, 'pruned': pruned,
            'bound_prunes': bound_prunes}
