"""Exact ITC 2007 Track 3 (CB-CTT / UD2) parser, incremental state, and independent verifier.

Follows the exact UD2 formulation and .ectt parsing rules from:
Ceschia, Da Ros, Di Gaspero, Schaerf (2026),
"Revisiting local search for Curriculum-Based Course Timetabling",
Computers & Operations Research 195, 107621 (github.com/iolab-uniud/cb-ctt).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


WEIGHT_ROOM_CAPACITY = 1
WEIGHT_MIN_WORKING_DAYS = 5
WEIGHT_ISOLATED_LECTURES = 2
WEIGHT_ROOM_STABILITY = 1


@dataclass(frozen=True)
class CBCTTCourse:
    index: int
    name: str
    teacher: str
    lectures: int
    min_working_days: int
    students: int


@dataclass(frozen=True)
class CBCTTRoom:
    index: int
    name: str
    capacity: int


@dataclass(frozen=True)
class CBCTTCurriculum:
    index: int
    name: str
    courses: tuple[int, ...]


@dataclass
class CBCTTInstance:
    name: str
    source_file: str
    family: str
    courses: list[CBCTTCourse]
    rooms: list[CBCTTRoom]
    curricula: list[CBCTTCurriculum]
    days: int
    periods_per_day: int
    availability: list[list[bool]]  # [course][period]
    available_periods: list[list[int]]
    adequate_rooms: list[list[int]]
    conflict_matrix: list[list[bool]]
    conflict_list: list[list[int]]
    course_curricula: list[list[int]]
    critical_courses: list[int]
    total_lectures: int

    @property
    def periods(self) -> int:
        return self.days * self.periods_per_day

    @property
    def num_courses(self) -> int:
        return len(self.courses)

    @property
    def num_rooms(self) -> int:
        return len(self.rooms)

    @property
    def num_curricula(self) -> int:
        return len(self.curricula)


def parse_ectt(path: str | Path, critical_threshold: int = 3) -> CBCTTInstance:
    """Parse an .ectt or .ctt file under the exact UD2 formulation."""
    file_path = Path(path)
    tokens = file_path.read_text(encoding='utf-8', errors='replace').split()
    pos = 0

    def next_tok() -> str:
        nonlocal pos
        tok = tokens[pos]
        pos += 1
        return tok

    def read_header_int() -> int:
        _label = next_tok()
        return int(next_tok())

    _lbl = next_tok()
    name = next_tok()
    num_courses = read_header_int()
    num_rooms = read_header_int()
    days = read_header_int()
    periods_per_day = read_header_int()
    num_curricula = read_header_int()

    # Optional ectt header fields before COURSES:
    unavail_count = 0
    while pos < len(tokens) and tokens[pos] != 'COURSES:':
        label = next_tok()
        if label.startswith('Min_Max_Daily_Lectures'):
            next_tok()
            next_tok()
        elif label.startswith('UnavailabilityConstraints') or label.startswith('Constraints'):
            unavail_count = int(next_tok())
        elif label.startswith('RoomConstraints'):
            next_tok()
        else:
            next_tok()

    assert next_tok() == 'COURSES:', f'Expected COURSES: in {file_path}'
    is_ectt = file_path.suffix.lower() == '.ectt'
    courses: list[CBCTTCourse] = []
    course_by_name: dict[str, int] = {}
    for idx in range(num_courses):
        cname = next_tok()
        teacher = next_tok()
        lectures = int(next_tok())
        mwd = int(next_tok())
        students = int(next_tok())
        if is_ectt:
            _double_lectures = next_tok()
        if mwd > lectures:
            mwd = lectures
        courses.append(CBCTTCourse(idx, cname, teacher, lectures, mwd, students))
        course_by_name[cname] = idx

    assert next_tok() == 'ROOMS:', f'Expected ROOMS: in {file_path}'
    rooms: list[CBCTTRoom] = []
    for idx in range(num_rooms):
        rname = next_tok()
        cap = int(next_tok())
        if is_ectt:
            _building = next_tok()
        rooms.append(CBCTTRoom(idx, rname, cap))

    assert next_tok() == 'CURRICULA:', f'Expected CURRICULA: in {file_path}'
    curricula: list[CBCTTCurriculum] = []
    course_curricula: list[list[int]] = [[] for _ in range(num_courses)]
    conflict_matrix = [[False] * num_courses for _ in range(num_courses)]
    for q_idx in range(num_curricula):
        qname = next_tok()
        qsize = int(next_tok())
        members = []
        for _ in range(qsize):
            c_idx = course_by_name[next_tok()]
            members.append(c_idx)
            course_curricula[c_idx].append(q_idx)
        curricula.append(CBCTTCurriculum(q_idx, qname, tuple(members)))
        for i in range(len(members)):
            c1 = members[i]
            for j in range(i + 1, len(members)):
                c2 = members[j]
                if c1 != c2:
                    conflict_matrix[c1][c2] = True
                    conflict_matrix[c2][c1] = True

    # Same-teacher conflicts
    for c1 in range(num_courses):
        t1 = courses[c1].teacher
        for c2 in range(c1 + 1, num_courses):
            if courses[c2].teacher == t1:
                conflict_matrix[c1][c2] = True
                conflict_matrix[c2][c1] = True

    conflict_list = [
        [c2 for c2 in range(num_courses) if conflict_matrix[c1][c2]]
        for c1 in range(num_courses)
    ]

    sec = next_tok()
    assert sec in ('UNAVAILABILITY_CONSTRAINTS:', 'CONSTRAINTS:'), f'Unexpected section {sec} in {file_path}'
    periods = days * periods_per_day
    availability = [[True] * periods for _ in range(num_courses)]
    for _ in range(unavail_count):
        cname = next_tok()
        d_idx = int(next_tok())
        p_idx = int(next_tok())
        c_idx = course_by_name[cname]
        p = d_idx * periods_per_day + p_idx
        if 0 <= p < periods:
            availability[c_idx][p] = False

    available_periods = [
        [p for p in range(periods) if availability[c][p]]
        for c in range(num_courses)
    ]
    adequate_rooms = []
    for c in range(num_courses):
        ad = [r.index for r in rooms if r.capacity >= courses[c].students]
        if not ad:
            # Fallback to largest room(s) if no room fits all students
            max_cap = max(r.capacity for r in rooms)
            ad = [r.index for r in rooms if r.capacity == max_cap]
        adequate_rooms.append(ad)

    max_mem = max((len(qs) for qs in course_curricula), default=0)
    thresh = min(max_mem, critical_threshold)
    critical_courses = [c for c in range(num_courses) if len(course_curricula[c]) >= thresh]
    total_lectures = sum(c.lectures for c in courses)

    return CBCTTInstance(
        name=name,
        source_file=file_path.name,
        family=file_path.parent.name,
        courses=courses,
        rooms=rooms,
        curricula=curricula,
        days=days,
        periods_per_day=periods_per_day,
        availability=availability,
        available_periods=available_periods,
        adequate_rooms=adequate_rooms,
        conflict_matrix=conflict_matrix,
        conflict_list=conflict_list,
        course_curricula=course_curricula,
        critical_courses=critical_courses,
        total_lectures=total_lectures,
    )


def verify_solution(
    inst: CBCTTInstance,
    assignments: Iterable[tuple[int, int, int]],
) -> dict:
    """Independently verify a CB-CTT (UD2) solution from scratch.

    ``assignments`` is an iterable of ``(course_idx, period, room_idx)`` tuples.
    Returns a dict with ``feasible``, ``hard_violations``, ``hard_details``,
    ``soft_total``, and individual soft penalty components.
    """
    periods = inst.periods
    ppd = inst.periods_per_day
    days = inst.days

    lecture_counts = [0] * inst.num_courses
    course_periods: list[set[int]] = [set() for _ in range(inst.num_courses)]
    course_days: list[set[int]] = [set() for _ in range(inst.num_courses)]
    course_rooms: list[set[int]] = [set() for _ in range(inst.num_courses)]
    room_period_occ: dict[tuple[int, int], int] = {}
    curr_period_occ = [[0] * periods for _ in range(inst.num_curricula)]

    hard_details = {
        'missing_or_extra_lectures': 0,
        'unavailability': 0,
        'same_course_period': 0,
        'room_occupancy': 0,
        'conflicts': 0,
        'out_of_range': 0,
    }
    cap_cost = 0

    for c, p, r in assignments:
        if not (0 <= c < inst.num_courses and 0 <= p < periods and 0 <= r < inst.num_rooms):
            hard_details['out_of_range'] += 1
            continue
        lecture_counts[c] += 1
        if not inst.availability[c][p]:
            hard_details['unavailability'] += 1
        if p in course_periods[c]:
            hard_details['same_course_period'] += 1
        else:
            course_periods[c].add(p)
        key = (p, r)
        if key in room_period_occ:
            hard_details['room_occupancy'] += 1
        else:
            room_period_occ[key] = c
        course_days[c].add(p // ppd)
        course_rooms[c].add(r)
        for q in inst.course_curricula[c]:
            curr_period_occ[q][p] += 1
        excess = inst.courses[c].students - inst.rooms[r].capacity
        if excess > 0:
            cap_cost += excess

    for c in range(inst.num_courses):
        hard_details['missing_or_extra_lectures'] += abs(lecture_counts[c] - inst.courses[c].lectures)

    for c1 in range(inst.num_courses):
        p1_set = course_periods[c1]
        if not p1_set:
            continue
        for c2 in inst.conflict_list[c1]:
            if c2 > c1:
                hard_details['conflicts'] += len(p1_set & course_periods[c2])

    mwd_raw = 0
    stab_raw = 0
    for c in range(inst.num_courses):
        if inst.courses[c].lectures > 0:
            if len(course_days[c]) < inst.courses[c].min_working_days:
                mwd_raw += inst.courses[c].min_working_days - len(course_days[c])
            if len(course_rooms[c]) > 1:
                stab_raw += len(course_rooms[c]) - 1

    iso_raw = 0
    for q in range(inst.num_curricula):
        row = curr_period_occ[q]
        for d in range(days):
            base = d * ppd
            for t in range(ppd):
                cnt = row[base + t]
                if cnt > 0:
                    left_empty = (t == 0) or (row[base + t - 1] == 0)
                    right_empty = (t == ppd - 1) or (row[base + t + 1] == 0)
                    if left_empty and right_empty:
                        iso_raw += cnt

    hard_total = sum(hard_details.values())
    mwd_cost = WEIGHT_MIN_WORKING_DAYS * mwd_raw
    iso_cost = WEIGHT_ISOLATED_LECTURES * iso_raw
    stab_cost = WEIGHT_ROOM_STABILITY * stab_raw
    soft_total = WEIGHT_ROOM_CAPACITY * cap_cost + mwd_cost + iso_cost + stab_cost

    return {
        'feasible': hard_total == 0,
        'hard_violations': hard_total,
        'hard_details': hard_details,
        'soft_total': soft_total,
        'room_capacity': cap_cost,
        'min_working_days': mwd_cost,
        'isolated_lectures': iso_cost,
        'room_stability': stab_cost,
    }


class CBCTTState:
    """Fast incremental state for CB-CTT (UD2) local search & metaheuristics.

    Maintains all hard-conflict counts and all four soft-constraint costs in
    O(deg(c) + |curricula(c)|) per lecture add/remove.
    """

    def __init__(self, inst: CBCTTInstance):
        self.inst = inst
        nc = inst.num_courses
        nr = inst.num_rooms
        np = inst.periods
        nd = inst.days
        nq = inst.num_curricula

        # Core timetable arrays
        self.course_period_room: list[list[int]] = [[-1] * np for _ in range(nc)]
        self.room_period_course: list[list[int]] = [[-1] * nr for _ in range(np)]
        self.course_periods: list[list[int]] = [[] for _ in range(nc)]

        # Redundant incremental structures
        self.course_period_conflicts: list[list[int]] = [[0] * np for _ in range(nc)]
        self.course_day_count: list[list[int]] = [[0] * nd for _ in range(nc)]
        self.course_working_days: list[int] = [0] * nc
        self.course_room_count: list[list[int]] = [[0] * nr for _ in range(nc)]
        self.course_distinct_rooms: list[int] = [0] * nc
        self.curr_period_count: list[list[int]] = [[0] * np for _ in range(nq)]

        # Cached costs (exact!)
        self.conflicts: int = 0
        self.cap_cost: int = 0
        self.mwd_raw: int = sum(c.min_working_days for c in inst.courses)
        self.iso_raw: int = 0
        self.stab_raw: int = 0

        # Precompute room capacity excess table [c][r]
        self._cap_excess: list[list[int]] = [
            [max(0, inst.courses[c].students - inst.rooms[r].capacity) for r in range(nr)]
            for c in range(nc)
        ]

    @property
    def soft_cost(self) -> int:
        return (
            self.cap_cost
            + WEIGHT_MIN_WORKING_DAYS * self.mwd_raw
            + WEIGHT_ISOLATED_LECTURES * self.iso_raw
            + WEIGHT_ROOM_STABILITY * self.stab_raw
        )

    def _iso_contrib(self, row: list[int], base: int, t: int, ppd: int) -> int:
        cnt = row[base + t]
        if cnt == 0:
            return 0
        if (t == 0 or row[base + t - 1] == 0) and (t == ppd - 1 or row[base + t + 1] == 0):
            return cnt
        return 0

    def add_lecture(self, c: int, p: int, r: int) -> None:
        inst = self.inst
        ppd = inst.periods_per_day
        d = p // ppd
        t = p % ppd
        base = d * ppd

        self.course_period_room[c][p] = r
        self.room_period_course[p][r] = c
        self.course_periods[c].append(p)

        # Conflicts
        self.conflicts += self.course_period_conflicts[c][p]
        for other in inst.conflict_list[c]:
            self.course_period_conflicts[other][p] += 1

        # Room capacity
        self.cap_cost += self._cap_excess[c][r]

        # Min working days
        old_dc = self.course_day_count[c][d]
        self.course_day_count[c][d] = old_dc + 1
        if old_dc == 0:
            old_wd = self.course_working_days[c]
            self.course_working_days[c] = old_wd + 1
            if old_wd < inst.courses[c].min_working_days:
                self.mwd_raw -= 1

        # Room stability
        old_rc = self.course_room_count[c][r]
        self.course_room_count[c][r] = old_rc + 1
        if old_rc == 0:
            old_dr = self.course_distinct_rooms[c]
            self.course_distinct_rooms[c] = old_dr + 1
            if old_dr >= 1:
                self.stab_raw += 1

        # Isolated lectures for curricula containing c
        iso_delta = 0
        for q in inst.course_curricula[c]:
            row = self.curr_period_count[q]
            before = self._iso_contrib(row, base, t, ppd)
            if t > 0:
                before += self._iso_contrib(row, base, t - 1, ppd)
            if t + 1 < ppd:
                before += self._iso_contrib(row, base, t + 1, ppd)
            row[p] += 1
            after = self._iso_contrib(row, base, t, ppd)
            if t > 0:
                after += self._iso_contrib(row, base, t - 1, ppd)
            if t + 1 < ppd:
                after += self._iso_contrib(row, base, t + 1, ppd)
            iso_delta += after - before
        self.iso_raw += iso_delta

    def remove_lecture(self, c: int, p: int) -> int:
        inst = self.inst
        ppd = inst.periods_per_day
        d = p // ppd
        t = p % ppd
        base = d * ppd

        r = self.course_period_room[c][p]
        self.course_period_room[c][p] = -1
        self.room_period_course[p][r] = -1
        self.course_periods[c].remove(p)

        # Conflicts
        for other in inst.conflict_list[c]:
            self.course_period_conflicts[other][p] -= 1
        self.conflicts -= self.course_period_conflicts[c][p]

        # Room capacity
        self.cap_cost -= self._cap_excess[c][r]

        # Min working days
        new_dc = self.course_day_count[c][d] - 1
        self.course_day_count[c][d] = new_dc
        if new_dc == 0:
            new_wd = self.course_working_days[c] - 1
            self.course_working_days[c] = new_wd
            if new_wd < inst.courses[c].min_working_days:
                self.mwd_raw += 1

        # Room stability
        new_rc = self.course_room_count[c][r] - 1
        self.course_room_count[c][r] = new_rc
        if new_rc == 0:
            new_dr = self.course_distinct_rooms[c] - 1
            self.course_distinct_rooms[c] = new_dr
            if new_dr >= 1:
                self.stab_raw -= 1

        # Isolated lectures
        iso_delta = 0
        for q in inst.course_curricula[c]:
            row = self.curr_period_count[q]
            before = self._iso_contrib(row, base, t, ppd)
            if t > 0:
                before += self._iso_contrib(row, base, t - 1, ppd)
            if t + 1 < ppd:
                before += self._iso_contrib(row, base, t + 1, ppd)
            row[p] -= 1
            after = self._iso_contrib(row, base, t, ppd)
            if t > 0:
                after += self._iso_contrib(row, base, t - 1, ppd)
            if t + 1 < ppd:
                after += self._iso_contrib(row, base, t + 1, ppd)
            iso_delta += after - before
        self.iso_raw += iso_delta
        return r

    def export_assignments(self) -> list[tuple[int, int, int]]:
        out: list[tuple[int, int, int]] = []
        for c in range(self.inst.num_courses):
            for p in self.course_periods[c]:
                out.append((c, p, self.course_period_room[c][p]))
        return out

    def load_assignments(self, assignments: Iterable[tuple[int, int, int]]) -> None:
        self.__init__(self.inst)
        for c, p, r in assignments:
            self.add_lecture(c, p, r)

    def copy(self) -> CBCTTState:
        clone = CBCTTState(self.inst)
        for c, p, r in self.export_assignments():
            clone.add_lecture(c, p, r)
        return clone

    def find_conflicting_course(self, c: int, p: int) -> int:
        cpr = self.course_period_room
        for other in self.inst.conflict_list[c]:
            if cpr[other][p] != -1:
                return other
        return -1
