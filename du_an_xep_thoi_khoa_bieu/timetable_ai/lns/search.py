"""Adaptive Large Neighbourhood Search (ALNS) over complete feasible schedules.

Pipeline of one run (seeded ``random.Random``):

1. ``construct``: greedy MRV with a short chronological backtracking budget; if the
   budget runs out, a bounded min-conflicts phase ejects blocking sessions.
2. Loop until the time or iteration limit:
   - pick a destroy operator (random / related / day / worst) and a repair operator
     (greedy / regret-3 / bounded DFS for small neighbourhoods) by roulette wheel on
     adaptive weights (Ropke & Pisinger 2006 scores 33 / 9 / 13, reaction 0.2);
   - accept the repaired schedule by simulated annealing; a failed repair is undone;
   - every accepted feasible schedule is offered to the diverse top-K pool;
   - after ``restart_after`` iterations without a new best, restart from a pool
     member (or a fresh construction) with a large random destroy.

Only complete schedules that satisfy every hard constraint enter the pool.
"""
from __future__ import annotations

import math
import random
import time

from .state import State

DESTROYS = ('random', 'related', 'day', 'worst')
REPAIRS = ('greedy', 'regret', 'dfs')
SIGMA_BEST, SIGMA_BETTER, SIGMA_ACCEPTED = 33.0, 9.0, 13.0
REACTION = 0.2
SEGMENT = 50
CANDIDATE_CAP = 160   # values evaluated per session and step on very large domains
MRV_FULL = 200        # construction scores every pending session while at most this many remain
MRV_TIGHT = 16        # above that: the pending sessions with the smallest static domains ...
MRV_SAMPLE = 32       # ... plus this many random pending sessions
CONSTRUCT_SHARE = 0.2  # share of the remaining time the backtracking part of construction may use


class Clock:
    def __init__(self, time_limit, max_iterations, should_stop=None):
        self.start = time.perf_counter()
        self.deadline = self.start + time_limit if time_limit is not None else None
        self.max_iterations = max_iterations
        self.should_stop = should_stop

    def elapsed(self):
        return time.perf_counter() - self.start

    def expired(self, iteration=None):
        if iteration is not None and self.max_iterations is not None and iteration >= self.max_iterations:
            return True
        if self.deadline is not None and time.perf_counter() >= self.deadline:
            return True
        return bool(self.should_stop and self.should_stop())

    def progress(self, iteration):
        parts = []
        if self.deadline is not None:
            parts.append(self.elapsed() / max(1e-9, self.deadline - self.start))
        if self.max_iterations:
            parts.append(iteration / self.max_iterations)
        return min(1.0, max(parts)) if parts else 0.0


# ---------------------------------------------------------------- pool

class Pool:
    """Top-K feasible schedules, distinct and at least ``min_distance`` sessions apart."""

    def __init__(self, size, min_distance):
        self.size = max(1, size)
        self.min_distance = max(1, min_distance)
        self.items = []  # (cost, assign tuple), sorted by cost
        self.offered = self.rejected_similar = 0

    @staticmethod
    def distance(a, b):
        return sum(x != y for x, y in zip(a, b))

    def offer(self, cost, assign):
        self.offered += 1
        if len(self.items) >= self.size and cost >= self.items[-1][0]:
            return False
        close = [item for item in self.items if self.distance(item[1], assign) < self.min_distance]
        if any(item[0] <= cost + 1e-9 for item in close):
            self.rejected_similar += 1
            return False
        for item in close:
            self.items.remove(item)
        self.items.append((cost, tuple(assign)))
        self.items.sort(key=lambda item: (item[0], item[1]))
        del self.items[self.size:]
        return True

    def merge(self, other):
        for cost, assign in other.items:
            self.offer(cost, assign)


# ---------------------------------------------------------------- construction

