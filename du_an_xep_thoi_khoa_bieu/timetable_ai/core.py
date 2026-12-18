from __future__ import annotations

import csv
import io
import json
import math
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Session:
    session_id: str
    course_id: str
    teacher_id: str
    group_id: str
    size: int
    duration: int
    room_type: str
    curriculum_ids: tuple[str, ...] = ()
    weeks: tuple[int, ...] = ()  # teaching weeks; empty = every week
    section: str = ''            # class code; sessions of one (course, group) with several sections
                                 # are alternative classes and exactly one section is scheduled
    # Display-only fields (optional input columns). The solver never reads them; the presenter
    # shows them, and an empty value is shown as empty, never invented.
    course_name: str = ''
    class_code: str = ''         # class code shown to users (defaults to ``section`` for display)
    class_type: str = ''         # e.g. LT, BT, TN, LT+BT


@dataclass(frozen=True)
class Room:
    room_id: str
    capacity: int
    room_type: str


@dataclass(frozen=True)
class Slot:
    day: str
    period: int
    room_id: str


@dataclass
class Problem:
    sessions: list[Session]
    rooms: list[Room]
    days: list[str]
    periods_per_day: int
    availability: dict[tuple[str, str, int], bool]
    preferences: dict[tuple[str, str, int], int]
    weights: dict[str, float]
    time_limit_seconds: float
    late_periods: set[int] | None = None
    room_unavailability: set[tuple[str, str, int]] = field(default_factory=set)
    locked_sessions: dict[str, Slot] = field(default_factory=dict)
    formulation: str = 'legacy'
    course_unavailability: set[tuple[str, str, int]] = field(default_factory=set)
    min_working_days: dict[str, int] = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)


class InputError(ValueError):
    pass


def _csv_rows(source, name, fields):
    reader = csv.DictReader(io.StringIO(source))
    if not reader.fieldnames or any(f not in reader.fieldnames for f in fields):
        raise InputError(f"{name}: thiếu cột: {', '.join(f for f in fields if f not in (reader.fieldnames or []))}")
    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise InputError(f'{name}: tên cột bị trùng')
    for line, row in enumerate(reader, 2):
        if None in row or any(value is None for value in row.values()):
            raise InputError(f"{name}:{line}: thiếu giá trị hoặc thừa cột")
        yield line, {k: unicodedata.normalize('NFC', v.strip()) for k, v in row.items()}


def _integer(value, name, line, field, minimum, maximum=None):
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise InputError(f"{name}:{line} {field}: phải là số nguyên") from None
    if result < minimum or (maximum is not None and result > maximum):
        raise InputError(f"{name}:{line} {field}: ngoài khoảng hợp lệ")
    return result


MAX_WEEK = 60


def parse_weeks(text: str, name: str = 'sessions.csv', line: int = 0) -> tuple[int, ...]:
    """Parse an optional week list such as ``1-8,10,12-15``; empty text means every week."""
    text = text.strip()
    if not text:
        return ()
    weeks = set()
    for part in text.replace(';', ',').split(','):
        part = part.strip()
        bounds = part.split('-')
        try:
            if len(bounds) == 1:
                low = high = int(bounds[0])
            elif len(bounds) == 2:
                low, high = int(bounds[0]), int(bounds[1])
            else:
                raise ValueError
        except ValueError:
            raise InputError(f'{name}:{line} weeks: cần dạng 1-8,10,12-15') from None
        if not 1 <= low <= high <= MAX_WEEK:
            raise InputError(f'{name}:{line} weeks: tuần phải trong khoảng 1-{MAX_WEEK}')
        weeks.update(range(low, high + 1))
    return tuple(sorted(weeks))


