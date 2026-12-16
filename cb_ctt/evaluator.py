from __future__ import annotations

from .models import CBCTTInstance, CBCTTSolution, EvalReport


def evaluate_ud2(instance: CBCTTInstance, solution: CBCTTSolution) -> EvalReport:
    """Independently verify UD2 hard constraints and compute exact UD2 soft penalties."""
    errors: list[str] = []
    n_lec = instance.num_lectures
    n_courses = instance.num_courses
    n_rooms = instance.num_rooms
    n_periods = instance.total_periods
    n_days = instance.days
    ppd = instance.periods_per_day

    if len(solution.lecture_period) != n_lec or len(solution.lecture_room) != n_lec:
        errors.append(
            f"length mismatch: expected {n_lec}, got ({len(solution.lecture_period)}, {len(solution.lecture_room)})"
        )
        return EvalReport(
            hard_violations=max(1, abs(n_lec - len(solution.lecture_period))),
            h_lectures=1,
            h_room_occupancy=0,
            h_conflicts=0,
            h_availability=0,
            soft_cost=0,
            room_capacity=0,
            min_working_days=0,
            curriculum_compactness=0,
            room_stability=0,
            errors=errors,
        )

    unavail_set = set(instance.unavailable_pairs)
    h_lectures = 0
    h_room_occ = 0
    h_conflicts = 0
    h_avail = 0

    course_period_counts = [[0] * n_periods for _ in range(n_courses)]
    room_period_counts = [[0] * n_periods for _ in range(n_rooms)]
    teacher_period_counts: dict[tuple[int, int], int] = {}
    curr_dp_counts = [[0] * n_periods for _ in range(instance.num_curricula)]

    course_days = [set() for _ in range(n_courses)]
    course_rooms = [set() for _ in range(n_courses)]
    room_cap_pen = 0

    for lec in instance.lectures:
        p = solution.lecture_period[lec.idx]
        r = solution.lecture_room[lec.idx]
        c_idx = lec.course_idx
        course = instance.courses[c_idx]

        if not (0 <= p < n_periods) or not (0 <= r < n_rooms):
            h_lectures += 1
            errors.append(f"unassigned/invalid lecture {lec.idx} ({course.course_id}): p={p}, r={r}")
            continue

        # H1: same course cannot have two lectures in same period
        course_period_counts[c_idx][p] += 1
        if course_period_counts[c_idx][p] > 1:
            h_lectures += 1
            errors.append(f"same-course clash: {course.course_id} at period {p}")

        # H2: room occupancy
        room_period_counts[r][p] += 1
        if room_period_counts[r][p] > 1:
            h_room_occ += 1
            errors.append(f"room clash: room {instance.rooms[r].room_id} at period {p}")

        # H3a: teacher conflicts
        t_key = (course.teacher_idx, p)
        teacher_period_counts[t_key] = teacher_period_counts.get(t_key, 0) + 1
        if teacher_period_counts[t_key] > 1:
            h_conflicts += 1
            errors.append(f"teacher clash: {course.teacher_id} at period {p}")

        # H3b: curriculum conflicts
        for q_idx in instance.course_curricula[c_idx]:
            curr_dp_counts[q_idx][p] += 1
            if curr_dp_counts[q_idx][p] > 1:
                h_conflicts += 1
                errors.append(
                    f"curriculum clash: {instance.curricula[q_idx].curriculum_id} at period {p}"
                )

        # H4: availability
        if (c_idx, p) in unavail_set:
            h_avail += 1
            errors.append(f"availability violation: {course.course_id} at period {p}")

        # Soft metrics accumulators
        day = p // ppd
        course_days[c_idx].add(day)
        course_rooms[c_idx].add(r)
        overflow = course.num_students - instance.rooms[r].capacity
        if overflow > 0:
            room_cap_pen += overflow

    min_days_pen = 0
    room_stab_pen = 0
    for c in instance.courses:
        shortage = c.min_working_days - len(course_days[c.idx])
        if shortage > 0:
            min_days_pen += 5 * shortage
        extra_rooms = len(course_rooms[c.idx]) - 1
        if extra_rooms > 0:
            room_stab_pen += extra_rooms

    curr_comp_pen = 0
    for q_idx in range(instance.num_curricula):
        counts = curr_dp_counts[q_idx]
        for d in range(n_days):
            base = d * ppd
            for s in range(ppd):
                occ = counts[base + s]
                if occ > 0:
                    has_left = s > 0 and counts[base + s - 1] > 0
                    has_right = s + 1 < ppd and counts[base + s + 1] > 0
                    if not has_left and not has_right:
                        curr_comp_pen += 2 * occ

    hard_total = h_lectures + h_room_occ + h_conflicts + h_avail
    soft_total = room_cap_pen + min_days_pen + curr_comp_pen + room_stab_pen
    return EvalReport(
        hard_violations=hard_total,
        h_lectures=h_lectures,
        h_room_occupancy=h_room_occ,
        h_conflicts=h_conflicts,
        h_availability=h_avail,
        soft_cost=soft_total,
        room_capacity=room_cap_pen,
        min_working_days=min_days_pen,
        curriculum_compactness=curr_comp_pen,
        room_stability=room_stab_pen,
        errors=errors,
    )