def _ordered_values(state, i, rng, limit=None, presample=False):
    """Feasible values of ``i`` sorted by insertion cost (random tie-break).

    With ``presample`` (construction only) a domain larger than ``limit`` is sampled before the feasibility
    check; the full scan runs only when the sample holds no feasible value, so the cost stays near ``limit``."""
    domain = len(state.inst.values[i])
    values = None
    if presample and limit and domain > limit:
        values = [k for k in rng.sample(range(domain), limit) if state.feasible(i, k)]
    if not values:
        values = state.feasible_values(i)
        if limit and len(values) > limit:
            values = rng.sample(values, limit)
    scored = [(state.delta(i, k), rng.random(), k) for k in values]
    scored.sort()
    return [k for _, _, k in scored]


def _mrv_candidates(inst, pending, rng):
    """Variables MRV scores this step: all of them on small instances; otherwise the pending ones with the
    smallest static domains (the risky ones, e.g. a class that fits one room) plus a random sample.
    Scoring every pending variable costs |pending| x |domain| feasibility checks per placed session,
    which made the first schedule of a ~570-session, 6x12x61-slot instance take minutes."""
    if len(pending) <= MRV_FULL:
        return pending
    tight = sorted(pending, key=lambda j: (len(inst.values[j]), j))[:MRV_TIGHT]
    chosen = set(tight)
    rest = [j for j in pending if j not in chosen]
    return tight + rng.sample(rest, min(MRV_SAMPLE, len(rest)))


def _mrv_pick(state, pending, rng):
    """Pending variable with the fewest feasible values; counting stops once it cannot win."""
    inst = state.inst
    best, best_key = None, None
    for i in _mrv_candidates(inst, pending, rng):
        cap = best_key[0] if best_key is not None else None
        count = 0
        for k in range(len(inst.values[i])):
            if state.feasible(i, k):
                count += 1
                if cap is not None and count > cap:
                    break
        key = (count, -len(inst.neighbors[i]), rng.random())
        if best_key is None or key < best_key:
            best, best_key = i, key
            if count == 0:
                break
    return best, best_key[0]


def construct(state, rng, clock, node_budget=None, stats=None):
    """Complete ``state`` (which may hold pinned sessions). Returns True when complete.

    Short MRV backtracking first. When it runs out of nodes or of its share of the time it stops *without*
    undoing the current path, so min-conflicts continues from that partial schedule with the remaining time
    instead of starting from an empty one."""
    inst = state.inst
    pending = state.unassigned()
    node_budget = node_budget if node_budget is not None else 40 * inst.n + 200
    nodes = [0]
    failures = stats.setdefault('failures', {}) if stats is not None else {}
    deadline = None
    if clock.deadline is not None:
        deadline = time.perf_counter() + CONSTRUCT_SHARE * max(0.0, clock.deadline - time.perf_counter())
    halted = [False]

    def out_of_budget():
        if nodes[0] >= node_budget or clock.expired() or (deadline is not None and time.perf_counter() >= deadline):
            halted[0] = True
        return halted[0]

    def dfs(pending):
        if not pending:
            return True
        if out_of_budget():
            return False
        i, count = _mrv_pick(state, pending, rng)
        if count == 0:
            failures[i] = failures.get(i, 0) + 1
            return False
        rest = [j for j in pending if j != i]
        for k in _ordered_values(state, i, rng, CANDIDATE_CAP, presample=True)[:6]:
            nodes[0] += 1
            state.insert(i, k)
            if dfs(rest):
                return True
            if halted[0]:
                return False  # keep the partial path for min-conflicts
            state.remove(i)
            if out_of_budget():
                return False
        return False

    import sys
    sys.setrecursionlimit(max(sys.getrecursionlimit(), inst.n + 500))
    if dfs(pending):
        return True
    return min_conflicts(state, rng, clock, failures)


