"""Compiled instance and incremental partial schedule used by every LNS component.

Variables and values
--------------------
A *variable* ``i`` is either one session (the usual case) or an *option group*: a
(course, student group) that offers several alternative classes ("sections", e.g. a
lecture plus its lab). A *value* ``k`` of variable ``i`` is a *placement*
``inst.values[i][k]``: a tuple of ``(member, Slot)`` pairs, one per session that the
value schedules. A single session's placement has one pair; an option group's placement
chooses one section and places every session of it. Sessions of unchosen sections are
simply not scheduled. ``inst.slot(i, k)`` is the first pair's slot (an anchor used by the
neighbourhood operators).

``State`` keeps occupancy maps for the overlap constraints and per-component cost
bookkeeping so that inserting or removing one variable costs time proportional to the
components it touches, not to the whole schedule.

Cost is split in two accumulators:
- ``mono``: parts that can only grow when sessions are added (local slot costs,
  school days, teacher days, room changes, CB-CTT room stability). On a partial
  schedule it is a valid lower bound of any completion; the exact solver uses it.
- ``non``: parts that may shrink when sessions are added (idle periods, isolated
  lectures, CB-CTT minimum working days, penalty for exceeding the idle-period cap).

Sets of strings are never iterated (their order depends on PYTHONHASHSEED), so a run
is reproducible from its seed.
"""
from __future__ import annotations


from ..core import Problem, build_domains, option_groups
from .constraints import Constraints, filtered_domain, is_preferred_room, student_groups

ALL_WEEKS = -1          # bit mask meaning "every week"


def _dedup(items):
    return list(dict.fromkeys(items))


