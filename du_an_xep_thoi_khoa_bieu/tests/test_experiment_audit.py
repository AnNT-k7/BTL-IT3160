"""Check the benchmark's promised input properties independently of its solver."""
import unittest
import itertools

from run_repair_experiments import instance, serializable, scenario_set
from test_audit import independent_value


class ExperimentInputTests(unittest.TestCase):
    def test_variable_rooms_overlap_and_escalating_incidents(self):
        for count, difficulty, rooms, overlap, seed in itertools.product((6, 12, 18), ('open', 'tight'),
                (1, 2, 3), ('low', 'high'), (3161, 3162, 3163)):
            problem, previous = instance(count, seed, difficulty, rooms, overlap)
            self.assertEqual(len(problem.rooms), rooms)
            self.assertIsNotNone(independent_value(problem, previous, previous, {'day': 3, 'period': 2, 'room': 1}))
            self.assertEqual(len({s.group_id for s in problem.sessions}), 2 if overlap == 'high' else 4)
            reached = {0}
            while True:
                expanded = reached | {i for i, session in enumerate(problem.sessions)
                    if any(session.teacher_id == problem.sessions[j].teacher_id
                           or session.group_id == problem.sessions[j].group_id for j in reached)}
                if expanded == reached:
                    break
                reached = expanded
            self.assertEqual(len(reached), count)
            scenarios = scenario_set(problem, previous)
            for amount, name in ((1, 'combined'), (2, 'combined_2'), (3, 'combined_3')):
                changed = scenarios[name]
                self.assertEqual(sum(s.size == 35 for s in changed.sessions), amount)
                self.assertTrue(all(not changed.availability[(s.teacher_id, previous[s.session_id].day,
                                                             previous[s.session_id].period)] for s in problem.sessions[:amount]))
                if amount > 1:
                    before = scenarios['combined' if amount == 2 else 'combined_2']
                    self.assertTrue(before.room_unavailability <= changed.room_unavailability)
    def test_all_planted_inputs_are_feasible_and_resource_graph_is_connected(self):
        for count in (6, 12, 18):
            for difficulty in ('open', 'tight'):
                for seed in (3161, 3162, 3163):
                    problem, previous = instance(count, seed, difficulty)
                    with self.subTest(count=count, difficulty=difficulty, seed=seed):
                        self.assertIsNotNone(independent_value(problem, previous, previous,
                                                               {'day': 3, 'period': 2, 'room': 1}))
                        # Teacher/group edges alone must connect, irrespective of room scarcity.
                        reached = {0}
                        while True:
                            expanded = reached | {i for i, session in enumerate(problem.sessions)
                                if any(session.teacher_id == problem.sessions[j].teacher_id
                                       or session.group_id == problem.sessions[j].group_id for j in reached)}
                            if expanded == reached:
                                break
                            reached = expanded
                        self.assertEqual(len(reached), count)
                        if difficulty == 'tight':
                            self.assertTrue(any(s.duration == 2 for s in problem.sessions))
                            self.assertTrue(any(not available for available in problem.availability.values()))

    def test_seed_recreates_identical_input_and_changes_actual_hard_constraints(self):
        first, previous = instance(18, 3161, 'tight')
        second, second_previous = instance(18, 3161, 'tight')
        third, _ = instance(18, 3162, 'tight')
        self.assertEqual(serializable(first, previous), serializable(second, second_previous))
        self.assertNotEqual(first.availability, third.availability)
