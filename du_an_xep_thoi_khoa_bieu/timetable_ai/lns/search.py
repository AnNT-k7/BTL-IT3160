"""Large Neighbourhood Search (LNS, Shaw 1998) over complete feasible schedules.

Pipeline of one run (seeded ``random.Random``):

1. ``construct``: MRV backtracking with a short budget; if the budget runs out, a
   bounded min-conflicts phase ejects blocking sessions and completes the schedule.
2. Loop until the time or iteration limit:
   - destroy: remove a random ``q`` of the movable sessions (``q`` drawn in
     ``[destroy_min, destroy_max]`` of them, at most 60);
   - repair: re-insert them greedily (MRV order, cheapest feasible value);
   - accept the repaired schedule only if it is not worse than the current one;
     otherwise, or when the repair fails, undo it;
   - every accepted feasible schedule is offered to the diverse top-K pool;
   - after ``restart_after`` iterations without a new best, restart from a pool
     member (or the best schedule) with a large random destroy.

Only complete schedules that satisfy every hard constraint enter the pool.
"""
from __future__ import annotations

import math
import time

from .state import State

RECOMPUTE_EVERY = 50  # iterations between exact recomputations of the incremental cost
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


# ---------------------------------------------------------------- LNS run

def _pinned_start(inst):
    state = State(inst)
    for i in range(inst.n):
        if len(inst.values[i]) == 1 and state.feasible(i, 0):
            state.insert(i, 0)
    return state


def run(inst, rng, clock, pool, options, stats):
    """One seeded LNS run feeding ``pool``. Returns the best feasible state or None."""
    state = _pinned_start(inst)
    if not construct(state, rng, clock, stats=stats):
        return None
    stats['time_to_first'] = stats.get('time_to_first') or round(clock.elapsed(), 4)
    feasible = lambda s: s.complete() and s.viol == 0  # noqa: E731
    best = state.copy() if feasible(state) else None
    if best is not None:
        pool.offer(best.cost, best.key())
    current_cost = state.cost
    movable = len(inst.movable)
    if movable == 0:
        return best
    low = max(1, int(options.destroy_min * movable))
    high = max(low, min(movable, int(math.ceil(options.destroy_max * movable)), 60))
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
        removed = destroy_random(state, rng, rng.randint(low, high))
        if not removed:
            break
        saved = [(i, state.assign[i]) for i in removed]
        for i in removed:
            state.remove(i)
        if not repair_greedy(state, rng, removed, clock) or not state.complete():
            _restore_all(state, removed, saved)
            stats['failed_repairs'] += 1
        else:
            new_cost = state.cost
            if new_cost <= current_cost + 1e-9:   # LNS acceptance: never worse than the current schedule
                current_cost = new_cost
                if feasible(state):
                    if new_cost < best_cost - 1e-9:
                        best, best_cost = state.copy(), new_cost
                        since_best = 0
                        stats['improvements'] += 1
                        if stats['trace'] is not None and len(stats['trace']) < 200:
                            stats['trace'].append((round(clock.elapsed(), 3), stats['iterations'], round(new_cost, 4)))
                    pool.offer(new_cost, state.key())
            else:
                _restore_all(state, removed, saved)
        if iteration % RECOMPUTE_EVERY == 0:
            state.recompute()
            current_cost = state.cost
    return best


def _restore_all(state, removed, saved):
    for i in removed:
        if state.assign[i] >= 0:
            state.remove(i)
    for i, k in saved:
        state.insert(i, k)
