"""Python port of Trung Anh's cpp/include/ud2_core.hpp (branch feat/cb-ctt-benchmarks).

Same data layout (flat lists indexed like the C++ vectors), same incremental UD2 cost
bookkeeping, same Hungarian room assignment and same MRV+FC initial constructor.
Period domains are Python ints used as bitmasks (P <= 64 in every instance).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.setrecursionlimit(100000)


@dataclass
class Instance:
    name: str = ""
    C: int = 0
    R: int = 0
    D: int = 0
    ppd: int = 0
    Q: int = 0
    num_unavail: int = 0
    P: int = 0
    L: int = 0
    T: int = 0
    course_id: list = field(default_factory=list)
    teacher: list = field(default_factory=list)
    num_lectures: list = field(default_factory=list)
    min_days: list = field(default_factory=list)
    students: list = field(default_factory=list)
    room_id: list = field(default_factory=list)
    capacity: list = field(default_factory=list)
    curricula: list = field(default_factory=list)          # q -> courses
    course_curricula: list = field(default_factory=list)   # c -> curricula
    course_conflicts: list = field(default_factory=list)   # c -> neighbour courses
    conflict: list = field(default_factory=list)           # c -> set of conflicting courses (incl. itself)
    unavail: list = field(default_factory=list)            # c -> set of unavailable periods
    avail_mask: list = field(default_factory=list)         # c -> bitmask of available periods
    lec_course: list = field(default_factory=list)         # l -> course
    lec_order: list = field(default_factory=list)          # l -> order in course
    course_lectures: list = field(default_factory=list)    # c -> lectures

    def courses_conflict(self, c1: int, c2: int) -> bool:
        return c2 in self.conflict[c1]

    def is_unavail(self, c: int, p: int) -> bool:
        return p in self.unavail[c]

    @staticmethod
    def load(path: str | Path) -> "Instance":
        tok = Path(path).read_text().split()
        it = iter(tok)
        nxt = lambda: next(it)  # noqa: E731
        nint = lambda: int(next(it))  # noqa: E731
        inst = Instance()
        inst.name = nxt()
        inst.C, inst.R, inst.D, inst.ppd, inst.Q, inst.num_unavail = (nint() for _ in range(6))
        inst.P = inst.D * inst.ppd
        if inst.P > 64:
            raise ValueError("total_periods > 64 is not supported")
        inst.course_lectures = [[] for _ in range(inst.C)]
        max_t = -1
        for c in range(inst.C):
            inst.course_id.append(nxt())
            t, n, mwd, st = nint(), nint(), nint(), nint()
            inst.teacher.append(t)
            inst.num_lectures.append(n)
            inst.min_days.append(mwd)
            inst.students.append(st)
            max_t = max(max_t, t)
            for k in range(n):
                inst.course_lectures[c].append(len(inst.lec_course))
                inst.lec_course.append(c)
                inst.lec_order.append(k)
        inst.L = len(inst.lec_course)
        inst.T = max_t + 1
        for _ in range(inst.R):
            inst.room_id.append(nxt())
            inst.capacity.append(nint())
        inst.course_curricula = [[] for _ in range(inst.C)]
        for q in range(inst.Q):
            k = nint()
            members = [nint() for _ in range(k)]
            inst.curricula.append(members)
            for c in members:
                inst.course_curricula[c].append(q)
        full = (1 << inst.P) - 1
        inst.avail_mask = [full] * inst.C
        inst.unavail = [set() for _ in range(inst.C)]
        for _ in range(inst.num_unavail):
            c, p = nint(), nint()
            inst.unavail[c].add(p)
            inst.avail_mask[c] &= ~(1 << p)
        inst.conflict = [set() for _ in range(inst.C)]
        for c in range(inst.C):
            deg = nint()
            nb = [nint() for _ in range(deg)]
            inst.course_conflicts.append(nb)
            inst.conflict[c].update(nb)
            inst.conflict[c].add(c)
        return inst


def hungarian_min_cost(m: int, n: int, cost: list) -> list:
    """Rectangular min-cost assignment, m rows <= n cols; cost is row-major m*n (same algorithm as C++)."""
    if m == 0:
        return []
    INF = 1 << 60
    u = [0] * (m + 1)
    v = [0] * (n + 1)
    p = [0] * (n + 1)
    way = [0] * (n + 1)
    for i in range(1, m + 1):
        p[0] = i
        j0 = 0
        minv = [INF] * (n + 1)
        used = [False] * (n + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = INF
            j1 = 0
            row = (i0 - 1) * n
            ui0 = u[i0]
            for j in range(1, n + 1):
                if not used[j]:
                    cur = cost[row + j - 1] - ui0 - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    ans = [-1] * m
    for j in range(1, n + 1):
        if p[j] > 0:
            ans[p[j] - 1] = j - 1
    return ans


@dataclass
class SoftBreakdown:
    room_capacity: int = 0
    min_working_days: int = 0
    curriculum_compactness: int = 0
    room_stability: int = 0

    def total(self) -> int:
        return self.room_capacity + self.min_working_days + self.curriculum_compactness + self.room_stability


class UD2DeltaState:
    def __init__(self, inst: Instance):
        self.inst = inst
        C, D, R, Q, P, T, L = inst.C, inst.D, inst.R, inst.Q, inst.P, inst.T, inst.L
        self.lec_p = [-1] * L
        self.lec_r = [-1] * L
        self.course_day_cnt = [0] * (C * D)
        self.course_days_present = [0] * C
        self.course_room_cnt = [0] * (C * R)
        self.course_distinct_rooms = [0] * C
        self.curr_dp_cnt = [0] * (Q * P)
        self.room_p_lec = [-1] * (P * R)
        self.course_p_cnt = [0] * (C * P)
        self.teacher_p_cnt = [0] * (T * P)
        self.period_cnt = [0] * P
        self.room_cap_cost = 0
        self.min_days_cost = 0
        self.curr_comp_cost = 0
        self.room_stab_cost = 0
        self.total_soft_cost = 0
        self.recompute_min_days_base()

    def _total(self):
        self.total_soft_cost = self.room_cap_cost + self.min_days_cost + self.curr_comp_cost + self.room_stab_cost

    def recompute_min_days_base(self):
        inst = self.inst
        self.min_days_cost = sum(5 * max(0, inst.min_days[c] - self.course_days_present[c]) for c in range(inst.C))
        self._total()

    def row_isolated_cost(self, q, d):
        ppd = self.inst.ppd
        base = q * self.inst.P + d * ppd
        row = self.curr_dp_cnt[base:base + ppd]
        pen = 0
        for s in range(ppd):
            occ = row[s]
            if occ > 0 and not (s > 0 and row[s - 1] > 0) and not (s + 1 < ppd and row[s + 1] > 0):
                pen += 2 * occ
        return pen

    def row_isolated_cost_hyp(self, q, d, s1, dlt1, s2=-1, dlt2=0):
        ppd = self.inst.ppd
        base = q * self.inst.P + d * ppd
        row = self.curr_dp_cnt[base:base + ppd]
        row[s1] += dlt1
        if 0 <= s2 < ppd:
            row[s2] += dlt2
        pen = 0
        for s in range(ppd):
            occ = row[s]
            if occ > 0 and not (s > 0 and row[s - 1] > 0) and not (s + 1 < ppd and row[s + 1] > 0):
                pen += 2 * occ
        return pen

    def reset_from(self, periods, rooms):
        inst = self.inst
        L = inst.L
        self.lec_p = [-1] * L
        self.lec_r = [-1] * L
        self.course_day_cnt = [0] * (inst.C * inst.D)
        self.course_days_present = [0] * inst.C
        self.course_room_cnt = [0] * (inst.C * inst.R)
        self.course_distinct_rooms = [0] * inst.C
        self.curr_dp_cnt = [0] * (inst.Q * inst.P)
        self.room_p_lec = [-1] * (inst.P * inst.R)
        self.course_p_cnt = [0] * (inst.C * inst.P)
        self.teacher_p_cnt = [0] * (inst.T * inst.P)
        self.period_cnt = [0] * inst.P
        self.room_cap_cost = self.curr_comp_cost = self.room_stab_cost = 0
        self.recompute_min_days_base()
        for l in range(L):
            if periods[l] >= 0 and rooms[l] >= 0:
                self.assign(l, periods[l], rooms[l])

    def can_place_period(self, l, p):
        inst = self.inst
        c = inst.lec_course[l]
        if p in inst.unavail[c] or self.course_p_cnt[c * inst.P + p] > 0:
            return False
        if self.teacher_p_cnt[inst.teacher[c] * inst.P + p] > 0:
            return False
        for q in inst.course_curricula[c]:
            if self.curr_dp_cnt[q * inst.P + p] > 0:
                return False
        return True

    def can_place(self, l, p, r):
        if self.room_p_lec[p * self.inst.R + r] != -1:
            return False
        return self.can_place_period(l, p)

    def assign(self, l, p, r):
        inst = self.inst
        c = inst.lec_course[l]
        d = p // inst.ppd
        self.lec_p[l] = p
        self.lec_r[l] = r
        self.room_p_lec[p * inst.R + r] = l
        self.course_p_cnt[c * inst.P + p] += 1
        self.teacher_p_cnt[inst.teacher[c] * inst.P + p] += 1
        self.period_cnt[p] += 1
        ov = inst.students[c] - inst.capacity[r]
        if ov > 0:
            self.room_cap_cost += ov
        k = c * inst.D + d
        if self.course_day_cnt[k] == 0:
            old_days = self.course_days_present[c]
            self.course_days_present[c] = old_days + 1
            if old_days < inst.min_days[c]:
                self.min_days_cost -= 5
        self.course_day_cnt[k] += 1
        k = c * inst.R + r
        if self.course_room_cnt[k] == 0:
            old_rooms = self.course_distinct_rooms[c]
            self.course_distinct_rooms[c] = old_rooms + 1
            if old_rooms >= 1:
                self.room_stab_cost += 1
        self.course_room_cnt[k] += 1
        for q in inst.course_curricula[c]:
            before = self.row_isolated_cost(q, d)
            self.curr_dp_cnt[q * inst.P + p] += 1
            self.curr_comp_cost += self.row_isolated_cost(q, d) - before
        self._total()

    def unassign(self, l):
        p, r = self.lec_p[l], self.lec_r[l]
        if p < 0 or r < 0:
            return
        inst = self.inst
        c = inst.lec_course[l]
        d = p // inst.ppd
        self.lec_p[l] = -1
        self.lec_r[l] = -1
        self.room_p_lec[p * inst.R + r] = -1
        self.course_p_cnt[c * inst.P + p] -= 1
        self.teacher_p_cnt[inst.teacher[c] * inst.P + p] -= 1
        self.period_cnt[p] -= 1
        ov = inst.students[c] - inst.capacity[r]
        if ov > 0:
            self.room_cap_cost -= ov
        k = c * inst.D + d
        self.course_day_cnt[k] -= 1
        if self.course_day_cnt[k] == 0:
            new_days = self.course_days_present[c] - 1
            self.course_days_present[c] = new_days
            if new_days < inst.min_days[c]:
                self.min_days_cost += 5
        k = c * inst.R + r
        self.course_room_cnt[k] -= 1
        if self.course_room_cnt[k] == 0:
            new_rooms = self.course_distinct_rooms[c] - 1
            self.course_distinct_rooms[c] = new_rooms
            if new_rooms >= 1:
                self.room_stab_cost -= 1
        for q in inst.course_curricula[c]:
            before = self.row_isolated_cost(q, d)
            self.curr_dp_cnt[q * inst.P + p] -= 1
            self.curr_comp_cost += self.row_isolated_cost(q, d) - before
        self._total()

    def delta_assign(self, l, p, r):
        inst = self.inst
        c = inst.lec_course[l]
        d, s = divmod(p, inst.ppd)
        delta = max(0, inst.students[c] - inst.capacity[r])
        if self.course_day_cnt[c * inst.D + d] == 0 and self.course_days_present[c] < inst.min_days[c]:
            delta -= 5
        if self.course_room_cnt[c * inst.R + r] == 0 and self.course_distinct_rooms[c] >= 1:
            delta += 1
        for q in inst.course_curricula[c]:
            delta += self.row_isolated_cost_hyp(q, d, s, +1) - self.row_isolated_cost(q, d)
        return delta

    def delta_move(self, l, new_p, new_r):
        old_p, old_r = self.lec_p[l], self.lec_r[l]
        if old_p == new_p and old_r == new_r:
            return 0
        inst = self.inst
        c = inst.lec_course[l]
        old_d, old_s = divmod(old_p, inst.ppd)
        new_d, new_s = divmod(new_p, inst.ppd)
        delta = 0
        if old_r != new_r:
            delta += max(0, inst.students[c] - inst.capacity[new_r]) - max(0, inst.students[c] - inst.capacity[old_r])
            lose_old = self.course_room_cnt[c * inst.R + old_r] == 1
            gain_new = self.course_room_cnt[c * inst.R + new_r] == 0
            dr = self.course_distinct_rooms[c]
            new_distinct = dr - lose_old + gain_new
            delta += max(0, new_distinct - 1) - max(0, dr - 1)
        if old_d != new_d:
            lose_d = self.course_day_cnt[c * inst.D + old_d] == 1
            gain_d = self.course_day_cnt[c * inst.D + new_d] == 0
            days = self.course_days_present[c]
            new_days = days - lose_d + gain_d
            delta += 5 * (max(0, inst.min_days[c] - new_days) - max(0, inst.min_days[c] - days))
        if old_p != new_p:
            for q in inst.course_curricula[c]:
                if old_d == new_d:
                    delta += self.row_isolated_cost_hyp(q, old_d, old_s, -1, new_s, +1) - self.row_isolated_cost(q, old_d)
                else:
                    delta += (self.row_isolated_cost_hyp(q, old_d, old_s, -1) - self.row_isolated_cost(q, old_d)
                              + self.row_isolated_cost_hyp(q, new_d, new_s, +1) - self.row_isolated_cost(q, new_d))
        return delta

    def apply_move(self, l, new_p, new_r):
        self.unassign(l)
        self.assign(l, new_p, new_r)

    def delta_swap(self, l1, l2):
        p1, r1, p2, r2 = self.lec_p[l1], self.lec_r[l1], self.lec_p[l2], self.lec_r[l2]
        before = self.total_soft_cost
        self.unassign(l1)
        self.unassign(l2)
        self.assign(l1, p2, r2)
        self.assign(l2, p1, r1)
        delta = self.total_soft_cost - before
        self.unassign(l1)
        self.unassign(l2)
        self.assign(l1, p1, r1)
        self.assign(l2, p2, r2)
        return delta

    def apply_swap(self, l1, l2):
        p1, r1, p2, r2 = self.lec_p[l1], self.lec_r[l1], self.lec_p[l2], self.lec_r[l2]
        self.unassign(l1)
        self.unassign(l2)
        self.assign(l1, p2, r2)
        self.assign(l2, p1, r1)

    def full_recompute_cost(self) -> SoftBreakdown:
        inst = self.inst
        bd = SoftBreakdown()
        c_days = [set() for _ in range(inst.C)]
        c_rooms = [set() for _ in range(inst.C)]
        q_dp = [0] * (inst.Q * inst.P)
        for l in range(inst.L):
            p, r = self.lec_p[l], self.lec_r[l]
            if p < 0 or r < 0:
                continue
            c = inst.lec_course[l]
            c_days[c].add(p // inst.ppd)
            c_rooms[c].add(r)
            bd.room_capacity += max(0, inst.students[c] - inst.capacity[r])
            for q in inst.course_curricula[c]:
                q_dp[q * inst.P + p] += 1
        for c in range(inst.C):
            if len(c_days[c]) < inst.min_days[c]:
                bd.min_working_days += 5 * (inst.min_days[c] - len(c_days[c]))
            if len(c_rooms[c]) > 1:
                bd.room_stability += len(c_rooms[c]) - 1
        ppd = inst.ppd
        for q in range(inst.Q):
            for d in range(inst.D):
                base = q * inst.P + d * ppd
                for s in range(ppd):
                    occ = q_dp[base + s]
                    if occ > 0 and not (s > 0 and q_dp[base + s - 1] > 0) and not (s + 1 < ppd and q_dp[base + s + 1] > 0):
                        bd.curriculum_compactness += 2 * occ
        return bd

    def count_hard_violations(self) -> int:
        inst = self.inst
        v = 0
        cp, rp, tp, qp = {}, {}, {}, {}
        for l in range(inst.L):
            p, r = self.lec_p[l], self.lec_r[l]
            if p < 0 or p >= inst.P or r < 0 or r >= inst.R:
                v += 1
                continue
            c = inst.lec_course[l]
            if p in inst.unavail[c]:
                v += 1
            for table, key in ((cp, (c, p)), (rp, (r, p)), (tp, (inst.teacher[c], p))):
                table[key] = table.get(key, 0) + 1
                if table[key] > 1:
                    v += 1
            for q in inst.course_curricula[c]:
                qp[q, p] = qp.get((q, p), 0) + 1
                if qp[q, p] > 1:
                    v += 1
        return v

    def room_cost_matrix(self, lecs, distinct=None, room_cnt=None):
        """ov + stability cost for placing each lecture in each room (as in the C++ lambdas)."""
        inst = self.inst
        distinct = self.course_distinct_rooms if distinct is None else distinct
        room_cnt = self.course_room_cnt if room_cnt is None else room_cnt
        cost = []
        for l in lecs:
            c = inst.lec_course[l]
            st, has = inst.students[c], distinct[c] > 0
            base = c * inst.R
            for r in range(inst.R):
                cost.append(max(0, st - inst.capacity[r]) + (1 if has and room_cnt[base + r] == 0 else 0))
        return cost

    def optimize_rooms_for_period(self, p):
        inst = self.inst
        lecs = [l for l in self.room_p_lec[p * inst.R:(p + 1) * inst.R] if l >= 0]
        if not lecs:
            return
        for l in lecs:
            self.unassign(l)
        chosen = hungarian_min_cost(len(lecs), inst.R, self.room_cost_matrix(lecs))
        for l, r in zip(lecs, chosen):
            self.assign(l, p, r)


def assign_all_rooms_hungarian(inst: Instance, lec_periods) -> list:
    by_p = [[] for _ in range(inst.P)]
    for l in range(inst.L):
        if lec_periods[l] >= 0:
            by_p[lec_periods[l]].append(l)
    # std::sort is not stable; a stable sort by decreasing size is the natural Python equivalent
    p_order = sorted(range(inst.P), key=lambda p: -len(by_p[p]))
    lec_rooms = [-1] * inst.L
    c_room_cnt = [0] * (inst.C * inst.R)
    c_distinct = [0] * inst.C
    helper = UD2DeltaState.__new__(UD2DeltaState)
    helper.inst = inst
    for p in p_order:
        lecs = by_p[p]
        if not lecs:
            continue
        chosen = hungarian_min_cost(len(lecs), inst.R, helper.room_cost_matrix(lecs, c_distinct, c_room_cnt))
        for l, r in zip(lecs, chosen):
            c = inst.lec_course[l]
            lec_rooms[l] = r
            if c_room_cnt[c * inst.R + r] == 0:
                c_distinct[c] += 1
            c_room_cnt[c * inst.R + r] += 1
    return lec_rooms


def lecture_adjacency(inst: Instance) -> list:
    adj = [[] for _ in range(inst.L)]
    for i in range(inst.L):
        ci = inst.conflict[inst.lec_course[i]]
        for j in range(i + 1, inst.L):
            if inst.lec_course[j] in ci:
                adj[i].append(j)
                adj[j].append(i)
    return adj


def construct_initial_periods(inst: Instance, rng, time_limit_sec: float):
    """MRV + FC with randomised restarts; returns the period list or None (as the C++ version)."""
    t0 = time.perf_counter()
    elapsed = lambda: time.perf_counter() - t0  # noqa: E731
    L, P = inst.L, inst.P
    lec_adj = lecture_adjacency(inst)
    attempt = 0
    while elapsed() < time_limit_sec:
        dom = [inst.avail_mask[inst.lec_course[l]] for l in range(L)]
        assign = [-1] * L
        p_cnt = [0] * P
        unassigned = [True] * L
        state = {"remaining": L, "bt": 0, "timed_out": False}
        bt_budget = 5000 * (attempt + 1)

        def dfs():
            if state["remaining"] == 0:
                return True
            if state["bt"] > bt_budget or elapsed() >= time_limit_sec:
                state["timed_out"] = True
                return False
            best_v, best_sz, best_deg = -1, 10000, -1
            for v in range(L):
                if not unassigned[v]:
                    continue
                sz = dom[v].bit_count()
                if sz == 0:
                    return False
                if sz < best_sz:
                    best_sz, best_v, best_deg = sz, v, -1
                elif sz == best_sz:
                    if best_deg < 0:
                        best_deg = sum(unassigned[u] for u in lec_adj[best_v])
                    d = sum(unassigned[u] for u in lec_adj[v])
                    if d > best_deg:
                        best_deg, best_v = d, v
            c, ord_ = inst.lec_course[best_v], inst.lec_order[best_v]
            lo_p, hi_p = 0, P - 1
            if ord_ > 0 and assign[inst.course_lectures[c][ord_ - 1]] >= 0:
                lo_p = assign[inst.course_lectures[c][ord_ - 1]] + 1
            if ord_ + 1 < inst.num_lectures[c] and assign[inst.course_lectures[c][ord_ + 1]] >= 0:
                hi_p = assign[inst.course_lectures[c][ord_ + 1]] - 1
            mask = dom[best_v]
            vals = [p for p in range(lo_p, hi_p + 1) if (mask >> p) & 1]
            if attempt > 0:
                rng.shuffle(vals)
            else:
                vals.sort(key=lambda p: p_cnt[p])
            unassigned[best_v] = False
            state["remaining"] -= 1
            for p in vals:
                assign[best_v] = p
                p_cnt[p] += 1
                saved = []
                ok = True
                bit = ~(1 << p)
                for u in lec_adj[best_v]:
                    if unassigned[u] and (dom[u] >> p) & 1:
                        saved.append((u, dom[u]))
                        dom[u] &= bit
                        if dom[u] == 0:
                            ok = False
                            break
                if ok and p_cnt[p] == inst.R:
                    for u in range(L):
                        if unassigned[u] and (dom[u] >> p) & 1:
                            saved.append((u, dom[u]))
                            dom[u] &= bit
                            if dom[u] == 0:
                                ok = False
                                break
                if ok and dfs():
                    return True
                for u, old in reversed(saved):
                    dom[u] = old
                p_cnt[p] -= 1
                assign[best_v] = -1
                if state["timed_out"]:
                    break
            state["remaining"] += 1
            unassigned[best_v] = True
            state["bt"] += 1
            return False

        if dfs():
            return assign
        attempt += 1
    return None


def parse_cli(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--time-limit", type=float, default=60.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--out-sol", default="")
    ap.add_argument("--out-meta", default="")
    ap.add_argument("--heuristic", default="dom_wdeg")
    ap.add_argument("--stop-first", action="store_true")
    return ap.parse_args(argv)


def write_sol_file(path, inst: Instance, lec_p, lec_r):
    if not path:
        return
    fp = Path(path)
    fp.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for l in range(inst.L):
        p, r = lec_p[l], lec_r[l]
        if p < 0 or r < 0:
            continue
        lines.append(f"{inst.course_id[inst.lec_course[l]]} {inst.room_id[r]} {p // inst.ppd} {p % inst.ppd}\n")
    fp.write_text("".join(lines))


def write_meta_json(path, solver, instance_name, seed, threads, status, feasible, hard_violations,
                    soft_cost, has_cost, bd: SoftBreakdown, elapsed_seconds, model_build_seconds,
                    first_feasible_seconds, has_ttff, nodes_or_iters, backtracks, restarts, history):
    if not path:
        return
    fp = Path(path)
    fp.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "solver": solver, "instance": instance_name, "seed": seed, "threads": threads, "status": status,
        "feasible": bool(feasible), "hard_violations": hard_violations,
        "soft_cost": soft_cost if has_cost else None,
        "soft_breakdown": ({"room_capacity": bd.room_capacity, "min_working_days": bd.min_working_days,
                            "curriculum_compactness": bd.curriculum_compactness,
                            "room_stability": bd.room_stability} if has_cost else None),
        "best_bound": None, "mip_gap": None,
        "elapsed_seconds": round(elapsed_seconds, 6), "model_build_seconds": round(model_build_seconds, 6),
        "first_feasible_seconds": round(first_feasible_seconds, 6) if has_ttff else None,
        "nodes_or_iters": nodes_or_iters, "backtracks": backtracks, "restarts": restarts,
        "history": [[round(t, 6), c] for t, c in history],
    }
    fp.write_text(json.dumps(meta, indent=2))
