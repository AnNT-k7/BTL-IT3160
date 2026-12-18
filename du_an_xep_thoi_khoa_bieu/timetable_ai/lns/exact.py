"""Exact backtracking (MRV + forward feasibility checks + branch and bound) for small instances.

Used as the verification baseline for LNS and as the proof of infeasibility when the
search space is small enough to exhaust. It keeps the ``k`` cheapest *distinct*
feasible schedules. Pruning uses ``State.mono``, which only grows as sessions are
added and therefore bounds every completion from below; the parts that can shrink
(idle periods, isolated lectures, minimum working days) are only judged at leaves.

``complete`` is True when the search finished within its node/time budget; only then
is ``UNSAT`` a proof and the returned schedules provably the ``k`` best.
"""
from __future__ import annotations

import sys
import time

from .state import Instance, State


def search_space(inst: Instance) -> float:
    size = 1.0
    for values in inst.values:
        size *= max(1, len(values))
    return size


def exact_solve(inst: Instance, k: int = 1, time_limit: float = 10.0, node_limit: int = 2_000_000) -> dict:
    started = time.perf_counter()
    deadline = started + time_limit
    state = State(inst)
    best = []  # sorted [(cost, assign)]
    nodes = [0]
    aborted = [False]
    sys.setrecursionlimit(max(sys.getrecursionlimit(), inst.n + 500))

    def bound():
        return best[-1][0] if len(best) >= k else float('inf')

    def dfs():
        if aborted[0]:
            return
        if nodes[0] >= node_limit or time.perf_counter() >= deadline:
            aborted[0] = True
            return
        pending = state.unassigned()
        if not pending:
            if state.viol == 0 and state.cost < bound() - 1e-9:
                best.append((state.cost, tuple(state.assign)))
                best.sort()
                del best[k:]
            return
        choice, options = None, None
        for i in pending:  # MRV with forward check: an empty future domain prunes now
            values = state.feasible_values(i)
            if not values:
                return
            if options is None or len(values) < len(options):
                choice, options = i, values
        ordered = sorted(options, key=lambda v: (inst.local[choice][v], v))
        for v in ordered:
            nodes[0] += 1
            state.insert(choice, v)
            if state.mono < bound() - 1e-9:
                dfs()
            state.remove(choice)
            if aborted[0]:
                return

    dfs()
    complete = not aborted[0]
    status = 'FEASIBLE' if best else ('UNSAT' if complete else 'UNKNOWN')
    return {'status': status, 'complete': complete, 'schedules': best, 'nodes': nodes[0],
            'elapsed_seconds': time.perf_counter() - started}
