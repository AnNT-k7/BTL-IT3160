"""Depth-First Search: LIFO frontier with reversed child push.

Children are pushed in reverse value order, so the first domain value is popped
first: the visiting order of goals equals recursive chronological backtracking over
the same fixed variable/value order, i.e. ``core.solve(solver='baseline')``. This is
an explicit equivalence, not an artificial difference. The explicit stack holds the
siblings (O(b*d) nodes) instead of a recursion-time iterator.
"""
from common.search_engine import Frontier


class LIFOFrontier(Frontier):
    name = 'lifo'

    def __init__(self):
        self.stack = []

    def push(self, node, h):
        self.stack.append(node)

    def push_children(self, children):
        for node, h in reversed(children):
            self.stack.append(node)

    def pop(self):
        return self.stack.pop()

    def __len__(self):
        return len(self.stack)


CONFIG = {
    'algorithm': 'dfs',
    'frontier': LIFOFrontier,
    'goal_on_generate': False,
    'uses_cost_for_order': False,
    'default_heuristic': None,
    'proves_optimality': False,
    'strategy': 'LIFO stack; children pushed in reverse value order (first value expanded first); goal test on pop.',
}
