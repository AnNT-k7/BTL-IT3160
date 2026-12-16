"""Heuristics over the common assignment tree (same objective as g).

* ``zero``: h = 0 vector. A* with h_zero orders the frontier exactly like UCS.
* ``informed``: h(n) = sum over unassigned sessions j of the lexicographic minimum
  edge-cost vector over values of j's unary domain that do not conflict with the
  sessions already assigned on n's path. Interactions among unassigned sessions
  are ignored and the deferred student-gap term is bounded below by 0.

  Admissibility sketch (checked by an independent review): in any
  completion each unassigned j takes some value compatible with the partial
  assignment, whose edge vector is >=lex the per-session minimum; lexicographic
  order is compatible with vector addition, so the sum of minima is <=lex the sum
  of the actual edge vectors, and the final gap term is >= 0. h(goal) = 0.

  If some unassigned j has no compatible value, no completion exists and h is a
  genuine +infinity sentinel (returned as ``INF``; contract decision 2026-12-03),
  never a 0 fallback. Engines keep such nodes in the frontier with an infinite
  priority key (successors are never altered). Optional proven dead-end pruning
  exists only as separately named configurations (``prune_infinite_h=True``).

  Consistency sketch: for s -> t assigning j at v, every future compatible domain
  shrinks, so b_i(s) <=lex b_i(t), and b_j(s) <=lex a_j(v); the deferred final gap
  term is >= 0. With INF absorbing, h(s) <=lex c(s,t) + h(t) on every edge.
"""
from __future__ import annotations

from . import paths  # noqa: F401
from timetable_ai.core import conflict  # noqa: E402

HEURISTICS = ('zero', 'informed')


class _Infinity:
    """+infinity sentinel for heuristic values (distinct from every tuple)."""
    __slots__ = ()

    def __repr__(self):
        return 'INF'


INF = _Infinity()


def priority_key(value):
    """Heap key: finite vectors sort before INF; never compares INF to a tuple."""
    return (1,) if value is INF else (0, value)


def add_h(g: tuple, h):
    return INF if h is INF else tuple(a + b for a, b in zip(g, h))


class ZeroHeuristic:
    name = 'zero'
    admissible = True

    def __init__(self, space):
        self.zero = space.objective.zero

    def __call__(self, depth: int, assigned: list):
        return self.zero


class InformedHeuristic:
    name = 'informed'
    admissible = True  # claim pending independent proof review

    def __init__(self, space):
        self.space = space
        self.zero = space.objective.zero
        # Per session: values sorted by (edge vector, original index) so the first
        # compatible one is the lexicographic minimum.
        self.sorted_values = []
        shared_sorted = {}
        for i in range(space.n):
            space.budget.check()
            key = (id(space.domains[i]), id(space.edge_costs[i]))
            if key in shared_sorted:
                self.sorted_values.append(shared_sorted[key])
                continue
            order = sorted(range(len(space.domains[i])), key=lambda v, i=i: (space.edge_costs[i][v], v))
            values = [(space.edge_costs[i][v], space.domains[i][v]) for v in order]
            shared_sorted[key] = values
            self.sorted_values.append(values)

    def __call__(self, depth: int, assigned: list):
        space = self.space
        metrics = space.metrics
        metrics.heuristic_evaluations += 1
        sessions = space.sessions
        check = space.budget.check
        total = self.zero
        for j in range(depth, space.n):
            session = sessions[j]
            best = None
            for cost, slot in self.sorted_values[j]:
                check()  # budget covers heuristic work (time + soft memory)
                ok = True
                for k, other in enumerate(assigned):
                    metrics.heuristic_constraint_checks += 1
                    if conflict(session, slot, sessions[k], other):
                        ok = False
                        break
                if ok:
                    best = cost
                    break
            if best is None:
                return INF
            total = tuple(a + b for a, b in zip(total, best))
        return total


def make_heuristic(name: str | None, space):
    if name in (None, 'zero'):
        return ZeroHeuristic(space)
    if name == 'informed':
        return InformedHeuristic(space)
    raise ValueError(f'unknown heuristic {name!r}; expected one of {HEURISTICS}')
