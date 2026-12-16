import sys
import tempfile
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate_ud2 import load_instance, validate


INSTANCE = '''Name: tiny
Courses: 2
Rooms: 2
Days: 2
Periods_per_day: 3
Curricula: 1
Min_Max_Daily_Lectures: 2 5
UnavailabilityConstraints: 1
RoomConstraints: 1

COURSES:
A T1 2 2 20 0
B T2 1 1 5 0
ROOMS:
R1 10 0
R2 30 0
CURRICULA:
C 2 A B
UNAVAILABILITY_CONSTRAINTS:
B 1 2
ROOM_CONSTRAINTS:
A R2
END.
'''


class UD2CheckerTests(unittest.TestCase):
    def check_schedule(self, text):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            (p / 'input.ectt').write_text(INSTANCE)
            (p / 'schedule.sol').write_text(text)
            return validate(load_instance(p / 'input.ectt'), p / 'schedule.sol')

    def test_capacity_is_soft_and_cost_components_are_independent(self):
        r = self.check_schedule('A R1 0 0\nA R2 0 2\nB R1 1 0\nCost: 22\n')
        self.assertTrue(r['feasible'])
        self.assertEqual(r['soft_components'], dict(room_capacity=10, room_stability=1,
                                                   min_working_days=1, isolated_lectures=3))
        self.assertEqual(r['cost'], 22)
        self.assertTrue(r['cost_matches'])

    def test_curriculum_adjacency_and_min_days(self):
        r = self.check_schedule('A R2 0 0\nA R2 1 0\nB R1 0 1\nCost: 2\n')
        self.assertTrue(r['feasible'])
        self.assertEqual(r['cost'], 2)

    def test_hard_conflicts_and_unavailability(self):
        r = self.check_schedule('A R1 1 2\nA R2 0 0\nB R1 1 2\n')
        self.assertFalse(r['feasible'])
        for name in ('room_occupancy', 'curriculum_conflicts', 'unavailability'):
            self.assertGreater(r['hard_components'][name], 0)

    def test_incomplete_schedule_and_invalid_assignment_rejected(self):
        r = self.check_schedule('A R2 0 0\nB BAD 0 1\n')
        self.assertFalse(r['feasible'])
        self.assertGreater(r['hard_components']['lecture_count'], 0)
        self.assertGreater(r['hard_components']['invalid_assignment'], 0)

    def test_wrong_reported_cost_rejected(self):
        r = self.check_schedule('A R2 0 0\nA R2 1 0\nB R1 0 1\nCost: 0\n')
        self.assertTrue(r['feasible'])
        self.assertFalse(r['cost_matches'])

    def test_same_course_cannot_use_two_rooms_in_same_period(self):
        r = self.check_schedule('A R1 0 0\nA R2 0 0\nB R1 0 1\n')
        self.assertFalse(r['feasible'])
        self.assertEqual(r['hard_components']['same_course_overlap'], 1)


if __name__ == '__main__':
    unittest.main()
