"""Supervisor for the first-incumbent diagnostic v1 (current_repair only).

    python diagnostics/first_incumbent_v1/run_diagnostic.py \
        --main-run results/main-v1 --output results/first-incumbent-v1 \
        --total-budget 585.3594038 [--resume] [--dry-run]

* Jobs: every repair task of the frozen main-v1 manifest, in manifest order, repeats
  0 then 1 (26 jobs), configuration current_repair only.
* Same frozen inputs (catalog hashes re-verified in each child), same frozen code
  (results/main-v1/source_snapshot, SHA256SUMS re-verified before every job), same
  Python executable as main-v1 (path + version checked), same limits: time_limit 1 s,
  memory_limit 128 MiB, hard watchdog time_limit + max(1.0, 0.5*time_limit) = 2 s,
  process-tree RSS sampled every 0.01 s, hard memory factor 1.0. One child at a time.
* The diagnostic's own code is copied to <output>/diagnostic_source and that copy is
  what runs (hash-verified before every job).
* Budget: the sum of per-job supervisor wall time (spawn -> result parsed/written) is
  tracked in progress.json; a job starts only if consumed + hard_time + 0.5 s margin
  <= --total-budget, otherwise the run stops with reason total_budget_exhausted.
* Never touches main-v1 files. Refuses a non-empty output unless --resume with the
  same diagnostic manifest hash; completed job_ids are never re-run or overwritten.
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

HERE = Path(__file__).resolve().parent
COMPARISON = HERE.parents[1]
sys.path.insert(0, str(COMPARISON))
REPO = COMPARISON.parent
DIAG_FILES = ('observer.py', 'child.py', 'run_diagnostic.py', 'summarize.py')
RUN_ID = 'first-incumbent-v1'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_main_snapshot(main_run: Path) -> str:
    sums = json.loads((main_run / 'source_snapshot' / 'SHA256SUMS.json').read_text(encoding='utf-8'))
    for rel, digest in sums['files'].items():
        if sha((main_run / 'source_snapshot' / rel).read_bytes()) != digest:
            raise RuntimeError(f'main-v1 source snapshot modified: {rel}')
    return sums['combined_sha256']


def live_source_check(accepted: dict) -> dict:
    """Compare live product files with the hashes accepted for main-v1 (read-only check)."""
    out = {}
    for rel, digest in accepted.items():
        path = REPO / rel
        out[rel] = path.exists() and sha(path.read_bytes()) == digest
    return out


def copy_diag_source(out: Path) -> dict:
    hashes = {}
    for name in DIAG_FILES:
        data = (HERE / name).read_bytes()
        hashes[name] = sha(data)
        target = out / 'diagnostic_source' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    combined = sha('\n'.join(f'{k}:{v}' for k, v in sorted(hashes.items())).encode())
    (out / 'diagnostic_source' / 'SHA256SUMS.json').write_text(
        json.dumps({'files': hashes, 'combined_sha256': combined}, indent=1), encoding='utf-8')
    return {'files': hashes, 'combined_sha256': combined}


def verify_diag_source(out: Path) -> str:
    sums = json.loads((out / 'diagnostic_source' / 'SHA256SUMS.json').read_text(encoding='utf-8'))
    for name, digest in sums['files'].items():
        if sha((out / 'diagnostic_source' / name).read_bytes()) != digest:
            raise RuntimeError(f'diagnostic source modified: {name}')
    return sums['combined_sha256']


def build_jobs(main_manifest: dict) -> list:
    repairs = [e for e in main_manifest['instances'] if e['task_type'] == 'repair']
    jobs = []
    for repeat in range(int(main_manifest['repeats'])):
        for inst in repairs:
            jobs.append({'job_id': f"{inst['instance_id']}__repair__current_repair__r{repeat}__first_incumbent_v1",
                         'instance': inst, 'repeat': repeat, 'order_index': len(jobs)})
    return jobs


def monitor(cmd, cwd, stdout_path, stderr_path, hard_time, hard_mem_bytes, interval, memory):
    """Same semantics as main-v1 run_benchmarks.monitor (process-tree RSS sum, tree kill)."""
    start = time.perf_counter()
    with open(stdout_path, 'wb') as so, open(stderr_path, 'wb') as se:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=so, stderr=se)
        peak, kill_reason, tree, samples, max_tree = None, None, [proc.pid], 0, 1
        while proc.poll() is None:
            if samples % 10 == 0:
                tree = memory.process_tree(proc.pid)
                max_tree = max(max_tree, len(tree))
            samples += 1
            rss, _ = memory.tree_rss(tree)
            if rss is not None and (peak is None or rss > peak):
                peak = rss
            if time.perf_counter() - start > hard_time:
                kill_reason = 'hard_timeout_kill'
            elif rss is not None and rss > hard_mem_bytes:
                kill_reason = 'hard_memory_kill'
            if kill_reason:
                memory.kill_tree(proc)
                proc.wait()
                break
            time.sleep(interval)
    return {'returncode': proc.returncode, 'wall': time.perf_counter() - start, 'sampled_peak': peak,
            'kill_reason': kill_reason, 'tree_size': max_tree, 'samples': samples}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--main-run', default=str(COMPARISON / '../data-collected/05-results/algorithm-comparison' / 'main-v1'))
    parser.add_argument('--output', default=str(COMPARISON / '../data-collected/05-results/algorithm-comparison' / RUN_ID))
    parser.add_argument('--total-budget', type=float, required=True)
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--max-jobs', type=int, help='testing only: stop after N new jobs')
    parser.add_argument('--instances', nargs='*', help='testing only: restrict instance ids')
    parser.add_argument('--base-dir', help='testing only: override instance base directory')
    args = parser.parse_args(argv)
    wrapper_start = time.perf_counter()

    main_run = Path(args.main_run).resolve()
    stamp_main = json.loads((main_run / 'manifest.json').read_text(encoding='utf-8'))
    from common.data_locations import relocate_metadata
    main_manifest = relocate_metadata(stamp_main['manifest'])
    settings = stamp_main['runner_settings']
    snapshot_sha = verify_main_snapshot(main_run)
    env_main = json.loads((main_run / 'environment.json').read_text(encoding='utf-8'))
    if snapshot_sha != env_main['source_snapshot_sha256']:
        raise RuntimeError('main-v1 snapshot hash differs from its environment.json')
    python = settings['python_executable']
    version = subprocess.run([python, '-c', 'import sys;print(sys.version)'], capture_output=True,
                             text=True).stdout.strip()
    if version != settings['python_version']:
        raise RuntimeError(f'python version differs from main-v1: {version!r}')
    jobs = build_jobs(main_manifest)
    if args.instances:
        jobs = [j for j in jobs if j['instance']['instance_id'] in args.instances]
    if not jobs:
        print('no jobs', file=sys.stderr)
        return 2
    limit = float(main_manifest['time_limit'])
    mem_mb = float(main_manifest['memory_limit_mb'])
    hard_time = limit + max(settings['hard_timeout_grace_s'], settings['hard_timeout_grace_fraction'] * limit)
    hard_mem = int(mem_mb * settings['hard_memory_factor'] * 1024 * 1024)
    interval = settings['sample_interval_s']
    base_dir = Path(args.base_dir).resolve() if args.base_dir else Path(main_manifest.get('base_dir', '.'))
    if not base_dir.is_absolute():
        base_dir = (COMPARISON / base_dir).resolve()
    diag_manifest = {
        'diagnostic': RUN_ID, 'configuration': 'current_repair', 'task_type': 'repair',
        'main_run': str(main_run), 'main_manifest_sha256': stamp_main['manifest_sha256'],
        'main_source_snapshot_sha256': snapshot_sha, 'python_executable': python, 'python_version': version,
        'time_limit': limit, 'memory_limit_mb': mem_mb, 'hard_time_limit_s': hard_time,
        'hard_memory_limit_bytes': hard_mem, 'sample_interval_s': interval,
        'change_costs': main_manifest.get('change_costs'), 'options': main_manifest.get('options', {}),
        'total_budget_s': args.total_budget, 'job_ids': [j['job_id'] for j in jobs],
        'instance_keys': [[j['instance']['instance_id'], 'repair', j['repeat']] for j in jobs],
    }
    manifest_hash = sha(json.dumps(diag_manifest, sort_keys=True).encode())
    if args.dry_run:
        print('\n'.join(diag_manifest['job_ids']))
        print(f'{len(jobs)} jobs; hard_time={hard_time}s hard_mem={hard_mem}', file=sys.stderr)
        return 0

    out = Path(args.output).resolve()
    if out.exists() and any(out.iterdir()):
        if not args.resume:
            print(f'refusing non-empty {out} without --resume', file=sys.stderr)
            return 2
        stored = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
        if stored.get('manifest_sha256') != manifest_hash:
            print('refusing --resume: diagnostic manifest differs', file=sys.stderr)
            return 2
    for sub in ('raw', 'schedules/first', 'schedules/final', 'logs', 'jobs', 'results'):
        (out / sub).mkdir(parents=True, exist_ok=True)
    if not (out / 'manifest.json').exists():
        diag_sums = copy_diag_source(out)
        live = live_source_check(main_manifest['accepted_source_sha256'])
        (out / 'environment.json').write_text(json.dumps({
            'created_utc': datetime.now(timezone.utc).isoformat(), 'platform': platform.platform(),
            'python_executable': python, 'python_version': version,
            'supervisor_python': sys.executable, 'supervisor_python_version': sys.version,
            'cpu_count': os.cpu_count(), 'main_environment': env_main,
            'main_source_snapshot_sha256': snapshot_sha,
            'diagnostic_source_sha256': diag_sums['combined_sha256'], 'diagnostic_source_files': diag_sums['files'],
            'live_product_files_match_main_accepted': live,
            'live_product_files_all_match': all(live.values()),
            'executed_code': 'main-v1 source_snapshot (solver/adapter/objectives) + diagnostic_source (observer/child)',
        }, indent=1, ensure_ascii=False), encoding='utf-8')
        (out / 'manifest.json').write_text(json.dumps({'manifest_sha256': manifest_hash, **diag_manifest},
                                                      indent=1, ensure_ascii=False), encoding='utf-8')
    progress_path = out / 'progress.json'
    progress = json.loads(progress_path.read_text(encoding='utf-8')) if progress_path.exists() else {
        'total_budget_s': args.total_budget, 'consumed_job_wall_s': 0.0, 'invocations': []}
    inv = {'started_utc': datetime.now(timezone.utc).isoformat(), 'jobs_run': 0, 'stop_reason': None}
    progress['invocations'].append(inv)
    raw = out / 'raw' / 'current_repair_first_incumbent.jsonl'
    done = set()
    if raw.exists():
        done = {json.loads(line)['job_id'] for line in raw.read_text(encoding='utf-8').splitlines() if line.strip()}

    sys.path.insert(0, str(main_run / 'source_snapshot' / 'algorithm-comparison'))
    from common import memory  # snapshot copy: same process-tree probes as main-v1

    child = out / 'diagnostic_source' / 'child.py'
    remaining = [j for j in jobs if j['job_id'] not in done]
    for job in jobs:
        if job['job_id'] in done:
            continue
        if args.max_jobs is not None and inv['jobs_run'] >= args.max_jobs:
            inv['stop_reason'] = 'max_jobs_reached'
            break
        if progress['consumed_job_wall_s'] + hard_time + 0.5 > args.total_budget:
            inv['stop_reason'] = 'total_budget_exhausted'
            break
        job_start = time.perf_counter()
        verify_main_snapshot(main_run)
        diag_sha = verify_diag_source(out)
        safe = job['job_id']
        spec = {**job, 'run_id': RUN_ID, 'snapshot_root': str(main_run / 'source_snapshot'),
                'base_dir': str(base_dir), 'time_limit': limit, 'memory_limit_mb': mem_mb,
                'change_costs': main_manifest.get('change_costs'), 'options': main_manifest.get('options', {}),
                'first_schedule_path': str(out / 'schedules' / 'first' / f'{safe}.csv'),
                'first_schedule_path_rel': f'schedules/first/{safe}.csv',
                'final_schedule_path': str(out / 'schedules' / 'final' / f'{safe}.csv'),
                'final_schedule_path_rel': f'schedules/final/{safe}.csv',
                'result_path': str(out / 'results' / f'{safe}.json')}
        job_path = out / 'jobs' / f'{safe}.json'
        job_path.write_text(json.dumps(spec, indent=1, ensure_ascii=False), encoding='utf-8')
        Path(spec['result_path']).unlink(missing_ok=True)
        info = monitor([python, str(child), '--job', str(job_path)], str(child.parent),
                       out / 'logs' / f'{safe}.out', out / 'logs' / f'{safe}.err', hard_time, hard_mem, interval,
                       memory)
        result_file = Path(spec['result_path'])
        if info['kill_reason'] is None and result_file.exists():
            res = json.loads(result_file.read_text(encoding='utf-8'))
        else:
            reason = info['kill_reason'] or 'worker_crash'
            res = {'child_error': None, 'first_captured': None, 'first': None,
                   'final': {'status': 'MEMORY_LIMIT' if reason == 'hard_memory_kill' else
                             'TIMEOUT' if reason == 'hard_timeout_kill' else 'ERROR',
                             'termination_reason': reason, 'solution_found': False},
                   'notes': 'killed by watchdog: no result file; any first incumbent inside the child is lost'}
        inst = job['instance']
        row = {'run_id': RUN_ID, 'job_id': job['job_id'], 'instance_id': inst['instance_id'],
               'dataset_origin': inst.get('dataset_origin'), 'dataset_hash': inst.get('dataset_hash'),
               'tier': inst.get('tier'), 'family': inst.get('family'), 'expected': inst.get('expected'),
               'seed': inst.get('seed'), 'task_type': 'repair', 'configuration': 'current_repair',
               'algorithm': 'current_repair', 'heuristic': None, 'repeat': job['repeat'],
               'order_index': job['order_index'], 'time_limit': limit, 'memory_limit_mb': mem_mb,
               **res, 'total_wall_time': info['wall'], 'sampled_process_rss_bytes': info['sampled_peak'],
               'sampled_rss_interval_s': interval, 'sampled_process_tree_size': info['tree_size'],
               'watchdog_kill_reason': info['kill_reason'], 'child_returncode': info['returncode'],
               'code_version': {'main_source_snapshot_sha256': snapshot_sha, 'diagnostic_source_sha256': diag_sha},
               'environment': 'environment.json'}
        with open(raw, 'a', encoding='utf-8') as handle:
            handle.write(json.dumps(row, ensure_ascii=False, default=str) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
        progress['consumed_job_wall_s'] += time.perf_counter() - job_start
        inv['jobs_run'] += 1
        remaining = [j for j in remaining if j['job_id'] != job['job_id']]
        progress_path.write_text(json.dumps(progress, indent=1), encoding='utf-8')
        first = res.get('first') or {}
        print(f"{job['job_id']}: final={res.get('final', {}).get('status')} first={first.get('objective_exact')} "
              f"t_first={first.get('native_first_solution_seconds')} wall={info['wall']:.2f}s", flush=True)
    inv['stop_reason'] = inv['stop_reason'] or ('complete' if not remaining else 'filtered')
    inv['remaining_jobs'] = len(remaining)
    inv['wrapper_wall_s'] = time.perf_counter() - wrapper_start
    progress['wrapper_wall_s_total'] = sum(i.get('wrapper_wall_s', 0) for i in progress['invocations'])
    inv['finished_utc'] = datetime.now(timezone.utc).isoformat()
    progress_path.write_text(json.dumps(progress, indent=1), encoding='utf-8')
    sys.path.insert(0, str(HERE))
    from summarize import summarize
    summarize(out)
    print(f"stop_reason={inv['stop_reason']} remaining={len(remaining)} "
          f"consumed_job_wall={progress['consumed_job_wall_s']:.2f}s wrapper={inv['wrapper_wall_s']:.2f}s")
    return 0


if __name__ == '__main__':
    sys.exit(main())
