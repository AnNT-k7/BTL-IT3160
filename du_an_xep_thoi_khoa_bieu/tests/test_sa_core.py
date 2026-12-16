"""Unit tests for the new sa_core solver (dom/wdeg + LCV + Restarts & Biased SA LectureKick)."""
from __future__ import annotations

import unittest
from dataclasses import replace

from data_paths import DATA_ROOT
from timetable_ai.core import improve_schedule, load_directory, score, solve, validate_schedule


APP_DATA = DATA_ROOT / '03-application-data'


class SACoreTests(unittest.TestCase):
    def test_sa_core_solves_all_feasible_application_datasets(self):
        for name in ('small', 'demo', 'large', 'tight_demo', 'backtracking'):
            with self.subTest(dataset=name):
                problem = load_directory(APP_DATA / name)
                res = solve(problem, 'sa_core', 5.0)
                self.assertEqual(res['status'], 'FEASIBLE')
                self.assertEqual(validate_schedule(problem, res['assignment']), [])
                self.assertEqual(res['score'], score(problem, res['assignment']))

    def test_sa_core_proves_unsat_and_handles_zero_timeout(self):
        unsat = load_directory(APP_DATA / 'unsat')
        self.assertEqual(solve(unsat, 'sa_core', 5.0)['status'], 'UNSAT')
        demo = load_directory(APP_DATA / 'demo')
        self.assertEqual(solve(demo, 'sa_core', 0.0)['status'], 'TIMEOUT')

    def test_simulated_annealing_improves_or_matches_and_respects_locks(self):
        problem = load_directory(APP_DATA / 'large')
        res = solve(problem, 'sa_core', 5.0)
        self.assertEqual(res['status'], 'FEASIBLE')
        initial = res['assignment']

        # Lock first session and run SA
        first_sid = problem.sessions[0].session_id
        locked_problem = replace(problem, locked_sessions={first_sid: initial[first_sid]})
        sa_res = improve_schedule(locked_problem, initial, time_limit=0.8, method='simulated_annealing', seed=42)
        hc_res = improve_schedule(locked_problem, initial, time_limit=0.8, method='hill_climbing')

        self.assertEqual(validate_schedule(locked_problem, sa_res['assignment']), [])
        self.assertEqual(sa_res['assignment'][first_sid], initial[first_sid])
        self.assertLessEqual(sa_res['after']['total'], sa_res['before']['total'])
        self.assertLessEqual(sa_res['after']['total'], hc_res['after']['total'])

    def test_improve_schedule_rejects_invalid_method_and_handles_zero_budget(self):
        problem = load_directory(APP_DATA / 'demo')
        initial = solve(problem, 'sa_core', 5.0)['assignment']
        zero = improve_schedule(problem, initial, time_limit=0.0)
        self.assertEqual(zero['assignment'], initial)
        self.assertEqual(zero['moves'], 0)
        with self.assertRaises(ValueError):
            improve_schedule(problem, initial, time_limit=0.5, method='unknown_method')


if __name__ == '__main__':
    unittest.main()
