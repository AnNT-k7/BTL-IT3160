"""Summarize all statuses and paired local optimization, with scale/difficulty charts."""

from data_paths import DATA_ROOT
import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = (DATA_ROOT / '05-results/application') / 'repair_audit'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, default=ROOT)
    args = parser.parse_args()
    root = args.input
    with (root / 'measurements.csv').open(encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    environment = json.loads((root / 'environment.json').read_text(encoding='utf-8'))
    groups = defaultdict(list)
    for row in rows:
        groups[(row['sessions'], row['difficulty'], row.get('room_count', '2'),
                row.get('overlap', 'high'), row['scenario'], row['algorithm'])].append(row)
    lines = ['# Experiment audit: measured snapshot', '',
             f"{len(rows)} rows; seeds {environment['seeds']}; repeats {environment['repeats']}; "
             f"budget {environment['time_limit']} seconds per method (zero_budget overrides to zero).",
             f"Room counts: {environment.get('room_counts', [2])}; group overlap profiles: {environment.get('overlaps', ['high'])}.",
             '', 'Exact Python sources are in source_snapshot; SHA-256, revision and environment are in environment.json. '
             'Each scenario input and previous timetable is saved as JSON; every method uses its matching input hash. '
             'Old result directories have been preserved.', '',
             'The open/tight simulated instances share teachers, groups and rooms across the entire problem. '
             'Tight instances add two-period sessions and restrict teacher availability around a planted feasible timetable. '
             'Combined incidents apply room, teacher and size changes together to one, two or three target sessions. '
             'Three seeds vary preferences and tight availability; two repeats measure the same input again, not independent datasets.',
             '', '## Results including failures', '',
             '| Sessions | Difficulty | Rooms | Overlap | Incident | Method | Feasible/total | UNSAT | TIMEOUT | ERROR | Timed out with incumbent | Changed mean (feasible) | Cost mean (feasible) | Utility mean (feasible) | Total mean ms (all) |',
             '|---:|---|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    def mean(selected, field):
        return sum(float(r[field]) for r in selected) / len(selected) if selected else None
    def fmt(value):
        return '—' if value is None else f'{value:.3f}'
    for key, selected in sorted(groups.items(), key=lambda item: (int(item[0][0]), *item[0][1:])):
        feasible = [r for r in selected if r['status'] == 'FEASIBLE']
        lines.append('| ' + ' | '.join([*key, f'{len(feasible)}/{len(selected)}',
                     *(str(sum(r['status'] == status for r in selected)) for status in ('UNSAT', 'TIMEOUT', 'ERROR')),
                     str(sum(r['status'] == 'FEASIBLE' and r['timed_out'] == 'True' for r in selected)),
                     *(fmt(mean(feasible, field)) for field in ('changed_sessions', 'change_cost', 'score')),
                     fmt(mean(selected, 'elapsed_seconds') * 1000)]) + ' |')
    local = [r for r in rows if r['algorithm'] == 'enhanced_local' and r['status'] == 'FEASIBLE']
    improved = sum(float(r['score']) < float(r['score_before_local']) for r in local)
    worse_changes = sum(float(r['changed_sessions']) > float(r['changed_before_local']) for r in local)
    lines += ['', '## Paired local optimization and interpretation', '',
              f'Local optimization improved utility in {improved}/{len(local)} feasible pairs; '
              f'it increased moved-session count in {worse_changes} pairs. It optimizes fresh-schedule utility, '
              'so it is not a repair-objective optimizer. Each local row starts from the exact enhanced row '
              'for that input/repeat and receives only its remaining total time budget.',
              '', 'Fresh solvers stop at first feasibility. Repair continues to prove/improve a lexicographic objective '
              '(moved sessions, additive change cost, utility). Total runtime therefore does not measure equal stopping conditions. '
              'First-solution and optimization times are separately retained. A TIMEOUT without a schedule is distinct '
              'from FEASIBLE with timed_out=True. optimal=True is a proof flag, not a quality guess.',
              '', 'All runtime means include failures. Quality means condition on feasibility and must be read alongside success rates. '
              'Zero-budget repair starts with a planted valid incumbent; that advantage is not evidence of faster search. '
              'Known locked-outage cases retain their lock and should be UNSAT with a positive search budget.',
              '', 'Limits: small synthetic inputs, only three input seeds and two timing repeats, one machine, no confidence intervals. '
              'Under concurrent IDE load, wall-clock deadlines may return different incumbents between repeats. '
              'Do not infer universal heuristic speedups or proven repair optimality from averages. '
              'The original independent-gadget benchmark is a different dataset and must not be pooled with this connected audit.',
              '', f"Live files changed during measurement: {environment['live_sources_changed_during_run']}. "
              'All measurements still use the saved imported source snapshot.',
              '', '![Changed sessions by size and difficulty](changes.svg)', '',
              '## Runtime detail', '',
              '| Method | Feasible/total | First solution mean ms (feasible) | Optimization mean ms (all) |',
              '|---|---:|---:|---:|']
    for algorithm in sorted({r['algorithm'] for r in rows}):
        selected = [r for r in rows if r['algorithm'] == algorithm]
        feasible = [r for r in selected if r['status'] == 'FEASIBLE']
        first = [r for r in feasible if r['first_solution_seconds'] not in ('', 'None')]
        lines.append(f"| {algorithm} | {len(feasible)}/{len(selected)} | "
                     f"{fmt(mean(first, 'first_solution_seconds') * 1000 if first else None)} | "
                     f"{fmt(mean(selected, 'optimization_seconds') * 1000)} |")
    paired = defaultdict(dict)
    for row in rows:
        key = tuple(row.get(k, '') for k in ('sessions', 'difficulty', 'room_count', 'overlap', 'seed', 'repeat', 'scenario'))
        paired[key][row['algorithm']] = row
    lines += ['', '## Paired heuristic slowdowns', '',
              'Only positive-budget pairs where both fresh solvers return FEASIBLE are compared; '
              'this excludes timeout/UNSAT pairs from a speed ratio rather than treating missing solutions as fast.', '',
              '| Method versus baseline | Common feasible pairs | Slower pairs | Median time ratio |',
              '|---|---:|---:|---:|']
    for method in ('mrv', 'mrv_degree', 'enhanced'):
        ratios = [float(methods[method]['elapsed_seconds']) / float(methods['baseline']['elapsed_seconds'])
                  for methods in paired.values() if methods['baseline']['status'] == methods[method]['status'] == 'FEASIBLE'
                  and float(methods['baseline']['budget']) > 0 and float(methods['baseline']['elapsed_seconds']) > 0]
        lines.append(f'| {method} | {len(ratios)} | {sum(value > 1 for value in ratios)} | '
                     f'{fmt(statistics.median(ratios) if ratios else None)} |')
    lines += ['', 'Heuristic bookkeeping can dominate on easy instances; pruning can help on scarce interacting cases. '
              'These measured paired ratios must be read together with the failure tables, without assuming a speedup.']
    (root / 'ANALYSIS.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="560" viewBox="0 0 1000 560">',
           '<rect width="1000" height="560" fill="white"/>',
           '<g font-family="Arial" fill="#172033"><text x="30" y="28" font-size="18">Mean moved sessions: room, teacher, size, combined incidents</text>',
           '<text x="30" y="50" font-size="12">Feasible runs only; pooled room/overlap profiles; labels feasible/total. Failure rates in ANALYSIS.md.</text>']
    for panel, difficulty in enumerate(('open', 'tight')):
        baseline = 245 + panel * 255
        svg.append(f'<text x="30" y="{baseline-170}" font-size="16">{difficulty}</text>')
        for index, count in enumerate((6, 12, 18)):
            for offset, algorithm in enumerate(('enhanced', 'enhanced_local', 'repair')):
                selected = [r for r in rows if int(r['sessions']) == count and r['difficulty'] == difficulty
                            and r['scenario'] in ('room', 'teacher', 'size', 'combined', 'combined_2', 'combined_3') and r['algorithm'] == algorithm]
                feasible = [r for r in selected if r['status'] == 'FEASIBLE']
                value = mean(feasible, 'changed_sessions')
                height = (value or 0) * 7
                x = 105 + index * 290 + offset * 85
                color = ('#4876c9', '#8c69bb', '#229477')[offset]
                svg += [f'<rect x="{x}" y="{baseline-height}" width="65" height="{height}" fill="{color}"/>',
                        f'<text x="{x}" y="{baseline-height-7}" font-size="11">{fmt(value)} ({len(feasible)}/{len(selected)})</text>',
                        f'<text x="{x}" y="{baseline+15}" font-size="10">{algorithm}</text>']
            svg.append(f'<text x="{105+index*290}" y="{baseline+35}" font-size="13">{count} sessions</text>')
    svg += ['</g></svg>']
    (root / 'changes.svg').write_text('\n'.join(svg), encoding='utf-8')
    print(f'Wrote analysis and chart for {len(rows)} measurements')


if __name__ == '__main__':
    main()
