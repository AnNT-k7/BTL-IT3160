"""Dataset admission: structural caps, loader validation and safe issues.

The engine loader (``timetable_ai.core.load_text``) stays the single source of data
rules. This module only adds the approved structural caps in front of it, maps its
messages through the allow-listed presenter and parses the bundled previous.csv.
"""
import csv
import hashlib
import io
import json
import re

from timetable_ai.core import InputError, import_csv, load_text

from ..config import DATA_DIR, Limits
from ..domain import presenters as P
from ..domain.uploads import DATA_FILES, MAX_FILE_BYTES, REQUIRED_FILES
from ..domain.copytext import t
from ..errors import log, new_reference

SAMPLES = {'demo': DATA_DIR / 'demo', 'repair_demo': DATA_DIR / 'repair_demo'}
SAMPLE_TASK = {'demo': 'fresh', 'repair_demo': 'repair'}
TEMPLATE_FOLDERS = (('xep_lich_moi', 'demo'), ('sua_lich', 'repair_demo'))
CONTROL = re.compile(r'[\x00-\x1f\x7f]')
ID_COLUMNS = {'session_id', 'course_id', 'teacher_id', 'group_id', 'room_id', 'room_type', 'day'}
# Integer columns with their contract bounds (checked before the loader so the row is known).
NUMERIC_COLUMNS = {'size': (0, 2 ** 31 - 1), 'capacity': (0, 2 ** 31 - 1), 'duration': (1, 24), 'period': (1, 24),
                   'start_period': (1, 24), 'preference': (0, 1_000_000), 'available': (0, 1)}
NUMBER = re.compile(r'^\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\s*$')


def _out_of_range(column, cell):
    bounds = NUMERIC_COLUMNS.get(column)
    if bounds is None or not NUMBER.match(cell):
        return False  # non-numeric text is reported by the loader with its own message
    value = float(cell)
    return not bounds[0] <= value <= bounds[1]


def check_rows(name, rows, limits):
    """Per-row structural caps shared by dataset files and baseline uploads."""
    header = [cell.strip() for cell in rows[0]] if rows else []
    for index, row in enumerate(rows, 1):
        if len(row) > limits.max_columns:
            return issue('cap.columns', t('error.input.cap.columns', filename=name, limit=limits.max_columns),
                         file=name)
        for position, cell in enumerate(row):
            column = header[position] if position < len(header) else ''
            limit = limits.max_id_chars if column in ID_COLUMNS else limits.max_cell_chars
            if len(cell) > limit or CONTROL.search(cell) or (index > 1 and _out_of_range(column, cell)):
                return issue('cap.cell', t('error.input.cap.cell', filename=name, row=index), file=name, row=index)
    return None
_FILE_LINE = re.compile(r'^(?P<file>[a-z_]+\.(?:csv|json))(?::(?P<line>\d+))?')


def read_sample(name):
    folder = SAMPLES[name]
    return {file: (folder / file).read_text(encoding='utf-8-sig') for file in DATA_FILES if (folder / file).is_file()}


def template_zip():
    import zipfile
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
        for folder, sample in TEMPLATE_FOLDERS:
            for name in DATA_FILES:
                path = SAMPLES[sample] / name
                if path.is_file():
                    archive.writestr(f'mau_du_lieu/{folder}/{name}', path.read_bytes())
    return out.getvalue()


def signature(source, files):
    return hashlib.sha256(repr((source, sorted(files.items()))).encode('utf-8')).hexdigest()


def issue(code, message, *, file=None, row=None, field=None):
    out = {'code': code, 'message_vi': message}
    if file is not None:
        out['file'] = file
    if row is not None:
        out['row'] = row
    if field is not None:
        out['field'] = field
    return out


def _depth(value, level=1):
    if isinstance(value, dict):
        return max([level] + [_depth(v, level + 1) for v in value.values()])
    if isinstance(value, list):
        return max([level] + [_depth(v, level + 1) for v in value])
    return level


