"""Run ONE job in this process and write its result JSON (called by the runner).

    python experiments/worker.py --job <job.json>

The job file (written by run_benchmarks.py) holds: job_id, instance (catalog
entry), base_dir, configuration, heuristic, task_type, time_limit, memory_limit_mb,
options, schedule_path, first_schedule_path, result_path. Search only ever reads
``input_path`` via ``core.load_directory`` (fixed file names: witness/certificate
files are never read) and, for repair, ``previous_path``.
"""
from __future__ import annotations

import time

_T0 = time.perf_counter()  # before heavy imports: worker_wall_time excludes interpreter start

import argparse  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import paths  # noqa: E402,F401
from common.api import deserialise_assignment, solve  # noqa: E402
from common.memory import peak_rss  # noqa: E402
from common.result_schema import empty_result  # noqa: E402
from timetable_ai.core import InputError, export_csv, import_csv, load_directory  # noqa: E402


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def input_hash(input_dir: Path, previous: Path | None) -> str:
    """Same scheme as the dataset preparation step (catalog dataset_hash):
    sha256 of json.dumps({name: sha256} of input *.csv/*.json (+ 'previous.csv'), sort_keys)."""
    if input_dir.is_file():
        return file_sha256(input_dir)
    hashes = {p.name: file_sha256(p) for p in sorted(input_dir.iterdir())
              if p.is_file() and p.suffix in ('.csv', '.json')}
    if previous is not None:
        hashes['previous.csv'] = file_sha256(previous)
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def write_json_atomic(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    os.replace(tmp, path)


def run_job(job: dict) -> dict:
    budget_started = time.perf_counter()
    base = Path(job['base_dir'])
    inst = job['instance']
    input_dir = (base / inst['input_path']).resolve()
    previous_path = (base / inst['previous_path']).resolve() if inst.get('previous_path') else None
    task_type = job['task_type']
    result = empty_result()
    if job.get('debug_sleep'):  # test hook for the runner watchdog only
        time.sleep(float(job['debug_sleep']))
    if job.get('debug_allocate_mb'):  # test hook for the memory watchdog only
        hog = bytearray(int(job['debug_allocate_mb'] * 1024 * 1024))  # noqa: F841
        time.sleep(float(job.get('debug_hold', 2)))
    try:
        result['computed_input_hash'] = input_hash(input_dir, previous_path)
        if inst.get('dataset_hash'):
            result['dataset_hash_verified'] = result['computed_input_hash'] == inst['dataset_hash']
            if not result['dataset_hash_verified']:
                raise InputError('dataset hash mismatch: input files differ from the catalog')
        problem = load_directory(input_dir)
        if problem.formulation == 'ud2':
            # One worker per process; large instances exceed Python's default
            # recursion depth for backtracking / MAC / branch-and-bound.
            sys.setrecursionlimit(max(sys.getrecursionlimit(), len(problem.sessions) + 256))
        if problem.formulation == 'ud2' and task_type != 'fresh':
            raise InputError('CB-CTT benchmark supports fresh timetabling only')
        previous = None
        if task_type == 'repair':
            if previous_path is None:
                raise InputError('repair task without previous_path')
            previous = import_csv(previous_path.read_text(encoding='utf-8-sig'), previous_path.name)
        loading_elapsed = time.perf_counter() - budget_started
        remaining = job.get('time_limit')
        if problem.formulation == 'ud2' and remaining is not None:
            remaining = max(0, remaining - loading_elapsed)
        out = solve(problem, job['configuration'], task_type, previous, job.get('heuristic'),
                    remaining, job.get('memory_limit_mb'), job.get('change_costs'),
                    job.get('options'))
        out['loading_wall_time'] = loading_elapsed
        out['formulation'] = problem.formulation
        if problem.formulation == 'ud2':
            out['search_wall_time'] = out.get('search_wall_time', 0) + loading_elapsed
            if out.get('time_to_first_solution') is not None:
                out['time_to_first_solution'] += loading_elapsed
            out['time_limit'] = job.get('time_limit')
            out['input_normalizations'] = problem.metadata['normalizations']
        assignment = deserialise_assignment(out.pop('assignment', None))
        first = deserialise_assignment(out.pop('first_schedule', None))
        result.update(out)
        if assignment is not None and not result.get('hard_violations'):
            if problem.formulation == 'ud2':
                from timetable_ai.cbctt import independent_check, export_sol
                verified = independent_check(problem, assignment)
                if result['utility_penalty'] != verified['cost']:
                    raise ValueError('Reported objective differs from independent UD2 cost')
                result['independent_validation'] = verified
            path = Path(job['schedule_path'])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(export_csv(problem, assignment), encoding='utf-8')
            result['schedule_path'] = job.get('schedule_path_rel', str(path))
            if problem.formulation == 'ud2':
                path.with_suffix('.sol').write_text(export_sol(problem, assignment) + f"Cost: {result['utility_penalty']:g}\n", encoding='utf-8')
        if first is not None and job.get('first_schedule_path'):
            path = Path(job['first_schedule_path'])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(export_csv(problem, first), encoding='utf-8')
            result['first_schedule_path'] = job.get('first_schedule_path_rel', str(path))
    except InputError as exc:
        result.update({'status': 'INVALID_INPUT', 'termination_reason': 'invalid_input', 'solution_found': False,
                       'optimality_proven': False, 'infeasibility_proven': False, 'notes': str(exc)})
    except MemoryError:
        result.update(status='MEMORY_LIMIT', termination_reason='memory_limit', solution_found=False,
                      optimality_proven=False, infeasibility_proven=False, notes='Process memory exhausted')
    except Exception as exc:  # recorded, never hidden
        result.update({'status': 'ERROR', 'termination_reason': 'error', 'solution_found': False,
                       'optimality_proven': False, 'infeasibility_proven': False,
                       'notes': f'{type(exc).__name__}: {exc}', 'traceback': traceback.format_exc()[-4000:]})
    peak, kind = peak_rss()
    result['peak_memory'] = peak
    result['memory_metric'] = kind
    result['worker_wall_time'] = time.perf_counter() - _T0
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True)
    args = parser.parse_args(argv)
    job = json.loads(Path(args.job).read_text(encoding='utf-8'))
    result = run_job(job)
    write_json_atomic(Path(job['result_path']), result)
    print(json.dumps({'job_id': job['job_id'], 'status': result['status']}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
