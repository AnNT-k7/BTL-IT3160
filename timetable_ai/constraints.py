from __future__ import annotations

import time

from .models import Problem, Session, Slot


def domain(problem: Problem, session: Session, deadline: float | None = None) -> list[Slot]:
    """Build all unary-feasible `(day, period, room_id)` slots for a session."""
    values: list[Slot] = []
    for day in problem.days:
        for period in range(1, problem.periods_per_day - session.duration + 2):
            for room in problem.rooms:
                if deadline is not None and time.perf_counter() >= deadline:
                    raise TimeoutError('Hết thời gian khi tạo miền giá trị')
                if (
                    room.capacity >= session.size
                    and (not session.room_type or room.room_type == session.room_type)
                    and all(
                        problem.availability.get((session.teacher_id, day, p), False)
                        for p in range(period, period + session.duration)
                    )
                ):
                    values.append(Slot(day, period, room.room_id))
    return values


def overlap(a: Session, av: Slot, b: Session, bv: Slot) -> bool:
    """Return True if two placed sessions overlap in day and period range."""
    return av.day == bv.day and av.period < bv.period + b.duration and bv.period < av.period + a.duration


def conflict(a: Session, av: Slot, b: Session, bv: Slot) -> bool:
    """Return True if two placed sessions violate a binary room, teacher, or group constraint."""
    return overlap(a, av, b, bv) and (
        av.room_id == bv.room_id or a.teacher_id == b.teacher_id or a.group_id == b.group_id
    )


def validate_schedule(problem: Problem, assignment: dict[str, Slot]) -> list[str]:
    """Independently check completeness, unary constraints, and pairwise conflicts."""
    errors: list[str] = []
    sessions = {s.session_id: s for s in problem.sessions}
    rooms = {r.room_id: r for r in problem.rooms}
    for sid in sessions.keys() - assignment.keys():
        errors.append(f'missing:{sid}')
    for sid in assignment.keys() - sessions.keys():
        errors.append(f'unknown:{sid}')
    for sid, slot in assignment.items():
        if sid not in sessions:
            continue
        s = sessions[sid]
        room = rooms.get(slot.room_id)
        if room is None or room.capacity < s.size or (s.room_type and room.room_type != s.room_type):
            errors.append(f'room:{sid}')
        if slot.day not in problem.days or slot.period < 1 or slot.period + s.duration - 1 > problem.periods_per_day:
            errors.append(f'time:{sid}')
        elif any(
            not problem.availability.get((s.teacher_id, slot.day, p), False)
            for p in range(slot.period, slot.period + s.duration)
        ):
            errors.append(f'availability:{sid}')
    ordered = [(s, assignment[s.session_id]) for s in problem.sessions if s.session_id in assignment]
    for i, (a, av) in enumerate(ordered):
        for b, bv in ordered[i + 1:]:
            if overlap(a, av, b, bv):
                for kind, same in (
                    ('room', av.room_id == bv.room_id),
                    ('teacher', a.teacher_id == b.teacher_id),
                    ('group', a.group_id == b.group_id),
                ):
                    if same:
                        errors.append(f'{kind}_conflict:{a.session_id}:{b.session_id}')
    return sorted(errors)


def _compute_score(problem: Problem, assignment: dict[str, Slot]) -> dict[str, float]:
    """Compute soft-constraint penalty breakdown for an already-validated schedule."""
    late = gaps = pref = 0
    group_periods: dict[tuple[str, str], set[int]] = {}
    for s in problem.sessions:
        slot = assignment[s.session_id]
        for p in range(slot.period, slot.period + s.duration):
            late += p > problem.periods_per_day - 2
            group_periods.setdefault((s.group_id, slot.day), set()).add(p)
            pref += problem.preferences.get((s.teacher_id, slot.day, p), 0)
    for occupied in group_periods.values():
        gaps += max(occupied) - min(occupied) + 1 - len(occupied)
    parts = {'late_periods': late, 'student_gaps': gaps, 'preference_penalty': pref}
    return {**parts, 'total': sum(problem.weights[k] * v for k, v in parts.items())}


def score(problem: Problem, assignment: dict[str, Slot]) -> dict[str, float]:
    """Validate a schedule and compute its weighted soft-constraint penalty."""
    errors = validate_schedule(problem, assignment)
    if errors:
        raise ValueError(f'Không chấm lịch sai: {errors}')
    return _compute_score(problem, assignment)
