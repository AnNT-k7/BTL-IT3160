from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Course:
    """A course in CB-CTT (ITC-2007 / UD2)."""

    idx: int
    course_id: str
    teacher_id: str
    teacher_idx: int
    num_lectures: int
    min_working_days: int
    num_students: int
    double_lectures: int = 0


@dataclass(frozen=True)
class Room:
    """A physical lecture room with capacity and optional building id."""

    idx: int
    room_id: str
    capacity: int
    building: int = 0


@dataclass(frozen=True)
class Curriculum:
    """A curriculum grouping courses sharing students."""

    idx: int
    curriculum_id: str
    course_indices: tuple[int, ...]


@dataclass(frozen=True)
class Lecture:
    """An individual lecture event belonging to a course."""

    idx: int
    course_idx: int
    order_in_course: int


@dataclass
class CBCTTInstance:
    """Complete integer-indexed CB-CTT (UD2) problem instance."""

    name: str
    days: int
    periods_per_day: int
    courses: list[Course]
    rooms: list[Room]
    curricula: list[Curriculum]
    lectures: list[Lecture]
    unavailable_pairs: list[tuple[int, int]]  # (course_idx, period_idx)
    course_conflicts: list[list[int]]
    course_curricula: list[list[int]]
    room_constraints_count: int = 0
    min_daily_lectures: int | None = None
    max_daily_lectures: int | None = None

    @property
    def total_periods(self) -> int:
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

    @property
    def num_lectures(self) -> int:
        return len(self.lectures)

    def period_to_day_slot(self, period_idx: int) -> tuple[int, int]:
        return divmod(period_idx, self.periods_per_day)

    def day_slot_to_period(self, day: int, slot: int) -> int:
        return day * self.periods_per_day + slot


@dataclass
class CBCTTSolution:
    """Schedule assigning each lecture index to (period_idx, room_idx)."""

    lecture_period: list[int]
    lecture_room: list[int]

    @classmethod
    def from_course_assignments(
        cls,
        instance: CBCTTInstance,
        course_assignments: list[tuple[int, int, int]],  # (course_idx, period_idx, room_idx)
    ) -> CBCTTSolution:
        by_course: dict[int, list[tuple[int, int]]] = {}
        for c_idx, p_idx, r_idx in course_assignments:
            by_course.setdefault(c_idx, []).append((p_idx, r_idx))
        lecture_period = [-1] * instance.num_lectures
        lecture_room = [-1] * instance.num_lectures
        course_cursor: dict[int, int] = {}
        sorted_by_course: dict[int, list[tuple[int, int]]] = {
            c.idx: sorted(by_course.get(c.idx, [])) for c in instance.courses
        }
        for lec in instance.lectures:
            k = course_cursor.get(lec.course_idx, 0)
            course_cursor[lec.course_idx] = k + 1
            items = sorted_by_course[lec.course_idx]
            if k < len(items):
                lecture_period[lec.idx] = items[k][0]
                lecture_room[lec.idx] = items[k][1]
        return cls(lecture_period=lecture_period, lecture_room=lecture_room)


@dataclass
class EvalReport:
    """Independent UD2 evaluation result."""

    hard_violations: int
    h_lectures: int
    h_room_occupancy: int
    h_conflicts: int
    h_availability: int
    soft_cost: int
    room_capacity: int
    min_working_days: int
    curriculum_compactness: int
    room_stability: int
    errors: list[str] = field(default_factory=list)

    @property
    def feasible(self) -> bool:
        return self.hard_violations == 0

    def soft_breakdown(self) -> dict[str, int]:
        return {
            "room_capacity": self.room_capacity,
            "min_working_days": self.min_working_days,
            "curriculum_compactness": self.curriculum_compactness,
            "room_stability": self.room_stability,
        }


@dataclass
class SolveResult:
    """Unified solver output schema serialized to meta.json and raw_results.jsonl."""

    solver: str
    instance: str
    seed: int
    threads: int
    status: str  # OPTIMAL | FEASIBLE | UNSAT | TIMEOUT | ERROR
    feasible: bool
    hard_violations: int
    soft_cost: int | None
    soft_breakdown: dict[str, int] | None
    best_bound: float | None = None
    mip_gap: float | None = None
    elapsed_seconds: float = 0.0
    model_build_seconds: float = 0.0
    first_feasible_seconds: float | None = None
    nodes_or_iters: int = 0
    backtracks: int = 0
    restarts: int = 0
    history: list[list[float | int]] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
