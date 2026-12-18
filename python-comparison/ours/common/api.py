"""Single entry point used by tests, worker and verification drivers.

    solve(problem, algorithm, task_type='fresh', previous=None, heuristic=None,
          time_limit=10.0, memory_limit_mb=None, change_costs=None, options=None) -> dict

``algorithm`` is either a base name (bfs, dfs, ucs, ucs_unit, astar, greedy, and the
current-method adapters) or a configuration name from :data:`CONFIGURATIONS`
(e.g. ``astar_informed``). The returned dict is JSON-serialisable and contains the
algorithm-level fields of :mod:`common.result_schema` plus ``assignment``
({session_id: [day, period, room_id]} or None).
"""
from __future__ import annotations

from . import paths  # noqa: F401
from timetable_ai.core import Problem, Slot, validate_schedule  # noqa: E402

from .budget import Budget
from .heuristics import make_heuristic
from .objectives import ObjectiveModel, exact_str, objective_components, to_float
from .result_schema import empty_result, status_from
from .search_engine import SearchOutcome, frontier_search
from .state_space import Metrics, SearchSpace
from algorithms.extended import NAMES as EXTENDED

BASELINES = ('bfs', 'dfs', 'ucs', 'ucs_unit', 'astar', 'greedy')
CURRENT = ('current_feasibility', 'current_feasibility_baseline', 'current_with_local_improvement',
           'current_repair', 'current_bnb_empty_previous')

# configuration name -> (algorithm, heuristic, prune_infinite_h)
CONFIGURATIONS = {
    **{name: (name, None, False) for name in EXTENDED},
    'bfs': ('bfs', None, False),
    'dfs': ('dfs', None, False),
    'ucs': ('ucs', None, False),
    'ucs_unit': ('ucs_unit', None, False),
    'astar_zero': ('astar', 'zero', False),
    'astar_informed': ('astar', 'informed', False),
    'astar_informed_prune': ('astar', 'informed', True),
    'greedy_informed': ('greedy', 'informed', False),
    'greedy_informed_prune': ('greedy', 'informed', True),
    'greedy_zero': ('greedy', 'zero', False),
    **{name: (name, None, False) for name in CURRENT},
}


def _baseline_config(algorithm: str) -> dict:
    if algorithm == 'bfs':
        from algorithms.bfs import CONFIG
    elif algorithm == 'dfs':
        from algorithms.dfs import CONFIG
    elif algorithm == 'ucs':
        from algorithms.ucs import CONFIG
    elif algorithm == 'ucs_unit':
        from algorithms.ucs import UNIT_CONFIG as CONFIG
    elif algorithm == 'astar':
        from algorithms.astar import CONFIG
    elif algorithm == 'greedy':
        from algorithms.greedy import CONFIG
    else:
        raise ValueError(f'unknown baseline {algorithm!r}')
    return CONFIG


def configuration_name(algorithm: str, heuristic: str | None, prune: bool = False) -> str:
    for name, spec in CONFIGURATIONS.items():
        if spec == (algorithm, heuristic, prune):
            return name
    return f'{algorithm}_{heuristic}' + ('_prune' if prune else '') if heuristic else algorithm


def resolve(algorithm: str, heuristic: str | None = None, options: dict | None = None):
    """Map a base or configuration name to (algorithm, heuristic, prune, configuration)."""
    options = options or {}
    if algorithm in CONFIGURATIONS and (algorithm not in BASELINES or algorithm in ('bfs', 'dfs', 'ucs', 'ucs_unit')):
        base, h, prune = CONFIGURATIONS[algorithm]
        if heuristic is not None and h is not None and heuristic != h:
            raise ValueError(f'configuration {algorithm} fixes heuristic {h}')
        if heuristic is not None and h is None and base in ('bfs', 'dfs', 'ucs', 'ucs_unit'):
            raise ValueError(f'{base} does not use a heuristic')
        prune = bool(options.get('prune_infinite_h', prune))
        return base, h, prune, configuration_name(base, h, prune)
    if algorithm in ('astar', 'greedy'):
        h = heuristic or _baseline_config(algorithm)['default_heuristic']
        prune = bool(options.get('prune_infinite_h', False))
        return algorithm, h, prune, configuration_name(algorithm, h, prune)
    raise ValueError(f'unknown algorithm/configuration {algorithm!r}')


def serialise_assignment(assignment: dict | None):
    if assignment is None:
        return None
    return {sid: [slot.day, slot.period, slot.room_id] for sid, slot in assignment.items()}


def deserialise_assignment(data: dict | None):
    if data is None:
        return None
    return {sid: Slot(day, int(period), room) for sid, (day, period, room) in data.items()}


