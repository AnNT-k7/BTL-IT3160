"""Run-manifest loading and deterministic job expansion.

Manifest (JSON; paths relative to ``base_dir``, default = algorithm-comparison/)::

    {
      "manifest_version": 1,
      "run_id": "pilot-001",                      # optional
      "base_dir": ".",                            # optional
      "catalog": "datasets/dataset-catalog.json", # optional source of instances
      "select": {"keys": [["id", "fresh"], ...],      # exact (instance_id, task_type)
                 "instance_ids": [...], "tier": [...], "task_type": [...],
                 "family": [...], "scope": [...], "dataset_origin": [...]},
      "instances": [ {catalog-like entry with instance_id, task_type,
                      input_path, previous_path, expected, ...}, ...],  # optional
      "configurations": ["bfs", "dfs", {"name": "current_feasibility",
                                         "task_types": ["fresh", "repair"]}],
      "time_limit": 1.0, "memory_limit_mb": 128, "repeats": 2,
      "rotate_order_by_repeat": true, "options": {}, "change_costs": null
    }

Every requested ``keys``/``instance_ids`` value must be found (unknown ids are an
error, never silently skipped). Frozen manifests written by prepare_manifest.py
embed the full instance entries (no catalog lookup) and explicit keys.

Every selected catalog entry is ONE task instance (it fixes ``task_type``); jobs are
(task instance x compatible configuration x repeat). Order: repeat-major, then
manifest instance order, then configuration order rotated by the repeat index.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_TASKS = {
    'bfs': ('fresh', 'repair'), 'dfs': ('fresh', 'repair'), 'ucs': ('fresh', 'repair'),
    'ucs_unit': ('fresh', 'repair'), 'astar_zero': ('fresh', 'repair'), 'astar_informed': ('fresh', 'repair'),
    'astar_informed_prune': ('fresh', 'repair'), 'greedy_informed': ('fresh', 'repair'),
    'greedy_informed_prune': ('fresh', 'repair'), 'greedy_zero': ('fresh', 'repair'),
    'current_feasibility': ('fresh',), 'current_feasibility_baseline': ('fresh',),
    'current_with_local_improvement': ('fresh',), 'current_repair': ('repair',),
    'current_bnb_empty_previous': ('fresh',),
}
ALLOWED_TASKS = dict(DEFAULT_TASKS, current_feasibility=('fresh', 'repair'),
                     current_feasibility_baseline=('fresh', 'repair'))
from algorithms.extended import NAMES as EXTENDED
DEFAULT_TASKS.update({name: ('fresh', 'repair') for name in EXTENDED})
ALLOWED_TASKS.update({name: ('fresh', 'repair') for name in EXTENDED})
REQUIRED_INSTANCE_KEYS = ('instance_id', 'task_type', 'input_path')


def load_manifest(path: Path) -> dict:
    manifest = json.loads(Path(path).read_text(encoding='utf-8'))
    if manifest.get('manifest_version') != 1:
        raise ValueError('manifest_version must be 1')
    manifest.setdefault('base_dir', '.')
    manifest['_manifest_dir'] = str(Path(path).resolve().parent)
    return manifest


def _base_dir(manifest: dict) -> Path:
    base = Path(manifest.get('base_dir', '.'))
    return base if base.is_absolute() else (ROOT / base).resolve()


def select_instances(manifest: dict) -> list:
    base = _base_dir(manifest)
    entries = []
    if manifest.get('catalog'):
        catalog = json.loads((base / manifest['catalog']).read_text(encoding='utf-8'))
        entries.extend(catalog['entries'])
    entries.extend(manifest.get('instances', []))
    select = manifest.get('select') or {}
    ids = select.get('instance_ids')
    keys = [tuple(k) for k in select['keys']] if 'keys' in select else None
    available_ids = {e['instance_id'] for e in entries}
    available_keys = {(e['instance_id'], e['task_type']) for e in entries}
    if ids is not None and set(ids) - available_ids:
        raise ValueError(f'unknown instance_ids: {sorted(set(ids) - available_ids)}')
    if keys is not None and set(keys) - available_keys:
        raise ValueError(f'unknown (instance_id, task_type) keys: {sorted(set(keys) - available_keys)}')
    out = []
    for entry in entries:
        if ids is not None and entry['instance_id'] not in ids:
            continue
        if keys is not None and (entry['instance_id'], entry['task_type']) not in keys:
            continue
        if any(key in select and entry.get(key) not in select[key]
               for key in ('tier', 'task_type', 'family', 'scope', 'dataset_origin', 'expected')):
            continue
        missing = [k for k in REQUIRED_INSTANCE_KEYS if not entry.get(k)]
        if missing:
            raise ValueError(f'instance {entry.get("instance_id")}: missing {missing}')
        if entry['task_type'] == 'repair' and not entry.get('previous_path'):
            raise ValueError(f'repair instance {entry["instance_id"]} has no previous_path')
        out.append(entry)
    if keys is not None:  # keep the manifest's explicit order
        order = {key: i for i, key in enumerate(keys)}
        out.sort(key=lambda e: order[(e['instance_id'], e['task_type'])])
    elif ids is not None:
        order = {iid: i for i, iid in enumerate(ids)}
        out.sort(key=lambda e: (order[e['instance_id']], e['task_type']))
    keys = [(e['instance_id'], e['task_type']) for e in out]
    if len(keys) != len(set(keys)):
        raise ValueError('duplicate (instance_id, task_type) in selection')
    return out


def configurations(manifest: dict) -> list:
    from common.api import CONFIGURATIONS
    out = []
    for item in manifest['configurations']:
        spec = {'name': item} if isinstance(item, str) else dict(item)
        name = spec['name']
        if name not in CONFIGURATIONS:
            raise ValueError(f'unknown configuration {name!r}')
        tasks = tuple(spec.get('task_types', DEFAULT_TASKS[name]))
        bad = set(tasks) - set(ALLOWED_TASKS[name])
        if bad:
            raise ValueError(f'{name} cannot run task types {sorted(bad)}')
        algorithm, heuristic, _prune = CONFIGURATIONS[name]
        out.append({'name': name, 'task_types': tasks, 'algorithm': algorithm, 'heuristic': heuristic,
                    'options': spec.get('options', {})})
    return out


def expand_jobs(manifest: dict, run_id: str) -> list:
    base = _base_dir(manifest)
    instances = select_instances(manifest)
    configs = configurations(manifest)
    repeats = int(manifest.get('repeats', 1))
    rotate = manifest.get('rotate_order_by_repeat', True)
    jobs = []
    for repeat in range(repeats):
        shift = repeat % len(configs) if rotate and configs else 0
        ordered = configs[shift:] + configs[:shift]
        for inst in instances:
            for config in ordered:
                if inst['task_type'] not in config['task_types']:
                    continue
                options = {**manifest.get('options', {}), **config['options']}
                # Explicit seed stays fixed; otherwise repeats get deterministic distinct seeds.
                if config['name'] in EXTENDED or manifest.get('protocol', {}).get('formulation') == 'ud2':
                    options.setdefault('seed', int(manifest.get('seed', 0)) + repeat)
                jobs.append({
                    'job_id': f"{inst['instance_id']}__{inst['task_type']}__{config['name']}__r{repeat}",
                    'run_id': run_id, 'instance': inst, 'base_dir': str(base),
                    'configuration': config['name'], 'algorithm': config['algorithm'],
                    'heuristic': None,  # fixed by the configuration name
                    'task_type': inst['task_type'], 'repeat': repeat, 'order_index': len(jobs),
                    'time_limit': inst.get('time_limit', manifest.get('time_limit')),
                    'memory_limit_mb': inst.get('memory_limit_mb', manifest.get('memory_limit_mb')),
                    'change_costs': manifest.get('change_costs'), 'options': options,
                    **({k: manifest[k] for k in ('debug_sleep', 'debug_allocate_mb', 'debug_hold')
                        if k in manifest}),
                })
    return jobs
