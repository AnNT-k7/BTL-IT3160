from __future__ import annotations

import argparse
import time
from pathlib import Path

from ortools.sat.python import cp_model

from ..evaluator import evaluate_ud2
from ..io_sol import write_sol
from ..model_spec import build_model_spec
from ..models import CBCTTInstance, CBCTTSolution, SolveResult
from .base import load_processed_instance, write_meta


class _HistoryCallback(cp_model.CpSolverSolutionCallback):
    def __init__(self, wall_start: float) -> None:
        super().__init__()
        self.wall_start = wall_start
        self.first_feasible_seconds: float | None = None
        self.history: list[list[float | int]] = []

    def on_solution_callback(self) -> None:
        now = time.perf_counter() - self.wall_start
        obj = int(round(self.ObjectiveValue()))
        if self.first_feasible_seconds is None:
            self.first_feasible_seconds = now
        if not self.history or obj < self.history[-1][1]:
            self.history.append([round(now, 4), obj])


def solve_cpsat(
    instance: CBCTTInstance,
    time_limit: float = 60.0,
    seed: int = 0,
    threads: int = 8,
    feasibility_only: bool = False,
) -> tuple[CBCTTSolution | None, SolveResult]:
    """Solve CB-CTT UD2 using Google OR-Tools CP-SAT with tiered binary model."""
    wall_start = time.perf_counter()
    spec = build_model_spec(instance)
    model = cp_model.CpModel()

    n_rooms = instance.num_rooms
    n_days = instance.days
    ppd = instance.periods_per_day
    n_periods = instance.total_periods

    t_vars: dict[tuple[int, int], cp_model.IntVar] = {}
    x_vars: dict[tuple[int, int, int], cp_model.IntVar] = {}

    for c in instance.courses:
        for p in spec.avail_periods[c.idx]:
            t_vars[(c.idx, p)] = model.NewBoolVar(f"t_{c.idx}_{p}")
            x_list = []
            for r in instance.rooms:
                xv = model.NewBoolVar(f"x_{c.idx}_{p}_{r.idx}")
                x_vars[(c.idx, p, r.idx)] = xv
                x_list.append(xv)
            model.Add(sum(x_list) == t_vars[(c.idx, p)])

        # H1: exact number of lectures per course
        model.Add(sum(t_vars[(c.idx, p)] for p in spec.avail_periods[c.idx]) == c.num_lectures)

    # H2: RoomOccupancy at each (period, room)
    for p in range(n_periods):
        for r in range(n_rooms):
            vars_pr = [x_vars[(c.idx, p, r)] for c in instance.courses if (c.idx, p, r) in x_vars]
            if len(vars_pr) > 1:
                model.AddAtMostOne(vars_pr)

    # H3: Teacher & Curriculum conflicts using deduplicated cliques
    for clq in spec.conflict_cliques:
        for p in range(n_periods):
            vars_cp = [t_vars[(c_idx, p)] for c_idx in clq if (c_idx, p) in t_vars]
            if len(vars_cp) > 1:
                model.AddAtMostOne(vars_cp)

    obj_terms = []

    # Soft 1: RoomCapacity (w=1)
    for (c_idx, p, r_idx), xv in x_vars.items():
        overflow = instance.courses[c_idx].num_students - instance.rooms[r_idx].capacity
        if overflow > 0:
            obj_terms.append(overflow * xv)

    # Soft 2: MinimumWorkingDays (w=5)
    for c in instance.courses:
        if c.min_working_days <= 0:
            continue
        day_vars = []
        for d in range(n_days):
            base = d * ppd
            p_in_day = [t_vars[(c.idx, p)] for p in range(base, base + ppd) if (c.idx, p) in t_vars]
            if p_in_day:
                dv = model.NewBoolVar(f"d_{c.idx}_{d}")
                model.AddMaxEquality(dv, p_in_day)
                day_vars.append(dv)
        shortage = model.NewIntVar(0, c.min_working_days, f"mwd_{c.idx}")
        model.Add(shortage >= c.min_working_days - sum(day_vars))
        obj_terms.append(5 * shortage)

    # Soft 3: CurriculumCompactness (w=2)
    for q in instance.curricula:
        q_courses = q.course_indices
        for d in range(n_days):
            base = d * ppd
            occ_vars = []
            for s in range(ppd):
                p = base + s
                t_list = [t_vars[(c_idx, p)] for c_idx in q_courses if (c_idx, p) in t_vars]
                if not t_list:
                    occ_vars.append(None)
                elif len(t_list) == 1:
                    occ_vars.append(t_list[0])
                else:
                    ov = model.NewBoolVar(f"q_{q.idx}_{p}")
                    model.Add(ov == sum(t_list))
                    occ_vars.append(ov)

            for s in range(ppd):
                cur_v = occ_vars[s]
                if cur_v is None:
                    continue
                neighbors = []
                if s > 0 and occ_vars[s - 1] is not None:
                    neighbors.append(occ_vars[s - 1])
                if s + 1 < ppd and occ_vars[s + 1] is not None:
                    neighbors.append(occ_vars[s + 1])
                if not neighbors:
                    obj_terms.append(2 * cur_v)
                else:
                    iso = model.NewBoolVar(f"iso_{q.idx}_{d}_{s}")
                    model.Add(iso >= cur_v - sum(neighbors))
                    obj_terms.append(2 * iso)

    # Soft 4: RoomStability (w=1)
    for c in instance.courses:
        if c.num_lectures <= 1:
            continue
        used_r_vars = []
        for r in range(n_rooms):
            rx_list = [x_vars[(c.idx, p, r)] for p in spec.avail_periods[c.idx]]
            if rx_list:
                uv = model.NewBoolVar(f"u_{c.idx}_{r}")
                model.AddMaxEquality(uv, rx_list)
                used_r_vars.append(uv)
        extra = model.NewIntVar(0, max(0, n_rooms - 1), f"stab_{c.idx}")
        model.Add(extra >= sum(used_r_vars) - 1)
        obj_terms.append(extra)

    if not feasibility_only:
        model.Minimize(sum(obj_terms))
    model_build_seconds = time.perf_counter() - wall_start
    remaining_time = max(0.05, time_limit - model_build_seconds)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = remaining_time
    solver.parameters.num_search_workers = threads
    solver.parameters.random_seed = seed
    if feasibility_only:
        solver.parameters.stop_after_first_solution = True

    cb = _HistoryCallback(wall_start)
    raw_status = solver.Solve(model, cb)
    total_elapsed = time.perf_counter() - wall_start

    status_map = {
        cp_model.OPTIMAL: "OPTIMAL",
        cp_model.FEASIBLE: "FEASIBLE",
        cp_model.INFEASIBLE: "UNSAT",
        cp_model.MODEL_INVALID: "ERROR",
        cp_model.UNKNOWN: "TIMEOUT",
    }
    status_str = status_map.get(raw_status, "TIMEOUT")
    solver_name = f"cpsat_{threads}t"

    if raw_status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, SolveResult(
            solver=solver_name,
            instance=instance.name,
            seed=seed,
            threads=threads,
            status=status_str,
            feasible=False,
            hard_violations=instance.num_lectures,
            soft_cost=None,
            soft_breakdown=None,
            best_bound=float(solver.BestObjectiveBound()) if raw_status != cp_model.INFEASIBLE else None,
            mip_gap=None,
            elapsed_seconds=total_elapsed,
            model_build_seconds=model_build_seconds,
            first_feasible_seconds=None,
            nodes_or_iters=int(solver.NumBranches()),
            backtracks=int(solver.NumConflicts()),
            restarts=0,
            history=cb.history,
        )

    assignments: list[tuple[int, int, int]] = []
    for (c_idx, p, r_idx), xv in x_vars.items():
        if solver.Value(xv) > 0:
            assignments.append((c_idx, p, r_idx))
    sol = CBCTTSolution.from_course_assignments(instance, assignments)
    rep = evaluate_ud2(instance, sol)

    best_bound = float(solver.BestObjectiveBound())
    obj_val = rep.soft_cost
    gap = (obj_val - best_bound) / max(1.0, float(obj_val)) if obj_val > 0 else 0.0

    return sol, SolveResult(
        solver=solver_name,
        instance=instance.name,
        seed=seed,
        threads=threads,
        status=status_str,
        feasible=rep.feasible,
        hard_violations=rep.hard_violations,
        soft_cost=rep.soft_cost,
        soft_breakdown=rep.soft_breakdown(),
        best_bound=best_bound,
        mip_gap=round(gap, 6),
        elapsed_seconds=total_elapsed,
        model_build_seconds=model_build_seconds,
        first_feasible_seconds=cb.first_feasible_seconds,
        nodes_or_iters=int(solver.NumBranches()),
        backtracks=int(solver.NumConflicts()),
        restarts=0,
        history=cb.history,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--time-limit", type=float, default=60.0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--out-sol", required=True)
    parser.add_argument("--out-meta", required=True)
    args = parser.parse_args()

    inst = load_processed_instance(args.input)
    sol, res = solve_cpsat(inst, time_limit=args.time_limit, seed=args.seed, threads=args.threads)
    if sol is not None:
        write_sol(args.out_sol, inst, sol)
    else:
        Path(args.out_sol).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_sol).write_text("", encoding="utf-8")
    write_meta(args.out_meta, res.to_dict())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
