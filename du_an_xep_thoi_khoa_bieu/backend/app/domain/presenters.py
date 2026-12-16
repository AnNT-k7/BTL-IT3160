"""Pure functions that turn engine results into user-facing view data and exports.

No function returns exception text, Python reprs, violation codes, solver counters,
module names or file-system paths. Moved from the retired ``timetable_ui.presenters``;
the Streamlit-only week grid and Markdown day blocks were dropped (the React views
render records from ``schedule_records``).
"""
import csv
import io
import re

from .copytext import t
from .state import FRESH
from .uploads import DATA_FILES

STATES = ('NO_DATA', 'INPUT_INVALID', 'NOT_RUN', 'STALE', 'FEASIBLE_LOCAL', 'FEASIBLE_OPTIMAL',
          'FEASIBLE_INCUMBENT', 'UNSAT', 'TIMEOUT', 'SYSTEM_ERROR', 'INVALID_RESULT')



# ---------------------------------------------------------------- outcome

def outcome_state(mode, result, *, stale=False, numeric_ok=True, valid=True):
    """Map a backend result to one of ``STATES`` without overclaiming.

    FRESH schedules are never called optimal. REPAIR is "least disruption" only
    when the complete search finished (``optimal``) and the numbers are exact.
    UNSAT comes only from the backend; TIMEOUT without a schedule is unknown.
    """
    if result is None:
        return 'NOT_RUN'
    if stale:
        return 'STALE'
    status = result['status']
    if status == 'UNSAT':
        return 'UNSAT'
    if status == 'TIMEOUT' or not result.get('assignment'):
        return 'TIMEOUT' if status == 'TIMEOUT' else 'INVALID_RESULT'
    if not valid:
        return 'INVALID_RESULT'
    if mode == FRESH:
        return 'FEASIBLE_LOCAL'
    return 'FEASIBLE_OPTIMAL' if result.get('optimal') and numeric_ok else 'FEASIBLE_INCUMBENT'


def outcome_copy(state):
    return {part: t(f'outcome.{state}.{part}') for part in ('title', 'meaning', 'next')}


# ---------------------------------------------------------------- formatting

def number(value):
    if value is None:
        return '—'
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f'{value:g}' if isinstance(value, float) else str(value)


def format_slot(slot):
    if slot is None:
        return '—'
    return t('view.slot', day=slot.day, period=slot.period, room=slot.room_id)


def describe_proposal(diff):
    """Human text for a structured adjustment diff (never the backend's tuple text)."""
    lines = [t('suggest.item.unlock', session=sid) for sid in diff['unlock']]
    lines += [t('suggest.item.open_room', room=room, day=day, period=period) for room, day, period in diff['open_room']]
    lines += [t('suggest.item.open_availability', teacher=teacher, day=day, period=period)
              for teacher, day, period in diff['open_availability']]
    return '; '.join(lines)


JARGON = (('theo ràng buộc đơn biến', 'khi xét riêng điều kiện của buổi này'),
          ('tiết-phòng', 'lượt phòng theo tiết'))


def plain_message(message):
    """Replace remaining engine jargon in diagnostic sentences (Vietnamese text only)."""
    for old, new in JARGON:
        message = message.replace(old, new)
    return message


def quality(problem, score_parts):
    if not score_parts:
        return None
    result = {'late': score_parts['late_periods'], 'gaps': score_parts['student_gaps'],
              'preference': score_parts['preference_penalty'], 'total': score_parts['total']}
    if problem.formulation == 'ud2':
        result.update(formulation='ud2', **{k: score_parts[k] for k in
                      ('room_capacity', 'room_stability', 'min_working_days', 'isolated_lectures')})
    return result


def change_counts(changes):
    if not changes:
        return None
    rows = changes['rows']
    return {'kept': sum(r['kind'] == 'unchanged' for r in rows), 'moved': changes['changed_sessions'],
            'cost': changes['change_cost'], 'added': sum(r['kind'] == 'added' for r in rows),
            'removed': sum(r['kind'] == 'removed' for r in rows)}


CHANGE_KIND = {'unchanged': 'change.retained', 'changed': 'change.moved', 'added': 'change.added',
               'removed': 'change.removed'}


def change_rows(changes):
    yes = t('change.flag')
    return [{t('view.session'): r['session_id'], t('change.status'): t(CHANGE_KIND[r['kind']]),
             t('change.before'): format_slot(r['before']), t('change.after'): format_slot(r['after']),
             t('change.col.day'): yes if r['day'] else '', t('change.col.period'): yes if r['period'] else '',
             t('change.col.room'): yes if r['room'] else '', t('change.col.cost'): number(r['cost'])}
            for r in changes['rows']]


# ---------------------------------------------------------------- schedule views

def schedule_records(problem, assignment, locked=(), changed=()):
    sessions = {s.session_id: s for s in problem.sessions}
    records = []
    for sid, slot in sorted(assignment.items()):
        session = sessions.get(sid)
        if session is None:
            continue  # Removed sessions are listed in the change table instead.
        marks = []
        if sid in locked:
            marks.append(t('view.locked_mark'))
        if sid in changed:
            marks.append(t('view.changed_mark'))
        records.append({'session': sid, 'course': session.course_id, 'day': slot.day, 'period': slot.period,
                        'duration': session.duration, 'room': slot.room_id, 'teacher': session.teacher_id,
                        'group': ', '.join(session.curriculum_ids) if problem.formulation == 'ud2' else session.group_id,
                        'marks': ' '.join(marks)})
    return records


def record_rows(records):
    return [{t('view.session'): r['session'], t('view.col.course'): r['course'], t('view.day'): r['day'],
             t('view.col.start'): r['period'], t('view.col.duration'): r['duration'], t('view.col.room'): r['room'],
             t('view.col.teacher'): r['teacher'], t('view.col.group'): r['group'], t('view.col.marks'): r['marks']}
            for r in records]