class Instance:
    def __init__(self, problem: Problem, cons: Constraints):
        self.problem, self.cons = problem, cons
        self.ud2 = problem.formulation == 'ud2'
        # ---------------------------------------------------------- members (sessions)
        self.members = list(problem.sessions)
        self.member_ids = [s.session_id for s in self.members]
        base = build_domains(problem, self.members)
        self.member_base_size = [len(v) for v in base]
        member_values = [filtered_domain(problem, cons, s, values) for s, values in zip(self.members, base)]
        self.member_values = member_values
        self.mdur = [s.duration for s in self.members]
        self.mmask = [sum(1 << w for w in s.weeks) if s.weeks else ALL_WEEKS for s in self.members]
        self.mteacher = [s.teacher_id for s in self.members]
        self.mcourse = [s.course_id for s in self.members]
        self.mgroups = [student_groups(problem, s) for s in self.members]
        self.mkeys = [(('t', s.teacher_id), ('g', s.group_id)) + tuple(('c', c) for c in s.curriculum_ids)
                      for s in self.members]
        weights = problem.weights
        self.w_late = 0.0 if self.ud2 else weights.get('late_periods', 1.0)
        self.w_pref = 0.0 if self.ud2 else weights.get('preference_penalty', 1.0)
        self.w_gaps = 0.0 if self.ud2 else weights.get('student_gaps', 1.0)
        late = problem.late_periods
        capacity = {r.room_id: r.capacity for r in problem.rooms}
        mlocal = []
        for s, values in zip(self.members, member_values):
            row = {}
            for slot in values:
                periods = range(slot.period, slot.period + s.duration)
                cost = 0.0
                if self.ud2:
                    cost += max(0, s.size - capacity[slot.room_id])
                else:
                    cost += self.w_late * sum((p > problem.periods_per_day - 2) if late is None else (p in late)
                                              for p in periods)
                    cost += self.w_pref * sum(problem.preferences.get((s.teacher_id, slot.day, p), 0) for p in periods)
                cost += cons.w_early * sum(p <= cons.early_until for p in periods)
                if cons.preferred_rooms and not is_preferred_room(cons, slot.room_id):
                    cost += cons.w_preferred_rooms
                row[slot] = cost
            mlocal.append(row)
        # ---------------------------------------------------------- variables
        index = {sid: m for m, sid in enumerate(self.member_ids)}
        groups = option_groups(problem)
        grouped = {}
        for key, sections in groups.items():
            for ids in sections.values():
                for sid in ids:
                    grouped[sid] = key
        self.var_members, self.values, self.ids, self.option = [], [], [], []
        self.sections = []  # per variable: section code of each value ('' for single sessions)
        seen = set()
        for m, s in enumerate(self.members):
            key = grouped.get(s.session_id)
            if key is None:
                self.var_members.append([m])
                self.values.append([((m, slot),) for slot in member_values[m]])
                self.ids.append(s.session_id)
                self.option.append(None)
                self.sections.append([''] * len(member_values[m]))
            elif key not in seen:
                seen.add(key)
                values, labels, members = [], [], []
                for section in sorted(groups[key]):
                    ms = [index[sid] for sid in groups[key][section]]
                    members += ms
                    for combo in self._section_placements(ms, member_values, key, section):
                        values.append(combo)
                        labels.append(section)
                self.var_members.append(members)
                self.values.append(values)
                self.ids.append(f'{key[0]}/{key[1]}')
                self.option.append(key)
                self.sections.append(labels)
        self.n = len(self.values)
        self.mvar = [0] * len(self.members)
        for i, ms in enumerate(self.var_members):
            for m in ms:
                self.mvar[m] = i
        self.index = {vid: i for i, vid in enumerate(self.ids)}
        self.local = [[sum(mlocal[m][slot] for m, slot in placement) for placement in values] for values in self.values]
        # variable-level summaries used by the neighbourhood operators and explanations
        self.teacher = [self.mteacher[ms[0]] for ms in self.var_members]
        self.course = [self.mcourse[ms[0]] for ms in self.var_members]
        self.groups = [tuple(_dedup(g for m in ms for g in self.mgroups[m])) for ms in self.var_members]
        self.keys = [tuple(_dedup(k for m in ms for k in self.mkeys[m])) for ms in self.var_members]
        self.sessions = [self.members[ms[0]] for ms in self.var_members]
        self.base_size = [min(self.member_base_size[m] for m in ms) for ms in self.var_members]
        scale = max([1.0, self.w_late, self.w_pref, self.w_gaps, cons.w_days, cons.w_room_changes,
                     cons.w_early, cons.w_teacher_days, cons.w_preferred_rooms, 5.0])
        # Exceeding the idle-period cap is a hard constraint; the search may pass through
        # such states but pays more than any soft trade-off could gain.
        self.gap_penalty = 100.0 * scale * max(1, problem.periods_per_day)
        self.min_days = dict(problem.min_working_days) if self.ud2 else {}
        # Variables sharing a conflict key or a student group (used by related removal).
        by_key = {}
        for i, keys in enumerate(self.keys):
            for key in keys:
                by_key.setdefault(key, []).append(i)
        self.neighbors = []
        for i, keys in enumerate(self.keys):
            seen_j = {}
            for key in keys:
                for j in by_key[key]:
                    if j != i:
                        seen_j[j] = None
            self.neighbors.append(list(seen_j))
        self.movable = [i for i in range(self.n) if len(self.values[i]) > 1]

    def _clash(self, m, a, n, b):
        """Two members of one class placed at ``a`` and ``b`` would overlap on a shared resource."""
        if a.day != b.day or not (self.mmask[m] & self.mmask[n]):
            return False
        if not (a.period < b.period + self.mdur[n] and b.period < a.period + self.mdur[m]):
            return False
        return a.room_id == b.room_id or bool(set(self.mkeys[m]) & set(self.mkeys[n]))

    def _section_placements(self, ms, member_values, key, section):
        """Every internally consistent placement of one class (all its sessions), with no cap on the count.

        Depth-first over the class's sessions: a partial placement whose sessions already clash is dropped at once,
        so clashing combinations are never expanded."""
        out, chosen = [], []

        def extend(depth):
            if depth == len(ms):
                out.append(tuple(chosen))
                return
            m = ms[depth]
            for slot in member_values[m]:
                if any(self._clash(n, b, m, slot) for n, b in chosen):
                    continue
                chosen.append((m, slot))
                extend(depth + 1)
                chosen.pop()

        extend(0)
        return out

    def slot(self, i, k):
        return self.values[i][k][0][1]