def finish_solution(result: dict, problem: Problem, assignment: dict | None, task_type: str,
                    previous: dict | None, change_costs: dict | None, objective_kind: str | None = None,
                    path_cost=None) -> dict:
    """Validate a returned timetable and fill objective fields (shared by adapters)."""
    result = {**empty_result(), **result}
    result['assignment'] = serialise_assignment(assignment)
    if assignment is None:
        result['hard_violations'] = None
        return result
    errors = validate_schedule(problem, assignment)
    result['hard_violations'] = len(errors)
    result['validation_errors'] = errors[:20]
    if errors:
        # An invalid timetable is never a solution: no proof flag may survive.
        result['invalid_assignment'] = result['assignment']
        result['assignment'] = None
        result['solution_found'] = False
        result['optimality_proven'] = False
        result['infeasibility_proven'] = False
        result['optimality_scope'] = None
        result['status'] = 'ERROR'
        result['termination_reason'] = 'error'
        result['notes'] = (result.get('notes') or '') + ' invalid schedule returned'
        return result
    kind = objective_kind or ('repair' if task_type == 'repair' else 'fresh')
    model = ObjectiveModel(problem, 'fresh' if kind == 'unit' else kind,
                           previous if task_type == 'repair' else None, change_costs)
    value = model.evaluate(assignment)
    result['objective_kind'] = model.kind
    result['objective_component_names'] = list(model.components)
    result['objective'] = to_float(value)
    result['objective_exact'] = exact_str(value)
    if path_cost is not None and kind != 'unit':
        result['path_cost_matches_objective'] = (tuple(path_cost) == value)
    result.update(objective_components(problem, assignment, previous if task_type == 'repair' else None,
                                       change_costs))
    return result


def solve(problem: Problem, algorithm: str, task_type: str = 'fresh', previous: dict | None = None,
          heuristic: str | None = None, time_limit: float | None = 10.0, memory_limit_mb: float | None = None,
          change_costs: dict | None = None, options: dict | None = None) -> dict:
    if task_type not in ('fresh', 'repair'):
        raise ValueError("task_type must be 'fresh' or 'repair'")
    if task_type == 'repair' and previous is None:
        raise ValueError('repair task needs previous')
    options = dict(options or {})
    if algorithm in EXTENDED:
        if heuristic is not None:
            raise ValueError(f'{algorithm} has no configurable heuristic argument')
        from algorithms.extended import run
        return run(problem, algorithm, task_type, previous, time_limit, memory_limit_mb, change_costs, options)
    if algorithm in CURRENT:
        from adapters.current_method import run_current
        return run_current(problem, algorithm, task_type, previous, time_limit, memory_limit_mb,
                           change_costs, options)
    base, h_name, prune, config_name = resolve(algorithm, heuristic, options)
    config = _baseline_config(base)
    objective_kind = config.get('objective_override') or ('repair' if task_type == 'repair' else 'fresh')

    budget = Budget(time_limit, memory_limit_mb, options.get('memory_check_every', 256))
    metrics = Metrics()
    outcome = SearchOutcome()
    space = None
    try:
        model = ObjectiveModel(problem, objective_kind, previous if task_type == 'repair' else None, change_costs)
        space = SearchSpace(problem, model, budget, metrics)
        heuristic_fn = make_heuristic(h_name, space) if h_name else None
        frontier_search(space, config['frontier'](), goal_on_generate=config['goal_on_generate'],
                        heuristic=heuristic_fn, prune_infinite_h=prune, outcome=outcome)
    except TimeoutError:
        outcome.termination = 'time_limit'
    except Exception as exc:  # pragma: no cover - surfaced in result
        from .budget import SearchMemoryLimit, SearchTimeout
        if isinstance(exc, SearchTimeout):
            outcome.termination = 'time_limit'
        elif isinstance(exc, (SearchMemoryLimit, MemoryError)):
            outcome.termination = 'memory_limit'
        else:
            raise
    search_time = budget.elapsed()
    found = outcome.goal is not None
    optimal = found and config['proves_optimality']
    unsat = outcome.termination == 'exhausted'
    termination = 'optimal_goal' if optimal else outcome.termination
    result = {
        'algorithm': base, 'configuration': config_name, 'heuristic': h_name, 'task_type': task_type,
        'strategy': config['strategy'], 'prune_infinite_h': prune,
        'uses_mrv': False, 'uses_degree': False, 'uses_forward_checking': False,
        'solution_found': found, 'optimality_proven': optimal, 'infeasibility_proven': unsat,
        'termination_reason': termination, 'status': status_from(found, optimal, unsat, outcome.termination),
        'time_to_first_solution': outcome.time_to_first_solution, 'search_wall_time': search_time,
        'improvement_wall_time': None, 'time_limit': time_limit, 'memory_limit_mb': memory_limit_mb,
        **metrics.as_dict(), 'accepted_assignments': None, 'backtracks': None, 'local_moves': None,
        'soft_memory_checked': budget.max_rss_seen is not None,
        'soft_memory_max_rss_seen': budget.max_rss_seen, 'soft_memory_metric': budget.rss_kind,
        'optimality_scope': ('lexicographic objective ' + objective_kind + ' (exact arithmetic)') if optimal else None,
        'notes': None,
    }
    if base == 'ucs_unit':
        result['notes'] = 'unit-cost sanity configuration; first goal is not quality-optimal'
    if h_name == 'zero' and base == 'greedy':
        result['notes'] = 'greedy with zero heuristic degenerates to FIFO (BFS-like) order'
    assignment = space.assignment(outcome.goal) if found else None
    return finish_solution(result, problem, assignment, task_type, previous, change_costs,
                           objective_kind, outcome.goal.g if found else None)
