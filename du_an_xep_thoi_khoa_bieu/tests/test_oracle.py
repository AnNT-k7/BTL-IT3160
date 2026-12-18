"""Independent tiny enumeration (no solver domain or conflict code): LNS must agree with
brute force on feasibility and, on these exhaustively searchable instances, on the
optimal cost."""
import itertools
import random
import unittest

from timetable_ai.core import Problem, Room, Session, Slot, validate_schedule
from timetable_ai.lns import SolveOptions, solve


def oracle(problem):
    """Minimum number of late periods (period > 1) over all valid schedules, or None."""
    best = None
    for slots in itertools.product([Slot('D', p, r.room_id) for p in (1, 2, 3) for r in problem.rooms],
                                   repeat=len(problem.sessions)):
        valid = True
        for index, (session, slot) in enumerate(zip(problem.sessions, slots)):
            room = next(r for r in problem.rooms if r.room_id == slot.room_id)
            occupied = set(range(slot.period, slot.period + session.duration))
            if max(occupied) > 3 or room.capacity < session.size:
                valid = False
            if any(not problem.availability.get((session.teacher_id, 'D', p), False)
                   or (slot.room_id, 'D', p) in problem.room_unavailability for p in occupied):
                valid = False
            if session.session_id in problem.locked_sessions and problem.locked_sessions[session.session_id] != slot:
                valid = False
            for other, pos in zip(problem.sessions[:index], slots[:index]):
                if occupied & set(range(pos.period, pos.period + other.duration)) and (
                        slot.room_id == pos.room_id or session.teacher_id == other.teacher_id
                        or session.group_id == other.group_id):
                    valid = False
        if valid:
            late = sum(p > 1 for session, slot in zip(problem.sessions, slots)
                       for p in range(slot.period, slot.period + session.duration))
            best = late if best is None else min(best, late)
    return best


class OracleTests(unittest.TestCase):
    def test_randomized_tiny_instances_match_brute_force(self):
        for seed in range(24):
            rng = random.Random(seed)
            sessions = [Session(x, x, f'T{rng.randrange(2)}', f'G{rng.randrange(2)}', 10, rng.choice((1, 1, 2)), '')
                        for x in 'ABC']
            availability = {(f'T{t}', 'D', p): rng.random() > .2 for t in range(2) for p in (1, 2, 3)}
            problem = Problem(sessions, [Room('R1', 20, ''), Room('R2', 20, '')], ['D'], 3, availability, {},
                              {'late_periods': 1, 'student_gaps': 0, 'preference_penalty': 0}, 2,
                              late_periods={2, 3},
                              room_unavailability={('R1', 'D', rng.randrange(1, 4))},
                              locked_sessions={'A': Slot('D', 1, 'R1')} if seed % 4 == 0 else {})
            expected = oracle(problem)
            for run_seed in (0, 1):
                result = solve(problem, options=SolveOptions(time_limit=10, seed=run_seed, pool_size=3))
                with self.subTest(seed=seed, run_seed=run_seed):
                    self.assertEqual(result['status'], 'UNSAT' if expected is None else 'FEASIBLE')
                    if expected is not None:
                        self.assertEqual(result['schedules'][0]['cost'], expected)
                        for item in result['schedules']:
                            self.assertEqual(validate_schedule(problem, item['assignment']), [])
