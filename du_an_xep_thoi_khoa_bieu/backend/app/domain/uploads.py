"""Upload policy: the eight supported file names, per-file/total limits and batch merge.

Only the supported names are accepted; anything else is rejected without echoing
the submitted name. Moved unchanged from the retired ``timetable_ui.uploads``.
"""
DATA_FILES = ('sessions.csv', 'rooms.csv', 'availability.csv', 'config.json',
              'preferences.csv', 'room_unavailability.csv', 'locked_sessions.csv', 'previous.csv', 'instance.ectt')
REQUIRED_FILES = DATA_FILES[:4]
MAX_FILES = 8  # Eight CSV/JSON files, or ONE standalone benchmark file.
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024


def merge_batch(cache, batch):
    """Merge ``[(name, bytes)]`` into ``cache`` ({name: text}) and return (cache, problems).

    ``problems`` is a list of ``(code, filename_or_None)``; a filename is only ever
    one of ``DATA_FILES``. Valid files of a batch are accepted even if others fail.
    """
    benchmark = [(name, content) for name, content in batch
                 if name.lower().endswith(('.ectt', '.ctt')) and not any(c in name for c in '/\\:')]
    if benchmark:
        if len(batch) != 1:
            return dict(cache), [('unsupported', None)]
        batch = [('instance.ectt', benchmark[0][1])]
        cache = {}
    elif batch:
        cache = {k: v for k, v in cache.items() if k != 'instance.ectt'}
    merged = dict(cache)
    problems = []
    if len(batch) > MAX_FILES:
        return merged, [('too_many', None)]
    names = [name for name, _ in batch]
    duplicated = {name for name in names if names.count(name) > 1}
    if duplicated:
        problems.append(('duplicate_file', None))
    for name, content in batch:
        if name in duplicated:
            continue
        if name not in DATA_FILES:  # also rejects any path or drive separator
            problems.append(('unsupported', None))
            continue
        if len(content) > MAX_FILE_BYTES:
            problems.append(('oversize_file', name))
            continue
        try:
            text = content.decode('utf-8-sig')
        except UnicodeDecodeError:
            problems.append(('encoding', name))
            continue
        candidate = {**merged, name: text}
        if sum(len(v.encode('utf-8')) for v in candidate.values()) > MAX_TOTAL_BYTES:
            problems.append(('oversize_total', name))
            continue
        merged = candidate
    # One message per kind is enough for name-less problems.
    seen, unique = set(), []
    for problem in problems:
        if problem not in seen:
            seen.add(problem)
            unique.append(problem)
    return merged, unique
