"""JSON projections of datasets, jobs and schedules, and the CSV exports."""
import csv
import io
import math

from timetable_ai.core import export_csv, option_groups
from timetable_ai.presenter import COLUMNS, weeks_text
from timetable_ai.lns.constraints import student_groups

from ..errors import ApiError
from ..jobs.manager import TERMINAL

TABLE_KINDS = ('sessions', 'rooms', 'availability', 'preferences', 'outages', 'locks')
FORMULA_START = ('=', '+', '-', '@', '\t', '\r')


def _groups(problem, session):
    return list(student_groups(problem, session)) or [session.group_id]


session_groups = _groups


def dataset_view(dataset, limits):
    p = dataset.problem
    ud2 = p.formulation == 'ud2'
    groups = sorted({g for s in p.sessions for g in _groups(p, s)})
    teachers = sorted({s.teacher_id for s in p.sessions})
    return {
        'id': dataset.id, 'label': dataset.label, 'source': dataset.source, 'kind': dataset.kind,
        'formulation': p.formulation,
        'summary': {'sessions': len(p.sessions), 'rooms': len(p.rooms), 'teachers': len(teachers),
                    'groups': len(groups), 'days': len(p.days), 'periods': p.periods_per_day,
                    'courses': len({s.course_id for s in p.sessions}),
                    'weekly_sessions': sum(1 for s in p.sessions if s.weeks),
                    'option_groups': len(option_groups(p))},
        'dims': {
            'days': list(p.days), 'periods_per_day': p.periods_per_day,
            'morning_periods': math.ceil(p.periods_per_day / 2),
            'rooms': [{'id': r.room_id, 'capacity': r.capacity, 'type': r.room_type} for r in p.rooms],
            'teachers': teachers, 'groups': groups,
            'courses': [{'id': c, 'sessions': n,
                         'course_name': next((s.course_name for s in p.sessions if s.course_id == c and s.course_name), '')}
                        for c, n in sorted(
                {c: sum(1 for s in p.sessions if s.course_id == c) for c in {s.course_id for s in p.sessions}}.items())],
            'sessions': [{'id': s.session_id, 'course_id': s.course_id, 'teacher_id': s.teacher_id,
                          'course_name': s.course_name, 'class_code': s.class_code, 'class_type': s.class_type,
                          'groups': _groups(p, s), 'duration': s.duration, 'size': s.size,
                          'weeks': list(s.weeks), 'section': s.section} for s in p.sessions],
            'option_groups': [{'course_id': c, 'group': g, 'sections': sorted(secs)}
                              for (c, g), secs in sorted(option_groups(p).items())],
        },
        'defaults': {
            'time_limit': min(max(1.0, float(p.time_limit_seconds)), 30.0),
            'weights': None if ud2 else {k: float(p.weights.get(k, 1.0))
                                         for k in ('late_periods', 'student_gaps', 'preference_penalty')},
        },
        'limits': {'time_limit_max': limits.solve_max, 'pool_size_max': limits.max_schedules,
                   'runs_max': limits.max_runs},
    }


def table(dataset, kind, q, offset, limit):
    if kind not in TABLE_KINDS:
        raise ApiError(404, 'not_found')
    p = dataset.problem
    if kind == 'sessions':
        columns = ['session_id', 'course_id', 'teacher_id', 'group', 'size', 'duration', 'room_type', 'weeks', 'section',
                   'course_name', 'class_code', 'class_type']
        rows = [[s.session_id, s.course_id, s.teacher_id, ', '.join(_groups(p, s)), s.size, s.duration, s.room_type,
                 weeks_text(s.weeks), s.section, s.course_name, s.class_code, s.class_type] for s in p.sessions]
    elif kind == 'rooms':
        columns = ['room_id', 'capacity', 'room_type']
        rows = [[r.room_id, r.capacity, r.room_type] for r in p.rooms]
    elif kind == 'availability':
        if p.formulation == 'ud2':
            columns = ['course_id', 'day', 'period', 'available']
            rows = [[c, d, x, False] for c, d, x in sorted(p.course_unavailability)]
        else:
            columns = ['teacher_id', 'day', 'period', 'available']
            rows = [[k[0], k[1], k[2], v] for k, v in sorted(p.availability.items())]
    elif kind == 'preferences':
        columns = ['teacher_id', 'day', 'period', 'preference']
        rows = [[k[0], k[1], k[2], v] for k, v in sorted(p.preferences.items())]
    elif kind == 'outages':
        columns = ['room_id', 'day', 'period']
        rows = [list(k) for k in sorted(p.room_unavailability)]
    else:
        columns = ['session_id', 'day', 'start_period', 'room_id']
        rows = [[sid, s.day, s.period, s.room_id] for sid, s in sorted(p.locked_sessions.items())]
    if q:
        needle = q.lower()
        rows = [row for row in rows if any(needle in str(v).lower() for v in row)]
    return {'kind': kind, 'columns': columns, 'rows': rows[offset:offset + limit], 'total': len(rows),
            'offset': offset, 'limit': limit}


