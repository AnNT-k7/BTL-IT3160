"""Layer 1 — Ingest/Encoder: original records -> immutable Catalog -> integer-only Problem.

The loaders (``core.load_text`` for CSV/xlsx, ``cbctt.load_cbctt`` for .ectt) parse and
validate the input and normalise every text value (trim, Unicode NFC). ``build_catalog``
then gives each entity an integer ID and produces the problem the solver works on, in
which every identifier (session, course, teacher, student group, curriculum, room, day,
class code, room type) is an ``int``. Original text never reaches the solver.

ID assignment is deterministic: the IDs of a kind are the ranks of its original codes in
sorted (code point) order, so the same input always gives the same mapping and integer
comparisons order entities exactly like their codes did. Days keep the dataset order
(ID = position). The empty room type / class code (meaning "any" / "none") is ID 0 so
truthiness tests in the solver keep their meaning.

The Catalog is the single source of truth for the mapping: per kind, ``id -> original``
and ``natural key -> id`` where the natural key is the NFC, trimmed, case-folded code.
Two codes that differ only by letter case are therefore rejected (with their lines), and
names typed by users are matched case-insensitively (``Catalog.lookup``). The Catalog is
frozen once built and passed explicitly to the decoder (``presenter``); there is no
global state.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, fields, replace
from types import MappingProxyType

from .core import InputError, Problem, Room, Session, Slot
from . import refs

KIND_NAMES = {'s': 'buổi', 'c': 'học phần', 't': 'giảng viên', 'g': 'nhóm', 'q': 'curriculum', 'r': 'phòng',
              'd': 'ngày', 'x': 'mã lớp', 'y': 'loại phòng'}
ZERO_IS_EMPTY = ('x', 'y')   # '' -> 0, real codes -> 1..n


def _freeze(value):
    """Copy nested containers so a catalog cannot change with its input."""
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(value)
    return value


@dataclass(frozen=True)
class ProblemSnapshot:
    """Read-only problem interface shared with validation and numerical search."""
    sessions: tuple
    rooms: tuple
    days: tuple
    periods_per_day: int
    availability: MappingProxyType
    preferences: MappingProxyType
    weights: MappingProxyType
    time_limit_seconds: float
    late_periods: frozenset | None
    room_unavailability: frozenset
    locked_sessions: MappingProxyType
    formulation: str
    course_unavailability: frozenset
    min_working_days: MappingProxyType
    metadata: MappingProxyType

    @classmethod
    def capture(cls, problem):
        return cls(**{field.name: _freeze(getattr(problem, field.name)) for field in fields(Problem)})


def natural_key(text) -> str:
    return unicodedata.normalize('NFC', str(text)).strip().casefold()


@dataclass(frozen=True)
class EntityTable:
    """IDs of one kind of entity: ``names[id]`` is the original code; ``ids[key]`` the reverse."""
    kind: str
    names: tuple
    ids: MappingProxyType

    def id_of(self, raw):
        return self.ids[natural_key(raw)]

    def name(self, ident) -> str:
        return self.names[ident]

    def __len__(self):
        return len(self.names)


def _table(kind, codes, lines=None, ordered=False):
    """``codes``: original strings. Sorted (or kept in order) and numbered; case-only
    duplicates are an error that names both spellings and, when known, their lines."""
    codes = list(dict.fromkeys(codes)) if ordered else sorted(set(codes))
    names, ids = [], {}
    if kind in ZERO_IS_EMPTY:
        names.append('')
        ids[''] = 0
        codes = [c for c in codes if c != '']
    for code in codes:
        key = natural_key(code)
        if key in ids:
            other = names[ids[key]]
            where = ''
            if lines:
                where = f' (dòng {lines.get(other, "?")} và {lines.get(code, "?")})'
            raise InputError(f'{KIND_NAMES[kind]}: mã "{other}" và "{code}" chỉ khác chữ hoa/thường{where}; '
                             'hãy dùng một cách viết')
        ids[key] = len(names)
        names.append(code)
    return EntityTable(kind, tuple(names), MappingProxyType(ids))


@dataclass(frozen=True)
class Catalog:
    tables: MappingProxyType          # kind -> EntityTable
    sessions: tuple                   # original Session records, index = session ID
    rooms: tuple                      # original Room records, index = room ID
    problem: ProblemSnapshot          # immutable originals, for exports and checks
    encoded: ProblemSnapshot          # immutable integer-only solver input
    generated_session_ids: bool       # session codes were made up by the loader (CB-CTT)

    # ---------------------------------------------------------------- lookups
    def table(self, kind) -> EntityTable:
        return self.tables[kind]

    def name(self, kind, ident) -> str:
        return self.tables[kind].name(ident)

    def lookup(self, kind, text):
        """Original code for text typed by a user (case/space/Unicode-insensitive), or None."""
        ident = self.tables[kind].ids.get(natural_key(text))
        return None if ident is None else self.tables[kind].names[ident]

    def session(self, ident) -> Session:
        return self.sessions[ident]

    # ---------------------------------------------------------------- decoding
    def decode_slot(self, slot: Slot) -> Slot:
        return Slot(self.name('d', slot.day), slot.period, self.name('r', slot.room_id))

    def decode_assignment(self, assignment: dict) -> dict:
        """{session ID: Slot of IDs} -> {original session code: Slot of original names}."""
        return {self.name('s', sid): self.decode_slot(slot) for sid, slot in assignment.items()}

    def encode_assignment(self, assignment: dict) -> dict:
        """Original session/slot codes -> IDs, using this catalog's mappings."""
        S, D, R = (self.tables[k] for k in 'sdr')
        return {S.id_of(sid): Slot(D.id_of(slot.day), slot.period, R.id_of(slot.room_id))
                for sid, slot in assignment.items()}

    def render(self, text: str) -> str:
        """Replace ``refs`` tokens with original names; unknown IDs are kept visible as '?'."""
        def resolve(kind, value):
            try:
                return self.name(kind, int(value))
            except (KeyError, ValueError, IndexError):
                return '?'
        return refs.render(text, resolve)

    def decode_finding(self, finding: dict) -> dict:
        out = {k: v for k, v in finding.items() if k != 'session_id'}
        out['message'] = self.render(finding['message'])
        if finding.get('session_id') is not None and isinstance(finding['session_id'], int):
            out['session_id'] = self.name('s', finding['session_id'])
        return out

    # ---------------------------------------------------------------- encoding of user options
    def encode_constraints(self, cons):
        """Constraints written with original names (already validated) -> the same with IDs."""
        from .lns.constraints import Constraints
        D, R, T, S = (self.tables[k] for k in 'drts')
        rooms = [r.room_id for r in self.problem.rooms]
        preferred = set()
        for prefix in cons.preferred_rooms:
            preferred.update(R.id_of(r) for r in rooms if r == prefix or r.startswith(prefix))
        values = {
            'blocked_halves': tuple((D.id_of(d), h) for d, h in cons.blocked_halves),
            'excluded_rooms': tuple(R.id_of(r) for r in cons.excluded_rooms),
            'teacher_days_off': tuple((T.id_of(t), D.id_of(d)) for t, d in cons.teacher_days_off),
            'pinned': {S.id_of(sid): Slot(D.id_of(s.day), s.period, R.id_of(s.room_id))
                       for sid, s in cons.pinned.items()},
            # resolved to the matching room IDs; ``()`` would mean "no preference", so an
            # unmatched prefix keeps an impossible ID (-1) to stay "outside every room"
            'preferred_rooms': tuple(sorted(preferred)) or ((-1,) if cons.preferred_rooms else ()),
        }
        return replace(cons, **values)


