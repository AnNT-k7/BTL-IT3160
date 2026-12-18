"""Objective model shared by the five baselines (exact arithmetic).

Objectives mirror the existing project:

* ``fresh``  : ``(utility,)`` where utility = core ``score(...)['total']`` =
  w_late*late_periods + w_gap*student_gaps + w_pref*preference_penalty.
* ``repair`` : ``(moved_sessions, change_cost, utility)`` compared
  lexicographically, exactly the tuple minimised by ``repair.repair_schedule``.
  ``moved_sessions``/``change_cost`` follow ``repair.change_summary``: only
  sessions present in both the previous timetable and the problem count; added or
  removed sessions cost 0 and are not "changed".
* ``unit``   : ``(depth,)`` — sanity-check model only (UCS == BFS order on goals);
  never reported as a timetable-quality optimum.

Edge cost of assigning session ``i`` to ``slot``:

* utility part: w_late*late(i, slot) + w_pref*pref(i, slot) — additive per session
  (both are sums over the session's own periods), never negative;
* repair part: moved = [old exists and old != slot]; change_cost =
  c_day*[day differs] + c_period*[period differs] + c_room*[room differs];
* student gaps are *not* decomposable (a later session may fill a gap), so the
  whole w_gap*gaps term is charged once on the edge that completes the timetable.
  It is >= 0, so every edge is non-negative and the path cost of a complete
  timetable equals :meth:`ObjectiveModel.evaluate` exactly.

Weights/costs are converted to ``int`` when integral, else to the exact rational
value of the loaded float (``Fraction.from_float``), so path sums are associative
and comparable without float rounding (contract decision 2026-12-03). The original
``core.score`` float total is exported separately; ``exact_str`` gives the exact
objective representation for results. ``to_float`` converts for JSON output.
"""
from __future__ import annotations

from fractions import Fraction

from . import paths  # noqa: F401
from timetable_ai.core import Problem, Slot, score  # noqa: E402
from timetable_ai.repair import DEFAULT_COSTS, change_summary  # noqa: E402

OBJECTIVE_KINDS = ('fresh', 'repair', 'unit')
COMPONENT_NAMES = {
    'fresh': ('utility',),
    'repair': ('moved_sessions', 'change_cost', 'utility'),
    'unit': ('depth',),
}


def _validated(value, name):
    if isinstance(value, bool):
        raise ValueError(f'{name}: boolean is not a numeric weight/cost')
    number = float(value)
    if number != number or number in (float('inf'), float('-inf')) or number < 0:
        raise ValueError(f'{name}: must be finite and non-negative')
    return value


def exact(value):
    """Exact number for a weight/cost: int if integral, else Fraction.from_float."""
    if isinstance(value, bool):
        raise TypeError('boolean is not a numeric weight')
    if isinstance(value, (int, Fraction)):
        return value
    number = float(value)
    if number.is_integer():
        return int(number)
    return Fraction.from_float(number)


def to_float(value):
    if value is None:
        return None
    if isinstance(value, tuple):
        return [to_float(v) for v in value]
    if isinstance(value, Fraction):
        return float(value)
    return value


def exact_str(value):
    """Exact text of an objective value/vector: '7', '3/10', or a list of those."""
    if value is None:
        return None
    if isinstance(value, tuple):
        return [exact_str(v) for v in value]
    return str(value)


def add(a: tuple, b: tuple) -> tuple:
    return tuple(x + y for x, y in zip(a, b))


def is_late(problem: Problem, period: int) -> bool:
    # Same rule as core.score (late_periods None -> last two periods).
    if problem.late_periods is None:
        return period > problem.periods_per_day - 2
    return period in problem.late_periods


