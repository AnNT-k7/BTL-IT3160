import unittest

from helpers import LEGACY, legacy, make_problem, schedule

from common.api import solve
from timetable_ai.core import import_csv, load_directory

SEARCHERS = ('bfs', 'dfs', 'ucs', 'astar_zero', 'astar_informed', 'greedy_informed')


def unsat_problem():
    # Three sessions of one group, two periods: pigeonhole UNSAT after full search.
    return make_problem([('A', 'T1', 'G', 1), ('B', 'T2', 'G', 1), ('C', 'T3', 'G', 1)], periods=2)


class StatusTests(unittest.TestCase):
    def test_unsat_proven_by_exhaustion(self):
        for name in SEARCHERS + ('current_feasibility',):
            r = solve(unsat_problem(), name, time_limit=5)
            self.assertEqual((r['status'], r['infeasibility_proven'], r['solution_found']),
                             ('UNSAT', True, False), name)
            self.assertEqual(r['termination_reason'], 'exhausted', name)

    def test_zero_budget_is_timeout_not_unsat(self):
        for name in SEARCHERS + ('current_feasibility', 'current_repair'):
            task = 'repair' if name == 'current_repair' else 'fresh'
            previous = schedule(['A,T2,1,R1']) if task == 'repair' else None
            r = solve(unsat_problem(), name, task, previous, time_limit=0.0)
            self.assertEqual(r['status'], 'TIMEOUT', name)
            self.assertFalse(r['infeasibility_proven'], name)
            self.assertFalse(r['optimality_proven'], name)

    def test_budget_cut_during_search_large_instance(self):
        r = solve(legacy('small'), 'bfs', time_limit=0.2)
        self.assertEqual((r['status'], r['termination_reason']), ('TIMEOUT', 'time_limit'))
        self.assertGreater(r['expanded_nodes'], 0)
        self.assertIsNone(r['objective'])

    def test_soft_memory_limit(self):
        r = solve(legacy('small'), 'bfs', time_limit=30, memory_limit_mb=1, options={'memory_check_every': 1})
        self.assertEqual((r['status'], r['termination_reason']), ('MEMORY_LIMIT', 'memory_limit'))
        self.assertFalse(r['infeasibility_proven'])
        self.assertTrue(r['soft_memory_checked'])

    def test_unmeasured_metrics_are_none(self):
        r = solve(legacy('backtracking'), 'current_feasibility', time_limit=5)
        for key in ('expanded_nodes', 'generated_nodes', 'max_frontier_size'):
            self.assertIsNone(r[key], key)
        self.assertIsNotNone(r['attempted_assignments'])
        b = solve(legacy('backtracking'), 'dfs', time_limit=5)
        self.assertIsNone(b['backtracks'])

    def test_unit_cost_is_not_quality_optimal(self):
        r = solve(legacy('tight_demo'), 'ucs_unit', time_limit=5)
        self.assertEqual(r['status'], 'FEASIBLE')
        self.assertFalse(r['optimality_proven'])


class AdapterTests(unittest.TestCase):
    def test_current_repair_on_legacy_demo(self):
        problem = load_directory(LEGACY / 'repair_demo')
        previous = import_csv((LEGACY / 'repair_demo' / 'previous.csv').read_text())
        r = solve(problem, 'current_repair', 'repair', previous, time_limit=5)
        u = solve(problem, 'ucs', 'repair', previous, time_limit=5)
        self.assertEqual(r['status'], 'OPTIMAL')
        self.assertEqual(r['objective'], u['objective'])
        self.assertEqual(r['hard_violations'], 0)
        self.assertTrue(r['numeric_exactness_ok'])

    def test_task_compatibility(self):
        problem = legacy('backtracking')
        with self.assertRaises(ValueError):
            solve(problem, 'current_with_local_improvement', 'repair', {}, time_limit=1)
        with self.assertRaises(ValueError):
            solve(problem, 'current_repair', 'fresh', time_limit=1)

    def test_local_improvement_keeps_first_schedule_and_budget(self):
        r = solve(legacy('small'), 'current_with_local_improvement', time_limit=2)
        self.assertEqual(r['status'], 'FEASIBLE')
        self.assertIsNotNone(r['first_schedule'])
        self.assertLessEqual(r['improved_score']['total'], r['first_schedule_score']['total'])
        self.assertLessEqual(r['improvement_budget'], 2)
        self.assertLessEqual(r['search_wall_time'], 2.5)

    def test_fractional_weights_gate_current_optimality(self):
        problem = make_problem([('A', 'T1', 'G', 1), ('B', 'T2', 'G', 1)], periods=3, late=[3],
                               weights={'late_periods': 0.1, 'student_gaps': 0.2, 'preference_penalty': 0.3})
        previous = schedule(['A,T2,1,R1', 'B,T2,2,R1'])
        r = solve(problem, 'current_repair', 'repair', previous, time_limit=5)
        self.assertFalse(r['numeric_exactness_ok'])
        self.assertTrue(r['native_optimal_flag'])
        self.assertFalse(r['optimality_proven'])
        self.assertEqual(r['status'], 'FEASIBLE')


if __name__ == '__main__':
    unittest.main()


class InvalidScheduleTests(unittest.TestCase):
    def test_invalid_schedule_clears_solution_and_proofs(self):
        from common.api import finish_solution
        from timetable_ai.core import Slot
        problem = make_problem([('A', 'T1', 'G', 1), ('B', 'T2', 'G', 1)], periods=2)
        clash = {'A': Slot('T2', 1, 'R1'), 'B': Slot('T2', 1, 'R1')}
        r = finish_solution({'status': 'OPTIMAL', 'solution_found': True, 'optimality_proven': True,
                             'infeasibility_proven': False, 'termination_reason': 'optimal_goal'},
                            problem, clash, 'fresh', None, None)
        self.assertEqual(r['status'], 'ERROR')
        self.assertFalse(r['solution_found'])
        self.assertFalse(r['optimality_proven'])
        self.assertFalse(r['infeasibility_proven'])
        self.assertIsNone(r['assignment'])
        self.assertIsNotNone(r['invalid_assignment'])
        self.assertGreater(r['hard_violations'], 0)
