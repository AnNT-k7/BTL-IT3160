"""One exact 0-1 linear model of CB-CTT (UD2), shared by CP-SAT, MILP and LNS.

Variables
  x[c,p,r]  course c has a lecture in period p, room r   (only available periods)
  y[c,r]    course c uses room r at least once
  z[c,d]    course c has a lecture on day d
  s[c]      missing working days of course c (integer, >= 0)
  v[q,p]    curriculum q has an isolated lecture at period p
Constraints
  sum_{p,r} x[c,p,r] = lectures(c)                        (Lectures)
  sum_r x[c,p,r] <= 1                                     (same course, same period)
  sum_c x[c,p,r] <= 1                                     (RoomOccupancy)
  sum_{c in q} sum_r x[c,p,r] <= 1   for each curriculum and each teacher (Conflicts)
  x[c,p,r] <= y[c,r]                                      (RoomStability)
  z[c,d] <= sum_{p in d, r} x[c,p,r];  s[c] + sum_d z[c,d] >= mwd(c)   (MinWorkingDays)
  v[q,p] >= u[q,p] - u[q,p-1] - u[q,p+1]  with u[q,p] = sum_{c in q, r} x[c,p,r]
                                                          (CurriculumCompactness)
Objective
  sum x*max(0, students-capacity) + 5*sum s + 2*sum v + sum y - #courses

Under the hard constraints the objective equals ``evaluator.evaluate(...).soft``:
v counts exactly the isolated lectures because u is 0/1, and every course has at
least one lecture so it uses at least one room.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .evaluator import W_COMPACTNESS, W_MIN_WORKING_DAYS, W_ROOM_STABILITY
from .instance import Instance


@dataclass
class LinearModel:
    # variables: lower, upper bound, objective coefficient (all integer variables)
    lb: list[int] = field(default_factory=list)
    ub: list[int] = field(default_factory=list)
    obj: list[int] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    # constraints: (indices, coefficients, lower, upper); None = unbounded
    rows: list[tuple[list[int], list[int], int | None, int | None]] = field(default_factory=list)
    obj_offset: int = 0
    x: dict[tuple[int, int, int], int] = field(default_factory=dict)   # (c, p, r) -> var
    x_by_course: list[list[int]] = field(default_factory=list)

    def var(self, name, lb, ub, obj=0):
        self.lb.append(lb)
        self.ub.append(ub)
        self.obj.append(obj)
        self.names.append(name)
        return len(self.lb) - 1

    def row(self, idx, coef, lo, hi):
        self.rows.append((idx, coef, lo, hi))

    def decode(self, values) -> list[tuple[int, int, int]]:
        return [(c, r, p) for (c, p, r), i in self.x.items() if values[i] > 0.5]


def build_model(inst: Instance, lecture_slack: int = 0) -> LinearModel:
    """``lecture_slack > 0`` (LNS only) relaxes Lectures with a missing-lecture
    variable per course penalised by ``lecture_slack``; 0 keeps the exact model."""
    m = LinearModel()
    n, P, R, ppd = len(inst.courses), inst.periods, len(inst.rooms), inst.periods_per_day
    m.x_by_course = [[] for _ in range(n)]
    # x[c,p,r] with room-capacity penalty in the objective
    for c, course in enumerate(inst.courses):
        for p in range(P):
            if not inst.available[c][p]:
                continue
            for r, room in enumerate(inst.rooms):
                i = m.var(f'x_{c}_{p}_{r}', 0, 1, max(0, course.students - room.capacity))
                m.x[(c, p, r)] = i
                m.x_by_course[c].append(i)
    xs = m.x

    def cp(c, p):
        return [xs[(c, p, r)] for r in range(R) if (c, p, r) in xs]

    for c, course in enumerate(inst.courses):
        idx = m.x_by_course[c]
        if lecture_slack:
            miss = m.var(f'miss_{c}', 0, course.lectures, lecture_slack)
            m.row(idx + [miss], [1] * (len(idx) + 1), course.lectures, course.lectures)
        else:
            m.row(idx, [1] * len(idx), course.lectures, course.lectures)
        for p in range(P):
            idx = cp(c, p)
            if len(idx) > 1:
                m.row(idx, [1] * len(idx), None, 1)
    for p in range(P):
        for r in range(R):
            idx = [xs[(c, p, r)] for c in range(n) if (c, p, r) in xs]
            if len(idx) > 1:
                m.row(idx, [1] * len(idx), None, 1)
    # Conflicts: one clique per curriculum and per teacher
    teachers: dict[str, list[int]] = {}
    for c, course in enumerate(inst.courses):
        teachers.setdefault(course.teacher, []).append(c)
    cliques = [members for _q, members in inst.curricula] + list(teachers.values())
    for members in cliques:
        if len(members) < 2:
            continue
        for p in range(P):
            idx = [i for c in members for i in cp(c, p)]
            if len(idx) > 1:
                m.row(idx, [1] * len(idx), None, 1)
    # RoomStability
    for c in range(n):
        for r in range(R):
            y = m.var(f'y_{c}_{r}', 0, 1, W_ROOM_STABILITY)
            for p in range(P):
                if (c, p, r) in xs:
                    m.row([xs[(c, p, r)], y], [1, -1], None, 0)
    m.obj_offset -= W_ROOM_STABILITY * n
    # MinWorkingDays
    for c, course in enumerate(inst.courses):
        zs = []
        for d in range(inst.days):
            day_x = [i for p in range(d * ppd, (d + 1) * ppd) for i in cp(c, p)]
            if not day_x:
                continue
            z = m.var(f'z_{c}_{d}', 0, 1)
            m.row(day_x + [z], [1] * len(day_x) + [-1], 0, None)
            zs.append(z)
        s = m.var(f's_{c}', 0, course.min_working_days, W_MIN_WORKING_DAYS)
        m.row(zs + [s], [1] * (len(zs) + 1), course.min_working_days, None)
    # CurriculumCompactness
    for q, (_name, members) in enumerate(inst.curricula):
        u = [[i for c in members for i in cp(c, p)] for p in range(P)]
        for p in range(P):
            if not u[p]:
                continue
            v = m.var(f'v_{q}_{p}', 0, 1, W_COMPACTNESS)
            idx, coef = list(u[p]), [1] * len(u[p])
            k = p % ppd
            if k > 0:
                idx += u[p - 1]
                coef += [-1] * len(u[p - 1])
            if k < ppd - 1:
                idx += u[p + 1]
                coef += [-1] * len(u[p + 1])
            m.row(idx + [v], coef + [-1], None, 0)
    return m
