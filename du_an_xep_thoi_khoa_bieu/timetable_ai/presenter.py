"""Layer 3 — Decoder/Presenter: a solution in integer IDs -> ``ScheduleView`` with original text.

Every place that shows or exports a schedule (web API and UI, CSV, PNG, PDF, CLI) reads
``ScheduleView`` rows, so internal IDs never reach users. Values come from the Catalog's
original records; a field absent from the input stays empty and is never made up.

Adding a field (e.g. a teacher name column):
1. read the optional input column in the loader (``core.load_text``) into ``Session``;
2. add the field to ``SessionView`` below and fill it in ``_session_view``;
3. add it to ``COLUMNS`` if it belongs in the spreadsheet export, and to the frontend type
   ``Placement`` (``frontend/src/api.ts``) if the UI shows it.
The solver needs no change: it never sees display fields.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .encoding import Catalog


@dataclass(frozen=True)
class SessionView:
    course_code: str          # mã học phần
    course_name: str          # tên học phần ('' when the input has none)
    class_code: str           # mã lớp (class_code column, else section)
    class_type: str           # loại lớp
    session_code: str         # mã buổi as written in the input ('' when the loader generated it)
    lecture: str              # "buổi i" for generated CB-CTT lectures, else ''
    groups: tuple             # nhóm sinh viên / curricula
    day: str                  # thứ, as named in the input
    day_index: int            # position of the day in the week (for sorting/grids)
    start_period: int         # tiết bắt đầu
    end_period: int           # tiết kết thúc
    duration: int
    weeks: str                # tuần học ('' = every week)
    room: str                 # phòng
    teacher: str              # giảng viên
    size: int                 # sĩ số


@dataclass(frozen=True)
class ChosenClass:
    course_code: str
    course_name: str
    group: str
    class_code: str


@dataclass(frozen=True)
class ScheduleView:
    rank: int
    cost: float
    parts: dict
    stats: dict
    sessions: tuple           # SessionView, sorted by day, period, group, course
    chosen_classes: tuple     # ChosenClass for class-choice data, else ()


# Spreadsheet export columns: (header, SessionView field)
COLUMNS = (('Thứ', 'day'), ('Tiết bắt đầu', 'start_period'), ('Tiết kết thúc', 'end_period'),
           ('Mã học phần', 'course_code'), ('Tên học phần', 'course_name'), ('Mã lớp', 'class_code'),
           ('Loại lớp', 'class_type'), ('Mã buổi', 'session_code'), ('Nhóm', 'groups'), ('Phòng', 'room'),
           ('Giảng viên', 'teacher'), ('Tuần học', 'weeks'))


def weeks_text(weeks) -> str:
    if not weeks:
        return ''
    weeks = list(weeks)
    parts, start, prev = [], weeks[0], weeks[0]
    for w in weeks[1:] + [None]:
        if w is not None and w == prev + 1:
            prev = w
            continue
        parts.append(f'{start}-{prev}' if prev > start else str(start))
        if w is not None:
            start = prev = w
    return ','.join(parts)


def _session_view(catalog: Catalog, sid: int, slot) -> SessionView:
    s = catalog.session(sid)
    ud2 = catalog.problem.formulation == 'ud2'
    generated = catalog.generated_session_ids
    lecture = ''
    if generated and '#' in s.session_id:
        lecture = 'buổi ' + s.session_id.rsplit('#', 1)[1]
    return SessionView(
        course_code=s.course_id, course_name=s.course_name, class_code=s.class_code or s.section,
        class_type=s.class_type, session_code='' if generated else s.session_id, lecture=lecture,
        groups=tuple(s.curriculum_ids) if ud2 else (s.group_id,),
        day=catalog.name('d', slot.day), day_index=slot.day, start_period=slot.period,
        end_period=slot.period + s.duration - 1, duration=s.duration, weeks=weeks_text(s.weeks),
        room=catalog.name('r', slot.room_id), teacher=s.teacher_id, size=s.size)


def schedule_view(catalog: Catalog, assignment: dict, *, rank: int = 1, cost: float = 0.0, parts=None,
                  stats=None, sections=None) -> ScheduleView:
    """``assignment``/``sections`` in IDs, as returned by the solver on ``catalog.encoded``."""
    rows = [_session_view(catalog, sid, slot) for sid, slot in assignment.items()]
    rows.sort(key=lambda r: (r.day_index, r.start_period, r.groups, r.course_code, r.class_code,
                             r.session_code, r.lecture))
    chosen = []
    for (course, group), section in sorted((sections or {}).items()):
        code = catalog.name('c', course)
        name = next((s.course_name for s in catalog.sessions if s.course_id == code and s.course_name), '')
        chosen.append(ChosenClass(code, name, catalog.name('g', group), catalog.name('x', section)))
    return ScheduleView(rank, cost, dict(parts or {}), dict(stats or {}), tuple(rows), tuple(chosen))


def view_dict(view: ScheduleView, debug_ids: dict | None = None) -> dict:
    """JSON-ready form. ``debug_ids`` (off by default) is the only place IDs may appear."""
    out = asdict(view)
    for row in out['sessions']:
        row['groups'] = list(row['groups'])
    if debug_ids is not None:
        out['_debug_ids'] = debug_ids
    return out


def table_rows(view: ScheduleView, with_rank: bool = False) -> list[list]:
    """Rows for the spreadsheet export (header first)."""
    header = (['Lịch'] if with_rank else []) + [h for h, _ in COLUMNS]
    rows = [header]
    for r in view.sessions:
        values = []
        for _, name in COLUMNS:
            value = getattr(r, name)
            if name == 'groups':
                value = ', '.join(value)
            elif name == 'session_code' and not value:
                value = r.lecture
            values.append(value)
        rows.append(([view.rank] if with_rank else []) + values)
    return rows
