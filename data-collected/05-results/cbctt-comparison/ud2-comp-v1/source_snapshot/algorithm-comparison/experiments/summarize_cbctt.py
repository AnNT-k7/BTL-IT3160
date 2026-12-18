"""Summarize a completed UD2 run without mixing different datasets or budgets.

No experiment is launched. Writes tables/UD2_comparison.{md,csv}, paired quality
and pairwise comparison CSVs. Refuses incomplete runs unless --allow-partial.
"""
import argparse
import csv
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.summarize_results import load_rows, write_raw_csv
from experiments.run_benchmarks import verify_snapshot
from experiments.manifest import expand_jobs


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def tables(rows):
    groups = {}
    for row in rows:
        groups.setdefault(row['configuration'], []).append(row)
    keys = {(r['instance_id'], r['repeat']) for r in rows}
    by_key = {(r['configuration'], r['instance_id'], r['repeat']): r for r in rows}
    names = sorted(groups)
    matched = [k for k in keys if all(by_key.get((name, *k), {}).get('solution_found') for name in names)]
    best = {k: min(by_key[(name, *k)]['utility_penalty'] for name in names) for k in matched}
    comparison = []
    for name, runs in groups.items():
        solved = [r for r in runs if r.get('solution_found')]
        pair = [by_key[(name, *k)] for k in matched]
        costs = [r['utility_penalty'] for r in pair]
        comparison.append(dict(algorithm=name, runs=len(runs), valid_runs=len(solved),
            success_rate=len(solved) / len(runs), instances=len({r['instance_id'] for r in runs}),
            instances_solved_at_least_once=len({r['instance_id'] for r in solved}),
            median_first_solution_seconds=median(r.get('time_to_first_solution') for r in solved),
            median_total_wall_seconds=median(r.get('total_wall_time') for r in runs),
            matched_cases_all_algorithms=len(matched), median_ud2_cost_matched=median(costs),
            mean_ud2_cost_matched=statistics.fmean(costs) if costs else None,
            best_observed_hits_matched=sum(by_key[(name, *k)]['utility_penalty'] == best[k] for k in matched),
            OPTIMAL=sum(r['status'] == 'OPTIMAL' for r in runs),
            UNSAT=sum(r['status'] == 'UNSAT' for r in runs),
            TIMEOUT=sum(r['status'] == 'TIMEOUT' for r in runs),
            MEMORY_LIMIT=sum(r['status'] == 'MEMORY_LIMIT' for r in runs),
            NO_SOLUTION=sum(r['status'] == 'NO_SOLUTION' for r in runs),
            ERROR_OR_INVALID=sum(r['status'] in ('ERROR', 'INVALID_INPUT') for r in runs),
            median_peak_rss_bytes=median(r.get('sampled_process_rss_bytes') for r in runs)))
    comparison.sort(key=lambda r: (-r['success_rate'], -r['instances_solved_at_least_once'],
                                  r['median_first_solution_seconds'] if r['median_first_solution_seconds'] is not None else float('inf'), r['algorithm']))
    pairwise = []
    for a in names:
        for b in names:
            if a >= b:
                continue
            both = [k for k in keys if by_key.get((a, *k), {}).get('solution_found')
                    and by_key.get((b, *k), {}).get('solution_found')]
            ac = [by_key[(a, *k)]['utility_penalty'] for k in both]
            bc = [by_key[(b, *k)]['utility_penalty'] for k in both]
            pairwise.append(dict(a=a, b=b, cases_both_solved=len(both),
                                 a_lower_cost=sum(x < y for x, y in zip(ac, bc)),
                                 tied=sum(x == y for x, y in zip(ac, bc)),
                                 b_lower_cost=sum(x > y for x, y in zip(ac, bc))))
    return comparison, pairwise


def write_csv(path, rows):
    if not rows:
        return
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def instance_variation(rows):
    groups = {}
    for row in rows:
        groups.setdefault((row['configuration'], row['instance_id']), []).append(row)
    result = []
    for (name, instance), runs in sorted(groups.items()):
        costs = [r['utility_penalty'] for r in runs if r.get('solution_found')]
        result.append(dict(algorithm=name, instance=instance, runs=len(runs), valid_runs=len(costs),
                           seeds=json.dumps([r.get('seed') for r in sorted(runs, key=lambda r: r['repeat'])]),
                           best_cost_valid=min(costs) if costs else None,
                           mean_cost_valid=statistics.fmean(costs) if costs else None,
                           median_cost_valid=median(costs),
                           cost_stddev_valid_population=statistics.pstdev(costs) if len(costs) >= 2 else None))
    return result


