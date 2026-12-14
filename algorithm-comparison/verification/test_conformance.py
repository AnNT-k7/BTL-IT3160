"""Independent conformance checks, not timing benchmarks.

Run: python -m unittest discover -s verification -p test_conformance.py -v
from algorithm-comparison.
"""
import unittest
from fractions import Fraction
from unittest.mock import patch

from fixtures import build_fixtures
from oracle import Oracle, position
from common.api import solve
from common.api import finish_solution
from common.budget import Budget, SearchMemoryLimit
from common.heuristics import INF, make_heuristic, add_h
from common.objectives import ObjectiveModel
from common.objectives import float_arithmetic_exact
from common.state_space import SearchSpace, Metrics


CONFIGS = ('bfs','dfs','ucs','astar_zero','astar_informed','greedy_informed')


class Conformance(unittest.TestCase):
    def test_fixtures_and_api(self):
        for name, (p, old, expected) in build_fixtures().items():
            oracle = Oracle(p, old)
            solutions = list(oracle.completions())
            optimum = oracle.optimum()
            with self.subTest(name=name, phase='oracle'):
                self.assertEqual(bool(solutions), expected['feasible'])
                if 'solutions' in expected:
                    self.assertEqual(len(solutions), expected['solutions'])
                if 'objective' in expected:
                    self.assertEqual(optimum, expected['objective'])
            for config in CONFIGS:
                with self.subTest(name=name, config=config):
                    r = solve(p, config, task_type='fresh' if old is None else 'repair', previous=old, time_limit=10)
                    self.assertEqual(r['solution_found'], expected['feasible'], r)
                    self.assertFalse(r['uses_mrv'] or r['uses_forward_checking'] or r['uses_degree'])
                    if solutions:
                        self.assertTrue(oracle.valid(r['assignment']), r)
                        slots = [r['assignment'][s.session_id] for s in p.sessions]
                        exact = tuple(Fraction(v) for v in r['objective_exact'])
                        self.assertEqual(exact, oracle.cost(slots, final=True))
                        self.assertTrue(r['path_cost_matches_objective'])
                        self.assertFalse(r['infeasibility_proven'])
                        if config in ('ucs','astar_zero','astar_informed'):
                            self.assertEqual(exact, optimum)
                            self.assertTrue(r['optimality_proven'])
                        else:
                            self.assertFalse(r['optimality_proven'])
                    else:
                        self.assertEqual(r['status'], 'UNSAT', r)
                        self.assertTrue(r['infeasibility_proven'])
            # Same stable priority convention should give identical zero A*/UCS traversal.
            a = solve(p, 'ucs', previous=old, task_type='fresh' if old is None else 'repair')
            b = solve(p, 'astar_zero', previous=old, task_type='fresh' if old is None else 'repair')
            self.assertEqual(a['assignment'], b['assignment'])
            for key in ('expanded_nodes','generated_nodes','attempted_assignments'):
                self.assertEqual(a[key], b[key])

    def test_every_prefix_cost_and_heuristic(self):
        nodes_checked = edges_checked = 0
        for name, (p, old, _) in build_fixtures().items():
            oracle = Oracle(p, old)
            model = ObjectiveModel(p, 'fresh' if old is None else 'repair', old)
            space = SearchSpace(p, model, Budget(30), Metrics())
            self.assertEqual([[position(v) for v in ds] for ds in space.domains], [list(ds) for ds in oracle.domains])
            informed = make_heuristic('informed', space)
            zero = make_heuristic('zero', space)
            pending = [space.root()]
            while pending:
                node = pending.pop()
                slots = node.slots()
                nodes_checked += 1
                with self.subTest(name=name, prefix=list(map(position, slots))):
                    self.assertEqual(node.g, oracle.cost(slots, final=node.depth == space.n))
                    self.assertEqual(zero(node.depth, slots), oracle.zero)
                    h = informed(node.depth, slots)
                    residual = oracle.residual(slots)
                    if residual is not None:
                        self.assertIsNot(h, INF)
                        self.assertLessEqual(h, residual)
                    if node.depth == space.n:
                        self.assertEqual(h, oracle.zero)
                        self.assertEqual(model.evaluate(space.assignment(node)), oracle.cost(slots, final=True))
                        continue
                    children = list(space.successors(node, slots))
                    wanted = [v for v in oracle.domains[node.depth] if oracle.valid_prefix(slots + [v])]
                    self.assertEqual([position(c.slot) for c in children], wanted)
                    for child in children:
                        edges_checked += 1
                        edge = tuple(a-b for a,b in zip(child.g,node.g))
                        self.assertTrue(all(v >= 0 for v in edge))
                        rhs = add_h(edge, informed(child.depth,child.slots()))
                        if h is INF:
                            self.assertIs(rhs, INF)
                        elif rhs is not INF:
                            self.assertLessEqual(h, rhs)
                    pending.extend(children)
        print(f'Independent prefix audit: {nodes_checked} states, {edges_checked} edges')

    def test_gap_filling_and_positive_terminal_edge(self):
        fixtures = build_fixtures()
        for name, expected_gap in [('fresh_gapfill',0),('fresh_positive_gap',1)]:
            p, old, _ = fixtures[name]
            oracle = Oracle(p,old)
            slots = next(oracle.completions())
            if name == 'fresh_gapfill':
                self.assertEqual(oracle.utility_parts(slots[:2])[2],1)
            self.assertEqual(oracle.utility_parts(slots)[2],expected_gap)

    def test_timeout_and_memory_are_not_proofs(self):
        p, old, _ = build_fixtures()['fresh_ties']
        memory_cases = 0
        for config in CONFIGS:
            with self.subTest(config=config,limit='time'):
                r = solve(p,config,time_limit=0)
                self.assertEqual(r['status'],'TIMEOUT',r)
                self.assertFalse(r['infeasibility_proven'] or r['optimality_proven'])

            # Deterministic cooperative-memory exception, separate from actual RSS check.
            with self.subTest(config=config,limit='injected-memory'):
                with patch.object(Budget,'check',side_effect=SearchMemoryLimit) as checked:
                    r = solve(p,config,time_limit=10)
                checked.assert_called()
                memory_cases += 1
                self.assertEqual(r['status'],'MEMORY_LIMIT',r)
                self.assertFalse(r['infeasibility_proven'] or r['optimality_proven'])
        self.assertEqual(memory_cases,6)

    def test_custom_fractional_change_costs(self):
        p,old,_ = build_fixtures()['repair_added_removed']
        costs = {'day': .1, 'period': .2, 'room': .3}
        oracle = Oracle(p,old,costs)
        for config in ('ucs','astar_zero','astar_informed'):
            r = solve(p,config,task_type='repair',previous=old,change_costs=costs)
            self.assertTrue(oracle.valid(r['assignment']))
            self.assertEqual(tuple(Fraction(v) for v in r['objective_exact']),oracle.optimum())

    def test_actual_soft_rss_limit_exception(self):
        from common.memory import current_rss
        value,kind = current_rss()
        self.assertIsNotNone(value, 'RSS enforcement unavailable; must not silently pass')
        with self.assertRaises(SearchMemoryLimit):
            Budget(10,memory_limit_mb=.001,memory_check_every=1).check()

    def test_invalid_schedule_clears_all_proofs(self):
        p,old,_ = build_fixtures()['repair_unchanged']
        result = finish_solution({'solution_found':True,'optimality_proven':True,
                                  'infeasibility_proven':True,'optimality_scope':'unsafe'},
                                 p,{},'repair',old,None)
        self.assertEqual(result['status'],'ERROR')
        self.assertIsNone(result['assignment'])
        self.assertEqual(result['invalid_assignment'],{})
        self.assertTrue(result['validation_errors'])
        self.assertFalse(result['solution_found'] or result['optimality_proven'] or result['infeasibility_proven'])
        self.assertIsNone(result['optimality_scope'])

    def test_current_repair_numeric_proof_gate(self):
        fixtures=build_fixtures()
        for name in ('fresh_fractional','fresh_large','repair_unchanged'):
            p,old,_=fixtures[name]
            if old is None:
                from timetable_ai.core import Slot
                old={'A':Slot('D',3,'R')} if len(p.sessions)==1 else {}
            result=solve(p,'current_repair',task_type='repair',previous=old,time_limit=10)
            with self.subTest(name=name):
                expected=name=='repair_unchanged'
                self.assertEqual(float_arithmetic_exact(p),expected)
                self.assertEqual(result['numeric_exactness_ok'],expected)
                self.assertTrue(result['native_optimal_flag'])
                self.assertEqual(result['optimality_proven'],expected)
                self.assertEqual(result['status'],'OPTIMAL' if expected else 'FEASIBLE')
                self.assertTrue(Oracle(p,old).valid(result['assignment']))


if __name__ == '__main__':
    unittest.main()
