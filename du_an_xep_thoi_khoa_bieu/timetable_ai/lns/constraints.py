"""User-selectable constraints for the LNS core, plus non-incremental reference checks.

Hard options remove values from a session's domain (time windows, rooms, pins) or
limit a student group's week (periods per day, school days, idle periods). Soft
options add weighted penalty terms on top of the dataset objective computed by
``core.score``. Every option is off by default, so ``Constraints()`` reproduces the
dataset's own problem exactly.

``violations`` and ``evaluate`` are deliberately written without the incremental
state used by the search: tests compare the two to catch bookkeeping errors.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, fields

from ..core import Problem, Session, Slot, domain, scheduled_problem, score, validate_schedule

HALVES = ('morning', 'afternoon')
HALF_LABEL = {'morning': 'sáng', 'afternoon': 'chiều'}

# Option name -> Vietnamese label used in explanations and the UI.
HARD_LABELS = {
    'blocked_halves': 'nghỉ buổi',
    'earliest_period': 'không học trước tiết',
    'latest_period': 'không học sau tiết',
    'max_periods_per_day': 'tối đa tiết/ngày',
    'max_days': 'tối đa số ngày học',
    'max_gaps_per_day': 'tối đa tiết trống/ngày',
    'excluded_rooms': 'loại phòng',
    'teacher_days_off': 'ngày nghỉ của giảng viên',
    'pinned': 'ghim buổi học',
}
SOFT_KEYS = ('w_days', 'w_room_changes', 'w_early', 'w_teacher_days', 'w_preferred_rooms')
WEIGHT_MAX = 1000.0


@dataclass
class Constraints:
    # ---- hard (None / empty = off)
    blocked_halves: tuple[tuple[str, str], ...] = ()     # (day, 'morning' | 'afternoon')
    morning_periods: int | None = None                   # periods 1..m are morning; default ceil(P/2)
    earliest_period: int | None = None                   # no session starts before this period
    latest_period: int | None = None                     # no session ends after this period
    max_periods_per_day: int | None = None               # per student group and day
    max_days: int | None = None                          # school days per student group
    max_gaps_per_day: int | None = None                  # idle periods per student group and day
    excluded_rooms: tuple[str, ...] = ()
    teacher_days_off: tuple[tuple[str, str], ...] = ()   # (teacher_id, day)
    pinned: dict = field(default_factory=dict)           # session_id -> Slot
    # ---- soft weights (0 = off), added to the dataset objective
    w_days: float = 0.0              # number of school days per student group
    w_room_changes: float = 0.0      # room changes between consecutive sessions of a group in a day
    w_early: float = 0.0             # periods taught at or before ``early_until``
    early_until: int = 0
    w_teacher_days: float = 0.0      # teaching days per teacher
    w_preferred_rooms: float = 0.0   # sessions outside the preferred rooms / buildings
    preferred_rooms: tuple[str, ...] = ()  # room ids or id prefixes (e.g. building "D3-")

    # ------------------------------------------------------------ validation
    def validated(self, problem: Problem) -> 'Constraints':
        """Check references and ranges against ``problem``; raise ValueError (Vietnamese)."""
        days, periods = set(problem.days), problem.periods_per_day
        rooms = {r.room_id for r in problem.rooms}
        teachers = {s.teacher_id for s in problem.sessions}
        sessions = {s.session_id: s for s in problem.sessions}

        def bad(message):
            raise ValueError(message)

        def integer(name, value, low, high):
            if value is None:
                return
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                bad(f'{name}: cần số nguyên trong khoảng {low}-{high}')

        for day, half in self.blocked_halves:
            if day not in days or half not in HALVES:
                bad(f'blocked_halves: không có ngày "{day}" hoặc buổi "{half}"')
        integer('morning_periods', self.morning_periods, 1, max(1, periods - 1))
        integer('earliest_period', self.earliest_period, 1, periods)
        integer('latest_period', self.latest_period, 1, periods)
        if self.earliest_period and self.latest_period and self.earliest_period > self.latest_period:
            bad('earliest_period phải nhỏ hơn hoặc bằng latest_period')
        integer('max_periods_per_day', self.max_periods_per_day, 1, periods)
        integer('max_days', self.max_days, 1, len(problem.days))
        integer('max_gaps_per_day', self.max_gaps_per_day, 0, periods)
        integer('early_until', self.early_until, 0, periods)
        for room in self.excluded_rooms:
            if room not in rooms:
                bad(f'excluded_rooms: không có phòng "{room}"')
        for teacher, day in self.teacher_days_off:
            if teacher not in teachers or day not in days:
                bad(f'teacher_days_off: không có giảng viên "{teacher}" hoặc ngày "{day}"')
        for sid, slot in self.pinned.items():
            if sid not in sessions:
                bad(f'pinned: không có buổi "{sid}"')
            if (not isinstance(slot, Slot) or slot.day not in days or slot.room_id not in rooms
                    or not isinstance(slot.period, int) or isinstance(slot.period, bool)
                    or not 1 <= slot.period <= periods - sessions[sid].duration + 1):
                bad(f'pinned: vị trí không hợp lệ cho buổi "{sid}"')
        for key in SOFT_KEYS:
            value = getattr(self, key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
                    or not 0 <= value <= WEIGHT_MAX:
                bad(f'{key}: trọng số phải trong khoảng 0-{WEIGHT_MAX:g}')
        for prefix in self.preferred_rooms:
            # text prefixes on original data; integer room IDs once encoded (encoding.Catalog)
            if isinstance(prefix, bool) or not (isinstance(prefix, int) or (isinstance(prefix, str) and prefix)):
                bad('preferred_rooms: cần mã phòng hoặc tiền tố khác rỗng')
        return self

    @classmethod
    def from_dict(cls, data: dict | None, problem: Problem) -> 'Constraints':
        """Build from plain JSON-like data (as the web API sends it) and validate."""
        data = dict(data or {})
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(f'Ràng buộc không được hỗ trợ: {", ".join(unknown)}')
        try:
            if 'blocked_halves' in data:
                data['blocked_halves'] = tuple((str(d), str(h)) for d, h in data['blocked_halves'])
            if 'teacher_days_off' in data:
                data['teacher_days_off'] = tuple((str(t), str(d)) for t, d in data['teacher_days_off'])
            for key in ('excluded_rooms', 'preferred_rooms'):
                if key in data:
                    data[key] = tuple(str(v) for v in data[key])
            if 'pinned' in data:
                pinned = {}
                for sid, value in dict(data['pinned']).items():
                    if isinstance(value, Slot):
                        pinned[str(sid)] = value
                    elif isinstance(value, dict):
                        pinned[str(sid)] = Slot(value['day'], value['start_period'], value['room_id'])
                    else:
                        day, period, room = value
                        pinned[str(sid)] = Slot(day, period, room)
                data['pinned'] = pinned
        except (TypeError, ValueError, KeyError) as exc:
            raise ValueError(f'Ràng buộc sai định dạng: {exc}') from None
        return cls(**data).validated(problem)

    def to_dict(self) -> dict:
        out = {}
        for f in fields(self):
            value = getattr(self, f.name)
            if f.name == 'pinned':
                value = {sid: {'day': s.day, 'start_period': s.period, 'room_id': s.room_id}
                         for sid, s in sorted(value.items())}
            elif isinstance(value, tuple):
                value = [list(v) if isinstance(v, tuple) else v for v in value]
            out[f.name] = value
        return out

    # ------------------------------------------------------------ helpers
    def morning_limit(self, problem: Problem) -> int:
        return self.morning_periods or math.ceil(problem.periods_per_day / 2)

    def enabled_hard(self) -> list[str]:
        """Names of hard options that are switched on."""
        return [name for name in HARD_LABELS if getattr(self, name) not in (None, (), {})]

    def without(self, name: str) -> 'Constraints':
        """Copy with one hard option switched off (for conflict probing)."""
        empty = {'pinned': {}, 'blocked_halves': (), 'excluded_rooms': (), 'teacher_days_off': ()}
        values = {f.name: getattr(self, f.name) for f in fields(self)}
        values[name] = empty.get(name)
        return Constraints(**values)


# ---------------------------------------------------------------- shared definitions

def student_groups(problem: Problem, session: Session) -> tuple[str, ...]:
    """Student groups a session belongs to: its group in CSV data, its curricula in CB-CTT."""
    if problem.formulation == 'ud2':
        return tuple(session.curriculum_ids)
    return (session.group_id,)


def slot_rejection(problem: Problem, cons: Constraints, session: Session, slot: Slot) -> str | None:
    """Name of the first user hard option that forbids ``slot`` for ``session`` (None if allowed)."""
    first, last = slot.period, slot.period + session.duration - 1
    if session.session_id in cons.pinned and cons.pinned[session.session_id] != slot:
        return 'pinned'
    if cons.earliest_period and first < cons.earliest_period:
        return 'earliest_period'
    if cons.latest_period and last > cons.latest_period:
        return 'latest_period'
    if cons.blocked_halves:
        morning = cons.morning_limit(problem)
        for period in range(first, last + 1):
            half = 'morning' if period <= morning else 'afternoon'
            if (slot.day, half) in cons.blocked_halves:
                return 'blocked_halves'
    if slot.room_id in cons.excluded_rooms:
        return 'excluded_rooms'
    if (session.teacher_id, slot.day) in cons.teacher_days_off:
        return 'teacher_days_off'
    return None


def filtered_domain(problem: Problem, cons: Constraints, session: Session, base=None) -> list[Slot]:
    values = domain(problem, session) if base is None else base
    return [slot for slot in values if slot_rejection(problem, cons, session, slot) is None]


def is_preferred_room(cons: Constraints, room_id: str) -> bool:
    if isinstance(room_id, str):
        return any(room_id == p or (isinstance(p, str) and room_id.startswith(p)) for p in cons.preferred_rooms)
    return room_id in cons.preferred_rooms  # encoded: prefixes were resolved to room IDs


def _group_days(problem, assignment):
    """{(group, day): [(start, duration, room_id, session_id)]} and {group: set(days)}."""
    per_day, days = {}, {}
    for s in problem.sessions:
        slot = assignment[s.session_id]
        for group in student_groups(problem, s):
            per_day.setdefault((group, slot.day), []).append((slot.period, s.duration, slot.room_id, s.session_id))
            days.setdefault(group, set()).add(slot.day)
    return per_day, days


def _occupied(members):
    return {p for start, duration, _, _ in members for p in range(start, start + duration)}


def gaps_of(members) -> int:
    periods = _occupied(members)
    return max(periods) - min(periods) + 1 - len(periods) if periods else 0


def room_changes_of(members) -> int:
    ordered = sorted(members)
    return sum(a[2] != b[2] for a, b in zip(ordered, ordered[1:]))


# ---------------------------------------------------------------- reference checks

def violations(problem: Problem, cons: Constraints, assignment: dict) -> list[str]:
    """Every hard-constraint violation: dataset rules (``validate_schedule``) plus user options."""
    errors = list(validate_schedule(problem, assignment))
    if errors:
        return errors
    problem = scheduled_problem(problem, assignment)
    for s in problem.sessions:
        reason = slot_rejection(problem, cons, s, assignment[s.session_id])
        if reason:
            errors.append(f'{reason}:{s.session_id}')
    per_day, days = _group_days(problem, assignment)
    for (group, day), members in sorted(per_day.items()):
        if cons.max_periods_per_day is not None and len(_occupied(members)) > cons.max_periods_per_day:
            errors.append(f'max_periods_per_day:{group}:{day}')
        if cons.max_gaps_per_day is not None and gaps_of(members) > cons.max_gaps_per_day:
            errors.append(f'max_gaps_per_day:{group}:{day}')
    if cons.max_days is not None:
        for group, used in sorted(days.items()):
            if len(used) > cons.max_days:
                errors.append(f'max_days:{group}')
    return errors


def evaluate(problem: Problem, cons: Constraints, assignment: dict) -> dict:
    """Objective of a valid schedule: dataset parts (``core.score``) plus weighted user parts."""
    base = score(problem, assignment)
    problem = scheduled_problem(problem, assignment)
    per_day, days = _group_days(problem, assignment)
    teacher_days = {}
    early = preferred = 0
    for s in problem.sessions:
        slot = assignment[s.session_id]
        teacher_days.setdefault(s.teacher_id, set()).add(slot.day)
        early += sum(p <= cons.early_until for p in range(slot.period, slot.period + s.duration))
        preferred += bool(cons.preferred_rooms) and not is_preferred_room(cons, slot.room_id)
    extra = {
        'school_days': sum(len(v) for v in days.values()),
        'room_changes': sum(room_changes_of(m) for m in per_day.values()),
        'early_periods': early,
        'teacher_days': sum(len(v) for v in teacher_days.values()),
        'outside_preferred_rooms': preferred,
    }
    weights = {'school_days': cons.w_days, 'room_changes': cons.w_room_changes, 'early_periods': cons.w_early,
               'teacher_days': cons.w_teacher_days, 'outside_preferred_rooms': cons.w_preferred_rooms}
    base_total = base.pop('total')
    total = base_total + sum(weights[k] * v for k, v in extra.items())
    return {**base, **extra, 'dataset_total': base_total, 'total': total}


def schedule_stats(problem: Problem, assignment: dict) -> dict:
    """Readable statistics shown next to each schedule."""
    problem = scheduled_problem(problem, assignment)
    per_day, days = _group_days(problem, assignment)
    groups = sorted(days)
    return {
        'groups': len(groups),
        'school_days_avg': round(sum(len(days[g]) for g in groups) / len(groups), 2) if groups else 0,
        'school_days_max': max((len(days[g]) for g in groups), default=0),
        'idle_periods': sum(gaps_of(m) for m in per_day.values()),
        'room_changes': sum(room_changes_of(m) for m in per_day.values()),
        'days_used': len({slot.day for slot in assignment.values()}),
    }
