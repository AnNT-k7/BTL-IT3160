from __future__ import annotations

from pathlib import Path

from .models import CBCTTInstance, CBCTTSolution


def read_sol(path: str | Path, instance: CBCTTInstance) -> tuple[CBCTTSolution, list[str]]:
    """Read an ITC-2007 `.sol` file (`<CourseID> <RoomID> <Day> <Period>`)."""
    course_map = {c.course_id: c.idx for c in instance.courses}
    room_map = {r.room_id: r.idx for r in instance.rooms}

    per_course: dict[int, list[tuple[int, int]]] = {c.idx: [] for c in instance.courses}
    parse_errors: list[str] = []

    text = Path(path).read_text(encoding="utf-8-sig")
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 4:
            parse_errors.append(f"line {lineno}: expected 4 fields, got {len(parts)}: {line!r}")
            continue
        cid, rid, day_s, slot_s = parts
        if cid not in course_map:
            parse_errors.append(f"line {lineno}: unknown course {cid!r}")
            continue
        if rid not in room_map:
            if f"r{rid}" in room_map:
                rid = f"r{rid}"
            else:
                parse_errors.append(f"line {lineno}: unknown room {rid!r}")
                continue
        try:
            day = int(day_s)
            slot = int(slot_s)
        except ValueError:
            parse_errors.append(f"line {lineno}: non-integer day/period {day_s!r} {slot_s!r}")
            continue
        if not (0 <= day < instance.days and 0 <= slot < instance.periods_per_day):
            parse_errors.append(f"line {lineno}: out-of-bounds day={day} slot={slot}")
            continue
        per_course[course_map[cid]].append((instance.day_slot_to_period(day, slot), room_map[rid]))

    lecture_period = [-1] * instance.num_lectures
    lecture_room = [-1] * instance.num_lectures
    cursors: dict[int, int] = {c.idx: 0 for c in instance.courses}
    sorted_lists = {c_idx: sorted(entries) for c_idx, entries in per_course.items()}
    for lec in instance.lectures:
        k = cursors[lec.course_idx]
        cursors[lec.course_idx] = k + 1
        entries = sorted_lists[lec.course_idx]
        if k < len(entries):
            lecture_period[lec.idx] = entries[k][0]
            lecture_room[lec.idx] = entries[k][1]
    for c in instance.courses:
        if len(sorted_lists[c.idx]) != c.num_lectures:
            parse_errors.append(
                f"course {c.course_id}: expected {c.num_lectures} lectures in .sol, got {len(sorted_lists[c.idx])}"
            )
    return CBCTTSolution(lecture_period=lecture_period, lecture_room=lecture_room), parse_errors


def write_sol(path: str | Path, instance: CBCTTInstance, solution: CBCTTSolution) -> None:
    """Write a solution in standard ITC-2007 `.sol` format (`<CourseID> <RoomID> <Day> <Period>`)."""
    lines: list[str] = []
    for lec in instance.lectures:
        p = solution.lecture_period[lec.idx]
        r = solution.lecture_room[lec.idx]
        if p < 0 or r < 0:
            continue
        day, slot = instance.period_to_day_slot(p)
        course = instance.courses[lec.course_idx]
        room = instance.rooms[r]
        lines.append(f"{course.course_id} {room.room_id} {day} {slot}")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
