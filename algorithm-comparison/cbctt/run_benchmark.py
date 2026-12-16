"""Run the CB-CTT benchmark: every instance x algorithm (x seed), same evaluator,
same wall-clock limit, one solver thread per run, each run in its own process.

From ``algorithm-comparison``::

    python -m cbctt.run_benchmark --time-limit 120 --jobs 3
    python -m cbctt.run_benchmark --instances comp01 comp05 --algorithms cpsat tabu --time-limit 10

Finished runs (``runs/<instance>__<algorithm>__s<seed>.json``) are skipped, so an
interrupted benchmark resumes where it stopped; ``--force`` reruns them. A run that
exceeds ``time-limit + grace`` is killed and recorded as ``KILLED``. All records
are collected into ``results.csv``.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .worker import ALGORITHMS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
DEFAULT_INSTANCES = ROOT / 'data-collected' / '05-cbctt-itc2007' / 'instances'
DEFAULT_OUT = HERE / 'benchmark_results'
ORDER = ['cpsat', 'lns', 'tabu', 'domwdeg', 'milp']

CSV_FIELDS = ['instance', 'algorithm', 'seed', 'time_limit_s', 'threads', 'status', 'feasible',
              'hard', 'lectures', 'conflicts', 'availability', 'room_occupancy',
              'soft', 'room_capacity', 'min_working_days', 'curriculum_compactness', 'room_stability',
              'runtime_s', 'time_to_best_s', 'lower_bound', 'has_timetable', 'skipped_entries',
              'courses', 'lectures_required', 'rooms', 'periods', 'curricula', 'info']


def run_one(job, args, out):
    inst_path, algo, seed = job
    stem = f'{inst_path.stem}__{algo}__s{seed}'
    js, sol = out / 'runs' / f'{stem}.json', out / 'solutions' / f'{stem}.sol'
    if js.exists() and not args.force:
        return f'skip {stem}'
    cmd = [sys.executable, '-m', 'cbctt.worker', str(inst_path), algo,
           '--time-limit', str(args.time_limit), '--seed', str(seed), '--threads', str(args.threads),
           '--json', str(js), '--solution', str(sol)]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, cwd=HERE.parent, capture_output=True, text=True,
                              timeout=args.time_limit + args.grace)
        if proc.returncode != 0 or not js.exists():
            raise RuntimeError(proc.stderr[-2000:])
        return proc.stdout.strip()
    except (subprocess.TimeoutExpired, RuntimeError) as exc:
        killed = isinstance(exc, subprocess.TimeoutExpired)
        record = {'instance': inst_path.stem, 'algorithm': algo, 'seed': seed,
                  'time_limit_s': args.time_limit, 'threads': args.threads,
                  'status': 'KILLED' if killed else 'CRASHED',
                  'runtime_s': round(time.perf_counter() - t0, 3), 'has_timetable': False,
                  'feasible': False, 'info': {'error': str(exc)[-2000:]}}
        js.write_text(json.dumps(record, indent=1), encoding='utf-8')
        return f"{stem}: {record['status']}"


def collect(out: Path) -> Path:
    rows = []
    for js in sorted((out / 'runs').glob('*.json')):
        rec = json.loads(js.read_text(encoding='utf-8'))
        rec['info'] = json.dumps(rec.get('info', {}), separators=(',', ':'))
        rows.append(rec)
    rows.sort(key=lambda r: (r['instance'], ORDER.index(r['algorithm']) if r['algorithm'] in ORDER else 99,
                             r.get('seed', 0)))
    path = out / 'results.csv'
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--instances-dir', type=Path, default=DEFAULT_INSTANCES)
    ap.add_argument('--instances', nargs='*', help='instance ids (default: every .ctt in the folder)')
    ap.add_argument('--algorithms', nargs='*', default=ORDER, choices=sorted(ALGORITHMS))
    ap.add_argument('--seeds', nargs='*', type=int, default=[0])
    ap.add_argument('--time-limit', type=float, default=120.0, help='seconds per run (default 120)')
    ap.add_argument('--threads', type=int, default=1, help='solver threads per run (default 1)')
    ap.add_argument('--jobs', type=int, default=2, help='runs executed in parallel (default 2)')
    ap.add_argument('--grace', type=float, default=60.0, help='extra seconds before a run is killed')
    ap.add_argument('--out', type=Path, default=DEFAULT_OUT)
    ap.add_argument('--force', action='store_true', help='rerun finished runs')
    args = ap.parse_args(argv)

    paths = sorted(args.instances_dir.glob('*.ctt'))
    if args.instances:
        wanted = set(args.instances)
        paths = [p for p in paths if p.stem in wanted]
    (args.out / 'runs').mkdir(parents=True, exist_ok=True)
    (args.out / 'solutions').mkdir(parents=True, exist_ok=True)
    jobs = [(p, a, s) for p in paths for s in args.seeds for a in args.algorithms]
    print(f'{len(jobs)} runs, {args.time_limit}s each, {args.jobs} in parallel', flush=True)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for i, msg in enumerate(pool.map(lambda j: run_one(j, args, args.out), jobs), 1):
            print(f'[{i}/{len(jobs)}] {msg}', flush=True)
    print('CSV:', collect(args.out))


if __name__ == '__main__':
    main()