class ObjectiveModel:
    def __init__(self, problem: Problem, kind: str = 'fresh', previous: dict | None = None,
                 change_costs: dict | None = None):
        if kind not in OBJECTIVE_KINDS:
            raise ValueError(f'objective kind must be one of {OBJECTIVE_KINDS}')
        if kind == 'repair' and previous is None:
            raise ValueError('repair objective needs a previous timetable')
        self.problem = problem
        self.room_capacity = {r.room_id: r.capacity for r in problem.rooms}
        self.kind = kind
        self.previous = dict(previous or {})
        costs = DEFAULT_COSTS if change_costs is None else change_costs
        if set(costs) != {'day', 'period', 'room'}:
            raise ValueError('change costs must have exactly day/period/room')
        self.raw_costs = dict(costs)
        self.costs = {k: exact(_validated(costs[k], f'change_costs.{k}')) for k in ('day', 'period', 'room')}
        weights = problem.weights
        self.w_late = exact(_validated(weights.get('late_periods', 1.0), 'weights.late_periods'))
        self.w_gap = exact(_validated(weights.get('student_gaps', 1.0), 'weights.student_gaps'))
        self.w_pref = exact(_validated(weights.get('preference_penalty', 1.0), 'weights.preference_penalty'))
        self.components = COMPONENT_NAMES[kind]
        self.zero = tuple(0 for _ in self.components)

    # ----- per-edge pieces -------------------------------------------------
    def session_utility(self, session, slot: Slot):
        if self.problem.formulation == 'ud2':
            return max(0, session.size - self.room_capacity[slot.room_id])
        late = pref = 0
        for p in range(slot.period, slot.period + session.duration):
            late += is_late(self.problem, p)
            pref += self.problem.preferences.get((session.teacher_id, slot.day, p), 0)
        return self.w_late * late + self.w_pref * pref

    def move(self, session, slot: Slot):
        old = self.previous.get(session.session_id)
        if old is None:
            return 0, 0
        cost = (self.costs['day'] * (old.day != slot.day) + self.costs['period'] * (old.period != slot.period)
                + self.costs['room'] * (old.room_id != slot.room_id))
        return int(old != slot), cost

    def edge_cost(self, session, slot: Slot, depth_after: int = 0) -> tuple:
        """Decomposable cost of assigning ``session`` to ``slot`` (gaps excluded)."""
        if self.kind == 'unit':
            return (1,)
        utility = self.session_utility(session, slot)
        if self.kind == 'fresh':
            return (utility,)
        moved, cost = self.move(session, slot)
        return (moved, cost, utility)

    def final_cost(self, sessions, slots) -> tuple:
        """Deferred, non-negative gap term charged on the completing edge."""
        if self.kind == 'unit':
            return (0,)
        if self.problem.formulation == 'ud2':
            from timetable_ai.cbctt import score_parts
            parts = score_parts(self.problem, {s.session_id: v for s, v in zip(sessions, slots)})
            term = parts['total'] - parts['room_capacity']
            return (term,) if self.kind == 'fresh' else (0, 0, term)
        gaps = student_gaps(sessions, slots)
        term = self.w_gap * gaps
        return (term,) if self.kind == 'fresh' else (0, 0, term)

    # ----- whole-schedule evaluation (path independent) ----------------------
    def evaluate(self, assignment: dict) -> tuple:
        """Objective of a complete *valid* timetable, computed from core.score parts
        and repair.change_summary, independently of any search path."""
        if self.kind == 'unit':
            return (len(assignment),)
        parts = score(self.problem, assignment)  # raises on invalid schedules
        utility = parts['total'] if self.problem.formulation == 'ud2' else (
            self.w_late * parts['late_periods'] + self.w_gap * parts['student_gaps']
            + self.w_pref * parts['preference_penalty'])
        if self.kind == 'fresh':
            return (utility,)
        summary = change_summary(self.previous, assignment, self.raw_costs)
        moved = summary['changed_sessions']
        cost = sum(self.costs['day'] * r['day'] + self.costs['period'] * r['period']
                   + self.costs['room'] * r['room'] for r in summary['rows'])
        return (moved, cost, utility)