def min_conflicts(state, rng, clock, failures=None, max_steps=None):
    """Bounded ejection search: place a session at its least-blocked value, evicting blockers."""
    inst = state.inst
    failures = {} if failures is None else failures
    queue = state.unassigned()
    rng.shuffle(queue)
    max_steps = max_steps or 60 * inst.n + 500
    tabu = {}
    for step in range(max_steps):
        if not queue:
            return True
        if clock.expired():
            return False
        # most constrained pending session first
        queue.sort(key=lambda j: (len(inst.values[j]), rng.random()))
        i = queue.pop(0)
        values = list(range(len(inst.values[i])))
        if len(values) > CANDIDATE_CAP:
            values = rng.sample(values, CANDIDATE_CAP)
        options = []
        for k in values:
            blockers = state.conflicts(i, k)
            if any(tabu.get(j, -1) > step for j in blockers):
                continue
            options.append((len(blockers), inst.local[i][k], rng.random(), k, blockers))
        options.sort(key=lambda o: o[:3])
        placed = False
        for _, _, _, k, blockers in options[:8]:
            saved = [(j, state.assign[j]) for j in blockers]
            for j in blockers:
                state.remove(j)
            if state.feasible(i, k):  # also checks the per-group day/period caps
                state.insert(i, k)
                tabu[i] = step + 7
                queue.extend(blockers)
                for j in blockers:
                    failures[j] = failures.get(j, 0) + 1
                placed = True
                break
            for j, kk in saved:
                state.insert(j, kk)
        if not placed:
            failures[i] = failures.get(i, 0) + 1
            queue.append(i)
    return not queue


# ---------------------------------------------------------------- destroy operators

def destroy_random(state, rng, q):
    movable = [i for i in state.inst.movable if state.assign[i] >= 0]
    return rng.sample(movable, min(q, len(movable)))


def destroy_related(state, rng, q):
    inst = state.inst
    movable = [i for i in inst.movable if state.assign[i] >= 0]
    if not movable:
        return []
    seed = rng.choice(movable)
    seed_slot = inst.slot(seed, state.assign[seed])
    seed_groups = set(inst.groups[seed])

    def relatedness(j):
        slot = inst.slot(j, state.assign[j])
        score = 3.0 * bool(seed_groups.intersection(inst.groups[j]))
        score += 2.0 * (inst.teacher[j] == inst.teacher[seed])
        score += 1.5 * (slot.day == seed_slot.day) + (slot.room_id == seed_slot.room_id)
        score += 1.0 * (slot.day == seed_slot.day and abs(slot.period - seed_slot.period) <= 2)
        return score + rng.random()

    ranked = sorted((j for j in movable if j != seed), key=relatedness, reverse=True)
    return [seed] + ranked[:q - 1]


def destroy_day(state, rng, q):
    inst = state.inst
    by_day = {}
    for i in inst.movable:
        if state.assign[i] >= 0:
            for _, slot in inst.values[i][state.assign[i]]:
                bucket = by_day.setdefault(slot.day, [])
                if not bucket or bucket[-1] != i:
                    bucket.append(i)
    if not by_day:
        return []
    days = [d for d in inst.problem.days if d in by_day]
    weights = [len(by_day[d]) for d in days]
    day = rng.choices(days, weights=weights)[0]
    chosen = by_day[day]
    if len(chosen) > q:
        chosen = rng.sample(chosen, q)
    return chosen


def destroy_worst(state, rng, q, p=3.0):
    inst = state.inst
    gains = []
    for i in inst.movable:
        k = state.assign[i]
        if k < 0:
            continue
        gain = -state.remove(i)
        state.insert(i, k)
        gains.append((gain, rng.random(), i))
    gains.sort(reverse=True)
    chosen = []
    pool = [i for _, _, i in gains]
    while pool and len(chosen) < q:
        index = int(len(pool) * rng.random() ** p)
        chosen.append(pool.pop(index))
    return chosen


DESTROY_FN = {'random': destroy_random, 'related': destroy_related, 'day': destroy_day, 'worst': destroy_worst}


