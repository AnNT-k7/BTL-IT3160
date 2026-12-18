"""CB-CTT/UD2 input and objective; legacy CSV remains a separate formulation."""
from collections import defaultdict
import hashlib
import unicodedata
from pathlib import Path


def load_cbctt(path, *, text=None, limits=None):
    from .core import InputError, Problem, Room, Session
    path = Path(path)
    header, sections = {}, {}
    section = None
    try:
        raw = path.read_bytes() if text is None else text.encode('utf-8')
        source_lines = {}
        for line_number, original in enumerate(raw.decode('utf-8-sig').splitlines(), 1):
            line = unicodedata.normalize('NFC', original.strip())
            if not line or line.startswith('#') or line == 'END.':
                continue
            if line.endswith(':'):
                section = line[:-1]
                if section in sections:
                    raise ValueError(f'duplicate section {section}')
                sections[section] = []
            elif section is None:
                key, value = line.split(':', 1)
                if key in header:
                    raise ValueError(f'duplicate header {key}')
                header[key] = value.strip()
            else:
                row = line.split()
                sections[section].append(row)
                source_lines[(section, row[0])] = line_number
        days, periods = int(header['Days']), int(header['Periods_per_day'])
        if days <= 0 or periods <= 0:
            raise ValueError('days and periods must be positive')
        courses, min_days, normalization = {}, {}, []
        for row in sections['COURSES']:
            c, teacher, lectures, mwd, students = row[:5]
            if c in courses:
                raise ValueError(f'duplicate course {c}')
            lectures, mwd, students = int(lectures), int(mwd), int(students)
            if lectures < 0 or mwd < 0 or students < 0:
                raise ValueError(f'invalid course {c}')
            courses[c] = (teacher, lectures, students)
            min_days[c] = min(mwd, lectures)
            if mwd > lectures:
                normalization.append(dict(course=c, field='min_working_days', raw=mwd, used=lectures,
                                          reason='same correction as pinned author Faculty parser'))
        rooms = []
        room_ids = set()
        for row in sections['ROOMS']:
            r, capacity = row[:2]
            if r in room_ids or int(capacity) < 0:
                raise ValueError(f'invalid or duplicate room {r}')
            room_ids.add(r)
            rooms.append(Room(r, int(capacity), 'normal'))
        memberships = defaultdict(list)
        curricula = {}
        raw_curriculum_names = {row[0] for row in sections['CURRICULA']}
        for row_index, row in enumerate(sections['CURRICULA']):
            name, count, *members = row
            if len(members) != int(count) or len(set(members)) != len(members):
                raise ValueError(f'invalid curriculum {name}')
            if name in curricula:
                original = name
                name = f'{name}#row{row_index}'
                while name in raw_curriculum_names or name in curricula:
                    name = '@' + name
                normalization.append(dict(field='curriculum_id', raw=original, used=name,
                                          reason='duplicate label; preserve distinct rows as author vectors do'))
            curricula[name] = members
            for c in members:
                if c not in courses:
                    raise ValueError(f'unknown course {c}')
                memberships[c].append(name)
        # The format numbers days 0..n-1 and has no day names: show them as "Ngày 1".."Ngày n".
        day_names = [f'Ngày {i + 1}' for i in range(days)]
        forbidden = set()
        for c, day, period in sections['UNAVAILABILITY_CONSTRAINTS']:
            d, p = int(day), int(period)
            if c not in courses or not 0 <= d < days or not 0 <= p < periods:
                raise ValueError(f'invalid unavailability (course {c}, day {day}, period {period}): '
                                 'unknown course or out of range')
            key = c, day_names[d], p + 1
            if key in forbidden:
                normalization.append(dict(field='unavailability', raw=list(key),
                                          reason='repeated ban has the same Boolean meaning'))
            forbidden.add(key)
        for key, values in [('Courses', courses), ('Rooms', rooms), ('Curricula', curricula),
                            ('UnavailabilityConstraints', sections['UNAVAILABILITY_CONSTRAINTS'])]:
            if len(values) != int(header[key]):
                raise ValueError(f'count mismatch: {key}')
        if not courses or not rooms:
            raise ValueError('empty courses or rooms')
        n = sum(v[1] for v in courses.values())
        if n == 0:
            raise ValueError('instance has no lectures to schedule')
        if limits is not None:
            if (n > limits.max_sessions or len(courses) > limits.max_sessions or len(rooms) > limits.max_rooms or days > limits.max_days
                    or periods > limits.max_periods
                    or n * days * periods * len(rooms) > limits.max_domain_product):
                raise ValueError('CB-CTT exceeds web resource caps; use offline CLI for larger instances')
        # Lectures have no code of their own: ``course#i`` is generated, so the presenter shows
        # the course code and the lecture number instead (metadata['generated_session_ids']).
        sessions = [Session(f'{c}#{i+1}', c, teacher, f'course:{c}', students, 1, '',
                            tuple(memberships[c]))
                    for c, (teacher, lectures, students) in courses.items() for i in range(lectures)]
        availability = {(t, d, p): True for t in {v[0] for v in courses.values()}
                        for d in day_names for p in range(1, periods + 1)}
        return Problem(sessions, rooms, day_names, periods, availability, {}, {}, 10,
                       late_periods=set(), formulation='ud2', course_unavailability=forbidden,
                       min_working_days=min_days,
                       metadata=dict(generated_session_ids=True,
                                     lines={**{('session', s.session_id): source_lines[('COURSES', s.course_id)]
                                               for s in sessions},
                                            **{('room', r.room_id): source_lines[('ROOMS', r.room_id)] for r in rooms}},
                                     source=str(path.resolve()), sha256=hashlib.sha256(raw).hexdigest(),
                                     header=header, curricula=curricula, normalizations=normalization,
                                     source_text=raw.decode('utf-8-sig'),
                                     ignored_ud2_extensions={k: v for k, v in sections.items()
                                                             if k not in ('COURSES', 'ROOMS', 'CURRICULA',
                                                                          'UNAVAILABILITY_CONSTRAINTS')}))
    except (OSError, UnicodeError, KeyError, ValueError, TypeError) as exc:
        raise InputError(f'{path}: invalid CB-CTT input: {exc}') from exc


