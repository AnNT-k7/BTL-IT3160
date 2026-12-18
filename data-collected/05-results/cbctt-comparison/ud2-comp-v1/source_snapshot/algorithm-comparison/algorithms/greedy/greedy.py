"""Greedy Best-First Search: binary heap on (h, insertion counter).

g never influences the order (it is only carried to report the cost of the goal
found). This is a real best-first *search* with a full frontier and backtracking
through it — not a constructive one-pass greedy. On the finite tree it is complete
(exhausting the frontier proves UNSAT) but the first goal is not claimed optimal.
With h = zero it degenerates to FIFO order (BFS-like) and is reported as such.
"""
import heapq
from itertools import count

from common.heuristics import priority_key
from common.search_engine import Frontier


class GreedyFrontier(Frontier):
    name = 'heap_h'
    uses_heuristic = True

    def __init__(self):
        self.heap = []
        self.counter = count()

    def push(self, node, h):
        heapq.heappush(self.heap, (priority_key(h), next(self.counter), node))

    def pop(self):
        return heapq.heappop(self.heap)[2]

    def __len__(self):
        return len(self.heap)


CONFIG = {
    'algorithm': 'greedy',
    'frontier': GreedyFrontier,
    'goal_on_generate': False,
    'uses_cost_for_order': False,
    'default_heuristic': 'informed',
    'proves_optimality': False,
    'strategy': 'min-heap on (h, FIFO insertion counter); g ignored for ordering; goal test on pop.',
}
