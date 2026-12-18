
from support import csv_problem
import unittest
import copy
from dataclasses import replace
from unittest.mock import patch
from pathlib import Path
from timetable_ai.core import load_directory, validate_schedule
from timetable_ai.diagnostics import diagnose, suggest_adjustments
from timetable_ai.core import Slot
from test_audit import tiny


class DiagnosticTests(unittest.TestCase):
    def test_suggestion_budgets_reject_nonfinite_bool_and_wrong_types(self):
        for limit in (float('nan'), float('inf'), float('-inf'), True, False, -1, None, '1'):
            with self.subTest(time_limit=limit), self.assertRaises(ValueError):
                suggest_adjustments(tiny(), allowed=('unlock',), time_limit=limit)
        for trials in (float('nan'), float('inf'), True, False, -1, 1.5, None, '1'):
            with self.subTest(max_trials=trials), self.assertRaises(ValueError):
                suggest_adjustments(tiny(), allowed=('unlock',), max_trials=trials)

    def test_zero_suggestion_budget_does_not_prepare_domains_or_solve(self):
        with patch('timetable_ai.diagnostics.domain', side_effect=AssertionError('budget spent before domain generation')) as domain, \
             patch('timetable_ai.lns.solve') as fresh:
            for options in ({'time_limit': 0}, {'max_trials': 0}):
                self.assertEqual(suggest_adjustments(tiny(), allowed=('open_availability',), **options), [])
            domain.assert_not_called()
            fresh.assert_not_called()

    def test_deadline_expired_in_preparation_is_undetermined_without_solver_calls(self):
        with patch('timetable_ai.diagnostics.domain', side_effect=TimeoutError), \
             patch('timetable_ai.lns.solve') as fresh:
            self.assertEqual(suggest_adjustments(tiny(), allowed=('unlock',), time_limit=1), [])
            fresh.assert_not_called()

    def test_teacher_overload_has_specific_evidence(self):
        problem = csv_problem(overload=True)
        self.assertTrue(any('Bất khả thi: giảng viên' in text for text in diagnose(problem)))

    def test_authorized_proposal_is_resolved_without_mutation(self):
        problem = tiny()
        problem.sessions = problem.sessions[:1]
        problem.rooms = problem.rooms[:1]
        problem.room_unavailability = {('R', d, p) for d in problem.days for p in (1, 2, 3)}
        blocked = set(problem.room_unavailability)
        proposals = suggest_adjustments(problem, allowed=('open_room',), max_trials=1)
        self.assertEqual(len(proposals), 1)
        self.assertEqual(proposals[0]['status'], 'FEASIBLE')
        self.assertEqual(validate_schedule(proposals[0]['problem'], proposals[0]['assignment']), [])
        self.assertEqual(problem.room_unavailability, blocked)
        self.assertEqual(suggest_adjustments(problem), [])
