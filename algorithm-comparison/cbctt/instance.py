"""Parser for the ITC-2007 Track 3 (CB-CTT) ``.ctt`` instance format.

The format is the one used by comp01..comp21 and by the extended datasets
(DDS, Udine, EA, Erlangen, ...) published for the UD2 formulation::

    Name: Fis0506-1
    Courses: 30
    Rooms: 6
    Days: 5
    Periods_per_day: 6
    Curricula: 14
    Constraints: 53

    COURSES:
    <course> <teacher> <#lectures> <min_working_days> <#students>
    ROOMS:
    <room> <capacity>
    CURRICULA:
    <curriculum> <#courses> <course> ...
    UNAVAILABILITY_CONSTRAINTS:
    <course> <day> <period_of_day>
    END.

Periods are numbered globally as ``day * periods_per_day + period_of_day``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Course:
    name: str
    teacher: str
    lectures: int
    min_working_days: int
    students: int


@dataclass(frozen=True)
class Room:
    name: str
    capacity: int


@dataclass
class Instance:
    name: str
    courses: list[Course]
    rooms: list[Room]
    days: int
    periods_per_day: int
    curricula: list[tuple[str, list[int]]]          # (name, course indices)
    unavailable: set[tuple[int, int]]               # (course, global period)
    # derived data, filled by ``finalize``
    course_index: dict[str, int] = field(default_factory=dict)
    room_index: dict[str, int] = field(default_factory=dict)
    course_curricula: list[list[int]] = field(default_factory=list)
    conflicts: list[set[int]] = field(default_factory=list)   # course -> conflicting courses
    available: list[list[bool]] = field(default_factory=list)  # [course][period]

    @property
    def periods(self) -> int:
        return self.days * self.periods_per_day

    @property
    def total_lectures(self) -> int:
        return sum(c.lectures for c in self.courses)

    def day_of(self, period: int) -> int:
        return period // self.periods_per_day

    def finalize(self) -> 'Instance':
        self.course_index = {c.name: i for i, c in enumerate(self.courses)}
        self.room_index = {r.name: i for i, r in enumerate(self.rooms)}
        n = len(self.courses)
        self.course_curricula = [[] for _ in range(n)]
        for q, (_name, members) in enumerate(self.curricula):
            for c in members:
                self.course_curricula[c].append(q)
        # Two different courses conflict when they share a teacher or a curriculum
        # (exactly the validator's ``Faculty::Conflict``).
        self.conflicts = [set() for _ in range(n)]
        by_teacher: dict[str, list[int]] = {}
        for i, c in enumerate(self.courses):
            by_teacher.setdefault(c.teacher, []).append(i)
        groups = list(by_teacher.values()) + [members for _n, members in self.curricula]
        for members in groups:
            for a in members:
                for b in members:
                    if a != b:
                        self.conflicts[a].add(b)
        self.available = [[(c, p) not in self.unavailable for p in range(self.periods)] for c in range(n)]
        return self


def _header(lines, key):
    line = next(lines)
    name, _, value = line.partition(':')
    if name.strip().lower() != key.lower():
        raise ValueError(f'expected header {key!r}, got {line!r}')
    return value.strip()


def parse_ctt(text: str) -> Instance:
    lines = iter([ln.strip() for ln in text.splitlines() if ln.strip()])
    name = _header(lines, 'Name')
    n_courses = int(_header(lines, 'Courses'))
    n_rooms = int(_header(lines, 'Rooms'))
    days = int(_header(lines, 'Days'))
    ppd = int(_header(lines, 'Periods_per_day'))
    n_curricula = int(_header(lines, 'Curricula'))
    n_constraints = int(_header(lines, 'Constraints'))

    def section(title):
        line = next(lines)
        if line.rstrip(':').upper() != title:
            raise ValueError(f'expected section {title}, got {line!r}')

    section('COURSES')
    courses = []
    for _ in range(n_courses):
        cname, teacher, lec, mwd, students = next(lines).split()
        courses.append(Course(cname, teacher, int(lec), int(mwd), int(students)))
    section('ROOMS')
    rooms = []
    for _ in range(n_rooms):
        parts = next(lines).split()
        rooms.append(Room(parts[0], int(parts[1])))   # extra columns (e.g. building) ignored
    cidx = {c.name: i for i, c in enumerate(courses)}
    section('CURRICULA')
    curricula = []
    for _ in range(n_curricula):
        parts = next(lines).split()
        members = [cidx[c] for c in parts[2:2 + int(parts[1])]]
        curricula.append((parts[0], members))
    section('UNAVAILABILITY_CONSTRAINTS')
    unavailable = set()
    for _ in range(n_constraints):
        cname, day, per = next(lines).split()
        unavailable.add((cidx[cname], int(day) * ppd + int(per)))
    return Instance(name, courses, rooms, days, ppd, curricula, unavailable).finalize()


def load_ctt(path: str | Path) -> Instance:
    inst = parse_ctt(Path(path).read_text(encoding='utf-8'))
    inst.name = Path(path).stem   # use the file id (comp01) instead of the internal name
    return inst