def load_text(files: dict[str, str]) -> Problem:
    required = ('sessions.csv', 'rooms.csv', 'availability.csv', 'config.json')
    for name in required:
        if name not in files:
            raise InputError(f"Thiếu tệp {name}")
    try:
        config = json.loads(files['config.json'])
        days = config['days']
        periods = config['periods_per_day']
        weights = config.get('weights', {})
        limit = float(config.get('time_limit_seconds', 10))
    except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise InputError(f"config.json: cấu hình không hợp lệ: {exc}") from exc
    if isinstance(days, list) and all(isinstance(d, str) for d in days):
        days = [unicodedata.normalize('NFC', d.strip()) for d in days]
    if not isinstance(days, list) or not days or any(not isinstance(d, str) or not d for d in days) or len(days) != len(set(days)):
        raise InputError('config.json days: cần danh sách ngày khác nhau')
    if type(periods) is not int or not 1 <= periods <= 24 or not math.isfinite(limit) or limit < 0:
        raise InputError('config.json: periods_per_day hoặc time_limit_seconds không hợp lệ')
    try:
        weights = {k: float(weights.get(k, 1)) for k in ('late_periods', 'student_gaps', 'preference_penalty')}
    except (AttributeError, ValueError, TypeError) as exc:
        raise InputError(f'config.json weights: {exc}') from exc
    if any(not math.isfinite(v) or v < 0 for v in weights.values()):
        raise InputError('config.json weights: phải hữu hạn và không âm')
    rooms, room_lines = [], []
    seen = set()
    for line, row in _csv_rows(files['rooms.csv'], 'rooms.csv', ('room_id', 'capacity', 'room_type')):
        rid = row['room_id']
        if not rid or rid in seen or not row['room_type']:
            raise InputError(f'rooms.csv:{line} room_id/room_type: trống hoặc trùng, phòng "{rid}"')
        seen.add(rid)
        rooms.append(Room(rid, _integer(row['capacity'], 'rooms.csv', line, 'capacity', 0), row['room_type']))
        room_lines.append(line)
    if not rooms:
        raise InputError('rooms.csv: cần ít nhất một phòng')
    lines = {('room', r.room_id): line for (line, r) in zip(room_lines, rooms)}
    sessions = []
    seen = set()
    course_names = {}
    for line, row in _csv_rows(files['sessions.csv'], 'sessions.csv', ('session_id', 'course_id', 'teacher_id', 'group_id', 'size', 'duration', 'room_type')):
        sid = row['session_id']
        if not sid or sid in seen or any(not row[f] for f in ('course_id', 'teacher_id', 'group_id')):
            raise InputError(f'sessions.csv:{line} mã: trống hoặc trùng, buổi "{sid}", học phần "{row["course_id"]}"')
        seen.add(sid)
        size = _integer(row['size'], 'sessions.csv', line, 'size', 0)
        duration = _integer(row['duration'], 'sessions.csv', line, 'duration', 1, 2)
        if duration > periods:
            raise InputError(f'sessions.csv:{line} duration: dài hơn số tiết trong ngày ({periods})')
        if not any(r.capacity >= size and (not row['room_type'] or r.room_type == row['room_type']) for r in rooms):
            raise InputError(f'sessions.csv:{line} size/room_type: không có phòng phù hợp')
        weeks = parse_weeks(row.get('weeks', ''), 'sessions.csv', line)
        section = row.get('section', '') or ''
        if len(section) > 64:
            raise InputError(f'sessions.csv:{line} section: dài quá 64 ký tự')
        extra = {k: row.get(k, '') or '' for k in ('course_name', 'class_code', 'class_type')}
        for key, value in extra.items():
            if len(value) > 200:
                raise InputError(f'sessions.csv:{line} {key}: dài quá 200 ký tự')
        name = extra['course_name']
        if name:
            first = course_names.setdefault(row['course_id'], (name, line))
            if first[0] != name:
                raise InputError(f'sessions.csv:{line} course_name: học phần {row["course_id"]} có tên "{name}" khác '
                                 f'tên "{first[0]}" ở dòng {first[1]}')
        lines[('session', sid)] = line
        sessions.append(Session(sid, row['course_id'], row['teacher_id'], row['group_id'], size, duration, row['room_type'],
                                weeks=weeks, section=section, **extra))
    if not sessions:
        raise InputError('sessions.csv: cần ít nhất một buổi học')
    mixed = {}
    for s in sessions:
        mixed.setdefault((s.course_id, s.group_id), set()).add(bool(s.section))
    bad = sorted(f'{c}/{g}' for (c, g), kinds in mixed.items() if kinds == {True, False})
    if bad:
        raise InputError('sessions.csv section: trong một học phần của một nhóm, hoặc mọi buổi có mã lớp hoặc '
                         'không buổi nào có: ' + ', '.join(bad[:10]))
    availability = {}
    teachers = {s.teacher_id for s in sessions}
    for line, row in _csv_rows(files['availability.csv'], 'availability.csv', ('teacher_id', 'day', 'period', 'available')):
        teacher, day = row['teacher_id'], row['day']
        period = _integer(row['period'], 'availability.csv', line, 'period', 1, periods)
        if day not in days or teacher not in teachers:
            raise InputError(f'availability.csv:{line} teacher_id/day: tham chiếu không hợp lệ, giảng viên "{teacher}", ngày "{day}"')
        key = (teacher, day, period)
        if key in availability or row['available'].lower() not in ('true', 'false', '1', '0'):
            raise InputError(f'availability.csv:{line} available/khóa: giá trị sai hoặc trùng')
        availability[key] = row['available'].lower() in ('true', '1')
    if not teachers <= {k[0] for k in availability}:
        missing = sorted(teachers - {k[0] for k in availability})
        raise InputError(f'sessions.csv teacher_id: không có trong availability.csv: {missing}')
    preferences = {}
    if 'preferences.csv' in files:
        for line, row in _csv_rows(files['preferences.csv'], 'preferences.csv', ('teacher_id', 'day', 'period', 'preference')):
            period = _integer(row['period'], 'preferences.csv', line, 'period', 1, periods)
            key = (row['teacher_id'], row['day'], period)
            if row['teacher_id'] not in teachers or row['day'] not in days or key in preferences:
                raise InputError(f'preferences.csv:{line} teacher_id/day: sai hoặc trùng')
            preferences[key] = _integer(row['preference'], 'preferences.csv', line, 'preference', 0, 1_000_000)
    late = config.get('late_periods', list(range(max(1, periods - 1), periods + 1)))
    if not isinstance(late, list) or any(type(p) is not int or not 1 <= p <= periods for p in late) or len(late) != len(set(late)):
        raise InputError('config.json late_periods: cần danh sách tiết khác nhau trong khoảng hợp lệ')
    blocked = set()
    if 'room_unavailability.csv' in files:
        for line, row in _csv_rows(files['room_unavailability.csv'], 'room_unavailability.csv', ('room_id', 'day', 'period')):
            period = _integer(row['period'], 'room_unavailability.csv', line, 'period', 1, periods)
            key = (row['room_id'], row['day'], period)
            if row['room_id'] not in {r.room_id for r in rooms} or row['day'] not in days or key in blocked:
                raise InputError(f'room_unavailability.csv:{line}: tham chiếu sai hoặc trùng')
            blocked.add(key)
    locked = import_csv(files['locked_sessions.csv'], 'locked_sessions.csv') if 'locked_sessions.csv' in files else {}
    by_id = {s.session_id: s for s in sessions}
    unknown = sorted(locked.keys() - by_id.keys())
    if unknown:
        raise InputError(f'locked_sessions.csv: mã buổi không tồn tại: {unknown}')
    room_ids = {r.room_id for r in rooms}
    for sid, slot in locked.items():
        # Structural checks only: a lock that conflicts with an outage, capacity or
        # availability is kept and reported as UNSAT, never silently dropped.
        if slot.day not in days or slot.period + by_id[sid].duration - 1 > periods or slot.room_id not in room_ids:
            raise InputError(f'locked_sessions.csv: vị trí không hợp lệ cho {sid} (ngày, tiết kết thúc hoặc phòng)')
    return Problem(sessions, rooms, days, periods, availability, preferences, weights, limit, set(late), blocked, locked,
                   metadata={'lines': lines})


