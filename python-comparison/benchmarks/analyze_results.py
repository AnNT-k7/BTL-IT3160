from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[1]
SUMMARY_CSV = ROOT / "data" / "cb_ctt" / "instances_summary.csv"
BKS_JSON = ROOT / "data" / "cb_ctt" / "bks_reference.json"

SOLVER_ORDER = [
    "csp_direct_ls",
    "csp_period_mrv",
    "dom_wdeg",
    "tabu",
    "alns",
    "lns",
    "cpsat_1t",
    "cpsat_8t",
    "milp",
    # 19 configurations of algorithm-comparison (original Python code in ours/)
    "current_feasibility", "current_with_local_improvement", "current_feasibility_baseline",
    "current_bnb_empty_previous", "csp_mrv_fc", "csp_mrv_fc_lcv", "csp_mac", "csp_mac_lcv",
    "generate_and_test", "bfs", "dfs", "ucs", "astar_informed", "greedy_informed",
    "hill_climbing", "simulated_annealing", "local_beam", "genetic_algorithm", "min_conflicts",
]

SOLVER_LABELS = {
    "csp_direct_ls": "CSP Direct + LS",
    "csp_period_mrv": "CSP Period (MRV+Deg)",
    "dom_wdeg": "dom/wdeg",
    "tabu": "Tabu Search",
    "alns": "ALNS (adaptive LNS)",
    "lns": "LNS (plain)",
    "cpsat_1t": "CP-SAT (1 thread)",
    "cpsat_8t": "CP-SAT (8 threads)",
    "milp": "MILP (SCIP)",
    "current_feasibility": "Ours: core MRV+degree+FC",
    "current_with_local_improvement": "Ours: core + local improvement",
    "current_feasibility_baseline": "Ours: plain backtracking",
    "current_bnb_empty_previous": "Ours: branch and bound",
    "csp_mrv_fc": "Ours: MRV+FC (comparison module)",
    "csp_mrv_fc_lcv": "Ours: MRV+FC+LCV",
    "csp_mac": "Ours: MAC (AC-3)",
    "csp_mac_lcv": "Ours: MAC+LCV",
    "generate_and_test": "Ours: generate and test",
    "bfs": "Ours: BFS", "dfs": "Ours: DFS", "ucs": "Ours: UCS",
    "astar_informed": "Ours: A*", "greedy_informed": "Ours: Greedy best-first",
    "hill_climbing": "Ours: hill climbing", "simulated_annealing": "Ours: simulated annealing",
    "local_beam": "Ours: local beam", "genetic_algorithm": "Ours: genetic algorithm",
    "min_conflicts": "Ours: min-conflicts",
}

SOLVER_COLORS = {
    "csp_direct_ls": "#7f7f7f",
    "csp_period_mrv": "#bcbd22",
    "dom_wdeg": "#1f77b4",
    "tabu": "#ff7f0e",
    "alns": "#2ca02c",
    "lns": "#17becf",
    "cpsat_1t": "#9467bd",
    "cpsat_8t": "#d62728",
    "milp": "#8c564b",
}


