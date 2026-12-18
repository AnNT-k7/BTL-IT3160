"""Test inputs.

The project keeps no generated or hand-written datasets on disk; the only stored data are the CB-CTT instances
published with "Revisiting local search for Curriculum-Based Course Timetabling" (Computers & Operations Research,
2026) under ``data-collected/08-cbctt-2026``. Algorithm tests run on those (``paper``). Tests of the project's own
CSV format build a small input in memory (``csv_files``); nothing is written to the data folders.
"""
import copy
import json
import random
from functools import lru_cache

from data_paths import DATA_ROOT
from timetable_ai.cbctt import load_cbctt
from timetable_ai.core import load_text

PAPER = DATA_ROOT / '08-cbctt-2026' / 'instances'
TIGHT = DATA_ROOT / '09-cbctt-ta-protocol' / 'tight'
DAYS = ['T2', 'T3', 'T4', 'T5', 'T6']


@lru_cache(maxsize=None)
def _paper(path):
    return load_cbctt(str(path))


def paper(name):
    """A paper instance, e.g. ``paper('comp/comp01')``; a fresh copy each call."""
    return copy.deepcopy(_paper(PAPER / f'{name}.ectt'))


def paper_text(name):
    return (PAPER / f'{name}.ectt').read_text(encoding='utf-8')


def csv_files(groups=4, per_group=5, seed=0, overload=False):
    """An in-memory dataset in the project's CSV/JSON format (5 days x 6 periods, 1- and 2-period sessions).

    ``overload=True`` gives teacher GV01 more teaching periods than free periods, so the instance is infeasible.
    """
    rng = random.Random(seed)
    teachers = ['GV01'] if overload else [f'GV{t:02d}' for t in range(1, groups + 3)]
    sessions = ['session_id,course_id,teacher_id,group_id,size,duration,room_type']
    index = 0
    for g in range(groups):
        for item in range(per_group):
            index += 1
            teacher = 'GV01' if overload else teachers[index % len(teachers)]
            sessions.append(f'S{index:02d},HP{item + 1:02d},{teacher},NH{g + 1:02d},{35 + 5 * (g % 3)},'
                            f'{2 if item % 2 == 0 else 1},normal')
    rooms = ['room_id,capacity,room_type'] + [f'P{r:02d},60,normal' for r in range(1, max(4, groups) + 1)]
    availability = ['teacher_id,day,period,available']
    preferences = ['teacher_id,day,period,preference']
    for teacher in teachers:
        for day in DAYS:
            for period in range(1, 7):
                if overload and teacher == 'GV01':
                    free = day == 'T2' and period <= 4
                else:
                    free = (teacher, day, period) == ('GV01', 'T2', 1) or rng.random() > 0.15
                availability.append(f'{teacher},{day},{period},{str(free).lower()}')
                if rng.random() < 0.2:
                    preferences.append(f'{teacher},{day},{period},{rng.randrange(1, 4)}')
    config = {'days': DAYS, 'periods_per_day': 6, 'late_periods': [5, 6], 'time_limit_seconds': 10,
              'weights': {'late_periods': 1, 'student_gaps': 1, 'preference_penalty': 1}}
    return {'sessions.csv': '\n'.join(sessions) + '\n', 'rooms.csv': '\n'.join(rooms) + '\n',
            'availability.csv': '\n'.join(availability) + '\n', 'preferences.csv': '\n'.join(preferences) + '\n',
            'config.json': json.dumps(config)}


def csv_problem(**kw):
    return load_text(csv_files(**kw))
