"""A*: binary heap on (g + h, insertion counter), goal test on removal.

h is ``zero`` (A* then orders exactly as UCS, a cross-check) or ``informed`` (sum
of per-session lexicographic minima over values still compatible with the partial
assignment; see common/heuristics.py). With INF h, nodes keep an infinite key and
are only popped if no finite node remains (configuration ``*_prune`` drops them).
Tree search (unique paths), so admissibility suffices for optimality; consistency
is additionally argued in common/heuristics.py.
"""
import heapq
from itertools import count

from common.heuristics import add_h, priority_key
from common.search_engine import Frontier


class AStarFrontier(Frontier):
    name = 'heap_g_plus_h'
    uses_heuristic = True

    def __init__(self):
        self.heap = []
        self.counter = count()

    def push(self, node, h):
        heapq.heappush(self.heap, (priority_key(add_h(node.g, h)), next(self.counter), node))

    def pop(self):
        return heapq.heappop(self.heap)[2]

    def __len__(self):
        return len(self.heap)


CONFIG = {
    'algorithm': 'astar',
    'frontier': AStarFrontier,
    'goal_on_generate': False,
    'uses_cost_for_order': True,
    'default_heuristic': 'informed',
    'proves_optimality': True,
    'strategy': 'min-heap on (g+h, FIFO insertion counter); goal test on pop.',
}
