from __future__ import annotations

import argparse
import concurrent.futures
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cb_ctt.evaluator import evaluate_ud2
from cb_ctt.io_sol import read_sol
from cb_ctt.solvers.base import load_processed_instance

ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = ROOT / "data" / "cb_ctt" / "processed"
TIGHT_DIR = ROOT / "data" / "cb_ctt" / "tight"
CPP_BIN = ROOT / "cpp" / "bin"
PY_EXE = sys.executable

ALL_COMP = [f"comp{i:02d}" for i in range(1, 22)]
PILOT_INSTANCES = ["comp01", "comp05", "comp07"]
TIER2_INSTANCES = ["comp01", "comp11", "comp02", "comp04", "comp05", "comp07"]

# The 19 configurations of algorithm-comparison, ported to C++ (cpp/src/ours_solver.cpp).
OURS_DETERMINISTIC = (
    "generate_and_test", "bfs", "dfs", "ucs", "astar_informed", "greedy_informed",
    "current_feasibility_baseline", "current_feasibility", "current_with_local_improvement",
    "csp_mrv_fc", "csp_mrv_fc_lcv", "csp_mac", "csp_mac_lcv", "current_bnb_empty_previous",
)
OURS_STOCHASTIC = ("hill_climbing", "simulated_annealing", "local_beam", "genetic_algorithm", "min_conflicts")
OURS = OURS_DETERMINISTIC + OURS_STOCHASTIC
TA_SET = ("csp_direct_ls", "csp_period_mrv", "dom_wdeg", "tabu", "lns", "cpsat_1t", "cpsat_8t", "milp")


def _ours_jobs(instances, t, data_dir, run_dir, stop_first=False):
    """Same seed rule as Trung Anh: deterministic -> seed 0, randomised -> seeds 0, 1, 2."""
    jobs = []
    for inst in instances:
        for cfg in OURS_DETERMINISTIC:
            jobs.append({"instance": inst, "solver": cfg, "seed": 0, "time_limit": t, "data_dir": str(data_dir),
                         "run_dir": str(run_dir), "stop_first": stop_first})
        for cfg in OURS_STOCHASTIC:
            for seed in (0, 1, 2):
                jobs.append({"instance": inst, "solver": cfg, "seed": seed, "time_limit": t,
                             "data_dir": str(data_dir), "run_dir": str(run_dir), "stop_first": stop_first})
    return jobs


def _build_command(
    solver_cfg: str,
    inst_name: str,
    data_dir: Path,
    time_limit: float,
    seed: int,
    out_sol: Path,
    out_meta: Path,
    stop_first: bool = False,
) -> tuple[list[str], int]:
    in_file = data_dir / f"{inst_name}.in"
    json_file = data_dir / f"{inst_name}.json"

    if solver_cfg == "csp_direct_ls" or solver_cfg in OURS:
        # C++ port (cpp/src/ours_solver.cpp); our configs keep the 512 MiB soft memory limit
        cmd = [
            str(CPP_BIN / "ours_solver.exe"),
            "--algo", solver_cfg,
            "--input", str(in_file),
            "--time-limit", str(time_limit),
            "--seed", str(seed),
            "--threads", "1",
            "--out-sol", str(out_sol),
            "--out-meta", str(out_meta),
        ]
        if solver_cfg in OURS:
            cmd += ["--memory-mb", "512"]
        if stop_first:
            cmd.append("--stop-first")
        return cmd, 1
    if solver_cfg == "csp_period_mrv":
        cmd = [
            str(CPP_BIN / "csp_solver.exe"),
            "--input", str(in_file),
            "--heuristic", "mrv_degree",
            "--time-limit", str(time_limit),
            "--seed", str(seed),
            "--threads", "1",
            "--out-sol", str(out_sol),
            "--out-meta", str(out_meta),
        ]
        if stop_first:
            cmd.append("--stop-first")
        return cmd, 1
    if solver_cfg == "dom_wdeg":
        cmd = [
            str(CPP_BIN / "csp_solver.exe"),
            "--input", str(in_file),
            "--heuristic", "dom_wdeg",
            "--time-limit", str(time_limit),
            "--seed", str(seed),
            "--threads", "1",
            "--out-sol", str(out_sol),
            "--out-meta", str(out_meta),
        ]
        if stop_first:
            cmd.append("--stop-first")
        return cmd, 1
    if solver_cfg == "tabu":
        cmd = [
            str(CPP_BIN / "tabu_solver.exe"),
            "--input", str(in_file),
            "--time-limit", str(time_limit),
            "--seed", str(seed),
            "--threads", "1",
            "--out-sol", str(out_sol),
            "--out-meta", str(out_meta),
        ]
        return cmd, 1
    if solver_cfg == "lns":
        cmd = [
            str(CPP_BIN / "lns_solver.exe"),
            "--input", str(in_file),
            "--time-limit", str(time_limit),
            "--seed", str(seed),
            "--threads", "1",
            "--out-sol", str(out_sol),
            "--out-meta", str(out_meta),
        ]
        return cmd, 1
    if solver_cfg == "cpsat_1t":
        cmd = [
            PY_EXE, "-m", "cb_ctt.solvers.cpsat_solver",
            "--input", str(json_file),
            "--time-limit", str(time_limit),
            "--seed", str(seed),
            "--threads", "1",
            "--out-sol", str(out_sol),
            "--out-meta", str(out_meta),
        ]
        return cmd, 1
    if solver_cfg == "cpsat_8t":
        cmd = [
            PY_EXE, "-m", "cb_ctt.solvers.cpsat_solver",
            "--input", str(json_file),
            "--time-limit", str(time_limit),
            "--seed", str(seed),
            "--threads", "8",
            "--out-sol", str(out_sol),
            "--out-meta", str(out_meta),
        ]
        return cmd, 8
    if solver_cfg == "milp":
        cmd = [
            PY_EXE, "-m", "cb_ctt.solvers.milp_solver",
            "--input", str(json_file),
            "--time-limit", str(time_limit),
            "--seed", str(seed),
            "--threads", "1",
            "--out-sol", str(out_sol),
            "--out-meta", str(out_meta),
        ]
        return cmd, 1
    raise ValueError(f"Unknown solver config: {solver_cfg}")


