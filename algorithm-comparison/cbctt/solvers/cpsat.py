"""CP-SAT (OR-Tools) on the exact shared 0-1 model of ``model.py``."""
from __future__ import annotations

from ortools.sat.python import cp_model

from ..common import Budget, SolverResult
from ..instance import Instance
from ..model import LinearModel, build_model


def to_cpsat(m: LinearModel):
    """Translate the shared linear model; returns (CpModel, list of variables)."""
    cp = cp_model.CpModel()
    vs = [cp.new_bool_var(m.names[i]) if (m.lb[i], m.ub[i]) == (0, 1)
          else cp.new_int_var(m.lb[i], m.ub[i], m.names[i]) for i in range(len(m.lb))]
    for idx, coef, lo, hi in m.rows:
        # x <= y  is the most frequent row: post it as an implication
        if len(idx) == 2 and coef == [1, -1] and lo is None and hi == 0:
            cp.add_implication(vs[idx[0]], vs[idx[1]])
            continue
        expr = cp_model.LinearExpr.weighted_sum([vs[i] for i in idx], coef)
        if lo is not None and hi is not None and lo == hi:
            cp.add(expr == lo)
        elif lo is None and all(c == 1 for c in coef) and hi == 1:
            cp.add_at_most_one(vs[i] for i in idx)
        else:
            if lo is not None:
                cp.add(expr >= lo)
            if hi is not None:
                cp.add(expr <= hi)
    terms = [(vs[i], m.obj[i]) for i in range(len(vs)) if m.obj[i]]
    cp.minimize(cp_model.LinearExpr.weighted_sum([v for v, _ in terms], [w for _, w in terms]) + m.obj_offset)
    return cp, vs


class _Recorder(cp_model.CpSolverSolutionCallback):
    def __init__(self, budget):
        super().__init__()
        self.budget = budget
        self.time_to_best = None
        self.solutions = 0

    def on_solution_callback(self):
        self.solutions += 1
        self.time_to_best = self.budget.elapsed()


def solve(inst: Instance, budget: Budget, seed: int = 0, threads: int = 1) -> SolverResult:
    m = build_model(inst)
    cp, vs = to_cpsat(m)
    build_time = budget.elapsed()
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.01, budget.remaining())
    solver.parameters.num_workers = threads
    solver.parameters.random_seed = seed
    rec = _Recorder(budget)
    status = solver.solve(cp, rec)
    name = solver.status_name(status)
    info = {'variables': len(vs), 'constraints': len(m.rows), 'build_seconds': round(build_time, 2),
            'solutions': rec.solutions}
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        values = [solver.value(v) for v in vs]
        info['model_objective'] = solver.objective_value
        return SolverResult(m.decode(values), name, rec.time_to_best, solver.best_objective_bound, info)
    return SolverResult([], 'NO_SOLUTION' if status == cp_model.UNKNOWN else name, None,
                        None, info)