def check_caps(files, limits: Limits):
    """Structural caps applied before the loader. Returns the first issue or None."""
    config_text = files.get('config.json')
    if config_text is not None:
        if len(config_text.encode('utf-8')) > limits.max_config_bytes:
            return issue('cap.config', t('error.input.cap.config'), file='config.json')
        try:
            config = json.loads(config_text)
        except (ValueError, RecursionError):
            config = None  # the loader reports the syntax error with its own message
        if config is not None:
            if _depth(config) > limits.max_config_depth:
                return issue('cap.config', t('error.input.cap.config'), file='config.json')
            days = config.get('days') if isinstance(config, dict) else None
            if isinstance(days, list) and len(days) > limits.max_days:
                return issue('cap.days', t('error.input.cap.days', limit=limits.max_days), file='config.json',
                             field='days')
    total_cells = 0
    for name in DATA_FILES:
        if not name.endswith('.csv') or name not in files:
            continue
        try:
            rows = list(csv.reader(io.StringIO(files[name])))
        except csv.Error:
            continue  # malformed CSV: the loader/parser rejects it with a safe message
        data_rows = max(0, len(rows) - 1)
        if data_rows > limits.max_rows_per_file:
            return issue('cap.rows', t('error.input.cap.rows', filename=name, limit=limits.max_rows_per_file), file=name)
        problem = check_rows(name, rows, limits)
        if problem:
            return problem
        total_cells += sum(len(row) for row in rows)
        if total_cells > limits.max_total_cells:
            return issue('cap.cells', t('error.input.cap.cells', limit=limits.max_total_cells))
        if name == 'sessions.csv' and data_rows > limits.max_sessions:
            return issue('cap.sessions', t('error.input.cap.sessions', limit=limits.max_sessions), file=name)
        if name == 'rooms.csv' and data_rows > limits.max_rooms:
            return issue('cap.rooms', t('error.input.cap.rooms', limit=limits.max_rooms), file=name)
        if name == 'previous.csv' and data_rows > limits.max_baseline_rows:
            return issue('cap.previous', t('error.input.cap.previous', limit=limits.max_baseline_rows), file=name)
    return None


def input_issue(exc):
    """Allow-listed issue for a loader InputError (never the raw message)."""
    reference = new_reference()
    log.info('event=input_invalid ref=%s', reference)
    message = P.input_error(exc, reference)
    match = _FILE_LINE.match(str(exc))
    file = row = None
    if match and match.group('file') in DATA_FILES:
        file = match.group('file')
        row = int(match.group('line')) if match.group('line') else None
    return issue('input', message, file=file, row=row)


def evaluate(source, files, upload_problems, limits: Limits):
    """Validate the selected candidate. Returns a dict with status and either a problem or issues."""
    if source == 'upload' and upload_problems:
        issues = [issue(f'upload.{code}', P.upload_problem(code, name), file=name) for code, name in upload_problems]
        issues.append(issue('upload.pending', t('data.upload.pending_invalid')))
        return {'status': 'INPUT_INVALID', 'reason': 'pending', 'issues': issues}
    if not files:
        return {'status': 'NO_DATA', 'issues': []}
    is_ud2 = 'instance.ectt' in files
    if not is_ud2 and any(name not in files for name in REQUIRED_FILES):
        missing = next(name for name in REQUIRED_FILES if name not in files)
        return {'status': 'INPUT_INVALID', 'reason': 'load',
                'issues': [issue('input', t('error.input.missing_file', filename=missing), file=missing)]}
    capped = check_caps(files, limits)
    if capped:
        return {'status': 'INPUT_INVALID', 'reason': 'caps', 'issues': [capped]}
    try:
        if is_ud2:
            from timetable_ai.cbctt import load_cbctt
            problem = load_cbctt('instance.ectt', text=files['instance.ectt'], limits=limits)
        else:
            problem = load_text(files)
    except InputError as exc:
        if is_ud2:
            key = 'ud2.cap' if 'exceeds web resource caps' in str(exc) else 'ud2.invalid'
            return {'status': 'INPUT_INVALID', 'reason': 'load',
                    'issues': [issue('input.cbctt', t(key), file='instance.ectt')]}
        return {'status': 'INPUT_INVALID', 'reason': 'load', 'issues': [input_issue(exc)]}
    product = len(problem.sessions) * len(problem.days) * problem.periods_per_day * len(problem.rooms)
    if product > limits.max_domain_product:
        return {'status': 'INPUT_INVALID', 'reason': 'caps',
                'issues': [issue('cap.domain', t('error.input.cap.domain', limit=limits.max_domain_product))]}
    previous_text = files.get('previous.csv')
    if previous_text is not None:
        try:
            import_csv(previous_text, 'previous.csv')
        except InputError:
            return {'status': 'INPUT_INVALID', 'reason': 'previous',
                    'issues': [issue('input.previous', t('error.input.previous'), file='previous.csv')]}
    return {'status': 'READY', 'problem': problem, 'previous_text': previous_text, 'issues': [],
            'signature': signature(source, files)}


def parse_baseline(content: bytes, limits: Limits):
    """Structural validation of an uploaded old schedule (feasibility is not required)."""
    if len(content) > MAX_FILE_BYTES:
        raise InputError('oversize')
    text = content.decode('utf-8-sig')
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error as exc:
        raise InputError('csv') from exc
    if len(rows) > limits.max_baseline_rows + 1 or check_rows('previous.csv', rows, limits):
        raise InputError('caps')
    return import_csv(text, 'previous.csv')
