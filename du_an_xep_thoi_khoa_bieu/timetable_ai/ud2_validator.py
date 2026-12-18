"""Independent ITC 2007 UD2 checker for the author's .ectt input and schedule.

ROOM_CONSTRAINTS, daily lecture bounds and double-lecture fields are intentionally
not UD2 constraints; the author's Faculty parser also ignores these extensions.
"""
from collections import Counter, defaultdict
from pathlib import Path
import json
import argparse
import unicodedata


def load_instance(path, *, text=None):
    header, sections = {}, {}
    current = None
    for raw in (Path(path).read_text(encoding='utf-8-sig') if text is None else text).splitlines():
        line = unicodedata.normalize('NFC', raw.strip())
        if not line or line.startswith('#') or line == 'END.':
            continue
        if line.endswith(':'):
            current = line[:-1]
            sections[current] = []
        elif current is None:
            key, value = line.split(':', 1)
            header[key] = value.strip()
        else:
            sections[current].append(line.split())
    courses = {}
    for row in sections['COURSES']:
        name, teacher, lectures, days, students = row[:5]
        courses[name] = dict(teacher=teacher, lectures=int(lectures),
                             days=min(int(days), int(lectures)), students=int(students))
    rooms = {row[0]: int(row[1]) for row in sections['ROOMS']}
    curricula = {}
    for ordinal, row in enumerate(sections['CURRICULA']):
        if len(row[2:]) != int(row[1]):
            raise ValueError(f'Invalid curriculum {row[0]}')
        # Row identity, not a possibly repeated human label, defines the curriculum.
        curricula[str(ordinal)] = set(row[2:])
    unavailable = {(c, int(d), int(p)) for c, d, p in sections['UNAVAILABILITY_CONSTRAINTS']}
    if len(courses) != int(header['Courses']) or len(rooms) != int(header['Rooms']):
        raise ValueError('Input counts do not match header')
    return dict(header=header, courses=courses, rooms=rooms, curricula=curricula,
                unavailable=unavailable, days=int(header['Days']), periods=int(header['Periods_per_day']))


def validate(instance, schedule_path=None, *, text=None):
    rows, claimed_cost = [], None
    for line in (Path(schedule_path).read_text(encoding='utf-8-sig') if text is None else text).splitlines():
        row = unicodedata.normalize('NFC', line).split()
        if not row:
            continue
        if row[0] == 'Cost:':
            claimed_cost = int(row[1])
            continue
        if row[0] in ('Time:', 'Violations:'):
            continue
        if len(row) != 4:
            raise ValueError(f'Invalid schedule row: {line}')
        c, r, d, p = row
        rows.append((c, r, int(d), int(p)))
    courses, rooms = instance['courses'], instance['rooms']
    hard = Counter()
    counts = Counter(c for c, _, _, _ in rows)
    for c, spec in courses.items():
        hard['lecture_count'] += abs(spec['lectures'] - counts[c])
    cells, teachers, course_periods = Counter(), Counter(), Counter()
    by_course = defaultdict(list)
    capacity = 0
    for c, r, d, p in rows:
        if c not in courses or r not in rooms or not 0 <= d < instance['days'] or not 0 <= p < instance['periods']:
            hard['invalid_assignment'] += 1
            continue
        cells[r, d, p] += 1
        teachers[courses[c]['teacher'], d, p] += 1
        course_periods[c, d, p] += 1
        hard['unavailability'] += (c, d, p) in instance['unavailable']
        by_course[c].append((r, d, p))
        capacity += max(0, courses[c]['students'] - rooms[r])
    for name, counter in (('room_occupancy', cells), ('teacher_conflicts', teachers),
                          ('same_course_overlap', course_periods)):
        hard[name] = sum(v * (v - 1) // 2 for v in counter.values())
    isolated = 0
    for members in instance['curricula'].values():
        times = Counter((d, p) for c in members for _, d, p in by_course[c])
        hard['curriculum_conflicts'] += sum(v * (v - 1) // 2 for v in times.values())
        isolated += sum(v for (d, p), v in times.items()
                        if not times[d, p - 1] and not times[d, p + 1])
    stability = sum(max(0, len({r for r, _, _ in by_course[c]}) - 1) for c in courses)
    working = sum(max(0, spec['days'] - len({d for _, d, _ in by_course[c]}))
                  for c, spec in courses.items())
    components = dict(room_capacity=capacity, room_stability=stability,
                      min_working_days=working, isolated_lectures=isolated)
    cost = capacity + stability + 5 * working + 2 * isolated
    hard_count = sum(hard.values())
    return dict(feasible=hard_count == 0, hard_violations=hard_count, hard_components=dict(hard),
                soft_components=components, cost=cost, claimed_cost=claimed_cost,
                cost_matches=claimed_cost is None or cost == claimed_cost, lectures=len(rows),
                formulation='ITC2007 UD2', ignored_extensions=['ROOM_CONSTRAINTS', 'daily_bounds', 'double_lectures'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('instance', type=Path)
    parser.add_argument('schedule', type=Path)
    args = parser.parse_args()
    result = validate(load_instance(args.instance), args.schedule)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['feasible'] and result['cost_matches'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