def summarize(run, allow_partial=False):
    run = Path(run)
    stamp = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    if stamp['manifest'].get('protocol', {}).get('formulation') != 'ud2':
        raise ValueError('This report requires a CB-CTT manifest from prepare_cbctt.py')
    snapshot = verify_snapshot(run)
    rows = load_rows(run)
    expected = set(stamp['job_ids'])
    planned = {job['job_id']: job for job in expand_jobs(stamp['manifest'], stamp.get('run_id', run.name))}
    if expected != set(planned):
        raise ValueError('Run was filtered outside its manifest; prepare an explicit narrower manifest instead')
    found = [r['job_id'] for r in rows]
    if len(found) != len(set(found)) or set(found) - expected:
        raise ValueError('Duplicate or unexpected jobs in raw results')
    missing = expected - set(found)
    if missing and not allow_partial:
        raise ValueError(f'Incomplete run: {len(missing)} missing jobs; resume first, or use --allow-partial')
    if not rows:
        raise ValueError('No results to summarize')
    for row in rows:
        job = planned[row['job_id']]
        if (row['configuration'] != job['configuration'] or row['instance_id'] != job['instance']['instance_id']
                or row['repeat'] != job['repeat'] or row['time_limit'] != job['time_limit']
                or row['memory_limit_mb'] != job['memory_limit_mb']):
            raise ValueError(f'Raw job identity/resource mismatch: {row["job_id"]}')
        if (row.get('code_version') or {}).get('source_snapshot_sha256') != snapshot:
            raise ValueError(f'Mixed code snapshots: {row["job_id"]}')
        if row.get('dataset_hash_verified') is False:
            raise ValueError(f'Dataset changed after manifest preparation: {row["job_id"]}')
        if row.get('solution_found'):
            check = row.get('independent_validation') or {}
            if not check.get('feasible') or check.get('cost') != row.get('utility_penalty'):
                raise ValueError(f'Unverified UD2 solution: {row["job_id"]}')
    comparison, pairwise = tables(rows)
    write_raw_csv(run)
    folder = run / 'tables'
    folder.mkdir(exist_ok=True)
    write_csv(folder / 'UD2_comparison.csv', comparison)
    write_csv(folder / 'UD2_pairwise_quality.csv', pairwise)
    write_csv(folder / 'UD2_by_instance.csv', instance_variation(rows))
    protocol = stamp['manifest']
    lines = ['# CB-CTT/UD2 algorithm comparison', '',
             f'Status: {"PARTIAL" if missing else "COMPLETE"}; {len(rows)}/{len(expected)} jobs.',
             f'Suite: {protocol["protocol"]["suite"]}; search budget: {protocol["time_limit"]} s; '
             f'memory: {protocol["memory_limit_mb"]} MiB; repeats: {protocol["repeats"]}.', '',
             '| Algorithm | Valid runs | Rate | Instances solved | Median first solution (s) | Matched cases | Median UD2 cost (matched) | Timeout | Memory | Errors |',
             '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    def fmt(value):
        return 'N/A' if value is None else f'{value:.5g}' if isinstance(value, float) else str(value)
    for r in comparison:
        lines.append('| ' + ' | '.join([r['algorithm'], f'{r["valid_runs"]}/{r["runs"]}',
            f'{r["success_rate"]:.1%}', f'{r["instances_solved_at_least_once"]}/{r["instances"]}',
            fmt(r['median_first_solution_seconds']), str(r['matched_cases_all_algorithms']),
            fmt(r['median_ud2_cost_matched']), str(r['TIMEOUT']), str(r['MEMORY_LIMIT']),
            str(r['ERROR_OR_INVALID'])]) + ' |')
    lines += ['', 'Coverage is ranked first. Quality uses the SAME (instance, repeat) cases solved by every algorithm.',
              'If no all-algorithm matched cases exist, cost is N/A; use UD2_pairwise_quality.csv for pairwise overlap.',
              'All repeats are retained. Failures stay in denominators. No cost median over differing instance sets is used.',
              'Lower cost is better. Best observed is not an optimality proof. A short-budget ranking is not a universal winner.',
              'First-solution timing includes loading for UD2. Total wall time includes interpreter startup and post-validation.',
              'Native C++ reference runs with other resource rules must be reported separately.']
    if missing:
        lines += ['', '**PARTIAL RUN: do not draw a final success ranking until all planned jobs finish.**']
    output = folder / 'UD2_comparison.md'
    output.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(output)
    return comparison, pairwise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--allow-partial', action='store_true')
    args = parser.parse_args()
    summarize(args.run, args.allow_partial)


if __name__ == '__main__':
    main()
