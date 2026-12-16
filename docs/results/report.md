# CB-CTT (ITC-2007 / UD2) Benchmark Report

## Notes on Dataset Sourcing
- `comp01`–`comp10`, `comp12`–`comp14`, `comp16`–`comp21` were downloaded from `iolab-uniud/cb-ctt/instances/comp/`.
- `comp11`, `comp15`, and `toy` were absent from `cb-ctt/instances/comp/` and were fetched from `banbara/teaspoon/bench/` to complete the standard 21-instance ITC-2007 suite.
- Note from `instances_summary.csv`: `comp15` (`Ing0203-1`) and `comp03` (`Ing0304-1`) share identical dimension counts (`72 courses, 251 lectures, 16 rooms, 68 curricula, 382 unavail`).

## Tier 1 Summary (21 comp instances, 60s time limit)

| solver | label | runs | feasible_pct | optimal_pct | mean_best_cost | mean_median_cost | mean_norm_gap_pct | avg_rank | median_ttff_s | mean_wall_s | avg_room_cap | avg_min_days | avg_curr_comp | avg_room_stab |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| csp_direct_ls | CSP Direct + LS | 21 | 81.0 | 0.0 | 5772.65 | 5772.65 | 19676.06 | 7.24 | 1.2578 | 14.13 | 5004.1 | 480.6 | 161.4 | 126.6 |
| csp_period_mrv | CSP Period (MRV+Deg) | 21 | 95.2 | 0.0 | 789.5 | 789.5 | 3923.0 | 5.43 | 0.0007 | 2.91 | 36.6 | 440.2 | 280.8 | 31.9 |
| dom_wdeg | dom/wdeg | 63 | 100.0 | 0.0 | 402.71 | 413.62 | 1423.39 | 4.14 | 0.0016 | 60.05 | 19.4 | 188.3 | 174.1 | 30.5 |
| tabu | Tabu Search | 63 | 100.0 | 0.0 | 89.57 | 93.33 | 32.34 | 2.02 | 0.0007 | 60.03 | 0.5 | 35.4 | 56.1 | 1.9 |
| lns | LNS (ALNS) | 63 | 100.0 | 0.0 | 81.57 | 88.0 | 19.28 | 1.64 | 0.0008 | 60.03 | 0.2 | 32.6 | 50.5 | 4.1 |
| cpsat_1t | CP-SAT (1 thread) | 21 | 100.0 | 0.0 | 4290.19 | 4290.19 | 11070.34 | 6.14 | 9.9272 | 61.54 | 3552.3 | 188.3 | 455.9 | 93.6 |
| cpsat_8t | CP-SAT (8 threads) | 21 | 100.0 | 33.3 | 116.9 | 116.9 | 102.75 | 2.33 | 2.6386 | 52.22 | 0.4 | 41.4 | 72.3 | 2.8 |
| milp | MILP (SCIP) | 21 | 38.1 | 0.0 | 2127.12 | 2127.12 | 5159.63 | 7.05 | - | 60.25 | 1631.8 | 238.8 | 156.8 | 99.9 |

## Tier 1 Pairwise Wilcoxon Signed-Rank Test (n=21)

| solver_a | solver_b | wins_a | wins_b | ties | wilcoxon_stat | p_value | significant_0.05 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| csp_direct_ls | csp_period_mrv | 0 | 20 | 1 | 0.0 | 8.8e-05 | True |
| csp_direct_ls | dom_wdeg | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_direct_ls | tabu | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_direct_ls | lns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_direct_ls | cpsat_1t | 4 | 17 | 0 | 11.0 | 5.2e-05 | True |
| csp_direct_ls | cpsat_8t | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_direct_ls | milp | 10 | 8 | 3 | 62.0 | 0.306046 | False |
| csp_period_mrv | dom_wdeg | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_period_mrv | tabu | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_period_mrv | lns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_period_mrv | cpsat_1t | 17 | 4 | 0 | 25.0 | 0.000852 | True |
| csp_period_mrv | cpsat_8t | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_period_mrv | milp | 16 | 4 | 1 | 10.0 | 0.00039 | True |
| dom_wdeg | tabu | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | lns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | cpsat_1t | 20 | 1 | 0 | 3.0 | 5e-06 | True |
| dom_wdeg | cpsat_8t | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | milp | 19 | 2 | 0 | 3.0 | 9.2e-05 | True |
| tabu | lns | 5 | 13 | 3 | 26.0 | 0.009478 | True |
| tabu | cpsat_1t | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| tabu | cpsat_8t | 13 | 6 | 2 | 37.5 | 0.020608 | True |
| tabu | milp | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | cpsat_1t | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | cpsat_8t | 13 | 6 | 2 | 31.5 | 0.010599 | True |
| lns | milp | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | cpsat_8t | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| cpsat_1t | milp | 17 | 4 | 0 | 23.0 | 0.000607 | True |
| cpsat_8t | milp | 21 | 0 | 0 | 0.0 | 1e-06 | True |