class State:
    def __init__(self, inst: Instance):
        self.inst = inst
        self.assign = [-1] * inst.n
        self.room_occ = {}  # (room, day, period) -> [member]
        self.key_occ = {}   # (key, day, period) -> [member]
        self.gd = {}        # (group, day) -> [(start, duration, room, member)]
        self.gdays = {}     # group -> {day: count}
        self.tdays = {}     # teacher -> {day: count}
        self.crooms = {}    # course -> {room: count}       (CB-CTT)
        self.cdays = {}     # course -> {day: count}        (CB-CTT)
        self.mono = 0.0
        # CB-CTT: an empty schedule misses every course's minimum working days.
        self.non = 5.0 * sum(inst.min_days.values()) if inst.ud2 else 0.0
        self.viol = 0       # group-days over the idle-period cap
        self.count = 0

    # ------------------------------------------------------------ queries
    @property
    def cost(self):
        return self.mono + self.non

    def complete(self):
        return self.count == self.inst.n

    def unassigned(self):
        return [i for i, k in enumerate(self.assign) if k < 0]

    def key(self):
        return tuple(self.assign)

    def assignment(self):
        inst = self.inst
        return {inst.member_ids[m]: slot for i, k in enumerate(self.assign) if k >= 0
                for m, slot in inst.values[i][k]}

    def _clashes(self, i, k, first_only):
        """Members already placed that overlap value ``k`` of ``i`` (the first one if ``first_only``)."""
        inst = self.inst
        mmask = inst.mmask
        room_occ, key_occ = self.room_occ, self.key_occ
        found = {}
        for m, slot in inst.values[i][k]:
            mask = mmask[m]
            day, room = slot.day, slot.room_id
            keys = inst.mkeys[m]
            for p in range(slot.period, slot.period + inst.mdur[m]):
                for n in room_occ.get((room, day, p), ()):
                    if mmask[n] & mask:
                        if first_only:
                            return [n]
                        found[n] = None
                for key in keys:
                    for n in key_occ.get((key, day, p), ()):
                        if mmask[n] & mask:
                            if first_only:
                                return [n]
                            found[n] = None
        return list(found)

    def conflicts(self, i, k):
        """Assigned variables that overlap ``i`` at value ``k`` on a room, teacher or group."""
        mvar = self.inst.mvar
        return list(dict.fromkeys(mvar[n] for n in self._clashes(i, k, False)))

    def feasible(self, i, k):
        if self._clashes(i, k, True):
            return False
        inst = self.inst
        cons = inst.cons
        if cons.max_periods_per_day is None and cons.max_days is None:
            return True
        placement = inst.values[i][k]
        for g in inst.groups[i]:
            mine = [(slot.day, slot.period, inst.mdur[m]) for m, slot in placement if g in inst.mgroups[m]]
            if not mine:
                continue
            if cons.max_days is not None:
                used = self.gdays.get(g, {})
                new = {day for day, _, _ in mine if day not in used}
                if new and len(used) + len(new) > cons.max_days:
                    return False
            if cons.max_periods_per_day is not None:
                for day in _dedup(day for day, _, _ in mine):
                    occupied = set()
                    for d, start, duration in mine:
                        if d == day:
                            occupied.update(range(start, start + duration))
                    for start, duration, _, _ in self.gd.get((g, day), ()):
                        occupied.update(range(start, start + duration))
                    if len(occupied) > cons.max_periods_per_day:
                        return False
        return True

    def feasible_values(self, i):
        return [k for k in range(len(self.inst.values[i])) if self.feasible(i, k)]

    # ------------------------------------------------------------ component costs
    def _items_cost(self, items):
        """(mono, non, viol) of one (group, day) component given its members."""
        if not items:
            return 0.0, 0.0, 0
        inst = self.inst
        occupied = set()
        for start, duration, _, _ in items:
            occupied.update(range(start, start + duration))
        items = sorted(items)
        changes = sum(a[2] != b[2] for a, b in zip(items, items[1:]))
        gaps = max(occupied) - min(occupied) + 1 - len(occupied)
        mono = inst.cons.w_room_changes * changes
        if inst.ud2:
            non = 2.0 * sum(1 for p in occupied if p - 1 not in occupied and p + 1 not in occupied)
        else:
            non = inst.w_gaps * gaps
        viol = 0
        cap = inst.cons.max_gaps_per_day
        if cap is not None and gaps > cap:
            viol = 1
            non += inst.gap_penalty * (gaps - cap)
        return mono, non, viol

    def _touched(self, i, k):
        """Components a placement touches: (group, day) pairs, groups, teachers, courses."""
        inst = self.inst
        gd, groups, teachers, courses = {}, {}, {}, {}
        for m, slot in inst.values[i][k]:
            for g in inst.mgroups[m]:
                gd[(g, slot.day)] = None
                groups[g] = None
            teachers[inst.mteacher[m]] = None
            courses[inst.mcourse[m]] = None
        return list(gd), list(groups), list(teachers), list(courses)

    def _affected(self, touched):
        inst = self.inst
        cons = inst.cons
        gd, groups, teachers, courses = touched
        mono = non = 0.0
        viol = 0
        for key in gd:
            m_, n_, v = self._items_cost(self.gd.get(key, ()))
            mono += m_
            non += n_
            viol += v
        if cons.w_days:
            mono += cons.w_days * sum(len(self.gdays.get(g, ())) for g in groups)
        if cons.w_teacher_days:
            mono += cons.w_teacher_days * sum(len(self.tdays.get(t, ())) for t in teachers)
        if inst.ud2:
            for c in courses:
                mono += max(0, len(self.crooms.get(c, ())) - 1)
                non += 5.0 * max(0, inst.min_days.get(c, 0) - len(self.cdays.get(c, ())))
        return mono, non, viol

    # ------------------------------------------------------------ mutation
    @staticmethod
    def _bump(table, key, sub, step):
        inner = table.setdefault(key, {})
        value = inner.get(sub, 0) + step
        if value:
            inner[sub] = value
        else:
            del inner[sub]

    def _apply(self, i, k, step):
        inst = self.inst
        for m, slot in inst.values[i][k]:
            day = slot.day
            entry = m
            item = (slot.period, inst.mdur[m], slot.room_id, m)
            cells = range(slot.period, slot.period + inst.mdur[m])
            if step > 0:
                for p in cells:
                    self.room_occ.setdefault((slot.room_id, day, p), []).append(entry)
                    for key in inst.mkeys[m]:
                        self.key_occ.setdefault((key, day, p), []).append(entry)
                for g in inst.mgroups[m]:
                    self.gd.setdefault((g, day), []).append(item)
            else:
                for p in cells:
                    self.room_occ[(slot.room_id, day, p)].remove(entry)
                    for key in inst.mkeys[m]:
                        self.key_occ[(key, day, p)].remove(entry)
                for g in inst.mgroups[m]:
                    self.gd[(g, day)].remove(item)
            for g in inst.mgroups[m]:
                self._bump(self.gdays, g, day, step)
            self._bump(self.tdays, inst.mteacher[m], day, step)
            if inst.ud2:
                self._bump(self.crooms, inst.mcourse[m], slot.room_id, step)
                self._bump(self.cdays, inst.mcourse[m], day, step)

    def insert(self, i, k):
        """Assign ``i`` to value ``k`` (caller checked feasibility); return the cost delta."""
        touched = self._touched(i, k)
        m0, n0, v0 = self._affected(touched)
        self.assign[i] = k
        self._apply(i, k, +1)
        m1, n1, v1 = self._affected(touched)
        local = self.inst.local[i][k]
        self.mono += m1 - m0 + local
        self.non += n1 - n0
        self.viol += v1 - v0
        self.count += 1
        return (m1 - m0 + local) + (n1 - n0)

    def remove(self, i):
        k = self.assign[i]
        touched = self._touched(i, k)
        m0, n0, v0 = self._affected(touched)
        self._apply(i, k, -1)
        self.assign[i] = -1
        m1, n1, v1 = self._affected(touched)
        local = self.inst.local[i][k]
        self.mono += m1 - m0 - local
        self.non += n1 - n0
        self.viol += v1 - v0
        self.count -= 1
        return (m1 - m0 - local) + (n1 - n0)

    def delta(self, i, k):
        """Cost change of inserting unassigned ``i`` at ``k``, computed without mutating."""
        inst = self.inst
        cons = inst.cons
        placement = inst.values[i][k]
        change = inst.local[i][k]
        if len(placement) == 1:  # fast path: one session (the common case)
            m, slot = placement[0]
            day = slot.day
            item = (slot.period, inst.mdur[m], slot.room_id, m)
            for g in inst.mgroups[m]:
                items = list(self.gd.get((g, day), ()))
                m0, n0, _ = self._items_cost(items)
                items.append(item)
                m1, n1, _ = self._items_cost(items)
                change += m1 - m0 + n1 - n0
                if cons.w_days and day not in self.gdays.get(g, ()):
                    change += cons.w_days
            if cons.w_teacher_days and day not in self.tdays.get(inst.mteacher[m], ()):
                change += cons.w_teacher_days
            if inst.ud2:
                c = inst.mcourse[m]
                rooms = self.crooms.get(c, {})
                if slot.room_id not in rooms and rooms:
                    change += 1.0
                days = self.cdays.get(c, {})
                if day not in days and len(days) < inst.min_days.get(c, 0):
                    change -= 5.0
            return change
        extra, new_days, new_tdays, new_rooms, new_cdays = {}, {}, {}, {}, {}
        for m, slot in placement:
            item = (slot.period, inst.mdur[m], slot.room_id, m)
            for g in inst.mgroups[m]:
                extra.setdefault((g, slot.day), []).append(item)
                new_days.setdefault(g, {})[slot.day] = None
            new_tdays.setdefault(inst.mteacher[m], {})[slot.day] = None
            new_rooms.setdefault(inst.mcourse[m], {})[slot.room_id] = None
            new_cdays.setdefault(inst.mcourse[m], {})[slot.day] = None
        for key, items in extra.items():
            before = list(self.gd.get(key, ()))
            m0, n0, _ = self._items_cost(before)
            m1, n1, _ = self._items_cost(before + items)
            change += m1 - m0 + n1 - n0
        if cons.w_days:
            for g, days in new_days.items():
                used = self.gdays.get(g, {})
                change += cons.w_days * sum(d not in used for d in days)
        if cons.w_teacher_days:
            for t, days in new_tdays.items():
                used = self.tdays.get(t, {})
                change += cons.w_teacher_days * sum(d not in used for d in days)
        if inst.ud2:
            for c, rooms in new_rooms.items():
                old = self.crooms.get(c, {})
                union = len(old) + sum(r not in old for r in rooms)
                change += max(0, union - 1) - max(0, len(old) - 1)
            for c, days in new_cdays.items():
                old = self.cdays.get(c, {})
                need = inst.min_days.get(c, 0)
                union = len(old) + sum(d not in old for d in days)
                change += 5.0 * (max(0, need - union) - max(0, need - len(old)))
        return change

    def load(self, assign):
        for i, k in enumerate(assign):
            if k >= 0:
                self.insert(i, k)
        return self

    def copy(self):
        return State(self.inst).load(self.assign)

    def recompute(self):
        """Rebuild from scratch (removes floating-point drift of long runs)."""
        fresh = State(self.inst).load(self.assign)
        self.__dict__.update(fresh.__dict__)
        return self