def objective_upper_bounds(problem: Problem, change_costs: dict | None = None) -> dict:
    """Upper bounds on every intermediate/total objective component (any schedule):
    late <= sum(durations); pref <= sum(duration * max teacher preference);
    gaps <= groups * days * periods; change_cost <= (c_day+c_period+c_room) * n."""
    costs = DEFAULT_COSTS if change_costs is None else change_costs
    if problem.formulation == 'ud2':
        n = len(problem.sessions)
        capacity = min(r.capacity for r in problem.rooms)
        utility = (sum(max(0, s.size - capacity) + 2 * len(s.curriculum_ids) for s in problem.sessions)
                   + n + 5 * sum(problem.min_working_days.values()))
        return {'utility': utility, 'change_cost': sum(costs.values()) * n, 'moved_sessions': n}
    w = problem.weights
    max_pref = {}
    for (teacher, _day, _period), value in problem.preferences.items():
        max_pref[teacher] = max(max_pref.get(teacher, 0), value)
    late = sum(s.duration for s in problem.sessions)
    pref = sum(s.duration * max_pref.get(s.teacher_id, 0) for s in problem.sessions)
    gaps = len({s.group_id for s in problem.sessions}) * len(problem.days) * problem.periods_per_day
    utility = (float(w.get('late_periods', 1.0)) * late + float(w.get('preference_penalty', 1.0)) * pref
               + float(w.get('student_gaps', 1.0)) * gaps)
    change = sum(float(v) for v in costs.values()) * len(problem.sessions)
    return {'utility': utility, 'change_cost': change, 'moved_sessions': len(problem.sessions)}


def float_arithmetic_exact(problem: Problem, change_costs: dict | None = None) -> bool:
    """True when core's float arithmetic provably equals exact arithmetic: all
    weights/costs are non-negative integers and every partial/total sum is an
    integer below 2**53 (bounded by :func:`objective_upper_bounds`)."""
    costs = DEFAULT_COSTS if change_costs is None else change_costs
    values = list(problem.weights.values()) + list(costs.values())
    if any(isinstance(v, bool) or not float(v).is_integer() or float(v) < 0 for v in values):
        return False
    bounds = objective_upper_bounds(problem, change_costs)
    return all(b < 2 ** 53 for b in bounds.values())


def student_gaps(sessions, slots) -> int:
    """Gap count exactly as core.score: per (group, day) max-min+1-|occupied|."""
    occupied = {}
    for session, slot in zip(sessions, slots):
        bucket = occupied.setdefault((session.group_id, slot.day), set())
        bucket.update(range(slot.period, slot.period + session.duration))
    return sum(max(ps) - min(ps) + 1 - len(ps) for ps in occupied.values())


def objective_components(problem: Problem, assignment: dict, previous: dict | None = None,
                         change_costs: dict | None = None) -> dict:
    """Flat per-component report of a valid timetable (for the result schema)."""
    parts = score(problem, assignment)
    out = {
        'late_periods': parts['late_periods'],
        'student_gaps': parts['student_gaps'],
        'preference_penalty': parts['preference_penalty'],
        'utility_penalty': float(ObjectiveModel(problem, 'fresh').evaluate(assignment)[0]),
        'core_score_total': parts['total'],
        'moved_sessions': None, 'change_cost': None,
        'day_changes': None, 'time_changes': None, 'room_changes': None,
        'added_sessions': None, 'removed_sessions': None,
    }
    if problem.formulation == 'ud2':
        out.update({k: parts[k] for k in ('room_capacity', 'room_stability', 'min_working_days', 'isolated_lectures')})
        out['formulation'] = 'ud2'
        out.update(late_periods=None, student_gaps=None, preference_penalty=None)
    if previous is not None:
        summary = change_summary(previous, assignment, change_costs)
        rows = summary['rows']
        out.update({
            'moved_sessions': summary['changed_sessions'],
            'change_cost': float(summary['change_cost']),
            'day_changes': sum(r['day'] for r in rows),
            'time_changes': sum(r['period'] for r in rows),
            'room_changes': sum(r['room'] for r in rows),
            'added_sessions': sum(r['kind'] == 'added' for r in rows),
            'removed_sessions': sum(r['kind'] == 'removed' for r in rows),
        })
    return out
