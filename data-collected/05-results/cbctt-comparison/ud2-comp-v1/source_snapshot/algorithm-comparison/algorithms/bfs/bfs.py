"""Breadth-First Search: FIFO frontier, goal test on generation (AIMA BFS).

Every complete timetable lies at depth n, so BFS's shallowest-goal property says
nothing about timetable quality: its first solution is FEASIBLE, never OPTIMAL.
"""
from collections import deque

from common.search_engine import Frontier


class FIFOFrontier(Frontier):
    name = 'fifo'

    def __init__(self):
        self.queue = deque()

    def push(self, node, h):
        self.queue.append(node)

    def pop(self):
        return self.queue.popleft()

    def __len__(self):
        return len(self.queue)


CONFIG = {
    'algorithm': 'bfs',
    'frontier': FIFOFrontier,
    'goal_on_generate': True,
    'uses_cost_for_order': False,
    'default_heuristic': None,
    'proves_optimality': False,
    'strategy': 'FIFO queue; children appended in domain value order; goal test when generated.',
}