## Tier 1 Per-Instance Best Costs

| instance | ref_best | dual_lb | csp_direct_ls__best | csp_period_mrv__best | dom_wdeg__best | tabu__best | lns__best | cpsat_1t__best | cpsat_8t__best | milp__best |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| comp01 | 5.0 | 5.0 | - | 342.0 | 174.0 | 5.0 | 5.0 | 49.0 | 5.0 | 69.0 |
| comp02 | 36.0 | 16.0 | 9510.0 | 698.0 | 369.0 | 55.0 | 37.0 | 8971.0 | 72.0 | - |
| comp03 | 66.0 | 32.0 | 7298.0 | 742.0 | 372.0 | 85.0 | 77.0 | 3571.0 | 111.0 | - |
| comp04 | 35.0 | 35.0 | 5403.0 | 755.0 | 300.0 | 39.0 | 39.0 | 4698.0 | 35.0 | 4681.0 |
| comp05 | 300.0 | 119.0 | - | - | 734.0 | 344.0 | 325.0 | 4495.0 | 428.0 | - |
| comp06 | 40.0 | 18.0 | 7154.0 | 1112.0 | 451.0 | 71.0 | 68.0 | 7692.0 | 120.0 | - |
| comp07 | 14.0 | 6.0 | - | 1108.0 | 502.0 | 31.0 | 30.0 | 4956.0 | 162.0 | - |
| comp08 | 37.0 | 37.0 | 5023.0 | 672.0 | 310.0 | 44.0 | 52.0 | 3871.0 | 37.0 | 4685.0 |
| comp09 | 108.0 | 32.0 | 5165.0 | 709.0 | 362.0 | 108.0 | 112.0 | 3886.0 | 121.0 | 603.0 |
| comp10 | 26.0 | 4.0 | 5683.0 | 894.0 | 406.0 | 34.0 | 26.0 | 5705.0 | 90.0 | - |
| comp11 | 0.0 | 0.0 | 1468.0 | 379.0 | 116.0 | 0.0 | 0.0 | 179.0 | 0.0 | 35.0 |
| comp12 | 345.0 | 66.0 | 3254.0 | 1187.0 | 783.0 | 393.0 | 345.0 | 3801.0 | 446.0 | - |
| comp13 | 59.0 | 59.0 | 6575.0 | 727.0 | 345.0 | 74.0 | 73.0 | 4960.0 | 59.0 | 5267.0 |
| comp14 | 51.0 | 51.0 | 4775.0 | 711.0 | 380.0 | 61.0 | 53.0 | 3086.0 | 51.0 | 574.0 |
| comp15 | 75.0 | 30.0 | 7298.0 | 742.0 | 372.0 | 85.0 | 75.0 | 3562.0 | 118.0 | - |
| comp16 | 18.0 | 18.0 | - | 943.0 | 407.0 | 55.0 | 41.0 | 5495.0 | 18.0 | - |
| comp17 | 76.0 | 31.0 | 5873.0 | 817.0 | 455.0 | 93.0 | 76.0 | 6221.0 | 133.0 | - |
| comp18 | 71.0 | 24.0 | 1400.0 | 445.0 | 234.0 | 76.0 | 71.0 | 261.0 | 87.0 | 1103.0 |
| comp19 | 65.0 | 46.0 | 6939.0 | 615.0 | 363.0 | 68.0 | 65.0 | 4334.0 | 71.0 | - |
| comp20 | 36.0 | 4.0 | 9148.0 | 1283.0 | 579.0 | 48.0 | 36.0 | 6442.0 | 144.0 | - |
| comp21 | 107.0 | 28.0 | 6169.0 | 909.0 | 443.0 | 112.0 | 107.0 | 3859.0 | 147.0 | - |

## Tier 2 Summary (6 representative instances, 180s time limit)

| instance | ref_best | csp_direct_ls | csp_period_mrv | dom_wdeg | tabu | lns | cpsat_1t | cpsat_8t | milp |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| comp01 | 5.0 | TIMEOUT | - | 174 (med 186.0) | 5 (med 5.0) | 5 (med 5.0) | 11 (med 11.0) | 5 (med 5.0) | 65 (med 65.0) |
| comp02 | 36.0 | 9510 (med 9510.0) | - | 356 (med 371.0) | 47 (med 56.0) | 43 (med 44.0) | 5125 (med 5125.0) | 70 (med 70.0) | TIMEOUT |
| comp04 | 35.0 | 5403 (med 5403.0) | - | 286 (med 289.0) | 37 (med 39.0) | 38 (med 39.0) | 4181 (med 4181.0) | 35 (med 35.0) | 4681 (med 4681.0) |
| comp05 | 300.0 | TIMEOUT | - | 720 (med 737.0) | 319 (med 327.0) | 300 (med 308.0) | 2568 (med 2568.0) | 406 (med 406.0) | TIMEOUT |
| comp07 | 14.0 | TIMEOUT | - | 499 (med 502.0) | 22 (med 22.0) | 26 (med 27.0) | 4889 (med 4889.0) | 67 (med 67.0) | TIMEOUT |
| comp11 | 0.0 | 1468 (med 1468.0) | - | 110 (med 119.0) | 0 (med 0.0) | 0 (med 0.0) | 42 (med 42.0) | 0 (med 0.0) | 28 (med 28.0) |

