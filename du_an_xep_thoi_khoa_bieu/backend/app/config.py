"""Runtime limits and environment settings (no secrets; values are local defaults).

Every number here is part of the approved M1 contract (CONTRACTS.md). Environment
variables may only tighten or select documented alternatives; nothing here enables a
public bind.
"""

from data_paths import DATA_ROOT
import os
from dataclasses import dataclass, field
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2]  # du_an_xep_thoi_khoa_bieu/
DATA_DIR = DATA_ROOT  # samples: 08-cbctt-2026, 09 tight, 10 K71 (see services/dataset.SAMPLES)
DIST_DIR = APP_DIR / 'frontend' / 'dist'


def _int_env(name, default, low, high):
    try:
        value = int(os.environ.get(name, default))
    except ValueError:
        return default
    return min(max(value, low), high)


@dataclass(frozen=True)
class Limits:
    # Upload admission (legacy merge_batch values kept) and request stream.
    max_request_bytes: int = 9 * 1024 * 1024
    # Structural caps.
    max_sessions: int = 500
    max_rooms: int = 100
    max_days: int = 14
    max_periods: int = 24
    max_domain_product: int = 1_000_000
    max_rows_per_file: int = 100_000
    max_total_cells: int = 1_000_000
    max_columns: int = 16
    max_id_chars: int = 128
    max_cell_chars: int = 256
    max_config_bytes: int = 64 * 1024
    max_config_depth: int = 4
    table_page_max: int = 500
    table_query_max: int = 128
    # Jobs.
    solve_max: float = 120.0        # longest user-selected run time (seconds)
    explain_wall: float = 15.0      # extra time allowed to analyse an infeasible run
    max_schedules: int = 100
    max_runs: int = 8
    grace: float = 5.0
    queue_wait_max: float = 120.0
    max_waiting: int = 8
    max_payload_bytes: int = 8 * 1024 * 1024
    # Datasets and jobs held in memory.
    dataset_ttl: float = 2 * 3600.0
    job_ttl: float = 2 * 3600.0
    reaper_interval: float = 30.0
    max_datasets: int = 50
    max_jobs_per_dataset: int = 20


@dataclass(frozen=True)
class Settings:
    limits: Limits = field(default_factory=Limits)
    max_running: int = field(default_factory=lambda: _int_env('TIMETABLE_MAX_RUNNING', 1, 1, 2))
    port: int = field(default_factory=lambda: _int_env('TIMETABLE_PORT', 8000, 1024, 65535))
    # Exact dev origins only (comma separated); empty means no CORS middleware at all.
    cors_origins: tuple = field(default_factory=lambda: tuple(
        o.strip() for o in os.environ.get('TIMETABLE_DEV_CORS', '').split(',') if o.strip()))
    serve_dist: bool = True
    docs: bool = False


def load_settings(**overrides):
    return Settings(**overrides)
