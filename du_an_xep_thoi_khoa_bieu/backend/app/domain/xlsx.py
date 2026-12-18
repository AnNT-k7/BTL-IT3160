"""Minimal, dependency-free .xlsx reader/writer for the dataset workbook.

A workbook holds one sheet per data file (``sessions``, ``rooms``, ``availability``,
optional ``preferences``, ``room_unavailability``, ``locked_sessions``) with the same
columns as the CSV files, plus a ``config`` sheet of ``key,value`` rows:

    days               T2,T3,T4,T5,T6
    periods_per_day    6
    late_periods       5,6            (optional)
    time_limit_seconds 10             (optional)
    weight.late_periods / weight.student_gaps / weight.preference_penalty   (optional)

``workbook_to_files`` turns it into the CSV/JSON texts the loader reads, so row numbers
in error messages are the sheet's row numbers (header = row 1).
"""
import csv
import io
import json
import re
import zipfile
from xml.etree import ElementTree as ET

NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
      'p': 'http://schemas.openxmlformats.org/package/2006/relationships'}
SHEETS = ('sessions', 'rooms', 'availability', 'preferences', 'room_unavailability', 'locked_sessions')
MAX_UNCOMPRESSED = 24 * 1024 * 1024
MAX_MEMBERS = 200
CELL = re.compile(r'^([A-Z]+)(\d+)$')


class WorkbookError(ValueError):
    pass


def _column(letters):
    value = 0
    for ch in letters:
        value = value * 26 + ord(ch) - 64
    return value - 1


def _text(node):
    return ''.join(t.text or '' for t in node.iter(f'{{{NS["m"]}}}t'))


def _number(text):
    try:
        value = float(text)
    except ValueError:
        return text
    return str(int(value)) if value.is_integer() and abs(value) < 2 ** 53 else text


