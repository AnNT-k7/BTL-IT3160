"""Tabu Search on the penalised CB-CTT objective.

* Start: shared greedy construction (``state.greedy_start``) with conflicts allowed.
* Neighbourhood: SimpleMove (lecture -> empty cell) and Swap (two lectures of
  different courses exchange cells), the two standard CB-CTT neighbourhoods
  (Lü & Hao 2010). Each iteration samples ``sample`` candidate moves; when the
  timetable has conflicts, half of the moved lectures are drawn from lectures
  involved in a conflict.
* Tabu attribute: (course, period) left by a lecture, tenure ``tt_base + U[0, tt_rand]``.
  Aspiration: a tabu move is allowed if it yields a new best cost.
* Diversification: after ``stall`` non-improving iterations, a random
  perturbation of ``kick`` moves is applied to the best solution.
Objective: 1000 * (conflicts + unplaced lectures) + soft cost (UD2 weights).
"""
from __future__ import annotations

import random

from ..common import Budget, SolverResult
from ..instance import Instance
from ..state import HARD_WEIGHT, State, greedy_start


def _random_move(st: State, rng: random.Random, conflicted: list[int]):
    inst = st.inst
    L = len(st.pos)
    l = rng.choice(conflicted) if conflicted and rng.random() < 0.5 else rng.randrange(L)
    if st.pos[l] is None:
        return None
    r = rng.randrange(len(inst.rooms))
    # 1 in 4 candidates is a RoomMove (same period, other room)
    p = st.pos[l][0] if rng.random() < 0.25 else rng.randrange(inst.periods)
    other = st.room_occ[p][r]
    if other == -1:
        return [(l, (p, r))] if st.can_move(l, p, r) else None
    if other == l or not st.can_swap(l, other):
        return None
    return [(l, st.pos[other]), (other, st.pos[l])]


def _conflicted(st: State):
    out = []
    conf = st.inst.conflicts
    for p, cs in enumerate(st.period_courses):
        bad = {a for a in cs for b in cs if b in conf[a]}
        if bad:
            out.extend(st.room_occ[p][r] for r in range(len(st.inst.rooms))
                       if st.room_occ[p][r] != -1 and st.lecture_course[st.room_occ[p][r]] in bad)
    return out


def _hard(st: State):
    """Conflicts + unplaced lectures (the only hard violations a State allows)."""
    return st.unplaced + sum(st.period_conflicts(p) for p in range(st.inst.periods))


def _place_missing(st: State, rng: random.Random):
    """Put lectures the greedy could not place into any legal empty cell."""
    inst = st.inst
    for l, cell in enumerate(st.pos):
        if cell is not None:
            continue
        c = st.lecture_course[l]
        cells = [(p, r) for p in range(inst.periods) if inst.available[c][p] and not st.course_at[c][p]
                 for r in range(len(inst.rooms)) if st.room_occ[p][r] == -1]
        if cells:
            st.place(l, *rng.choice(cells))


def solve(inst: Instance, budget: Budget, seed: int = 0, threads: int = 1,
          sample: int = 60, tt_base: int = 10, tt_rand: int = 10, stall: int = 4000,
          kick: int = 10) -> SolverResult:
    rng = random.Random(seed)
    st = greedy_start(inst, rng, allow_conflicts=True)
    _place_missing(st, rng)
    cost = st.total_cost()
    hard = _hard(st)
    best_cost, best, best_hard = cost, st.assignments(), hard
    time_to_best = budget.elapsed()
    tabu: dict[tuple[int, int], int] = {}
    it = since_best = 0
    conflicted = _conflicted(st) if hard else []
    while not budget.expired():
        it += 1
        choice = None
        for _ in range(sample):
            mv = _random_move(st, rng, conflicted)
            if mv is None:
                continue
            d = st.delta(mv)
            is_tabu = any(tabu.get((st.lecture_course[l], cell[0]), 0) > it for l, cell in mv)
            if is_tabu and cost + d >= best_cost:
                continue
            if choice is None or d < choice[0]:
                choice = (d, mv)
        if choice is None:
            continue
        d, mv = choice
        periods = {cell[0] for _l, cell in mv} | {st.pos[l][0] for l, _c in mv}
        hard -= sum(st.period_conflicts(p) for p in periods)
        for l, _cell in mv:
            tabu[(st.lecture_course[l], st.pos[l][0])] = it + tt_base + rng.randint(0, tt_rand)
        st.apply(mv)
        cost += d
        hard += sum(st.period_conflicts(p) for p in periods)
        conflicted = _conflicted(st) if hard else []
        if cost < best_cost:
            best_cost, best, best_hard = cost, st.assignments(), hard
            time_to_best = budget.elapsed()
            since_best = 0
        else:
            since_best += 1
        if since_best >= stall:
            # restart from the best solution plus a random kick
            st = State(inst)
            lid = {}
            for l, c in enumerate(st.lecture_course):
                lid.setdefault(c, []).append(l)
            for c, r, p in best:
                st.place(lid[c].pop(), p, r)
            done = 0
            while done < kick and not budget.expired():
                mv = _random_move(st, rng, [])
                if mv is not None:
                    st.apply(mv)
                    done += 1
            cost = st.total_cost()
            hard = _hard(st)
            conflicted = _conflicted(st) if hard else []
            tabu.clear()
            since_best = 0
    return SolverResult(best, 'FEASIBLE' if best_hard == 0 else 'INFEASIBLE',
                        time_to_best, None, {'iterations': it, 'penalised_cost': best_cost})