def _run_one_job(job: dict[str, Any]) -> dict[str, Any]:
    solver_cfg = job["solver"]
    inst_name = job["instance"]
    seed = job["seed"]
    time_limit = job["time_limit"]
    data_dir = Path(job["data_dir"])
    run_dir = Path(job["run_dir"])
    stop_first = job.get("stop_first", False)

    tag = f"{inst_name}__{solver_cfg}__s{seed}"
    out_sol = run_dir / "solutions" / f"{tag}.sol"
    out_meta = run_dir / "meta" / f"{tag}.json"
    out_sol.parent.mkdir(parents=True, exist_ok=True)
    out_meta.parent.mkdir(parents=True, exist_ok=True)

    cmd, threads = _build_command(
        solver_cfg, inst_name, data_dir, time_limit, seed, out_sol, out_meta, stop_first=stop_first
    )

    wall_t0 = time.perf_counter()
    killed = False
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=time_limit + 10.0,
            check=False,
        )
        rc = proc.returncode
        stderr = proc.stderr[-500:] if proc.stderr else ""
    except subprocess.TimeoutExpired:
        killed = True
        rc = -9
        stderr = f"Hard-killed after {time_limit + 10.0}s"

    wall_elapsed = time.perf_counter() - wall_t0

    if out_meta.exists():
        meta = json.loads(out_meta.read_text(encoding="utf-8"))
    else:
        meta = {
            "solver": solver_cfg,
            "instance": inst_name,
            "seed": seed,
            "threads": threads,
            "status": "TIMEOUT" if killed else "ERROR",
            "feasible": False,
            "hard_violations": 9999,
            "soft_cost": None,
            "soft_breakdown": None,
            "best_bound": None,
            "mip_gap": None,
            "elapsed_seconds": wall_elapsed,
            "model_build_seconds": 0.0,
            "first_feasible_seconds": None,
            "nodes_or_iters": 0,
            "backtracks": 0,
            "restarts": 0,
            "history": [],
        }

    # Normalize solver name tag
    meta["solver"] = solver_cfg
    meta["wall_seconds"] = round(wall_elapsed, 4)
    meta["returncode"] = rc
    if stderr:
        meta["stderr_tail"] = stderr

    # Independent verification of every .sol file produced
    if out_sol.exists() and out_sol.read_text(encoding="utf-8").strip():
        inst = load_processed_instance(data_dir / f"{inst_name}.json")
        sol, parse_errs = read_sol(out_sol, inst)
        rep = evaluate_ud2(inst, sol)
        meta["oracle_parse_errors"] = parse_errs
        meta["oracle_hard_violations"] = rep.hard_violations
        meta["oracle_feasible"] = (not parse_errs) and rep.feasible
        meta["oracle_soft_cost"] = rep.soft_cost if rep.feasible and not parse_errs else None
        meta["oracle_breakdown"] = rep.soft_breakdown()
        if meta.get("feasible") and rep.feasible and meta.get("soft_cost") != rep.soft_cost:
            meta["oracle_mismatch"] = f"solver={meta.get('soft_cost')} vs oracle={rep.soft_cost}"
    else:
        meta["oracle_feasible"] = False
        meta["oracle_soft_cost"] = None
        meta["oracle_hard_violations"] = meta.get("hard_violations", 1)

    return meta


