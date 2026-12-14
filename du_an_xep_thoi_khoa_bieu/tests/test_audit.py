"""Independent enumerator: deliberately uses no production feasibility/score helpers."""
import itertools
import json
import random
import unittest
from dataclasses import replace
from unittest.mock import patch

from timetable_ai.core import (InputError, Problem, Room, Session, Slot, export_csv,
                               import_csv, improve_schedule, load_text, solve, validate_schedule)
from timetable_ai.repair import repair_schedule


def independent_value(problem, assignment, previous, costs):
    if set(assignment) != {s.session_id for s in problem.sessions}:
        return None
    occupied = []
    late = preference = moved = cost = 0
    groups = {}
    for session in problem.sessions:
        pos = assignment[session.session_id]
        room = next((r for r in problem.rooms if r.room_id == pos.room_id), None)
        if (room is None or room.capacity < session.size
                or session.room_type and room.room_type != session.room_type
                or pos.day not in problem.days or pos.period < 1
                or pos.period + session.duration - 1 > problem.periods_per_day
                or session.session_id in problem.locked_sessions
                and pos != problem.locked_sessions[session.session_id]):
            return None
        periods = set(range(pos.period, pos.period + session.duration))
        for period in periods:
            if (not problem.availability.get((session.teacher_id, pos.day, period), False)
                    or (pos.room_id, pos.day, period) in problem.room_unavailability):
                return None
            late += period in (problem.late_periods if problem.late_periods is not None
                               else set(range(max(1, problem.periods_per_day - 1), problem.periods_per_day + 1)))
            preference += problem.preferences.get((session.teacher_id, pos.day, period), 0)
        for other, other_pos, other_periods in occupied:
            if (pos.day == other_pos.day and periods & other_periods
                    and (pos.room_id == other_pos.room_id or session.teacher_id == other.teacher_id
                         or session.group_id == other.group_id)):
                return None
        occupied.append((session, pos, periods))
        groups.setdefault((session.group_id, pos.day), set()).update(periods)
        if session.session_id in previous:
            old = previous[session.session_id]
            moved += old != pos
            cost += (costs['day'] * (old.day != pos.day) + costs['period'] * (old.period != pos.period)
                     + costs['room'] * (old.room_id != pos.room_id))
    gaps = sum(sum(p not in periods for p in range(min(periods), max(periods) + 1))
               for periods in groups.values())
    utility = sum(problem.weights.get(key, 1) * value for key, value in
                  [('late_periods', late), ('student_gaps', gaps), ('preference_penalty', preference)])
    return moved, cost, utility


def exhaustive(problem, previous, costs):
    slots = [Slot(d, p, r.room_id) for d in problem.days
             for p in range(1, problem.periods_per_day + 1) for r in problem.rooms]
    values = (independent_value(problem, dict(zip((s.session_id for s in problem.sessions), positions)), previous, costs)
              for positions in itertools.product(slots, repeat=len(problem.sessions)))
    return min((v for v in values if v is not None), default=None)


def tiny():
    return Problem([Session(s, s, s, 'G', 10, 1, 'normal') for s in 'AB'],
                   [Room('R', 20, 'normal'), Room('L', 30, 'lab')], ['D', 'E'], 3,
                   {(s, d, p): True for s in 'AB' for d in ('D', 'E') for p in (1, 2, 3)}, {},
                   {'late_periods': 2, 'student_gaps': 3, 'preference_penalty': 5}, 5, {3})


