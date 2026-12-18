"""LNS core solver: many diverse feasible timetables under optional user constraints.

Public API::

    from timetable_ai.lns import Constraints, SolveOptions, solve
    result = solve(problem, Constraints(max_days=4), SolveOptions(time_limit=5, seed=1, pool_size=10))

``result['schedules']`` holds up to ``pool_size`` schedules sorted by cost; each has
passed ``core.validate_schedule`` *and* the user hard options (``violations``) after
the search. Nothing that violates a hard constraint is ever returned.

Status values: ``FEASIBLE`` (at least one schedule), ``UNSAT`` (infeasibility proven:
a necessary-condition proof or an exhausted exact search), ``TIMEOUT`` (no schedule
found within the limits and nothing proven). Runs stopped by ``max_iterations`` are
reproducible from ``seed``; a run stopped by the clock may stop at a different
iteration on another machine.
"""
from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

from ..core import Problem
from .constraints import Constraints, evaluate, schedule_stats, violations
from .exact import exact_solve, search_space
from .infeasible import evidence_findings, option_label, static_findings
from .search import Clock, Pool, run
from .state import Instance, State

__all__ = ['Constraints', 'SolveOptions', 'solve', 'exact_solve', 'Instance', 'State', 'evaluate', 'violations']

EXACT_SPACE = 2e6     # exhaust the exact search automatically below this domain product
EXACT_FIRST = 2e4     # below this, enumerate every schedule exactly and skip LNS when complete


@dataclass
class SolveOptions:
    time_limit: float | None = None        # seconds; None -> problem.time_limit_seconds
    max_iterations: int | None = None      # total LNS iterations over all runs
    seed: int = 0
    pool_size: int = 10                    # number of schedules returned
    min_distance: int | None = None        # sessions that must differ; None -> ~10 % of sessions
    runs: int = 1                          # independent seeds (seed, seed+1, ...) sharing the budget
    destroy_min: float = 0.10
    destroy_max: float = 0.35
    restart_after: int | None = None
    explain: bool = True                   # probe user options when no schedule is found

    def validated(self):
        def bad(message):
            raise ValueError(message)
        if self.time_limit is not None and (not math.isfinite(self.time_limit) or self.time_limit < 0):
            bad('time_limit phải hữu hạn và không âm')
        if self.max_iterations is not None and (not isinstance(self.max_iterations, int) or self.max_iterations < 0):
            bad('max_iterations phải là số nguyên không âm')
        if not isinstance(self.pool_size, int) or not 1 <= self.pool_size <= 200:
            bad('pool_size phải trong khoảng 1-200')
        if not isinstance(self.runs, int) or not 1 <= self.runs <= 32:
            bad('runs phải trong khoảng 1-32')
        if not 0 < self.destroy_min <= self.destroy_max <= 1:
            bad('tỉ lệ phá phải thỏa 0 < destroy_min <= destroy_max <= 1')
        return self


def _schedule(inst, cost, assign):
    assignment = {inst.member_ids[m]: slot for i, k in enumerate(assign) for m, slot in inst.values[i][k]}
    # (course, group) -> chosen class code, for every option group
    sections = {inst.option[i]: inst.sections[i][k] for i, k in enumerate(assign) if inst.option[i] is not None}
    return {'assignment': assignment, 'cost': cost, 'key': assign, 'sections': sections}


