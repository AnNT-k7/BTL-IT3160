"""Cooperative search budget: wall-clock deadline and soft memory limit.

The soft memory limit is checked in-process every ``memory_check_every`` calls to
:meth:`Budget.check` (current working set/RSS from :mod:`common.memory`). The hard
limit is enforced outside the process by the runner (see experiments/runner.py),
so an exploding BFS frontier is killed even between cooperative checks.
"""
from __future__ import annotations

import time

from .memory import current_rss


class SearchTimeout(Exception):
    """Wall-clock budget exhausted (not a proof of anything)."""


class SearchMemoryLimit(Exception):
    """Soft memory limit exceeded (not a proof of anything)."""


class Budget:
    def __init__(self, time_limit: float | None, memory_limit_mb: float | None = None,
                 memory_check_every: int = 256):
        if time_limit is not None and (time_limit != time_limit or time_limit < 0):
            raise ValueError('time_limit must be finite and >= 0')
        self.start = time.perf_counter()
        self.time_limit = time_limit
        self.deadline = None if time_limit is None else self.start + time_limit
        self.memory_limit_bytes = None if memory_limit_mb is None else int(memory_limit_mb * 1024 * 1024)
        self.memory_check_every = max(1, int(memory_check_every))
        self._calls = 0
        self.max_rss_seen = None
        self.rss_kind = 'N/A'

    def elapsed(self) -> float:
        return time.perf_counter() - self.start

    def remaining(self) -> float | None:
        if self.deadline is None:
            return None
        return max(0.0, self.deadline - time.perf_counter())

    def check(self) -> None:
        if self.deadline is not None and time.perf_counter() >= self.deadline:
            raise SearchTimeout
        self._calls += 1
        if self.memory_limit_bytes is not None and self._calls % self.memory_check_every == 0:
            self.check_memory()

    def check_memory(self) -> None:
        rss, kind = current_rss()
        if rss is None:
            return
        self.rss_kind = kind
        if self.max_rss_seen is None or rss > self.max_rss_seen:
            self.max_rss_seen = rss
        if self.memory_limit_bytes is not None and rss > self.memory_limit_bytes:
            raise SearchMemoryLimit