def read_workbook(content: bytes) -> dict:
    """Return {sheet name (lower case): [[cell text, ...], ...]}."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile:
        raise WorkbookError('Tệp Excel hỏng hoặc không phải .xlsx') from None
    members = archive.infolist()
    if len(members) > MAX_MEMBERS or sum(m.file_size for m in members) > MAX_UNCOMPRESSED:
        raise WorkbookError('Tệp Excel quá lớn sau khi giải nén')

    def xml(name):
        try:
            return ET.fromstring(archive.read(name))
        except (KeyError, ET.ParseError):
            raise WorkbookError(f'Tệp Excel thiếu hoặc hỏng phần {name}') from None

    shared = []
    if 'xl/sharedStrings.xml' in archive.namelist():
        shared = [_text(si) for si in xml('xl/sharedStrings.xml').findall('m:si', NS)]
    rels = {rel.get('Id'): rel.get('Target') for rel in xml('xl/_rels/workbook.xml.rels').findall('p:Relationship', NS)}
    sheets = {}
    listing = xml('xl/workbook.xml').find('m:sheets', NS)
    for sheet in (list(listing) if listing is not None else []):
        target = rels.get(sheet.get(f'{{{NS["r"]}}}id'), '')
        target = target.lstrip('/')
        path = target if target.startswith('xl/') else 'xl/' + target
        rows = {}
        for row in xml(path).iter(f'{{{NS["m"]}}}row'):
            for cell in row.findall('m:c', NS):
                match = CELL.match(cell.get('r', ''))
                if not match:
                    continue
                col, line = _column(match.group(1)), int(match.group(2))
                kind = cell.get('t')
                value = cell.find('m:v', NS)
                if kind == 's' and value is not None:
                    text = shared[int(value.text)] if value.text and int(value.text) < len(shared) else ''
                elif kind == 'inlineStr':
                    node = cell.find('m:is', NS)
                    text = _text(node) if node is not None else ''
                elif kind == 'b':
                    text = 'true' if value is not None and value.text == '1' else 'false'
                elif value is not None and value.text is not None:
                    text = value.text if kind in ('str', 'e') else _number(value.text)
                else:
                    text = ''
                rows.setdefault(line, {})[col] = text.strip()
        table = []
        for line in range(1, max(rows, default=0) + 1):
            cells = rows.get(line, {})
            table.append([cells.get(c, '') for c in range(max(cells, default=-1) + 1)])
        while table and not any(table[-1]):
            table.pop()
        sheets[sheet.get('name', '').strip().lower()] = table
    return sheets


def _csv(rows):
    width = len(rows[0]) if rows else 0
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    for row in rows:
        if not any(row):
            continue  # blank spreadsheet rows are layout, not data
        writer.writerow((row + [''] * width)[:max(width, len(row))])
    return out.getvalue()


def workbook_to_files(content: bytes) -> dict:
    sheets = read_workbook(content)
    files = {f'{name}.csv': _csv(sheets[name]) for name in SHEETS if name in sheets and sheets[name]}
    if 'config' not in sheets:
        raise WorkbookError('Thiếu sheet "config" (cột key,value: days, periods_per_day, ...)')
    config, weights = {}, {}
    for index, row in enumerate(sheets['config'], 1):
        if not row or not row[0] or (index == 1 and row[0].lower() == 'key'):
            continue
        key, value = row[0].strip(), (row[1] if len(row) > 1 else '').strip()
        try:
            if key == 'days':
                config['days'] = [d.strip() for d in value.split(',') if d.strip()]
            elif key in ('periods_per_day',):
                config[key] = int(float(value))
            elif key == 'time_limit_seconds':
                config[key] = float(value)
            elif key == 'late_periods':
                config[key] = [int(float(v)) for v in value.split(',') if v.strip()]
            elif key.startswith('weight.'):
                weights[key[7:]] = float(value)
            else:
                raise WorkbookError(f'config: dòng {index}: khóa "{key}" không được hỗ trợ')
        except ValueError:
            raise WorkbookError(f'config: dòng {index}: giá trị của "{key}" không hợp lệ') from None
    if weights:
        config['weights'] = weights
    files['config.json'] = json.dumps(config, ensure_ascii=False)
    return files


# ---------------------------------------------------------------- writer (templates)

def _cell_xml(ref, value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    text = (str(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))
    return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def _letters(index):
    out = ''
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def write_workbook(sheets: dict) -> bytes:
    """sheets: {name: [[cell, ...], ...]} -> .xlsx bytes."""
    names = list(sheets)
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            + ''.join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                      for i in range(len(names))) + '</Types>'))
        z.writestr('_rels/.rels', (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'))
        z.writestr('xl/workbook.xml', (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
            + ''.join(f'<sheet name="{n}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, n in enumerate(names))
            + '</sheets></workbook>'))
        z.writestr('xl/_rels/workbook.xml.rels', (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + ''.join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                      for i in range(len(names))) + '</Relationships>'))
        for i, name in enumerate(names):
            rows = ''.join(f'<row r="{r + 1}">' + ''.join(_cell_xml(f'{_letters(c)}{r + 1}', v)
                                                         for c, v in enumerate(row)) + '</row>'
                           for r, row in enumerate(sheets[name]))
            z.writestr(f'xl/worksheets/sheet{i + 1}.xml', (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{rows}</sheetData></worksheet>'))
    return out.getvalue()


def files_to_workbook(files: dict) -> bytes:
    """Dataset CSV/JSON texts -> workbook (used for the downloadable template)."""
    sheets = {}
    for name in SHEETS:
        text = files.get(f'{name}.csv')
        if text:
            rows = list(csv.reader(io.StringIO(text)))
            sheets[name] = [[int(v) if v.isdigit() else v for v in row] for row in rows]
    config = json.loads(files['config.json'])
    rows = [['key', 'value'], ['days', ','.join(config['days'])], ['periods_per_day', config['periods_per_day']]]
    if 'late_periods' in config:
        rows.append(['late_periods', ','.join(str(p) for p in config['late_periods'])])
    if 'time_limit_seconds' in config:
        rows.append(['time_limit_seconds', config['time_limit_seconds']])
    for key, value in config.get('weights', {}).items():
        rows.append([f'weight.{key}', value])
    sheets['config'] = rows
    return write_workbook(sheets)
