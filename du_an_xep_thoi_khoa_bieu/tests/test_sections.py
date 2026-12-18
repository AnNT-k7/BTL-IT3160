"""Alternative classes ("section" column): one class per (course, group), lecture + lab kept together.

The reference side (validate_schedule / violations / evaluate) and an independent brute
force over (class choice x slot grid) are compared with the incremental state, the exact
solver and LNS.
"""
import itertools
import random
import unittest

from timetable_ai.core import (InputError, Problem, Room, Session, Slot, load_text, option_groups, section_errors,
                               validate_schedule)
from timetable_ai.diagnostics import diagnose
from timetable_ai.lns import Constraints, Instance, SolveOptions, State, evaluate, exact_solve, solve, violations


def sectioned_problem(seed, days=('T2',), periods=3, locked=False):
    """Plain sessions plus one or two (course, group) offering two or three alternative classes."""
    rng = random.Random(seed)
    teachers = ['GV1', 'GV2', 'GV3']
    items = [Session('P0', 'C0', rng.choice(teachers), 'N1', 20, 1, '')]
    locks = {}
    grid = [(d, p) for d in days for p in range(1, periods + 1)]
    for course in ('C1', 'C2')[:rng.choice((1, 2))]:
        for section in ('L1', 'L2', 'L3')[:rng.choice((2, 3))]:
            parts = [('lt', 1)] + ([('th', 1)] if rng.random() < 0.4 else [])
            for part, duration in parts:
                sid = f'{course}-{section}-{part}'
                items.append(Session(sid, course, rng.choice(teachers), 'N1', 20, duration, '', section=section))
                if locked:
                    day, period = rng.choice(grid)
                    locks[sid] = Slot(day, period, rng.choice(('P1', 'P2')))
    rooms = [Room('P1', 40, 'normal'), Room('P2', 30, 'normal')]
    availability = {(t, d, p): rng.random() > 0.1 for t in teachers for d in days for p in range(1, periods + 1)}
    preferences = {(t, d, p): rng.randrange(3) for t in teachers for d in days for p in range(1, periods + 1)}
    weights = {'late_periods': 1, 'student_gaps': rng.choice((1, 3)), 'preference_penalty': 1}
    return Problem(items, rooms, list(days), periods, availability, preferences, weights, 5, {periods},
                   locked_sessions=locks)


def random_options(problem, seed):
    rng = random.Random(seed)
    options = {}
    if rng.random() < 0.3:
        options['max_periods_per_day'] = 2
    if rng.random() < 0.3:
        options['max_gaps_per_day'] = 0
    for key in ('w_days', 'w_room_changes', 'w_early'):
        if rng.random() < 0.5:
            options[key] = float(rng.choice((1, 2)))
    options['early_until'] = rng.choice((0, 1))
    return Constraints.from_dict(options, problem)


def brute_force(problem, cons):
    """Best cost over every class choice and every slot of the chosen sessions (None = infeasible)."""
    groups = option_groups(problem)
    optional = {sid for sections in groups.values() for ids in sections.values() for sid in ids}
    fixed = [s for s in problem.sessions if s.session_id not in optional]
    by_id = {s.session_id: s for s in problem.sessions}
    grid = [Slot(d, p, r.room_id) for d in problem.days for p in range(1, problem.periods_per_day + 1)
            for r in problem.rooms]
    best = None
    for choice in itertools.product(*(sorted(sections.items()) for _, sections in sorted(groups.items()))):
        chosen = fixed + [by_id[sid] for _, ids in choice for sid in ids]
        for combo in itertools.product(grid, repeat=len(chosen)):
            assignment = {s.session_id: slot for s, slot in zip(chosen, combo)}
            if violations(problem, cons, assignment):
                continue
            value = evaluate(problem, cons, assignment)['total']
            best = value if best is None else min(best, value)
    return best


def chosen_sections(problem, assignment):
    return {key: sorted(sec for sec, ids in sections.items() if any(sid in assignment for sid in ids))
            for key, sections in option_groups(problem).items()}


