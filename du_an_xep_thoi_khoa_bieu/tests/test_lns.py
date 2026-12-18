"""LNS core: hard-constraint safety, objective bookkeeping, exact baseline, seeds, infeasibility."""
import itertools
import json
import os
import random
import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path

from support import csv_problem, paper
from timetable_ai.core import Problem, Room, Session, Slot, load_directory, load_text, validate_schedule
from timetable_ai.lns import Constraints, Instance, SolveOptions, State, evaluate, exact_solve, solve, violations
from timetable_ai.lns.search import Pool

APP = Path(__file__).resolve().parents[1]


def random_problem(seed, sessions=4, days=('T2', 'T3'), periods=4, weeks=False):
    rng = random.Random(seed)
    teachers = ['GV1', 'GV2', 'GV3'][:rng.choice((2, 3))]
    groups = ['N1', 'N2'][:rng.choice((1, 2))]
    items = []
    for index in range(sessions):
        week_list = ()
        if weeks and rng.random() < 0.6:
            start = rng.choice((1, 5, 9))
            week_list = tuple(range(start, start + rng.choice((4, 8))))
        items.append(Session(f'S{index}', f'C{index % 3}', rng.choice(teachers), rng.choice(groups),
                             rng.choice((20, 40)), rng.choice((1, 1, 2)), rng.choice(('', 'normal')), weeks=week_list))
    rooms = [Room('P1', 40, 'normal'), Room('P2', 30, 'normal'), Room('D3-01', 50, 'lab')]
    availability = {(t, d, p): rng.random() > 0.15 for t in teachers for d in days for p in range(1, periods + 1)}
    preferences = {(t, d, p): rng.randrange(3) for t in teachers for d in days for p in range(1, periods + 1)}
    weights = {'late_periods': rng.choice((0, 1, 2)), 'student_gaps': rng.choice((1, 3)), 'preference_penalty': 1}
    return Problem(items, rooms, list(days), periods, availability, preferences, weights, 5, {periods})


def random_constraints(problem, seed):
    rng = random.Random(seed)
    options = {}
    if rng.random() < 0.4:
        options['blocked_halves'] = [(rng.choice(problem.days), rng.choice(('morning', 'afternoon')))]
    if rng.random() < 0.3:
        options['max_periods_per_day'] = rng.choice((2, 3))
    if rng.random() < 0.3:
        options['max_days'] = 1
    if rng.random() < 0.3:
        options['max_gaps_per_day'] = 0
    if rng.random() < 0.3:
        options['latest_period'] = problem.periods_per_day - 1
    if rng.random() < 0.2:
        options['excluded_rooms'] = ['P2']
    for key in ('w_days', 'w_room_changes', 'w_early', 'w_teacher_days', 'w_preferred_rooms'):
        if rng.random() < 0.5:
            options[key] = float(rng.choice((1, 2, 5)))
    options['early_until'] = rng.choice((0, 1))
    options['preferred_rooms'] = ['D3-'] if rng.random() < 0.5 else []
    return Constraints.from_dict(options, problem)


def brute_force(problem, cons):
    """Independent enumeration over the full slot grid using only the reference checkers."""
    grid = [Slot(d, p, r.room_id) for d in problem.days for p in range(1, problem.periods_per_day + 1)
            for r in problem.rooms]
    best = None
    for combo in itertools.product(grid, repeat=len(problem.sessions)):
        assignment = {s.session_id: slot for s, slot in zip(problem.sessions, combo)}
        if any(slot.period + s.duration - 1 > problem.periods_per_day for s, slot in zip(problem.sessions, combo)):
            continue
        if violations(problem, cons, assignment):
            continue
        value = evaluate(problem, cons, assignment)['total']
        best = value if best is None else min(best, value)
    return best


class IncrementalStateTests(unittest.TestCase):
    def test_incremental_cost_matches_reference_and_rebuild(self):
        for seed in range(30):
            problem = random_problem(seed, sessions=6, weeks=seed % 2 == 0)
            cons = random_constraints(problem, seed)
            inst = Instance(problem, cons)
            state = State(inst)
            rng = random.Random(seed)
            for _ in range(60):
                i = rng.randrange(inst.n)
                if state.assign[i] >= 0:
                    state.remove(i)
                else:
                    values = state.feasible_values(i)
                    if values:
                        k = rng.choice(values)
                        predicted = state.delta(i, k)
                        self.assertAlmostEqual(state.insert(i, k), predicted, places=6, msg=seed)
                rebuilt = State(inst).load(state.assign)
                self.assertAlmostEqual(state.cost, rebuilt.cost, places=6)
                self.assertEqual(state.viol, rebuilt.viol)
                if state.complete() and state.viol == 0:
                    assignment = state.assignment()
                    self.assertEqual(violations(problem, cons, assignment), [], seed)
                    self.assertAlmostEqual(state.cost, evaluate(problem, cons, assignment)['total'], places=6)

    def test_ud2_incremental_cost_matches_cbctt_objective(self):
        problem = paper('comp/comp01')
        inst = Instance(problem, Constraints())
        result = solve(problem, options=SolveOptions(time_limit=15, max_iterations=60, seed=3, pool_size=3))
        self.assertEqual(result['status'], 'FEASIBLE')
        from timetable_ai.cbctt import independent_check, score_parts
        for schedule in result['schedules']:
            state = State(inst).load(schedule['key'])
            self.assertAlmostEqual(state.cost, score_parts(problem, schedule['assignment'])['total'])
            self.assertEqual(independent_check(problem, schedule['assignment'])['cost'], schedule['cost'])


