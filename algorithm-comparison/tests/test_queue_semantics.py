import unittest

from helpers import legacy, make_problem  # noqa: F401  (sets sys.path)

from algorithms.astar import AStarFrontier
from algorithms.bfs import FIFOFrontier
from algorithms.dfs import LIFOFrontier
from algorithms.greedy import GreedyFrontier
from algorithms.ucs import CostFrontier
from common.api import CONFIGURATIONS, solve
from common.budget import Budget
from common.heuristics import INF
from common.objectives import ObjectiveModel
from common.search_engine import frontier_search
from common.state_space import Metrics, Node, SearchSpace
from timetable_ai.core import domain, solve as core_solve


def node(g, tag):
    n = Node(None, 1, tag, None, g)
    return n


class Recording:
    """Wraps a frontier and records the pop order (depth, value path)."""

    def __init__(self, inner):
        self.inner = inner
        self.popped = []

    def push(self, n, h):
        self.inner.push(n, h)

    def push_children(self, children):
        self.inner.push_children(children)

    def pop(self):
        n = self.inner.pop()
        self.popped.append(n)
        return n

    def __len__(self):
        return len(self.inner)


def two_by_two():
    # Two independent sessions, two values each (periods 1..2, one room, different teachers/groups).
    return make_problem([('A', 'T1', 'G1', 1), ('B', 'T2', 'G2', 1)], periods=2,
                        rooms=(('R1', 50, 'normal'), ('R2', 50, 'normal')))


def run_recorded(problem, frontier, goal_on_generate, heuristic=None):
    metrics = Metrics()
    space = SearchSpace(problem, ObjectiveModel(problem), Budget(5), metrics)
    rec = Recording(frontier)
    out = frontier_search(space, rec, goal_on_generate=goal_on_generate, heuristic=heuristic)
    return out, rec, metrics, space


class FrontierUnitTests(unittest.TestCase):
    def test_fifo_and_lifo_order(self):
        fifo, lifo = FIFOFrontier(), LIFOFrontier()
        children = [(node((0,), i), None) for i in range(3)]
        fifo.push_children(children)
        lifo.push_children(children)
        self.assertEqual([fifo.pop().value_index for _ in range(3)], [0, 1, 2])
        # reversed push => first value popped first, like recursive backtracking
        self.assertEqual([lifo.pop().value_index for _ in range(3)], [0, 1, 2])

    def test_heap_ties_are_fifo_and_never_compare_nodes(self):
        for frontier in (CostFrontier(), AStarFrontier(), GreedyFrontier()):
            for i in range(4):
                frontier.push(node((5,), i), (0,))
            self.assertEqual([frontier.pop().value_index for _ in range(4)], [0, 1, 2, 3])

    def test_ucs_orders_by_g_lexicographically(self):
        f = CostFrontier()
        f.push(node((1, 0, 0), 'moved'), None)
        f.push(node((0, 9, 99), 'kept'), None)
        self.assertEqual(f.pop().value_index, 'kept')

    def test_greedy_ignores_g(self):
        f = GreedyFrontier()
        f.push(node((100,), 'expensive_g_small_h'), (1,))
        f.push(node((0,), 'cheap_g_large_h'), (5,))
        self.assertEqual(f.pop().value_index, 'expensive_g_small_h')

    def test_astar_uses_g_plus_h_and_inf_last(self):
        f = AStarFrontier()
        f.push(node((0,), 'inf'), INF)
        f.push(node((4,), 'g4h1'), (1,))
        f.push(node((1,), 'g1h3'), (3,))
        self.assertEqual([f.pop().value_index for _ in range(3)], ['g1h3', 'g4h1', 'inf'])


class SearchOrderTests(unittest.TestCase):
    def test_bfs_expands_level_by_level(self):
        out, rec, metrics, _ = run_recorded(two_by_two(), FIFOFrontier(), True)
        depths = [n.depth for n in rec.popped]
        self.assertEqual(depths, sorted(depths))
        self.assertEqual(out.termination, 'goal')

    def test_dfs_first_goal_is_first_values(self):
        out, rec, metrics, space = run_recorded(two_by_two(), LIFOFrontier(), False)
        # B's value 0 (T2,1,R1) clashes with A's room, so its first child is value 1.
        self.assertEqual([n.value_index for n in rec.popped], [-1, 0, 1])
        self.assertEqual(out.goal.depth, 2)

    def test_dfs_matches_core_plain_backtracking(self):
        for name in ('small', 'tight_demo', 'backtracking', 'demo'):
            problem = legacy(name)
            core = core_solve(problem, 'baseline', 10)
            ours = solve(problem, 'dfs', time_limit=10)
            self.assertEqual(core['status'], 'FEASIBLE', name)
            expected = {k: [v.day, v.period, v.room_id] for k, v in core['assignment'].items()}
            self.assertEqual(ours['assignment'], expected, name)
            # Frontier DFS generates all siblings when a node is expanded, while recursive
            # backtracking tries values lazily: same first schedule, at least as many attempts.
            self.assertGreaterEqual(ours['attempted_assignments'], core['value_attempts'], name)

    def test_values_follow_core_domain_order(self):
        problem = legacy('small')
        space = SearchSpace(problem, ObjectiveModel(problem), Budget(5), Metrics())
        for i, s in enumerate(problem.sessions):
            self.assertEqual(space.domains[i], domain(problem, s))

    def test_counters_root_and_generated(self):
        out, rec, metrics, _ = run_recorded(two_by_two(), LIFOFrontier(), False)
        # root + 4 children of root (A: 2 periods x 2 rooms) + 3 conflict-free children of A=(T2,1,R1)
        self.assertEqual(metrics.generated_nodes, 1 + 4 + 3)
        self.assertEqual(metrics.expanded_nodes, 2)
        self.assertEqual(metrics.attempted_assignments, 4 + 4)

    def test_baselines_disclose_no_propagation(self):
        problem = two_by_two()
        for name in ('bfs', 'dfs', 'ucs', 'astar_zero', 'astar_informed', 'greedy_informed'):
            r = solve(problem, name, time_limit=5)
            self.assertFalse(r['uses_mrv'] or r['uses_degree'] or r['uses_forward_checking'], name)
            self.assertEqual(r['heuristic_dead_end_prunes'], 0, name)

    def test_configuration_registry(self):
        for name in ('bfs', 'dfs', 'ucs', 'astar_zero', 'astar_informed', 'greedy_informed',
                     'current_feasibility', 'current_with_local_improvement', 'current_repair'):
            self.assertIn(name, CONFIGURATIONS)


if __name__ == '__main__':
    unittest.main()
