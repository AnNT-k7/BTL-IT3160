"""Oracle, constraints, budgets, reproducibility and benchmark integration checks."""
import unittest

from helpers import brute_force, make_problem, schedule
from algorithms.extended import COMPLETE, LOCAL, NAMES
from common.api import deserialise_assignment, solve
from common.objectives import ObjectiveModel
from experiments.manifest import expand_jobs
from timetable_ai.core import solve as core_solve, validate_schedule


class ExtendedTests(unittest.TestCase):
    def test_complete_search_matches_independent_enumeration(self):
        for count in range(1, 5):
            p = make_problem([(str(i), 'T', 'G', 1) for i in range(count)], periods=3)
            feasible = bool(brute_force(p, ObjectiveModel(p)))
            for name in COMPLETE:
                with self.subTest(count=count, name=name):
                    r = solve(p, name, time_limit=5)
                    self.assertEqual(r['solution_found'], feasible)
                    self.assertEqual(r['infeasibility_proven'], not feasible)
                    self.assertEqual(r['status'], 'FEASIBLE' if feasible else 'UNSAT')
                    self.assertFalse(r['optimality_proven'])

    def test_all_algorithms_respect_unary_and_binary_constraints(self):
        p = make_problem([('A', 'T', 'G', 2), ('B', 'T', 'G', 1)],
                         rooms=(('R1', 50, 'normal'), ('R2', 5, 'normal')),
                         periods=4, locks=(('A', 'T2', 1, 'R1'),),
                         outages=(('R1', 'T2', 4),))
        for name in NAMES:
            with self.subTest(name=name):
                r = solve(p, name, time_limit=3, options={'max_steps': 25, 'restarts': 2})
                self.assertTrue(r['solution_found'], r)
                self.assertEqual(validate_schedule(p, deserialise_assignment(r['assignment'])), [])
                self.assertEqual(r['assignment']['A'], ['T2', 1, 'R1'])

    def test_objective_and_repair_match_exact_oracle_evaluation(self):
        p = make_problem([('A', 'T1', 'G', 1), ('B', 'T2', 'G', 1)], periods=3,
                         preferences=(('T1', 'T2', 1, 3),))
        previous = schedule(['A,T2,1,R1', 'B,T2,2,R1'])
        costs = {'day': 0.25, 'period': 2, 'room': 0.5}
        for task in ('fresh', 'repair'):
            model = ObjectiveModel(p, task, previous if task == 'repair' else None, costs)
            for name in NAMES:
                r = solve(p, name, task, previous if task == 'repair' else None,
                          time_limit=3, change_costs=costs, options={'max_steps': 15, 'restarts': 2})
                self.assertTrue(r['solution_found'], name)
                value = model.evaluate(deserialise_assignment(r['assignment']))
                self.assertEqual(r['objective'], [float(v) for v in value], (name, task))
                self.assertFalse(r['optimality_proven'])

    def test_local_failure_never_proves_unsat(self):
        p = make_problem([('A', 'T', 'G', 1), ('B', 'T', 'G', 1)], periods=1)
        for name in LOCAL:
            r = solve(p, name, time_limit=3, options={'max_steps': 4, 'restarts': 1})
            self.assertEqual(r['status'], 'NO_SOLUTION', name)
            self.assertFalse(r['infeasibility_proven'])
            self.assertIsNone(r['assignment'])

    def test_empty_domains_are_sound_unsat_even_for_local_methods(self):
        p = make_problem([('A', 'T', 'G', 1)], periods=1, unavailable=(('T', 'T2', 1),))
        for name in NAMES:
            self.assertEqual(solve(p, name, time_limit=3)['status'], 'UNSAT', name)

    def test_zero_time_and_soft_memory_limit(self):
        p = make_problem([('A', 'T', 'G', 1)], periods=3)
        for name in NAMES:
            r = solve(p, name, time_limit=0)
            self.assertEqual(r['status'], 'TIMEOUT', name)
            self.assertFalse(r['infeasibility_proven'])
            r = solve(p, name, time_limit=3, memory_limit_mb=0.001,
                      options={'memory_check_every': 1})
            self.assertEqual(r['status'], 'MEMORY_LIMIT', name)

    def test_seeded_runs_repeat_with_iteration_budget(self):
        p = make_problem([('A', 'T1', 'G', 1), ('B', 'T2', 'G', 1)], periods=4)
        for name in LOCAL:
            options = {'seed': 125, 'max_steps': 20, 'restarts': 2}
            a = solve(p, name, time_limit=10, options=options)
            b = solve(p, name, time_limit=10, options=options)
            for key in ('assignment', 'objective', 'attempted_assignments', 'local_moves', 'seed'):
                self.assertEqual(a[key], b[key], (name, key))

    def test_mac_prunes_before_branching_and_lcv_is_active(self):
        p = make_problem([('A', 'T', 'G', 1), ('B', 'T', 'G', 1)], periods=1)
        r = solve(p, 'csp_mac', time_limit=3)
        self.assertEqual(r['status'], 'UNSAT')
        self.assertEqual(r['attempted_assignments'], 0)
        self.assertGreater(r['heuristic_constraint_checks'], 0)
        p = make_problem([('A', 'T', 'G', 1), ('B', 'T', 'G', 1)], periods=3)
        r = solve(p, 'csp_mrv_fc_lcv', time_limit=3)
        self.assertTrue(r['uses_lcv'])
        self.assertGreater(r['heuristic_constraint_checks'], 0)
        r = core_solve(p, use_lcv=True, time_limit=3)
        self.assertEqual(r['status'], 'FEASIBLE')
        self.assertTrue(r['heuristics']['lcv'])

    def test_repeat_seeds_and_explicit_seed_override_in_manifest(self):
        manifest = {'instances': [{'instance_id': 'x', 'input_path': '.', 'task_type': 'fresh'}],
                    'configurations': list(NAMES), 'repeats': 2, 'seed': 17}
        jobs = expand_jobs(manifest, 'test')
        self.assertEqual(len(jobs), 2 * len(NAMES))
        self.assertEqual({j['options']['seed'] for j in jobs}, {17, 18})
        manifest['options'] = {'seed': 99}
        self.assertEqual({j['options']['seed'] for j in expand_jobs(manifest, 'test')}, {99})

    def test_invalid_parameters_fail_explicitly(self):
        p = make_problem([('A', 'T', 'G', 1)], periods=3)
        for options in ({'beam_width': 0}, {'max_steps': -1}, {'mutation_rate': 2},
                        {'cooling_rate': 0}, {'initial_temperature': float('nan')}, {'seed': True}):
            with self.assertRaises(ValueError):
                solve(p, 'simulated_annealing', options=options)


if __name__ == '__main__':
    unittest.main()
