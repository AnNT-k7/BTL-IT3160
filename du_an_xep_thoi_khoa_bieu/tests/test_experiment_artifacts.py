"""Independently verify saved experiment inputs, source hashes, and schedule metrics."""

from data_paths import DATA_ROOT
import csv
import hashlib
import json
import math
import os
import unittest
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from test_audit import independent_value

RESULTS = (DATA_ROOT / '05-results/application')
DEFAULT = RESULTS / 'repair_final_matrix' if (RESULTS / 'repair_final_matrix/measurements.csv').exists() else RESULTS / 'repair_audit'
ROOT = Path(os.environ.get('TIMETABLE_ARTIFACT_DIR', DEFAULT))


@unittest.skipUnless((ROOT / 'measurements.csv').exists(), 'generate repair_audit measurements first')
class ExperimentArtifactTests(unittest.TestCase):
    def test_all_saved_schedules_and_recorded_objectives_pass_independent_oracle(self):
        with (ROOT / 'measurements.csv').open(encoding='utf-8') as stream:
            rows = list(csv.DictReader(stream))
        environment = json.loads((ROOT / 'environment.json').read_text(encoding='utf-8'))
        dimensions = [environment['counts'], environment['difficulties'], environment['seeds'],
                      environment.get('room_counts', [2]), environment.get('overlaps', ['high']),
                      environment.get('scenarios', ['unchanged', 'room', 'teacher', 'size', 'combined', 'locked_unsat', 'zero_budget']),
                      environment.get('algorithms', ['baseline', 'mrv', 'mrv_degree', 'enhanced', 'enhanced_local', 'repair'])]
        self.assertEqual(len(rows), math.prod(map(len, dimensions)) * environment['repeats'])
        input_cache = {}
        for row in rows:
            key = f"{row['sessions']}_{row['difficulty']}_{row['seed']}_{row['scenario']}"
            filename = row.get('input_file', f'{key}_input.json')
            if filename not in input_cache:
                input_cache[filename] = (ROOT / filename).read_text(encoding='utf-8')
            payload = input_cache[filename]
            self.assertEqual(hashlib.sha256(payload.encode()).hexdigest(), row['input_sha256'])
            self.assertIn(row['status'], ('FEASIBLE', 'UNSAT', 'TIMEOUT'), row)
            if row['scenario'] == 'locked_unsat':
                self.assertEqual(row['status'], 'UNSAT', row)
            if row['status'] != 'FEASIBLE':
                self.assertEqual(row['schedule'], '', row)
                continue
            data = json.loads(payload)
            problem = SimpleNamespace(**{k: v for k, v in data.items() if k != 'previous'})
            problem.sessions = [SimpleNamespace(**s) for s in data['sessions']]
            problem.rooms = [SimpleNamespace(**r) for r in data['rooms']]
            problem.availability = {tuple(v[:3]): v[3] for v in data['availability']}
            problem.preferences = {tuple(v[:3]): v[3] for v in data['preferences']}
            problem.room_unavailability = {tuple(v) for v in data['room_unavailability']}
            problem.locked_sessions = {k: SimpleNamespace(**v) for k, v in data['locked_sessions'].items()}
            previous = {k: SimpleNamespace(**v) for k, v in data['previous'].items()}
            with (ROOT / row['schedule']).open(encoding='utf-8') as stream:
                schedule_rows = list(csv.DictReader(stream))
            self.assertEqual(len(schedule_rows), len(problem.sessions), row)
            schedule = {v['session_id']: SimpleNamespace(day=v['day'], period=int(v['start_period']), room_id=v['room_id'])
                        for v in schedule_rows}
            value = independent_value(problem, schedule, previous, {'day': 3, 'period': 2, 'room': 1})
            self.assertIsNotNone(value, row)
            self.assertEqual(value, tuple(float(row[k]) for k in ('changed_sessions', 'change_cost', 'score')), row)
            self.assertEqual(row['hard_violations'], '0', row)

    def test_saved_sources_and_paired_local_runs(self):
        environment = json.loads((ROOT / 'environment.json').read_text(encoding='utf-8'))
        for name, expected in environment['source_sha256'].items():
            self.assertEqual(hashlib.sha256((ROOT / 'source_snapshot' / name).read_bytes()).hexdigest(), expected)
        groups = defaultdict(dict)
        with (ROOT / 'measurements.csv').open(encoding='utf-8') as stream:
            for row in csv.DictReader(stream):
                key = tuple(row.get(k, '') for k in ('sessions', 'difficulty', 'room_count', 'overlap', 'seed', 'scenario', 'repeat'))
                self.assertNotIn(row['algorithm'], groups[key])
                groups[key][row['algorithm']] = row
        for key, methods in groups.items():
            self.assertEqual(len(methods), 6, key)
            self.assertEqual(len({v['input_sha256'] for v in methods.values()}), 1, key)
            first, local = methods['enhanced'], methods['enhanced_local']
            self.assertEqual(first['status'], local['status'], key)
            if first['status'] == 'FEASIBLE':
                self.assertEqual(local['score_before_local'], first['score'], key)
                self.assertEqual(local['changed_before_local'], first['changed_sessions'], key)
                self.assertLessEqual(float(local['score']), float(first['score']), key)
