"""Diagnostic child process: ONE current_repair job on the frozen main-v1 snapshot.

    python child.py --job <job.json>

The job names ``snapshot_root`` (results/main-v1/source_snapshot). That snapshot's
``algorithm-comparison`` and ``du_an_xep_thoi_khoa_bieu`` are put first on sys.path,
so the executed solver/adapter code is byte-identical to main-v1 (verified by the
supervisor before every job and re-checked here via module ``__file__``).
"""
from __future__ import annotations

import time

_T0 = time.perf_counter()

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent


def write_json_atomic(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    os.replace(tmp, path)


def slots_json(assignment):
    return None if assignment is None else {k: [v.day, v.period, v.room_id] for k, v in sorted(assignment.items())}


def run(job: dict) -> dict:
    snap = Path(job['snapshot_root'])
    sys.path[:0] = [str(snap / 'algorithm-comparison'), str(snap / 'du_an_xep_thoi_khoa_bieu'), str(HERE)]
    from common import paths  # noqa: F401  (snapshot copy)
    import timetable_ai.repair as repair_module
    from common.api import solve
    from common.objectives import ObjectiveModel, exact_str, objective_components, to_float
    from experiments.worker import input_hash
    from timetable_ai.core import export_csv, import_csv, load_directory, score as core_score, validate_schedule
    from observer import FirstIncumbentObserver

    out = {'executed_modules': {
        'timetable_ai.repair': repair_module.__file__, 'common.api': sys.modules['common.api'].__file__}}
    for name, path in out['executed_modules'].items():
        if not Path(path).resolve().is_relative_to(snap.resolve()):
            raise RuntimeError(f'{name} not loaded from frozen snapshot: {path}')
    inst = job['instance']
    base = Path(job['base_dir'])
    input_dir = (base / inst['input_path']).resolve()
    previous_path = (base / inst['previous_path']).resolve()
    computed = input_hash(input_dir, previous_path)
    out['computed_input_hash'] = computed
    out['dataset_hash_verified'] = computed == inst['dataset_hash']
    if not out['dataset_hash_verified']:
        raise RuntimeError('dataset hash mismatch with frozen main-v1 manifest')
    problem = load_directory(input_dir)
    previous = import_csv(previous_path.read_text(encoding='utf-8-sig'), previous_path.name)
    costs = job['change_costs']

    observer = FirstIncumbentObserver(repair_module, problem)
    observer.install()
    solve_start = time.perf_counter()
    try:
        result = solve(problem, 'current_repair', 'repair', previous, None, job['time_limit'],
                       job['memory_limit_mb'], costs, job.get('options'))
    finally:
        observer.uninstall()
    solve_end = time.perf_counter()
    # ---- everything below is post-search export/validation (not search time) ----
    final_assignment = result.pop('assignment', None)
    result.pop('first_schedule', None)
    out['final'] = {k: result.get(k) for k in (
        'status', 'solution_found', 'termination_reason', 'optimality_proven', 'infeasibility_proven',
        'native_optimal_flag', 'numeric_exactness_ok', 'hard_violations', 'objective', 'objective_exact',
        'moved_sessions', 'change_cost', 'day_changes', 'time_changes', 'room_changes', 'added_sessions',
        'removed_sessions', 'utility_penalty', 'late_periods', 'student_gaps', 'preference_penalty',
        'core_score_total', 'time_to_first_solution', 'optimization_wall_time', 'search_wall_time',
        'core_elapsed_seconds', 'attempted_assignments', 'accepted_assignments', 'constraint_checks',
        'backtracks', 'bound_prunes', 'notes')}
    out['score_calls_observed'] = observer.calls
    out['observer_first_call_overhead_s'] = observer.first_call_overhead_s
    out['diagnostic_solve_wall_s'] = solve_end - solve_start
    first = observer.first_assignment
    out['first_captured'] = first is not None
    if first is None:
        out['first'] = None
    else:
        from timetable_ai.core import Slot
        errors = validate_schedule(problem, first)
        model = ObjectiveModel(problem, 'repair', previous, costs)
        value = model.evaluate(first) if not errors else None
        comps = objective_components(problem, first, previous, costs) if not errors else {}
        recomputed = core_score(problem, first) if not errors else None
        out['first'] = {
            'complete_session_ids': observer.first_complete_ids,
            'hard_violations': len(errors), 'validation_errors': errors[:20],
            'objective': to_float(value), 'objective_exact': exact_str(value),
            **comps,
            'observed_score_total': observer.first_score['total'],
            'observed_score_equals_recomputed': recomputed == observer.first_score,
            'native_first_solution_seconds': result.get('time_to_first_solution'),
            'observer_first_seconds_since_solve_call': observer.first_perf_counter - solve_start,
            'first_equals_final': (final_assignment is not None
                                   and slots_json(first) == {k: v for k, v in sorted(final_assignment.items())}),
            'assignment': slots_json(first),
        }
        if not errors:
            path = Path(job['first_schedule_path'])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(export_csv(problem, first), encoding='utf-8')
            out['first']['schedule_path'] = job['first_schedule_path_rel']
        assert all(isinstance(v, Slot) for v in first.values())
    if final_assignment is not None and not result.get('hard_violations'):
        from common.api import deserialise_assignment
        path = Path(job['final_schedule_path'])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(export_csv(problem, deserialise_assignment(final_assignment)), encoding='utf-8')
        out['final']['schedule_path'] = job['final_schedule_path_rel']
    if out['first'] and out['final'].get('objective_exact') is not None:
        out['first']['improved_to_final'] = out['first']['objective_exact'] != out['final']['objective_exact']
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--job', required=True)
    args = parser.parse_args(argv)
    job = json.loads(Path(args.job).read_text(encoding='utf-8'))
    try:
        result = run(job)
        result['child_error'] = None
    except Exception as exc:
        result = {'child_error': f'{type(exc).__name__}: {exc}', 'traceback': traceback.format_exc()[-4000:]}
    sys.path.insert(0, str(Path(job['snapshot_root']) / 'algorithm-comparison'))
    from common.memory import peak_rss
    peak, kind = peak_rss()
    result.update({'peak_memory': peak, 'memory_metric': kind, 'child_wall_s': time.perf_counter() - _T0})
    write_json_atomic(Path(job['result_path']), result)
    return 0


if __name__ == '__main__':
    sys.exit(main())
