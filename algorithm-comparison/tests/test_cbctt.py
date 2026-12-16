"""UD2 functional tests: small exhaustive oracle, not a benchmark experiment."""
import itertools
import json
from pathlib import Path
import tempfile
import unittest

from helpers import ROOT
from common.api import CONFIGURATIONS, deserialise_assignment, solve
from common.objectives import ObjectiveModel
from common.state_space import Metrics, SearchSpace
from common.budget import Budget
from common.heuristics import InformedHeuristic, INF
from timetable_ai.cbctt import load_cbctt, independent_check, export_sol
from timetable_ai.core import InputError, Slot, build_domains, conflict, score, validate_schedule


INSTANCES = ROOT.parent / 'data-collected/08-cbctt-2026/instances'
needs_instances = unittest.skipUnless(INSTANCES.is_dir(), 'CB-CTT instances are not installed')

TINY = '''Name: ud2-unit
Courses: 2
Rooms: 2
Days: 2
Periods_per_day: 2
Curricula: 2
Min_Max_Daily_Lectures: 2 5
UnavailabilityConstraints: 1
RoomConstraints: 1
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
B 1 1
ROOM_CONSTRAINTS:
A R2
END.
'''

NAMES = ('generate_and_test', 'bfs', 'dfs', 'ucs', 'astar_informed', 'greedy_informed',
         'current_feasibility_baseline', 'current_feasibility', 'current_with_local_improvement',
         'csp_mrv_fc', 'csp_mrv_fc_lcv', 'csp_mac', 'csp_mac_lcv', 'hill_climbing',
         'simulated_annealing', 'local_beam', 'genetic_algorithm', 'min_conflicts', 'current_bnb_empty_previous')


def problem(text=TINY):
    return load_cbctt('test.ectt', text=text)


def oracle(p):
    domains = build_domains(p, p.sessions)
    model = ObjectiveModel(p)
    return [(model.evaluate(a)[0], a) for values in itertools.product(*domains)
            if not validate_schedule(p, a := {s.session_id: v for s, v in zip(p.sessions, values)})]