class LoaderAndValidatorTests(unittest.TestCase):
    FILES = {
        'rooms.csv': 'room_id,capacity,room_type\nP1,50,normal\n',
        'availability.csv': 'teacher_id,day,period,available\n' + ''.join(
            f'GV{t},T2,{p},true\n' for t in (1, 2) for p in (1, 2, 3)),
        'config.json': '{"days": ["T2"], "periods_per_day": 3}',
    }
    HEAD = 'session_id,course_id,teacher_id,group_id,size,duration,room_type,section\n'

    def test_section_column_defines_alternative_classes(self):
        problem = load_text({**self.FILES, 'sessions.csv': self.HEAD + 'A1,C1,GV1,N1,10,1,,L1\nA2,C1,GV1,N1,10,1,,L1\n'
                             'B1,C1,GV2,N1,10,1,,L2\nX,C2,GV2,N1,10,1,,\n'})
        self.assertEqual(option_groups(problem), {('C1', 'N1'): {'L1': ['A1', 'A2'], 'L2': ['B1']}})
        # a single section is simply required, not optional
        single = load_text({**self.FILES, 'sessions.csv': self.HEAD + 'A1,C1,GV1,N1,10,1,,L1\nB1,C2,GV2,N1,10,1,,\n'})
        self.assertEqual(option_groups(single), {})

    def test_mixed_section_and_plain_sessions_of_one_course_is_an_input_error(self):
        with self.assertRaises(InputError):
            load_text({**self.FILES, 'sessions.csv': self.HEAD + 'A1,C1,GV1,N1,10,1,,L1\nA2,C1,GV1,N1,10,1,,\n'})

    def test_validator_requires_exactly_one_complete_class(self):
        problem = load_text({**self.FILES, 'sessions.csv': self.HEAD + 'A1,C1,GV1,N1,10,1,,L1\nA2,C1,GV1,N1,10,1,,L1\n'
                             'B1,C1,GV2,N1,10,1,,L2\n'})
        a1, a2, b1 = Slot('T2', 1, 'P1'), Slot('T2', 2, 'P1'), Slot('T2', 3, 'P1')
        self.assertEqual(validate_schedule(problem, {'A1': a1, 'A2': a2}), [])
        self.assertEqual(validate_schedule(problem, {'B1': b1}), [])
        self.assertIn('section_choice:C1:N1:2', validate_schedule(problem, {'A1': a1, 'A2': a2, 'B1': b1}))
        self.assertIn('section_choice:C1:N1:0', validate_schedule(problem, {}))
        self.assertEqual(section_errors(problem, {'A1': a1}), ['missing:A2'])