def load_directory(path: str | Path) -> Problem:
    directory = Path(path)
    if directory.is_file() and directory.suffix.lower() in ('.ectt', '.ctt'):
        from .cbctt import load_cbctt
        return load_cbctt(directory)
    names = ('sessions.csv', 'rooms.csv', 'availability.csv', 'preferences.csv', 'config.json',
             'room_unavailability.csv', 'locked_sessions.csv')
    try:
        return load_text({name: (directory / name).read_text(encoding='utf-8-sig') for name in names if (directory / name).exists()})
    except OSError as exc:
        raise InputError(str(exc)) from exc


def option_groups(problem: Problem) -> dict[tuple[str, str], dict[str, list[str]]]:
    """{(course, group): {section: [session ids]}} for every (course, group) offering two or more
    alternative classes. Exactly one section of each is scheduled; a single section is simply required."""
    found = {}
    for s in problem.sessions:
        if s.section:
            found.setdefault((s.course_id, s.group_id), {}).setdefault(s.section, []).append(s.session_id)
    return {key: sections for key, sections in found.items() if len(sections) > 1}


def section_errors(problem: Problem, assignment: dict[str, Slot]) -> list[str]:
    """Each option group must have exactly one section, scheduled completely."""
    errors = []
    for (course, group), sections in sorted(option_groups(problem).items()):
        used = sorted(sec for sec, ids in sections.items() if any(sid in assignment for sid in ids))
        if len(used) != 1:
            errors.append(f'section_choice:{course}:{group}:{len(used)}')
        else:
            errors += [f'missing:{sid}' for sid in sections[used[0]] if sid not in assignment]
    return errors


