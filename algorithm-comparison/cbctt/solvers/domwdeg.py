"""Backtracking CP search with the dom/wdeg variable-ordering heuristic.

Model: a decision is "next lecture of course c goes to period p"; the room is
then picked greedily among the free rooms (rooms never affect feasibility, only
RoomCapacity/RoomStability). Forward checking keeps, for every course, the number
of periods still allowed (available, no conflicting course already there, not
used by the course itself, at least one free room) and fails as soon as a course
has fewer allowed periods than lectures left.

dom/wdeg (Boussemart et al., 2004): every conflict edge (c, c') and every course's
room/self constraint carries a weight, incremented whenever propagation through
it wipes out a domain. The next course is the one minimising
``dom(c) / wdeg(c)``, with wdeg summing the weights of constraints towards
courses that still have lectures to place. Weights survive restarts
(geometric fail limit, x1.3). After the first complete timetable the search
becomes branch-and-bound with a monotone lower bound (room capacity + room
stability + unavoidable MinWorkingDays). Values are ordered by an estimate of the
soft-cost increase, with random tie-breaking after the first restart.
"""
from __future__ import annotations

import random
import sys

from ..common import Budget, SolverResult
from ..evaluator import W_MIN_WORKING_DAYS, evaluate
from ..instance import Instance


class _Restart(Exception):
    pass


class _Timeout(Exception):
    pass


