"""Adapters for the method actually implemented in ``du_an_xep_thoi_khoa_bieu``.

Configurations (verified against core.py / repair.py, not re-implemented):

* ``current_feasibility``: ``core.solve(problem, 'enhanced', T)`` — recursive
  chronological backtracking with MRV, degree tie-break and forward checking;
  stops at the first feasible schedule (no utility optimisation / proof). A
  completed search without solution is a sound UNSAT proof.
* ``current_feasibility_baseline``: ``core.solve(problem, 'baseline', T)`` — plain
  recursive backtracking, file variable order, core.domain value order. Reported
  only under this name; it is *not* a substitute for the DFS baseline (but should
  produce the same first schedule, which is tested).
* ``current_with_local_improvement`` (fresh only): ``current_feasibility`` followed
  by ``core.improve_schedule`` (deterministic first-improvement single moves +
  swaps, max_passes=10) with ``time_limit = T - core_elapsed``. No global
  optimality claim. The raw first schedule is kept in ``first_schedule``.
* ``current_repair`` (repair only): ``repair.repair_schedule(problem, previous, T)``
  — lexicographic (moved, change_cost, utility) branch-and-bound with MRV over
  viable values, compatibility filtering, look-ahead bounds, old-position-first
  value order, local fixed-subset incumbent phases, complete global phase.
  ``optimal`` -> OPTIMAL; incumbent at timeout -> FEASIBLE/time_limit.
* ``current_bnb_empty_previous`` (fresh only, OPTIONAL, coordinator decision):
  the same repair B&B with ``previous = {}`` so the objective reduces to
  (0, 0, utility): a derived use of existing code as a utility optimiser. Not an
  app feature; reported under this name only.

Metric mapping: core ``nodes``/``value_attempts`` = attempted values ->
``attempted_assignments``; ``accepted_assignments``, ``constraint_checks`` (core
counts FC/viability filtering checks too), ``backtracks`` keep their native
meaning. ``expanded_nodes``/``generated_nodes``/``max_frontier_size`` are N/A
(recursive solvers have no frontier). The soft memory limit cannot be checked inside
core; only the runner's external RSS watchdog applies.

Numerical applicability: core/repair compare float totals. Equivalence with the
exact-rational objective (and hence OPTIMAL claims) holds when weights/costs are
small non-negative integers with totals < 2**53 (true for the catalog data);
``numeric_exactness_ok`` records this per run.
"""
from __future__ import annotations

import time

from common import paths  # noqa: F401
from timetable_ai.core import improve_schedule, solve as core_solve  # noqa: E402
from timetable_ai.repair import repair_schedule  # noqa: E402

from common.api import finish_solution
from common.objectives import float_arithmetic_exact
from common.result_schema import status_from

TASKS = {
    'current_feasibility': ('fresh', 'repair'),
    'current_feasibility_baseline': ('fresh', 'repair'),
    'current_with_local_improvement': ('fresh',),
    'current_repair': ('repair',),
    'current_bnb_empty_previous': ('fresh',),
}

COMPONENTS = {
    'current_feasibility': {'backtracking': True, 'mrv': True, 'degree': True, 'forward_checking': True,
                            'branch_and_bound': False, 'local_improvement': False},
    'current_feasibility_baseline': {'backtracking': True, 'mrv': False, 'degree': False,
                                     'forward_checking': False, 'branch_and_bound': False,
                                     'local_improvement': False},
    'current_with_local_improvement': {'backtracking': True, 'mrv': True, 'degree': True,
                                       'forward_checking': True, 'branch_and_bound': False,
                                       'local_improvement': True},
    'current_repair': {'backtracking': True, 'mrv': True, 'degree': False, 'forward_checking': 'viable-domain filtering',
                       'branch_and_bound': True, 'local_improvement': False,
                       'incumbent_phases': 'fixed-subset local phases (incumbent only)'},
    'current_bnb_empty_previous': {'backtracking': True, 'mrv': True, 'degree': False,
                                   'forward_checking': 'viable-domain filtering', 'branch_and_bound': True,
                                   'local_improvement': False},
}


def _numeric_ok(problem, change_costs) -> bool:
    return float_arithmetic_exact(problem, change_costs)


def _base(name, task_type, time_limit, memory_limit_mb, problem, change_costs) -> dict:
    return {
        'algorithm': name, 'configuration': name, 'heuristic': None, 'task_type': task_type,
        'strategy': 'existing project solver (see adapters/current_method.py)',
        'components': COMPONENTS[name], 'uses_previous': name == 'current_repair',
        'time_limit': time_limit, 'memory_limit_mb': memory_limit_mb,
        'expanded_nodes': None, 'generated_nodes': None, 'max_frontier_size': None, 'max_depth': None,
        'heuristic_constraint_checks': None, 'heuristic_evaluations': None, 'heuristic_dead_end_prunes': None,
        'dead_end_nodes': None, 'improvement_wall_time': None, 'local_moves': None,
        'soft_memory_checked': False, 'numeric_exactness_ok': _numeric_ok(problem, change_costs),
        'notes': None,
    }