def scheduled_problem(problem: Problem, assignment: dict[str, Slot]) -> Problem:
    """The problem restricted to the classes chosen in ``assignment`` (unchanged without sections)."""
    groups = option_groups(problem)
    if not groups:
        return problem
    optional = {sid for sections in groups.values() for ids in sections.values() for sid in ids}
    sessions = [s for s in problem.sessions if s.session_id not in optional or s.session_id in assignment]
    keep = {s.session_id for s in sessions}
    from dataclasses import replace
    return replace(problem, sessions=sessions,
                   locked_sessions={k: v for k, v in problem.locked_sessions.items() if k in keep})


def available(problem: Problem, session: Session, day: str, period: int) -> bool:
    return (problem.availability.get((session.teacher_id, day, period), False)
            and (session.course_id, day, period) not in problem.course_unavailability)


def domain(problem: Problem, session: Session, deadline: float | None = None) -> list[Slot]:
    values = []
    for day in problem.days:
        for period in range(1, problem.periods_per_day - session.duration + 2):
            for room in problem.rooms:
                if deadline is not None and time.perf_counter() >= deadline:
                    raise TimeoutError('Hết thời gian khi tạo miền giá trị')
                if ((problem.formulation == 'ud2' or room.capacity >= session.size)
                        and (not session.room_type or room.room_type == session.room_type)
                        and all(available(problem, session, day, p)
                                for p in range(period, period + session.duration))):
                    slot = Slot(day, period, room.room_id)
                    if any((room.room_id, day, p) in problem.room_unavailability for p in range(period, period + session.duration)):
                        continue
                    if session.session_id in problem.locked_sessions and slot != problem.locked_sessions[session.session_id]:
                        continue
                    values.append(slot)
    return values


def share_weeks(a: Session, b: Session) -> bool:
    """Sessions with explicit, disjoint week lists never meet even at the same weekly time."""
    return not a.weeks or not b.weeks or not set(a.weeks).isdisjoint(b.weeks)


def overlap(a: Session, av: Slot, b: Session, bv: Slot) -> bool:
    return (av.day == bv.day and av.period < bv.period + b.duration and bv.period < av.period + a.duration
            and share_weeks(a, b))


