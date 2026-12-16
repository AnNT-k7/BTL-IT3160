from __future__ import annotations

import csv
import io
import json
import math
from pathlib import Path

from .constraints import validate_schedule
from .models import InputError, Problem, Room, Session, Slot


def _csv_rows(source: str, name: str, fields: tuple[str, ...]):
    reader = csv.DictReader(io.StringIO(source))
    if not reader.fieldnames or any(f not in reader.fieldnames for f in fields):
        missing = ', '.join(f for f in fields if f not in (reader.fieldnames or []))
        raise InputError(f'{name}: thiếu cột: {missing}')
    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise InputError(f'{name}: tên cột bị trùng')
    for line, row in enumerate(reader, 2):
        if None in row or any(value is None for value in row.values()):
            raise InputError(f'{name}:{line}: thiếu giá trị hoặc thừa cột')
        yield line, {k: v.strip() for k, v in row.items()}


def _integer(value: str, name: str, line: int, field: str, minimum: int, maximum: int | None = None) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError):
        raise InputError(f'{name}:{line} {field}: phải là số nguyên') from None
    if result < minimum or (maximum is not None and result > maximum):
        raise InputError(f'{name}:{line} {field}: ngoài khoảng hợp lệ')
    return result


def load_text(files: dict[str, str]) -> Problem:
    """Parse and validate CSV/JSON timetable problem texts into a `Problem`."""
    required = ('sessions.csv', 'rooms.csv', 'availability.csv', 'config.json')
    for name in required:
        if name not in files:
            raise InputError(f'Thiếu tệp {name}')
    try:
        config = json.loads(files['config.json'])
        days = config['days']
        periods = config['periods_per_day']
        raw_weights = config.get('weights', {})
        limit = float(config.get('time_limit_seconds', 10))
    except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise InputError(f'config.json: cấu hình không hợp lệ: {exc}') from exc

    if not isinstance(days, list) or not days or any(not isinstance(d, str) or not d for d in days) or len(days) != len(set(days)):
        raise InputError('config.json days: cần danh sách ngày khác nhau')
    if type(periods) is not int or not 1 <= periods <= 24 or not math.isfinite(limit) or limit < 0:
        raise InputError('config.json: periods_per_day hoặc time_limit_seconds không hợp lệ')
    try:
        weights = {k: float(raw_weights.get(k, 1)) for k in ('late_periods', 'student_gaps', 'preference_penalty')}
    except (AttributeError, ValueError, TypeError) as exc:
        raise InputError(f'config.json weights: {exc}') from exc
    if any(not math.isfinite(v) or v < 0 for v in weights.values()):
        raise InputError('config.json weights: phải hữu hạn và không âm')

    rooms: list[Room] = []
    seen_rooms: set[str] = set()
    for line, row in _csv_rows(files['rooms.csv'], 'rooms.csv', ('room_id', 'capacity', 'room_type')):
        rid = row['room_id']
        if not rid or rid in seen_rooms or not row['room_type']:
            raise InputError(f'rooms.csv:{line} room_id/room_type: trống hoặc trùng')
        seen_rooms.add(rid)
        rooms.append(Room(rid, _integer(row['capacity'], 'rooms.csv', line, 'capacity', 0), row['room_type']))
    if not rooms:
        raise InputError('rooms.csv: cần ít nhất một phòng')

    sessions: list[Session] = []
    seen_sessions: set[str] = set()
    for line, row in _csv_rows(
        files['sessions.csv'],
        'sessions.csv',
        ('session_id', 'course_id', 'teacher_id', 'group_id', 'size', 'duration', 'room_type'),
    ):
        sid = row['session_id']
        if not sid or sid in seen_sessions or any(not row[f] for f in ('course_id', 'teacher_id', 'group_id')):
            raise InputError(f'sessions.csv:{line} mã: trống hoặc trùng')
        seen_sessions.add(sid)
        size = _integer(row['size'], 'sessions.csv', line, 'size', 0)
        duration = _integer(row['duration'], 'sessions.csv', line, 'duration', 1, 2)
        if not any(r.capacity >= size and (not row['room_type'] or r.room_type == row['room_type']) for r in rooms):
            raise InputError(f'sessions.csv:{line} size/room_type: không có phòng phù hợp')
        sessions.append(Session(sid, row['course_id'], row['teacher_id'], row['group_id'], size, duration, row['room_type']))
    if not sessions:
        raise InputError('sessions.csv: cần ít nhất một buổi học')

    teachers = {s.teacher_id for s in sessions}
    availability: dict[tuple[str, str, int], bool] = {}
    for line, row in _csv_rows(files['availability.csv'], 'availability.csv', ('teacher_id', 'day', 'period', 'available')):
        teacher, day = row['teacher_id'], row['day']
        period = _integer(row['period'], 'availability.csv', line, 'period', 1, periods)
        if day not in days or teacher not in teachers:
            raise InputError(f'availability.csv:{line} teacher_id/day: tham chiếu không hợp lệ')
        key = (teacher, day, period)
        if key in availability or row['available'].lower() not in ('true', 'false', '1', '0'):
            raise InputError(f'availability.csv:{line} available/khóa: giá trị sai hoặc trùng')
        availability[key] = row['available'].lower() in ('true', '1')

    if not teachers <= {k[0] for k in availability}:
        missing = sorted(teachers - {k[0] for k in availability})
        raise InputError(f'sessions.csv teacher_id: không có trong availability.csv: {missing}')

    preferences: dict[tuple[str, str, int], int] = {}
    if 'preferences.csv' in files:
        for line, row in _csv_rows(files['preferences.csv'], 'preferences.csv', ('teacher_id', 'day', 'period', 'preference')):
            period = _integer(row['period'], 'preferences.csv', line, 'period', 1, periods)
            key = (row['teacher_id'], row['day'], period)
            if row['teacher_id'] not in teachers or row['day'] not in days or key in preferences:
                raise InputError(f'preferences.csv:{line} teacher_id/day: sai hoặc trùng')
            preferences[key] = _integer(row['preference'], 'preferences.csv', line, 'preference', 0, 1_000_000)

    return Problem(sessions, rooms, days, periods, availability, preferences, weights, limit)


def load_directory(path: str | Path) -> Problem:
    """Load a timetable `Problem` from a directory containing CSV and config files."""
    directory = Path(path)
    names = ('sessions.csv', 'rooms.csv', 'availability.csv', 'preferences.csv', 'config.json')
    try:
        return load_text(
            {name: (directory / name).read_text(encoding='utf-8-sig') for name in names if (directory / name).exists()}
        )
    except OSError as exc:
        raise InputError(str(exc)) from exc


def export_csv(problem: Problem, assignment: dict[str, Slot]) -> str:
    """Validate a schedule and serialize it to CSV text."""
    errors = validate_schedule(problem, assignment)
    if errors:
        raise ValueError(f'Không thể xuất lịch sai: {errors}')
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(('session_id', 'day', 'start_period', 'room_id'))
    for s in problem.sessions:
        slot = assignment[s.session_id]
        writer.writerow((s.session_id, slot.day, slot.period, slot.room_id))
    return out.getvalue()
