"""Small in-memory instances and a brute-force reference (test-only)."""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import paths  # noqa: E402,F401
from timetable_ai.core import domain, import_csv, load_directory, load_text, validate_schedule  # noqa: E402

LEGACY = paths.CORE_PROJECT / '../data-collected/03-application-data'


def make_problem(sessions, rooms=(('R1', 50, 'normal'),), days=('T2',), periods=4, unavailable=(),
                 preferences=(), late=None, outages=(), locks=(), weights=None):
    """sessions: (sid, teacher, group, duration) or (sid, teacher, group, duration, size, type)."""
    rows = ['session_id,course_id,teacher_id,group_id,size,duration,room_type']
    teachers = []
    for s in sessions:
        sid, teacher, group, duration = s[:4]
        size = s[4] if len(s) > 4 else 10
        rtype = s[5] if len(s) > 5 else 'normal'
        rows.append(f'{sid},C{sid},{teacher},{group},{size},{duration},{rtype}')
        if teacher not in teachers:
            teachers.append(teacher)
    avail = ['teacher_id,day,period,available']
    for t in teachers:
        for d in days:
            for p in range(1, periods + 1):
                avail.append(f'{t},{d},{p},{"false" if (t, d, p) in unavailable else "true"}')
    files = {
        'sessions.csv': '\n'.join(rows) + '\n',
        'rooms.csv': 'room_id,capacity,room_type\n' + ''.join(f'{r},{c},{t}\n' for r, c, t in rooms),
        'availability.csv': '\n'.join(avail) + '\n',
        'config.json': json.dumps({'days': list(days), 'periods_per_day': periods,
                                   'late_periods': list(late if late is not None else [periods]),
                                   'weights': weights or {'late_periods': 1, 'student_gaps': 1,
                                                          'preference_penalty': 1},
                                   'time_limit_seconds': 5}),
    }
    if preferences:
        files['preferences.csv'] = 'teacher_id,day,period,preference\n' + ''.join(
            f'{t},{d},{p},{v}\n' for t, d, p, v in preferences)
    if outages:
        files['room_unavailability.csv'] = 'room_id,day,period\n' + ''.join(f'{r},{d},{p}\n' for r, d, p in outages)
    if locks:
        files['locked_sessions.csv'] = 'session_id,day,start_period,room_id\n' + ''.join(
            f'{s},{d},{p},{r}\n' for s, d, p, r in locks)
    return load_text(files)


def schedule(text_rows):
    return import_csv('session_id,day,start_period,room_id\n' + ''.join(f'{r}\n' for r in text_rows))


def brute_force(problem, model):
    """All valid complete assignments -> list of (objective tuple, assignment)."""
    domains = [domain(problem, s) for s in problem.sessions]
    out = []
    for combo in itertools.product(*domains):
        assignment = {s.session_id: v for s, v in zip(problem.sessions, combo)}
        if not validate_schedule(problem, assignment):
            out.append((model.evaluate(assignment), assignment))
    return out


def legacy(name):
    return load_directory(LEGACY / name)