def records(schedule):
    """Rows of one stored schedule: ``ScheduleView`` sessions (original text only)."""
    return schedule['view']['sessions']


def _summary(s):
    return {'rank': s['rank'], 'cost': s['cost'], 'parts': s['parts'], 'stats': s['stats'],
            'sections': s.get('sections', {}), 'chosen_classes': s['view']['chosen_classes']}


def job_view(record, manager):
    job = record.job
    view = {'id': job.id, 'dataset_id': record.dataset_id, 'state': job.state,
            'queued_position': manager.queued_position(job) if job.state == 'queued' else None,
            'elapsed': round((job.finished or __import__('time').time()) - job.started, 1) if job.started else None,
            'time_limit': record.request['options']['time_limit'], 'request': record.request,
            'error': None, 'result': None}
    if job.state == 'failed':
        view['error'] = {'code': (job.error or {}).get('code', 'crash'), 'reference': (job.error or {}).get('reference')}
    if record.error:
        view['error'] = {'code': 'invalid_schedule', 'reference': record.error}
    if job.state in TERMINAL and record.result is not None:
        result = record.result
        view['result'] = {
            'status': result['status'], 'count': len(result['schedules']), 'findings': result['findings'],
            'stats': result['stats'], 'elapsed': round(result['elapsed'], 3),
            'schedules': [_summary(s) for s in result['schedules']],
        }
    return view


def _result(record):
    if record.job.state != 'succeeded' or record.result is None:
        raise ApiError(409, 'job_not_done')
    return record.result


def schedules_page(record, offset, limit):
    result = _result(record)
    items = result['schedules'][offset:offset + limit]
    return {'total': len(result['schedules']), 'offset': offset, 'limit': limit,
            'schedules': [{**_summary(s), 'records': records(s)} for s in items]}


def _safe(value):
    text = str(value)
    return "'" + text if text.startswith(FORMULA_START) else text


def _sheet(rows):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    for row in rows:
        writer.writerow([_safe(v) for v in row])
    return '\ufeff' + out.getvalue()  # BOM so Excel opens UTF-8 Vietnamese text correctly


HEADER = ['Lịch'] + [h for h, _ in COLUMNS]


def _row(rank, r):
    values = []
    for _, name in COLUMNS:
        value = r[name]
        if name == 'groups':
            value = ', '.join(value)
        elif name == 'session_code' and not value:
            value = r['lecture']
        values.append(value)
    return [rank] + values


def export(record, name):
    result = _result(record)
    by_rank = {s['rank']: s for s in result['schedules']}
    if name == 'all.csv':
        rows = [HEADER]
        for s in result['schedules']:
            rows += [_row(s['rank'], r) for r in records(s)]
        return _sheet(rows), 'tat_ca_lich.csv'
    kind, _, rest = name.partition('-')
    try:
        rank = int(rest.removesuffix('.csv'))
    except ValueError:
        raise ApiError(404, 'not_found') from None
    if rank not in by_rank or kind not in ('sheet', 'schedule') or not name.endswith('.csv'):
        raise ApiError(404, 'not_found')
    schedule = by_rank[rank]
    if kind == 'schedule':
        text = export_csv(record.problem, schedule['assignment'])  # re-validates; importable format
        if any(cell.startswith(FORMULA_START) for line in text.splitlines() for cell in line.split(',')):
            raise ApiError(409, 'formula_confirm')
        return text, f'lich_{rank}.csv'
    rows = [HEADER] + [_row(rank, r) for r in records(schedule)]
    return _sheet(rows), f'lich_{rank}_bang_tinh.csv'


def export_pdf(record, rank, kind, key):
    from . import pdf
    result = _result(record)
    schedule = next((s for s in result['schedules'] if s['rank'] == rank), None)
    if schedule is None:
        raise ApiError(404, 'not_found')
    problem = record.problem
    rows = records(schedule)
    if kind == 'group':
        rows = [r for r in rows if key in r['groups']]
        label = f'nhóm {key}'
    elif kind == 'teacher':
        rows = [r for r in rows if r['teacher'] == key]
        label = f'giảng viên {key}'
    elif kind == 'room':
        rows = [r for r in rows if r['room'] == key]
        label = f'phòng {key}'
    else:
        label = 'toàn bộ'
    stats = schedule['stats']
    subtitle = (f"Chi phí {schedule['cost']:g} · ngày học TB {stats['school_days_avg']} · tiết trống "
                f"{stats['idle_periods']} · đổi phòng {stats['room_changes']} · {len(rows)} buổi")
    content = pdf.render(f'Lịch {rank} — {label}', subtitle, rows, list(problem.days), problem.periods_per_day,
                         math.ceil(problem.periods_per_day / 2), [s.course_id for s in problem.sessions])
    return content, f'lich_{rank}.pdf'
