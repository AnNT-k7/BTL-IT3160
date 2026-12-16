"""MILP: the exact shared 0-1 model of ``model.py`` solved by HiGHS (branch-and-cut)."""
from __future__ import annotations

import numpy as np
import highspy

from ..common import Budget, SolverResult
from ..instance import Instance
from ..model import build_model


def solve(inst: Instance, budget: Budget, seed: int = 0, threads: int = 1) -> SolverResult:
    m = build_model(inst)
    nv = len(m.lb)
    h = highspy.Highs()
    h.setOptionValue('output_flag', False)
    h.setOptionValue('threads', threads)
    h.setOptionValue('random_seed', seed)
    inf = highspy.kHighsInf
    h.addVars(nv, np.array(m.lb, dtype=float), np.array(m.ub, dtype=float))
    h.changeColsCost(nv, np.arange(nv, dtype=np.int32), np.array(m.obj, dtype=float))
    h.changeColsIntegrality(nv, np.arange(nv, dtype=np.int32),
                            np.full(nv, highspy.HighsVarType.kInteger))
    lower = np.array([inf * -1 if lo is None else lo for _i, _c, lo, _h in m.rows], dtype=float)
    upper = np.array([inf if hi is None else hi for _i, _c, _l, hi in m.rows], dtype=float)
    starts, index, value = [], [], []
    for idx, coef, _lo, _hi in m.rows:
        starts.append(len(index))
        index.extend(idx)
        value.extend(coef)
    h.addRows(len(m.rows), lower, upper, len(index), np.array(starts, dtype=np.int32),
              np.array(index, dtype=np.int32), np.array(value, dtype=float))
    h.setOptionValue('time_limit', max(0.01, budget.remaining()))
    build_time = budget.elapsed()
    h.run()
    model_status = h.getModelStatus()
    info_h = h.getInfo()
    info = {'variables': nv, 'constraints': len(m.rows), 'build_seconds': round(build_time, 2),
            'mip_nodes': int(info_h.mip_node_count), 'mip_gap': float(info_h.mip_gap)}
    has_solution = info_h.primal_solution_status == 2   # kSolutionStatusFeasible
    status = h.modelStatusToString(model_status)
    if has_solution:
        values = list(h.getSolution().col_value)
        bound = info_h.mip_dual_bound + m.obj_offset
        info['model_objective'] = info_h.objective_function_value + m.obj_offset
        status = 'OPTIMAL' if model_status == highspy.HighsModelStatus.kOptimal else 'FEASIBLE'
        return SolverResult(m.decode(values), status, None, bound, info)
    return SolverResult([], 'NO_SOLUTION' if 'limit' in status.lower() else status, None, None, info)
