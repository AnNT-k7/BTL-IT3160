"""Freeze a CB-CTT manifest; this command DOES NOT run any experiments.

Examples (from algorithm-comparison):
  python experiments/prepare_cbctt.py --suite tiny --run-id ud2-tiny-v1 --time-limit 2 --repeats 3
  python experiments/prepare_cbctt.py --suite all --run-id ud2-coverage-v1 --time-limit 2 --repeats 1
  python experiments/prepare_cbctt.py --suite comp --run-id ud2-comp-v1 --time-limit 10 --repeats 5
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common import paths
from experiments.manifest import expand_jobs
from timetable_ai.cbctt import load_cbctt

DATA = paths.WORKSPACE_ROOT / 'data-collected'
ALGORITHMS = ['generate_and_test', 'bfs', 'dfs', 'ucs', 'astar_informed', 'greedy_informed',
              'current_feasibility_baseline', 'current_feasibility', 'current_with_local_improvement',
              'csp_mrv_fc', 'csp_mrv_fc_lcv', 'csp_mac', 'csp_mac_lcv', 'hill_climbing',
              'simulated_annealing', 'local_beam', 'genetic_algorithm', 'min_conflicts',
              'current_bnb_empty_previous']


def fixtures(directory):
    """Explicit synthetic unit fixtures, kept separate from the real 76 instances."""
    base = '''Name: {name}
Courses: 2
Rooms: 2
Days: 1
Periods_per_day: {periods}
Curricula: 2
Min_Max_Daily_Lectures: 2 5
UnavailabilityConstraints: 0
RoomConstraints: 0
COURSES:
A T1 1 1 20 0
B T2 1 1 5 0
ROOMS:
R1 10 0
R2 30 0
CURRICULA:
C1 2 A B
C2 1 A
UNAVAILABILITY_CONSTRAINTS:
ROOM_CONSTRAINTS:
END.
'''
    directory.mkdir(parents=True, exist_ok=True)
    for name, periods in [('tiny_quality', 3), ('tiny_unsat', 1)]:
        p = directory / (name + '.ectt')
        text = base.format(name=name, periods=periods)
        if p.exists() and p.read_text(encoding='utf-8') != text:
            raise ValueError(f'Fixture modified: {p}')
        if not p.exists():
            p.write_text(text, encoding='utf-8', newline='\n')
    return [directory / 'tiny_quality.ectt', directory / 'tiny_unsat.ectt']


def create_manifest(suite, run_id, time_limit, memory_limit_mb, repeats, seed=3160, data_root=DATA,
                    configurations=None):
    if suite not in ('tiny', 'all', 'comp'):
        raise ValueError('unknown suite')
    if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', run_id) or repeats < 1 or seed < 0
            or not math.isfinite(time_limit) or time_limit <= 0
            or not math.isfinite(memory_limit_mb) or memory_limit_mb <= 0):
        raise ValueError('invalid run id, seed, repetitions or resource budget')
    data_root = Path(data_root)
    if suite == 'tiny':
        files = fixtures(data_root / '08-cbctt-2026/verification-fixtures')
    else:
        base = data_root / '08-cbctt-2026/instances'
        files = sorted((base / 'comp').glob('*.ectt')) if suite == 'comp' else sorted(base.rglob('*.ectt'))
        expected = 19 if suite == 'comp' else 76
        if len(files) != expected:
            raise ValueError(f'{suite} requires exactly {expected} raw instances, found {len(files)}')
    instances = []
    for file in files:
        problem = load_cbctt(file)
        relative = file.relative_to(data_root / '08-cbctt-2026').as_posix()
        try:
            input_path = os.path.relpath(file.resolve(), ROOT).replace('\\', '/')
        except ValueError:  # Windows source and repository can be on different drives.
            input_path = file.resolve().as_posix()
        instances.append(dict(instance_id=relative.removesuffix('.ectt').replace('/', '__'),
            task_type='fresh', input_path=input_path,
            input_format='ectt', dataset_origin='synthetic_verification' if suite == 'tiny' else 'author_raw',
            tier=suite, family=file.parent.name, expected='UNSAT' if file.stem == 'tiny_unsat' else 'UNKNOWN',
            dataset_hash=hashlib.sha256(file.read_bytes()).hexdigest(), dataset_hash_format='sha256-file',
            lectures=len(problem.sessions), courses=int(problem.metadata['header']['Courses']),
            normalization_log=problem.metadata['normalizations']))
    return dict(manifest_version=1, run_id=run_id, base_dir='.', instances=instances,
                configurations=list(configurations or ALGORITHMS), time_limit=time_limit,
                memory_limit_mb=memory_limit_mb, repeats=repeats, seed=seed, rotate_order_by_repeat=True,
                options={'max_steps': 10000, 'restarts': 10, 'beam_width': 10,
                         'population_size': 30, 'mutation_rate': 0.1},
                protocol={'formulation': 'ud2', 'suite': suite, 'loading_counts_toward_budget': True,
                          'outcome': 'coverage first; matched-instance quality second',
                          'quality_weights': dict(room_capacity=1, room_stability=1,
                                                  min_working_days=5, isolated_lectures=2)})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--suite', choices=['tiny', 'all', 'comp'], required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--time-limit', type=float, required=True)
    parser.add_argument('--memory-limit-mb', type=float, default=512)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--seed', type=int, default=3160)
    parser.add_argument('--configs', nargs='+', choices=ALGORITHMS)
    args = parser.parse_args(argv)
    out = DATA / '05-results/cbctt-comparison/manifests' / (args.run_id + '.json')
    if out.exists():
        parser.error(f'Refusing existing manifest: {out}')
    manifest = create_manifest(args.suite, args.run_id, args.time_limit, args.memory_limit_mb,
                               args.repeats, args.seed, configurations=args.configs)
    jobs = expand_jobs(manifest, args.run_id)
    if not jobs:
        raise ValueError('empty experiment')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('x', encoding='utf-8') as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write('\n')
    print(f'{out}: {len(manifest["instances"])} instances, {len(jobs)} jobs; no experiments started')
    print(f'Upper nominal search budget: {len(jobs) * args.time_limit / 60:.1f} minutes, excluding process overhead')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
