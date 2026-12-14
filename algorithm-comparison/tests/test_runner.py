import json
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

from experiments import run_benchmarks
from experiments.manifest import expand_jobs, load_manifest

LEGACY_ENTRY = {'instance_id': 'legacy_backtracking_test', 'task_type': 'fresh', 'tier': 'tiny',
                'input_path': '../data-collected/03-application-data/backtracking', 'previous_path': None,
                'expected': 'FEASIBLE_REFERENCE', 'seed': 1}


def write_manifest(directory: Path, **extra) -> Path:
    manifest = {'manifest_version': 1, 'base_dir': str(ROOT), 'instances': [LEGACY_ENTRY],
                'select': {'keys': [['legacy_backtracking_test', 'fresh']]},
                'configurations': ['dfs', 'astar_informed', 'current_feasibility'],
                'time_limit': 2.0, 'memory_limit_mb': 512, 'repeats': 2}
    manifest.update(extra)
    path = directory / 'manifest.json'
    path.write_text(json.dumps(manifest), encoding='utf-8')
    return path


class ManifestTests(unittest.TestCase):
    def test_rotation_and_task_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            jobs = expand_jobs(load_manifest(write_manifest(Path(tmp))), 'r')
            self.assertEqual([j['configuration'] for j in jobs],
                             ['dfs', 'astar_informed', 'current_feasibility',
                              'astar_informed', 'current_feasibility', 'dfs'])
            self.assertEqual(len({j['job_id'] for j in jobs}), 6)

    def test_unknown_ids_are_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_manifest(Path(tmp), select={'keys': [['nope', 'fresh']]})
            with self.assertRaises(ValueError):
                expand_jobs(load_manifest(path), 'r')
            path = write_manifest(Path(tmp), select={'instance_ids': ['nope']})
            with self.assertRaises(ValueError):
                expand_jobs(load_manifest(path), 'r')

    def test_repair_only_config_skips_fresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_manifest(Path(tmp), configurations=['current_repair'])
            self.assertEqual(expand_jobs(load_manifest(path), 'r'), [])
            self.assertEqual(run_benchmarks.main(['--manifest', str(path), '--output', str(Path(tmp) / 'o')]), 2)


class RunnerTests(unittest.TestCase):
    def test_end_to_end_resume_and_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            manifest = write_manifest(tmp)
            out = tmp / 'run'
            self.assertEqual(run_benchmarks.main(['--manifest', str(manifest), '--output', str(out),
                                                  '--max-jobs', '2']), 0)
            rows = [json.loads(line) for p in (out / 'raw').glob('*.jsonl') for line in p.read_text().splitlines()]
            self.assertEqual(len(rows), 2)
            for row in rows:
                self.assertIn(row['status'], ('FEASIBLE', 'OPTIMAL'))
                self.assertEqual(row['hard_violations'], 0)
                self.assertTrue((out / row['schedule_path']).exists())
                self.assertEqual(row['code_version']['executed_from'], 'source_snapshot')
                self.assertIsNotNone(row['total_wall_time'])
            progress = json.loads((out / 'progress.json').read_text())
            self.assertEqual(progress['invocations'][-1]['stop_reason'], 'max_jobs_batch_reached')
            # non-empty output without --resume is refused
            self.assertEqual(run_benchmarks.main(['--manifest', str(manifest), '--output', str(out)]), 2)
            # changed runner settings are refused on resume
            self.assertEqual(run_benchmarks.main(['--manifest', str(manifest), '--output', str(out), '--resume',
                                                  '--hard-memory-factor', '2']), 2)
            self.assertEqual(run_benchmarks.main(['--manifest', str(manifest), '--output', str(out), '--resume']), 0)
            rows = [json.loads(line) for p in (out / 'raw').glob('*.jsonl') for line in p.read_text().splitlines()]
            self.assertEqual(len(rows), 6)
            self.assertEqual(len({r['job_id'] for r in rows}), 6)
            self.assertTrue((out / 'raw' / 'all_runs.csv').exists())
            # a modified snapshot is detected
            snap = out / 'source_snapshot' / 'algorithm-comparison' / 'common' / 'api.py'
            snap.write_text(snap.read_text() + '\n# tampered\n')
            with self.assertRaises(RuntimeError):
                run_benchmarks.verify_snapshot(out)

    def test_hard_timeout_kill_has_no_solution(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            manifest = write_manifest(tmp, configurations=['dfs'], repeats=1, time_limit=0.2, debug_sleep=5)
            out = tmp / 'run'
            run_benchmarks.main(['--manifest', str(manifest), '--output', str(out), '--grace', '0.5',
                                 '--grace-fraction', '0'])
            row = json.loads((out / 'raw' / 'dfs.jsonl').read_text().splitlines()[0])
            self.assertEqual((row['status'], row['termination_reason']), ('TIMEOUT', 'hard_timeout_kill'))
            self.assertFalse(row['solution_found'])
            self.assertIsNone(row['schedule_path'])

    def test_hard_memory_kill(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            manifest = write_manifest(tmp, configurations=['dfs'], repeats=1, memory_limit_mb=64,
                                      debug_allocate_mb=300, debug_hold=5)
            out = tmp / 'run'
            run_benchmarks.main(['--manifest', str(manifest), '--output', str(out)])
            row = json.loads((out / 'raw' / 'dfs.jsonl').read_text().splitlines()[0])
            self.assertEqual((row['status'], row['termination_reason']), ('MEMORY_LIMIT', 'hard_memory_kill'))
            self.assertGreater(row['sampled_process_rss_bytes'], 64 * 1024 * 1024)

    def test_total_budget_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            manifest = write_manifest(tmp)
            out = tmp / 'run'
            run_benchmarks.main(['--manifest', str(manifest), '--output', str(out), '--total-budget', '0.001'])
            progress = json.loads((out / 'progress.json').read_text())
            self.assertEqual(progress['invocations'][-1]['stop_reason'], 'total_budget_exhausted')
            self.assertEqual(progress['invocations'][-1]['jobs_run'], 1)


if __name__ == '__main__':
    unittest.main()
