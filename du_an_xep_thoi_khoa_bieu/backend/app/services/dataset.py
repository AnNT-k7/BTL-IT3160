"""Dataset admission: structural caps, row-by-row validation and the engine loader.

``validate_rows`` reports *every* problem it can find (file, row, column, message) so a
user fixes a spreadsheet in one pass; the engine loader (``core.load_text`` /
``cbctt.load_cbctt``) then stays the single authority and its first error is shown if
it still rejects the data.
"""
import csv
import hashlib
import io
import json
import re
import unicodedata

from timetable_ai.core import InputError, MAX_WEEK, load_text, parse_weeks

from ..config import DATA_DIR, Limits
from ..domain.uploads import DATA_FILES
from ..domain.xlsx import files_to_workbook

# Every sample is a CB-CTT instance published with the paper "Revisiting local search for Curriculum-Based Course
# Timetabling" (Computers & Operations Research, 2026; https://github.com/iolab-uniud/cb-ctt, CC-BY-4.0), except
# comp18_tight_r4, the project's tightened variant of the paper's comp18 (verified infeasible by an exact solver).
# tkb20262_k71 is the CSV sample converted from the HUST 2026.2 draft timetable (data-collected/10-tkb-20262-chuyen-doi;
# real course/class codes, names and rooms, inferred teachers). Directory samples load the DATA_FILES they contain.
SAMPLES = {
    'comp01': ('comp01 (ITC-2007)', 'Fis0506-1: 30 học phần, 6 phòng, 5 ngày × 6 tiết', '08-cbctt-2026/instances/comp/comp01.ectt'),
    'test1': ('test1', 'Test1: 46 học phần, 12 phòng, 5 ngày × 4 tiết', '08-cbctt-2026/instances/test/test1.ectt'),
    'ea05': ('EasyAcademy 5', '275 buổi; nên chạy ≥ 30 giây', '08-cbctt-2026/instances/EasyAcademy/EA05.ectt'),
    'udine1': ('Udine 1', 'Ing0809-1: 360 buổi, 21 phòng; nên chạy ≥ 30 giây', '08-cbctt-2026/instances/Udine/Udine1.ectt'),
    'dds2': ('DDS 2', 'Bolzano-Isem-2009: 82 học phần, 11 phòng, 6 ngày × 11 tiết', '08-cbctt-2026/instances/DDS/DDS2.ectt'),
    'tkb20262_k71': ('TKB 20262 – TCNTT K71', '179 buổi, 28 phòng, T2–T7 × 12 tiết; mã/tên học phần thật, giảng viên suy ra',
                     '10-tkb-20262-chuyen-doi/tkb-20262-tcntt-k71'),
    'comp18_tight_r4': ('comp18 thu hẹp (vô nghiệm)', 'Biến thể comp18 bớt phòng, đã kiểm chứng không có lịch: xem cách báo lỗi',
                        '09-cbctt-ta-protocol/tight/comp18_tight_r4.ectt'),
}
# Downloadable template: column headers and a config only, no data rows.
TEMPLATE_FILES = {
    'sessions.csv': 'session_id,course_id,course_name,class_code,class_type,teacher_id,group_id,size,duration,room_type,weeks,section\n',
    'rooms.csv': 'room_id,capacity,room_type\n',
    'availability.csv': 'teacher_id,day,period,available\n',
    'config.json': '{"days": ["T2", "T3", "T4", "T5", "T6"], "periods_per_day": 6}\n',
}
CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
MAX_ISSUES = 60
FILE_LINE = re.compile(r'^(?P<file>[a-z_]+\.(?:csv|json))(?::(?P<line>\d+))?')
COLUMNS = {
    'sessions.csv': ('session_id', 'course_id', 'teacher_id', 'group_id', 'size', 'duration', 'room_type'),
    'rooms.csv': ('room_id', 'capacity', 'room_type'),
    'availability.csv': ('teacher_id', 'day', 'period', 'available'),
    'preferences.csv': ('teacher_id', 'day', 'period', 'preference'),
    'room_unavailability.csv': ('room_id', 'day', 'period'),
    'locked_sessions.csv': ('session_id', 'day', 'start_period', 'room_id'),
}


