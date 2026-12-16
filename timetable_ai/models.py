from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Session:
    """A single course meeting that must be assigned a weekly slot."""

    session_id: str
    course_id: str
    teacher_id: str
    group_id: str
    size: int
    duration: int
    room_type: str


@dataclass(frozen=True)
class Room:
    """A physical classroom with fixed capacity and type."""

    room_id: str
    capacity: int
    room_type: str


@dataclass(frozen=True)
class Slot:
    """A candidate assignment `(day, start_period, room_id)` for a session."""

    day: str
    period: int
    room_id: str


@dataclass
class Problem:
    """Complete weekly timetable CSP and soft-constraint problem definition."""

    sessions: list[Session]
    rooms: list[Room]
    days: list[str]
    periods_per_day: int
    availability: dict[tuple[str, str, int], bool]
    preferences: dict[tuple[str, str, int], int]
    weights: dict[str, float]
    time_limit_seconds: float


class InputError(ValueError):
    """Raised when input CSV/JSON files fail schema or semantic validation."""
