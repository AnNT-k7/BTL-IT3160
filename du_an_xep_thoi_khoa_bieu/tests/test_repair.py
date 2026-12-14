import itertools
import unittest
from dataclasses import replace
from timetable_ai.core import Problem, Room, Session, Slot, validate_schedule, score
from timetable_ai.repair import repair_schedule, change_summary


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.problem = Problem([Session(x, x, x, 'G', 10, 1, '') for x in 'AB'],
                               [Room('R', 20, '')], ['D'], 3,
                               {(x, 'D', p): True for x in 'AB' for p in (1, 2, 3)}, {},
                               {'late_periods': 1, 'student_gaps': 1, 'preference_penalty': 1}, 1)
        self.old = {'A': Slot('D', 1, 'R'), 'B': Slot('D', 2, 'R')}

    def test_unchanged_is_preserved(self):
        result = repair_schedule(self.problem, self.old)
        self.assertEqual(result['assignment'], self.old)
        self.assertTrue(result['optimal'])

    def test_outage_matches_exhaustive_optimum(self):
        problem = replace(self.problem, room_unavailability={('R', 'D', 1)})
        candidates = []
        for periods in itertools.product((1, 2, 3), repeat=2):
            assignment = {sid: Slot('D', p, 'R') for sid, p in zip('AB', periods)}
            if not validate_schedule(problem, assignment):
                changes = change_summary(self.old, assignment)
                candidates.append((changes['changed_sessions'], changes['change_cost'], score(problem, assignment)['total']))
        result = repair_schedule(problem, self.old)
        self.assertEqual(result['objective'], min(candidates))
        self.assertEqual(validate_schedule(problem, result['assignment']), [])
        self.assertTrue(result['optimal'])

    def test_zero_budget_retains_valid_incumbent(self):
        result = repair_schedule(self.problem, self.old, 0)
        self.assertEqual(result['assignment'], self.old)
        self.assertTrue(result['timed_out'])
        self.assertFalse(result['optimal'])

    def test_zero_budget_without_incumbent_is_timeout(self):
        self.assertEqual(repair_schedule(self.problem, {}, 0)['status'], 'TIMEOUT')

    def test_locked_outage_is_proven_unsat(self):
        problem = replace(self.problem, locked_sessions={'A': self.old['A']}, room_unavailability={('R', 'D', 1)})
        self.assertEqual(repair_schedule(problem, self.old)['status'], 'UNSAT')

    def test_additive_component_cost(self):
        result = change_summary({'A': Slot('D', 1, 'R')}, {'A': Slot('E', 2, 'S')})
        self.assertEqual((result['changed_sessions'], result['change_cost']), (1, 6))

    def test_added_and_removed_sessions_are_reported_separately(self):
        old = {'A': self.old['A'], 'REMOVED': Slot('D', 3, 'R')}
        result = repair_schedule(self.problem, old)
        self.assertEqual(result['status'], 'FEASIBLE')
        self.assertEqual(result['changes']['changed_sessions'], 0)
        kinds = {r['session_id']: r['kind'] for r in result['changes']['rows']}
        self.assertEqual(kinds, {'A': 'unchanged', 'B': 'added', 'REMOVED': 'removed'})
