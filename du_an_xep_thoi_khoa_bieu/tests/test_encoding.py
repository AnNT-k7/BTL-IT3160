"""Contracts at the ingest / integer solver / presentation boundaries."""
import ast
import json
import unittest
import unicodedata
from dataclasses import asdict, replace
from pathlib import Path

from timetable_ai.cbctt import load_cbctt
from timetable_ai.core import InputError, Slot, load_text, validate_schedule
from timetable_ai.encoding import build_catalog, resolve_constraints
from timetable_ai.lns import SolveOptions, solve as solve_ids
from timetable_ai.pipeline import solve
from timetable_ai.presenter import schedule_view, table_rows, view_dict


def named_files():
    return {
        'sessions.csv': 'session_id,course_id,teacher_id,group_id,size,duration,room_type,weeks,section,course_name,class_code,class_type\n'
                        'L02-B1,IT2,GV2,N2,20,1,,1-3,L02,Toán,L02,BT\n'
                        'L01-B1,IT1,GV1,N1,30,2,normal,1-3,L01,Trí tuệ nhân tạo,L01,LT\n',
        'rooms.csv': 'room_id,capacity,room_type\nD9-201,40,normal\nD3-101,35,normal\n',
        'availability.csv': 'teacher_id,day,period,available\n' + ''.join(
            f'{t},{d},{p},true\n' for t in ('GV1', 'GV2') for d in ('T3', 'T2') for p in range(1, 5)),
        'preferences.csv': 'teacher_id,day,period,preference\nGV1,T2,1,2\n',
        'room_unavailability.csv': 'room_id,day,period\nD9-201,T3,4\n',
        'locked_sessions.csv': 'session_id,day,start_period,room_id\nL01-B1,T2,1,D3-101\n',
        'config.json': json.dumps({'days': ['T3', 'T2'], 'periods_per_day': 4}),
    }


ECTT = '''Name: encoding-contract
Courses: 2
Rooms: 2
Days: 2
Periods_per_day: 3
Curricula: 1
UnavailabilityConstraints: 1
COURSES:
IT1 GV1 2 1 25
IT2 GV2 1 1 20
ROOMS:
D3-101 30
D9-201 40
CURRICULA:
N1 2 IT1 IT2
UNAVAILABILITY_CONSTRAINTS:
IT1 0 2
END.
'''


