"""Uniform-Cost Search: binary heap on (g, insertion counter).

g is the exact cost vector of the shared objective model (fresh: (utility,);
repair: (moved, change_cost, utility)), compared lexicographically. All edges are
non-negative (gap term deferred to the completing edge), the space is a finite
tree, and the goal test happens on removal, so the first goal popped is optimal for
that objective. ``ucs_unit`` (g = depth) is a sanity configuration only: its order on
goals is BFS-like and it is never reported as a quality optimum.
"""
import heapq
from itertools import count

from common.search_engine import Frontier


class CostFrontier(Frontier):
    name = 'heap_g'

    def __init__(self):
        self.heap = []
        self.counter = count()

    def push(self, node, h):
        heapq.heappush(self.heap, ((0, node.g), next(self.counter), node))

    def pop(self):
        return heapq.heappop(self.heap)[2]

    def __len__(self):
        return len(self.heap)


CONFIG = {
    'algorithm': 'ucs',
    'frontier': CostFrontier,
    'goal_on_generate': False,
    'uses_cost_for_order': True,
    'default_heuristic': None,
    'proves_optimality': True,
    'strategy': 'min-heap on (g, FIFO insertion counter); goal test on pop.',
}

UNIT_CONFIG = dict(CONFIG, algorithm='ucs_unit', objective_override='unit', proves_optimality=False,
                   strategy='min-heap on (depth, FIFO counter): unit-cost sanity check equivalent to BFS order; '
                            'not a timetable-quality optimiser.')
