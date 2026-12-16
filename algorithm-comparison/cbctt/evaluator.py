"""Shared evaluation function for every CB-CTT solver (UD2 / ITC-2007 Track 3).

This is a line-by-line port of the official ITC-2007 validator
(``validator.cc`` by Di Gaspero & Schaerf, mirrored in
github.com/Docheinstein/itc2007-cct/validator/main.cpp). All solvers return a
list of ``(course, room, period)`` assignments and are scored only here, so the
numbers in the benchmark do not depend on any solver's internal objective.

Hard constraints (reported as violation counts):
  * Lectures       : |#scheduled - #required| per course
  * Conflicts      : pairs of conflicting courses (same curriculum or teacher)
                     scheduled in the same period
  * Availability   : lectures in a period the course is unavailable
  * RoomOccupancy  : lectures beyond the first in the same room and period
Soft constraints (weights of the UD2 formulation):
  * RoomCapacity          x1 : students above capacity, per lecture
  * MinWorkingDays        x5 : days below the course's minimum
  * CurriculumCompactness x2 : isolated lectures of a curriculum
  * RoomStability         x1 : distinct rooms used by a course minus one

As in the validator, a second entry of the same course in the same period is
skipped (and therefore shows up as a missing lecture).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

from .instance import Instance

W_MIN_WORKING_DAYS = 5
W_COMPACTNESS = 2
W_ROOM_STABILITY = 1
W_ROOM_CAPACITY = 1

Assignment = tuple[int, int, int]   # (course, room, period)


@dataclass
class Evaluation:
    lectures: int
    conflicts: int
    availability: int
    room_occupancy: int
    room_capacity: int
    min_working_days: int
    curriculum_compactness: int
    room_stability: int
    skipped_entries: int

    @property
    def hard(self) -> int:
        return self.lectures + self.conflicts + self.availability + self.room_occupancy

    @property
    def soft(self) -> int:
        return (self.room_capacity + self.min_working_days + self.curriculum_compactness
                + self.room_stability)

    @property
    def feasible(self) -> bool:
        return self.hard == 0

    def as_dict(self) -> dict:
        return {**asdict(self), 'hard': self.hard, 'soft': self.soft, 'feasible': self.feasible}


def evaluate(inst: Instance, assignments: list[Assignment]) -> Evaluation:
    P, ppd = inst.periods, inst.periods_per_day
    n = len(inst.courses)
    tt: list[dict[int, int]] = [dict() for _ in range(n)]   # course -> {period: room}
    skipped = 0
    for c, r, p in assignments:
        if not (0 <= c < n and 0 <= r < len(inst.rooms) and 0 <= p < P) or p in tt[c]:
            skipped += 1
            continue
        tt[c][p] = r

    lectures = sum(abs(len(tt[c]) - inst.courses[c].lectures) for c in range(n))
    conflicts = 0
    for c1 in range(n):
        for c2 in inst.conflicts[c1]:
            if c2 > c1:
                conflicts += sum(1 for p in tt[c1] if p in tt[c2])
    availability = sum(1 for c in range(n) for p in tt[c] if not inst.available[c][p])
    room_count: dict[tuple[int, int], int] = {}
    for c in range(n):
        for p, r in tt[c].items():
            room_count[(r, p)] = room_count.get((r, p), 0) + 1
    room_occupancy = sum(k - 1 for k in room_count.values() if k > 1)

    room_capacity = 0
    mwd = 0
    stability = 0
    for c, course in enumerate(inst.courses):
        for r in tt[c].values():
            cap = inst.rooms[r].capacity
            if cap < course.students:
                room_capacity += course.students - cap
        days = len({p // ppd for p in tt[c]})
        if days < course.min_working_days:
            mwd += course.min_working_days - days
        used = len(set(tt[c].values()))
        if used > 1:
            stability += used - 1

    compact = 0
    for _name, members in inst.curricula:
        cnt = [0] * P
        for c in members:
            for p in tt[c]:
                cnt[p] += 1
        for p in range(P):
            if cnt[p] == 0:
                continue
            k = p % ppd
            prev_empty = k == 0 or cnt[p - 1] == 0
            next_empty = k == ppd - 1 or cnt[p + 1] == 0
            # Validator semantics: first/last slot of the day only looks at its
            # single neighbour; ppd == 1 makes every lecture isolated.
            if prev_empty and next_empty:
                compact += cnt[p]
    return Evaluation(lectures, conflicts, availability, room_occupancy,
                      room_capacity * W_ROOM_CAPACITY, mwd * W_MIN_WORKING_DAYS,
                      compact * W_COMPACTNESS, stability * W_ROOM_STABILITY, skipped)


def write_solution(inst: Instance, assignments: list[Assignment]) -> str:
    """ITC-2007 output format: ``<course> <room> <day> <period_of_day>`` per line."""
    ppd = inst.periods_per_day
    return ''.join(f'{inst.courses[c].name} {inst.rooms[r].name} {p // ppd} {p % ppd}\n'
                   for c, r, p in sorted(assignments, key=lambda a: (a[0], a[2])))


def read_solution(inst: Instance, text: str) -> list[Assignment]:
    out = []
    for line in text.split('\n'):
        parts = line.split()
        if len(parts) != 4:
            continue
        c = inst.course_index.get(parts[0], -1)
        r = inst.room_index.get(parts[1], -1)
        out.append((c, r, int(parts[2]) * inst.periods_per_day + int(parts[3])))
    return out