def solve(inst: Instance, budget: Budget, seed: int = 0, threads: int = 1,
          first_fail_limit: int = 100, growth: float = 1.3) -> SolverResult:
    sys.setrecursionlimit(max(10000, 4 * inst.total_lectures))
    rng = random.Random(seed)
    n, P, R, ppd = len(inst.courses), inst.periods, len(inst.rooms), inst.periods_per_day
    courses = inst.courses
    conf = [sorted(s) for s in inst.conflicts]
    avail = inst.available
    excess = [[max(0, co.students - ro.capacity) for ro in inst.rooms] for co in courses]

    rem = [co.lectures for co in courses]
    block = [[0] * P for _ in range(n)]
    free_rooms = [R] * P
    room_occ = [[False] * R for _ in range(P)]
    dom = [sum(avail[c]) for c in range(n)]
    ndays = [0] * n
    day_cnt = [[0] * inst.days for _ in range(n)]
    room_cnt = [[0] * R for _ in range(n)]
    nrooms = [0] * n
    curr_cnt = [[0] * P for _ in inst.curricula]
    w_edge: dict[tuple[int, int], int] = {}
    w_self = [1] * n
    stack: list[tuple[int, int, int]] = []
    state = {'lb': 0, 'fails': 0, 'limit': first_fail_limit, 'noise': 0.0}
    best = {'soft': None, 'assign': None, 'time': None, 'partial': [], 'solutions': 0}
    stats = {'nodes': 0, 'restarts': 0, 'wipeouts': 0}

    def edge(a, b):
        return (a, b) if a < b else (b, a)

    def lb_course(c):
        miss = courses[c].min_working_days - ndays[c] - rem[c]
        return (W_MIN_WORKING_DAYS * miss if miss > 0 else 0) + max(0, nrooms[c] - 1)

    def allowed(c, p):
        return avail[c][p] and block[c][p] == 0 and free_rooms[p] > 0

    def assign(c, p, r):
        """Place a lecture; returns list of wiped-out courses with the blamed constraint."""
        state['lb'] -= lb_course(c)
        rem[c] -= 1
        d = p // ppd
        if day_cnt[c][d] == 0:
            ndays[c] += 1
        day_cnt[c][d] += 1
        if room_cnt[c][r] == 0:
            nrooms[c] += 1
        room_cnt[c][r] += 1
        state['lb'] += lb_course(c) + excess[c][r]
        for q in inst.course_curricula[c]:
            curr_cnt[q][p] += 1
        room_occ[p][r] = True
        touched = [c] + conf[c]
        for o in touched:
            if block[o][p] == 0 and avail[o][p] and free_rooms[p] > 0:
                dom[o] -= 1
            block[o][p] += 1
        free_rooms[p] -= 1
        if free_rooms[p] == 0:
            for o in range(n):
                if avail[o][p] and block[o][p] == 0:
                    dom[o] -= 1
        stack.append((c, p, r))
        wiped = []
        for o in touched:
            if rem[o] > dom[o]:
                wiped.append((o, 'self' if o == c else 'edge'))
        if free_rooms[p] == 0:
            wiped += [(o, 'room') for o in range(n) if rem[o] > dom[o] and o != c and o not in inst.conflicts[c]]
        return wiped

    def unassign():
        c, p, r = stack.pop()
        if free_rooms[p] == 0:
            for o in range(n):
                if avail[o][p] and block[o][p] == 0:
                    dom[o] += 1
        free_rooms[p] += 1
        for o in [c] + conf[c]:
            block[o][p] -= 1
            if block[o][p] == 0 and avail[o][p] and free_rooms[p] > 0:
                dom[o] += 1
        room_occ[p][r] = False
        for q in inst.course_curricula[c]:
            curr_cnt[q][p] -= 1
        state['lb'] -= lb_course(c) + excess[c][r]
        rem[c] += 1
        d = p // ppd
        day_cnt[c][d] -= 1
        if day_cnt[c][d] == 0:
            ndays[c] -= 1
        room_cnt[c][r] -= 1
        if room_cnt[c][r] == 0:
            nrooms[c] -= 1
        state['lb'] += lb_course(c)

    def select():
        best_c, best_v = -1, None
        for c in range(n):
            if rem[c] == 0:
                continue
            wdeg = w_self[c] + sum(w_edge.get(edge(c, o), 1) for o in conf[c] if rem[o] > 0)
            v = dom[c] / wdeg
            if best_v is None or v < best_v or (v == best_v and rng.random() < 0.5):
                best_c, best_v = c, v
        return best_c

    def value_order(c):
        vals = []
        mwd = courses[c].min_working_days
        for p in range(P):
            if not allowed(c, p):
                continue
            d, k = p // ppd, p % ppd
            score = 0.0
            if day_cnt[c][d] and ndays[c] < mwd:
                score += W_MIN_WORKING_DAYS
            for q in inst.course_curricula[c]:
                cnt = curr_cnt[q]
                left = k > 0 and cnt[p - 1] > 0
                right = k < ppd - 1 and cnt[p + 1] > 0
                score += 0 if (left or right) else 2
            if state['noise']:
                score += rng.random() * state['noise']
            vals.append((score, p))
        vals.sort()
        return [p for _s, p in vals]

    def pick_room(c, p):
        best_r, best_v = None, None
        for r in range(R):
            if room_occ[p][r]:
                continue
            v = excess[c][r] + (1 if nrooms[c] and room_cnt[c][r] == 0 else 0) + inst.rooms[r].capacity * 1e-4
            if best_v is None or v < best_v:
                best_r, best_v = r, v
        return best_r

    def leaf():
        assign_list = [(c, r, p) for c, p, r in stack]
        soft = evaluate(inst, assign_list).soft
        best['solutions'] += 1
        if best['soft'] is None or soft < best['soft']:
            best['soft'], best['assign'], best['time'] = soft, assign_list, budget.elapsed()

    def search():
        stats['nodes'] += 1
        if stats['nodes'] % 64 == 0 and budget.expired():
            raise _Timeout
        if len(stack) > len(best['partial']) and best['assign'] is None:
            best['partial'] = [(c, r, p) for c, p, r in stack]
        c = select()
        if c < 0:
            leaf()
            return
        for p in value_order(c):
            r = pick_room(c, p)
            wiped = assign(c, p, r)
            pruned = best['soft'] is not None and state['lb'] >= best['soft']
            if wiped:
                stats['wipeouts'] += 1
                for o, kind in wiped[:1]:
                    if kind == 'edge':
                        e = edge(c, o)
                        w_edge[e] = w_edge.get(e, 1) + 1
                    else:
                        w_self[o] += 1
            if not wiped and not pruned:
                search()
            unassign()
            if wiped or pruned:
                state['fails'] += 1
                if state['fails'] > state['limit']:
                    raise _Restart
        state['fails'] += 1
        if state['fails'] > state['limit']:
            raise _Restart

    status = 'NO_SOLUTION'
    try:
        while not budget.expired():
            try:
                search()
                # Tree exhausted. Rooms are chosen greedily, so this proves
                # infeasibility when no timetable was found, but not optimality.
                status = 'EXHAUSTED' if best['assign'] is not None else 'INFEASIBLE'
                break
            except _Restart:
                while stack:
                    unassign()
                stats['restarts'] += 1
                state['fails'] = 0
                state['limit'] = int(state['limit'] * growth) + 1
                state['noise'] = 3.0
    except _Timeout:
        pass
    info = {**stats, 'solutions': best['solutions']}
    if best['assign'] is not None:
        return SolverResult(best['assign'], 'FEASIBLE',
                            best['time'], None, info)
    info['placed_lectures'] = len(best['partial'])
    return SolverResult(best['partial'], status, None, None, info)
