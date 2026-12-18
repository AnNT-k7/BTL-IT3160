
import unittest
from dataclasses import replace
from pathlib import Path
from timetable_ai.core import load_directory, validate_schedule, score, explain_slot, Problem, Room, Session, Slot
from timetable_ai.lns import SolveOptions, solve as lns_solve
from support import csv_problem


def solve(problem):
    return lns_solve(problem, options=SolveOptions(time_limit=20, max_iterations=150, seed=0, pool_size=1))


class ConstraintTests(unittest.TestCase):
    def test_conflict_messages_identify_day_and_actual_overlapping_periods(self):
        a = Session('A', 'C', 'T', 'G', 10, 2, '')
        b = Session('B', 'C', 'T', 'G', 10, 2, '')
        problem = Problem([a, b], [Room('R', 20, '')], ['D'], 4,
                          {('T', 'D', p): True for p in range(1, 5)}, {}, {}, 1)
        reasons = explain_slot(problem, {'B': Slot('D', 2, 'R')}, 'A', Slot('D', 1, 'R'))
        for prefix in ('Trùng phòng R', 'Trùng giảng viên T', 'Trùng nhóm G'):
            message = next(text for text in reasons if text.startswith(prefix))
            self.assertIn('buổi B', message)
            self.assertIn('D', message)
            self.assertIn('tiết 2', message)

    def setUp(self):
        self.problem = csv_problem()
        self.assignment = solve(self.problem)['assignment']

    def test_outage_covers_second_period_and_solver_avoids_it(self):
        session = next(s for s in self.problem.sessions if s.duration == 2)
        slot = self.assignment[session.session_id]
        problem = replace(self.problem, room_unavailability={(slot.room_id, slot.day, slot.period + 1)})
        self.assertIn(f'room_unavailable:{session.session_id}', validate_schedule(problem, self.assignment))
        result = solve(problem)
        self.assertEqual(result['status'], 'FEASIBLE')
        self.assertEqual(validate_schedule(problem, result['assignment']), [])

    def test_locked_outage_is_unsat(self):
        sid, slot = next(iter(self.assignment.items()))
        problem = replace(self.problem, locked_sessions={sid: slot},
                          room_unavailability={(slot.room_id, slot.day, slot.period)})
        self.assertEqual(solve(problem)['status'], 'UNSAT')

    def test_configurable_late_periods(self):
        self.assertEqual(score(replace(self.problem, late_periods=set()), self.assignment)['late_periods'], 0)
        all_late = replace(self.problem, late_periods=set(range(1, self.problem.periods_per_day + 1)))
        self.assertEqual(score(all_late, self.assignment)['late_periods'], sum(s.duration for s in self.problem.sessions))
