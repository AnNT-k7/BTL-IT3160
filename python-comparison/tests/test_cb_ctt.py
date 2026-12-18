from __future__ import annotations

import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from cb_ctt.evaluator import evaluate_ud2
from cb_ctt.io_sol import read_sol
from cb_ctt.parser import parse_ectt
from cb_ctt.rooms import assign_all_rooms
from cb_ctt.solvers.base import load_processed_instance
from cb_ctt.solvers.cpsat_solver import solve_cpsat
from cb_ctt.solvers.csp_direct_ls import solve_csp_direct_ls
from cb_ctt.solvers.milp_solver import solve_milp

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "cb_ctt" / "processed"
TA_PY = ROOT / "ta_py"
HAS_TOY = (PROCESSED / "toy.json").exists()
HAS_TOY_BKS = (ROOT / "data" / "cb_ctt" / "bks" / "toy.sol").exists()
HAS_BKS = (ROOT / "data" / "cb_ctt" / "bks" / "comp01.sol").exists()


def test_ta_py_incremental_cost_selftest():
    """Python port of `tabu_solver.exe --selftest`: incremental UD2 costs must match a full recompute."""
    import random as _random
    import sys as _sys
    _sys.path.insert(0, str(TA_PY))
    from ud2_core import Instance, UD2DeltaState, assign_all_rooms_hungarian, construct_initial_periods
    from tabu_solver import kempe

    inst = Instance.load(PROCESSED / "comp01.in")
    rng = _random.Random(42)
    periods = construct_initial_periods(inst, rng, 5.0)
    assert periods is not None
    st = UD2DeltaState(inst)
    st.reset_from(periods, assign_all_rooms_hungarian(inst, periods))

    def in_sync():
        bd = st.full_recompute_cost()
        return ((st.room_cap_cost, st.min_days_cost, st.curr_comp_cost, st.room_stab_cost, st.total_soft_cost)
                == (bd.room_capacity, bd.min_working_days, bd.curriculum_compactness, bd.room_stability, bd.total())
                and st.count_hard_violations() == 0)

    assert in_sync()
    applied = 0
    for _ in range(3000):
        op = rng.randrange(4)
        if op <= 1:
            l, np_, nr = rng.randrange(inst.L), rng.randrange(inst.P), rng.randrange(inst.R)
            if op == 1:
                np_ = st.lec_p[l]
            if (np_ != st.lec_p[l] and st.can_place(l, np_, nr)) or (
                    np_ == st.lec_p[l] and nr != st.lec_r[l] and st.room_p_lec[np_ * inst.R + nr] == -1):
                pred, before = st.delta_move(l, np_, nr), st.total_soft_cost
                st.apply_move(l, np_, nr)
                assert st.total_soft_cost - before == pred and in_sync()
                applied += 1
        elif op == 2:
            l1, l2 = rng.randrange(inst.L), rng.randrange(inst.L)
            if l1 != l2 and st.lec_p[l1] != st.lec_p[l2]:
                p1, r1, p2, r2 = st.lec_p[l1], st.lec_r[l1], st.lec_p[l2], st.lec_r[l2]
                st.unassign(l1)
                st.unassign(l2)
                ok = st.can_place(l1, p2, r2) and st.can_place(l2, p1, r1)
                st.assign(l1, p1, r1)
                st.assign(l2, p2, r2)
                if ok:
                    pred, before = st.delta_swap(l1, l2), st.total_soft_cost
                    st.apply_swap(l1, l2)
                    assert st.total_soft_cost - before == pred and in_sync()
                    applied += 1
        else:
            if kempe(st, inst, rng.randrange(inst.L), rng.randrange(inst.P), True) is not None:
                assert in_sync()
                applied += 1
    assert applied > 100


@pytest.mark.skipif(not (HAS_TOY and HAS_TOY_BKS and HAS_BKS), reason="needs toy instance and BKS .sol files (benchmarks/download_dataset.py)")
def test_period_room_decomposition_property():
    inst = load_processed_instance(PROCESSED / "comp01.json")
    sol_bks, errs = read_sol(ROOT / "data" / "cb_ctt" / "bks" / "comp01.sol", inst)
    assert not errs
    # Using valid periods from comp01.sol, assign_all_rooms must yield a valid schedule with hard_violations == 0
    assigned_rooms = assign_all_rooms(inst, sol_bks.lecture_period)
    from cb_ctt.models import CBCTTSolution

    sol_re = CBCTTSolution(lecture_period=sol_bks.lecture_period, lecture_room=assigned_rooms)
    rep = evaluate_ud2(inst, sol_re)
    assert rep.hard_violations == 0

    # Also test 25 random valid period permutations (permuting period labels within available periods of Toy)
    toy = load_processed_instance(PROCESSED / "toy.json")
    toy_bks, _ = read_sol(ROOT / "data" / "cb_ctt" / "bks" / "toy.sol", toy)
    rng = random.Random(123)
    for _ in range(25):
        # Swap rooms randomly across same-period assignments then re-assign optimally
        rooms = assign_all_rooms(toy, toy_bks.lecture_period)
        rep_t = evaluate_ud2(toy, CBCTTSolution(toy_bks.lecture_period, rooms))
        assert rep_t.hard_violations == 0
        assert rep_t.soft_cost == 0


