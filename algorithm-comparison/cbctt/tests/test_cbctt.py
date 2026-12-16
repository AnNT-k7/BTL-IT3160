"""Tests for the CB-CTT benchmark module. From ``algorithm-comparison``::

    python -m unittest discover -s cbctt/tests -t . -v
"""
import importlib
import unittest
from pathlib import Path

from cbctt.common import Budget
from cbctt.evaluator import evaluate, read_solution, write_solution
from cbctt.instance import load_ctt, parse_ctt
from cbctt.worker import ALGORITHMS

TOY = """Name: Toy
Courses: 3
Rooms: 2
Days: 2
Periods_per_day: 3
Curricula: 1
Constraints: 1

COURSES:
c1 t1 2 2 30
c2 t2 2 1 20
c3 t1 1 1 50

ROOMS:
rA 40
rB 25

CURRICULA:
q1 2 c1 c2

UNAVAILABILITY_CONSTRAINTS:
c3 0 0

END.
"""

COMP01 = Path(__file__).resolve().parents[3] / 'data-collected' / '05-cbctt-itc2007' / 'instances' / 'comp01.ctt'


class EvaluatorTest(unittest.TestCase):
    def setUp(self):
        self.inst = parse_ctt(TOY)

    def test_parse(self):
        inst = self.inst
        self.assertEqual((len(inst.courses), len(inst.rooms), inst.periods), (3, 2, 6))
        self.assertEqual(inst.conflicts[0], {1, 2})       # curriculum q1 + teacher t1
        self.assertEqual(inst.conflicts[1], {0})
        self.assertFalse(inst.available[2][0])

    def test_hand_computed_costs(self):
        sol = 'c1 rA 0 0\nc1 rB 1 0\nc2 rB 0 1\nc2 rB 0 1\nc3 rA 0 0\n'
        e = evaluate(self.inst, read_solution(self.inst, sol))
        self.assertEqual(e.skipped_entries, 1)             # repeated c2 entry
        self.assertEqual((e.lectures, e.conflicts, e.availability, e.room_occupancy), (1, 1, 1, 1))
        self.assertEqual(e.room_capacity, 5 + 10)
        self.assertEqual(e.min_working_days, 0)
        self.assertEqual(e.curriculum_compactness, 2)      # c1 alone at day 1, slot 0
        self.assertEqual(e.room_stability, 1)              # c1 uses two rooms
        self.assertEqual((e.hard, e.soft, e.feasible), (4, 18, False))

    def test_solution_roundtrip(self):
        a = [(0, 0, 1), (0, 0, 4), (1, 1, 2), (1, 1, 5), (2, 0, 2)]
        self.assertEqual(sorted(read_solution(self.inst, write_solution(self.inst, a))), sorted(a))

    @unittest.skipUnless(COMP01.exists(), 'comp01.ctt not downloaded')
    def test_comp01_header(self):
        inst = load_ctt(COMP01)
        self.assertEqual((len(inst.courses), inst.total_lectures, len(inst.rooms), inst.periods,
                          len(inst.curricula), len(inst.unavailable)), (30, 160, 6, 30, 14, 53))


class SolverTest(unittest.TestCase):
    def test_every_solver_is_feasible_on_toy(self):
        inst = parse_ctt(TOY)
        for name, module in ALGORITHMS.items():
            with self.subTest(solver=name):
                res = importlib.import_module(module).solve(inst, Budget(1.5), seed=1)
                e = evaluate(inst, res.assignments)
                self.assertEqual(e.hard, 0, (name, res.status, e))

    def test_exact_model_objective_matches_evaluator_at_optimum(self):
        inst = parse_ctt(TOY)
        for name in ('cpsat', 'milp'):
            with self.subTest(solver=name):
                res = importlib.import_module(ALGORITHMS[name]).solve(inst, Budget(10))
                self.assertEqual(res.status, 'OPTIMAL')
                self.assertAlmostEqual(res.info['model_objective'], evaluate(inst, res.assignments).soft)


if __name__ == '__main__':
    unittest.main()
