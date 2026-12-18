"""Common assignment-tree state space for the five baselines.

* Variables: sessions in the order of ``sessions.csv`` (``problem.sessions``).
  Depth ``k`` = the first ``k`` sessions are assigned. Each partial assignment has
  exactly one path from the root (canonical order), so the space is a *tree*: no
  duplicate states, no cycles, no re-opening needed.
* Initial domains: ``timetable_ai.core.domain`` (teacher availability, capacity,
  room type, room outages, locked sessions => singleton domain). Value order is the
  order ``domain`` yields: day (config order), start period ascending, room
  (rooms.csv order). Locked sessions are therefore not pre-assigned; they are
  ordinary variables with a single unary-valid value.
* Action: assign the next session a value of its domain that does not conflict
  (``core.conflict``: same day overlap AND same room/teacher/group) with any session
  already on the path. No MRV, no degree ordering, no forward checking.
* Goal: depth == number of sessions (always valid by construction; re-validated by
  ``core.validate_schedule`` after the search).

Counters (shared definitions for all baselines):

* attempted_assignments: candidate (session, value) pairs examined during expansion;
* constraint_checks: pairwise ``conflict`` calls made by successor generation
  (stops at the first conflict, as core does); heuristic checks are counted
  separately in ``heuristic_constraint_checks``;
* generated_nodes: root + conflict-free children created (contract v1);
* expanded_nodes: nodes whose successors were generated (goal pops not counted);
* dead_end_nodes: expanded nodes with zero conflict-free children.
"""
from __future__ import annotations

from . import paths  # noqa: F401
from timetable_ai.core import Problem, conflict, build_domains  # noqa: E402

from .objectives import ObjectiveModel, add


class Node:
    __slots__ = ('parent', 'depth', 'value_index', 'slot', 'g')

    def __init__(self, parent, depth, value_index, slot, g):
        self.parent = parent
        self.depth = depth
        self.value_index = value_index
        self.slot = slot
        self.g = g

    def slots(self) -> list:
        out = []
        node = self
        while node is not None and node.depth > 0:
            out.append(node.slot)
            node = node.parent
        out.reverse()
        return out


class Metrics:
    FIELDS = ('expanded_nodes', 'generated_nodes', 'attempted_assignments', 'constraint_checks',
              'heuristic_constraint_checks', 'heuristic_evaluations', 'heuristic_dead_end_prunes',
              'dead_end_nodes', 'max_frontier_size', 'max_depth')

    def __init__(self):
        for name in self.FIELDS:
            setattr(self, name, 0)

    def as_dict(self) -> dict:
        return {name: getattr(self, name) for name in self.FIELDS}


class SearchSpace:
    def __init__(self, problem: Problem, objective: ObjectiveModel, budget, metrics: Metrics):
        self.problem = problem
        self.objective = objective
        self.budget = budget
        self.metrics = metrics
        self.sessions = list(problem.sessions)
        self.n = len(self.sessions)
        deadline = budget.deadline
        # Unary-consistent initial domains, shared by every baseline.
        self.domains = build_domains(problem, self.sessions, deadline)
        self.edge_costs = []
        shared_costs = {}
        for i, session in enumerate(self.sessions):
            budget.check()
            cache_key = id(self.domains[i]) if problem.formulation == 'ud2' and objective.kind in ('fresh', 'unit') else None
            if cache_key is not None and cache_key in shared_costs:
                values = shared_costs[cache_key]
            else:
                values = []
                for slot in self.domains[i]:
                    budget.check()
                    values.append(objective.edge_cost(session, slot))
                if cache_key is not None:
                    shared_costs[cache_key] = values
            self.edge_costs.append(values)

    def root(self) -> Node:
        return Node(None, 0, -1, None, self.objective.zero)

    def successors(self, node: Node, assigned: list):
        """Yield conflict-free children in fixed value order."""
        i = node.depth
        session = self.sessions[i]
        sessions = self.sessions
        metrics = self.metrics
        check = self.budget.check
        last = i + 1 == self.n
        for vi, slot in enumerate(self.domains[i]):
            check()
            metrics.attempted_assignments += 1
            clash = False
            for j, other_slot in enumerate(assigned):
                metrics.constraint_checks += 1
                if conflict(session, slot, sessions[j], other_slot):
                    clash = True
                    break
            if clash:
                continue
            g = add(node.g, self.edge_costs[i][vi])
            if last:
                g = add(g, self.objective.final_cost(sessions, assigned + [slot]))
            yield Node(node, i + 1, vi, slot, g)

    def assignment(self, node: Node) -> dict:
        return {s.session_id: slot for s, slot in zip(self.sessions, node.slots())}