class IndependentAuditTests(unittest.TestCase):
    def test_multiday_typed_rooms_weighted_gaps_preferences_and_custom_costs(self):
        for seed in range(12):
            rng = random.Random(seed)
            problem = tiny()
            problem.sessions = [replace(s, duration=rng.choice((1, 2)), room_type=rng.choice(('', 'normal', 'lab')),
                                        size=rng.choice((10, 25))) for s in problem.sessions]
            problem.preferences = {k: rng.randrange(4) for k in problem.availability}
            problem.availability = {k: rng.random() > .15 for k in problem.availability}
            old = {'A': Slot('D', 1, 'R'), 'B': Slot('D', 3, 'L')}
            problem.room_unavailability = {('L', 'E', 2)}
            if seed % 3 == 0:
                problem.locked_sessions = {'A': old['A']}
            costs = {'day': 1, 'period': 7, 'room': 0}
            expected = exhaustive(problem, old, costs)
            result = repair_schedule(problem, old, costs=costs)
            with self.subTest(seed=seed):
                self.assertEqual(result['objective'], expected)
                self.assertEqual(result['status'], 'UNSAT' if expected is None else 'FEASIBLE')
                if expected is not None:
                    self.assertEqual(independent_value(problem, result['assignment'], old, costs), expected)
                    self.assertTrue(result['optimal'])
                for flags in itertools.product((False, True), repeat=3):
                    fresh = solve(problem, use_mrv=flags[0], use_degree=flags[1], use_forward_checking=flags[2])
                    self.assertEqual(fresh['status'], 'UNSAT' if expected is None else 'FEASIBLE')
                    if fresh['assignment'] is not None:
                        self.assertIsNotNone(independent_value(problem, fresh['assignment'], old, costs))

    def test_movement_count_dominates_arbitrarily_large_utility(self):
        problem = tiny()
        old = {'A': Slot('D', 1, 'R'), 'B': Slot('D', 3, 'R')}
        problem.preferences = {('A', 'D', 1): 1000000, ('B', 'D', 3): 1000000}
        result = repair_schedule(problem, old, costs={'day': 0, 'period': 0, 'room': 0})
        self.assertEqual(result['assignment'], old)
        self.assertEqual(result['objective'][:2], (0, 0))

    def test_one_expensive_move_beats_two_cheap_moves(self):
        problem = tiny()
        problem.periods_per_day = 2
        problem.rooms = [Room('R', 20, 'normal')]
        problem.weights = {'late_periods': 0, 'student_gaps': 0, 'preference_penalty': 0}
        allowed = {('A', 'D', 2), ('A', 'E', 1), ('B', 'D', 1), ('B', 'D', 2)}
        problem.availability = {key: key in allowed for key in problem.availability}
        old = {'A': Slot('D', 1, 'R'), 'B': Slot('D', 2, 'R')}
        result = repair_schedule(problem, old, costs={'day': 100, 'period': 1, 'room': 0})
        self.assertEqual(result['objective'], (1, 100, 0))
        self.assertEqual(result['assignment'], {'A': Slot('E', 1, 'R'), 'B': old['B']})

    def test_change_cost_dominates_utility_when_move_counts_tie(self):
        problem = tiny()
        problem.sessions = problem.sessions[:1]
        problem.rooms = [Room('R', 20, 'normal'), Room('S', 20, 'normal')]
        problem.room_unavailability = {('R', 'D', 1)}
        problem.preferences = {('A', 'D', 1): 1000000}
        old = {'A': Slot('D', 1, 'R')}
        result = repair_schedule(problem, old)
        self.assertEqual(result['assignment'], {'A': Slot('D', 1, 'S')})
        self.assertEqual(result['objective'][:2], (1, 1))

    def test_timeout_after_first_new_solution_keeps_verified_incumbent(self):
        problem = tiny()
        old = {'A': Slot('D', 1, 'R'), 'B': Slot('D', 2, 'R')}
        problem.room_unavailability = {('R', 'D', 1)}
        expired = [False]
        def checked(p, assignment):
            errors = validate_schedule(p, assignment)
            if not errors:
                expired[0] = True
            return errors
        with patch('timetable_ai.repair.time.perf_counter', side_effect=lambda: 2.0 if expired[0] else 0.0), \
                patch('timetable_ai.repair.validate_schedule', side_effect=checked):
            result = repair_schedule(problem, old, time_limit=1)
        self.assertEqual(result['status'], 'FEASIBLE')
        self.assertTrue(result['timed_out'])
        self.assertFalse(result['optimal'])
        self.assertIsNotNone(independent_value(problem, result['assignment'], old, {'day': 3, 'period': 2, 'room': 1}))

    def test_local_optimization_preserves_lock_and_export_roundtrip(self):
        problem = tiny()
        old = {'A': Slot('D', 3, 'R'), 'B': Slot('E', 3, 'R')}
        problem.locked_sessions = {'A': old['A']}
        problem.preferences = {('B', 'E', 3): 100}
        result = improve_schedule(problem, old)
        self.assertEqual(result['assignment']['A'], old['A'])
        self.assertLess(result['after']['total'], result['before']['total'])
        self.assertEqual(import_csv(export_csv(problem, result['assignment'])), result['assignment'])
        for bad in ({**old, 'A': Slot('D', 1, 'R')}, {**old, 'UNKNOWN': Slot('E', 1, 'L')}):
            with self.assertRaises(ValueError):
                export_csv(problem, bad)


