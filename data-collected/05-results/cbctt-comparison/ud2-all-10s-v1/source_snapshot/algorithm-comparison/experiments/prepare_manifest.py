"""Write a run manifest from the dataset catalog with explicit filters.

    python experiments/prepare_manifest.py --output experiments/manifests/pilot.json \
        --tier tiny small --task-type fresh repair --configs bfs dfs ucs astar_zero \
        astar_informed greedy_informed current_feasibility current_with_local_improvement \
        current_repair --time-limit 0.5 --memory-limit-mb 128 --repeats 1

The chosen catalog entries are EMBEDDED in the manifest (``instances``, including
dataset_hash/file_sha256) together with explicit ``select.keys`` =
[instance_id, task_type], so the frozen manifest does not depend on a mutable catalog
and a shared instance id cannot re-include another task type. The worker re-verifies
every input hash. Refuses to overwrite an existing file and refuses 0 instances.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_CONFIGS = ['bfs', 'dfs', 'ucs', 'astar_zero', 'astar_informed', 'greedy_informed',
                   'current_feasibility', 'current_with_local_improvement', 'current_repair',
                   'generate_and_test', 'csp_mrv_fc', 'csp_mrv_fc_lcv', 'csp_mac', 'csp_mac_lcv',
                   'hill_climbing', 'simulated_annealing', 'local_beam', 'genetic_algorithm', 'min_conflicts']


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--catalog', default='../../data-collected/04-algorithm-comparison/datasets/dataset-catalog.json')
    parser.add_argument('--output', required=True)
    parser.add_argument('--run-id')
    parser.add_argument('--tier', nargs='*')
    parser.add_argument('--family', nargs='*')
    parser.add_argument('--task-type', nargs='*')
    parser.add_argument('--scope', nargs='*')
    parser.add_argument('--instance-ids', nargs='*')
    parser.add_argument('--configs', nargs='*', default=DEFAULT_CONFIGS)
    parser.add_argument('--time-limit', type=float, required=True)
    parser.add_argument('--memory-limit-mb', type=float)
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--seed', type=int, default=0)
    args = parser.parse_args(argv)

    catalog = json.loads((ROOT / args.catalog).read_text(encoding='utf-8'))
    chosen = []
    for entry in catalog['entries']:
        if args.instance_ids and entry['instance_id'] not in args.instance_ids:
            continue
        if args.tier and entry.get('tier') not in args.tier:
            continue
        if args.family and entry.get('family') not in args.family:
            continue
        if args.task_type and entry.get('task_type') not in args.task_type:
            continue
        if args.scope and entry.get('scope') not in args.scope:
            continue
        chosen.append(entry)
    if not chosen:
        print('no catalog entry matches the filters', file=sys.stderr)
        return 2
    ids = list(dict.fromkeys(e['instance_id'] for e in chosen))
    manifest = {
        'manifest_version': 1, 'run_id': args.run_id, 'base_dir': '.',
        'source_catalog': args.catalog,
        'source_catalog_sha256': __import__('hashlib').sha256((ROOT / args.catalog).read_bytes()).hexdigest(),
        'instances': chosen,
        'select': {'keys': [[e['instance_id'], e['task_type']] for e in chosen]},
        'configurations': args.configs, 'time_limit': args.time_limit,
        'memory_limit_mb': args.memory_limit_mb, 'repeats': args.repeats, 'rotate_order_by_repeat': True,
        'options': {}, 'seed': args.seed,
    }
    out = Path(args.output)
    if out.exists():
        print(f'refusing to overwrite {out}', file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding='utf-8')
    from experiments.manifest import expand_jobs, load_manifest
    jobs = expand_jobs(load_manifest(out), args.run_id or out.stem)
    print(f'{out}: {len(chosen)} task instances ({len(ids)} ids), {len(jobs)} jobs')
    return 0


if __name__ == '__main__':
    sys.exit(main())