## Tight CSP Variants: MRV+Degree vs dom/wdeg (30s, stop-first)

| instance | solver | seed | status | oracle_feasible | nodes_or_iters | backtracks | restarts | wall_seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| comp05_tight_r5 | dom_wdeg | 0 | FEASIBLE | True | 2394 | 1230 | 1 | 0.0321 |
| comp05_tight_r5 | dom_wdeg | 1 | FEASIBLE | True | 2399 | 1234 | 1 | 0.0299 |
| comp05_tight_p5 | csp_period_mrv | 0 | UNSAT | False | 3568 | 1890 | 0 | 0.0253 |
| comp05_tight_r5 | dom_wdeg | 2 | FEASIBLE | True | 2416 | 1240 | 1 | 0.0408 |
| comp07_tight_r18 | csp_period_mrv | 0 | FEASIBLE | True | 486 | 8 | 0 | 0.0279 |
| comp07_tight_r18 | dom_wdeg | 0 | FEASIBLE | True | 524 | 13 | 0 | 0.0321 |
| comp10_tight_r15 | csp_period_mrv | 0 | FEASIBLE | True | 414 | 3 | 0 | 0.0248 |
| comp07_tight_r18 | dom_wdeg | 2 | FEASIBLE | True | 524 | 13 | 0 | 0.0334 |
| comp10_tight_r15 | dom_wdeg | 0 | FEASIBLE | True | 399 | 1 | 0 | 0.0358 |
| comp07_tight_r18 | dom_wdeg | 1 | FEASIBLE | True | 524 | 13 | 0 | 0.0393 |
| comp11_tight_r4 | csp_period_mrv | 0 | FEASIBLE | True | 194 | 2 | 0 | 0.0209 |
| comp10_tight_r15 | dom_wdeg | 1 | FEASIBLE | True | 399 | 1 | 0 | 0.0316 |
| comp11_tight_r4 | dom_wdeg | 2 | FEASIBLE | True | 186 | 1 | 0 | 0.0181 |
| comp11_tight_r4 | dom_wdeg | 0 | FEASIBLE | True | 186 | 1 | 0 | 0.0266 |
| comp11_tight_r4 | dom_wdeg | 1 | FEASIBLE | True | 186 | 1 | 0 | 0.0298 |
| comp10_tight_r15 | dom_wdeg | 2 | FEASIBLE | True | 399 | 1 | 0 | 0.0375 |
| comp12_tight_r7 | dom_wdeg | 1 | FEASIBLE | True | 241 | 3 | 0 | 0.0182 |
| comp12_tight_r7 | csp_period_mrv | 0 | FEASIBLE | True | 245 | 2 | 0 | 0.0183 |
| comp18_tight_r5 | csp_period_mrv | 0 | FEASIBLE | True | 145 | 0 | 0 | 0.0176 |
| comp18_tight_r5 | dom_wdeg | 0 | FEASIBLE | True | 146 | 0 | 0 | 0.0225 |
| comp12_tight_r7 | dom_wdeg | 0 | FEASIBLE | True | 241 | 3 | 0 | 0.0216 |
| comp12_tight_r7 | dom_wdeg | 2 | FEASIBLE | True | 241 | 3 | 0 | 0.0311 |
| comp18_tight_r5 | dom_wdeg | 1 | FEASIBLE | True | 146 | 0 | 0 | 0.0243 |
| comp18_tight_r5 | dom_wdeg | 2 | FEASIBLE | True | 146 | 0 | 0 | 0.0374 |
| comp05_tight_p5 | dom_wdeg | 2 | UNSAT | False | 364990 | 221098 | 62 | 0.8458 |
| comp05_tight_p5 | dom_wdeg | 1 | UNSAT | False | 359368 | 219053 | 62 | 0.8505 |
| comp05_tight_p5 | dom_wdeg | 0 | UNSAT | False | 364587 | 227243 | 62 | 0.9434 |
| comp05_tight_r5 | csp_period_mrv | 0 | TIMEOUT | False | 53162130 | 29267554 | 1 | 30.0245 |
| comp18_tight_r4 | csp_period_mrv | 0 | TIMEOUT | False | 72189620 | 41464177 | 1 | 30.0174 |
| comp18_tight_r4 | dom_wdeg | 1 | TIMEOUT | False | 70208302 | 36344777 | 5754 | 30.0187 |
| comp18_tight_r4 | dom_wdeg | 0 | TIMEOUT | False | 70919387 | 35035103 | 5507 | 30.0189 |
| comp18_tight_r4 | dom_wdeg | 2 | TIMEOUT | False | 65848486 | 37110586 | 5884 | 30.0197 |
