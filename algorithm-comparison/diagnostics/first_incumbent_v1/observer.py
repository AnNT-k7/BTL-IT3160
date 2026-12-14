"""Non-search-changing observer of the FIRST complete incumbent of repair_schedule.

Frozen ``timetable_ai/repair.py`` (sha256 a6ce323e...) binds ``score`` at import
(``from .core import ... score ...``) and calls it in exactly two places:

* line 84, ``evaluate(assignment)``: only on COMPLETE timetables that already passed
  ``validate_schedule`` (the valid previous timetable before search, or a complete
  leaf of a local/global phase). The very first ``evaluate`` happens while
  ``objective is None``, so it always becomes the incumbent: first call == first
  incumbent.
* line 228, the final ``score(problem, best)`` after search, only if an incumbent
  exists, hence always after the first ``evaluate``.

Partial lower bounds use ``change_summary``/``_fixed_utility``, never ``score``.

The observer replaces the module attribute ``repair.score`` with a wrapper that calls
the original first, returns the original result object unchanged, and on the first
call only copies the assignment dict (Slots are frozen) and the returned score
(a shallow dict copy). Later calls only increment a counter. No tracing/profiling.
"""
from __future__ import annotations

import time


class FirstIncumbentObserver:
    def __init__(self, repair_module, problem):
        self.module = repair_module
        self.session_ids = {s.session_id for s in problem.sessions}
        self.original = None
        self.calls = 0
        self.first_assignment = None
        self.first_score = None
        self.first_perf_counter = None
        self.first_complete_ids = None
        self.first_call_overhead_s = None

    def install(self):
        if self.original is not None:
            raise RuntimeError('observer already installed')
        self.original = self.module.score
        original = self.original

        def observed_score(problem, assignment):
            result = original(problem, assignment)
            self.calls += 1
            if self.calls == 1:
                t0 = time.perf_counter()
                self.first_perf_counter = t0
                self.first_assignment = dict(assignment)
                self.first_score = dict(result)
                self.first_complete_ids = set(assignment) == self.session_ids
                self.first_call_overhead_s = time.perf_counter() - t0
            return result

        observed_score.__wrapped__ = original
        self.module.score = observed_score
        return self

    def uninstall(self):
        if self.original is not None:
            self.module.score = self.original
            self.original = None

    def __enter__(self):
        return self.install()

    def __exit__(self, *exc):
        self.uninstall()
        return False
