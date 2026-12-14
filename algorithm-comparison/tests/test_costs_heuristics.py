import unittest
from fractions import Fraction

from helpers import brute_force, make_problem, schedule

from common.api import solve
from common.budget import Budget
from common.heuristics import INF, make_heuristic
from common.objectives import ObjectiveModel, add, exact
from common.state_space import Metrics, SearchSpace
from timetable_ai.core import score
from timetable_ai.repair import change_summary

SEARCHERS = ('bfs', 'dfs', 'ucs', 'astar_zero', 'astar_informed', 'greedy_informed')


def gap_fill_problem():
    # One group G; sessions A,B,C forced to periods 1,3,2 via availability -> final
    # timetable has no gap, but after A,B the partial timetable has a gap at 2.
    un = [('TA', 'T2', p) for p in (2, 3)] + [('TB', 'T2', p) for p in (1, 2)] + [('TC', 'T2', p) for p in (1, 3)]
    return make_problem([('A', 'TA', 'G', 1), ('B', 'TB', 'G', 1), ('C', 'TC', 'G', 1)], periods=3,
                        unavailable=un, late=[3])


def quality_problem():
    # Several feasible timetables with different utility (late periods + preferences + gaps).
    return make_problem([('A', 'T1', 'G1', 1), ('B', 'T2', 'G1', 1), ('C', 'T1', 'G2', 2)],
                        periods=4, late=[4], rooms=(('R1', 50, 'normal'), ('R2', 50, 'normal')),
                        preferences=[('T1', 'T2', 1, 3), ('T2', 'T2', 2, 1)])


def all_prefix_nodes(space):
    """Every reachable node of the tree (tiny instances only)."""
    stack, out = [space.root()], []
    while stack:
        node = stack.pop()
        out.append(node)
        if node.depth < space.n:
            stack.extend(space.successors(node, node.slots()))
    return out


class CostTests(unittest.TestCase):
    def test_gap_filled_later_never_negative_and_path_equals_score(self):
        problem = gap_fill_problem()
        model = ObjectiveModel(problem)
        space = SearchSpace(problem, model, Budget(5), Metrics())
        for node in all_prefix_nodes(space):
            if node.parent is not None:
                edge = tuple(a - b for a, b in zip(node.g, node.parent.g))
                self.assertTrue(all(x >= 0 for x in edge), edge)
            if node.depth == space.n:
                assignment = space.assignment(node)
                self.assertEqual(node.g, (score(problem, assignment)['total'],))
        r = solve(problem, 'ucs', time_limit=5)
        self.assertEqual(r['student_gaps'], 0)
        self.assertTrue(r['path_cost_matches_objective'])

    def test_repair_vector_matches_change_summary(self):
        problem = quality_problem()
        previous = schedule(['A,T2,4,R1', 'B,T2,1,R1', 'X,T2,1,R2'])  # X removed, C added
        model = ObjectiveModel(problem, 'repair', previous)
        for value, assignment in brute_force(problem, model):
            summary = change_summary(previous, assignment)
            self.assertEqual(value[:2], (summary['changed_sessions'], summary['change_cost']))
            self.assertEqual(value[2], score(problem, assignment)['total'])
        r = solve(problem, 'ucs', 'repair', previous, time_limit=5)
        self.assertEqual(r['added_sessions'], 1)
        self.assertEqual(r['removed_sessions'], 1)
        self.assertTrue(r['path_cost_matches_objective'])

    def test_fractional_weights_are_exact(self):
        problem = make_problem([('A', 'T1', 'G', 1), ('B', 'T2', 'G', 1)], periods=3, late=[2, 3],
                               weights={'late_periods': 0.1, 'student_gaps': 0.2, 'preference_penalty': 0.3})
        model = ObjectiveModel(problem)
        self.assertEqual(model.w_late, Fraction(0.1))
        self.assertEqual(exact(3.0), 3)
        for name in SEARCHERS:
            r = solve(problem, name, time_limit=5)
            self.assertTrue(r['path_cost_matches_objective'], name)

    def test_invalid_weights_or_costs_rejected(self):
        problem = make_problem([('A', 'T1', 'G', 1)], periods=2)
        with self.assertRaises(ValueError):
            ObjectiveModel(problem, 'repair', {}, {'day': -1, 'period': 2, 'room': 1})
        with self.assertRaises(ValueError):
            ObjectiveModel(problem, 'repair', {}, {'day': float('nan'), 'period': 2, 'room': 1})
        problem.weights['late_periods'] = float('inf')
        with self.assertRaises(ValueError):
            ObjectiveModel(problem)

    def test_zero_cost_edges(self):
        problem = make_problem([('A', 'T1', 'G1', 1), ('B', 'T2', 'G2', 1)], periods=2, late=[],
                               weights={'late_periods': 0, 'student_gaps': 0, 'preference_penalty': 0})
        for name in SEARCHERS:
            r = solve(problem, name, time_limit=5)
            self.assertEqual(r['objective'], [0], name)


