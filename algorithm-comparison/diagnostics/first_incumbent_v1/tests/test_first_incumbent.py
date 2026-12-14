"""Targeted tests for the first-incumbent observer and diagnostic supervisor.

Run from algorithm-comparison/:
    python -m unittest discover -s diagnostics/first_incumbent_v1/tests
Uses the frozen main-v1 source snapshot (never the live product modules).
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

DIAG = Path(__file__).resolve().parents[1]
COMPARISON = DIAG.parents[1]
REPO = COMPARISON.parent
MAIN = COMPARISON / '../data-collected/05-results/algorithm-comparison' / 'main-v1'
SNAP = MAIN / 'source_snapshot'
sys.path[:0] = [str(SNAP / 'algorithm-comparison'), str(SNAP / 'du_an_xep_thoi_khoa_bieu'), str(DIAG)]

import timetable_ai.repair as repair_module  # noqa: E402  (snapshot copy)
from timetable_ai.core import Slot, import_csv, load_text  # noqa: E402
from observer import FirstIncumbentObserver  # noqa: E402

FROZEN = ['du_an_xep_thoi_khoa_bieu/timetable_ai/core.py', 'du_an_xep_thoi_khoa_bieu/timetable_ai/repair.py',
          'algorithm-comparison/adapters/current_method.py', 'algorithm-comparison/common/api.py']


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def problem(sessions, periods=3, prefs=(), outages=(), locks=()):
    rows = 'session_id,course_id,teacher_id,group_id,size,duration,room_type\n' + ''.join(
        f'{s},C,{t},{g},10,1,normal\n' for s, t, g in sessions)
    teachers = sorted({t for _s, t, _g in sessions})
    files = {
        'sessions.csv': rows, 'rooms.csv': 'room_id,capacity,room_type\nR,20,normal\n',
        'availability.csv': 'teacher_id,day,period,available\n' + ''.join(
            f'{t},T2,{p},true\n' for t in teachers for p in range(1, periods + 1)),
        'config.json': json.dumps({'days': ['T2'], 'periods_per_day': periods, 'late_periods': [periods],
                                   'weights': {'late_periods': 1, 'student_gaps': 1, 'preference_penalty': 1}}),
    }
    if prefs:
        files['preferences.csv'] = 'teacher_id,day,period,preference\n' + ''.join(
            f'{t},T2,{p},{v}\n' for t, p, v in prefs)
    if outages:
        files['room_unavailability.csv'] = 'room_id,day,period\n' + ''.join(f'R,T2,{p}\n' for p in outages)
    if locks:
        files['locked_sessions.csv'] = 'session_id,day,start_period,room_id\n' + ''.join(
            f'{s},T2,{p},R\n' for s, p in locks)
    return load_text(files)


def prev(rows):
    return import_csv('session_id,day,start_period,room_id\n' + ''.join(f'{r}\n' for r in rows))


def observe(p, previous):
    with FirstIncumbentObserver(repair_module, p) as obs:
        result = repair_module.repair_schedule(p, previous, 2.0)
    return obs, result


class ObserverUnitTests(unittest.TestCase):
    def test_returns_original_object_and_captures_first_not_last(self):
        returned = [{'total': 5.0}, {'total': 3.0}]
        calls = []

        def fake_score(prob, assignment):
            calls.append(dict(assignment))
            return returned[len(calls) - 1]
        module = types.SimpleNamespace(score=fake_score)
        p = types.SimpleNamespace(sessions=[types.SimpleNamespace(session_id='A')])
        obs = FirstIncumbentObserver(module, p).install()
        first = module.score(p, {'A': Slot('T2', 1, 'R')})
        second = module.score(p, {'A': Slot('T2', 2, 'R')})
        obs.uninstall()
        self.assertIs(first, returned[0])
        self.assertIs(second, returned[1])
        self.assertEqual(obs.first_assignment, {'A': Slot('T2', 1, 'R')})
        self.assertEqual(obs.first_score, {'total': 5.0})
        self.assertEqual(obs.calls, 2)
        self.assertTrue(obs.first_complete_ids)
        self.assertIs(module.score, fake_score)

    def test_incomplete_ids_flagged(self):
        module = types.SimpleNamespace(score=lambda prob, a: {'total': 0.0})
        p = types.SimpleNamespace(sessions=[types.SimpleNamespace(session_id='A'),
                                            types.SimpleNamespace(session_id='B')])
        with FirstIncumbentObserver(module, p) as obs:
            module.score(p, {'A': Slot('T2', 1, 'R')})
        self.assertFalse(obs.first_complete_ids)

    def test_real_score_value_unchanged(self):
        p = problem([('A', 'TA', 'GA')])
        assignment = {'A': Slot('T2', 3, 'R')}
        original = repair_module.score(p, assignment)
        with FirstIncumbentObserver(repair_module, p):
            observed = repair_module.score(p, assignment)
        self.assertEqual(observed, original)


class RepairFixtureTests(unittest.TestCase):
    def test_previous_valid_zero_time(self):
        p = problem([('A', 'TA', 'GA'), ('B', 'TB', 'GB')])
        previous = prev(['A,T2,1,R', 'B,T2,2,R'])
        obs, r = observe(p, previous)
        self.assertEqual(obs.first_assignment, previous)
        self.assertEqual(r['first_solution_seconds'], 0.0)
        self.assertEqual(r['objective'][:2], (0, 0))

    def test_forced_change(self):
        p = problem([('A', 'TA', 'GA'), ('B', 'TB', 'GB')], outages=[1])
        obs, r = observe(p, prev(['A,T2,1,R', 'B,T2,2,R']))
        self.assertIsNotNone(obs.first_assignment)
        moved = repair_module.change_summary(prev(['A,T2,1,R', 'B,T2,2,R']), obs.first_assignment)
        self.assertEqual(moved['changed_sessions'], 1)
        self.assertTrue(r['optimal'])

    def test_locked_unsat_has_no_first(self):
        p = problem([('A', 'TA', 'G'), ('B', 'TB', 'G')], locks=[('A', 1), ('B', 1)])
        obs, r = observe(p, prev(['A,T2,1,R', 'B,T2,2,R']))
        self.assertEqual(r['status'], 'UNSAT')
        self.assertIsNone(obs.first_assignment)
        self.assertEqual(obs.calls, 0)

    def test_first_incumbent_improved_later(self):
        # B is added (not in previous): its first tried slot is period 1, which carries a
        # preference penalty; branch-and-bound later finds period 2 with 0 penalty.
        p = problem([('A', 'TA', 'GA'), ('B', 'TB', 'GB')], periods=3, prefs=[('TB', 1, 7)])
        previous = prev(['A,T2,3,R'])
        obs, r = observe(p, previous)
        first = repair_module.score(p, obs.first_assignment)['total']
        self.assertEqual(obs.first_assignment['B'], Slot('T2', 1, 'R'))
        self.assertGreater(first, r['objective'][2])
        self.assertEqual(r['objective'][:2], (0, 0))
        self.assertGreater(obs.calls, 2)


class SupervisorTests(unittest.TestCase):
    def test_end_to_end_resume_budget_and_no_production_change(self):
        before = {rel: sha(REPO / rel) for rel in FROZEN}
        snap_before = sha(SNAP / 'SHA256SUMS.json')
        script = DIAG / 'run_diagnostic.py'
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'run'
            base = [sys.executable, str(script), '--main-run', str(MAIN), '--output', str(out),
                    '--instances', 'tiny_oracle_repair_unchanged', 'tiny_oracle_repair_locked_unsat']
            done = subprocess.run(base + ['--total-budget', '60', '--max-jobs', '2'], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            rows = [json.loads(x) for x in (out / 'raw' / 'current_repair_first_incumbent.jsonl').read_text(
                encoding='utf-8').splitlines()]
            self.assertEqual(len(rows), 2)
            unchanged, unsat = rows
            self.assertTrue(unchanged['first_captured'])
            self.assertEqual(unchanged['first']['native_first_solution_seconds'], 0.0)
            self.assertEqual(unchanged['first']['hard_violations'], 0)
            self.assertTrue(unchanged['first']['observed_score_equals_recomputed'])
            self.assertTrue((out / unchanged['first']['schedule_path']).exists())
            self.assertFalse(unsat['first_captured'])
            self.assertIsNone(unsat['first'])
            self.assertEqual(unsat['final']['status'], 'UNSAT')
            # non-empty output refused without --resume
            refused = subprocess.run(base + ['--total-budget', '60'], capture_output=True, text=True)
            self.assertEqual(refused.returncode, 2)
            # valid resume (same manifest): completed jobs are skipped, never rewritten
            resumed = subprocess.run(base + ['--total-budget', '60', '--resume'], capture_output=True, text=True)
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            again = (out / 'raw' / 'current_repair_first_incumbent.jsonl').read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(again), 4)  # r1 of both instances added, r0 untouched
            self.assertEqual([json.loads(x)['job_id'] for x in again[:2]], [r['job_id'] for r in rows])
            # a different manifest (budget) is refused on resume
            changed = subprocess.run(base + ['--total-budget', '61', '--resume'], capture_output=True, text=True)
            self.assertEqual(changed.returncode, 2)
            # same manifest, but budget exhausted: no new job runs (diagnostic order puts r1 next)
            fresh_out = Path(tmp) / 'run2'
            exhausted = subprocess.run([sys.executable, str(script), '--main-run', str(MAIN), '--output',
                                        str(fresh_out), '--instances', 'tiny_oracle_repair_unchanged',
                                        '--total-budget', '1.0'], capture_output=True, text=True)
            self.assertEqual(exhausted.returncode, 0, exhausted.stderr)
            self.assertIn('total_budget_exhausted', exhausted.stdout)
            self.assertFalse((fresh_out / 'raw' / 'current_repair_first_incumbent.jsonl').exists())
        self.assertEqual(before, {rel: sha(REPO / rel) for rel in FROZEN})
        self.assertEqual(snap_before, sha(SNAP / 'SHA256SUMS.json'))


if __name__ == '__main__':
    unittest.main()
