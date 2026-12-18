from __future__ import annotations

import argparse
import time
from pathlib import Path

from ortools.linear_solver import pywraplp

from ..evaluator import evaluate_ud2
from ..io_sol import write_sol
from ..model_spec import build_model_spec
from ..models import CBCTTInstance, CBCTTSolution, SolveResult
from .base import load_processed_instance, write_meta


def _create_milp_solver(preferred: str = "SCIP") -> tuple[pywraplp.Solver, str]:
    order = [preferred, "SCIP", "HIGHS", "CBC"]
    seen: set[str] = set()
    for name in order:
        if name in seen:
            continue
        seen.add(name)
        s = pywraplp.Solver.CreateSolver(name)
        if s is not None:
            return s, name
    raise RuntimeError("No MILP backend available in OR-Tools pywraplp")


def solve_milp(
    instance: CBCTTInstance,
    time_limit: float = 60.0,
    seed: int = 0,
    threads: int = 1,
    backend: str = "SCIP",
) -> tuple[CBCTTSolution | None, SolveResult]:
    """Solve CB-CTT UD2 using MILP (OR-Tools HiGHS/SCIP) on tiered linear formulation."""
    wall_start = time.perf_counter()
    spec = build_model_spec(instance)
    solver, backend_used = _create_milp_solver(backend)

    n_rooms = instance.num_rooms
    n_days = instance.days
    ppd = instance.periods_per_day
    n_periods = instance.total_periods

    t_vars: dict[tuple[int, int], pywraplp.Variable] = {}
    x_vars: dict[tuple[int, int, int], pywraplp.Variable] = {}

    for c in instance.courses:
        for p in spec.avail_periods[c.idx]:
            tv = solver.BoolVar(f"t_{c.idx}_{p}")
            t_vars[(c.idx, p)] = tv
            x_list = []
            for r in instance.rooms:
                xv = solver.BoolVar(f"x_{c.idx}_{p}_{r.idx}")
                x_vars[(c.idx, p, r.idx)] = xv
                x_list.append(xv)
            solver.Add(solver.Sum(x_list) == tv)

        # H1: exact number of lectures
        solver.Add(solver.Sum(t_vars[(c.idx, p)] for p in spec.avail_periods[c.idx]) == c.num_lectures)

    # H2: RoomOccupancy
    for p in range(n_periods):
        for r in range(n_rooms):
            vars_pr = [x_vars[(c.idx, p, r)] for c in instance.courses if (c.idx, p, r) in x_vars]
            if len(vars_pr) > 1:
                solver.Add(solver.Sum(vars_pr) <= 1)

    # H3: Conflicts on deduplicated cliques
    for clq in spec.conflict_cliques:
        for p in range(n_periods):
            vars_cp = [t_vars[(c_idx, p)] for c_idx in clq if (c_idx, p) in t_vars]
            if len(vars_cp) > 1:
                solver.Add(solver.Sum(vars_cp) <= 1)

    obj_expr = []

    # Soft 1: RoomCapacity (w=1)
    for (c_idx, p, r_idx), xv in x_vars.items():
        overflow = instance.courses[c_idx].num_students - instance.rooms[r_idx].capacity
        if overflow > 0:
            obj_expr.append(overflow * xv)

    # Soft 2: MinimumWorkingDays (w=5)
    for c in instance.courses:
        if c.min_working_days <= 0:
            continue
        day_vars = []
        for d in range(n_days):
            base = d * ppd
            p_in_day = [t_vars[(c.idx, p)] for p in range(base, base + ppd) if (c.idx, p) in t_vars]
            if p_in_day:
                dv = solver.BoolVar(f"d_{c.idx}_{d}")
                # dv <= sum(p_in_day) is sufficient for minimization of shortage
                solver.Add(dv <= solver.Sum(p_in_day))
                day_vars.append(dv)
        shortage = solver.NumVar(0.0, float(c.min_working_days), f"mwd_{c.idx}")
        solver.Add(shortage >= c.min_working_days - solver.Sum(day_vars))
        obj_expr.append(5.0 * shortage)

    # Soft 3: CurriculumCompactness (w=2)
    for q in instance.curricula:
        q_courses = q.course_indices
        for d in range(n_days):
            base = d * ppd
            occ_exprs = []
            for s in range(ppd):
                p = base + s
                t_list = [t_vars[(c_idx, p)] for c_idx in q_courses if (c_idx, p) in t_vars]
                occ_exprs.append(solver.Sum(t_list) if t_list else None)
            for s in range(ppd):
                cur_e = occ_exprs[s]
                if cur_e is None:
                    continue
                left_e = occ_exprs[s - 1] if s > 0 else None
                right_e = occ_exprs[s + 1] if s + 1 < ppd else None
                iso = solver.NumVar(0.0, 1.0, f"iso_{q.idx}_{d}_{s}")
                rhs = cur_e
                if left_e is not None:
                    rhs = rhs - left_e
                if right_e is not None:
                    rhs = rhs - right_e
                solver.Add(iso >= rhs)
                obj_expr.append(2.0 * iso)

    # Soft 4: RoomStability (w=1) using compact aggregated linking sum_p x[c,p,r] <= L_c * u[c,r]
    for c in instance.courses:
        if c.num_lectures <= 1:
            continue
        used_r_vars = []
        for r in range(n_rooms):
            uv = solver.BoolVar(f"u_{c.idx}_{r}")
            rx_list = [x_vars[(c.idx, p, r)] for p in spec.avail_periods[c.idx]]
            if rx_list:
                solver.Add(solver.Sum(rx_list) <= c.num_lectures * uv)
            used_r_vars.append(uv)
        extra = solver.NumVar(0.0, float(max(0, n_rooms - 1)), f"stab_{c.idx}")
        solver.Add(extra >= solver.Sum(used_r_vars) - 1.0)
        obj_expr.append(1.0 * extra)

    solver.Minimize(solver.Sum(obj_expr))
    model_build_seconds = time.perf_counter() - wall_start
    remaining_ms = max(50, int((time_limit - model_build_seconds) * 1000))
    solver.SetTimeLimit(remaining_ms)
    if threads > 0:
        solver.SetNumThreads(threads)

    raw_status = solver.Solve()
    total_elapsed = time.perf_counter() - wall_start

    status_map = {
        pywraplp.Solver.OPTIMAL: "OPTIMAL",
        pywraplp.Solver.FEASIBLE: "FEASIBLE",
        pywraplp.Solver.INFEASIBLE: "UNSAT",
        pywraplp.Solver.UNBOUNDED: "ERROR",
        pywraplp.Solver.ABNORMAL: "ERROR",
        pywraplp.Solver.NOT_SOLVED: "TIMEOUT",
    }
    status_str = status_map.get(raw_status, "TIMEOUT")

    has_solution = raw_status in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE)
    best_bound: float | None = None
    try:
        b = float(solver.Objective().BestBound())
        if abs(b) < 1e15:
            best_bound = b
    except Exception:
        best_bound = None

    if not has_solution:
        return None, SolveResult(
            solver="milp",
            instance=instance.name,
            seed=seed,
            threads=threads,
            status=status_str,
            feasible=False,
            hard_violations=instance.num_lectures,
            soft_cost=None,
            soft_breakdown=None,
            best_bound=best_bound,
            mip_gap=None,
            elapsed_seconds=total_elapsed,
            model_build_seconds=model_build_seconds,
            first_feasible_seconds=None,
            nodes_or_iters=int(solver.nodes()),
            backtracks=0,
            restarts=0,
            history=[],
            extra={"milp_backend": backend_used},
        )

    assignments: list[tuple[int, int, int]] = []
    for (c_idx, p, r_idx), xv in x_vars.items():
        if xv.solution_value() > 0.5:
            assignments.append((c_idx, p, r_idx))
    sol = CBCTTSolution.from_course_assignments(instance, assignments)
    rep = evaluate_ud2(instance, sol)

    obj_val = rep.soft_cost
    gap = None
    if best_bound is not None:
        gap = (obj_val - best_bound) / max(1.0, float(obj_val)) if obj_val > 0 else 0.0

    return sol, SolveResult(
        solver="milp",
        instance=instance.name,
        seed=seed,
        threads=threads,
        status=status_str,
        feasible=rep.feasible,
        hard_violations=rep.hard_violations,
        soft_cost=rep.soft_cost,
        soft_breakdown=rep.soft_breakdown(),
        best_bound=best_bound,
        mip_gap=round(gap, 6) if gap is not None else None,
        elapsed_seconds=total_elapsed,
        model_build_seconds=model_build_seconds,
        first_feasible_seconds=None,
        nodes_or_iters=int(solver.nodes()),
        backtracks=0,
        restarts=0,
        history=[[round(total_elapsed, 4), rep.soft_cost]],
        extra={"milp_backend": backend_used},
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--time-limit", type=float, default=60.0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--backend", default="SCIP")
    parser.add_argument("--out-sol", required=True)
    parser.add_argument("--out-meta", required=True)
    args = parser.parse_args()

    inst = load_processed_instance(args.input)
    sol, res = solve_milp(
        inst,
        time_limit=args.time_limit,
        seed=args.seed,
        threads=args.threads,
        backend=args.backend,
    )
    if sol is not None:
        write_sol(args.out_sol, inst, sol)
    else:
        Path(args.out_sol).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_sol).write_text("", encoding="utf-8")
    write_meta(args.out_meta, res.to_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
