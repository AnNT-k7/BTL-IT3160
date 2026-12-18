"""Independent enumerator: deliberately uses no production feasibility/score helpers."""
import itertools
import json
import random
import unittest
from dataclasses import replace
from unittest.mock import patch

from timetable_ai.core import (InputError, Problem, Room, Session, Slot, export_csv,
                               import_csv, load_text, score, validate_schedule)
from timetable_ai.lns import SolveOptions, solve


def independent_value(problem, assignment):
    if set(assignment) != {s.session_id for s in problem.sessions}:
        return None
    occupied = []
    late = preference = 0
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
    gaps = sum(sum(p not in periods for p in range(min(periods), max(periods) + 1))
               for periods in groups.values())
    utility = sum(problem.weights.get(key, 1) * value for key, value in
                  [('late_periods', late), ('student_gaps', gaps), ('preference_penalty', preference)])
    return utility


def exhaustive(problem):
    slots = [Slot(d, p, r.room_id) for d in problem.days
             for p in range(1, problem.periods_per_day + 1) for r in problem.rooms]
    values = (independent_value(problem, dict(zip((s.session_id for s in problem.sessions), positions)))
              for positions in itertools.product(slots, repeat=len(problem.sessions)))
    return min((v for v in values if v is not None), default=None)


def tiny():
    return Problem([Session(s, s, s, 'G', 10, 1, 'normal') for s in 'AB'],
                   [Room('R', 20, 'normal'), Room('L', 30, 'lab')], ['D', 'E'], 3,
                   {(s, d, p): True for s in 'AB' for d in ('D', 'E') for p in (1, 2, 3)}, {},
                   {'late_periods': 2, 'student_gaps': 3, 'preference_penalty': 5}, 5, {3})


class IndependentAuditTests(unittest.TestCase):
    def test_lns_preserves_lock_beats_a_bad_schedule_and_export_roundtrip(self):
        problem = tiny()
        old = {'A': Slot('D', 3, 'R'), 'B': Slot('E', 3, 'R')}
        problem.locked_sessions = {'A': old['A']}
        problem.preferences = {('B', 'E', 3): 100}
        result = solve(problem, options=SolveOptions(time_limit=10, seed=0, pool_size=3))
        best = result['assignment']
        self.assertEqual(best['A'], old['A'])
        self.assertLess(score(problem, best)['total'], score(problem, old)['total'])
        for item in result['schedules']:
            self.assertEqual(validate_schedule(problem, item['assignment']), [])
        self.assertEqual(import_csv(export_csv(problem, best)), best)
        for bad in ({**old, 'A': Slot('D', 1, 'R')}, {**old, 'UNKNOWN': Slot('E', 1, 'L')}):
            with self.assertRaises(ValueError):
                export_csv(problem, bad)


class ExhaustiveOptimumTests(unittest.TestCase):
    def test_lns_reaches_the_independently_enumerated_optimum(self):
        for seed in range(6):
            rng = random.Random(seed)
            problem = tiny()
            problem.preferences = {(s, d, p): rng.randrange(4) for s in 'AB' for d in ('D', 'E') for p in (1, 2, 3)}
            expected = exhaustive(problem)
            result = solve(problem, options=SolveOptions(time_limit=10, seed=seed, pool_size=2))
            with self.subTest(seed=seed):
                self.assertAlmostEqual(independent_value(problem, result['assignment']), expected)
                self.assertAlmostEqual(result['schedules'][0]['cost'], expected)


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
        self.assertEqual(solve(load_text(files), options=SolveOptions(time_limit=5))['status'], 'UNSAT')

    def test_malformed_schedule_csv_is_not_silently_repaired(self):
        for text in ('session_id,day,start_period,room_id\nA,D,1,R\nA,D,2,R\n',
                     'session_id,day,start_period,room_id\nA,D,1.5,R\n',
                     'session_id,day,start_period,room_id\nA,D,0,R\n',
                     'session_id,day,start_period,room_id\nA,D,1\n'):
            with self.subTest(text=text), self.assertRaises(InputError):
                import_csv(text)