class OptimalityTests(unittest.TestCase):
    def check_optimum(self, problem, task='fresh', previous=None):
        model = ObjectiveModel(problem, task, previous)
        values = brute_force(problem, model)
        best = min(v for v, _ in values)
        results = {name: solve(problem, name, task, previous, time_limit=10) for name in SEARCHERS}
        for name in ('ucs', 'astar_zero', 'astar_informed'):
            self.assertEqual(results[name]['status'], 'OPTIMAL', name)
            self.assertEqual(tuple(results[name]['objective_exact']), tuple(str(x) for x in best), name)
        for name in ('bfs', 'dfs', 'greedy_informed'):
            self.assertEqual(results[name]['status'], 'FEASIBLE', name)
            self.assertFalse(results[name]['optimality_proven'], name)
        # A* with h=0 orders exactly as UCS (same tie rule) -> identical traversal.
        for key in ('expanded_nodes', 'generated_nodes', 'objective'):
            self.assertEqual(results['ucs'][key], results['astar_zero'][key], key)
        return results

    def test_fresh_optimum_matches_brute_force(self):
        self.check_optimum(quality_problem())
        self.check_optimum(gap_fill_problem())

    def test_repair_lexicographic_optimum(self):
        problem = quality_problem()
        # old slot of A became late-only; moving is cheaper in utility but costs a move.
        previous = schedule(['A,T2,4,R1', 'B,T2,1,R1', 'C,T2,2,R2'])
        results = self.check_optimum(problem, 'repair', previous)
        self.assertEqual(results['ucs']['moved_sessions'], 0)

    def test_forced_move_with_outage_and_lock(self):
        problem = make_problem([('A', 'T1', 'G1', 1), ('B', 'T2', 'G2', 1), ('C', 'T3', 'G3', 1)], periods=3,
                               outages=[('R1', 'T2', 1)], locks=[('B', 'T2', 2, 'R1')],
                               rooms=(('R1', 50, 'normal'), ('R2', 50, 'normal')))
        previous = schedule(['A,T2,1,R1', 'B,T2,2,R1', 'C,T2,3,R1'])
        results = self.check_optimum(problem, 'repair', previous)
        self.assertEqual(results['astar_informed']['moved_sessions'], 1)
        r = solve(problem, 'current_repair', 'repair', previous, time_limit=5)
        self.assertEqual(r['objective'], results['ucs']['objective'])


class HeuristicTests(unittest.TestCase):
    def residual_optimum(self, space, node):
        """Min over completions of (goal g - node g), by exhaustive subtree search."""
        best = None
        stack = [node]
        while stack:
            current = stack.pop()
            if current.depth == space.n:
                rest = tuple(a - b for a, b in zip(current.g, node.g))
                best = rest if best is None or rest < best else best
            else:
                stack.extend(space.successors(current, current.slots()))
        return best

    def check_admissible_consistent(self, problem, task='fresh', previous=None):
        model = ObjectiveModel(problem, task, previous)
        space = SearchSpace(problem, model, Budget(10), Metrics())
        h = make_heuristic('informed', space)
        for node in all_prefix_nodes(space):
            hv = h(node.depth, node.slots())
            optimum = self.residual_optimum(space, node)
            if node.depth == space.n:
                self.assertEqual(hv, model.zero)
            if optimum is None:
                continue  # dead subtree: any value (incl. INF) is admissible
            self.assertIsNot(hv, INF)
            self.assertLessEqual(hv, optimum)
            if node.parent is not None:
                hp = h(node.parent.depth, node.parent.slots())
                edge = tuple(a - b for a, b in zip(node.g, node.parent.g))
                if hp is not INF:
                    self.assertLessEqual(hp, add(edge, hv))

    def test_admissible_and_consistent_on_tiny(self):
        self.check_admissible_consistent(quality_problem())
        self.check_admissible_consistent(gap_fill_problem())
        self.check_admissible_consistent(quality_problem(), 'repair',
                                         schedule(['A,T2,4,R1', 'B,T2,1,R1', 'C,T2,2,R2']))

    def test_infinity_sentinel_on_dead_prefix(self):
        # Review counterexample: one cell, A utility 0, B utility 5 -> after A, B has no value.
        problem = make_problem([('A', 'TA', 'GA', 1), ('B', 'TB', 'GB', 1)], periods=1, late=[],
                               preferences=[('TB', 'T2', 1, 5)])
        space = SearchSpace(problem, ObjectiveModel(problem), Budget(5), Metrics())
        h = make_heuristic('informed', space)
        self.assertEqual(h(0, []), (5,))
        child = next(space.successors(space.root(), []))
        self.assertIs(h(1, child.slots()), INF)
        for name in SEARCHERS:
            self.assertEqual(solve(problem, name, time_limit=5)['status'], 'UNSAT', name)
        kept = solve(problem, 'astar_informed', time_limit=5)
        pruned = solve(problem, 'astar_informed_prune', time_limit=5)
        self.assertEqual(kept['heuristic_dead_end_prunes'], 0)
        self.assertEqual(pruned['heuristic_dead_end_prunes'], 1)
        self.assertGreater(kept['expanded_nodes'], pruned['expanded_nodes'])

    def test_informed_minimum_is_whole_vector_lexmin(self):
        # values (0,0,100)-like vs (1,1,0): lexmin must be the whole first vector.
        problem = make_problem([('A', 'T1', 'G', 1)], periods=2, late=[1],
                               weights={'late_periods': 100, 'student_gaps': 1, 'preference_penalty': 1})
        previous = schedule(['A,T2,1,R1'])
        space = SearchSpace(problem, ObjectiveModel(problem, 'repair', previous), Budget(5), Metrics())
        self.assertEqual(make_heuristic('informed', space)(0, []), (0, 0, 100))


if __name__ == '__main__':
    unittest.main()
