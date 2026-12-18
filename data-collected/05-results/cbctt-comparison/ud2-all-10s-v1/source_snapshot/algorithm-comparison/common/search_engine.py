"""Generic frontier search over :class:`common.state_space.SearchSpace`.

Each baseline in ``algorithms/<name>/`` supplies only its frontier discipline and
goal-test timing; budget, counters and result semantics are shared here so the
five baselines differ *only* in the strategy being compared.

Termination semantics (never inferred from a resource stop):

* ``goal``      — a goal node was returned (first goal for every baseline);
* ``exhausted`` — frontier empty: the finite tree contains no goal (UNSAT proof,
  valid for all five baselines because successors are never pruned beyond the
  shared unary domains + conflict check; optional INF-pruning is also sound);
* ``time_limit`` / ``memory_limit`` — budget stop, no proof.
"""
from __future__ import annotations

import time

from .budget import SearchMemoryLimit, SearchTimeout
from .heuristics import INF
from .state_space import Metrics, Node, SearchSpace


class Frontier:
    """Interface: push(node, h), pop() -> node, __len__."""
    name = 'abstract'
    uses_heuristic = False

    def push(self, node: Node, h) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def push_children(self, children: list) -> None:
        for node, h in children:
            self.push(node, h)

    def pop(self) -> Node:  # pragma: no cover - interface
        raise NotImplementedError

    def __len__(self) -> int:  # pragma: no cover - interface
        raise NotImplementedError


class SearchOutcome:
    def __init__(self):
        self.goal: Node | None = None
        self.termination = None
        self.time_to_first_solution = None
        self.search_wall_time = None
        self.error = None


def frontier_search(space: SearchSpace, frontier: Frontier, *, goal_on_generate: bool,
                    heuristic=None, prune_infinite_h: bool = False,
                    outcome: SearchOutcome | None = None) -> SearchOutcome:
    """Run one frontier search; budget exceptions are converted to terminations."""
    outcome = outcome or SearchOutcome()
    metrics: Metrics = space.metrics
    budget = space.budget
    n = space.n
    try:
        root = space.root()
        metrics.generated_nodes = 1  # contract v1: root counts as generated
        h_root = heuristic(0, []) if heuristic is not None else None
        if n == 0:
            outcome.goal, outcome.termination = root, 'goal'
            outcome.time_to_first_solution = budget.elapsed()
            return outcome
        if not (prune_infinite_h and h_root is INF):
            frontier.push(root, h_root)
        metrics.max_frontier_size = max(metrics.max_frontier_size, len(frontier))
        while len(frontier):
            budget.check()
            node = frontier.pop()
            if node.depth == n:  # goal test on removal
                outcome.goal, outcome.termination = node, 'goal'
                outcome.time_to_first_solution = budget.elapsed()
                return outcome
            metrics.expanded_nodes += 1
            assigned = node.slots()
            children = []
            for child in space.successors(node, assigned):
                metrics.generated_nodes += 1
                if child.depth > metrics.max_depth:
                    metrics.max_depth = child.depth
                if goal_on_generate and child.depth == n:
                    outcome.goal, outcome.termination = child, 'goal'
                    outcome.time_to_first_solution = budget.elapsed()
                    return outcome
                h = None
                if heuristic is not None:
                    h = heuristic(child.depth, assigned + [child.slot])
                    if h is INF and prune_infinite_h:
                        metrics.heuristic_dead_end_prunes += 1
                        continue
                children.append((child, h))
            if not children:
                metrics.dead_end_nodes += 1
            frontier.push_children(children)
            if len(frontier) > metrics.max_frontier_size:
                metrics.max_frontier_size = len(frontier)
        outcome.termination = 'exhausted'
    except SearchTimeout:
        outcome.termination = 'time_limit'
    except TimeoutError:  # core.domain raises this when the deadline passes
        outcome.termination = 'time_limit'
    except SearchMemoryLimit:
        outcome.termination = 'memory_limit'
    except MemoryError:
        outcome.termination = 'memory_limit'
    return outcome


def now() -> float:
    return time.perf_counter()