class MalformedAuditTests(unittest.TestCase):
    def files(self):
        return {'config.json': json.dumps({'days': ['D'], 'periods_per_day': 3}),
                'sessions.csv': 'session_id,course_id,teacher_id,group_id,size,duration,room_type\nA,C,T,G,10,2,normal\n',
                'rooms.csv': 'room_id,capacity,room_type\nR,20,normal\n',
                'availability.csv': 'teacher_id,day,period,available\nT,D,1,true\nT,D,2,true\n'}

    def test_optional_constraint_files_reject_duplicate_unknown_and_invalid_references(self):
        for filename, text in [
            ('room_unavailability.csv', 'room_id,day,period\nR,D,1\nR,D,1\n'),
            ('room_unavailability.csv', 'room_id,day,period\nUNKNOWN,D,1\n'),
            ('room_unavailability.csv', 'room_id,day,period\nR,D,4\n'),
            ('locked_sessions.csv', 'session_id,day,start_period,room_id\nUNKNOWN,D,1,R\n'),
            ('locked_sessions.csv', 'session_id,day,start_period,room_id\nA,D,3,R\n'),
            ('locked_sessions.csv', 'session_id,day,start_period,room_id\nA,D,1,R\nA,D,1,R\n')]:
            with self.subTest(filename=filename, text=text), self.assertRaises(InputError):
                load_text({**self.files(), filename: text})

    def test_missing_second_period_is_unavailable(self):
        files = self.files()
        files['availability.csv'] = 'teacher_id,day,period,available\nT,D,1,true\n'
        self.assertEqual(solve(load_text(files))['status'], 'UNSAT')

    def test_invalid_costs_and_previous_shapes_are_rejected_even_at_zero_budget(self):
        for costs in ({'day': -1, 'period': 2, 'room': 1}, {'day': float('nan'), 'period': 2, 'room': 1},
                      {'day': True, 'period': 2, 'room': 1}, {'day': 3}, []):
            with self.subTest(costs=costs), self.assertRaises(ValueError):
                repair_schedule(tiny(), {}, 0, costs)
        for previous in ([], {'A': None}, {'A': Slot('D', True, 'R')}, {'': Slot('D', 1, 'R')}):
            with self.subTest(previous=previous), self.assertRaises(InputError):
                repair_schedule(tiny(), previous, 0)

    def test_malformed_schedule_csv_is_not_silently_repaired(self):
        for text in ('session_id,day,start_period,room_id\nA,D,1,R\nA,D,2,R\n',
                     'session_id,day,start_period,room_id\nA,D,1.5,R\n',
                     'session_id,day,start_period,room_id\nA,D,0,R\n',
                     'session_id,day,start_period,room_id\nA,D,1\n'):
            with self.subTest(text=text), self.assertRaises(InputError):
                import_csv(text)

    def test_previous_slot_identifiers_must_be_strings(self):
        for slot in (Slot(['D'], 1, 'R'), Slot('D', 1, ['R']), Slot(123, 1, 'R'), Slot('D', 1, 123)):
            with self.subTest(slot=slot), self.assertRaises(InputError):
                repair_schedule(tiny(), {'A': slot}, 0)