class CatalogTests(unittest.TestCase):
    def test_catalog_owns_deeply_immutable_problem_snapshots(self):
        problem = load_text(named_files())
        catalog = build_catalog(problem)
        problem.sessions.clear()
        problem.days[0] = 'changed'
        problem.metadata['lines'].clear()
        self.assertEqual(len(catalog.problem.sessions), 2)
        self.assertEqual(catalog.problem.days, ('T3', 'T2'))
        self.assertTrue(catalog.problem.metadata['lines'])
        for snapshot in (catalog.problem, catalog.encoded):
            with self.assertRaises(AttributeError):
                snapshot.days = ()
            with self.assertRaises(TypeError):
                snapshot.weights['late_periods'] = 99
            with self.assertRaises(AttributeError):
                snapshot.sessions.clear()
            with self.assertRaises(TypeError):
                snapshot.metadata['extra'] = True

    def test_original_records_round_trip_every_field(self):
        for problem in (load_text(named_files()), load_cbctt('contract.ectt', text=ECTT)):
            catalog = build_catalog(problem)
            for session in problem.sessions:
                self.assertEqual(asdict(catalog.session(catalog.table('s').id_of(session.session_id))), asdict(session))
            for room in problem.rooms:
                self.assertEqual(asdict(catalog.rooms[catalog.table('r').id_of(room.room_id)]), asdict(room))

    def test_assignment_round_trip(self):
        catalog = build_catalog(load_text(named_files()))
        original = {'L01-B1': Slot('T2', 1, 'D3-101'), 'L02-B1': Slot('T3', 2, 'D9-201')}
        self.assertEqual(catalog.decode_assignment(catalog.encode_assignment(original)), original)

    def test_catalog_is_deterministic_and_mappings_are_immutable(self):
        problem = load_text(named_files())
        catalogs = [build_catalog(problem), build_catalog(problem),
                    build_catalog(replace(problem, sessions=list(reversed(problem.sessions)), rooms=list(reversed(problem.rooms))))]
        for kind in catalogs[0].tables:
            self.assertEqual(catalogs[0].table(kind), catalogs[1].table(kind))
            self.assertEqual(catalogs[0].table(kind), catalogs[2].table(kind))
        with self.assertRaises(TypeError):
            catalogs[0].table('s').ids['new'] = 99
        self.assertEqual(catalogs[0].table('d').names, ('T3', 'T2'))

    def test_encoded_identifiers_are_integers(self):
        for problem in (load_text(named_files()), load_cbctt('contract.ectt', text=ECTT)):
            encoded = build_catalog(problem).encoded
            for session in encoded.sessions:
                for field in ('session_id', 'course_id', 'teacher_id', 'group_id', 'room_type', 'section'):
                    self.assertIs(type(getattr(session, field)), int, field)
                self.assertTrue(all(type(c) is int for c in session.curriculum_ids))
                self.assertEqual((session.course_name, session.class_code, session.class_type), ('', '', ''))
            self.assertTrue(all(type(d) is int for d in encoded.days))
            for room in encoded.rooms:
                self.assertIs(type(room.room_id), int)
                self.assertIs(type(room.room_type), int)
            for mapping in (encoded.availability, encoded.preferences):
                self.assertTrue(all(all(type(x) is int for x in key) for key in mapping))
            for entries in (encoded.course_unavailability, encoded.room_unavailability):
                self.assertTrue(all(all(type(x) is int for x in key) for key in entries))
            self.assertTrue(all(type(c) is int for c in encoded.min_working_days))
            for sid, slot in encoded.locked_sessions.items():
                self.assertTrue(all(type(x) is int for x in (sid, slot.day, slot.period, slot.room_id)))

    def test_csv_presenter_matches_every_original_field(self):
        catalog = build_catalog(load_text(named_files()))
        assignment = {'L01-B1': Slot('T2', 1, 'D3-101'), 'L02-B1': Slot('T3', 2, 'D9-201')}
        view = schedule_view(catalog, catalog.encode_assignment(assignment))
        self.assertEqual([r.day for r in view.sessions], ['T3', 'T2'])
        by_id = {s.session_id: s for s in catalog.problem.sessions}
        for row in view.sessions:
            session, slot = by_id[row.session_code], assignment[row.session_code]
            self.assertEqual(asdict(row), dict(
                course_code=session.course_id, course_name=session.course_name, class_code=session.class_code,
                class_type=session.class_type, session_code=session.session_id, lecture='', groups=(session.group_id,),
                day=slot.day, day_index=catalog.problem.days.index(slot.day), start_period=slot.period,
                end_period=slot.period + session.duration - 1, duration=session.duration, weeks='1-3',
                room=slot.room_id, teacher=session.teacher_id, size=session.size))
        self.assertNotIn('_debug_ids', view_dict(view))
        self.assertIn('_debug_ids', view_dict(view, {'session': 0}))

    def test_ectt_presenter_uses_original_codes_and_generated_lecture_labels(self):
        catalog = build_catalog(load_cbctt('contract.ectt', text=ECTT))
        assignment = {s.session_id: Slot(catalog.problem.days[i % 2], i + 1, 'D3-101')
                      for i, s in enumerate(catalog.problem.sessions)}
        view = schedule_view(catalog, catalog.encode_assignment(assignment))
        originals = {s.session_id: s for s in catalog.problem.sessions}
        for row in view.sessions:
            session = originals[f'{row.course_code}#{row.lecture.split()[-1]}']
            slot = assignment[session.session_id]
            self.assertEqual(asdict(row), dict(
                course_code=session.course_id, course_name='', class_code='', class_type='', session_code='',
                lecture='buổi ' + session.session_id.rsplit('#', 1)[1], groups=session.curriculum_ids,
                day=slot.day, day_index=catalog.problem.days.index(slot.day), start_period=slot.period,
                end_period=slot.period, duration=1, weeks='', room=slot.room_id, teacher=session.teacher_id, size=session.size))
        self.assertTrue(all(row[7].startswith('buổi ') for row in table_rows(view)[1:]))

    def test_view_strings_are_original_values_or_documented_labels(self):
        for problem in (load_text(named_files()), load_cbctt('contract.ectt', text=ECTT)):
            catalog = build_catalog(problem)
            assignment = {s.session_id: Slot(problem.days[0], 1, problem.rooms[0].room_id) for s in problem.sessions}
            view = schedule_view(catalog, catalog.encode_assignment(assignment))
            allowed = {'', '1-3'} | set(problem.days)
            for record in [*problem.sessions, *problem.rooms]:
                for value in asdict(record).values():
                    if isinstance(value, str):
                        allowed.add(value)
                    elif isinstance(value, tuple):
                        allowed.update(x for x in value if isinstance(x, str))
            allowed.update(f'buổi {i}' for i in range(1, len(problem.sessions) + 1))

            def check(value):
                if isinstance(value, str):
                    self.assertIn(value, allowed)
                elif isinstance(value, dict):
                    for item in value.values():
                        check(item)
                elif isinstance(value, (list, tuple)):
                    for item in value:
                        check(item)
            check(view_dict(view))

    def test_pipeline_preserves_solver_cost_and_valid_assignments(self):
        problem = load_text(named_files())
        options = SolveOptions(time_limit=5, max_iterations=20, seed=4, pool_size=2)
        raw, decoded = solve_ids(problem, options=options), solve(problem, options=options)
        self.assertEqual(decoded['status'], 'FEASIBLE')
        self.assertEqual([s['cost'] for s in decoded['schedules']], [s['cost'] for s in raw['schedules']])
        for schedule in decoded['schedules']:
            self.assertEqual(validate_schedule(problem, schedule['assignment']), [])

    def test_findings_are_decoded(self):
        catalog = build_catalog(load_text(named_files()))
        sid = catalog.table('s').id_of('L01-B1')
        finding = catalog.decode_finding({'kind': 'proof', 'message': f'Buổi ⟦s:{sid}⟧', 'session_id': sid})
        self.assertEqual(finding['session_id'], 'L01-B1')
        self.assertEqual(finding['message'], 'Buổi L01-B1')
        result = solve(catalog.problem, {'excluded_rooms': ['D3-101', 'D9-201']}, SolveOptions(time_limit=2))
        self.assertTrue(result['findings'])
        self.assertNotIn('⟦', json.dumps(result['findings'], ensure_ascii=False))

    def test_solver_does_not_import_presentation_layers(self):
        folder = Path(__file__).resolve().parents[1] / 'timetable_ai' / 'lns'
        forbidden = {'encoding', 'presenter', 'pipeline'}
        for path in folder.iterdir():
            if path.suffix != '.py':
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or '', *[alias.name for alias in node.names]]
                else:
                    continue
                self.assertFalse(forbidden.intersection(part for name in names for part in name.split('.')), path)