def issue(code, message, *, file=None, row=None, column=None):
    out = {'code': code, 'message_vi': message}
    if file is not None:
        out['file'] = file
    if row is not None:
        out['row'] = row
    if column is not None:
        out['column'] = column
    return out


def read_sample(name):
    path = DATA_DIR / SAMPLES[name][2]
    if path.is_dir():
        return {file: (path / file).read_text(encoding='utf-8-sig') for file in DATA_FILES if (path / file).is_file()}
    return {'instance.ectt': path.read_text(encoding='utf-8-sig')}


def template_zip():
    import zipfile
    out = io.BytesIO()
    files = TEMPLATE_FILES
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            archive.writestr(f'mau_du_lieu/{name}', text.encode('utf-8'))
        archive.writestr('mau_du_lieu/mau_du_lieu.xlsx', files_to_workbook(files))
    return out.getvalue()


def signature(files):
    return hashlib.sha256(repr(sorted(files.items())).encode('utf-8')).hexdigest()


def _rows(text):
    try:
        return list(csv.reader(io.StringIO(text)))
    except csv.Error:
        return None


def validate_rows(files, limits: Limits):
    """Row-level checks of the CSV/JSON project format. Returns a list of issues."""
    issues = []

    def add(*args, **kw):
        if len(issues) < MAX_ISSUES:
            issues.append(issue(*args, **kw))

    config = None
    text = files.get('config.json', '')
    if len(text.encode('utf-8')) > limits.max_config_bytes:
        add('config', 'config.json quá lớn', file='config.json')
        return issues
    try:
        config = json.loads(text)
    except ValueError:
        add('config', 'config.json không phải JSON hợp lệ', file='config.json')
        return issues
    days, periods = (config.get('days'), config.get('periods_per_day')) if isinstance(config, dict) else (None, None)
    if isinstance(days, list) and all(isinstance(d, str) for d in days):
        days = [unicodedata.normalize('NFC', d.strip()) for d in days]
    if not isinstance(days, list) or not days or any(not isinstance(d, str) or not d for d in days) \
            or len(days) != len(set(days)):
        add('config', 'days: cần danh sách tên ngày khác nhau', file='config.json', column='days')
        days = None
    elif len(days) > limits.max_days:
        add('config', f'days: tối đa {limits.max_days} ngày', file='config.json', column='days')
    if type(periods) is not int or not 1 <= periods <= min(24, limits.max_periods):
        add('config', 'periods_per_day: cần số nguyên 1-24', file='config.json', column='periods_per_day')
        periods = None
    tables = {}
    for name, columns in COLUMNS.items():
        if name not in files:
            continue
        rows = _rows(files[name])
        if rows is None or not rows:
            add('csv', 'Không đọc được CSV (dấu ngoặc kép hoặc dòng hỏng)', file=name)
            continue
        header = [h.strip() for h in rows[0]]
        missing = [c for c in columns if c not in header]
        if missing:
            add('csv', f'Thiếu cột: {", ".join(missing)}', file=name, row=1)
            continue
        if len(header) != len(set(header)):
            add('csv', 'Tên cột bị trùng', file=name, row=1)
            continue
        if len(rows) - 1 > limits.max_rows_per_file:
            add('cap', f'Quá {limits.max_rows_per_file} dòng', file=name)
            continue
        records = []
        for line, row in enumerate(rows[1:], 2):
            if not any(cell.strip() for cell in row):
                continue
            if len(row) != len(header):
                add('row', 'Số ô khác số cột', file=name, row=line)
                continue
            if any(len(cell) > limits.max_cell_chars or CONTROL.search(cell) for cell in row):
                add('row', 'Ô quá dài hoặc có ký tự điều khiển', file=name, row=line)
                continue
            records.append((line, {h: unicodedata.normalize('NFC', cell.strip()) for h, cell in zip(header, row)}))
        tables[name] = records

    def integer(name, line, field, value, low, high=None):
        try:
            number = int(value)
        except ValueError:
            add('row', f'{field}: "{value[:20]}" không phải số nguyên', file=name, row=line, column=field)
            return None
        if number < low or (high is not None and number > high):
            add('row', f'{field}: {number} ngoài khoảng {low}-{high if high is not None else "∞"}',
                file=name, row=line, column=field)
            return None
        return number

    rooms = {}
    for line, row in tables.get('rooms.csv', []):
        rid = row['room_id']
        if not rid or rid in rooms:
            add('row', f'room_id "{rid}" trống hoặc trùng', file='rooms.csv', row=line, column='room_id')
            continue
        if not row['room_type']:
            add('row', 'room_type trống', file='rooms.csv', row=line, column='room_type')
        capacity = integer('rooms.csv', line, 'capacity', row['capacity'], 0)
        rooms[rid] = (capacity or 0, row['room_type'])
    if 'rooms.csv' in tables and not rooms:
        add('row', 'Cần ít nhất một phòng', file='rooms.csv')
    if len(rooms) > limits.max_rooms:
        add('cap', f'Tối đa {limits.max_rooms} phòng', file='rooms.csv')
    sessions, teachers, sectioned = {}, set(), {}
    for line, row in tables.get('sessions.csv', []):
        sid = row['session_id']
        if not sid or sid in sessions:
            add('row', f'session_id "{sid}" trống hoặc trùng', file='sessions.csv', row=line, column='session_id')
            continue
        for field in ('course_id', 'teacher_id', 'group_id'):
            if not row[field]:
                add('row', f'{field} trống', file='sessions.csv', row=line, column=field)
        size = integer('sessions.csv', line, 'size', row['size'], 0)
        duration = integer('sessions.csv', line, 'duration', row['duration'], 1, 2)
        if duration and periods and duration > periods:
            add('row', f'duration {duration} dài hơn số tiết/ngày', file='sessions.csv', row=line, column='duration')
        if 'weeks' in row:
            try:
                parse_weeks(row['weeks'], 'sessions.csv', line)
            except InputError:
                add('row', f'weeks: cần dạng 1-8,10 (tuần 1-{MAX_WEEK})', file='sessions.csv', row=line, column='weeks')
        if len(row.get('section', '')) > 64:
            add('row', 'section dài quá 64 ký tự', file='sessions.csv', row=line, column='section')
        sectioned.setdefault((row['course_id'], row['group_id']), {})[bool(row.get('section'))] = line
        if rooms and size is not None and not any(cap >= size and (not row['room_type'] or kind == row['room_type'])
                                                  for cap, kind in rooms.values()):
            add('row', f'Không phòng nào đủ {size} chỗ với loại "{row["room_type"] or "bất kỳ"}"',
                file='sessions.csv', row=line, column='size')
        sessions[sid] = duration or 1
        teachers.add(row['teacher_id'])
    for (course, group), kinds in sorted(sectioned.items()):
        if len(kinds) == 2:
            add('row', f'Học phần {course} nhóm {group}: hoặc mọi buổi có mã lớp (section) hoặc không buổi nào có',
                file='sessions.csv', row=kinds[False], column='section')
    if 'sessions.csv' in tables and not sessions:
        add('row', 'Cần ít nhất một buổi học', file='sessions.csv')
    if len(sessions) > limits.max_sessions:
        add('cap', f'Tối đa {limits.max_sessions} buổi học', file='sessions.csv')
    day_set = set(days or ())

    def time_cell(name, line, row, period_field='period'):
        if days is not None and row['day'] not in day_set:
            add('row', f'day "{row["day"][:20]}" không có trong config.json', file=name, row=line, column='day')
        if periods:
            integer(name, line, period_field, row[period_field], 1, periods)

    seen = set()
    covered = set()
    for line, row in tables.get('availability.csv', []):
        if row['teacher_id'] not in teachers:
            add('row', f'teacher_id "{row["teacher_id"][:20]}" không dạy buổi nào', file='availability.csv', row=line,
                column='teacher_id')
        time_cell('availability.csv', line, row)
        if row['available'].lower() not in ('true', 'false', '1', '0'):
            add('row', 'available phải là true/false hoặc 1/0', file='availability.csv', row=line, column='available')
        key = (row['teacher_id'], row['day'], row['period'])
        if key in seen:
            add('row', 'Dòng trùng giảng viên/ngày/tiết', file='availability.csv', row=line)
        seen.add(key)
        covered.add(row['teacher_id'])
    for teacher in sorted(teachers - covered):
        add('row', f'Giảng viên {teacher} chưa có dòng nào trong availability.csv', file='availability.csv')
    seen = set()
    for line, row in tables.get('preferences.csv', []):
        if row['teacher_id'] not in teachers:
            add('row', 'teacher_id không dạy buổi nào', file='preferences.csv', row=line, column='teacher_id')
        time_cell('preferences.csv', line, row)
        integer('preferences.csv', line, 'preference', row['preference'], 0, 1_000_000)
        key = (row['teacher_id'], row['day'], row['period'])
        if key in seen:
            add('row', 'Dòng trùng', file='preferences.csv', row=line)
        seen.add(key)
    for line, row in tables.get('room_unavailability.csv', []):
        if rooms and row['room_id'] not in rooms:
            add('row', 'room_id không có trong rooms.csv', file='room_unavailability.csv', row=line, column='room_id')
        time_cell('room_unavailability.csv', line, row)
    for line, row in tables.get('locked_sessions.csv', []):
        if row['session_id'] not in sessions:
            add('row', 'session_id không có trong sessions.csv', file='locked_sessions.csv', row=line,
                column='session_id')
        if rooms and row['room_id'] not in rooms:
            add('row', 'room_id không có trong rooms.csv', file='locked_sessions.csv', row=line, column='room_id')
        time_cell('locked_sessions.csv', line, row, 'start_period')
    return issues