def score_parts(problem, assignment):
    """Also defined on complete conflicting assignments for local-search fitness."""
    rooms = {r.room_id: r.capacity for r in problem.rooms}
    by_course, occupied = defaultdict(list), defaultdict(set)
    capacity = 0
    for s in problem.sessions:
        slot = assignment[s.session_id]
        capacity += max(0, s.size - rooms[slot.room_id])
        by_course[s.course_id].append(slot)
        for curriculum in s.curriculum_ids:
            occupied[curriculum, slot.day].add(slot.period)
    stability = sum(max(0, len({v.room_id for v in values}) - 1) for values in by_course.values())
    working = sum(max(0, required - len({v.day for v in by_course[c]}))
                  for c, required in problem.min_working_days.items())
    isolated = sum(1 for times in occupied.values() for p in times if p - 1 not in times and p + 1 not in times)
    return dict(room_capacity=capacity, room_stability=stability, min_working_days=working,
                isolated_lectures=isolated, late_periods=0, student_gaps=0, preference_penalty=0,
                total=capacity + stability + 5 * working + 2 * isolated)


def export_sol(problem, assignment):
    from .core import validate_schedule
    errors = validate_schedule(problem, assignment)
    if errors:
        raise ValueError(f'Invalid UD2 schedule: {errors[:5]}')
    return ''.join(f'{s.course_id} {assignment[s.session_id].room_id} '
                   f'{problem.days.index(assignment[s.session_id].day)} '
                   f'{assignment[s.session_id].period-1}\n' for s in problem.sessions)


def independent_check(problem, assignment):
    from .ud2_validator import load_instance, validate
    source = load_instance(problem.metadata['source'], text=problem.metadata['source_text'])
    check = validate(source, text=export_sol(problem, assignment))
    expected = score_parts(problem, assignment)['total']
    if not check['feasible'] or check['cost'] != expected:
        raise ValueError(f'Independent UD2 validation mismatch: {check}')
    return check
