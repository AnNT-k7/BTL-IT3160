"""CLI benchmark runner for CB-CTT (UD2) experiments across all 8 candidate algorithms."""
from __future__ import annotations

import argparse
import csv
import json
import platform
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from .model import parse_ectt
from .solvers import ALL_SOLVERS, run_solver


DEFAULT_DATASETS_DIR = Path(__file__).resolve().parents[1] / 'datasets'


def collect_instances(datasets_dir: Path, families: list[str] | None = None) -> list[Path]:
    fam_set = set(families) if families else None
    paths: list[Path] = []
    for sub in sorted(datasets_dir.iterdir()):
        if not sub.is_dir():
            continue
        if fam_set is not None and sub.name not in fam_set:
            continue
        paths.extend(sorted(sub.glob('*.ectt')))
        paths.extend(sorted(sub.glob('*.ctt')))
    return paths


def _run_one_instance(args_tuple: tuple[str, list[str], float, int]) -> tuple[str, list[dict]]:
    path_str, solvers, time_limit, seed = args_tuple
    inst = parse_ectt(path_str)
    rows: list[dict] = []
    for solver_name in solvers:
        res = run_solver(solver_name, inst, time_limit=time_limit, seed=seed)
        ver = res['verification'] or {}
        rows.append({
            'family': inst.family,
            'instance': inst.source_file,
            'courses': inst.num_courses,
            'lectures': inst.total_lectures,
            'rooms': inst.num_rooms,
            'periods': inst.periods,
            'curricula': inst.num_curricula,
            'solver': solver_name,
            'status': res['status'],
            'feasible': res['feasible'],
            'soft_cost': res['soft_cost'] if res['soft_cost'] is not None else '',
            'room_capacity': ver.get('room_capacity', ''),
            'min_working_days': ver.get('min_working_days', ''),
            'isolated_lectures': ver.get('isolated_lectures', ''),
            'room_stability': ver.get('room_stability', ''),
            'elapsed_seconds': res['elapsed_seconds'],
            'first_feasible_seconds': res['first_feasible_seconds'] if res['first_feasible_seconds'] is not None else '',
            'iterations': res['iterations'],
            'note': res.get('note', ''),
        })
    label = f'{inst.family}/{inst.source_file} (C={inst.num_courses}, L={inst.total_lectures}, R={inst.num_rooms})'
    return label, rows


def run_benchmark(
    datasets_dir: Path,
    output_dir: Path,
    solvers: list[str],
    time_limit: float,
    seed: int = 42,
    families: list[str] | None = None,
    workers: int = 1,
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    instance_paths = collect_instances(datasets_dir, families)
    rows: list[dict] = []

    t0_all = time.perf_counter()
    print(
        f'[CB-CTT Benchmark] {len(instance_paths)} instances x {len(solvers)} solvers '
        f'@ {time_limit}s (seed={seed}, workers={workers})',
        flush=True,
    )

    tasks = [(str(p), solvers, time_limit, seed) for p in instance_paths]
    completed = 0
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            future_map = {ex.submit(_run_one_instance, t): t[0] for t in tasks}
            for fut in as_completed(future_map):
                completed += 1
                label, inst_rows = fut.result()
                rows.extend(inst_rows)
                summary_line = ', '.join(
                    f"{r['solver']}={r['soft_cost'] if r['feasible'] else r['status']}"
                    for r in inst_rows
                )
                print(f'[{completed}/{len(tasks)}] {label}: {summary_line}', flush=True)
    else:
        for t in tasks:
            completed += 1
            label, inst_rows = _run_one_instance(t)
            rows.extend(inst_rows)
            summary_line = ', '.join(
                f"{r['solver']}={r['soft_cost'] if r['feasible'] else r['status']}"
                for r in inst_rows
            )
            print(f'[{completed}/{len(tasks)}] {label}: {summary_line}', flush=True)

    # Sort deterministically by (family, instance, solver order)
    solver_rank = {s: i for i, s in enumerate(solvers)}
    rows.sort(key=lambda r: (r['family'], r['instance'], solver_rank.get(r['solver'], 999)))

    csv_path = output_dir / 'cb_ctt_results.csv'
    fieldnames = list(rows[0].keys()) if rows else []
    with csv_path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    summary = build_summary(rows, solvers, time_limit, seed, time.perf_counter() - t0_all)
    summary_path = output_dir / 'cb_ctt_summary.json'
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f'\nSaved CSV -> {csv_path}\nSaved JSON -> {summary_path}', flush=True)
    return summary


def build_summary(rows: list[dict], solvers: list[str], time_limit: float, seed: int, total_wall: float) -> dict:
    best_per_inst: dict[str, int] = {}
    for r in rows:
        if r['feasible'] and r['soft_cost'] != '':
            inst_key = f"{r['family']}/{r['instance']}"
            c = int(r['soft_cost'])
            if inst_key not in best_per_inst or c < best_per_inst[inst_key]:
                best_per_inst[inst_key] = c

    def _agg(sub_rows: list[dict]) -> dict[str, dict]:
        out = {}
        n_inst = len({f"{r['family']}/{r['instance']}" for r in sub_rows})
        for s in solvers:
            srows = [r for r in sub_rows if r['solver'] == s]
            feas = [r for r in srows if r['feasible']]
            costs = [int(r['soft_cost']) for r in feas]
            opt_cnt = sum(1 for r in srows if r['status'] == 'OPTIMAL')
            wins = 0
            gaps = []
            for r in feas:
                key = f"{r['family']}/{r['instance']}"
                b = best_per_inst[key]
                c = int(r['soft_cost'])
                if c == b:
                    wins += 1
                gaps.append(c - b)
            first_times = [float(r['first_feasible_seconds']) for r in feas if r['first_feasible_seconds'] != '']
            out[s] = {
                'instances_total': n_inst,
                'feasible_count': len(feas),
                'feasible_rate': round(len(feas) / n_inst, 4) if n_inst else 0.0,
                'optimal_count': opt_cnt,
                'best_count': wins,
                'mean_cost_on_feasible': round(statistics.mean(costs), 2) if costs else None,
                'median_cost_on_feasible': round(statistics.median(costs), 2) if costs else None,
                'mean_gap_to_best': round(statistics.mean(gaps), 2) if gaps else None,
                'mean_first_feasible_s': round(statistics.mean(first_times), 4) if first_times else None,
            }
        return out

    comp_rows = [r for r in rows if r['family'] == 'comp']
    other_rows = [r for r in rows if r['family'] != 'comp']
    return {
        'environment': {
            'python': sys.version.split()[0],
            'platform': platform.platform(),
            'time_limit_seconds': time_limit,
            'seed': seed,
            'total_wall_seconds': round(total_wall, 2),
        },
        'overall': _agg(rows),
        'comp_itc2007': _agg(comp_rows),
        'other_families': _agg(other_rows),
        'best_per_instance': best_per_inst,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Run CB-CTT benchmark across candidate algorithms')
    parser.add_argument('--datasets', type=Path, default=DEFAULT_DATASETS_DIR)
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parents[1] / 'reports')
    parser.add_argument('--solvers', nargs='+', default=list(ALL_SOLVERS), choices=list(ALL_SOLVERS))
    parser.add_argument('--families', nargs='*', default=None)
    parser.add_argument('--time-limit', type=float, default=4.0)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--workers', type=int, default=1)
    args = parser.parse_args(argv)

    run_benchmark(
        datasets_dir=args.datasets,
        output_dir=args.output,
        solvers=args.solvers,
        time_limit=args.time_limit,
        seed=args.seed,
        families=args.families,
        workers=args.workers,
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
