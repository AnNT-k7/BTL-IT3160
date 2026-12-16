"""Sequential, process-isolated benchmark runner with watchdog and checkpoints.

    python experiments/run_benchmarks.py --manifest experiments/manifest.json \
        --output results/<run_id> [--resume] [--dry-run] [--only SUBSTRING]

* Every job runs in its own ``python <run>/source_snapshot/algorithm-comparison/
  experiments/worker.py`` process, strictly one at a time (no parallel timing runs).
  The snapshot (comparison sources + all ``timetable_ai/*.py``) is copied once when
  the run is created and is what actually executes, so live edits cannot change a
  run; its integrity is re-verified (sha256) before every job.
* Watchdog (supervisor side): samples the child's working set / RSS every
  ``--sample-interval`` s (label ``sampled_process_rss_bytes``: absolute process
  value incl. interpreter baseline; peaks between samples can be missed). It kills
  the child at ``time_limit + grace`` (``hard_timeout_kill``) or when the sampled
  value exceeds ``memory_limit_mb * --hard-memory-factor`` (``hard_memory_kill``).
  A killed worker has no result file, so no incumbent/optimum is invented; current
  method incumbents internal to repair_schedule cannot be recovered after a kill.
* The in-process soft limit (baselines only) stops cooperatively at
  ``memory_limit_mb`` and keeps a found solution, if any.
* Checkpoint: each finished job is appended to ``raw/<configuration>.jsonl`` before
  the next starts; ``--resume`` skips job_ids already present. A non-empty output
  directory is refused unless ``--resume`` is given with the same manifest hash AND
  identical runner settings (python, sample interval, grace, memory factor).
* ``--total-budget S``: global wall budget across all invocations of the run
  (``progress.json``); when exhausted, no new job starts and the stop reason is
  recorded. ``--max-jobs N`` runs at most N *new* jobs per invocation (batches).
* Zero selected jobs is an error.
* Outputs: environment.json, manifest.json (resolved), source_snapshot/,
  raw/<configuration>.jsonl, schedules/<configuration>/<job_id>.csv, logs/, jobs/.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from common import paths  # noqa: E402
from common.memory import current_rss, kill_tree, probe_available, process_tree, tree_rss  # noqa: E402
from common.result_schema import empty_result, status_from  # noqa: E402
from experiments.manifest import expand_jobs, load_manifest  # noqa: E402

SNAPSHOT_GLOBS = ('common/*.py', 'algorithms/*.py', 'algorithms/*/*.py', 'adapters/*.py', 'experiments/*.py')
CORE_GLOB = 'timetable_ai/*.py'


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args) -> str | None:
    try:
        return subprocess.run(['git', *args], cwd=paths.REPO_ROOT, capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except Exception:
        return None


def snapshot_files() -> dict:
    files = {}
    for pattern in SNAPSHOT_GLOBS:
        for path in sorted(ROOT.glob(pattern)):
            files['algorithm-comparison/' + path.relative_to(ROOT).as_posix()] = path
    for path in sorted(paths.CORE_PROJECT.glob(CORE_GLOB)):
        files['du_an_xep_thoi_khoa_bieu/' + path.relative_to(paths.CORE_PROJECT).as_posix()] = path
    return files


def source_snapshot(out_dir: Path) -> dict:
    """Copy the executable sources into the run; the copy is what workers run."""
    hashes = {}
    for rel, path in snapshot_files().items():
        data = path.read_bytes()
        hashes[rel] = sha256_bytes(data)
        target = out_dir / 'source_snapshot' / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    combined = sha256_bytes('\n'.join(f'{k}:{v}' for k, v in sorted(hashes.items())).encode())
    (out_dir / 'source_snapshot' / 'SHA256SUMS.json').write_text(
        json.dumps({'files': hashes, 'combined_sha256': combined}, indent=1), encoding='utf-8')
    return {'files': hashes, 'combined_sha256': combined}


def verify_snapshot(out_dir: Path) -> str:
    """Re-hash the snapshot; raise if any executable file changed or is missing."""
    sums = json.loads((out_dir / 'source_snapshot' / 'SHA256SUMS.json').read_text(encoding='utf-8'))
    for rel, digest in sums['files'].items():
        if sha256_bytes((out_dir / 'source_snapshot' / rel).read_bytes()) != digest:
            raise RuntimeError(f'source snapshot modified: {rel}')
    return sums['combined_sha256']


def total_ram_bytes():
    if sys.platform == 'win32':
        import ctypes

        class MS(ctypes.Structure):
            _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                        ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                        ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                        ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                        ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
        status = MS()
        status.dwLength = ctypes.sizeof(MS)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.ullTotalPhys
    try:
        return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
    except Exception:
        return None


def environment(python: str, snapshot: dict, args) -> dict:
    status = git('status', '--porcelain') or ''
    return {
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'python_executable': python,
        'python_version': subprocess.run([python, '-c', 'import sys;print(sys.version)'],
                                         capture_output=True, text=True).stdout.strip(),
        'runner_python_version': sys.version,
        'platform': platform.platform(), 'machine': platform.machine(), 'processor': platform.processor(),
        'cpu_count': os.cpu_count(), 'total_ram_bytes': total_ram_bytes(),
        'git_head': git('rev-parse', 'HEAD'), 'git_dirty': bool(status),
        'git_status_sha256': sha256_bytes(status.encode()),
        'source_snapshot_sha256': snapshot['combined_sha256'],
        'memory_probe_available': probe_available(), 'memory_probe_kind': current_rss()[1],
        'sample_interval_s': args.sample_interval, 'hard_memory_factor': args.hard_memory_factor,
        'hard_timeout_grace_s': args.grace, 'hard_timeout_grace_fraction': args.grace_fraction,
        'definitions': {
            'search_wall_time': 'legacy: from solve(); UD2: input loading + domains + objective/heuristic precompute + search (budgeted)',
            'worker_wall_time': 'in-process: module imports + load + solve + validate + export',
            'total_wall_time': 'end-to-end runner-measured process spawn->exit incl. interpreter start-up',
            'sampled_process_rss_bytes': 'max of supervisor samples of absolute child working set/RSS; '
                                         'includes interpreter baseline; may miss short peaks',
            'peak_memory': 'OS-tracked process peak working set (see memory_metric); N/A if unavailable',
            'generated_nodes': 'root + conflict-free children stored (baselines); N/A for current methods',
            'expanded_nodes': 'popped non-goal nodes whose successors were generated; N/A for current',
            'attempted_assignments': 'candidate values tried (current: core value_attempts/nodes)',
            'constraint_checks': 'pairwise conflict() calls by successor generation (heuristic checks separate); '
                                 'current: native core counter incl. FC/viability filtering',
        },
    }


def monitor(cmd, cwd, stdout_path, stderr_path, hard_time, hard_mem_bytes, interval):
    """Run one worker; sample the SUM of working set/RSS over the process tree (a venv
    python.exe on Windows is a launcher whose child is the real interpreter)."""
    start = time.perf_counter()
    with open(stdout_path, 'wb') as out, open(stderr_path, 'wb') as err:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=err)
        peak = None
        kill_reason = None
        tree = [proc.pid]
        max_tree = 1
        samples = 0
        while True:
            code = proc.poll()
            if code is not None:
                break
            if samples % 10 == 0:
                tree = process_tree(proc.pid)
                max_tree = max(max_tree, len(tree))
            samples += 1
            rss, _kind = tree_rss(tree)
            if rss is not None and (peak is None or rss > peak):
                peak = rss
            elapsed = time.perf_counter() - start
            if hard_time is not None and elapsed > hard_time:
                kill_reason = 'hard_timeout_kill'
            elif hard_mem_bytes is not None and rss is not None and rss > hard_mem_bytes:
                kill_reason = 'hard_memory_kill'
            if kill_reason:
                kill_tree(proc)
                proc.wait()
                break
            time.sleep(interval)
    return {'returncode': proc.returncode, 'wall': time.perf_counter() - start, 'sampled_peak': peak,
            'kill_reason': kill_reason, 'process_tree_size': max_tree, 'samples': samples}


def completed_jobs(raw_dir: Path) -> set:
    done = set()
    for path in raw_dir.glob('*.jsonl'):
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                done.add(json.loads(line)['job_id'])
    return done


def runner_settings(args) -> dict:
    return {'python_executable': str(Path(args.python).resolve()),
            'python_version': subprocess.run([args.python, '-c', 'import sys;print(sys.version)'],
                                             capture_output=True, text=True).stdout.strip(),
            'sample_interval_s': args.sample_interval, 'hard_timeout_grace_s': args.grace,
            'hard_timeout_grace_fraction': args.grace_fraction, 'hard_memory_factor': args.hard_memory_factor}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--run-id')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--only', action='append', default=[], help='keep jobs whose id contains this text')
    parser.add_argument('--max-jobs', type=int, help='run at most this many NEW jobs in this invocation')
    parser.add_argument('--total-budget', type=float, help='global wall budget (s) over all invocations')
    parser.add_argument('--python', default=sys.executable)
    parser.add_argument('--sample-interval', type=float, default=0.01)
    parser.add_argument('--grace', type=float, default=2.0, help='absolute hard-timeout grace (s)')
    parser.add_argument('--grace-fraction', type=float, default=0.5, help='extra grace as fraction of time_limit')
    parser.add_argument('--hard-memory-factor', type=float, default=1.0,
                        help='hard kill when sampled RSS > memory_limit_mb * factor (default 1.0 = same ceiling '
                             'for every method)')
    args = parser.parse_args(argv)

    manifest_path = Path(args.manifest).resolve()
    manifest = load_manifest(manifest_path)
    manifest_hash = sha256_bytes(json.dumps({k: v for k, v in manifest.items() if k != '_manifest_dir'},
                                            sort_keys=True).encode())
    run_id = args.run_id or manifest.get('run_id') or Path(args.output).name
    jobs = expand_jobs(manifest, run_id)
    if args.only:
        jobs = [j for j in jobs if any(text in j['job_id'] for text in args.only)]
    if not jobs:
        print('no jobs selected: refusing an empty run', file=sys.stderr)
        return 2
    if args.dry_run:
        for job in jobs:
            print(job['job_id'])
        print(f'{len(jobs)} jobs', file=sys.stderr)
        return 0

    out = Path(args.output).resolve()
    stamp = out / 'manifest.json'
    settings = runner_settings(args)
    if out.exists() and any(out.iterdir()):
        if not args.resume:
            print(f'refusing to write into non-empty {out}; use --resume or a new directory', file=sys.stderr)
            return 2
        previous = json.loads(stamp.read_text(encoding='utf-8')) if stamp.exists() else {}
        if previous.get('manifest_sha256') != manifest_hash:
            print('refusing --resume: manifest hash differs from the stored run', file=sys.stderr)
            return 2
        if previous.get('runner_settings') != settings:
            print('refusing --resume: runner settings differ from the stored run '
                  f'(stored {previous.get("runner_settings")}, now {settings})', file=sys.stderr)
            return 2
    for sub in ('raw', 'schedules', 'logs', 'jobs', 'results'):
        (out / sub).mkdir(parents=True, exist_ok=True)
    if not stamp.exists():
        snapshot = source_snapshot(out)
        env = environment(args.python, snapshot, args)
        (out / 'environment.json').write_text(json.dumps(env, indent=1), encoding='utf-8')
        stamp.write_text(json.dumps({'manifest_sha256': manifest_hash, 'manifest_path': str(manifest_path),
                                     'run_id': run_id, 'runner_settings': settings, 'manifest': manifest,
                                     'job_count': len(jobs), 'job_ids': [j['job_id'] for j in jobs]},
                                    indent=1, ensure_ascii=False), encoding='utf-8')
    env = json.loads((out / 'environment.json').read_text(encoding='utf-8'))
    progress_path = out / 'progress.json'
    progress = json.loads(progress_path.read_text(encoding='utf-8')) if progress_path.exists() else {
        'consumed_wall_seconds': 0.0, 'invocations': []}
    invocation = {'started_utc': datetime.now(timezone.utc).isoformat(), 'jobs_run': 0, 'stop_reason': None}
    progress['invocations'].append(invocation)

    def save_progress():
        progress_path.write_text(json.dumps(progress, indent=1), encoding='utf-8')

    done = completed_jobs(out / 'raw')
    worker = out / 'source_snapshot' / 'algorithm-comparison' / 'experiments' / 'worker.py'
    total = len(jobs)
    remaining = [j for j in jobs if j['job_id'] not in done]
    for index, job in enumerate(jobs, 1):
        if job['job_id'] in done:
            continue
        if args.max_jobs is not None and invocation['jobs_run'] >= args.max_jobs:
            invocation['stop_reason'] = 'max_jobs_batch_reached'
            break
        if args.total_budget is not None and progress['consumed_wall_seconds'] >= args.total_budget:
            invocation['stop_reason'] = 'total_budget_exhausted'
            break
        snapshot_sha = verify_snapshot(out)
        code_version = {'git_head': env.get('git_head'), 'git_dirty': env.get('git_dirty'),
                        'source_snapshot_sha256': snapshot_sha, 'executed_from': 'source_snapshot'}
        job_started = time.perf_counter()
        config = job['configuration']
        safe = job['job_id'].replace('/', '_').replace(':', '_')
        job['schedule_path'] = str(out / 'schedules' / config / f'{safe}.csv')
        job['schedule_path_rel'] = f'schedules/{config}/{safe}.csv'
        job['first_schedule_path'] = str(out / 'schedules' / config / f'{safe}.first.csv')
        job['first_schedule_path_rel'] = f'schedules/{config}/{safe}.first.csv'
        job['result_path'] = str(out / 'results' / f'{safe}.json')
        job_path = out / 'jobs' / f'{safe}.json'
        job_path.write_text(json.dumps(job, indent=1, ensure_ascii=False), encoding='utf-8')
        Path(job['result_path']).unlink(missing_ok=True)
        limit = job.get('time_limit')
        hard_time = None if limit is None else limit + max(args.grace, args.grace_fraction * limit)
        mem = job.get('memory_limit_mb')
        hard_mem = None if mem is None else int(mem * args.hard_memory_factor * 1024 * 1024)
        info = monitor([args.python, str(worker), '--job', str(job_path)], worker.parents[1],
                       out / 'logs' / f'{safe}.out', out / 'logs' / f'{safe}.err', hard_time, hard_mem,
                       args.sample_interval)
        result_file = Path(job['result_path'])
        if info['kill_reason'] is None and result_file.exists():
            result = json.loads(result_file.read_text(encoding='utf-8'))
        else:
            reason = info['kill_reason'] or 'worker_crash'
            result = empty_result(solution_found=False, optimality_proven=False, infeasibility_proven=False,
                                  termination_reason=reason,
                                  status=status_from(False, False, False, reason),
                                  notes=f'worker returncode={info["returncode"]}; no result file')
        inst = job['instance']
        result.update({
            'run_id': run_id, 'job_id': job['job_id'], 'instance_id': inst['instance_id'],
            'dataset_origin': inst.get('dataset_origin'), 'dataset_hash': inst.get('dataset_hash'),
            'tier': inst.get('tier'), 'family': inst.get('family'), 'expected': inst.get('expected'),
            'task_type': job['task_type'], 'configuration': config,
            'seed': job.get('options', {}).get('seed', inst.get('seed')),
            'dataset_seed': inst.get('seed'),
            'repeat': job['repeat'], 'order_index': job['order_index'],
            'time_limit': limit, 'memory_limit_mb': mem,
            'total_wall_time': info['wall'], 'process_wall_time': info['wall'],
            'sampled_process_rss_bytes': info['sampled_peak'], 'sampled_rss_interval_s': args.sample_interval,
            'sampled_rss_metric': 'supervisor-sampled absolute working set/RSS summed over the worker process '
                                  'tree (max of samples; a venv launcher adds a few MB)',
            'sampled_process_tree_size': info['process_tree_size'], 'rss_samples': info['samples'],
            'hard_time_limit': hard_time, 'hard_memory_limit_bytes': hard_mem,
            'worker_returncode': info['returncode'],
            'code_version': code_version, 'environment': 'environment.json',
        })
        if result.get('algorithm') is None:
            result['algorithm'] = job.get('algorithm')
            result['heuristic'] = job.get('heuristic')
        with open(out / 'raw' / f'{config}.jsonl', 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(result, ensure_ascii=False, default=str) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
        progress['consumed_wall_seconds'] += time.perf_counter() - job_started
        invocation['jobs_run'] += 1
        remaining = [j for j in remaining if j['job_id'] != job['job_id']]
        save_progress()
        print(f'[{index}/{total}] {job["job_id"]}: {result["status"]} '
              f'({result.get("termination_reason")}, {info["wall"]:.2f}s)', flush=True)
    invocation['stop_reason'] = invocation['stop_reason'] or ('complete' if not remaining else 'filtered')
    invocation['remaining_jobs'] = len(remaining)
    invocation['finished_utc'] = datetime.now(timezone.utc).isoformat()
    save_progress()
    from experiments.summarize_results import write_raw_csv
    write_raw_csv(out)
    print(f'stop_reason={invocation["stop_reason"]} remaining_jobs={len(remaining)}', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
