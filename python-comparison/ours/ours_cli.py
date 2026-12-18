"""Run one of the group's 19 configurations (original Python code) under Trung Anh's harness.

    python ours/ours_cli.py --algo NAME --input data/cb_ctt/processed/comp01.in --time-limit 60 \
        --seed 0 [--memory-mb 512] [--stop-first] --out-sol X.sol --out-meta X.json

The algorithm code is the group's own (``common``/``algorithms``/``adapters`` from
algorithm-comparison, ``timetable_ai`` from du_an_xep_thoi_khoa_bieu), called through
``common.api.solve`` exactly as ``experiments/worker.py`` does. This file only adapts the
input/output: the instance is read from the ``.ectt`` file with the same stem as ``--input``
(the group's parser), and the result is written as an ITC-2007 ``.sol`` plus the meta JSON
that ``benchmarks/run_suite.py`` expects (same fields as Trung Anh's C++ solvers).
"""
from __future__ import annotations

import time

_T0 = time.perf_counter()  # the time budget counts from process start, like the C++ solvers

import argparse  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from common.api import deserialise_assignment, solve  # noqa: E402
from timetable_ai import repair  # noqa: E402
from timetable_ai.cbctt import export_sol, independent_check, score_parts  # noqa: E402
from timetable_ai.core import load_directory  # noqa: E402

RAW_DIR = HERE.parent / "data" / "cb_ctt" / "raw"
STATUS = {"MEMORY_LIMIT": "MEMORY"}  # group status name -> harness status name


def find_ectt(input_path: Path) -> Path:
    for candidate in (input_path.with_suffix(".ectt"), RAW_DIR / f"{input_path.stem}.ectt"):
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"no .ectt file for {input_path}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--algo", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--time-limit", type=float, default=60.0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--memory-mb", type=float, default=None)
    parser.add_argument("--stop-first", action="store_true")
    parser.add_argument("--out-sol", required=True)
    parser.add_argument("--out-meta", required=True)
    args = parser.parse_args(argv)

    problem = load_directory(find_ectt(Path(args.input)))
    # One worker per process; backtracking / MAC / branch-and-bound recurse once per lecture.
    sys.setrecursionlimit(max(sys.getrecursionlimit(), len(problem.sessions) + 256))
    repair.STOP_AT_FIRST = args.stop_first
    loading = time.perf_counter() - _T0
    out = solve(problem, args.algo, "fresh", None, None, max(0.0, args.time_limit - loading),
                args.memory_mb, None, {"seed": args.seed, "stop_first": args.stop_first})
    elapsed = time.perf_counter() - _T0

    status = STATUS.get(out["status"], out["status"])
    assignment = deserialise_assignment(out.get("assignment"))
    found = assignment is not None and not out.get("hard_violations")
    breakdown = cost = None
    if found:
        cost = independent_check(problem, assignment)["cost"]
        parts = score_parts(problem, assignment)
        breakdown = {"room_capacity": parts["room_capacity"], "min_working_days": 5 * parts["min_working_days"],
                     "curriculum_compactness": 2 * parts["isolated_lectures"], "room_stability": parts["room_stability"]}
        out_sol = Path(args.out_sol)
        out_sol.parent.mkdir(parents=True, exist_ok=True)
        out_sol.write_text(export_sol(problem, assignment), encoding="utf-8")
    elif status in ("FEASIBLE", "OPTIMAL"):
        status = "ERROR"
    ttff = out.get("time_to_first_solution")
    meta = {
        "solver": args.algo, "instance": Path(args.input).stem, "seed": args.seed, "threads": 1,
        "status": status, "feasible": found, "hard_violations": 0 if found else len(problem.sessions),
        "soft_cost": cost, "soft_breakdown": breakdown, "best_bound": None, "mip_gap": None,
        "elapsed_seconds": elapsed, "model_build_seconds": loading,
        "first_feasible_seconds": (ttff + loading) if (found and ttff is not None) else None,
        "nodes_or_iters": (out.get("attempted_assignments") or 0) + (out.get("local_moves") or 0),
        "backtracks": out.get("backtracks") or 0, "restarts": 0,
        "history": [[(ttff or 0) + loading, cost]] if found else [],
        "termination_reason": out.get("termination_reason"), "notes": out.get("notes"),
    }
    out_meta = Path(args.out_meta)
    out_meta.parent.mkdir(parents=True, exist_ok=True)
    out_meta.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    print(f"{args.algo} {meta['instance']} status={status} cost={cost} t={elapsed:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
