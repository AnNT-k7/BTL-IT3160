from __future__ import annotations

import warnings
from pathlib import Path

from .models import CBCTTInstance, Course, Curriculum, Lecture, Room


def parse_ectt(path: str | Path) -> CBCTTInstance:
    """Parse an `.ectt` or `.ctt` CB-CTT instance file into a `CBCTTInstance`."""
    p = Path(path)
    lines = [line.strip() for line in p.read_text(encoding="utf-8-sig").splitlines()]

    header: dict[str, str] = {}
    sections: dict[str, list[str]] = {}
    current_section: str | None = None

    section_headers = {
        "COURSES:",
        "ROOMS:",
        "CURRICULA:",
        "UNAVAILABILITY_CONSTRAINTS:",
        "ROOM_CONSTRAINTS:",
    }

    for raw in lines:
        if not raw:
            continue
        if raw == "END.":
            current_section = None
            continue
        if raw in section_headers:
            current_section = raw[:-1]
            sections.setdefault(current_section, [])
            continue
        if current_section is not None:
            sections[current_section].append(raw)
        elif ":" in raw:
            key, val = raw.split(":", 1)
            header[key.strip()] = val.strip()

    name = p.stem
    days = int(header["Days"])
    periods_per_day = int(header["Periods_per_day"])
    total_periods = days * periods_per_day

    min_daily = max_daily = None
    if "Min_Max_Daily_Lectures" in header:
        parts = header["Min_Max_Daily_Lectures"].split()
        if len(parts) == 2:
            min_daily, max_daily = int(parts[0]), int(parts[1])

    courses_raw = sections.get("COURSES", [])
    rooms_raw = sections.get("ROOMS", [])
    curricula_raw = sections.get("CURRICULA", [])
    unavail_raw = sections.get("UNAVAILABILITY_CONSTRAINTS", [])
    room_cons_raw = sections.get("ROOM_CONSTRAINTS", [])

    if "Courses" in header and int(header["Courses"]) != len(courses_raw):
        raise ValueError(f"{p.name}: header Courses={header['Courses']} != {len(courses_raw)}")
    if "Rooms" in header and int(header["Rooms"]) != len(rooms_raw):
        raise ValueError(f"{p.name}: header Rooms={header['Rooms']} != {len(rooms_raw)}")
    if "Curricula" in header and int(header["Curricula"]) != len(curricula_raw):
        raise ValueError(f"{p.name}: header Curricula={header['Curricula']} != {len(curricula_raw)}")
    if "UnavailabilityConstraints" in header and int(header["UnavailabilityConstraints"]) != len(unavail_raw):
        raise ValueError(
            f"{p.name}: header UnavailabilityConstraints={header['UnavailabilityConstraints']} != {len(unavail_raw)}"
        )

    # Note: .ectt files carry ROOM_CONSTRAINTS metadata for UD3/UD4/UD5; UD2 ignores them.

    teacher_map: dict[str, int] = {}
    course_map: dict[str, int] = {}
    courses: list[Course] = []
    for idx, line in enumerate(courses_raw):
        parts = line.split()
        if len(parts) not in (5, 6):
            raise ValueError(f"{p.name}: unexpected COURSES row {line!r}")
        cid, tid = parts[0], parts[1]
        num_lec = int(parts[2])
        min_days = int(parts[3])
        students = int(parts[4])
        dbl = int(parts[5]) if len(parts) == 6 else 0
        if tid not in teacher_map:
            teacher_map[tid] = len(teacher_map)
        course_map[cid] = idx
        courses.append(
            Course(
                idx=idx,
                course_id=cid,
                teacher_id=tid,
                teacher_idx=teacher_map[tid],
                num_lectures=num_lec,
                min_working_days=min_days,
                num_students=students,
                double_lectures=dbl,
            )
        )

    rooms: list[Room] = []
    for idx, line in enumerate(rooms_raw):
        parts = line.split()
        if len(parts) not in (2, 3):
            raise ValueError(f"{p.name}: unexpected ROOMS row {line!r}")
        rid = parts[0]
        cap = int(parts[1])
        bld = int(parts[2]) if len(parts) == 3 else 0
        rooms.append(Room(idx=idx, room_id=rid, capacity=cap, building=bld))

    curricula: list[Curriculum] = []
    course_curricula: list[list[int]] = [[] for _ in courses]
    for q_idx, line in enumerate(curricula_raw):
        parts = line.split()
        qid = parts[0]
        count = int(parts[1])
        member_ids = parts[2:]
        if len(member_ids) != count:
            raise ValueError(f"{p.name}: curriculum {qid} expected {count} courses, got {len(member_ids)}")
        member_indices = tuple(course_map[cid] for cid in member_ids)
        curricula.append(Curriculum(idx=q_idx, curriculum_id=qid, course_indices=member_indices))
        for c_idx in member_indices:
            course_curricula[c_idx].append(q_idx)

    unavail_set: set[tuple[int, int]] = set()
    for line in unavail_raw:
        parts = line.split()
        if len(parts) != 3:
            raise ValueError(f"{p.name}: unexpected UNAVAILABILITY row {line!r}")
        cid = parts[0]
        day, slot = int(parts[1]), int(parts[2])
        if not (0 <= day < days and 0 <= slot < periods_per_day):
            raise ValueError(f"{p.name}: out-of-range unavailability ({day}, {slot})")
        period_idx = day * periods_per_day + slot
        unavail_set.add((course_map[cid], period_idx))
    unavailable_pairs = sorted(unavail_set)

    # Course-level conflict graph: shared teacher OR shared curriculum
    conflict_sets: list[set[int]] = [set() for _ in courses]
    by_teacher: dict[int, list[int]] = {}
    for c in courses:
        by_teacher.setdefault(c.teacher_idx, []).append(c.idx)
    for group in by_teacher.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                conflict_sets[a].add(b)
                conflict_sets[b].add(a)
    for cur in curricula:
        members = cur.course_indices
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                a, b = members[i], members[j]
                if a != b:
                    conflict_sets[a].add(b)
                    conflict_sets[b].add(a)
    course_conflicts = [sorted(s) for s in conflict_sets]

    lectures: list[Lecture] = []
    for c in courses:
        for k in range(c.num_lectures):
            lectures.append(Lecture(idx=len(lectures), course_idx=c.idx, order_in_course=k))

    return CBCTTInstance(
        name=name,
        days=days,
        periods_per_day=periods_per_day,
        courses=courses,
        rooms=rooms,
        curricula=curricula,
        lectures=lectures,
        unavailable_pairs=unavailable_pairs,
        course_conflicts=course_conflicts,
        course_curricula=course_curricula,
        room_constraints_count=len(room_cons_raw),
        min_daily_lectures=min_daily,
        max_daily_lectures=max_daily,
    )
