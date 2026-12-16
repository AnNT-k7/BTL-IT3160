"""Result schema (goal.txt section 13) shared by baselines, adapters and runner.

Conventions:
* ``None`` in JSON means *not measured / not applicable*; CSV writes ``N/A``.
  Zero is only used for a genuinely measured zero.
* ``status``: OPTIMAL (solution + optimality proven), FEASIBLE (solution, no
  optimality proof), UNSAT (infeasibility proven by exhaustive search), TIMEOUT /
  MEMORY_LIMIT (no solution, budget stop), INVALID_INPUT, ERROR.
  ``solution_found`` and ``termination_reason`` are stored separately, so an
  incumbent kept at a time limit is FEASIBLE with termination_reason=time_limit.
* Times (seconds): ``time_to_first_solution`` and ``search_wall_time`` are measured
  from the ``solve()`` call (domain construction, objective/heuristic
  precomputation and search included; this is the budgeted quantity);
  ``worker_wall_time`` = in-process load + solve + validation + schedule export
  (excludes interpreter start-up/imports);
  ``total_wall_time`` = END-TO-END, runner-measured from process spawn to exit,
  including interpreter start-up and imports (alias ``process_wall_time``).
"""
from __future__ import annotations

import json

STATUSES = ('OPTIMAL', 'FEASIBLE', 'UNSAT', 'TIMEOUT', 'MEMORY_LIMIT', 'NO_SOLUTION', 'INVALID_INPUT', 'ERROR')
TERMINATIONS = ('goal', 'optimal_goal', 'exhausted', 'time_limit', 'memory_limit', 'hard_timeout_kill',
                'hard_memory_kill', 'local_search_finished', 'invalid_input', 'error', 'worker_crash')

FIELDS = (
    # identity
    'run_id', 'job_id', 'instance_id', 'dataset_origin', 'dataset_hash', 'tier', 'family', 'expected',
    'task_type', 'algorithm', 'configuration', 'heuristic', 'seed', 'repeat', 'formulation',
    # outcome
    'status', 'solution_found', 'termination_reason', 'optimality_proven', 'infeasibility_proven',
    'hard_violations', 'objective_kind', 'objective', 'objective_exact', 'path_cost_matches_objective',
    'moved_sessions', 'change_cost', 'day_changes', 'time_changes', 'room_changes',
    'added_sessions', 'removed_sessions',
    'utility_penalty', 'late_periods', 'student_gaps', 'preference_penalty', 'core_score_total',
    'room_capacity', 'room_stability', 'min_working_days', 'isolated_lectures',
    # time
    'time_to_first_solution', 'search_wall_time', 'improvement_wall_time', 'worker_wall_time',
    'total_wall_time', 'process_wall_time', 'time_limit', 'memory_limit_mb',
    # effort
    'expanded_nodes', 'generated_nodes', 'attempted_assignments', 'accepted_assignments',
    'constraint_checks', 'heuristic_constraint_checks', 'heuristic_evaluations',
    'heuristic_dead_end_prunes', 'dead_end_nodes', 'backtracks', 'max_frontier_size', 'max_depth',
    'local_moves',
    # memory
    'memory_metric', 'peak_memory', 'sampled_process_rss_bytes', 'sampled_rss_interval_s',
    'sampled_rss_metric', 'soft_memory_checked',
    # provenance
    'code_version', 'environment', 'schedule_path', 'notes',
)

OBJECTIVE_COMPONENT_FIELDS = ('moved_sessions', 'change_cost', 'day_changes', 'time_changes', 'room_changes',
                              'added_sessions', 'removed_sessions', 'utility_penalty', 'late_periods',
                              'student_gaps', 'preference_penalty', 'core_score_total')


def empty_result(**known) -> dict:
    result = {name: None for name in FIELDS}
    result.update(known)
    return result


def status_from(solution_found: bool, optimal: bool, unsat: bool, termination: str) -> str:
    if solution_found:
        return 'OPTIMAL' if optimal else 'FEASIBLE'
    if unsat:
        return 'UNSAT'
    if termination in ('memory_limit', 'hard_memory_kill'):
        return 'MEMORY_LIMIT'
    if termination in ('time_limit', 'hard_timeout_kill'):
        return 'TIMEOUT'
    if termination == 'invalid_input':
        return 'INVALID_INPUT'
    if termination == 'local_search_finished':
        return 'NO_SOLUTION'
    return 'ERROR'


def csv_value(value):
    if value is None:
        return 'N/A'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (list, dict, tuple)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return value


def csv_row(result: dict) -> dict:
    return {name: csv_value(result.get(name)) for name in FIELDS}