class SearchTests(unittest.TestCase):
    def test_incremental_cost_matches_reference_with_classes(self):
        for seed in range(25):
            problem = sectioned_problem(seed, days=('T2', 'T3'), periods=4)
            cons = random_options(problem, seed)
            inst = Instance(problem, cons)
            state = State(inst)
            rng = random.Random(seed)
            for _ in range(80):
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
                if state.complete() and state.viol == 0:
                    assignment = state.assignment()
                    self.assertEqual(violations(problem, cons, assignment), [], seed)
                    self.assertAlmostEqual(state.cost, evaluate(problem, cons, assignment)['total'], places=6)

    def test_exact_and_lns_match_brute_force(self):
        checked = 0
        for seed in range(14):
            problem = sectioned_problem(seed)
            if sum(1 for _ in problem.sessions) > 6:
                continue
            cons = random_options(problem, seed + 3)
            expected = brute_force(problem, cons)
            exact = exact_solve(Instance(problem, cons), k=1, time_limit=30)
            result = solve(problem, cons, SolveOptions(time_limit=10, max_iterations=200, seed=seed, pool_size=3))
            if expected is None:
                self.assertEqual(exact['status'], 'UNSAT', seed)
                self.assertNotEqual(result['status'], 'FEASIBLE', seed)
                continue
            checked += 1
            self.assertAlmostEqual(exact['schedules'][0][0], expected, places=6, msg=seed)
            self.assertEqual(result['status'], 'FEASIBLE', seed)
            self.assertAlmostEqual(result['schedules'][0]['cost'], expected, places=6, msg=seed)
            for schedule in result['schedules']:
                self.assertEqual(violations(problem, cons, schedule['assignment']), [])
                picked = chosen_sections(problem, schedule['assignment'])
                self.assertTrue(all(len(v) == 1 for v in picked.values()), picked)
                self.assertEqual({k: v[0] for k, v in picked.items()},
                                 dict(schedule['sections']))
        self.assertGreater(checked, 4)

    def test_locked_classes_behave_like_a_course_picker(self):
        """Registration style: every class has fixed times; the solver only picks compatible classes."""
        lock = lambda d, p: Slot(d, p, 'P1')  # noqa: E731
        sessions = [Session('A-L1', 'A', 'GV1', 'N1', 10, 1, '', section='L1'),
                    Session('A-L2', 'A', 'GV1', 'N1', 10, 1, '', section='L2'),
                    Session('B-L1-lt', 'B', 'GV2', 'N1', 10, 1, '', section='L1'),
                    Session('B-L1-th', 'B', 'GV2', 'N1', 10, 1, '', section='L1'),
                    Session('B-L2-lt', 'B', 'GV2', 'N1', 10, 1, '', section='L2')]
        locked = {'A-L1': lock('T2', 1), 'A-L2': lock('T3', 1), 'B-L1-lt': lock('T2', 1),
                  'B-L1-th': lock('T3', 2), 'B-L2-lt': lock('T2', 1)}
        rooms = [Room('P1', 50, 'normal')]
        availability = {(t, d, p): True for t in ('GV1', 'GV2') for d in ('T2', 'T3') for p in (1, 2, 3)}
        problem = Problem(sessions, rooms, ['T2', 'T3'], 3, availability, {}, {'late_periods': 0}, 5, set(),
                          locked_sessions=locked)
        result = solve(problem, Constraints(), SolveOptions(time_limit=5, seed=1, pool_size=10))
        self.assertEqual(result['status'], 'FEASIBLE')
        # B's classes both meet on T2 period 1, so A must take L2 (T3); room P1 is shared, so B-L1 (T3 p2) or
        # B-L2 are the only options left with A-L2.
        picks = sorted(tuple(sorted(s['sections'].items())) for s in result['schedules'])
        self.assertEqual(picks, [(((('A', 'N1'), 'L2'), (('B', 'N1'), 'L1'))), (((('A', 'N1'), 'L2'), (('B', 'N1'), 'L2')))])
        for schedule in result['schedules']:
            self.assertEqual(violations(problem, Constraints(), schedule['assignment']), [])
        # Blocking Tuesday mornings leaves no class of A (L2 is on T3 period 1): proven infeasible.
        cons = Constraints.from_dict({'blocked_halves': [['T3', 'morning']], 'morning_periods': 1}, problem)
        none = solve(problem, cons, SolveOptions(time_limit=5, seed=1, explain=False))
        self.assertEqual(none['status'], 'UNSAT')
        self.assertEqual(none['schedules'], [])
        self.assertTrue(any(f['kind'] == 'proof' for f in none['findings']))

    def test_classes_with_free_times_are_placed_together(self):
        for seed in range(8):
            problem = sectioned_problem(seed, days=('T2', 'T3', 'T4'), periods=5)
            cons = random_options(problem, seed)
            result = solve(problem, cons, SolveOptions(time_limit=5, max_iterations=150, seed=seed, pool_size=4))
            self.assertEqual(result['status'], 'FEASIBLE', seed)
            for schedule in result['schedules']:
                self.assertEqual(violations(problem, cons, schedule['assignment']), [])
                for key, sections in option_groups(problem).items():
                    chosen = schedule['sections'][key]
                    self.assertTrue(all(sid in schedule['assignment'] for sid in sections[chosen]))
                    self.assertFalse(any(sid in schedule['assignment']
                                         for sec, ids in sections.items() if sec != chosen for sid in ids))

    def test_no_cap_on_the_placements_of_a_class(self):
        # two free 1-period sessions per class over 5 days x 6 periods x 4 rooms: ~14k placements per class,
        # well past the former 4000 cap, which used to be an input error
        days = ['T2', 'T3', 'T4', 'T5', 'T6']
        rows = ''.join(f'{c}{s}{k},HP{c},GV{c}{s},N1,30,1,normal,{s}\n' for c in 'AB' for s in ('L1', 'L2') for k in (1, 2))
        problem = load_text({
            'sessions.csv': 'session_id,course_id,teacher_id,group_id,size,duration,room_type,section\n' + rows,
            'rooms.csv': 'room_id,capacity,room_type\n' + ''.join(f'P{r},40,normal\n' for r in range(4)),
            'availability.csv': 'teacher_id,day,period,available\n' + ''.join(
                f'GV{c}{s},{d},{p},true\n' for c in 'AB' for s in ('L1', 'L2') for d in days[:5] for p in range(1, 7)),
            'config.json': '{"days": ["T2", "T3", "T4", "T5", "T6"], "periods_per_day": 6}'})
        inst = Instance(problem, Constraints())
        self.assertGreater(min(len(inst.values[i]) for i in range(inst.n)), 4000)
        result = solve(problem, Constraints(), SolveOptions(time_limit=5, max_iterations=50, seed=1, pool_size=3))
        self.assertEqual(result['status'], 'FEASIBLE')
        for schedule in result['schedules']:
            self.assertEqual(validate_schedule(problem, schedule['assignment']), [])

    def test_reproducible_from_seed(self):
        problem = sectioned_problem(5, days=('T2', 'T3', 'T4'), periods=5)
        run = lambda: solve(problem, options=SolveOptions(max_iterations=120, seed=4, pool_size=5))  # noqa: E731
        first, second = run(), run()
        self.assertEqual([s['key'] for s in first['schedules']], [s['key'] for s in second['schedules']])


class DiagnoseTests(unittest.TestCase):
    def test_optional_classes_never_produce_unsound_proofs(self):
        # Class L2 of course A needs GV9, who is never available; L1 is fine -> no proof.
        sessions = [Session('A1', 'A', 'GV1', 'N1', 10, 1, '', section='L1'),
                    Session('A2', 'A', 'GV9', 'N1', 10, 1, '', section='L2')]
        availability = {('GV1', 'T2', 1): True, ('GV9', 'T2', 1): False}
        problem = Problem(sessions, [Room('P1', 50, 'normal')], ['T2'], 1, availability, {}, {}, 5, set())
        self.assertFalse([m for m in diagnose(problem) if m.startswith('Bất khả thi')])
        self.assertEqual(solve(problem, options=SolveOptions(time_limit=2))['status'], 'FEASIBLE')
        dead = Problem(sessions, [Room('P1', 50, 'normal')], ['T2'], 1, {('GV1', 'T2', 1): False,
                                                                           ('GV9', 'T2', 1): False}, {}, {}, 5, set())
        proofs = [m for m in diagnose(dead) if m.startswith('Bất khả thi')]
        self.assertEqual(len(proofs), 1)
        self.assertIn('học phần A', proofs[0])


if __name__ == '__main__':
    unittest.main()