def resolve_constraints(catalog: Catalog, data: dict | None):
    """User options typed with original names -> validated Constraints (original names).

    Names are matched case/space-insensitively through the Catalog; a name that matches
    nothing is passed through unchanged, so the validation error quotes exactly what the
    user typed."""
    from .lns.constraints import Constraints
    data = dict(data or {})

    def canon(kind, text):
        found = catalog.lookup(kind, text) if isinstance(text, str) else None
        return text if found is None else found

    try:
        if 'blocked_halves' in data:
            data['blocked_halves'] = [(canon('d', d), h) for d, h in data['blocked_halves']]
        if 'teacher_days_off' in data:
            data['teacher_days_off'] = [(canon('t', t), canon('d', d)) for t, d in data['teacher_days_off']]
        if 'excluded_rooms' in data:
            data['excluded_rooms'] = [canon('r', r) for r in data['excluded_rooms']]
        if 'pinned' in data:
            pinned = {}
            for sid, value in dict(data['pinned']).items():
                if isinstance(value, dict):
                    value = {**value, 'day': canon('d', value.get('day')), 'room_id': canon('r', value.get('room_id'))}
                elif isinstance(value, (list, tuple)) and len(value) == 3:
                    value = (canon('d', value[0]), value[1], canon('r', value[2]))
                pinned[canon('s', sid)] = value
            data['pinned'] = pinned
    except (TypeError, ValueError) as exc:
        raise ValueError(f'Ràng buộc sai định dạng: {exc}') from None
    return Constraints.from_dict(data, catalog.problem)


