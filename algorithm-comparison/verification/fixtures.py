"""Deterministic handcrafted fixtures; imports core data classes only.

build_fixtures() returns {name: (Problem, previous_or_None, expected_dict)}.
Coordinator may materialize these, labeled GENERATED_HANDCRAFTED; oracle is separate.
"""
from dataclasses import replace
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'du_an_xep_thoi_khoa_bieu'))
from timetable_ai.core import Problem, Room, Session, Slot


def base(count=1, periods=3):
    sessions = [Session(chr(65+i), 'C', f'T{i}', 'G', 10, 1, 'normal') for i in range(count)]
    return Problem(sessions, [Room('R', 10, 'normal')], ['D'], periods,
                   {(s.teacher_id, 'D', t): True for s in sessions for t in range(1, periods+1)},
                   {}, {'late_periods': 1., 'student_gaps': 1., 'preference_penalty': 1.}, 10,
                   late_periods=set())


def build_fixtures():
    out = {}
    p = base(periods=1)
    out['fresh_unique'] = p, None, {'feasible': True, 'solutions': 1, 'objective': (0,)}
    p = base()
    p.preferences = {('T0', 'D', 1): 5, ('T0', 'D', 2): 2}
    out['fresh_quality'] = p, None, {'feasible': True, 'solutions': 3, 'objective': (0,)}
    p = base(count=3)
    p.availability = {('T0','D',1): True, ('T1','D',3): True, ('T2','D',2): True}
    out['fresh_gapfill'] = p, None, {'feasible': True, 'solutions': 1, 'objective': (0,)}
    p = base()
    old = {'A': Slot('D', 1, 'R')}
    out['repair_unchanged'] = p, old, {'feasible': True, 'objective': (0,0,0)}
    p = replace(p, room_unavailability={('R','D',1)})
    out['repair_forced'] = p, old, {'feasible': True, 'objective': (1,2,0)}
    out['repair_locked_unsat'] = replace(p, locked_sessions=old), old, {'feasible': False}
    p = base(count=2, periods=2)
    p.availability = {('T0','D',1): True, ('T0','D',2): True, ('T1','D',1): True}
    out['fresh_backtrack'] = p, None, {'feasible': True, 'solutions': 1, 'objective': (0,)}
    p = base(count=2, periods=1)
    p.preferences = {('T1','D',1): 5}
    out['fresh_deadend'] = p, None, {'feasible': False}
    p = base(count=2, periods=3)
    p.availability = {('T0','D',1): True, ('T1','D',3): True}
    out['fresh_positive_gap'] = p, None, {'feasible': True, 'solutions': 1, 'objective': (1,)}
    p = base()
    p.preferences = {('T0','D',1): 3, ('T0','D',2): 1, ('T0','D',3): 2}
    p.weights['preference_penalty'] = .1
    out['fresh_fractional'] = p, None, {'feasible': True}
    p = base(count=3)
    p.weights['preference_penalty'] = 1e16
    p.preferences = {('T0','D',1): 1, ('T1','D',2): 1, ('T2','D',3): 1}
    out['fresh_large'] = p, None, {'feasible': True}
    p = base(periods=3)
    p.sessions = [replace(p.sessions[0], duration=2)]
    p.room_unavailability = {('R','D',2)}
    out['fresh_duration_block'] = p, None, {'feasible': False}
    p = base(count=2)
    p.rooms = [Room('R',10,'normal'),Room('Q',10,'normal')]
    out['fresh_ties'] = p, None, {'feasible': True, 'objective': (0,)}
    p = base(periods=3)
    p.sessions = [replace(p.sessions[0],duration=2)]
    p.preferences = {('T0','D',1):2,('T0','D',2):3,('T0','D',3):7}
    p.late_periods = {2}
    out['fresh_duration_score'] = p, None, {'feasible':True,'objective':(6,)}
    p = base(count=2)
    p.days = ['D','E']
    p.rooms.append(Room('Q',10,'normal'))
    p.availability = {('T0','E',2):True,('T1','E',1):True}
    p.locked_sessions = {'A':Slot('E',2,'Q')}
    old = {'A':Slot('D',1,'R'),'REMOVED':Slot('D',3,'R')}
    out['repair_added_removed'] = p, old, {'feasible':True,'objective':(1,6,0)}
    p = base(count=2,periods=1)
    p.locked_sessions = {'A':Slot('D',1,'R'),'B':Slot('D',1,'R')}
    out['fresh_conflicting_locks'] = p,None,{'feasible':False}
    return out
