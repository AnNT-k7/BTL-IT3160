
import unittest
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from support import csv_files, csv_problem, paper

from timetable_ai.core import (
    InputError, Slot, explain_slot, export_csv, import_csv, load_directory,
    load_text, score, validate_schedule,
)
from timetable_ai.lns import SolveOptions, solve as lns_solve


def solve(problem, time_limit=10, **options):
    return lns_solve(problem, options=SolveOptions(time_limit=time_limit, seed=0, **options))



class TimetableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.problem = csv_problem()

    def test_lns_returns_several_distinct_valid_schedules(self):
        result = solve(self.problem, 10, max_iterations=200, pool_size=5)
        self.assertEqual(result['status'], 'FEASIBLE')
        self.assertGreater(len(result['schedules']), 1)
        keys = {tuple(sorted(item['assignment'].items())) for item in result['schedules']}
        self.assertEqual(len(keys), len(result['schedules']))
        for item in result['schedules']:
            self.assertEqual(validate_schedule(self.problem, item['assignment']), [])
        costs = [item['cost'] for item in result['schedules']]
        self.assertEqual(costs, sorted(costs))

    def test_proven_unsat_and_timeout_are_distinct(self):
        impossible = csv_problem(overload=True)
        self.assertEqual(solve(impossible)['status'], 'UNSAT')
        self.assertEqual(solve(self.problem, 0)['status'], 'TIMEOUT')

    def test_small_inputs_are_solved(self):
        for problem in (csv_problem(groups=2, per_group=4), csv_problem(groups=6, per_group=4, seed=3)):
            result = solve(problem, 10, max_iterations=150)
            self.assertEqual(result['status'], 'FEASIBLE')
            self.assertEqual(validate_schedule(problem, result['assignment']), [])

    def test_paper_instance_is_solved_and_checked(self):
        problem = paper('comp/comp01')
        result = solve(problem, 15)
        self.assertEqual(result['status'], 'FEASIBLE')
        self.assertEqual(validate_schedule(problem, result['assignment']), [])

    def test_instance_needing_backtracking_is_solved_exactly(self):
        from timetable_ai.core import Problem, Room, Session
        sessions = [Session(name, name, name, name, 10, 1, 'normal') for name in 'ABCD']
        allowed = {'A': (1, 2), 'B': (1, 3), 'C': (1, 3), 'D': (3, 4)}
        availability = {(name, 'T2', period): period in periods
                        for name, periods in allowed.items() for period in range(1, 5)}
        problem = Problem(sessions, [Room('P', 20, 'normal')], ['T2'], 4,
                          availability, {}, self.problem.weights, 10)
        result = solve(problem)
        self.assertEqual(result['status'], 'FEASIBLE')
        self.assertTrue(result['stats']['exact']['complete'])
        self.assertEqual(validate_schedule(problem, result['assignment']), [])

    def test_export_round_trip(self):
        result = solve(self.problem)
        text = export_csv(self.problem, result['assignment'])
        reloaded = import_csv(text)
        self.assertEqual(reloaded, result['assignment'])
        self.assertEqual(validate_schedule(self.problem, reloaded), [])

    def test_explain_proposed_slot_names_the_conflict(self):
        assignment = solve(self.problem)['assignment']
        a, b = self.problem.sessions[:2]
        self.assertEqual(explain_slot(self.problem, assignment, a.session_id, assignment[a.session_id]), [])
        reasons = explain_slot(self.problem, assignment, a.session_id, assignment[b.session_id])
        self.assertTrue(any('Trùng phòng' in reason and b.session_id in reason for reason in reasons))

    def test_checker_catches_room_teacher_group_capacity_and_missing(self):
        problem = self.problem
        assignment = solve(problem)['assignment']
        a = problem.sessions[0]
        b = next(s for s in problem.sessions if s.session_id != a.session_id and s.group_id == a.group_id)
        same = dict(assignment)
        same[b.session_id] = assignment[a.session_id]
        errors = validate_schedule(problem, same)
        self.assertTrue(any(x.startswith('room_conflict:') for x in errors))
        self.assertTrue(any(x.startswith('group_conflict:') for x in errors))
        teacher_peer = next(s for s in problem.sessions if s.session_id != a.session_id and s.teacher_id == a.teacher_id)
        other_room = next(r.room_id for r in problem.rooms if r.room_id != assignment[a.session_id].room_id)
        teacher_collision = dict(assignment)
        teacher_collision[teacher_peer.session_id] = Slot(assignment[a.session_id].day,
                                                           assignment[a.session_id].period, other_room)
        self.assertTrue(any(x.startswith('teacher_conflict:') for x in validate_schedule(problem, teacher_collision)))
        missing = dict(assignment)
        del missing[a.session_id]
        self.assertIn(f'missing:{a.session_id}', validate_schedule(problem, missing))
        used_room = assignment[a.session_id].room_id
        altered = replace(problem, rooms=[replace(r, capacity=1) if r.room_id == used_room else r
                                          for r in problem.rooms])
        self.assertIn(f'room:{a.session_id}', validate_schedule(altered, assignment))

    def test_input_errors_have_file_and_line(self):
        original = csv_files()
        files = dict(original)
        files['availability.csv'] = files['availability.csv'].replace('GV01,T2,1,true', 'UNKNOWN,T2,1,true')
        with self.assertRaisesRegex(InputError, r'availability.csv:2'):
            load_text(files)
        files['availability.csv'] = original['availability.csv']
        files['rooms.csv'] = files['rooms.csv'].replace(',60,normal', ',1,normal')
        with self.assertRaisesRegex(InputError, r'sessions.csv:2 size/room_type'):
            load_text(files)

    def test_malformed_headers_rows_and_days_are_input_errors(self):
        original = csv_files()
        files = dict(original)
        files['rooms.csv'] = files['rooms.csv'].replace('room_id,capacity,room_type', 'room_id,capacity,room_type,extra')
        with self.assertRaisesRegex(InputError, 'rooms.csv:2'):
            load_text(files)
        files['rooms.csv'] = original['rooms.csv'].replace(
            'room_id,capacity,room_type', 'room_id,capacity,room_type,room_id')
        with self.assertRaisesRegex(InputError, 'tên cột bị trùng'):
            load_text(files)
        files['rooms.csv'] = original['rooms.csv']
        files['config.json'] = '{"days": [[]], "periods_per_day": 6}'
        with self.assertRaisesRegex(InputError, 'days'):
            load_text(files)

    def test_export_rejects_unavailable_second_period(self):
        assignment = solve(self.problem)['assignment']
        session = self.problem.sessions[0]
        slot = assignment[session.session_id]
        altered_availability = dict(self.problem.availability)
        altered_availability[(session.teacher_id, slot.day, slot.period + 1)] = False
        altered = replace(self.problem, availability=altered_availability)
        self.assertIn(f'availability:{session.session_id}', validate_schedule(altered, assignment))
        with self.assertRaisesRegex(ValueError, 'Không thể xuất lịch sai'):
            export_csv(altered, assignment)

    def test_cli_non_solution_exit_codes(self):
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as directory:
            folders = {}
            for name, kw in (('unsat', {'overload': True}), ('ok', {})):
                folders[name] = Path(directory) / name
                folders[name].mkdir()
                for file, text in csv_files(**kw).items():
                    (folders[name] / file).write_text(text, encoding='utf-8')
            unsat = subprocess.run([sys.executable, '-m', 'timetable_ai', 'solve', '--data', str(folders['unsat'])],
                                   cwd=root, capture_output=True, text=True)
            timeout = subprocess.run([sys.executable, '-m', 'timetable_ai', 'solve', '--data', str(folders['ok']),
                                      '--time-limit', '0'], cwd=root, capture_output=True, text=True)
        self.assertEqual(unsat.returncode, 3)
        self.assertEqual(timeout.returncode, 4)

    def test_nonfinite_time_limit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'hữu hạn'):
            solve(self.problem, float('nan'))

    def test_lns_never_returns_worse_than_its_first_schedule(self):
        result = solve(self.problem, 10, max_iterations=300, pool_size=1)
        trace = result['stats']['trace']
        if trace:
            self.assertLessEqual(result['schedules'][0]['cost'], trace[0][-1] + 1e-9)
        self.assertEqual(result['schedules'][0]['cost'], score(self.problem, result['assignment'])['total'])

    def test_swap_is_found_when_single_moves_cannot_improve(self):
        from timetable_ai.core import Problem, Room, Session
        sessions = [Session(name, name, name, name, 10, 1, 'normal') for name in 'AB']
        availability = {(name, 'T2', period): True for name in 'AB' for period in (1, 2)}
        preferences = {('A', 'T2', 1): 1, ('B', 'T2', 2): 1}
        problem = Problem(sessions, [Room('P', 20, 'normal')], ['T2'], 2,
                          availability, preferences,
                          {'late_periods': 0, 'student_gaps': 0, 'preference_penalty': 1}, 10)
        result = solve(problem, 5)
        self.assertEqual(score(problem, result['assignment'])['total'], 0)
        self.assertEqual(validate_schedule(problem, result['assignment']), [])

if __name__ == '__main__':
    unittest.main()
