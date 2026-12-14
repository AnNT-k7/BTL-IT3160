"""Flatten first-incumbent diagnostic rows to CSV and a Markdown summary.

Values not measured / not applicable are written as N/A (never 0).
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

FIRST_KEYS = ('objective_exact', 'moved_sessions', 'change_cost', 'day_changes', 'time_changes', 'room_changes',
              'added_sessions', 'removed_sessions', 'utility_penalty', 'late_periods', 'student_gaps',
              'preference_penalty', 'core_score_total', 'hard_violations', 'complete_session_ids',
              'observed_score_equals_recomputed', 'native_first_solution_seconds',
              'observer_first_seconds_since_solve_call', 'first_equals_final', 'improved_to_final', 'schedule_path')
FINAL_KEYS = ('status', 'termination_reason', 'solution_found', 'optimality_proven', 'infeasibility_proven',
              'objective_exact', 'moved_sessions', 'change_cost', 'utility_penalty', 'hard_violations',
              'time_to_first_solution', 'search_wall_time', 'schedule_path')
ID_KEYS = ('run_id', 'job_id', 'instance_id', 'tier', 'family', 'expected', 'repeat', 'order_index',
           'dataset_hash', 'first_captured', 'score_calls_observed', 'observer_first_call_overhead_s',
           'diagnostic_solve_wall_s', 'total_wall_time', 'sampled_process_rss_bytes', 'peak_memory',
           'memory_metric', 'watchdog_kill_reason', 'child_error')


def na(value):
    if value is None:
        return 'N/A'
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return value


def flatten(row: dict) -> dict:
    out = {k: na(row.get(k)) for k in ID_KEYS}
    first = row.get('first') or {}
    final = row.get('final') or {}
    out.update({f'first_{k}': na(first.get(k)) for k in FIRST_KEYS})
    out.update({f'final_{k}': na(final.get(k)) for k in FINAL_KEYS})
    return out


def summarize(run: Path) -> None:
    raw = run / 'raw' / 'current_repair_first_incumbent.jsonl'
    if not raw.exists():
        return
    rows = [json.loads(line) for line in raw.read_text(encoding='utf-8').splitlines() if line.strip()]
    rows.sort(key=lambda r: r['order_index'])
    flat = [flatten(r) for r in rows]
    if not flat:
        return
    with open(run / 'raw' / 'current_repair_first_incumbent.csv', 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(flat[0]))
        writer.writeheader()
        writer.writerows(flat)
    cols = ['instance_id', 'repeat', 'first_objective_exact', 'first_native_first_solution_seconds',
            'first_moved_sessions', 'first_change_cost', 'first_day_changes', 'first_time_changes',
            'first_room_changes', 'first_late_periods', 'first_student_gaps', 'first_preference_penalty',
            'first_utility_penalty', 'final_status', 'final_objective_exact', 'first_improved_to_final']
    lines = ['# first-incumbent-v1 — current_repair diagnostic (NOT main-v1 rows)', '',
             'Diagnostic re-run of current_repair on the frozen main-v1 repair tasks/code with an observer. '
             'Times and incumbents belong to THIS run only; final columns are this run\'s outcome, not main-v1\'s. '
             'Objective tuple = (moved_sessions, change_cost, utility), exact. N/A = no incumbent / not applicable.',
             '', f'Jobs: {len(rows)}; first incumbent captured: {sum(bool(r.get("first_captured")) for r in rows)}; '
             f'first improved before final: {sum(bool((r.get("first") or {}).get("improved_to_final")) for r in rows)}; '
             f'watchdog kills: {sum(bool(r.get("watchdog_kill_reason")) for r in rows)}; '
             f'child errors: {sum(bool(r.get("child_error")) for r in rows)}.', '',
             '| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
    for f in flat:
        lines.append('| ' + ' | '.join(str(f[c]) for c in cols) + ' |')
    (run / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