def build_jobs(profile: str, run_dir: Path, custom_time: float | None = None) -> list[dict[str, Any]]:
    jobs: list[dict[str, Any]] = []
    if profile == "pilot":
        t = custom_time if custom_time is not None else 30.0
        for inst in PILOT_INSTANCES:
            for cfg in ("csp_direct_ls", "csp_period_mrv", "dom_wdeg", "tabu", "lns", "cpsat_1t", "cpsat_8t", "milp"):
                jobs.append(
                    {"instance": inst, "solver": cfg, "seed": 0, "time_limit": t, "data_dir": str(PROCESSED_DIR), "run_dir": str(run_dir)}
                )
    elif profile == "tier1":
        t = custom_time if custom_time is not None else 60.0
        for inst in ALL_COMP:
            for cfg in ("csp_direct_ls", "csp_period_mrv", "cpsat_1t", "cpsat_8t", "milp"):
                jobs.append(
                    {"instance": inst, "solver": cfg, "seed": 0, "time_limit": t, "data_dir": str(PROCESSED_DIR), "run_dir": str(run_dir)}
                )
            for cfg in ("dom_wdeg", "tabu", "lns"):
                for seed in (0, 1, 2):
                    jobs.append(
                        {"instance": inst, "solver": cfg, "seed": seed, "time_limit": t, "data_dir": str(PROCESSED_DIR), "run_dir": str(run_dir)}
                    )
        jobs += _ours_jobs(ALL_COMP, t, PROCESSED_DIR, run_dir)
    elif profile == "tier2":
        t = custom_time if custom_time is not None else 180.0
        for inst in TIER2_INSTANCES:
            for cfg in ("csp_direct_ls", "cpsat_1t", "cpsat_8t", "milp"):
                jobs.append(
                    {"instance": inst, "solver": cfg, "seed": 0, "time_limit": t, "data_dir": str(PROCESSED_DIR), "run_dir": str(run_dir)}
                )
            for cfg in ("dom_wdeg", "tabu", "lns"):
                for seed in (0, 1, 2):
                    jobs.append(
                        {"instance": inst, "solver": cfg, "seed": seed, "time_limit": t, "data_dir": str(PROCESSED_DIR), "run_dir": str(run_dir)}
                    )
        jobs += _ours_jobs(TIER2_INSTANCES, t, PROCESSED_DIR, run_dir)
    elif profile == "tight":
        t = custom_time if custom_time is not None else 30.0
        manifest_path = TIGHT_DIR / "tight_manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"Run benchmarks/make_tight.py first: missing {manifest_path}")
        tight_rows = json.loads(manifest_path.read_text(encoding="utf-8"))
        for row in tight_rows:
            inst = row["name"]
            jobs.append(
                {"instance": inst, "solver": "csp_period_mrv", "seed": 0, "time_limit": t, "data_dir": str(TIGHT_DIR), "run_dir": str(run_dir), "stop_first": True}
            )
            for seed in (0, 1, 2):
                jobs.append(
                    {"instance": inst, "solver": "dom_wdeg", "seed": seed, "time_limit": t, "data_dir": str(TIGHT_DIR), "run_dir": str(run_dir), "stop_first": True}
                )
        jobs += _ours_jobs([row["name"] for row in tight_rows], t, TIGHT_DIR, run_dir, stop_first=True)
    else:
        raise ValueError(f"Unknown profile: {profile}")
    return jobs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=("pilot", "tier1", "tier2", "tight"), required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--time-limit", type=float, default=None)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--only", nargs="*", default=None, help="restrict to these solver configs")
    parser.add_argument("--instances", nargs="*", default=None, help="restrict to these instances")
    parser.add_argument("--workers", type=int, default=10, help="Max concurrent 1-thread workers (single+milp)")
    args = parser.parse_args()

    run_dir = Path(args.out)
    run_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = run_dir / "raw_results.jsonl"

    done_keys: set[tuple[str, str, int]] = set()
    if args.resume and jsonl_path.exists():
        for line in jsonl_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            done_keys.add((rec["instance"], rec["solver"], int(rec["seed"])))

    all_jobs = build_jobs(args.profile, run_dir, args.time_limit)
    if args.only:
        all_jobs = [j for j in all_jobs if j["solver"] in args.only]
    if args.instances:
        all_jobs = [j for j in all_jobs if j["instance"] in args.instances]
    pending = [j for j in all_jobs if (j["instance"], j["solver"], j["seed"]) not in done_keys]
    print(f"Profile={args.profile}: total={len(all_jobs)}, already_done={len(done_keys)}, pending={len(pending)}")
    if not pending:
        return 0

    single_jobs = [j for j in pending if j["solver"] != "cpsat_8t"]
    multi_jobs = [j for j in pending if j["solver"] == "cpsat_8t"]

    t0 = time.perf_counter()
    completed = 0

    def record_result(res: dict[str, Any]) -> None:
        nonlocal completed
        completed += 1
        with jsonl_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(res) + "\n")
        print(
            f"[{completed}/{len(pending)}] {res['instance']} | {res['solver']} (s{res['seed']}) -> "
            f"status={res['status']} cost={res.get('oracle_soft_cost')} hv={res.get('oracle_hard_violations')} "
            f"time={res['wall_seconds']}s",
            flush=True,
        )

    if single_jobs:
        with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
            futs = [pool.submit(_run_one_job, j) for j in single_jobs]
            for fut in concurrent.futures.as_completed(futs):
                record_result(fut.result())

    if multi_jobs:
        # Run 8-worker CP-SAT sequentially so CPU threads stay <= 8 (< 14) for clean timing
        for j in multi_jobs:
            record_result(_run_one_job(j))

    print(f"Finished {completed} jobs in {time.perf_counter() - t0:.1f}s -> {jsonl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