def _df_to_markdown(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    header = "| " + " | ".join(str(c) for c in cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    rows = []
    for _, row in df.iterrows():
        vals = []
        for c in cols:
            v = row[c]
            if isinstance(v, float) and np.isnan(v):
                vals.append("-")
            else:
                vals.append(str(v))
        rows.append("| " + " | ".join(vals) + " |")
    return "\n".join([header, sep, *rows])


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def analyze_run(
    tier1_dir: Path,
    tier2_dir: Path | None = None,
    tight_dir: Path | None = None,
    out_dir: Path | None = None,
) -> Path:
    out = out_dir if out_dir is not None else tier1_dir / "analysis"
    plots_dir = out / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    summary_df = pd.read_csv(SUMMARY_CSV)
    bks_ref = json.loads(BKS_JSON.read_text(encoding="utf-8")).get("instances", {}) if BKS_JSON.exists() else {}

    t1_records = load_jsonl(tier1_dir / "raw_results.jsonl")
    t1_df = pd.DataFrame(t1_records)

    # Ensure oracle_soft_cost is numeric where feasible
    t1_df["valid_cost"] = np.where(t1_df["oracle_feasible"] == True, t1_df["oracle_soft_cost"], np.nan)
    t1_df["valid_cost"] = pd.to_numeric(t1_df["valid_cost"], errors="coerce")

    # Compute portfolio best & best dual bound per instance across Tier 1 (+ Tier 2 if available)
    all_records = list(t1_records)
    t2_df = pd.DataFrame()
    if tier2_dir is not None and (tier2_dir / "raw_results.jsonl").exists():
        t2_records = load_jsonl(tier2_dir / "raw_results.jsonl")
        t2_df = pd.DataFrame(t2_records)
        t2_df["valid_cost"] = np.where(t2_df["oracle_feasible"] == True, t2_df["oracle_soft_cost"], np.nan)
        t2_df["valid_cost"] = pd.to_numeric(t2_df["valid_cost"], errors="coerce")
        all_records.extend(t2_records)

    all_df = pd.DataFrame(all_records)
    all_df["valid_cost"] = np.where(all_df["oracle_feasible"] == True, all_df["oracle_soft_cost"], np.nan)
    all_df["valid_cost"] = pd.to_numeric(all_df["valid_cost"], errors="coerce")

    ref_best_map: dict[str, float] = {}
    dual_lb_map: dict[str, float] = {}
    for inst_name, grp in all_df.groupby("instance"):
        vals = grp["valid_cost"].dropna()
        if not vals.empty:
            ref_best_map[inst_name] = float(vals.min())
        if inst_name in bks_ref and bks_ref[inst_name].get("ref_sol_cost") is not None:
            bks_c = float(bks_ref[inst_name]["ref_sol_cost"])
            ref_best_map[inst_name] = min(ref_best_map.get(inst_name, bks_c), bks_c)
        lbs = pd.to_numeric(grp["best_bound"], errors="coerce").dropna()
        if not lbs.empty:
            dual_lb_map[inst_name] = float(lbs.max())

    # Build per-(instance, solver) aggregate table on Tier 1
    per_inst_rows: list[dict[str, Any]] = []
    solvers_present = [s for s in SOLVER_ORDER if s in set(t1_df["solver"])]
    instances_present = sorted(set(t1_df["instance"]))

    for inst_name in instances_present:
        ref_b = ref_best_map.get(inst_name, np.nan)
        row: dict[str, Any] = {"instance": inst_name, "ref_best": ref_b, "dual_lb": dual_lb_map.get(inst_name, np.nan)}
        for s in solvers_present:
            sub = t1_df[(t1_df["instance"] == inst_name) & (t1_df["solver"] == s)]
            feas = sub["oracle_feasible"].fillna(False).astype(bool)
            costs = sub["valid_cost"].dropna()
            row[f"{s}__feas"] = f"{int(feas.sum())}/{len(sub)}"
            if not costs.empty:
                best_v = float(costs.min())
                med_v = float(costs.median())
                row[f"{s}__best"] = best_v
                row[f"{s}__median"] = med_v
                row[f"{s}__mean"] = float(costs.mean())
                row[f"{s}__std"] = float(costs.std(ddof=1)) if len(costs) > 1 else 0.0
                row[f"{s}__norm_gap"] = (best_v - ref_b) / (ref_b + 1.0) if np.isfinite(ref_b) else np.nan
            else:
                row[f"{s}__best"] = np.nan
                row[f"{s}__median"] = np.nan
                row[f"{s}__mean"] = np.nan
                row[f"{s}__std"] = np.nan
                row[f"{s}__norm_gap"] = np.nan
        per_inst_rows.append(row)

    per_inst_df = pd.DataFrame(per_inst_rows)
    per_inst_df.to_csv(out / "tier1_per_instance.csv", index=False)

    # Average rank per instance across solvers (missing/infeasible gets worst rank)
    rank_matrix: dict[str, list[float]] = defaultdict(list)
    for _, r in per_inst_df.iterrows():
        vals = []
        for s in solvers_present:
            v = r[f"{s}__median"]
            vals.append((np.inf if pd.isna(v) else float(v), s))
        # Assign average ranks with ties
        s_vals = pd.Series({s: (1e12 if pd.isna(r[f"{s}__median"]) else float(r[f"{s}__median"])) for s in solvers_present})
        ranks = s_vals.rank(method="average")
        for s in solvers_present:
            rank_matrix[s].append(float(ranks[s]))

    # Overall solver summary table (Tier 1)
    solver_summary: list[dict[str, Any]] = []
    for s in solvers_present:
        sub = t1_df[t1_df["solver"] == s]
        feas_rate = 100.0 * float(sub["oracle_feasible"].fillna(False).astype(bool).mean())
        opt_rate = 100.0 * float((sub["status"] == "OPTIMAL").mean())
        ttffs = pd.to_numeric(sub["first_feasible_seconds"], errors="coerce").dropna()
        gaps = per_inst_df[f"{s}__norm_gap"].dropna()
        bests = per_inst_df[f"{s}__best"].dropna()
        meds = per_inst_df[f"{s}__median"].dropna()

        # Soft breakdown averages on feasible runs
        bd_cols = defaultdict(list)
        for bd in sub.loc[sub["oracle_feasible"] == True, "oracle_breakdown"].dropna():
            if isinstance(bd, dict):
                for k, v in bd.items():
                    bd_cols[k].append(float(v))

        solver_summary.append(
            {
                "solver": s,
                "label": SOLVER_LABELS.get(s, s),
                "runs": len(sub),
                "feasible_pct": round(feas_rate, 1),
                "optimal_pct": round(opt_rate, 1),
                "mean_best_cost": round(float(bests.mean()), 2) if not bests.empty else np.nan,
                "mean_median_cost": round(float(meds.mean()), 2) if not meds.empty else np.nan,
                "mean_norm_gap_pct": round(100.0 * float(gaps.mean()), 2) if not gaps.empty else np.nan,
                "avg_rank": round(float(np.mean(rank_matrix[s])), 2),
                "median_ttff_s": round(float(ttffs.median()), 4) if not ttffs.empty else np.nan,
                "mean_wall_s": round(float(pd.to_numeric(sub["wall_seconds"], errors="coerce").mean()), 2),
                "avg_room_cap": round(float(np.mean(bd_cols["room_capacity"])), 1) if bd_cols["room_capacity"] else np.nan,
                "avg_min_days": round(float(np.mean(bd_cols["min_working_days"])), 1) if bd_cols["min_working_days"] else np.nan,
                "avg_curr_comp": round(float(np.mean(bd_cols["curriculum_compactness"])), 1) if bd_cols["curriculum_compactness"] else np.nan,
                "avg_room_stab": round(float(np.mean(bd_cols["room_stability"])), 1) if bd_cols["room_stability"] else np.nan,
            }
        )
    summary_table_df = pd.DataFrame(solver_summary)
    summary_table_df.to_csv(out / "tier1_solver_summary.csv", index=False)

    # Pairwise Wilcoxon signed-rank test ONLY on Tier 1 (n=21 instances)
    wilcoxon_rows: list[dict[str, Any]] = []
    for i in range(len(solvers_present)):
        for j in range(i + 1, len(solvers_present)):
            sa, sb = solvers_present[i], solvers_present[j]
            va = per_inst_df[f"{sa}__median"].copy()
            vb = per_inst_df[f"{sb}__median"].copy()
            # Penalize infeasible runs with max+1000 so paired n=21 comparisons remain intact
            penalty_cap = float(np.nanmax([va.max(), vb.max(), 1000.0])) + 1000.0
            va_f = va.fillna(penalty_cap)
            vb_f = vb.fillna(penalty_cap)
            diff = va_f - vb_f
            if np.all(diff == 0):
                pval = 1.0
                stat = 0.0
            else:
                res_w = wilcoxon(va_f, vb_f, zero_method="wilcox")
                stat, pval = float(res_w.statistic), float(res_w.pvalue)
            wins_a = int((va_f < vb_f).sum())
            wins_b = int((vb_f < va_f).sum())
            ties = int((va_f == vb_f).sum())
            wilcoxon_rows.append(
                {
                    "solver_a": sa,
                    "solver_b": sb,
                    "wins_a": wins_a,
                    "wins_b": wins_b,
                    "ties": ties,
                    "wilcoxon_stat": round(stat, 3),
                    "p_value": round(pval, 6),
                    "significant_0.05": pval < 0.05,
                }
            )
    wilcoxon_df = pd.DataFrame(wilcoxon_rows)
    wilcoxon_df.to_csv(out / "tier1_wilcoxon.csv", index=False)

    # ---- Plot 1: Normalized Gap comparison across 21 comp instances ----
    fig, ax = plt.subplots(figsize=(13, 6))
    plot_solvers = [s for s in ("csp_direct_ls", "dom_wdeg", "tabu", "alns", "lns", "cpsat_1t", "cpsat_8t", "milp") if s in solvers_present]
    x = np.arange(len(instances_present))
    w = 0.8 / max(1, len(plot_solvers))
    for idx, s in enumerate(plot_solvers):
        vals = [min(5.0, float(v)) if pd.notna(v) else 5.2 for v in per_inst_df[f"{s}__norm_gap"]]
        ax.bar(x + idx * w, vals, width=w, label=SOLVER_LABELS.get(s, s))
    ax.set_xticks(x + 0.35)
    ax.set_xticklabels(instances_present, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Normalized Gap (cost - ref_best) / (ref_best + 1) [capped at 5.0]")
    ax.set_title("Tier 1 (60s): Normalized Soft Cost Gap Across 21 ITC-2007 Instances")
    ax.legend(ncol=4, fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(plots_dir / "01_tier1_normalized_gap.png", dpi=150)
    plt.close(fig)

    # ---- Plot 2: Soft constraint 4-component breakdown ----
    fig, ax = plt.subplots(figsize=(10, 5))
    bd_df = summary_table_df.dropna(subset=["avg_room_cap"]).copy()
    if not bd_df.empty:
        xs = np.arange(len(bd_df))
        c1 = bd_df["avg_room_cap"].values
        c2 = bd_df["avg_min_days"].values
        c3 = bd_df["avg_curr_comp"].values
        c4 = bd_df["avg_room_stab"].values
        ax.bar(xs, c1, label="RoomCapacity (w=1)")
        ax.bar(xs, c2, bottom=c1, label="MinWorkingDays (w=5)")
        ax.bar(xs, c3, bottom=c1 + c2, label="CurriculumCompactness (w=2)")
        ax.bar(xs, c4, bottom=c1 + c2 + c3, label="RoomStability (w=1)")
        ax.set_xticks(xs)
        ax.set_xticklabels(bd_df["label"], rotation=25, ha="right")
        ax.set_ylabel("Mean Penalty (Feasible Runs)")
        ax.set_title("Tier 1: Soft Constraint Penalty Breakdown by Solver")
        ax.legend()
        ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(plots_dir / "02_soft_breakdown.png", dpi=150)
    plt.close(fig)

    # ---- Plot 3: Anytime Convergence Curves from Tier 2 (180s) ----
    if not t2_df.empty:
        t2_insts = sorted(set(t2_df["instance"]))
        n_sub = len(t2_insts)
        cols = min(3, n_sub)
        rows_cnt = int(np.ceil(n_sub / cols))
        fig, axes = plt.subplots(rows_cnt, cols, figsize=(5 * cols, 4.2 * rows_cnt), squeeze=False)
        legend_handles = {}
        for idx, inst_name in enumerate(t2_insts):
            ax = axes[idx // cols][idx % cols]
            for s in solvers_present:
                sub = t2_df[(t2_df["instance"] == inst_name) & (t2_df["solver"] == s)]
                if sub.empty:
                    continue
                hist = None
                for _, rec in sub.iterrows():
                    if isinstance(rec.get("history"), list) and rec["history"]:
                        hist = rec["history"]
                        break
                if hist:
                    ts = [pt[0] for pt in hist]
                    cs = [pt[1] for pt in hist]
                    if ts[-1] < 180.0 and sub.iloc[0]["status"] != "OPTIMAL":
                        ts.append(min(180.0, float(sub.iloc[0]["wall_seconds"])))
                        cs.append(cs[-1])
                    line, = ax.step(
                        ts,
                        cs,
                        where="post",
                        color=SOLVER_COLORS.get(s),
                        linewidth=1.8,
                        label=SOLVER_LABELS.get(s, s),
                    )
                    legend_handles.setdefault(s, line)
            ax.set_title(inst_name)
            ax.set_xlabel("Time (s)")
            ax.set_ylabel("Best UD2 Cost")
            ax.set_yscale("symlog", linthresh=5)
            ax.set_ylim(bottom=0)
            ax.grid(alpha=0.3)
        for k in range(n_sub, rows_cnt * cols):
            axes[k // cols][k % cols].axis("off")
        if legend_handles:
            fig.legend(
                legend_handles.values(),
                [SOLVER_LABELS.get(s, s) for s in legend_handles],
                loc="upper center",
                bbox_to_anchor=(0.5, 0.96),
                ncol=len(legend_handles),
                fontsize=8,
            )
        fig.suptitle("Tier 2 (180s): Anytime Convergence Trajectories", fontsize=13, y=0.995)
        fig.tight_layout(rect=[0, 0, 1, 0.93])
        fig.savefig(plots_dir / "03_tier2_convergence.png", dpi=150)
        plt.close(fig)

    # ---- Plot 4: Tight CSP Backtracks Comparison (MRV+Degree vs dom/wdeg) ----
    tight_df = pd.DataFrame()
    if tight_dir is not None and (tight_dir / "raw_results.jsonl").exists():
        tight_records = load_jsonl(tight_dir / "raw_results.jsonl")
        tight_df = pd.DataFrame(tight_records)
        tight_df.to_csv(out / "tight_csp_results.csv", index=False)
        t_insts = sorted(set(tight_df["instance"]))
        fig, ax = plt.subplots(figsize=(10, 5))
        x = np.arange(len(t_insts))
        mrv_bt = []
        wdeg_bt = []
        for ti in t_insts:
            s_m = tight_df[(tight_df["instance"] == ti) & (tight_df["solver"] == "csp_period_mrv")]
            s_w = tight_df[(tight_df["instance"] == ti) & (tight_df["solver"] == "dom_wdeg")]
            mrv_bt.append(max(1.0, float(s_m["backtracks"].median())) if not s_m.empty else 1.0)
            wdeg_bt.append(max(1.0, float(s_w["backtracks"].median())) if not s_w.empty else 1.0)
        ax.bar(x - 0.18, mrv_bt, width=0.36, label="CSP Period (MRV+Deg)")
        ax.bar(x + 0.18, wdeg_bt, width=0.36, label="dom/wdeg + Luby Restart")
        ax.set_yscale("log")
        ax.set_xticks(x)
        ax.set_xticklabels(t_insts, rotation=20, ha="right")
        ax.set_ylabel("Median Backtracks (log scale, +1)")
        ax.set_title("Tight CSP Variants: Backtracks Reduction (MRV+Degree vs dom/wdeg)")
        ax.legend()
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        fig.savefig(plots_dir / "04_tight_csp_backtracks.png", dpi=150)
        plt.close(fig)

    # ---- Write Markdown Summary Report ----
    md_lines = [
        "# CB-CTT (ITC-2007 / UD2) Benchmark Report",
        "",
        "## Notes on Dataset Sourcing",
        "- `comp01`–`comp10`, `comp12`–`comp14`, `comp16`–`comp21` were downloaded from `iolab-uniud/cb-ctt/instances/comp/`.",
        "- `comp11`, `comp15`, and `toy` were absent from `cb-ctt/instances/comp/` and were fetched from `banbara/teaspoon/bench/` to complete the standard 21-instance ITC-2007 suite.",
        "- Note from `instances_summary.csv`: `comp15` (`Ing0203-1`) and `comp03` (`Ing0304-1`) share identical dimension counts (`72 courses, 251 lectures, 16 rooms, 68 curricula, 382 unavail`).",
        "",
        "## Tier 1 Summary (21 comp instances, 60s time limit)",
        "",
        _df_to_markdown(summary_table_df),
        "",
        "## Tier 1 Pairwise Wilcoxon Signed-Rank Test (n=21)",
        "",
        _df_to_markdown(wilcoxon_df),
        "",
        "## Tier 1 Per-Instance Best Costs",
        "",
    ]
    compact_cols = ["instance", "ref_best", "dual_lb"] + [f"{s}__best" for s in solvers_present]
    md_lines.append(_df_to_markdown(per_inst_df[compact_cols]))

    if not t2_df.empty:
        md_lines.extend(["", "## Tier 2 Summary (6 representative instances, 180s time limit)", ""])
        t2_rows = []
        for inst_name in sorted(set(t2_df["instance"])):
            r = {"instance": inst_name, "ref_best": ref_best_map.get(inst_name, np.nan)}
            for s in solvers_present:
                sub = t2_df[(t2_df["instance"] == inst_name) & (t2_df["solver"] == s)]
                if sub.empty:
                    r[s] = "-"
                else:
                    costs = sub["valid_cost"].dropna()
                    r[s] = f"{int(costs.min())} (med {costs.median():.1f})" if not costs.empty else "TIMEOUT"
            t2_rows.append(r)
        md_lines.append(_df_to_markdown(pd.DataFrame(t2_rows)))

    if not tight_df.empty:
        md_lines.extend(["", "## Tight CSP Variants: MRV+Degree vs dom/wdeg (30s, stop-first)", ""])
        tight_cols = ["instance", "solver", "seed", "status", "oracle_feasible", "nodes_or_iters", "backtracks", "restarts", "wall_seconds"]
        md_lines.append(_df_to_markdown(tight_df[tight_cols]))

    (out / "report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Analysis complete -> {out / 'report.md'} and plots in {plots_dir}")
    return out / "report.md"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tier1", required=True)
    parser.add_argument("--tier2", default=None)
    parser.add_argument("--tight", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    analyze_run(
        Path(args.tier1),
        Path(args.tier2) if args.tier2 else None,
        Path(args.tight) if args.tight else None,
        Path(args.out) if args.out else None,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