def build_domains(problem, sessions, deadline=None):
    """Share initial UD2 domains of equivalent lectures within a single solve.

    Propagation replaces lists, never mutates them. No caching across edits/runs.
    """
    cache, result = {}, []
    for s in sessions:
        if deadline is not None and time.perf_counter() >= deadline:
            raise TimeoutError('Domain construction time limit')
        key = (s.course_id, s.teacher_id, s.size, s.duration, s.room_type,
               problem.locked_sessions.get(s.session_id))
        if problem.formulation != 'ud2' or key not in cache:
            values = domain(problem, s, deadline)
            if problem.formulation == 'ud2':
                cache[key] = values
        else:
            values = cache[key]
        result.append(values)
    return result


def conflict(a: Session, av: Slot, b: Session, bv: Slot) -> bool:
    return overlap(a, av, b, bv) and (av.room_id == bv.room_id or a.teacher_id == b.teacher_id
            or a.group_id == b.group_id or any(c in b.curriculum_ids for c in a.curriculum_ids))


def validate_schedule(problem: Problem, assignment: dict[str, Slot]) -> list[str]:
    errors = section_errors(problem, assignment)
    problem = scheduled_problem(problem, assignment)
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
        if sid in problem.locked_sessions and slot != problem.locked_sessions[sid]:
            errors.append(f'locked:{sid}')
        if any((slot.room_id, slot.day, p) in problem.room_unavailability for p in range(slot.period, slot.period + s.duration)):
            errors.append(f'room_unavailable:{sid}')
        room = rooms.get(slot.room_id)
        if room is None or (problem.formulation != 'ud2' and room.capacity < s.size) or (s.room_type and room.room_type != s.room_type):
            errors.append(f'room:{sid}')
        if slot.day not in problem.days or slot.period < 1 or slot.period + s.duration - 1 > problem.periods_per_day:
            errors.append(f'time:{sid}')
        elif any(not available(problem, s, slot.day, p) for p in range(slot.period, slot.period + s.duration)):
            errors.append(f'availability:{sid}')
    ordered = [(s, assignment[s.session_id]) for s in problem.sessions if s.session_id in assignment]
    for i, (a, av) in enumerate(ordered):
        for b, bv in ordered[i + 1:]:
            if overlap(a, av, b, bv):
                for kind, same in (('room', av.room_id == bv.room_id), ('teacher', a.teacher_id == b.teacher_id), ('group', a.group_id == b.group_id)):
                    if same:
                        errors.append(f'{kind}_conflict:{a.session_id}:{b.session_id}')
                if any(c in b.curriculum_ids for c in a.curriculum_ids):
                    errors.append(f'curriculum_conflict:{a.session_id}:{b.session_id}')
    return sorted(errors)


