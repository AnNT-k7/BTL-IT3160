"""Incremental timetable state for local search (Tabu Search) and the greedy start.

Invariants kept by every move: a room holds at most one lecture per period, a
course has at most one lecture per period, lectures are only placed in available
periods. Conflicts between courses are *allowed* and penalised (weight
``HARD_WEIGHT``) so that local search can traverse infeasible regions; unplaced
lectures are penalised the same way.

``local_cost`` recomputes only the terms touched by a move, so a move's delta is
``local_cost(after) - local_cost(before)``. The final answer is always re-scored
by ``evaluator.evaluate``.
"""
from __future__ import annotations

import random

from .evaluator import W_COMPACTNESS, W_MIN_WORKING_DAYS, W_ROOM_STABILITY
from .instance import Instance

HARD_WEIGHT = 1000


class State:
    def __init__(self, inst: Instance):
        self.inst = inst
        P, R, n = inst.periods, len(inst.rooms), len(inst.courses)
        self.lecture_course = [c for c, course in enumerate(inst.courses) for _ in range(course.lectures)]
        L = len(self.lecture_course)
        self.pos: list[tuple[int, int] | None] = [None] * L
        self.room_occ = [[-1] * R for _ in range(P)]
        self.course_at = [[False] * P for _ in range(n)]
        self.period_courses: list[list[int]] = [[] for _ in range(P)]
        self.curr_cnt = [[0] * P for _ in inst.curricula]
        self.course_day = [[0] * inst.days for _ in range(n)]
        self.course_room = [[0] * R for _ in range(n)]
        self.course_nrooms = [0] * n
        self.course_ndays = [0] * n
        self.excess = [[max(0, course.students - room.capacity) for room in inst.rooms]
                       for course in inst.courses]
        self.unplaced = L
        self.cap_cost = 0

    # ----- primitive updates ------------------------------------------------
    def place(self, l, p, r):
        c = self.lecture_course[l]
        inst = self.inst
        self.pos[l] = (p, r)
        self.room_occ[p][r] = l
        self.course_at[c][p] = True
        self.period_courses[p].append(c)
        for q in inst.course_curricula[c]:
            self.curr_cnt[q][p] += 1
        d = p // inst.periods_per_day
        if self.course_day[c][d] == 0:
            self.course_ndays[c] += 1
        self.course_day[c][d] += 1
        if self.course_room[c][r] == 0:
            self.course_nrooms[c] += 1
        self.course_room[c][r] += 1
        self.unplaced -= 1
        self.cap_cost += self.excess[c][r]

    def unplace(self, l):
        c = self.lecture_course[l]
        inst = self.inst
        p, r = self.pos[l]
        self.pos[l] = None
        self.room_occ[p][r] = -1
        self.course_at[c][p] = False
        self.period_courses[p].remove(c)
        for q in inst.course_curricula[c]:
            self.curr_cnt[q][p] -= 1
        d = p // inst.periods_per_day
        self.course_day[c][d] -= 1
        if self.course_day[c][d] == 0:
            self.course_ndays[c] -= 1
        self.course_room[c][r] -= 1
        if self.course_room[c][r] == 0:
            self.course_nrooms[c] -= 1
        self.unplaced += 1
        self.cap_cost -= self.excess[c][r]

    # ----- cost terms ---------------------------------------------------------
    def period_conflicts(self, p):
        cs = self.period_courses[p]
        conf = self.inst.conflicts
        k = 0
        for i in range(len(cs)):
            ci = conf[cs[i]]
            for j in range(i + 1, len(cs)):
                if cs[j] in ci:
                    k += 1
        return k

    def isolated(self, q, d):
        ppd = self.inst.periods_per_day
        cnt = self.curr_cnt[q]
        base = d * ppd
        k = 0
        for t in range(ppd):
            v = cnt[base + t]
            if v and (t == 0 or cnt[base + t - 1] == 0) and (t == ppd - 1 or cnt[base + t + 1] == 0):
                k += v
        return k

    def course_soft(self, c):
        course = self.inst.courses[c]
        missing = course.min_working_days - self.course_ndays[c]
        return (W_MIN_WORKING_DAYS * missing if missing > 0 else 0) + \
            W_ROOM_STABILITY * max(0, self.course_nrooms[c] - 1)

    def local_cost(self, courses, periods):
        inst = self.inst
        ppd = inst.periods_per_day
        cost = 0
        for p in periods:
            cost += HARD_WEIGHT * self.period_conflicts(p)
        days = {p // ppd for p in periods}
        curricula = {q for c in courses for q in inst.course_curricula[c]}
        for q in curricula:
            for d in days:
                cost += W_COMPACTNESS * self.isolated(q, d)
        for c in courses:
            cost += self.course_soft(c)
        return cost + self.cap_cost + HARD_WEIGHT * self.unplaced

    def total_cost(self):
        inst = self.inst
        return self.local_cost(range(len(inst.courses)), range(inst.periods))

    # ----- moves --------------------------------------------------------------
    def can_move(self, l, p, r):
        """Lecture l to an empty cell (p, r)."""
        c = self.lecture_course[l]
        return (self.room_occ[p][r] == -1 and self.inst.available[c][p]
                and (not self.course_at[c][p] or self.pos[l][0] == p))

    def can_swap(self, l1, l2):
        c1, c2 = self.lecture_course[l1], self.lecture_course[l2]
        if c1 == c2:
            return False
        (p1, _), (p2, _) = self.pos[l1], self.pos[l2]
        if p1 == p2:
            return True
        av = self.inst.available
        return av[c1][p2] and av[c2][p1] and not self.course_at[c1][p2] and not self.course_at[c2][p1]

    def apply(self, changes):
        """changes: list of (lecture, (p, r)); all lectures are removed first."""
        old = [(l, self.pos[l]) for l, _ in changes]
        for l, _ in changes:
            if self.pos[l] is not None:
                self.unplace(l)
        for l, (p, r) in changes:
            self.place(l, p, r)
        return old

    def revert(self, old):
        for l, _ in old:
            if self.pos[l] is not None:
                self.unplace(l)
        for l, cell in old:
            if cell is not None:
                self.place(l, *cell)

    def delta(self, changes):
        courses = {self.lecture_course[l] for l, _ in changes}
        periods = {cell[0] for _, cell in changes} | {self.pos[l][0] for l, _ in changes if self.pos[l]}
        before = self.local_cost(courses, periods)
        old = self.apply(changes)
        after = self.local_cost(courses, periods)
        self.revert(old)
        return after - before

    def best_room(self, c, p):
        """Free room at p minimising capacity excess + stability (rooms only affect
        those two soft terms, never feasibility)."""
        best, best_r = None, None
        used = self.course_room[c]
        for r, occ in enumerate(self.room_occ[p]):
            if occ != -1:
                continue
            v = self.excess[c][r] * 4 + (0 if used[r] or self.course_nrooms[c] == 0 else 4) \
                + self.inst.rooms[r].capacity / 1000.0
            if best is None or v < best:
                best, best_r = v, r
        return best_r

    def assignments(self):
        return [(self.lecture_course[l], cell[1], cell[0]) for l, cell in enumerate(self.pos) if cell]


def greedy_start(inst: Instance, rng: random.Random, allow_conflicts: bool) -> State:
    """Most-constrained-course-first greedy construction.

    Each lecture goes to the cell with the lowest increase in penalised cost among
    the free, available cells of periods the course does not use yet. With
    ``allow_conflicts=False`` cells that create a conflict are skipped and the
    lecture may stay unplaced (a partial but conflict-free timetable, used by LNS).
    """
    st = State(inst)
    n = len(inst.courses)

    def tightness(c):
        free = sum(inst.available[c])
        return (free / max(1, inst.courses[c].lectures), -len(inst.conflicts[c]), rng.random())

    order = sorted(range(n), key=tightness)
    lecture_ids: dict[int, list[int]] = {}
    for l, c in enumerate(st.lecture_course):
        lecture_ids.setdefault(c, []).append(l)
    for c in order:
        for l in lecture_ids[c]:
            best = None
            for p in range(inst.periods):
                if not inst.available[c][p] or st.course_at[c][p]:
                    continue
                if not allow_conflicts and any(o in inst.conflicts[c] for o in st.period_courses[p]):
                    continue
                r = st.best_room(c, p)
                if r is None:
                    continue
                d = st.delta([(l, (p, r))])
                if best is None or d < best[0]:
                    best = (d, p, r)
            if best is not None:
                st.place(l, best[1], best[2])
    return st