# ---------------------------------------------------------------- repair operators

def repair_greedy(state, rng, removed, clock):
    pending = list(removed)
    while pending:
        if clock.expired():
            return False
        i, count = _mrv_pick(state, pending, rng)
        if count == 0:
            return False
        values = _ordered_values(state, i, rng, CANDIDATE_CAP)
        # mild randomisation keeps different repairs of the same neighbourhood apart
        k = values[0] if len(values) == 1 or rng.random() < 0.85 else values[1]
        state.insert(i, k)
        pending.remove(i)
    return True


def repair_regret(state, rng, removed, clock, depth=3):
    pending = list(removed)
    while pending:
        if clock.expired():
            return False
        best = None
        for i in pending:
            values = state.feasible_values(i)
            if not values:
                return False
            if len(values) > CANDIDATE_CAP:
                values = rng.sample(values, CANDIDATE_CAP)
            costs = sorted((state.delta(i, k), k) for k in values)
            regret = sum(costs[min(j, len(costs) - 1)][0] - costs[0][0] if j < len(costs) else 1e6
                         for j in range(1, depth))
            key = (regret, -len(values), rng.random())
            if best is None or key > best[0]:
                best = (key, i, costs[0][1])
        _, i, k = best
        state.insert(i, k)
        pending.remove(i)
    return True


def repair_dfs(state, rng, removed, clock, width=6, node_limit=4000):
    """Bounded branch-and-bound re-insertion; falls back to greedy on large neighbourhoods."""
    if len(removed) > 6:
        return repair_greedy(state, rng, removed, clock)
    best = [math.inf, None]
    nodes = [0]
    order = sorted(removed, key=lambda i: (len(state.feasible_values(i)), rng.random()))

    def dfs(index):
        if nodes[0] >= node_limit or clock.expired():
            return
        if index == len(order):
            if state.cost < best[0] - 1e-9:
                best[0], best[1] = state.cost, [state.assign[i] for i in order]
            return
        i = order[index]
        for k in _ordered_values(state, i, rng, CANDIDATE_CAP)[:width]:
            nodes[0] += 1
            state.insert(i, k)
            if state.mono < best[0] - 1e-9:   # mono part is a lower bound of the completion
                dfs(index + 1)
            state.remove(i)

    dfs(0)
    if best[1] is None:
        return repair_greedy(state, rng, removed, clock)
    for i, k in zip(order, best[1]):
        state.insert(i, k)
    return True


REPAIR_FN = {'greedy': repair_greedy, 'regret': repair_regret, 'dfs': repair_dfs}


# ---------------------------------------------------------------- ALNS run

class Adaptive:
    def __init__(self, names, rng):
        self.names = list(names)
        self.rng = rng
        self.weights = {n: 1.0 for n in self.names}
        self.scores = {n: 0.0 for n in self.names}
        self.uses = {n: 0 for n in self.names}
        self.total_uses = {n: 0 for n in self.names}

    def pick(self):
        return self.rng.choices(self.names, weights=[self.weights[n] for n in self.names])[0]

    def reward(self, name, value):
        self.scores[name] += value
        self.uses[name] += 1
        self.total_uses[name] += 1

    def update(self):
        for n in self.names:
            if self.uses[n]:
                self.weights[n] = max(0.05, (1 - REACTION) * self.weights[n]
                                      + REACTION * self.scores[n] / self.uses[n])
            self.scores[n], self.uses[n] = 0.0, 0


def _pinned_start(inst):
    state = State(inst)
    for i in range(inst.n):
        if len(inst.values[i]) == 1 and state.feasible(i, 0):
            state.insert(i, 0)
    return state


