
from data_paths import DATA_ROOT
import unittest
import copy
from dataclasses import replace
from unittest.mock import patch
from pathlib import Path
from timetable_ai.core import load_directory, validate_schedule
from timetable_ai.diagnostics import diagnose, suggest_adjustments
from timetable_ai.core import Slot
from test_audit import tiny, exhaustive, independent_value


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
             patch('timetable_ai.diagnostics.solve') as fresh, patch('timetable_ai.diagnostics.repair_schedule') as repair:
            for options in ({'time_limit': 0}, {'max_trials': 0}):
                self.assertEqual(suggest_adjustments(tiny(), allowed=('open_availability',), **options), [])
            domain.assert_not_called()
            fresh.assert_not_called()
            repair.assert_not_called()

    def test_deadline_expired_in_preparation_is_undetermined_without_solver_calls(self):
        with patch('timetable_ai.diagnostics.domain', side_effect=TimeoutError), \
             patch('timetable_ai.diagnostics.solve') as fresh, patch('timetable_ai.diagnostics.repair_schedule') as repair:
            self.assertEqual(suggest_adjustments(tiny(), allowed=('unlock',), time_limit=1), [])
            fresh.assert_not_called()
            repair.assert_not_called()

    def test_unlock_proposal_matches_independently_applied_copy_and_exhaustive_oracle(self):
        problem = tiny()
        problem.sessions = problem.sessions[:1]
        problem.locked_sessions = {'A': Slot('D', 1, 'R')}
        problem.room_unavailability = {('R', 'D', 1)}
        original = copy.deepcopy(problem)
        previous = dict(problem.locked_sessions)
        proposals = suggest_adjustments(problem, allowed=('unlock',), previous=previous)
        self.assertEqual(len(proposals), 1)
        proposal = proposals[0]
        independently_applied = replace(copy.deepcopy(original), locked_sessions={})
        expected = exhaustive(independently_applied, previous, {'day': 3, 'period': 2, 'room': 1})
        self.assertEqual(proposal['problem'], independently_applied)
        self.assertTrue(proposal['verified'])
        self.assertEqual(proposal['objective'], expected)
        self.assertEqual(independent_value(independently_applied, proposal['assignment'], previous,
                                          {'day': 3, 'period': 2, 'room': 1}), expected)
        self.assertEqual(problem, original)

    def test_open_availability_checks_two_period_duration_and_does_not_mutate_original(self):
        problem = tiny()
        problem.sessions = [replace(problem.sessions[0], duration=2)]
        problem.rooms = problem.rooms[:1]
        problem.days = ['D']
        problem.availability = {('A', 'D', 1): True, ('A', 'D', 2): False, ('A', 'D', 3): False}
        original = copy.deepcopy(problem)
        previous = {'A': Slot('D', 1, 'R')}
        proposals = suggest_adjustments(problem, allowed=('open_availability',), previous=previous)
        self.assertEqual(len(proposals), 2)
        for period, proposal in zip((2, 3), proposals):
            independently_applied = replace(copy.deepcopy(original),
                availability={**original.availability, ('A', 'D', period): True})
            expected = exhaustive(independently_applied, previous, {'day': 3, 'period': 2, 'room': 1})
            self.assertEqual(proposal['problem'], independently_applied)
            self.assertEqual(proposal['verified'], expected is not None)
            self.assertEqual(proposal['objective'], expected)
            if expected is not None:
                self.assertEqual(independent_value(independently_applied, proposal['assignment'], previous,
                                                  {'day': 3, 'period': 2, 'room': 1}), expected)
        self.assertEqual(problem, original)

    def test_teacher_overload_has_specific_evidence(self):
        problem = load_directory((DATA_ROOT / '03-application-data/unsat'))
        self.assertTrue(any('Bất khả thi: giảng viên' in text for text in diagnose(problem)))

    def test_authorized_proposal_is_resolved_without_mutation(self):
        problem = load_directory((DATA_ROOT / '03-application-data/repair_demo'))
        blocked = set(problem.room_unavailability)
        proposals = suggest_adjustments(problem, allowed=('open_room',))
        self.assertEqual(len(proposals), 1)
        self.assertEqual(proposals[0]['status'], 'FEASIBLE')
        self.assertEqual(validate_schedule(proposals[0]['problem'], proposals[0]['assignment']), [])
        self.assertEqual(problem.room_unavailability, blocked)
        self.assertEqual(suggest_adjustments(problem), [])