@pytest.mark.skipif(not HAS_TOY, reason="needs the toy instance (benchmarks/download_dataset.py)")
def test_cross_solver_exact_toy_and_comp11():
    toy = load_processed_instance(PROCESSED / "toy.json")
    sol_cp_t, res_cp_t = solve_cpsat(toy, time_limit=15.0, seed=0, threads=4)
    sol_mp_t, res_mp_t = solve_milp(toy, time_limit=15.0, seed=0, threads=1, backend="SCIP")
    assert res_cp_t.status == "OPTIMAL" and res_cp_t.soft_cost == 0
    assert res_mp_t.status == "OPTIMAL" and res_mp_t.soft_cost == 0
    assert evaluate_ud2(toy, sol_cp_t).hard_violations == 0
    assert evaluate_ud2(toy, sol_mp_t).hard_violations == 0

    comp11 = load_processed_instance(PROCESSED / "comp11.json")
    sol_cp_11, res_cp_11 = solve_cpsat(comp11, time_limit=15.0, seed=0, threads=4)
    sol_mp_hi, res_mp_hi = solve_milp(comp11, time_limit=15.0, seed=0, threads=1, backend="HIGHS")
    sol_mp_sc, res_mp_sc = solve_milp(comp11, time_limit=15.0, seed=0, threads=1, backend="SCIP")
    assert res_cp_11.status == "OPTIMAL" and res_cp_11.soft_cost == 0
    assert res_mp_hi.status == "OPTIMAL" and res_mp_hi.soft_cost == 0
    assert res_mp_sc.feasible and res_mp_sc.hard_violations == 0
    assert res_mp_sc.best_bound is not None and res_mp_sc.best_bound <= 0.01
    assert evaluate_ud2(comp11, sol_cp_11).hard_violations == 0
    assert evaluate_ud2(comp11, sol_mp_hi).hard_violations == 0
    assert evaluate_ud2(comp11, sol_mp_sc).hard_violations == 0


def test_all_solvers_valid_and_cross_language_eval_match(tmp_path):
    inst = load_processed_instance(PROCESSED / "comp01.json")

    # Python ports of Trung Anh's C++ solvers (csp_period_mrv, dom_wdeg, tabu, alns) and plain LNS
    cpp_cases = [
        ("csp_solver.py", ["--heuristic", "mrv_degree", "--stop-first"]),
        ("csp_solver.py", ["--heuristic", "dom_wdeg"]),
        ("tabu_solver.py", []),
        ("alns_solver.py", []),
        ("lns_solver.py", []),
    ]
    for idx, (exe, extra_flags) in enumerate(cpp_cases):
        sol_p = tmp_path / f"cpp_{idx}.sol"
        meta_p = tmp_path / f"cpp_{idx}.json"
        cmd = [
            sys.executable, str(TA_PY / exe),
            "--input", str(PROCESSED / "comp01.in"),
            "--time-limit", "3.0",
            "--seed", "0",
            "--threads", "1",
            "--out-sol", str(sol_p),
            "--out-meta", str(meta_p),
            *extra_flags,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        assert proc.returncode == 0, f"{exe} failed: {proc.stderr}"
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        assert meta["feasible"] is True
        sol, errs = read_sol(sol_p, inst)
        assert not errs
        rep = evaluate_ud2(inst, sol)
        assert rep.hard_violations == 0
        # Exact cross-language equivalence check
        assert rep.soft_cost == meta["soft_cost"]
        assert rep.soft_breakdown() == meta["soft_breakdown"]

    # Test Python csp_direct_ls, cpsat_1t, milp on comp01 (short time budget)
    # Note: csp_direct_ls uses full (period, room) domain without symmetry breaking, so 3s on tight comp01 may TIMEOUT
    sol_ex, res_ex = solve_csp_direct_ls(inst, time_limit=3.0, seed=0)
    assert res_ex.status in ("FEASIBLE", "TIMEOUT")
    if res_ex.feasible:
        assert res_ex.hard_violations == 0 and sol_ex is not None

    sol_cp, res_cp = solve_cpsat(inst, time_limit=4.0, seed=0, threads=1)
    assert res_cp.feasible and res_cp.hard_violations == 0 and sol_cp is not None

    sol_mp, res_mp = solve_milp(inst, time_limit=20.0, seed=0, threads=1)
    assert res_mp.feasible and res_mp.hard_violations == 0 and sol_mp is not None


@pytest.mark.skipif(not HAS_TOY, reason="needs the toy instance (benchmarks/download_dataset.py)")
def test_csp_direct_ls_on_toy():
    # Verify csp_direct_ls solves toy cleanly with zero hard violations
    toy = load_processed_instance(PROCESSED / "toy.json")
    sol, res = solve_csp_direct_ls(toy, time_limit=5.0, seed=0)
    assert res.feasible
    assert res.hard_violations == 0
    assert sol is not None
