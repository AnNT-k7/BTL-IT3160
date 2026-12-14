"""Independent tiny enumeration: do not use solver domains or conflict code."""
import itertools
import random
import unittest

from timetable_ai.core import Problem, Room, Session, Slot, solve
from timetable_ai.repair import repair_schedule


def oracle(problem, previous):
    candidates = []
    for slots in itertools.product([Slot('D', p, r.room_id) for p in (1, 2, 3) for r in problem.rooms], repeat=len(problem.sessions)):
        valid = True
        for index, (session, slot) in enumerate(zip(problem.sessions, slots)):
            room = next(r for r in problem.rooms if r.room_id == slot.room_id)
            occupied = set(range(slot.period, slot.period + session.duration))
            if max(occupied) > 3 or room.capacity < session.size:
                valid = False
            if any(not problem.availability.get((session.teacher_id, 'D', p), False) or (slot.room_id, 'D', p) in problem.room_unavailability for p in occupied):
                valid = False
            if session.session_id in problem.locked_sessions and problem.locked_sessions[session.session_id] != slot:
                valid = False
            for other, pos in zip(problem.sessions[:index], slots[:index]):
                if occupied & set(range(pos.period, pos.period + other.duration)) and (slot.room_id == pos.room_id or session.teacher_id == other.teacher_id or session.group_id == other.group_id):
                    valid = False
        if valid:
            changed = cost = late = 0
            for session, slot in zip(problem.sessions, slots):
                old = previous.get(session.session_id)
                if old:
                    changed += old != slot
                    cost += 3 * (old.day != slot.day) + 2 * (old.period != slot.period) + (old.room_id != slot.room_id)
                late += sum(p > 1 for p in range(slot.period, slot.period + session.duration))
            candidates.append((changed, cost, late))
    return min(candidates) if candidates else None


class OracleTests(unittest.TestCase):
    def test_randomized_tiny_instances_and_all_heuristic_switches(self):
        for seed in range(24):
            rng = random.Random(seed)
            sessions = [Session(x, x, f'T{rng.randrange(2)}', f'G{rng.randrange(2)}', 10, rng.choice((1, 1, 2)), '') for x in 'ABC']
            availability = {(f'T{t}', 'D', p): rng.random() > .2 for t in range(2) for p in (1, 2, 3)}
            old = {x: Slot('D', i + 1, 'R1') for i, x in enumerate('ABC')}
            problem = Problem(sessions, [Room('R1', 20, ''), Room('R2', 20, '')], ['D'], 3,
                              availability, {}, {'late_periods': 1, 'student_gaps': 0, 'preference_penalty': 0}, 2,
                              room_unavailability={('R1', 'D', rng.randrange(1, 4))},
                              locked_sessions={'A': old['A']} if seed % 4 == 0 else {})
            expected = oracle(problem, old)
            result = repair_schedule(problem, old)
            self.assertEqual(result['objective'], expected, seed)
            self.assertEqual(result['status'], 'UNSAT' if expected is None else 'FEASIBLE', seed)
            self.assertEqual(result['optimal'], expected is not None)
            for mrv, degree, fc in itertools.product((False, True), repeat=3):
                actual = solve(problem, use_mrv=mrv, use_degree=degree, use_forward_checking=fc)
                self.assertEqual(actual['status'], 'UNSAT' if expected is None else 'FEASIBLE', (seed, mrv, degree, fc))
