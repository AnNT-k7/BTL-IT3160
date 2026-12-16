"""Large Neighbourhood Search: destroy-and-repair with CP-SAT as the repair operator.

* Model: the shared model of ``model.py`` with the Lectures constraint relaxed by
  a missing-lecture variable per course, penalised by ``MISSING_PENALTY`` (the
  exact model is used by the CP-SAT and MILP baselines). This lets LNS start from
  a partial timetable and repair it.
* Start: shared greedy construction without conflicts (``state.greedy_start``);
  lectures it cannot place are missing.
* Destroy (chosen uniformly, courses with missing lectures and some of their
  conflicting courses are always added):
    - curriculum: all courses of random curricula (plus same-teacher courses);
    - day:        every lecture of one random day (it may move only inside it);
    - random:     random courses.
  The neighbourhood size adapts: x1.1 when the sub-problem is solved to
  optimality, x0.9 when it times out.
* Repair: every x-variable outside the neighbourhood is fixed to its current
  value (domain change in the CP-SAT proto, only for variables whose state
  changed), free variables are hinted with the current timetable, and CP-SAT
  runs for at most ``sub_limit`` seconds. The repaired timetable is accepted
  when its penalised cost is not worse (ties accepted, to drift on plateaus).
"""
from __future__ import annotations

import random

from ortools.sat.python import cp_model

from ..common import Budget, SolverResult
from ..evaluator import evaluate
from ..instance import Instance
from ..model import build_model
from ..state import greedy_start
from .cpsat import to_cpsat

MISSING_PENALTY = 1000


def _cost(inst, current):
    e = evaluate(inst, [(c, r, p) for c, p, r in current])
    return MISSING_PENALTY * e.lectures + e.soft, e.lectures


def solve(inst: Instance, budget: Budget, seed: int = 0, threads: int = 1,
          sub_limit: float = 3.0, start_fraction: float = 0.12) -> SolverResult:
    rng = random.Random(seed)
    n, ppd = len(inst.courses), inst.periods_per_day
    m = build_model(inst, lecture_slack=MISSING_PENALTY)
    cp, vs = to_cpsat(m)
    proto = cp.proto if hasattr(cp, 'proto') else cp.Proto()
    # x variables grouped by course: (p, r, var index)
    xc: list[list[tuple[int, int, int]]] = [[] for _ in range(n)]
    for (c, p, r), i in m.x.items():
        xc[c].append((p, r, i))
    fixed_state = {i: None for i in m.x.values()}     # None = free, else fixed value

    st = greedy_start(inst, rng, allow_conflicts=False)
    current = {(c, p, r) for c, r, p in st.assignments()}
    cur_cost, missing = _cost(inst, current)
    time_to_best = budget.elapsed()
    teachers: dict[str, list[int]] = {}
    for c, course in enumerate(inst.courses):
        teachers.setdefault(course.teacher, []).append(c)

    size = max(3, int(start_fraction * n))
    stats = {'iterations': 0, 'improvements': 0, 'accepted': 0, 'not_solved': 0,
             'greedy_missing': missing}
    while budget.remaining() > 0.2:
        stats['iterations'] += 1
        kind = rng.choice(('curriculum', 'day', 'random'))
        free_courses: set[int] = set()
        free_day = None
        if missing:
            count = {}
            for c, _p, _r in current:
                count[c] = count.get(c, 0) + 1
            for c in range(n):
                if count.get(c, 0) < inst.courses[c].lectures:
                    free_courses.add(c)
                    free_courses.update(rng.sample(sorted(inst.conflicts[c]), min(len(inst.conflicts[c]), 3)))
        if kind == 'curriculum' and inst.curricula:
            target = len(free_courses) + size
            while len(free_courses) < target:
                _q, members = rng.choice(inst.curricula)
                for c in members:
                    free_courses.add(c)
                    free_courses.update(teachers[inst.courses[c].teacher])
        elif kind == 'day':
            free_day = rng.randrange(inst.days)
        else:
            free_courses.update(rng.sample(range(n), min(n, size)))

        cp.clear_hints()
        for c in range(n):
            course_free = c in free_courses
            for p, r, i in xc[c]:
                val = 1 if (c, p, r) in current else 0
                want = None if course_free or p // ppd == free_day else val
                if want is None:
                    cp.add_hint(vs[i], val)
                if fixed_state[i] != want:
                    dom = proto.variables[i].domain
                    dom[0], dom[1] = (0, 1) if want is None else (want, want)
                    fixed_state[i] = want
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max(0.05, min(sub_limit, budget.remaining() - 0.1))
        solver.parameters.num_workers = threads
        solver.parameters.random_seed = rng.randrange(1 << 30)
        status = solver.solve(cp)
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            new = {k for k, i in m.x.items()
                   if fixed_state[i] == 1 or (fixed_state[i] is None and solver.value(vs[i]))}
            cost, new_missing = _cost(inst, new)
            if cost <= cur_cost:
                if cost < cur_cost:
                    stats['improvements'] += 1
                    time_to_best = budget.elapsed()
                stats['accepted'] += 1
                current, cur_cost, missing = new, cost, new_missing
            size = min(n, int(size * 1.1) + 1) if status == cp_model.OPTIMAL else max(3, int(size * 0.9))
        else:
            stats['not_solved'] += 1
            size = max(3, int(size * 0.9))
    stats['final_size'] = size
    assignments = [(c, r, p) for c, p, r in current]
    return SolverResult(assignments, 'FEASIBLE' if missing == 0 else 'INCOMPLETE',
                        time_to_best, None, stats)
