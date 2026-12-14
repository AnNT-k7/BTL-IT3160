"""Raw-field exhaustive oracle. Deliberately imports no solver or model helpers."""
from dataclasses import dataclass
from fractions import Fraction
from itertools import product


@dataclass(frozen=True)
class Position:
    day: str
    period: int
    room_id: str


def position(value):
    if hasattr(value, 'day'):
        return Position(value.day, value.period, value.room_id)
    return Position(*value)


def rational(value):
    return Fraction(value) if isinstance(value, int) else Fraction.from_float(float(value))


class Oracle:
    def __init__(self, problem, previous=None, costs=None):
        self.p = problem
        self.sessions = list(problem.sessions)
        self.previous = None if previous is None else {k: position(v) for k, v in previous.items()}
        self.costs = costs or {'day': 3, 'period': 2, 'room': 1}
        self.domains = [tuple(v for v in self.raw_positions(s) if self.unary(s, v))
                        for s in self.sessions]
        self.zero = (0,) if previous is None else (0, 0, 0)

    def raw_positions(self, session):
        return (Position(d, t, r.room_id) for d, t, r in product(
            self.p.days, range(1, self.p.periods_per_day + 1), self.p.rooms))

    def cells(self, session, value):
        return {(value.day, t) for t in range(value.period, value.period + session.duration)}

    def unary(self, session, value):
        p = self.p
        room = next((r for r in p.rooms if r.room_id == value.room_id), None)
        if room is None or room.capacity < session.size or (session.room_type and room.room_type != session.room_type):
            return False
        if value.day not in p.days or value.period < 1 or value.period + session.duration - 1 > p.periods_per_day:
            return False
        if session.session_id in p.locked_sessions and value != position(p.locked_sessions[session.session_id]):
            return False
        for day, t in self.cells(session, value):
            if not p.availability.get((session.teacher_id, day, t), False):
                return False
            if (value.room_id, day, t) in p.room_unavailability:
                return False
        return True

    def valid_prefix(self, slots):
        seen = set()
        if len(slots) > len(self.sessions):
            return False
        for session, raw in zip(self.sessions, slots):
            value = position(raw)
            if not self.unary(session, value):
                return False
            for day, t in self.cells(session, value):
                for kind, resource in [('room', value.room_id), ('teacher', session.teacher_id), ('group', session.group_id)]:
                    key = (kind, resource, day, t)
                    if key in seen:
                        return False
                    seen.add(key)
        return True

    def valid(self, assignment):
        ids = [s.session_id for s in self.sessions]
        return set(assignment) == set(ids) and self.valid_prefix([assignment[sid] for sid in ids])

    def utility_parts(self, slots):
        late = pref = 0
        groups = {}
        p = self.p
        for session, raw in zip(self.sessions, slots):
            value = position(raw)
            for day, t in self.cells(session, value):
                late += t > p.periods_per_day - 2 if p.late_periods is None else t in p.late_periods
                pref += p.preferences.get((session.teacher_id, day, t), 0)
                groups.setdefault((session.group_id, day), set()).add(t)
        # Explicit absent cells between first and last occupied periods.
        gaps = sum(sum(t not in cells for t in range(min(cells), max(cells) + 1)) for cells in groups.values())
        return late, pref, gaps

    def cost(self, slots, final=False):
        late, pref, gaps = self.utility_parts(slots)
        w = self.p.weights
        utility = rational(w.get('late_periods', 1)) * late + rational(w.get('preference_penalty', 1)) * pref
        if final:
            utility += rational(w.get('student_gaps', 1)) * gaps
        if self.previous is None:
            return (utility,)
        moved = 0
        change = Fraction(0)
        for session, raw in zip(self.sessions, slots):
            old = self.previous.get(session.session_id)
            new = position(raw)
            if old is not None:
                moved += old != new
                change += sum(rational(self.costs[k]) * (getattr(old, attr) != getattr(new, attr))
                              for k, attr in [('day', 'day'), ('period', 'period'), ('room', 'room_id')])
        return moved, change, utility

    def completions(self, prefix=()):
        prefix = tuple(map(position, prefix))
        if not self.valid_prefix(prefix):
            return
        # Full Cartesian enumeration followed by independent cell validation.
        for suffix in product(*self.domains[len(prefix):]):
            slots = prefix + suffix
            if self.valid_prefix(slots):
                yield slots

    def optimum(self, prefix=()):
        values = [self.cost(slots, final=True) for slots in self.completions(prefix)]
        return min(values) if values else None

    def residual(self, prefix):
        best = self.optimum(prefix)
        if best is None:
            return None
        paid = self.cost(prefix, final=len(prefix) == len(self.sessions))
        return tuple(a - b for a, b in zip(best, paid))
