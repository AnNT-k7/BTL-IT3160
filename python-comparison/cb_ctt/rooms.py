from __future__ import annotations

import numpy as np
from scipy.optimize import linear_sum_assignment

from .models import CBCTTInstance


def assign_rooms_for_period(
    instance: CBCTTInstance,
    lecture_indices: list[int],
    course_used_rooms: list[set[int]] | None = None,
) -> list[int]:
    """Assign optimal distinct rooms to lectures scheduled in the same period.

    Minimizes immediate RoomCapacity overflow (w=1) + incremental RoomStability (w=1).
    Guaranteed feasible whenever len(lecture_indices) <= instance.num_rooms.
    """
    m = len(lecture_indices)
    r_cnt = instance.num_rooms
    if m == 0:
        return []
    if m > r_cnt:
        raise ValueError(f"Cannot assign {m} lectures into {r_cnt} rooms in one period")

    cost = np.zeros((m, r_cnt), dtype=np.int64)
    for i, lec_idx in enumerate(lecture_indices):
        course = instance.courses[instance.lectures[lec_idx].course_idx]
        used = course_used_rooms[course.idx] if course_used_rooms is not None else None
        for r in instance.rooms:
            overflow = max(0, course.num_students - r.capacity)
            stab = 0
            if used is not None and len(used) > 0 and r.idx not in used:
                stab = 1
            cost[i, r.idx] = overflow + stab

    row_ind, col_ind = linear_sum_assignment(cost)
    assigned = [-1] * m
    for row, col in zip(row_ind, col_ind):
        assigned[row] = int(col)
    return assigned


def assign_all_rooms(instance: CBCTTInstance, lecture_periods: list[int]) -> list[int]:
    """Greedily assign optimal rooms period-by-period using Hungarian assignment."""
    by_period: list[list[int]] = [[] for _ in range(instance.total_periods)]
    for lec_idx, p in enumerate(lecture_periods):
        if p < 0:
            raise ValueError(f"Lecture {lec_idx} is unassigned")
        by_period[p].append(lec_idx)

    # Process tighter periods (more lectures) first so constrained slots pick best rooms first
    period_order = sorted(range(instance.total_periods), key=lambda p: -len(by_period[p]))
    course_used_rooms: list[set[int]] = [set() for _ in range(instance.num_courses)]
    lecture_rooms = [-1] * instance.num_lectures

    for p in period_order:
        lecs = by_period[p]
        if not lecs:
            continue
        rooms = assign_rooms_for_period(instance, lecs, course_used_rooms)
        for lec_idx, r_idx in zip(lecs, rooms):
            lecture_rooms[lec_idx] = r_idx
            course_used_rooms[instance.lectures[lec_idx].course_idx].add(r_idx)
    return lecture_rooms
