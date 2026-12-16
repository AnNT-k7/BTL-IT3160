"""Unit tests for CB-CTT parser, incremental state accuracy, and all 8 solvers."""
from __future__ import annotations

import random
import unittest
from pathlib import Path

from cb_ctt.model import CBCTTState, parse_ectt, verify_solution
from cb_ctt.solvers import (
    ALL_SOLVERS,
    _apply_kick_move,
    _sample_lecture_kick,
    _undo_kick_move,
    build_initial_feasible_state,
    run_solver,
)


DATASETS = Path(__file__).resolve().parents[1] / 'datasets'


class CBCTTBenchmarkTests(unittest.TestCase):
    def test_parse_all_vendored_instances(self):
        files = sorted(DATASETS.rglob('*.ectt'))
        self.assertGreaterEqual(len(files), 35)
        for path in files:
            inst = parse_ectt(path)
            self.assertGreater(inst.num_courses, 0, path)
            self.assertGreater(inst.num_rooms, 0, path)
            self.assertGreater(inst.total_lectures, 0, path)

    def test_incremental_state_matches_independent_verifier(self):
        for fname in ('comp/comp01.ectt', 'comp/comp05.ectt'):
            inst = parse_ectt(DATASETS / fname)
            rng = random.Random(123)
            import time
            state, _ = build_initial_feasible_state(inst, rng, time.perf_counter() + 5.0)
            self.assertIsNotNone(state, fname)
            ver = verify_solution(inst, state.export_assignments())
            self.assertTrue(ver['feasible'])
            self.assertEqual(state.soft_cost, ver['soft_total'])
            self.assertEqual(state.cap_cost, ver['room_capacity'])
            self.assertEqual(state.mwd_raw * 5, ver['min_working_days'])
            self.assertEqual(state.iso_raw * 2, ver['isolated_lectures'])
            self.assertEqual(state.stab_raw, ver['room_stability'])

            # Apply 150 random LectureKick moves (half accepted, half undone) and check exact match
            for i in range(150):
                mv = _sample_lecture_kick(state, rng)
                if mv is None:
                    continue
                before_cost = state.soft_cost
                _apply_kick_move(state, mv)
                self.assertEqual(state.conflicts, 0, f'{fname} step {i} mv={mv}')
                if i % 2 == 0:
                    _undo_kick_move(state, mv)
                    self.assertEqual(state.soft_cost, before_cost)
                if i % 15 == 0:
                    v = verify_solution(inst, state.export_assignments())
                    self.assertTrue(v['feasible'])
                    self.assertEqual(state.soft_cost, v['soft_total'])

    def test_all_eight_solvers_valid_on_comp01(self):
        inst = parse_ectt(DATASETS / 'comp/comp01.ectt')
        for solver_name in ALL_SOLVERS:
            with self.subTest(solver=solver_name):
                res = run_solver(solver_name, inst, time_limit=2.0, seed=42)
                if solver_name == 'milp':
                    self.assertIn(res['status'], ('OPTIMAL', 'FEASIBLE', 'TIMEOUT'))
                    if not res['feasible']:
                        continue
                else:
                    self.assertTrue(res['feasible'], f'{solver_name}: {res["status"]}')
                self.assertIsNotNone(res['soft_cost'])
                self.assertGreaterEqual(res['soft_cost'], 0)
                ver = verify_solution(inst, res['assignments'])
                self.assertTrue(ver['feasible'])
                self.assertEqual(ver['soft_total'], res['soft_cost'])


if __name__ == '__main__':
    unittest.main()
