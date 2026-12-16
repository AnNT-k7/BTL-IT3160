"""Aggregate raw JSONL of a run into CSV/Markdown tables and SVG figures.

    python experiments/summarize_results.py --run results/<run_id>

Writes (never touching raw/):
  raw/all_runs.csv, raw/<configuration>.csv       flat schema rows (N/A for None)
  tables/A_first_solution_<task>.{csv,md}         coverage/time-to-first/effort/memory
  tables/B_quality_<task>.{csv,md}                matched-instance quality, best-known hits
  tables/C_proof_<task>.{csv,md}                  OPTIMAL / UNSAT / undetermined counts
  tables/by_tier_<task>.csv                       same counts split by tier
  figures/*.svg                                   solved rate, median times, expansions
Conventions: timeouts/memory stops stay in denominators; medians of times-to-first
solution are over solved jobs only and labelled so; quality is compared on
instances solved by *all* compared configurations (coverage reported); "best-known"
is the best objective observed in this run, NOT an optimality gap unless an
OPTIMAL result exists for that instance (column optimum_known).
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.result_schema import FIELDS, csv_row  # noqa: E402

EXTRA_FIELDS = ('order_index', 'computed_input_hash', 'dataset_hash_verified', 'objective_component_names', 'native_optimal_flag',
                'numeric_exactness_ok', 'prune_infinite_h', 'first_schedule_path', 'improvement_budget',
                'optimization_wall_time', 'bound_prunes', 'core_pruned_values', 'hard_time_limit',
                'hard_memory_limit_bytes', 'worker_returncode', 'soft_memory_max_rss_seen', 'soft_memory_metric',
                'optimality_scope', 'validation_errors', 'search_options', 'uses_lcv', 'uses_ac3', 'dataset_seed',
                'loading_wall_time', 'input_normalizations', 'independent_validation')


def load_rows(run: Path) -> list:
    rows = []
    for path in sorted((run / 'raw').glob('*.jsonl')):
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                rows.append(json.loads(line))
    rows.sort(key=lambda r: (r.get('order_index') is None, r.get('order_index') or 0, r.get('job_id')))
    return rows


def _write_csv(path: Path, rows: list, fields) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_raw_csv(run: Path) -> None:
    rows = load_rows(run)
    fields = list(FIELDS) + list(EXTRA_FIELDS)
    flat = []
    for row in rows:
        out = csv_row(row)
        for key in EXTRA_FIELDS:
            value = row.get(key)
            out[key] = 'N/A' if value is None else (json.dumps(value) if isinstance(value, (list, dict, bool)) else value)
        flat.append(out)
    _write_csv(run / 'raw' / 'all_runs.csv', flat, fields)
    by_config = defaultdict(list)
    for row, out in zip(rows, flat):
        by_config[row['configuration']].append(out)
    for config, items in by_config.items():
        _write_csv(run / 'raw' / f'{config}.csv', items, fields)


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def fmt(value, digits=4):
    if value is None:
        return 'N/A'
    if isinstance(value, float):
        return f'{value:.{digits}g}'
    return str(value)


def _md_table(rows: list, fields: list) -> str:
    lines = ['| ' + ' | '.join(fields) + ' |', '|' + '---|' * len(fields)]
    for row in rows:
        lines.append('| ' + ' | '.join(fmt(row.get(f)) for f in fields) + ' |')
    return '\n'.join(lines) + '\n'


def _lex(row):
    value = row.get('objective')
    return tuple(value) if value is not None else None


def first_solution_table(rows: list) -> list:
    groups = defaultdict(list)
    for row in rows:
        groups[row['configuration']].append(row)
    out = []
    for config, items in groups.items():
        solved = [r for r in items if r.get('solution_found')]
        out.append({
            'configuration': config, 'jobs': len(items),
            'instances': len({r['instance_id'] for r in items}),
            'solved': len(solved), 'solved_rate': len(solved) / len(items) if items else None,
            'TIMEOUT': sum(r['status'] == 'TIMEOUT' for r in items),
            'MEMORY_LIMIT': sum(r['status'] == 'MEMORY_LIMIT' for r in items),
            'NO_SOLUTION': sum(r['status'] == 'NO_SOLUTION' for r in items),
            'ERROR_or_INVALID': sum(r['status'] in ('ERROR', 'INVALID_INPUT') for r in items),
            'median_time_to_first_solution_solved_only': median(r.get('time_to_first_solution') for r in solved),
            'median_search_wall_time_all_jobs': median(r.get('search_wall_time') for r in items),
            'median_total_wall_time_all_jobs': median(r.get('total_wall_time') for r in items),
            'median_expanded_nodes': median(r.get('expanded_nodes') for r in items),
            'median_generated_nodes': median(r.get('generated_nodes') for r in items),
            'median_attempted_assignments': median(r.get('attempted_assignments') for r in items),
            'median_max_frontier_size': median(r.get('max_frontier_size') for r in items),
            'median_peak_memory_bytes': median(r.get('peak_memory') for r in items),
            'median_sampled_process_rss_bytes': median(r.get('sampled_process_rss_bytes') for r in items),
            'hard_violations_total': sum(r.get('hard_violations') or 0 for r in items),
        })
    return out


def quality_table(rows: list) -> list:
    """Quality on instances solved by every configuration (first repeat present)."""
    first = {}
    for row in rows:
        key = (row['instance_id'], row['configuration'])
        if key not in first or row['repeat'] < first[key]['repeat']:
            first[key] = row
    configs = sorted({c for _i, c in first})
    instances = sorted({i for i, _c in first})
    best = {}
    optimum_known = {}
    for inst in instances:
        values = [_lex(first[(inst, c)]) for c in configs if (inst, c) in first and first[(inst, c)].get('solution_found')]
        best[inst] = min(values) if values else None
        optimum_known[inst] = any(first[(inst, c)].get('optimality_proven') for c in configs if (inst, c) in first)
    matched = [i for i in instances if all((i, c) in first and first[(i, c)].get('solution_found') for c in configs)]
    out = []
    for config in configs:
        solved = [i for i in instances if (i, config) in first and first[(i, config)].get('solution_found')]
        hits = [i for i in solved if _lex(first[(i, config)]) == best[i]]
        rows_m = [first[(i, config)] for i in matched]
        out.append({
            'configuration': config, 'instances': len([i for i in instances if (i, config) in first]),
            'solved_instances': len(solved), 'matched_instances_all_configs': len(matched),
            'best_known_hits_among_solved': len(hits),
            'best_known_hits_where_optimum_known': sum(optimum_known[i] for i in hits),
            'median_utility_matched': median(r.get('utility_penalty') for r in rows_m),
            'mean_utility_matched': (statistics.fmean([r['utility_penalty'] for r in rows_m]) if rows_m else None),
            'median_moved_sessions_matched': median(r.get('moved_sessions') for r in rows_m),
            'median_change_cost_matched': median(r.get('change_cost') for r in rows_m),
            'optimality_proven': sum(bool(first[(i, config)].get('optimality_proven')) for i in solved),
        })
    return out


def proof_table(rows: list) -> list:
    groups = defaultdict(list)
    for row in rows:
        groups[row['configuration']].append(row)
    out = []
    for config, items in groups.items():
        out.append({
            'configuration': config, 'jobs': len(items),
            'OPTIMAL': sum(r['status'] == 'OPTIMAL' for r in items),
            'FEASIBLE_no_proof': sum(r['status'] == 'FEASIBLE' for r in items),
            'UNSAT_proven': sum(r['status'] == 'UNSAT' for r in items),
            'undetermined_TIMEOUT': sum(r['status'] == 'TIMEOUT' for r in items),
            'undetermined_MEMORY_LIMIT': sum(r['status'] == 'MEMORY_LIMIT' for r in items),
            'undetermined_NO_SOLUTION': sum(r['status'] == 'NO_SOLUTION' for r in items),
            'ERROR_or_INVALID': sum(r['status'] in ('ERROR', 'INVALID_INPUT') for r in items),
            'expected_unsat_jobs': sum(str(r.get('expected', '')).startswith('UNSAT') for r in items),
            'contradictions_with_expected': sum(
                (str(r.get('expected', '')).startswith('UNSAT') and r.get('solution_found'))
                or (str(r.get('expected', '')).startswith('FEASIBLE') and r['status'] == 'UNSAT') for r in items),
        })
    return out


def tier_table(rows: list) -> list:
    groups = defaultdict(list)
    for row in rows:
        groups[(row.get('tier'), row['configuration'])].append(row)
    return [{'tier': tier, 'configuration': config, 'jobs': len(items),
             'solved': sum(bool(r.get('solution_found')) for r in items),
             'OPTIMAL': sum(r['status'] == 'OPTIMAL' for r in items),
             'UNSAT': sum(r['status'] == 'UNSAT' for r in items),
             'TIMEOUT': sum(r['status'] == 'TIMEOUT' for r in items),
             'MEMORY_LIMIT': sum(r['status'] == 'MEMORY_LIMIT' for r in items),
             'NO_SOLUTION': sum(r['status'] == 'NO_SOLUTION' for r in items),
             'median_search_wall_time_all_jobs': median(r.get('search_wall_time') for r in items)}
            for (tier, config), items in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), kv[0][1]))]


def bar_svg(title: str, labels: list, values: list, unit: str = '', log: bool = False) -> str:
    """Minimal dependency-free horizontal bar chart (N/A bars drawn as empty)."""
    import math
    width, left, bar_h, gap = 720, 230, 18, 6
    height = 50 + len(labels) * (bar_h + gap)
    finite = [v for v in values if v is not None and v > 0] or [1]
    top = max(finite)
    scale = (lambda v: math.log10(1 + v) / math.log10(1 + top)) if log else (lambda v: v / top if top else 0)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" font-family="sans-serif" '
             f'font-size="12"><rect width="100%" height="100%" fill="#ffffff"/>',
             f'<text x="10" y="20" font-size="14" font-weight="bold">{title}</text>']
    for i, (label, value) in enumerate(zip(labels, values)):
        y = 36 + i * (bar_h + gap)
        parts.append(f'<text x="{left - 6}" y="{y + 13}" text-anchor="end">{label}</text>')
        if value is None:
            parts.append(f'<text x="{left + 4}" y="{y + 13}" fill="#888">N/A</text>')
            continue
        w = max(1.0, (width - left - 90) * scale(value)) if value > 0 else 0
        parts.append(f'<rect x="{left}" y="{y}" width="{w:.1f}" height="{bar_h}" fill="#3b6ea8"/>')
        parts.append(f'<text x="{left + w + 4:.1f}" y="{y + 13}">{fmt(value)}{unit}</text>')
    parts.append('</svg>')
    return '\n'.join(parts)


def summarize(run: Path) -> None:
    write_raw_csv(run)
    rows = load_rows(run)
    tables, figures = run / 'tables', run / 'figures'
    tables.mkdir(exist_ok=True)
    figures.mkdir(exist_ok=True)
    for task in sorted({r['task_type'] for r in rows}):
        subset = [r for r in rows if r['task_type'] == task]
        for name, builder in (('A_first_solution', first_solution_table), ('B_quality', quality_table),
                              ('C_proof', proof_table)):
            data = builder(subset)
            if not data:
                continue
            _write_csv(tables / f'{name}_{task}.csv', data, data[0].keys())
            (tables / f'{name}_{task}.md').write_text(
                f'# {name} — task {task}\n\nSource: raw/*.jsonl of this run. See summarize_results.py docstring '
                f'for denominators/conventions.\n\n' + _md_table(data, list(data[0].keys())), encoding='utf-8')
        tiers = tier_table(subset)
        if tiers:
            _write_csv(tables / f'by_tier_{task}.csv', tiers, tiers[0].keys())
        first = first_solution_table(subset)
        labels = [r['configuration'] for r in first]
        (figures / f'solved_rate_{task}.svg').write_text(
            bar_svg(f'Solved rate (all jobs incl. timeouts) — {task}', labels, [r['solved_rate'] for r in first]),
            encoding='utf-8')
        (figures / f'median_time_to_first_solution_{task}.svg').write_text(
            bar_svg(f'Median time to first solution, SOLVED jobs only (s) — {task}', labels,
                    [r['median_time_to_first_solution_solved_only'] for r in first], ' s', log=True),
            encoding='utf-8')
        (figures / f'median_expanded_nodes_{task}.svg').write_text(
            bar_svg(f'Median expanded nodes, all jobs (log scale) — {task}', labels,
                    [r['median_expanded_nodes'] for r in first], log=True), encoding='utf-8')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--run', required=True)
    args = parser.parse_args(argv)
    summarize(Path(args.run))
    return 0


if __name__ == '__main__':
    sys.exit(main())