def day_list(problem, records):
    order = {day: index for index, day in enumerate(problem.days)}
    return record_rows(sorted(records, key=lambda r: (order.get(r['day'], len(order)), r['period'], r['session'])))


# ---------------------------------------------------------------- exports

FORMULA_RISK = re.compile(r'^[\s\x00-\x1f]*[=+\-@]')


def formula_risk(value):
    return isinstance(value, str) and (bool(FORMULA_RISK.match(value)) or value[:1] in ('\t', '\r'))


def spreadsheet_cell(value):
    """Neutralise text a spreadsheet could evaluate as a formula (numbers are kept)."""
    return "'" + value if formula_risk(value) else value


def spreadsheet_csv(rows):
    if not rows:
        return ''
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator='\n')
    writer.writeheader()
    for row in rows:
        writer.writerow({key: spreadsheet_cell(value) for key, value in row.items()})
    return '﻿' + out.getvalue()  # BOM so spreadsheet apps detect UTF-8 Vietnamese text


def has_formula_risk(problem, assignment):
    values = [sid for sid in assignment] + [slot.day for slot in assignment.values()]
    values += [slot.room_id for slot in assignment.values()]
    return any(formula_risk(v) for v in values)


def user_report(*, task, source, state, quality_values, counts, elapsed, sessions):
    texts = outcome_copy(state)
    lines = [t('export.report.title'), t('export.report.notice'), '',
             t('export.report.task', task=task), t('export.report.source', source=source),
             t('export.report.outcome', title=texts['title']), t('export.report.meaning', meaning=texts['meaning']),
             t('export.report.sessions', count=sessions)]
    if quality_values:
        if quality_values.get('formulation') == 'ud2':
            lines.append(t('ud2.report', capacity=number(quality_values['room_capacity']),
                           stability=number(quality_values['room_stability']), days=number(quality_values['min_working_days']),
                           isolated=number(quality_values['isolated_lectures']), total=number(quality_values['total'])))
        else:
            lines.append(t('export.report.quality', late=number(quality_values['late']), gaps=number(quality_values['gaps']),
                           preference=number(quality_values['preference'])))
    if counts:
        lines.append(t('export.report.changes', kept=counts['kept'], moved=counts['moved'], cost=number(counts['cost']),
                       added=counts['added'], removed=counts['removed']))
    if elapsed is not None:
        lines.append(t('export.report.elapsed', seconds=f'{elapsed:.1f}'))
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------- input errors

FIELDS = {'session_id', 'course_id', 'teacher_id', 'group_id', 'size', 'duration', 'room_type', 'room_id',
          'capacity', 'day', 'period', 'available', 'preference', 'start_period', 'days', 'periods_per_day',
          'weights', 'time_limit_seconds', 'late_periods'}
_FILE = re.compile(r'^(?P<file>[a-z_]+\.(?:csv|json))(?::(?P<line>\d+))?')


def _fields(text):
    found = []
    for token in re.split(r'[\s,/:\[\]\'"]+', text):
        if token in FIELDS and token not in found:
            found.append(token)
    return ', '.join(found)


def input_error(message, reference, *, previous=False):
    """Map a loader error message to allow-listed copy; never return the message itself.

    Only a supported filename, an integer row and known column names can reach the
    output. Anything unrecognised becomes the generic message with a reference.
    """
    if previous:
        return t('error.input.previous')
    message = str(message)
    if message.startswith('Thiếu tệp '):
        name = message[len('Thiếu tệp '):].strip()
        return t('error.input.missing_file', filename=name) if name in DATA_FILES else t('error.input.default', reference=reference)
    match = _FILE.match(message)
    if not match or match.group('file') not in DATA_FILES + ('schedule.csv',):
        return t('error.input.default', reference=reference)
    name, line = match.group('file'), match.group('line')
    rest = message[match.end():]
    field = _fields(rest)
    if name == 'config.json':
        return t('error.input.config')
    if 'thiếu cột' in rest:
        return t('error.input.missing_field', filename=name, field=field or '—')
    if 'tên cột bị trùng' in rest:
        return t('error.input.duplicate_field', filename=name)
    if 'cần ít nhất' in rest:
        return t('error.input.empty_file', filename=name)
    if 'không có trong availability.csv' in rest:
        return t('error.input.teacher_without_availability')
    if 'mã buổi không tồn tại' in rest:
        return t('error.input.unknown_session', filename=name)
    if 'vị trí không hợp lệ' in rest:
        return t('error.input.lock_position')
    if line is None:
        return t('error.input.default', reference=reference)
    if 'thiếu giá trị hoặc thừa cột' in rest:
        return t('error.input.row_shape', filename=name, row=line)
    if name == 'sessions.csv' and 'không có phòng phù hợp' in rest:
        return t('error.input.no_room', row=line)
    if name == 'sessions.csv' and 'duration' in field.split(', '):
        return t('error.input.duration', row=line)
    if name == 'availability.csv' and 'available' in field.split(', '):
        return t('error.input.availability', row=line)
    if 'tham chiếu' in rest or 'sai hoặc trùng' in rest:
        return t('error.input.bad_reference', filename=name, row=line, field=field or '—')
    if 'trống hoặc trùng' in rest:
        return t('error.input.duplicate_record', filename=name, row=line)
    if 'phải là số nguyên' in rest or 'ngoài khoảng' in rest:
        return t('error.input.invalid', filename=name, row=line, field=field or '—')
    return t('error.input.default', reference=reference)


def upload_problem(code, name):
    if code in ('encoding',):
        return t('error.input.encoding', filename=name)
    return t(f'error.input.{code}')