def _lns_runs(inst, opt, limit, runs, seed_offset, pool, stats, should_stop):
    """``runs`` independent seeded ALNS runs sharing ``limit`` seconds (and the iteration cap)."""
    clock = Clock(limit, None, should_stop)
    for r in range(runs):
        remaining_runs = runs - r
        run_limit = max(0.0, (limit - clock.elapsed()) / remaining_runs)
        run_iters = None
        if opt.max_iterations is not None:
            run_iters = stats['iterations'] + max(0, (opt.max_iterations - stats['iterations']) // remaining_runs)
        run(inst, random.Random(opt.seed + seed_offset + r), Clock(run_limit, run_iters, should_stop), pool, opt, stats)
        if should_stop and should_stop():
            break


def _probe_options(problem, cons, budget):
    """Switch each enabled hard option off in turn; report those whose removal yields a schedule."""
    findings = []
    enabled = cons.enabled_hard()
    if not enabled or budget <= 0:
        return findings
    share = budget / len(enabled)
    for name in enabled:
        relaxed = cons.without(name)
        result = solve(problem, relaxed, SolveOptions(time_limit=share, pool_size=1, explain=False))
        if result['status'] == 'FEASIBLE':
            findings.append({'kind': 'culprit', 'option': name,
                             'message': f'Bỏ ràng buộc "{option_label(cons, name)}" thì tìm được lịch '
                                        f'(đã kiểm tra lại) — ràng buộc này mâu thuẫn với dữ liệu hoặc ràng buộc khác'})
    return findings


def solve(problem: Problem, constraints: Constraints | None = None, options: SolveOptions | None = None,
          should_stop=None) -> dict:
    started = time.perf_counter()
    cons = (constraints or Constraints()).validated(problem)
    opt = (options or SolveOptions()).validated()
    limit = problem.time_limit_seconds if opt.time_limit is None else opt.time_limit
    inst = Instance(problem, cons)
    min_distance = opt.min_distance if opt.min_distance is not None else max(1, round(0.1 * inst.n))
    stats = {'iterations': 0, 'restarts': 0, 'improvements': 0, 'failed_repairs': 0, 'trace': [],
             'time_to_first': None, 'runs': opt.runs, 'failures': {}}
    findings = static_findings(inst)
    proven = any(f['kind'] == 'proof' for f in findings)
    pool = Pool(opt.pool_size, min_distance)
    exact_info = None
    if not proven and search_space(inst) <= EXACT_FIRST:
        # Tiny instance: the exact baseline enumerates every feasible schedule, so the pool
        # holds the true top-K (diversified) and infeasibility is proven, all in milliseconds.
        exact_info = exact_solve(inst, k=int(search_space(inst)) + 1, time_limit=max(0.5 * limit, 0.05))
        for cost, assign in exact_info['schedules']:
            pool.offer(cost, assign)
        if exact_info['schedules']:
            stats['time_to_first'] = round(time.perf_counter() - started, 4)
        if exact_info['status'] == 'UNSAT':
            proven = True
            findings.append({'kind': 'proof', 'message': 'Bất khả thi: tìm kiếm quay lui đầy đủ '
                             f'({exact_info["nodes"]} nút) không có lịch nào thỏa mọi ràng buộc cứng'})
    if exact_info is not None and exact_info['complete']:
        pass
    elif not proven:
        small = search_space(inst) <= EXACT_SPACE
        # On small search spaces keep a quarter of the budget for an exhaustive proof in case
        # LNS finds nothing; if LNS did find schedules the reserve goes to one more seeded run.
        lns_limit = 0.75 * limit if small else limit
        _lns_runs(inst, opt, lns_limit, opt.runs, 0, pool, stats, should_stop)
        if not pool.items and small and not (should_stop and should_stop()):
            remaining = max(0.0, limit - (time.perf_counter() - started))
            exact_info = exact_solve(inst, k=opt.pool_size, time_limit=max(remaining, 0.05))
            for cost, assign in exact_info['schedules']:
                pool.offer(cost, assign)
            if exact_info['status'] == 'UNSAT':
                proven = True
                findings.append({'kind': 'proof', 'message': 'Bất khả thi: tìm kiếm quay lui đầy đủ '
                                 f'({exact_info["nodes"]} nút) không có lịch nào thỏa mọi ràng buộc cứng'})
        elif small and opt.max_iterations is None:
            remaining = limit - (time.perf_counter() - started)
            if remaining > 0.05 and not (should_stop and should_stop()):
                _lns_runs(inst, opt, remaining, 1, opt.runs, pool, stats, should_stop)
    schedules = []
    for cost, assign in pool.items:
        item = _schedule(inst, cost, assign)
        errors = violations(problem, cons, item['assignment'])
        if errors:  # defence in depth; the search never offers such states
            raise RuntimeError(f'LNS tạo lịch vi phạm ràng buộc cứng: {errors[:5]}')
        item['parts'] = evaluate(problem, cons, item['assignment'])
        item['cost'] = item['parts']['total']
        item['stats'] = schedule_stats(problem, item['assignment'])
        schedules.append(item)
    schedules.sort(key=lambda s: (s['cost'], s['key']))
    if schedules:
        status = 'FEASIBLE'
    else:
        status = 'UNSAT' if proven else 'TIMEOUT'
        findings += evidence_findings(inst, stats['failures'])
        if opt.explain and cons.enabled_hard():
            budget = min(10.0, max(1.0, 0.5 * limit))
            findings += _probe_options(problem, cons, budget)
    stats.pop('failures', None)
    best = schedules[0] if schedules else None
    return {
        'status': status,
        'schedules': schedules,
        'assignment': best['assignment'] if best else None,
        'score': best['parts'] if best else None,
        'findings': findings if not schedules else [],
        'stats': {**stats, 'pool_offered': pool.offered, 'pool_rejected_similar': pool.rejected_similar,
                  'min_distance': min_distance, 'exact': None if exact_info is None else
                  {k: exact_info[k] for k in ('status', 'complete', 'nodes')}},
        'elapsed_seconds': time.perf_counter() - started,
    }
