"""Curriculum-Based Course Timetabling (ITC-2007 / UD2) benchmarking package."""

from .evaluator import evaluate_ud2
from .io_sol import read_sol, write_sol
from .models import CBCTTInstance, CBCTTSolution, Course, Curriculum, EvalReport, Lecture, Room, SolveResult
from .parser import parse_ectt

__all__ = [
    "CBCTTInstance",
    "CBCTTSolution",
    "Course",
    "Curriculum",
    "EvalReport",
    "Lecture",
    "Room",
    "SolveResult",
    "evaluate_ud2",
    "parse_ectt",
    "read_sol",
    "write_sol",
]
