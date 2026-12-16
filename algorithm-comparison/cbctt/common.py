"""Time budget and result container shared by all CB-CTT solvers."""
from __future__ import annotations

import time
from dataclasses import dataclass, field


class Budget:
    """Wall-clock budget. Starts *before* model building, so building time counts."""

    def __init__(self, seconds: float):
        self.seconds = seconds
        self.start = time.perf_counter()
        self.deadline = self.start + seconds

    def elapsed(self) -> float:
        return time.perf_counter() - self.start

    def remaining(self) -> float:
        return max(0.0, self.deadline - time.perf_counter())

    def expired(self) -> bool:
        return time.perf_counter() >= self.deadline


@dataclass
class SolverResult:
    assignments: list[tuple[int, int, int]]          # (course, room, period)
    status: str                                       # OPTIMAL / FEASIBLE / NO_SOLUTION / ...
    time_to_best: float | None = None                 # seconds from start to final incumbent
    lower_bound: float | None = None                  # proven bound on soft cost, if any
    info: dict = field(default_factory=dict)          # solver-specific counters