class InputContracts(unittest.TestCase):
    def test_duplicate_errors_include_original_name_and_line(self):
        files = named_files()
        files['sessions.csv'] += files['sessions.csv'].splitlines()[1] + '\n'
        with self.assertRaisesRegex(InputError, 'sessions.csv:4.*L02-B1.*IT2'):
            load_text(files)
        files = named_files()
        files['rooms.csv'] += 'D3-101,35,normal\n'
        with self.assertRaisesRegex(InputError, 'rooms.csv:4.*D3-101'):
            load_text(files)

    def test_case_only_codes_report_both_source_lines(self):
        for old, new in (('L01-B1', 'l02-b1'), ('IT1', 'it2'), ('GV1', 'gv2'), ('N1', 'n2')):
            files = named_files()
            files['sessions.csv'] = files['sessions.csv'].replace(old, new)
            # Keep teacher references valid so the catalog, rather than the CSV loader, rejects the case collision.
            if old == 'GV1':
                files['availability.csv'] = files['availability.csv'].replace('GV1', 'gv2')
                files['preferences.csv'] = files['preferences.csv'].replace('GV1', 'gv2')
            files.pop('locked_sessions.csv')
            with self.subTest(field=old), self.assertRaisesRegex(InputError, r'dòng 2 và 3|dòng 3 và 2'):
                build_catalog(load_text(files))

    def test_case_only_rooms_report_lines(self):
        files = named_files()
        files['rooms.csv'] += 'd3-101,35,normal\n'
        with self.assertRaisesRegex(InputError, r'dòng 3 và 4'):
            build_catalog(load_text(files))

    def test_missing_value_reports_file_and_line(self):
        files = named_files()
        files['sessions.csv'] = files['sessions.csv'].replace('L02-B1,IT2', 'L02-B1,')
        with self.assertRaisesRegex(InputError, 'sessions.csv:2'):
            load_text(files)

    def test_unknown_references_are_input_errors(self):
        for name, old, new in (('availability.csv', 'GV2', 'Unknown teacher'),
                               ('locked_sessions.csv', 'L01-B1', 'Unknown session')):
            files = named_files()
            files[name] = files[name].replace(old, new)
            with self.subTest(file=name), self.assertRaisesRegex(InputError, name):
                load_text(files)
        with self.assertRaisesRegex(InputError, 'unknown course UNKNOWN'):
            load_cbctt('contract.ectt', text=ECTT.replace('N1 2 IT1 IT2', 'N1 2 IT1 UNKNOWN'))

    def test_conflicting_course_names_are_rejected(self):
        files = named_files()
        files['sessions.csv'] = files['sessions.csv'].replace('L01-B1,IT1', 'L01-B1,IT2')
        with self.assertRaisesRegex(InputError, 'sessions.csv:3 course_name'):
            load_text(files)

    def test_user_names_match_case_whitespace_and_unicode(self):
        files = named_files()
        for name in files:
            files[name] = files[name].replace('D3-101', 'Phòng-101')
        catalog = build_catalog(load_text(files))
        typed = unicodedata.normalize('NFD', ' PHÒNG-101 ')
        cons = resolve_constraints(catalog, {'excluded_rooms': [typed], 'blocked_halves': [[' t2 ', 'morning']]})
        self.assertEqual(cons.excluded_rooms, ('Phòng-101',))
        self.assertEqual(cons.blocked_halves, (('T2', 'morning'),))

    def test_unknown_user_name_keeps_exact_input(self):
        typed = '  NoSuchRoom-é  '
        with self.assertRaises(ValueError) as caught:
            resolve_constraints(build_catalog(load_text(named_files())), {'excluded_rooms': [typed]})
        self.assertIn(typed, str(caught.exception))

    def test_csv_and_ectt_normalize_nfc(self):
        files = {n: unicodedata.normalize('NFD', t) for n, t in named_files().items()}
        self.assertEqual(load_text(files).sessions[1].course_name, 'Trí tuệ nhân tạo')
        text = unicodedata.normalize('NFD', ECTT.replace('IT1', 'Toán'))
        problem = load_cbctt('contract.ectt', text=text)
        self.assertEqual(problem.sessions[0].course_id, 'Toán')
        from timetable_ai.cbctt import independent_check
        assignment = {'Toán#1': Slot('Ngày 1', 1, 'D3-101'),
                      'Toán#2': Slot('Ngày 2', 1, 'D3-101'), 'IT2#1': Slot('Ngày 1', 2, 'D3-101')}
        self.assertTrue(independent_check(problem, assignment)['feasible'])


if __name__ == '__main__':
    unittest.main()