def run(inst, rng, clock, pool, options, stats):
    """One seeded ALNS run feeding ``pool``. Returns the best feasible state or None."""
    state = _pinned_start(inst)
    if not construct(state, rng, clock, stats=stats):
        return None
    stats['time_to_first'] = stats.get('time_to_first') or round(clock.elapsed(), 4)
    feasible = lambda s: s.complete() and s.viol == 0  # noqa: E731
    best = state.copy() if feasible(state) else None
    if best is not None:
        pool.offer(best.cost, best.key())
    current_cost = state.cost
    destroys, repairs = Adaptive(DESTROYS, rng), Adaptive(REPAIRS, rng)
    movable = len(inst.movable)
    if movable == 0:
        return best
    low = max(1, int(options.destroy_min * movable))
    high = max(low, min(movable, int(math.ceil(options.destroy_max * movable)), 60))
    t0 = max(1e-3, 0.05 * max(current_cost, 1.0) / math.log(2))
    restart_after = options.restart_after or max(150, 15 * inst.n)
    iteration = since_best = 0
    best_cost = best.cost if best is not None else math.inf
    while not clock.expired(stats['iterations']):
        if len(pool.items) >= pool.size and pool.items[-1][0] <= 1e-9:
            break  # every kept schedule already reaches the lower bound 0 of the objective
        iteration += 1
        stats['iterations'] += 1
        since_best += 1
        if since_best > restart_after:
            stats['restarts'] += 1
            since_best = 0
            source = rng.choice(pool.items)[1] if pool.items and rng.random() < 0.7 else (best.key() if best else None)
            if source is not None:
                state = State(inst).load(source)
                kick = destroy_random(state, rng, max(1, movable // 2))
                saved = [(i, state.assign[i]) for i in kick]
                for i in kick:
                    state.remove(i)
                if not repair_greedy(state, rng, kick, clock):
                    _restore_all(state, kick, saved)
                current_cost = state.cost
        temperature = t0 * (0.001 ** clock.progress(stats['iterations']))
        d_name, r_name = destroys.pick(), repairs.pick()
        q = rng.randint(low, high)
        removed = DESTROY_FN[d_name](state, rng, q)
        if not removed:
            break
        saved = [(i, state.assign[i]) for i in removed]
        for i in removed:
            state.remove(i)
        ok = REPAIR_FN[r_name](state, rng, removed, clock)
        if not ok or not state.complete():
            _restore_all(state, removed, saved)
            destroys.reward(d_name, 0.0)
            repairs.reward(r_name, 0.0)
            stats['failed_repairs'] += 1
        else:
            new_cost = state.cost
            delta = new_cost - current_cost
            reward = 0.0
            if feasible(state) and new_cost < best_cost - 1e-9:
                best, best_cost = state.copy(), new_cost
                since_best = 0
                reward = SIGMA_BEST
                stats['improvements'] += 1
                if stats['trace'] is not None and len(stats['trace']) < 200:
                    stats['trace'].append((round(clock.elapsed(), 3), stats['iterations'], round(new_cost, 4)))
            elif delta < -1e-9:
                reward = SIGMA_BETTER
            if delta <= 1e-9 or rng.random() < math.exp(-delta / max(temperature, 1e-12)):
                current_cost = new_cost
                reward = reward or SIGMA_ACCEPTED
                if feasible(state):
                    pool.offer(new_cost, state.key())
            else:
                _restore_all(state, removed, saved)
            destroys.reward(d_name, reward)
            repairs.reward(r_name, reward)
        if iteration % SEGMENT == 0:
            destroys.update()
            repairs.update()
            state.recompute()
            current_cost = state.cost
    stats['destroy_weights'] = {n: round(w, 3) for n, w in destroys.weights.items()}
    stats['repair_weights'] = {n: round(w, 3) for n, w in repairs.weights.items()}
    stats['destroy_uses'] = dict(destroys.total_uses)
    stats['repair_uses'] = dict(repairs.total_uses)
    return best


def _restore_all(state, removed, saved):
    for i in removed:
        if state.assign[i] >= 0:
            state.remove(i)
    for i, k in saved:
        state.insert(i, k)