class CBCTTTests(unittest.TestCase):
    def test_membership_availability_and_capacity_semantics(self):
        p = problem()
        a, b = p.sessions
        self.assertEqual(a.curriculum_ids, ('C1', 'C2'))
        self.assertIn(Slot('D0', 1, 'R1'), build_domains(p, [a])[0])
        self.assertNotIn(Slot('D1', 2, 'R1'), build_domains(p, [b])[0])
        self.assertTrue(conflict(a, Slot('D0', 1, 'R1'), b, Slot('D0', 1, 'R2')))
        assignment = {a.session_id: Slot('D0', 1, 'R1'), b.session_id: Slot('D0', 2, 'R2')}
        self.assertEqual(validate_schedule(p, assignment), [])
        self.assertEqual(score(p, assignment)['room_capacity'], 10)
        self.assertTrue(independent_check(p, assignment)['feasible'])

    def test_every_algorithm_runs_and_returns_independently_valid_ud2(self):
        for name in NAMES:
            with self.subTest(name=name):
                r = solve(problem(), name, time_limit=3,
                          options={'max_steps': 15, 'restarts': 2, 'seed': 10})
                self.assertTrue(r['solution_found'], r)
                a = deserialise_assignment(r['assignment'])
                check = independent_check(problem(), a)
                self.assertEqual(r['utility_penalty'], check['cost'])
                self.assertEqual(r['formulation'], 'ud2')

    def test_optimal_algorithms_match_complete_oracle(self):
        p = problem()
        best = min(cost for cost, _ in oracle(p))
        for name in ('ucs', 'astar_zero', 'astar_informed', 'current_bnb_empty_previous'):
            r = solve(p, name, time_limit=5)
            self.assertEqual(r['status'], 'OPTIMAL', name)
            self.assertEqual(r['objective'], [best], name)

    def test_path_cost_and_heuristic_match_oracle(self):
        p = problem()
        space = SearchSpace(p, ObjectiveModel(p), Budget(10), Metrics())
        heuristic = InformedHeuristic(space)
        def visit(node):
            assigned = node.slots()
            h = heuristic(node.depth, assigned)
            completions = []
            for values in itertools.product(*space.domains[node.depth:]):
                full = assigned + list(values)
                a = {s.session_id: v for s, v in zip(p.sessions, full)}
                if not validate_schedule(p, a):
                    completions.append(ObjectiveModel(p).evaluate(a)[0] - node.g[0])
            if completions:
                self.assertIsNot(h, INF)
                self.assertLessEqual(h[0], min(completions))
            if node.depth == len(p.sessions):
                self.assertEqual(node.g, ObjectiveModel(p).evaluate(space.assignment(node)))
                self.assertEqual(h, (0,))
            else:
                for child in space.successors(node, assigned):
                    visit(child)
        visit(space.root())

    def test_same_teacher_keeps_course_specific_bans(self):
        p = problem(TINY.replace('B T2', 'B T1'))
        a, b = build_domains(p, p.sessions)
        self.assertIn(Slot('D1', 2, 'R1'), a)
        self.assertNotIn(Slot('D1', 2, 'R1'), b)

    def test_all_four_ud2_penalties_and_shared_domain_restoration(self):
        p = problem(TINY.replace('A T1 1 1', 'A T1 2 2').replace('Periods_per_day: 2', 'Periods_per_day: 3'))
        a = {'A#1': Slot('D0', 1, 'R1'), 'A#2': Slot('D0', 3, 'R2'), 'B#1': Slot('D1', 1, 'R1')}
        parts = score(p, a)
        self.assertEqual((parts['room_capacity'], parts['room_stability'], parts['min_working_days'],
                          parts['isolated_lectures']), (10, 1, 1, 5))
        self.assertEqual(parts['total'], 26)
        self.assertEqual(independent_check(p, a)['cost'], 26)
        domains = build_domains(p, p.sessions)
        self.assertIs(domains[0], domains[1])
        before = tuple(tuple(d) for d in domains)
        solve(p, 'csp_mac_lcv', time_limit=3)
        self.assertEqual(before, tuple(tuple(d) for d in build_domains(p, p.sessions)))

    @needs_instances
    def test_all_76_raw_datasets_parse_without_writing_or_solving(self):
        files = list(INSTANCES.rglob('*.ectt'))
        self.assertEqual(len(files), 76)
        for path in files:
            p = load_cbctt(path)
            self.assertEqual(p.formulation, 'ud2')
            self.assertEqual(len(p.sessions), sum(int(row.split()[2]) for row in
                p.metadata['source_text'].split('COURSES:')[1].split('ROOMS:')[0].splitlines() if row.strip()))

    def test_invalid_input_and_index_round_trip(self):
        for text in (TINY.replace('Courses: 2', 'Courses: 9'),
                     TINY.replace('B 1 1', 'B 9 1'), TINY.replace('A T1 1', 'A T1 -1')):
            with self.assertRaises(InputError):
                problem(text)
        p = problem()
        a = {'A#1': Slot('D0', 1, 'R2'), 'B#1': Slot('D0', 2, 'R1')}
        self.assertEqual(export_sol(p, a), 'A R2 0 0\nB R1 0 1\n')

    def test_complete_unsat_is_distinct_from_timeout(self):
        p = problem(TINY.replace('Days: 2', 'Days: 1').replace('Periods_per_day: 2', 'Periods_per_day: 1')
                    .replace('B 1 1', 'B 0 0'))
        for name in ('bfs', 'dfs', 'ucs', 'astar_informed', 'csp_mac_lcv', 'current_feasibility'):
            self.assertEqual(solve(p, name, time_limit=3)['status'], 'UNSAT', name)
            self.assertEqual(solve(p, name, time_limit=0)['status'], 'TIMEOUT', name)

    def test_real_input_normalizations_preserve_meaning(self):
        p = problem(TINY.replace('C2 1 A', 'C1 1 A'))
        self.assertEqual(len(p.metadata['curricula']), 2)
        self.assertEqual(len(p.sessions[0].curriculum_ids), 2)
        self.assertTrue(p.metadata['normalizations'])
        a = {'A#1': Slot('D0', 1, 'R2'), 'B#1': Slot('D0', 2, 'R1')}
        self.assertEqual(independent_check(p, a)['cost'], score(p, a)['total'])
        p = problem(TINY.replace('B T2 1 1', 'B T2 0 1'))
        self.assertEqual(len(p.sessions), 1)
        self.assertEqual(p.min_working_days['B'], 0)
        p = problem(TINY.replace('UnavailabilityConstraints: 1', 'UnavailabilityConstraints: 2')
                    .replace('B 1 1', 'B 1 1\nB 1 1'))
        self.assertEqual(len(p.course_unavailability), 1)

    def test_worker_loads_hashes_and_exports_ud2_fixture(self):
        from experiments.worker import input_hash, run_job
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            instance = folder / 'tiny.ectt'
            instance.write_text(TINY)
            job = dict(base_dir=str(folder), instance=dict(input_path='tiny.ectt', dataset_hash=input_hash(instance, None)),
                       task_type='fresh', configuration='ucs', time_limit=3, memory_limit_mb=256,
                       schedule_path=str(folder / 'schedule.csv'))
            r = run_job(job)
            self.assertEqual(r['status'], 'OPTIMAL', r)
            self.assertTrue(r['dataset_hash_verified'])
            self.assertTrue(r['independent_validation']['feasible'])
            self.assertTrue((folder / 'schedule.sol').is_file())

    def test_manifest_is_complete_and_preparation_does_not_solve(self):
        from experiments.prepare_cbctt import create_manifest, ALGORITHMS
        from experiments.manifest import expand_jobs
        with tempfile.TemporaryDirectory() as folder:
            m = create_manifest('tiny', 'unit', 2, 256, 3, data_root=Path(folder))
            jobs = expand_jobs(m, 'unit')
            self.assertEqual(len(jobs), 2 * len(ALGORITHMS) * 3)
            self.assertFalse(any(Path(folder).rglob('*.sol')))
        if not INSTANCES.is_dir():
            return
        m = create_manifest('all', 'unit-all', 2, 512, 1)
        self.assertEqual(len(m['instances']), 76)
        self.assertEqual(len(expand_jobs(m, 'unit-all')), 76 * len(ALGORITHMS))

    def test_ud2_explanations_name_course_and_curriculum(self):
        from timetable_ai.core import solve as core_solve
        from timetable_ai.diagnostics import diagnose
        trace = ' | '.join(core_solve(problem())['trace'])
        self.assertIn('curriculum C1', trace)
        self.assertNotIn('course:', trace)
        self.assertEqual(diagnose(problem()), [])
        # Four periods: A needs 4, so curriculum C1 (A + B) needs 5 although each course fits.
        messages = diagnose(problem(TINY.replace('A T1 1 1', 'A T1 4 1')))
        self.assertEqual(messages, ['Bất khả thi: curriculum C1 cần 5 tiết nhưng tuần chỉ có 4 tiết'])
        # B has one banned period, so only three of the four remain.
        messages = diagnose(problem(TINY.replace('B T2 1 1', 'B T2 4 1')))
        self.assertIn('Bất khả thi: môn B cần 4 tiết nhưng chỉ được xếp trong 3 tiết', messages)

    def test_candidate_pairs_miss_no_conflict(self):
        import random
        from algorithms.extended import candidate_pairs
        from helpers import make_problem
        mixed = make_problem([(f'S{i}', f'T{i % 3}', f'G{i % 4}', 1 + i % 2) for i in range(10)],
                             rooms=(('R1', 50, 'normal'), ('R2', 50, 'normal')), days=('T2', 'T3'))
        samples = [mixed]
        if INSTANCES.is_dir():
            samples.append(load_cbctt(INSTANCES / 'comp/comp01.ectt'))
        rng = random.Random(7)
        for p in samples:
            domains, s = build_domains(p, p.sessions), p.sessions
            for _ in range(5):
                v = [rng.choice(d) for d in domains]
                every = {(i, j) for i in range(len(v)) for j in range(i) if conflict(s[i], v[i], s[j], v[j])}
                found = [(i, j) for i, j in candidate_pairs(s, v) if conflict(s[i], v[i], s[j], v[j])]
                self.assertTrue(every)
                self.assertEqual(len(found), len(set(found)))
                self.assertEqual(set(found), every)

    def test_report_retains_all_repeats_and_compares_matched_cases(self):
        from experiments.summarize_cbctt import tables
        rows = [dict(configuration=name, instance_id='x', repeat=repeat, status='FEASIBLE',
                     solution_found=True, utility_penalty=cost) for name, values in
                [('a', [10, 100]), ('b', [20, 1])] for repeat, cost in enumerate(values)]
        rows.append(dict(configuration='b', instance_id='y', repeat=0, status='TIMEOUT', solution_found=False))
        comparison, pairs = tables(rows)
        a, b = {r['algorithm']: r for r in comparison}['a'], {r['algorithm']: r for r in comparison}['b']
        self.assertEqual(a['median_ud2_cost_matched'], 55)
        self.assertEqual(b['median_ud2_cost_matched'], 10.5)
        self.assertEqual(b['success_rate'], 2 / 3)
        self.assertEqual(pairs[0]['cases_both_solved'], 2)
        self.assertEqual((pairs[0]['a_lower_cost'], pairs[0]['b_lower_cost']), (1, 1))

    def test_report_checks_completeness_integrity_and_exports_csv(self):
        from experiments.prepare_cbctt import create_manifest
        from experiments.manifest import expand_jobs
        from experiments.worker import run_job
        from experiments.run_benchmarks import source_snapshot
        from experiments.summarize_cbctt import summarize
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            manifest = create_manifest('tiny', 'report-unit', 3, 256, 1, data_root=base,
                                       configurations=['ucs'])
            run = base / 'run'
            run.mkdir()
            digest = source_snapshot(run)['combined_sha256']
            jobs = expand_jobs(manifest, 'report-unit')
            stamp = dict(manifest=manifest, run_id='report-unit', job_ids=[j['job_id'] for j in jobs])
            (run / 'manifest.json').write_text(json.dumps(stamp))
            raw = run / 'raw'
            raw.mkdir()
            rows = []
            for job in jobs:
                job['schedule_path'] = str(run / 'schedules' / (job['job_id'] + '.csv'))
                result = run_job(job)
                self.assertIn(result['status'], ('OPTIMAL', 'UNSAT'))
                result.update(job_id=job['job_id'], configuration=job['configuration'],
                              instance_id=job['instance']['instance_id'], repeat=job['repeat'],
                              time_limit=job['time_limit'], memory_limit_mb=job['memory_limit_mb'],
                              code_version={'source_snapshot_sha256': digest})
                rows.append(result)
            target = raw / 'ucs.jsonl'
            target.write_text(''.join(json.dumps(row) + '\n' for row in rows))
            summarize(run)
            self.assertTrue((raw / 'all_runs.csv').is_file())
            self.assertTrue((run / 'tables/UD2_by_instance.csv').is_file())
            self.assertIn('COMPLETE', (run / 'tables/UD2_comparison.md').read_text())
            target.write_text(json.dumps(rows[0]) + '\n')
            with self.assertRaisesRegex(ValueError, 'Incomplete'):
                summarize(run)
            summarize(run, allow_partial=True)
            self.assertIn('PARTIAL', (run / 'tables/UD2_comparison.md').read_text())
            rows[0]['code_version']['source_snapshot_sha256'] = 'wrong'
            target.write_text(''.join(json.dumps(row) + '\n' for row in rows))
            with self.assertRaisesRegex(ValueError, 'Mixed code'):
                summarize(run)