def explain_slot(problem: Problem, assignment: dict[str, Slot], session_id: str, slot: Slot,
                 label=None) -> list[str]:
    """Explain why moving one session to a proposed slot would be invalid.

    ``label(kind, value)`` formats entity references (``refs``); default: the value itself."""
    from .refs import plain
    L = label or plain
    sessions = {s.session_id: s for s in problem.sessions}
    rooms = {r.room_id: r for r in problem.rooms}
    if session_id not in sessions:
        return [f'Không có buổi {L("s", session_id)}']
    session = sessions[session_id]
    sid, rid, day = L('s', session_id), L('r', slot.room_id), L('d', slot.day)
    reasons = []
    if session_id in problem.locked_sessions and slot != problem.locked_sessions[session_id]:
        lock = problem.locked_sessions[session_id]
        reasons.append(f'Buổi {sid} bị khóa tại {L("d", lock.day)} tiết {lock.period} phòng {L("r", lock.room_id)}')
    room = rooms.get(slot.room_id)
    if room is None:
        reasons.append(f'Phòng {rid} không tồn tại')
    else:
        if problem.formulation != 'ud2' and room.capacity < session.size:
            reasons.append(f'Phòng {rid} chỉ chứa {room.capacity}/{session.size} sinh viên')
        if session.room_type and room.room_type != session.room_type:
            reasons.append(f'Phòng {rid} không đúng loại {L("y", session.room_type)}')
    if slot.day not in problem.days or slot.period < 1 or slot.period + session.duration - 1 > problem.periods_per_day:
        reasons.append('Buổi học vượt ra ngoài khung thời gian của tuần')
        return reasons
    for period in range(slot.period, slot.period + session.duration):
        if (slot.room_id, slot.day, period) in problem.room_unavailability:
            reasons.append(f'Phòng {rid} không khả dụng {day} tiết {period} cho buổi {sid}')
        if not available(problem, session, slot.day, period):
            if (session.course_id, slot.day, period) in problem.course_unavailability:
                reasons.append(f'Học phần {L("c", session.course_id)} không được xếp {day} tiết {period}')
            else:
                reasons.append(f'Giảng viên {L("t", session.teacher_id)} không rảnh {day} tiết {period}')
    for other_id, other_slot in assignment.items():
        if other_id == session_id or other_id not in sessions:
            continue
        other = sessions[other_id]
        if not overlap(session, slot, other, other_slot):
            continue
        first = max(slot.period, other_slot.period)
        last = min(slot.period + session.duration, other_slot.period + other.duration) - 1
        when = f'{day} tiết {first}' + (f'-{last}' if last > first else '')
        oid = L('s', other_id)
        if slot.room_id == other_slot.room_id:
            reasons.append(f'Trùng phòng {rid} với buổi {oid} ({when})')
        if session.teacher_id == other.teacher_id:
            reasons.append(f'Trùng giảng viên {L("t", session.teacher_id)} với buổi {oid} ({when})')
        if session.group_id == other.group_id:
            if problem.formulation == 'ud2':
                reasons.append(f'Trùng môn {L("c", session.course_id)} với buổi {oid} ({when})')
            else:
                reasons.append(f'Trùng nhóm {L("g", session.group_id)} với buổi {oid} ({when})')
        shared = set(session.curriculum_ids).intersection(other.curriculum_ids)
        if shared:
            names = ', '.join(L('q', c) for c in sorted(shared))
            reasons.append(f'Trùng curriculum {names} với buổi {oid} ({when})')
    return reasons


def score(problem: Problem, assignment: dict[str, Slot]) -> dict[str, float]:
    errors = validate_schedule(problem, assignment)
    if errors:
        raise ValueError(f'Không chấm lịch sai: {errors}')
    problem = scheduled_problem(problem, assignment)
    if problem.formulation == 'ud2':
        from .cbctt import score_parts
        return score_parts(problem, assignment)
    late = gaps = pref = 0
    group_periods = {}
    for s in problem.sessions:
        slot = assignment[s.session_id]
        for p in range(slot.period, slot.period + s.duration):
            late += (p > problem.periods_per_day - 2 if problem.late_periods is None else p in problem.late_periods)
            group_periods.setdefault((s.group_id, slot.day), set()).add(p)
            pref += problem.preferences.get((s.teacher_id, slot.day, p), 0)
    for occupied in group_periods.values():
        gaps += max(occupied) - min(occupied) + 1 - len(occupied)
    parts = {'late_periods': late, 'student_gaps': gaps, 'preference_penalty': pref}
    return {**parts, 'total': sum(problem.weights.get(k, 1.0) * v for k, v in parts.items())}


def export_csv(problem: Problem, assignment: dict[str, Slot]) -> str:
    errors = validate_schedule(problem, assignment)
    if errors:
        raise ValueError(f'Không thể xuất lịch sai: {errors}')
    problem = scheduled_problem(problem, assignment)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(('session_id', 'day', 'start_period', 'room_id'))
    for s in problem.sessions:
        slot = assignment[s.session_id]
        writer.writerow((s.session_id, slot.day, slot.period, slot.room_id))
    return out.getvalue()


def import_csv(text: str, name: str = 'schedule.csv') -> dict[str, Slot]:
    result = {}
    for line, row in _csv_rows(text, name, ('session_id', 'day', 'start_period', 'room_id')):
        sid = row['session_id']
        if not sid or sid in result or not row['day'] or not row['room_id']:
            raise InputError(f'{name}:{line} session_id/day/room_id: trống hoặc trùng')
        result[sid] = Slot(row['day'], _integer(row['start_period'], name, line, 'start_period', 1), row['room_id'])
    return result