def build_catalog(problem: Problem) -> Catalog:
    """Number every entity of ``problem`` and build the integer-only problem."""
    lines = problem.metadata.get('lines', {})
    session_lines = {sid: line for (kind, sid), line in lines.items() if kind == 'session'}
    room_lines = {rid: line for (kind, rid), line in lines.items() if kind == 'room'}
    sessions = problem.sessions

    def session_lines_for(field):
        return {getattr(s, field): session_lines[s.session_id] for s in reversed(sessions)
                if s.session_id in session_lines}

    tables = {
        's': _table('s', [s.session_id for s in sessions], session_lines),
        'c': _table('c', [s.course_id for s in sessions] + [k for k in problem.min_working_days]
                    + [c for c, _, _ in problem.course_unavailability], session_lines_for('course_id')),
        't': _table('t', [s.teacher_id for s in sessions] + [k[0] for k in problem.availability]
                    + [k[0] for k in problem.preferences], session_lines_for('teacher_id')),
        'g': _table('g', [s.group_id for s in sessions], session_lines_for('group_id')),
        'q': _table('q', [c for s in sessions for c in s.curriculum_ids]),
        'r': _table('r', [r.room_id for r in problem.rooms], room_lines),
        'd': _table('d', list(problem.days), ordered=True),
        'x': _table('x', [s.section for s in sessions], session_lines_for('section')),
        'y': _table('y', [s.room_type for s in sessions] + [r.room_type for r in problem.rooms]),
    }
    S, C, T, G, Q, R, D, X, Y = (tables[k] for k in 'sctgqrdxy')

    def slot(value: Slot) -> Slot:
        return Slot(D.id_of(value.day), value.period, R.id_of(value.room_id))

    enc_sessions = [Session(S.id_of(s.session_id), C.id_of(s.course_id), T.id_of(s.teacher_id), G.id_of(s.group_id),
                            s.size, s.duration, Y.id_of(s.room_type), tuple(Q.id_of(c) for c in s.curriculum_ids),
                            s.weeks, X.id_of(s.section)) for s in sessions]
    enc_rooms = [Room(R.id_of(r.room_id), r.capacity, Y.id_of(r.room_type)) for r in problem.rooms]
    encoded = Problem(
        sessions=enc_sessions, rooms=enc_rooms, days=list(range(len(D))),
        periods_per_day=problem.periods_per_day,
        availability={(T.id_of(t), D.id_of(d), p): v for (t, d, p), v in problem.availability.items()},
        preferences={(T.id_of(t), D.id_of(d), p): v for (t, d, p), v in problem.preferences.items()},
        weights=dict(problem.weights), time_limit_seconds=problem.time_limit_seconds,
        late_periods=None if problem.late_periods is None else set(problem.late_periods),
        room_unavailability={(R.id_of(r), D.id_of(d), p) for r, d, p in problem.room_unavailability},
        locked_sessions={S.id_of(sid): slot(v) for sid, v in problem.locked_sessions.items()},
        formulation=problem.formulation,
        course_unavailability={(C.id_of(c), D.id_of(d), p) for c, d, p in problem.course_unavailability},
        min_working_days={C.id_of(c): n for c, n in problem.min_working_days.items()},
        metadata={'encoded': True})
    by_id = [None] * len(S)
    for s in sessions:
        by_id[S.id_of(s.session_id)] = s
    rooms_by_id = [None] * len(R)
    for r in problem.rooms:
        rooms_by_id[R.id_of(r.room_id)] = r
    return Catalog(MappingProxyType(tables), tuple(by_id), tuple(rooms_by_id),
                   ProblemSnapshot.capture(problem), ProblemSnapshot.capture(encoded),
                   bool(problem.metadata.get('generated_session_ids')))