def evaluate(files, limits: Limits):
    """Returns {'status': 'READY', 'problem', 'signature'} or {'status': 'INPUT_INVALID', 'issues'}."""
    if 'instance.ectt' in files:
        from timetable_ai.cbctt import load_cbctt
        try:
            problem = load_cbctt('instance.ectt', text=files['instance.ectt'], limits=limits)
        except InputError as exc:
            cap = 'exceeds web resource caps' in str(exc)
            return {'status': 'INPUT_INVALID', 'issues': [issue(
                'cbctt', 'Bộ CB-CTT vượt giới hạn của web (dùng CLI cho bộ lớn)' if cap
                else 'Tệp CB-CTT không đúng định dạng .ectt', file='instance.ectt')]}
    else:
        issues = validate_rows(files, limits)
        if issues:
            return {'status': 'INPUT_INVALID', 'issues': issues}
        try:
            problem = load_text(files)
        except InputError as exc:
            match = FILE_LINE.match(str(exc))
            return {'status': 'INPUT_INVALID', 'issues': [issue(
                'input', str(exc)[:300], file=match.group('file') if match else None,
                row=int(match.group('line')) if match and match.group('line') else None)]}
    try:  # the encoder's checks (codes differing only by letter case) belong to input validation
        from timetable_ai.encoding import build_catalog
        build_catalog(problem)
    except InputError as exc:
        return {'status': 'INPUT_INVALID', 'issues': [issue('input', str(exc)[:300])]}
    product = len(problem.sessions) * len(problem.days) * problem.periods_per_day * len(problem.rooms)
    if product > limits.max_domain_product:
        return {'status': 'INPUT_INVALID', 'issues': [issue(
            'cap', f'Bộ dữ liệu quá lớn cho web (buổi × ngày × tiết × phòng > {limits.max_domain_product:,})')]}
    return {'status': 'READY', 'problem': problem, 'signature': signature(files), 'issues': []}