class ExactBaselineTests(unittest.TestCase):
    def test_exact_solver_matches_independent_enumeration(self):
        for seed in range(16):
            problem = random_problem(seed, sessions=3, days=('T2',), periods=3)
            cons = random_constraints(problem, seed + 100)
            expected = brute_force(problem, cons)
            result = exact_solve(Instance(problem, cons), k=1, time_limit=30)
            self.assertTrue(result['complete'])
            if expected is None:
                self.assertEqual(result['status'], 'UNSAT', seed)
            else:
                self.assertAlmostEqual(result['schedules'][0][0], expected, places=6, msg=seed)

    def test_lns_reaches_exact_optimum_on_small_instances(self):
        for seed in range(12):
            problem = random_problem(seed, sessions=5)
            cons = random_constraints(problem, seed + 7)
            inst = Instance(problem, cons)
            exact = exact_solve(inst, k=1, time_limit=60)
            self.assertTrue(exact['complete'])
            result = solve(problem, cons, SolveOptions(time_limit=30, max_iterations=400, seed=seed))
            if exact['status'] == 'UNSAT':
                self.assertEqual(result['status'], 'UNSAT', seed)
                continue
            self.assertEqual(result['status'], 'FEASIBLE', seed)
            self.assertAlmostEqual(result['schedules'][0]['cost'], exact['schedules'][0][0], places=6, msg=seed)


