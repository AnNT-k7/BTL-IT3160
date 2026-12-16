"""Run one (instance, algorithm) job in a fresh process and write a JSON record.

    python -m cbctt.worker INSTANCE.ctt ALGORITHM --time-limit 120 --seed 0 \
        --threads 1 --json out.json --solution out.sol

The time budget starts after the instance is parsed and covers model building,
search and decoding. The returned timetable is scored only by
``evaluator.evaluate`` (shared by all algorithms).
"""
from __future__ import annotations

import argparse
import importlib
import json
import platform
import traceback
from pathlib import Path

from .common import Budget
from .evaluator import evaluate, write_solution
from .instance import load_ctt

ALGORITHMS = {
    'cpsat': 'cbctt.solvers.cpsat',
    'lns': 'cbctt.solvers.lns',
    'tabu': 'cbctt.solvers.tabu',
    'domwdeg': 'cbctt.solvers.domwdeg',
    'milp': 'cbctt.solvers.milp',
}


def run(instance: str, algorithm: str, time_limit: float, seed: int, threads: int) -> tuple[dict, str]:
    inst = load_ctt(instance)
    solver = importlib.import_module(ALGORITHMS[algorithm])
    budget = Budget(time_limit)
    error = None
    try:
        res = solver.solve(inst, budget, seed=seed, threads=threads)
        assignments, status = res.assignments, res.status
        ttb, lb, info = res.time_to_best, res.lower_bound, res.info
    except MemoryError:
        assignments, status, ttb, lb, info, error = [], 'MEMORY_OUT', None, None, {}, 'MemoryError'
    except Exception:   # keep the benchmark going, record the failure
        assignments, status, ttb, lb, info, error = [], 'ERROR', None, None, {}, traceback.format_exc()
    runtime = budget.elapsed()
    ev = evaluate(inst, assignments)
    record = {
        'instance': inst.name, 'algorithm': algorithm, 'seed': seed, 'threads': threads,
        'time_limit_s': time_limit, 'status': status, 'runtime_s': round(runtime, 3),
        'time_to_best_s': None if ttb is None else round(ttb, 3),
        'lower_bound': lb, 'has_timetable': bool(assignments),
        **ev.as_dict(), 'info': info, 'error': error,
        'courses': len(inst.courses), 'lectures_required': inst.total_lectures,
        'rooms': len(inst.rooms), 'periods': inst.periods, 'curricula': len(inst.curricula),
        'python': platform.python_version(),
    }
    return record, write_solution(inst, assignments)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('instance')
    ap.add_argument('algorithm', choices=sorted(ALGORITHMS))
    ap.add_argument('--time-limit', type=float, default=120)
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--threads', type=int, default=1)
    ap.add_argument('--json', required=True)
    ap.add_argument('--solution')
    args = ap.parse_args(argv)
    record, sol = run(args.instance, args.algorithm, args.time_limit, args.seed, args.threads)
    if args.solution:
        Path(args.solution).write_text(sol, encoding='utf-8')
    Path(args.json).write_text(json.dumps(record, indent=1, default=str), encoding='utf-8')
    print(f"{record['instance']} {record['algorithm']}: {record['status']} hard={record['hard']} "
          f"soft={record['soft']} t={record['runtime_s']}s")


if __name__ == '__main__':
    main()