def run_current(problem, name, task_type, previous, time_limit, memory_limit_mb, change_costs, options) -> dict:
    if name not in TASKS:
        raise ValueError(f'unknown current configuration {name!r}')
    if task_type not in TASKS[name]:
        raise ValueError(f'{name} does not support task_type={task_type}')
    limit = problem.time_limit_seconds if time_limit is None else time_limit
    result = _base(name, task_type, limit, memory_limit_mb, problem, change_costs)
    start = time.perf_counter()
    if name in ('current_feasibility', 'current_feasibility_baseline', 'current_with_local_improvement'):
        solver = 'baseline' if name == 'current_feasibility_baseline' else 'enhanced'
        core = core_solve(problem, solver, limit)
        core_elapsed = time.perf_counter() - start
        found = core['status'] == 'FEASIBLE'
        unsat = core['status'] == 'UNSAT'
        termination = 'goal' if found else 'exhausted' if unsat else 'time_limit'
        assignment = core['assignment']
        result.update({
            'attempted_assignments': core['value_attempts'], 'accepted_assignments': core['accepted_assignments'],
            'constraint_checks': core['constraint_checks'], 'backtracks': core['backtracks'],
            'core_pruned_values': core['pruned'], 'core_elapsed_seconds': core['elapsed_seconds'],
            'time_to_first_solution': core.get('time_to_first_solution', core_elapsed) if found else None,
        })
        if task_type == 'repair':
            result['notes'] = 'fresh solver run on repair input; previous used only for evaluation'
        if name == 'current_with_local_improvement' and found:
            remaining = max(0.0, limit - core_elapsed)
            first = dict(assignment)
            improve_start = time.perf_counter()
            improved = improve_schedule(problem, assignment, time_limit=remaining)
            improve_elapsed = time.perf_counter() - improve_start
            assignment = improved['assignment']
            result.update({
                'improvement_wall_time': improve_elapsed, 'improvement_budget': remaining,
                'local_moves': improved['moves'],
                'first_schedule_score': improved['before'], 'improved_score': improved['after'],
                'first_schedule': {sid: [s.day, s.period, s.room_id] for sid, s in first.items()},
            })
            termination = 'local_search_finished' if improve_elapsed < remaining else 'time_limit'
        result.update({'solution_found': found, 'optimality_proven': False, 'infeasibility_proven': unsat,
                       'termination_reason': termination,
                       'status': status_from(found, False, unsat, termination if not found else 'goal')})
    else:
        prev = previous if name == 'current_repair' else {}
        rep = repair_schedule(problem, prev, limit, change_costs)
        found = rep['assignment'] is not None
        # repair_schedule compares float totals: its proof transfers to the exact
        # objective only when float arithmetic is provably exact on this input.
        native_optimal = bool(rep['optimal'])
        optimal = native_optimal and result['numeric_exactness_ok']
        unsat = rep['status'] == 'UNSAT'
        termination = ('optimal_goal' if native_optimal else 'exhausted' if unsat else 'time_limit')
        assignment = rep['assignment']
        result.update({
            'attempted_assignments': rep['value_attempts'], 'accepted_assignments': rep['accepted_assignments'],
            'constraint_checks': rep['constraint_checks'], 'backtracks': rep['backtracks'],
            'core_pruned_values': rep['pruned'], 'bound_prunes': rep['bound_prunes'],
            'core_elapsed_seconds': rep['elapsed_seconds'],
            'time_to_first_solution': rep['first_solution_seconds'],
            'optimization_wall_time': rep['optimization_seconds'],
            'solution_found': found, 'optimality_proven': optimal, 'infeasibility_proven': unsat,
            'termination_reason': termination, 'status': status_from(found, optimal, unsat, termination),
            'native_optimal_flag': native_optimal,
            'optimality_scope': ('repair lexicographic (moved, change_cost, utility) under core float arithmetic'
                                 if optimal else None),
        })
        if native_optimal and not optimal:
            result['notes'] = ('repair_schedule reported optimal under float arithmetic, but exactness of float '
                               'totals is not guaranteed for these weights/costs: optimality not claimed')
        if name == 'current_bnb_empty_previous':
            result['notes'] = 'repair_schedule with previous={} : objective reduces to utility'
    result['search_wall_time'] = time.perf_counter() - start
    return finish_solution(result, problem, assignment, task_type, previous, change_costs)