class HardConstraintTests(unittest.TestCase):
    def assert_all_valid(self, problem, cons, result):
        for schedule in result['schedules']:
            self.assertEqual(validate_schedule(problem, schedule['assignment']), [])
            self.assertEqual(violations(problem, cons, schedule['assignment']), [])
            self.assertAlmostEqual(schedule['cost'], evaluate(problem, cons, schedule['assignment'])['total'])

    def test_every_returned_schedule_satisfies_dataset_and_user_hard_constraints(self):
        for seed in range(25):
            problem = random_problem(seed, sessions=7, days=('T2', 'T3', 'T4'), periods=5, weeks=seed % 3 == 0)
            cons = random_constraints(problem, seed + 50)
            result = solve(problem, cons, SolveOptions(time_limit=5, max_iterations=120, seed=seed, pool_size=6))
            self.assertIn(result['status'], ('FEASIBLE', 'UNSAT', 'TIMEOUT'))
            self.assert_all_valid(problem, cons, result)

    def test_user_options_on_sample_data(self):
        problem = csv_problem()
        cons = Constraints.from_dict({
            'blocked_halves': [['T6', 'afternoon'], ['T2', 'morning']], 'max_periods_per_day': 4,
            'max_days': 4, 'max_gaps_per_day': 1, 'earliest_period': 1, 'latest_period': 6,
            'excluded_rooms': ['P04'], 'w_days': 3, 'w_room_changes': 1, 'w_early': 0.5, 'early_until': 1}, problem)
        result = solve(problem, cons, SolveOptions(time_limit=10, max_iterations=150, seed=1, pool_size=5))
        self.assertEqual(result['status'], 'FEASIBLE')
        self.assert_all_valid(problem, cons, result)
        for schedule in result['schedules']:
            self.assertTrue(all(slot.room_id != 'P04' for slot in schedule['assignment'].values()))

    def test_preferred_rooms_pull_sessions_into_them(self):
        problem = csv_problem()
        options = SolveOptions(time_limit=10, max_iterations=300, seed=2, pool_size=3)
        preferred = ('P01', 'P02')

        def outside(result):
            return min(sum(slot.room_id not in preferred for slot in s['assignment'].values()) for s in result['schedules'])
        base = solve(problem, options=options)
        cons = Constraints.from_dict({'preferred_rooms': list(preferred), 'w_preferred_rooms': 5}, problem)
        pulled = solve(problem, cons, options)
        self.assert_all_valid(problem, cons, pulled)
        self.assertLess(outside(pulled), outside(base))

    def test_pinned_session_keeps_its_slot(self):
        problem = csv_problem(groups=2, per_group=4)
        first = solve(problem, options=SolveOptions(max_iterations=20, time_limit=5))['schedules'][0]['assignment']
        sid = problem.sessions[0].session_id
        cons = Constraints.from_dict({'pinned': {sid: {'day': first[sid].day, 'start_period': first[sid].period,
                                                       'room_id': first[sid].room_id}}}, problem)
        result = solve(problem, cons, SolveOptions(max_iterations=60, time_limit=5, pool_size=4))
        self.assertTrue(all(s['assignment'][sid] == first[sid] for s in result['schedules']))

    def test_invalid_options_are_rejected(self):
        problem = csv_problem(groups=2, per_group=4)
        for bad in ({'max_days': 0}, {'blocked_halves': [['XX', 'morning']]}, {'excluded_rooms': ['NOPE']},
                    {'w_days': -1}, {'earliest_period': 5, 'latest_period': 2}, {'unknown': 1},
                    {'pinned': {'NOPE': {'day': 'T2', 'start_period': 1, 'room_id': 'P01'}}}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Constraints.from_dict(bad, problem)
        for bad in (SolveOptions(pool_size=0), SolveOptions(time_limit=float('nan')), SolveOptions(runs=0)):
            with self.assertRaises(ValueError):
                solve(problem, options=bad)


class WeekTests(unittest.TestCase):
    FILES = {'config.json': json.dumps({'days': ['T2'], 'periods_per_day': 2}),
             'rooms.csv': 'room_id,capacity,room_type\nR,30,normal\n',
             'availability.csv': 'teacher_id,day,period,available\nT,T2,1,true\nT,T2,2,false\n'}

    def sessions(self, first, second):
        return ('session_id,course_id,teacher_id,group_id,size,duration,room_type,weeks\n'
                f'A,C1,T,G,10,1,normal,{first}\nB,C2,T,G,10,1,normal,"{second}"\n')

    def test_disjoint_weeks_share_a_weekly_slot(self):
        problem = load_text({**self.FILES, 'sessions.csv': self.sessions('1-8', '9-15')})
        result = solve(problem, options=SolveOptions(max_iterations=10, time_limit=5))
        self.assertEqual(result['status'], 'FEASIBLE')
        self.assertEqual(result['assignment']['A'], result['assignment']['B'])

    def test_overlapping_weeks_conflict(self):
        problem = load_text({**self.FILES, 'sessions.csv': self.sessions('1-8', '8,10')})
        self.assertEqual(solve(problem, options=SolveOptions(max_iterations=10, time_limit=5))['status'], 'UNSAT')
        self.assertTrue(validate_schedule(problem, {'A': Slot('T2', 1, 'R'), 'B': Slot('T2', 1, 'R')}))

    def test_bad_week_lists_are_input_errors(self):
        from timetable_ai.core import InputError
        for text in ('0-3', '5-2', 'a', '1-2-3', '70'):
            with self.subTest(text=text), self.assertRaises(InputError):
                load_text({**self.FILES, 'sessions.csv': self.sessions(text, '')})


class ReproducibilityTests(unittest.TestCase):
    def run_child(self, hash_seed):
        code = ('import json,sys; sys.path.insert(0,".");'
                'sys.path.insert(0,"tests"); from support import csv_problem;'
                'from timetable_ai.lns import solve, SolveOptions, Constraints;'
                'p=csv_problem();'
                'c=Constraints.from_dict({"w_days":2,"w_room_changes":1},p);'
                'r=solve(p,c,SolveOptions(time_limit=60,max_iterations=60,seed=11,pool_size=4,runs=2));'
                'print(json.dumps([[s["cost"],list(s["key"])] for s in r["schedules"]]))')
        env = {**os.environ, 'PYTHONHASHSEED': str(hash_seed)}
        out = subprocess.run([sys.executable, '-c', code], cwd=APP, env=env, capture_output=True, text=True,
                             check=True)
        return json.loads(out.stdout)

    def test_same_seed_same_schedules_across_processes(self):
        self.assertEqual(self.run_child(1), self.run_child(2))

    def test_different_seeds_explore_differently(self):
        problem = csv_problem()
        cons = Constraints(w_days=2, w_room_changes=1)
        a = solve(problem, cons, SolveOptions(time_limit=60, max_iterations=40, seed=1))
        b = solve(problem, cons, SolveOptions(time_limit=60, max_iterations=40, seed=2))
        self.assertNotEqual([s['key'] for s in a['schedules']], [s['key'] for s in b['schedules']])


class PoolTests(unittest.TestCase):
    def test_pool_is_distinct_diverse_and_sorted(self):
        problem = csv_problem(groups=8, per_group=5)
        result = solve(problem, Constraints(w_days=1), SolveOptions(time_limit=20, max_iterations=150, seed=4,
                                                                     pool_size=8, min_distance=3))
        keys = [s['key'] for s in result['schedules']]
        self.assertEqual(len(keys), len(set(keys)))
        for a, b in itertools.combinations(keys, 2):
            self.assertGreaterEqual(Pool.distance(a, b), 3)
        costs = [s['cost'] for s in result['schedules']]
        self.assertEqual(costs, sorted(costs))

    def test_similar_worse_candidate_is_rejected_and_better_one_replaces(self):
        pool = Pool(3, 2)
        self.assertTrue(pool.offer(5.0, (0, 0, 0)))
        self.assertFalse(pool.offer(6.0, (0, 0, 1)))   # one session apart, worse
        self.assertTrue(pool.offer(4.0, (0, 0, 1)))    # one session apart, better: replaces
        self.assertEqual(pool.items, [(4.0, (0, 0, 1))])
        self.assertTrue(pool.offer(7.0, (1, 1, 1)))


class InfeasibilityTests(unittest.TestCase):
    def test_dataset_unsat_has_a_proof(self):
        result = solve(csv_problem(overload=True), options=SolveOptions(time_limit=5))
        self.assertEqual(result['status'], 'UNSAT')
        self.assertEqual(result['schedules'], [])
        self.assertTrue(any(f['kind'] == 'proof' and 'giảng viên' in f['message'] for f in result['findings']))

    def test_user_option_wiping_a_domain_is_named(self):
        problem = csv_problem(groups=2, per_group=4)
        halves = [[d, h] for d in problem.days for h in ('morning', 'afternoon')]
        result = solve(problem, Constraints.from_dict({'blocked_halves': halves}, problem),
                       SolveOptions(time_limit=5))
        self.assertEqual(result['status'], 'UNSAT')
        self.assertTrue(any('nghỉ buổi' in f['message'] for f in result['findings'] if f['kind'] == 'proof'))

    def test_group_week_capacity_proof(self):
        problem = csv_problem()
        result = solve(problem, Constraints.from_dict({'max_days': 1, 'max_periods_per_day': 2}, problem),
                       SolveOptions(time_limit=5))
        self.assertEqual(result['status'], 'UNSAT')
        self.assertTrue(any('tiết/tuần' in f['message'] for f in result['findings']))

    def test_conflicting_option_is_identified_by_probing(self):
        # Two sessions of one group whose teacher is only free at periods 1 and 3: one idle period is forced.
        files = {'config.json': json.dumps({'days': ['T2'], 'periods_per_day': 3}),
                 'rooms.csv': 'room_id,capacity,room_type\nR,30,normal\n',
                 'sessions.csv': 'session_id,course_id,teacher_id,group_id,size,duration,room_type\n'
                                 'A,C1,T,G,10,1,normal\nB,C2,T,G,10,1,normal\n',
                 'availability.csv': 'teacher_id,day,period,available\nT,T2,1,true\nT,T2,2,false\nT,T2,3,true\n'}
        problem = load_text(files)
        result = solve(problem, Constraints(max_gaps_per_day=0), SolveOptions(time_limit=4))
        self.assertEqual(result['status'], 'UNSAT')
        self.assertTrue(any(f['kind'] == 'proof' for f in result['findings']))
        self.assertTrue(any(f['kind'] == 'culprit' and f['option'] == 'max_gaps_per_day' for f in result['findings']))


class PaperInstanceTests(unittest.TestCase):
    """Instances published with the CB-CTT 2026 paper (data-collected/08-cbctt-2026)."""

    def test_paper_instances_give_several_valid_schedules(self):
        for name in ('comp/comp01', 'test/test1'):
            with self.subTest(name=name):
                problem = paper(name)
                cons = Constraints.from_dict({'w_days': 1, 'w_room_changes': 1}, problem)
                result = solve(problem, cons, SolveOptions(time_limit=15, seed=1, pool_size=3))
                self.assertEqual(result['status'], 'FEASIBLE')
                self.assertGreater(len(result['schedules']), 1)
                for schedule in result['schedules']:
                    self.assertEqual(violations(problem, cons, schedule['assignment']), [])

    def test_blocking_every_half_day_of_a_paper_instance_is_named(self):
        problem = paper('comp/comp01')
        halves = [[d, h] for d in problem.days for h in ('morning', 'afternoon')]
        result = solve(problem, Constraints.from_dict({'blocked_halves': halves}, problem), SolveOptions(time_limit=5))
        self.assertEqual(result['status'], 'UNSAT')
        self.assertTrue(any('nghỉ buổi' in f['message'] for f in result['findings'] if f['kind'] == 'proof'))



if __name__ == '__main__':
    unittest.main()
