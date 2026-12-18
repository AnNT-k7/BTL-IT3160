"""Upload policy: which files make a dataset, size limits and format detection.

A dataset is uploaded in one request as either
- the CSV/JSON files of the project format (``sessions.csv``, ``rooms.csv``,
  ``availability.csv``, ``config.json`` and optional extras), or
- one Excel workbook (``.xlsx``) with one sheet per file (see ``domain.xlsx``), or
- one CB-CTT instance (``.ectt``/``.ctt``).
Unknown names are rejected without echoing them.
"""
from .xlsx import WorkbookError, workbook_to_files

DATA_FILES = ('sessions.csv', 'rooms.csv', 'availability.csv', 'config.json',
              'preferences.csv', 'room_unavailability.csv', 'locked_sessions.csv')
REQUIRED_FILES = DATA_FILES[:4]
MAX_FILES = len(DATA_FILES)
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024


def problem(code, message, file=None):
    out = {'code': code, 'message_vi': message}
    if file:
        out['file'] = file
    return out


def read_batch(batch):
    """``[(name, bytes)]`` -> (files {name: text}, problems [issue]). Names never contain paths."""
    if not batch:
        return {}, [problem('upload.empty', 'Chưa chọn tệp nào.')]
    if len(batch) > MAX_FILES:
        return {}, [problem('upload.too_many', f'Tối đa {MAX_FILES} tệp mỗi lần tải.')]
    if sum(len(content) for _, content in batch) > MAX_TOTAL_BYTES:
        return {}, [problem('upload.oversize_total', 'Tổng dung lượng vượt 8 MB.')]
    names = [name.rsplit('/', 1)[-1].rsplit('\\', 1)[-1] for name, _ in batch]
    lowered = [n.lower() for n in names]
    special = [i for i, n in enumerate(lowered) if n.endswith(('.xlsx', '.ectt', '.ctt'))]
    if special:
        if len(batch) != 1:
            return {}, [problem('upload.mixed', 'Tệp Excel hoặc CB-CTT phải được tải riêng, một tệp duy nhất.')]
        content = batch[0][1]
        if len(content) > MAX_FILE_BYTES:
            return {}, [problem('upload.oversize_file', 'Tệp vượt 2 MB.', names[0])]
        if lowered[0].endswith('.xlsx'):
            try:
                return workbook_to_files(content), []
            except WorkbookError as exc:
                return {}, [problem('upload.workbook', str(exc), names[0])]
        try:
            return {'instance.ectt': content.decode('utf-8-sig')}, []
        except UnicodeDecodeError:
            return {}, [problem('upload.encoding', 'Tệp phải mã hóa UTF-8.', names[0])]
    files, problems = {}, []
    for name, (_, content) in zip(names, batch):
        if name not in DATA_FILES:
            problems.append(problem('upload.unsupported', 'Có tệp không thuộc định dạng dữ liệu '
                                    '(chấp nhận: ' + ', '.join(DATA_FILES) + ', .xlsx, .ectt).'))
            continue
        if name in files:
            problems.append(problem('upload.duplicate', 'Một tệp được chọn hai lần.', name))
            continue
        if len(content) > MAX_FILE_BYTES:
            problems.append(problem('upload.oversize_file', 'Tệp vượt 2 MB.', name))
            continue
        try:
            files[name] = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            problems.append(problem('upload.encoding', 'Tệp phải mã hóa UTF-8.', name))
    missing = [n for n in REQUIRED_FILES if n not in files]
    if not problems and missing:
        problems += [problem('upload.missing', f'Thiếu tệp bắt buộc {n}.', n) for n in missing]
    return files, problems
