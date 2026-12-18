# CB-CTT (ITC-2007 / UD2) Benchmark Report

## Notes on Dataset Sourcing
- `comp01`–`comp10`, `comp12`–`comp14`, `comp16`–`comp21` were downloaded from `iolab-uniud/cb-ctt/instances/comp/`.
- `comp11`, `comp15`, and `toy` were absent from `cb-ctt/instances/comp/` and were fetched from `banbara/teaspoon/bench/` to complete the standard 21-instance ITC-2007 suite.
- Note from `instances_summary.csv`: `comp15` (`Ing0203-1`) and `comp03` (`Ing0304-1`) share identical dimension counts (`72 courses, 251 lectures, 16 rooms, 68 curricula, 382 unavail`).

## Tier 1 Summary (21 comp instances, 60s time limit)

| solver | label | runs | feasible_pct | optimal_pct | mean_best_cost | mean_median_cost | mean_norm_gap_pct | avg_rank | median_ttff_s | mean_wall_s | avg_room_cap | avg_min_days | avg_curr_comp | avg_room_stab |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| csp_direct_ls | CSP Direct + LS | 21 | 81.0 | 0.0 | 5772.65 | 5772.65 | 18738.52 | 11.19 | 0.0042 | 11.5 | 5004.1 | 480.6 | 161.4 | 126.6 |
| csp_period_mrv | CSP Period (MRV+Deg) | 21 | 95.2 | 0.0 | 789.5 | 789.5 | 3654.09 | 6.79 | 0.001 | 2.88 | 36.6 | 440.2 | 280.8 | 31.9 |
| dom_wdeg | dom/wdeg | 63 | 100.0 | 0.0 | 402.52 | 413.76 | 1307.59 | 4.9 | 0.002 | 60.02 | 19.6 | 188.6 | 173.6 | 30.6 |
| tabu | Tabu Search | 63 | 100.0 | 0.0 | 89.67 | 93.48 | 16.9 | 1.79 | 0.001 | 60.02 | 0.5 | 35.1 | 56.4 | 1.9 |
| lns | LNS (ALNS) | 63 | 100.0 | 0.0 | 85.71 | 89.81 | 14.61 | 1.6 | 0.0009 | 60.02 | 0.2 | 33.3 | 52.3 | 4.6 |
| cpsat_1t | CP-SAT (1 thread) | 21 | 100.0 | 0.0 | 4193.1 | 4193.1 | 9596.33 | 8.14 | 9.8294 | 61.31 | 3472.1 | 184.0 | 447.0 | 90.0 |
| cpsat_8t | CP-SAT (8 threads) | 21 | 100.0 | 19.0 | 140.62 | 140.62 | 127.5 | 2.62 | 3.9372 | 53.69 | 0.5 | 48.6 | 87.3 | 4.2 |
| milp | MILP (SCIP) | 21 | 38.1 | 0.0 | 2127.25 | 2127.25 | 4931.29 | 15.48 | - | 60.39 | 1632.0 | 238.8 | 157.2 | 99.2 |
| current_feasibility | Ours: core MRV+degree+FC | 21 | 81.0 | 0.0 | 5870.35 | 5870.35 | 19917.5 | 13.36 | 0.0039 | 11.45 | 5088.8 | 491.5 | 162.5 | 127.6 |
| current_with_local_improvement | Ours: core + local improvement | 21 | 81.0 | 0.0 | 5772.65 | 5772.65 | 18738.52 | 11.19 | 0.0042 | 11.5 | 5004.1 | 480.6 | 161.4 | 126.6 |
| current_feasibility_baseline | Ours: plain backtracking | 21 | 9.5 | 0.0 | 1266.5 | 1266.5 | 74949.29 | 20.02 | 0.0007 | 54.3 | 910.5 | 297.5 | 44.0 | 14.5 |
| current_bnb_empty_previous | Ours: branch and bound | 21 | 81.0 | 0.0 | 6078.76 | 6078.76 | 20751.11 | 14.93 | 0.0498 | 60.02 | 5293.6 | 490.0 | 167.8 | 127.4 |
| csp_mrv_fc | Ours: MRV+FC (comparison module) | 21 | 81.0 | 0.0 | 5870.35 | 5870.35 | 19917.5 | 13.36 | 0.0042 | 11.45 | 5088.8 | 491.5 | 162.5 | 127.6 |
| csp_mrv_fc_lcv | Ours: MRV+FC+LCV | 21 | 85.7 | 0.0 | 6376.56 | 6376.56 | 21313.1 | 13.86 | 0.0214 | 8.61 | 5372.6 | 290.8 | 582.3 | 130.8 |
| csp_mac | Ours: MAC (AC-3) | 21 | 81.0 | 0.0 | 5870.35 | 5870.35 | 19917.5 | 13.36 | 0.9115 | 12.31 | 5088.8 | 491.5 | 162.5 | 127.6 |
| csp_mac_lcv | Ours: MAC+LCV | 21 | 85.7 | 0.0 | 6376.56 | 6376.56 | 21313.1 | 13.86 | 0.9216 | 9.48 | 5372.6 | 290.8 | 582.3 | 130.8 |
| generate_and_test | Ours: generate and test | 21 | 0.0 | 0.0 | - | - | - | 21.17 | - | 60.04 | - | - | - | - |
| bfs | Ours: BFS | 21 | 0.0 | 0.0 | - | - | - | 21.17 | - | 0.69 | - | - | - | - |
| dfs | Ours: DFS | 21 | 9.5 | 0.0 | 1266.5 | 1266.5 | 74949.29 | 20.02 | 0.0031 | 54.31 | 910.5 | 297.5 | 44.0 | 14.5 |
| ucs | Ours: UCS | 21 | 0.0 | 0.0 | - | - | - | 21.17 | - | 0.71 | - | - | - | - |
| astar_informed | Ours: A* | 21 | 0.0 | 0.0 | - | - | - | 21.17 | - | 7.04 | - | - | - | - |
| greedy_informed | Ours: Greedy best-first | 21 | 0.0 | 0.0 | - | - | - | 21.17 | - | 7.25 | - | - | - | - |
| hill_climbing | Ours: hill climbing | 63 | 14.3 | 0.0 | 92.0 | 108.33 | 1502.86 | 18.74 | 52.2013 | 60.02 | 25.4 | 25.6 | 44.4 | 17.4 |
| simulated_annealing | Ours: simulated annealing | 63 | 34.9 | 0.0 | 1528.78 | 1584.0 | 8775.85 | 14.98 | 0.2005 | 2.63 | 1022.8 | 75.9 | 264.8 | 115.3 |
| local_beam | Ours: local beam | 63 | 0.0 | 0.0 | - | - | - | 21.17 | - | 60.02 | - | - | - | - |
| genetic_algorithm | Ours: genetic algorithm | 63 | 0.0 | 0.0 | - | - | - | 21.17 | - | 11.75 | - | - | - | - |
| min_conflicts | Ours: min-conflicts | 63 | 52.4 | 0.0 | 250.14 | 267.89 | 712.44 | 9.67 | 1.2443 | 60.03 | 35.1 | 36.1 | 106.8 | 28.9 |

## Tier 1 Pairwise Wilcoxon Signed-Rank Test (n=21)

| solver_a | solver_b | wins_a | wins_b | ties | wilcoxon_stat | p_value | significant_0.05 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| csp_direct_ls | csp_period_mrv | 0 | 20 | 1 | 0.0 | 8.8e-05 | True |
| csp_direct_ls | dom_wdeg | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_direct_ls | tabu | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_direct_ls | lns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_direct_ls | cpsat_1t | 4 | 17 | 0 | 10.0 | 0.000245 | True |
| csp_direct_ls | cpsat_8t | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_direct_ls | milp | 10 | 8 | 3 | 62.0 | 0.306046 | False |
| csp_direct_ls | current_feasibility | 17 | 0 | 4 | 0.0 | 0.000291 | True |
| csp_direct_ls | current_with_local_improvement | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_direct_ls | current_feasibility_baseline | 16 | 1 | 4 | 2.0 | 0.00042 | True |
| csp_direct_ls | current_bnb_empty_previous | 15 | 2 | 4 | 18.0 | 0.005605 | True |
| csp_direct_ls | csp_mrv_fc | 17 | 0 | 4 | 0.0 | 0.000291 | True |
| csp_direct_ls | csp_mrv_fc_lcv | 13 | 5 | 3 | 43.0 | 0.064154 | False |
| csp_direct_ls | csp_mac | 17 | 0 | 4 | 0.0 | 0.000291 | True |
| csp_direct_ls | csp_mac_lcv | 13 | 5 | 3 | 43.0 | 0.064154 | False |
| csp_direct_ls | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | bfs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | dfs | 16 | 1 | 4 | 2.0 | 0.00042 | True |
| csp_direct_ls | ucs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | astar_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | hill_climbing | 15 | 3 | 3 | 24.0 | 0.007392 | True |
| csp_direct_ls | simulated_annealing | 9 | 9 | 3 | 78.0 | 0.74392 | False |
| csp_direct_ls | local_beam | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | min_conflicts | 6 | 14 | 1 | 40.0 | 0.015231 | True |
| csp_period_mrv | dom_wdeg | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_period_mrv | tabu | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_period_mrv | lns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_period_mrv | cpsat_1t | 17 | 4 | 0 | 20.0 | 0.000901 | True |
| csp_period_mrv | cpsat_8t | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_period_mrv | milp | 16 | 4 | 1 | 10.0 | 0.00039 | True |
| csp_period_mrv | current_feasibility | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | current_with_local_improvement | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | current_feasibility_baseline | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | current_bnb_empty_previous | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | csp_mrv_fc | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | csp_mrv_fc_lcv | 20 | 1 | 0 | 2.0 | 8e-05 | True |
| csp_period_mrv | csp_mac | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | csp_mac_lcv | 20 | 1 | 0 | 2.0 | 8e-05 | True |
| csp_period_mrv | generate_and_test | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | bfs | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | dfs | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | ucs | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | astar_informed | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | greedy_informed | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | hill_climbing | 17 | 3 | 1 | 6.0 | 0.000219 | True |
| csp_period_mrv | simulated_annealing | 19 | 1 | 1 | 1.0 | 0.000103 | True |
| csp_period_mrv | local_beam | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | genetic_algorithm | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | min_conflicts | 6 | 14 | 1 | 105.0 | 1.0 | False |
| dom_wdeg | tabu | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | lns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | cpsat_1t | 20 | 1 | 0 | 1.0 | 6.9e-05 | True |
| dom_wdeg | cpsat_8t | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | milp | 19 | 2 | 0 | 3.0 | 9.2e-05 | True |
| dom_wdeg | current_feasibility | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | current_with_local_improvement | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | current_feasibility_baseline | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | current_bnb_empty_previous | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | csp_mrv_fc | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | csp_mrv_fc_lcv | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | csp_mac | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | csp_mac_lcv | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | generate_and_test | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | bfs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | dfs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | ucs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | astar_informed | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | greedy_informed | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | hill_climbing | 18 | 3 | 0 | 6.0 | 0.000141 | True |
| dom_wdeg | simulated_annealing | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | local_beam | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | genetic_algorithm | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | min_conflicts | 8 | 13 | 0 | 91.0 | 0.394421 | False |
| tabu | lns | 6 | 10 | 5 | 44.5 | 0.224074 | False |
| tabu | cpsat_1t | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | cpsat_8t | 16 | 3 | 2 | 7.0 | 0.000395 | True |
| tabu | milp | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | current_feasibility | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | current_with_local_improvement | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | current_feasibility_baseline | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | current_bnb_empty_previous | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | csp_mrv_fc | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | csp_mrv_fc_lcv | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | csp_mac | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | csp_mac_lcv | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | generate_and_test | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | bfs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | dfs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | ucs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | astar_informed | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | greedy_informed | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | hill_climbing | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | simulated_annealing | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | local_beam | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | genetic_algorithm | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | min_conflicts | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | cpsat_1t | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | cpsat_8t | 16 | 3 | 2 | 9.0 | 0.000538 | True |
| lns | milp | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | current_feasibility | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | current_with_local_improvement | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | current_feasibility_baseline | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | current_bnb_empty_previous | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | csp_mrv_fc | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | csp_mrv_fc_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | csp_mac | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | csp_mac_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | generate_and_test | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | bfs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | dfs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | ucs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | astar_informed | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | greedy_informed | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | hill_climbing | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | simulated_annealing | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | local_beam | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | genetic_algorithm | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| lns | min_conflicts | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | cpsat_8t | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| cpsat_1t | milp | 17 | 4 | 0 | 29.0 | 0.002638 | True |
| cpsat_1t | current_feasibility | 18 | 3 | 0 | 9.0 | 0.000214 | True |
| cpsat_1t | current_with_local_improvement | 17 | 4 | 0 | 10.0 | 0.000245 | True |
| cpsat_1t | current_feasibility_baseline | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | current_bnb_empty_previous | 19 | 2 | 0 | 5.0 | 0.000122 | True |
| cpsat_1t | csp_mrv_fc | 18 | 3 | 0 | 9.0 | 0.000214 | True |
| cpsat_1t | csp_mrv_fc_lcv | 19 | 2 | 0 | 3.0 | 9.2e-05 | True |
| cpsat_1t | csp_mac | 18 | 3 | 0 | 9.0 | 0.000214 | True |
| cpsat_1t | csp_mac_lcv | 19 | 2 | 0 | 3.0 | 9.2e-05 | True |
| cpsat_1t | generate_and_test | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | bfs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | dfs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | ucs | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | astar_informed | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | greedy_informed | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | hill_climbing | 18 | 3 | 0 | 6.0 | 0.000141 | True |
| cpsat_1t | simulated_annealing | 15 | 6 | 0 | 52.0 | 0.027295 | True |
| cpsat_1t | local_beam | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | genetic_algorithm | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| cpsat_1t | min_conflicts | 7 | 14 | 0 | 81.0 | 0.230439 | False |
| cpsat_8t | milp | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | current_feasibility | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | current_with_local_improvement | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | current_feasibility_baseline | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | current_bnb_empty_previous | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | csp_mrv_fc | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | csp_mrv_fc_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | csp_mac | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | csp_mac_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | generate_and_test | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | bfs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | dfs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | ucs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | astar_informed | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | greedy_informed | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | hill_climbing | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | simulated_annealing | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | local_beam | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | genetic_algorithm | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| cpsat_8t | min_conflicts | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| milp | current_feasibility | 8 | 10 | 3 | 60.0 | 0.266712 | False |
| milp | current_with_local_improvement | 8 | 10 | 3 | 62.0 | 0.306046 | False |
| milp | current_feasibility_baseline | 7 | 1 | 13 | 1.0 | 0.01729 | True |
| milp | current_bnb_empty_previous | 8 | 10 | 3 | 57.0 | 0.214483 | False |
| milp | csp_mrv_fc | 8 | 10 | 3 | 60.0 | 0.266712 | False |
| milp | csp_mrv_fc_lcv | 8 | 11 | 2 | 67.0 | 0.259787 | False |
| milp | csp_mac | 8 | 10 | 3 | 60.0 | 0.266712 | False |
| milp | csp_mac_lcv | 8 | 11 | 2 | 67.0 | 0.259787 | False |
| milp | generate_and_test | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | bfs | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | dfs | 7 | 1 | 13 | 1.0 | 0.01729 | True |
| milp | ucs | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | astar_informed | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | greedy_informed | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | hill_climbing | 7 | 1 | 13 | 3.0 | 0.035692 | True |
| milp | simulated_annealing | 4 | 5 | 12 | 13.0 | 0.260393 | False |
| milp | local_beam | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | genetic_algorithm | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | min_conflicts | 1 | 13 | 7 | 2.0 | 0.001523 | True |
| current_feasibility | current_with_local_improvement | 0 | 17 | 4 | 0.0 | 0.000291 | True |
| current_feasibility | current_feasibility_baseline | 15 | 2 | 4 | 3.0 | 0.000502 | True |
| current_feasibility | current_bnb_empty_previous | 15 | 2 | 4 | 22.0 | 0.009872 | True |
| current_feasibility | csp_mrv_fc | 0 | 0 | 21 | 0.0 | 1.0 | False |
| current_feasibility | csp_mrv_fc_lcv | 13 | 5 | 3 | 54.0 | 0.170064 | False |
| current_feasibility | csp_mac | 0 | 0 | 21 | 0.0 | 1.0 | False |
| current_feasibility | csp_mac_lcv | 13 | 5 | 3 | 54.0 | 0.170064 | False |
| current_feasibility | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | bfs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | dfs | 15 | 2 | 4 | 3.0 | 0.000502 | True |
| current_feasibility | ucs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | astar_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | hill_climbing | 15 | 3 | 3 | 23.0 | 0.006484 | True |
| current_feasibility | simulated_annealing | 9 | 9 | 3 | 74.0 | 0.61645 | False |
| current_feasibility | local_beam | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | min_conflicts | 6 | 14 | 1 | 42.0 | 0.018665 | True |
| current_with_local_improvement | current_feasibility_baseline | 16 | 1 | 4 | 2.0 | 0.00042 | True |
| current_with_local_improvement | current_bnb_empty_previous | 15 | 2 | 4 | 18.0 | 0.005605 | True |
| current_with_local_improvement | csp_mrv_fc | 17 | 0 | 4 | 0.0 | 0.000291 | True |
| current_with_local_improvement | csp_mrv_fc_lcv | 13 | 5 | 3 | 43.0 | 0.064154 | False |
| current_with_local_improvement | csp_mac | 17 | 0 | 4 | 0.0 | 0.000291 | True |
| current_with_local_improvement | csp_mac_lcv | 13 | 5 | 3 | 43.0 | 0.064154 | False |
| current_with_local_improvement | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_with_local_improvement | bfs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_with_local_improvement | dfs | 16 | 1 | 4 | 2.0 | 0.00042 | True |
| current_with_local_improvement | ucs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_with_local_improvement | astar_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_with_local_improvement | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_with_local_improvement | hill_climbing | 15 | 3 | 3 | 24.0 | 0.007392 | True |
| current_with_local_improvement | simulated_annealing | 9 | 9 | 3 | 78.0 | 0.74392 | False |
| current_with_local_improvement | local_beam | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_with_local_improvement | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_with_local_improvement | min_conflicts | 6 | 14 | 1 | 40.0 | 0.015231 | True |
| current_feasibility_baseline | current_bnb_empty_previous | 2 | 15 | 4 | 3.0 | 0.000502 | True |
| current_feasibility_baseline | csp_mrv_fc | 2 | 15 | 4 | 3.0 | 0.000502 | True |
| current_feasibility_baseline | csp_mrv_fc_lcv | 2 | 16 | 3 | 3.0 | 0.000326 | True |
| current_feasibility_baseline | csp_mac | 2 | 15 | 4 | 3.0 | 0.000502 | True |
| current_feasibility_baseline | csp_mac_lcv | 2 | 16 | 3 | 3.0 | 0.000326 | True |
| current_feasibility_baseline | generate_and_test | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | bfs | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | dfs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| current_feasibility_baseline | ucs | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | astar_informed | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | greedy_informed | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | hill_climbing | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| current_feasibility_baseline | simulated_annealing | 0 | 9 | 12 | 0.0 | 0.007686 | True |
| current_feasibility_baseline | local_beam | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | genetic_algorithm | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | min_conflicts | 0 | 14 | 7 | 0.0 | 0.000982 | True |
| current_bnb_empty_previous | csp_mrv_fc | 2 | 15 | 4 | 22.0 | 0.009872 | True |
| current_bnb_empty_previous | csp_mrv_fc_lcv | 8 | 10 | 3 | 83.0 | 0.913291 | False |
| current_bnb_empty_previous | csp_mac | 2 | 15 | 4 | 22.0 | 0.009872 | True |
| current_bnb_empty_previous | csp_mac_lcv | 8 | 10 | 3 | 83.0 | 0.913291 | False |
| current_bnb_empty_previous | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_bnb_empty_previous | bfs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_bnb_empty_previous | dfs | 15 | 2 | 4 | 3.0 | 0.000502 | True |
| current_bnb_empty_previous | ucs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_bnb_empty_previous | astar_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_bnb_empty_previous | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_bnb_empty_previous | hill_climbing | 15 | 3 | 3 | 23.0 | 0.006484 | True |
| current_bnb_empty_previous | simulated_annealing | 9 | 9 | 3 | 67.0 | 0.420371 | False |
| current_bnb_empty_previous | local_beam | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_bnb_empty_previous | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_bnb_empty_previous | min_conflicts | 6 | 14 | 1 | 44.0 | 0.022757 | True |
| csp_mrv_fc | csp_mrv_fc_lcv | 13 | 5 | 3 | 54.0 | 0.170064 | False |
| csp_mrv_fc | csp_mac | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc | csp_mac_lcv | 13 | 5 | 3 | 54.0 | 0.170064 | False |
| csp_mrv_fc | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | bfs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | dfs | 15 | 2 | 4 | 3.0 | 0.000502 | True |
| csp_mrv_fc | ucs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | astar_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | hill_climbing | 15 | 3 | 3 | 23.0 | 0.006484 | True |
| csp_mrv_fc | simulated_annealing | 9 | 9 | 3 | 74.0 | 0.61645 | False |
| csp_mrv_fc | local_beam | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | min_conflicts | 6 | 14 | 1 | 42.0 | 0.018665 | True |
| csp_mrv_fc_lcv | csp_mac | 5 | 13 | 3 | 54.0 | 0.170064 | False |
| csp_mrv_fc_lcv | csp_mac_lcv | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | generate_and_test | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mrv_fc_lcv | bfs | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mrv_fc_lcv | dfs | 16 | 2 | 3 | 3.0 | 0.000326 | True |
| csp_mrv_fc_lcv | ucs | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mrv_fc_lcv | astar_informed | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mrv_fc_lcv | greedy_informed | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mrv_fc_lcv | hill_climbing | 16 | 3 | 2 | 25.0 | 0.004844 | True |
| csp_mrv_fc_lcv | simulated_annealing | 10 | 9 | 2 | 85.0 | 0.687344 | False |
| csp_mrv_fc_lcv | local_beam | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mrv_fc_lcv | genetic_algorithm | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mrv_fc_lcv | min_conflicts | 7 | 14 | 0 | 44.0 | 0.012942 | True |
| csp_mac | csp_mac_lcv | 13 | 5 | 3 | 54.0 | 0.170064 | False |
| csp_mac | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mac | bfs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mac | dfs | 15 | 2 | 4 | 3.0 | 0.000502 | True |
| csp_mac | ucs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mac | astar_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mac | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mac | hill_climbing | 15 | 3 | 3 | 23.0 | 0.006484 | True |
| csp_mac | simulated_annealing | 9 | 9 | 3 | 74.0 | 0.61645 | False |
| csp_mac | local_beam | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mac | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mac | min_conflicts | 6 | 14 | 1 | 42.0 | 0.018665 | True |
| csp_mac_lcv | generate_and_test | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mac_lcv | bfs | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mac_lcv | dfs | 16 | 2 | 3 | 3.0 | 0.000326 | True |
| csp_mac_lcv | ucs | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mac_lcv | astar_informed | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mac_lcv | greedy_informed | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mac_lcv | hill_climbing | 16 | 3 | 2 | 25.0 | 0.004844 | True |
| csp_mac_lcv | simulated_annealing | 10 | 9 | 2 | 85.0 | 0.687344 | False |
| csp_mac_lcv | local_beam | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mac_lcv | genetic_algorithm | 18 | 0 | 3 | 0.0 | 0.000196 | True |
| csp_mac_lcv | min_conflicts | 7 | 14 | 0 | 44.0 | 0.012942 | True |
| generate_and_test | bfs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | dfs | 0 | 2 | 19 | 0.0 | 0.179712 | False |
| generate_and_test | ucs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | astar_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | hill_climbing | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| generate_and_test | simulated_annealing | 0 | 9 | 12 | 0.0 | 0.007686 | True |
| generate_and_test | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | min_conflicts | 0 | 14 | 7 | 0.0 | 0.000982 | True |
| bfs | dfs | 0 | 2 | 19 | 0.0 | 0.179712 | False |
| bfs | ucs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | astar_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | hill_climbing | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| bfs | simulated_annealing | 0 | 9 | 12 | 0.0 | 0.007686 | True |
| bfs | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | min_conflicts | 0 | 14 | 7 | 0.0 | 0.000982 | True |
| dfs | ucs | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | astar_informed | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | greedy_informed | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | hill_climbing | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| dfs | simulated_annealing | 0 | 9 | 12 | 0.0 | 0.007686 | True |
| dfs | local_beam | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | genetic_algorithm | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | min_conflicts | 0 | 14 | 7 | 0.0 | 0.000982 | True |
| ucs | astar_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| ucs | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| ucs | hill_climbing | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| ucs | simulated_annealing | 0 | 9 | 12 | 0.0 | 0.007686 | True |
| ucs | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| ucs | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| ucs | min_conflicts | 0 | 14 | 7 | 0.0 | 0.000982 | True |
| astar_informed | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| astar_informed | hill_climbing | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| astar_informed | simulated_annealing | 0 | 9 | 12 | 0.0 | 0.007686 | True |
| astar_informed | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| astar_informed | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| astar_informed | min_conflicts | 0 | 14 | 7 | 0.0 | 0.000982 | True |
| greedy_informed | hill_climbing | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| greedy_informed | simulated_annealing | 0 | 9 | 12 | 0.0 | 0.007686 | True |
| greedy_informed | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| greedy_informed | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| greedy_informed | min_conflicts | 0 | 14 | 7 | 0.0 | 0.000982 | True |
| hill_climbing | simulated_annealing | 3 | 6 | 12 | 6.0 | 0.050612 | False |
| hill_climbing | local_beam | 3 | 0 | 18 | 0.0 | 0.108809 | False |
| hill_climbing | genetic_algorithm | 3 | 0 | 18 | 0.0 | 0.108809 | False |
| hill_climbing | min_conflicts | 1 | 13 | 7 | 3.0 | 0.001887 | True |
| simulated_annealing | local_beam | 9 | 0 | 12 | 0.0 | 0.007686 | True |
| simulated_annealing | genetic_algorithm | 9 | 0 | 12 | 0.0 | 0.007686 | True |
| simulated_annealing | min_conflicts | 1 | 14 | 6 | 4.0 | 0.00147 | True |
| local_beam | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| local_beam | min_conflicts | 0 | 14 | 7 | 0.0 | 0.000982 | True |
| genetic_algorithm | min_conflicts | 0 | 14 | 7 | 0.0 | 0.000982 | True |

## Tier 1 Per-Instance Best Costs

| instance | ref_best | dual_lb | csp_direct_ls__best | csp_period_mrv__best | dom_wdeg__best | tabu__best | lns__best | cpsat_1t__best | cpsat_8t__best | milp__best | current_feasibility__best | current_with_local_improvement__best | current_feasibility_baseline__best | current_bnb_empty_previous__best | csp_mrv_fc__best | csp_mrv_fc_lcv__best | csp_mac__best | csp_mac_lcv__best | generate_and_test__best | bfs__best | dfs__best | ucs__best | astar_informed__best | greedy_informed__best | hill_climbing__best | simulated_annealing__best | local_beam__best | genetic_algorithm__best | min_conflicts__best |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| comp01 | 5.0 | 5.0 | - | 342.0 | 174.0 | 5.0 | 5.0 | 170.0 | 5.0 | 70.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | 62.0 | 1022.0 | - | - | 23.0 |
| comp02 | 36.0 | 14.0 | 9510.0 | 698.0 | 369.0 | 55.0 | 48.0 | 6887.0 | 74.0 | - | 9863.0 | 9510.0 | - | 11168.0 | 9863.0 | 10244.0 | 9863.0 | 10244.0 | - | - | - | - | - | - | - | - | - | - | - |
| comp03 | 66.0 | 32.0 | 7298.0 | 742.0 | 372.0 | 85.0 | 89.0 | 3567.0 | 121.0 | - | 7417.0 | 7298.0 | - | 7680.0 | 7417.0 | 7439.0 | 7417.0 | 7439.0 | - | - | - | - | - | - | - | - | - | - | - |
| comp04 | 35.0 | 35.0 | 5403.0 | 755.0 | 296.0 | 39.0 | 38.0 | 4675.0 | 35.0 | 4681.0 | 5423.0 | 5403.0 | - | 5440.0 | 5423.0 | 5356.0 | 5423.0 | 5356.0 | - | - | - | - | - | - | - | 1966.0 | - | - | 125.0 |
| comp05 | 303.0 | 107.0 | - | - | 734.0 | 344.0 | 308.0 | 4494.0 | 443.0 | - | - | - | - | - | - | 9865.0 | - | 9865.0 | - | - | - | - | - | - | - | - | - | - | - |
| comp06 | 40.0 | 18.0 | 7154.0 | 1112.0 | 451.0 | 71.0 | 57.0 | 7692.0 | 122.0 | - | 7346.0 | 7154.0 | - | 7424.0 | 7346.0 | 7553.0 | 7346.0 | 7553.0 | - | - | - | - | - | - | - | - | - | - | 276.0 |
| comp07 | 14.0 | 6.0 | - | 1108.0 | 502.0 | 31.0 | 34.0 | 4932.0 | 177.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | 954.0 |
| comp08 | 37.0 | 37.0 | 5023.0 | 672.0 | 310.0 | 44.0 | 53.0 | 3843.0 | 37.0 | 4685.0 | 5055.0 | 5023.0 | - | 5238.0 | 5055.0 | 5646.0 | 5055.0 | 5646.0 | - | - | - | - | - | - | - | 2281.0 | - | - | 136.0 |
| comp09 | 108.0 | 60.0 | 5165.0 | 709.0 | 362.0 | 108.0 | 116.0 | 3748.0 | 125.0 | 603.0 | 5182.0 | 5165.0 | - | 5100.0 | 5182.0 | 5398.0 | 5182.0 | 5398.0 | - | - | - | - | - | - | - | 1403.0 | - | - | 226.0 |
| comp10 | 33.0 | 4.0 | 5683.0 | 894.0 | 406.0 | 33.0 | 34.0 | 5705.0 | 98.0 | - | 5762.0 | 5683.0 | - | 6178.0 | 5762.0 | 7023.0 | 5762.0 | 7023.0 | - | - | - | - | - | - | - | - | - | - | - |
| comp11 | 0.0 | 0.0 | 1468.0 | 379.0 | 116.0 | 0.0 | 0.0 | 221.0 | 0.0 | 35.0 | 1642.0 | 1468.0 | 1485.0 | 1702.0 | 1642.0 | 1980.0 | 1642.0 | 1980.0 | - | - | 1485.0 | - | - | - | 34.0 | 431.0 | - | - | 1.0 |
| comp12 | 367.0 | 70.0 | 3254.0 | 1187.0 | 783.0 | 393.0 | 367.0 | 3789.0 | 469.0 | - | 3475.0 | 3254.0 | - | 3504.0 | 3475.0 | 4108.0 | 3475.0 | 4108.0 | - | - | - | - | - | - | - | 2417.0 | - | - | - |
| comp13 | 74.0 | 58.0 | 6575.0 | 727.0 | 345.0 | 77.0 | 74.0 | 4926.0 | 107.0 | 5267.0 | 6593.0 | 6575.0 | - | 6772.0 | 6593.0 | 7867.0 | 6593.0 | 7867.0 | - | - | - | - | - | - | - | 2397.0 | - | - | 155.0 |
| comp14 | 58.0 | 50.0 | 4775.0 | 711.0 | 380.0 | 61.0 | 58.0 | 3084.0 | 82.0 | 574.0 | 4803.0 | 4775.0 | - | 5295.0 | 4803.0 | 5148.0 | 4803.0 | 5148.0 | - | - | - | - | - | - | - | 1451.0 | - | - | 185.0 |
| comp15 | 85.0 | 32.0 | 7298.0 | 742.0 | 372.0 | 85.0 | 85.0 | 3567.0 | 162.0 | - | 7417.0 | 7298.0 | - | 7680.0 | 7417.0 | 7439.0 | 7417.0 | 7439.0 | - | - | - | - | - | - | - | - | - | - | - |
| comp16 | 52.0 | 16.0 | - | 943.0 | 407.0 | 55.0 | 52.0 | 5495.0 | 79.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | 208.0 |
| comp17 | 88.0 | 52.0 | 5873.0 | 817.0 | 455.0 | 93.0 | 88.0 | 6221.0 | 132.0 | - | 5982.0 | 5873.0 | - | 6394.0 | 5982.0 | 5992.0 | 5982.0 | 5992.0 | - | - | - | - | - | - | - | - | - | - | 214.0 |
| comp18 | 69.0 | 24.0 | 1400.0 | 445.0 | 234.0 | 76.0 | 69.0 | 261.0 | 102.0 | 1103.0 | 1495.0 | 1400.0 | 1048.0 | 1527.0 | 1495.0 | 1273.0 | 1495.0 | 1273.0 | - | - | 1048.0 | - | - | - | 180.0 | 391.0 | - | - | 152.0 |
| comp19 | 68.0 | 56.0 | 6939.0 | 615.0 | 363.0 | 68.0 | 70.0 | 4334.0 | 78.0 | - | 6987.0 | 6939.0 | - | 7460.0 | 6987.0 | 6392.0 | 6987.0 | 6392.0 | - | - | - | - | - | - | - | - | - | - | - |
| comp20 | 47.0 | 2.0 | 9148.0 | 1283.0 | 579.0 | 48.0 | 47.0 | 6516.0 | 277.0 | - | 9168.0 | 9148.0 | - | 9454.0 | 9168.0 | 8562.0 | 9168.0 | 8562.0 | - | - | - | - | - | - | - | - | - | - | 562.0 |
| comp21 | 108.0 | 22.0 | 6169.0 | 909.0 | 443.0 | 112.0 | 108.0 | 3928.0 | 228.0 | - | 6186.0 | 6169.0 | - | 5323.0 | 6186.0 | 7493.0 | 6186.0 | 7493.0 | - | - | - | - | - | - | - | - | - | - | 285.0 |

## Tier 2 Summary (6 representative instances, 180s time limit)

| instance | ref_best | csp_direct_ls | csp_period_mrv | dom_wdeg | tabu | lns | cpsat_1t | cpsat_8t | milp | current_feasibility | current_with_local_improvement | current_feasibility_baseline | current_bnb_empty_previous | csp_mrv_fc | csp_mrv_fc_lcv | csp_mac | csp_mac_lcv | generate_and_test | bfs | dfs | ucs | astar_informed | greedy_informed | hill_climbing | simulated_annealing | local_beam | genetic_algorithm | min_conflicts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| comp01 | 5.0 | TIMEOUT | - | 174 (med 186.0) | 5 (med 5.0) | 5 (med 5.0) | 13 (med 13.0) | 5 (med 5.0) | 65 (med 65.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | 43 (med 80.0) | 1022 (med 1066.0) | 864 (med 864.0) | TIMEOUT | 23 (med 29.0) |
| comp02 | 36.0 | 9510 (med 9510.0) | - | 356 (med 371.0) | 47 (med 59.0) | 47 (med 49.0) | 5138 (med 5138.0) | 73 (med 73.0) | TIMEOUT | 9863 (med 9863.0) | 9510 (med 9510.0) | TIMEOUT | 11168 (med 11168.0) | 9863 (med 9863.0) | 10244 (med 10244.0) | 9863 (med 9863.0) | 10244 (med 10244.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT |
| comp04 | 35.0 | 5403 (med 5403.0) | - | 286 (med 291.0) | 37 (med 39.0) | 39 (med 40.0) | 4129 (med 4129.0) | 35 (med 35.0) | 4681 (med 4681.0) | 5423 (med 5423.0) | 5403 (med 5403.0) | TIMEOUT | 5371 (med 5371.0) | 5423 (med 5423.0) | 5356 (med 5356.0) | 5423 (med 5423.0) | 5356 (med 5356.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | 1966 (med 2040.0) | TIMEOUT | TIMEOUT | 122 (med 131.0) |
| comp05 | 303.0 | TIMEOUT | - | 720 (med 737.0) | 319 (med 327.0) | 303 (med 303.0) | 2698 (med 2698.0) | 401 (med 401.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | 9865 (med 9865.0) | TIMEOUT | 9865 (med 9865.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT |
| comp07 | 14.0 | TIMEOUT | - | 499 (med 502.0) | 22 (med 22.0) | 29 (med 33.0) | 4932 (med 4932.0) | 70 (med 70.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | 430 (med 518.0) |
| comp11 | 0.0 | 1468 (med 1468.0) | - | 110 (med 119.0) | 0 (med 0.0) | 0 (med 0.0) | 42 (med 42.0) | 0 (med 0.0) | 28 (med 28.0) | 1642 (med 1642.0) | 1468 (med 1468.0) | 1485 (med 1485.0) | 1702 (med 1702.0) | 1642 (med 1642.0) | 1980 (med 1980.0) | 1642 (med 1642.0) | 1980 (med 1980.0) | TIMEOUT | TIMEOUT | 1485 (med 1485.0) | TIMEOUT | TIMEOUT | TIMEOUT | 20 (med 22.0) | 431 (med 457.0) | 899 (med 1005.5) | TIMEOUT | 1 (med 2.0) |

## Tight CSP Variants: MRV+Degree vs dom/wdeg (30s, stop-first)

| instance | solver | seed | status | oracle_feasible | nodes_or_iters | backtracks | restarts | wall_seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| comp05_tight_r5 | dom_wdeg | 0 | FEASIBLE | True | 2394 | 1230 | 1 | 0.025 |
| comp05_tight_r5 | dom_wdeg | 1 | FEASIBLE | True | 2399 | 1234 | 1 | 0.0287 |
| comp05_tight_p5 | csp_period_mrv | 0 | UNSAT | False | 3568 | 1890 | 0 | 0.0209 |
| comp05_tight_r5 | dom_wdeg | 2 | FEASIBLE | True | 2416 | 1240 | 1 | 0.0304 |
| comp07_tight_r18 | csp_period_mrv | 0 | FEASIBLE | True | 486 | 8 | 0 | 0.0192 |
| comp07_tight_r18 | dom_wdeg | 1 | FEASIBLE | True | 524 | 13 | 0 | 0.0216 |
| comp07_tight_r18 | dom_wdeg | 0 | FEASIBLE | True | 524 | 13 | 0 | 0.0175 |
| comp07_tight_r18 | dom_wdeg | 2 | FEASIBLE | True | 524 | 13 | 0 | 0.021 |
| comp10_tight_r15 | dom_wdeg | 0 | FEASIBLE | True | 399 | 1 | 0 | 0.019 |
| comp10_tight_r15 | csp_period_mrv | 0 | FEASIBLE | True | 414 | 3 | 0 | 0.0268 |
| comp11_tight_r4 | csp_period_mrv | 0 | FEASIBLE | True | 194 | 2 | 0 | 0.0184 |
| comp10_tight_r15 | dom_wdeg | 1 | FEASIBLE | True | 399 | 1 | 0 | 0.0205 |
| comp11_tight_r4 | dom_wdeg | 0 | FEASIBLE | True | 186 | 1 | 0 | 0.0168 |
| comp10_tight_r15 | dom_wdeg | 2 | FEASIBLE | True | 399 | 1 | 0 | 0.0224 |
| comp11_tight_r4 | dom_wdeg | 1 | FEASIBLE | True | 186 | 1 | 0 | 0.0178 |
| comp11_tight_r4 | dom_wdeg | 2 | FEASIBLE | True | 186 | 1 | 0 | 0.0173 |
| comp12_tight_r7 | csp_period_mrv | 0 | FEASIBLE | True | 245 | 2 | 0 | 0.0168 |
| comp12_tight_r7 | dom_wdeg | 1 | FEASIBLE | True | 241 | 3 | 0 | 0.0195 |
| comp12_tight_r7 | dom_wdeg | 0 | FEASIBLE | True | 241 | 3 | 0 | 0.0197 |
| comp12_tight_r7 | dom_wdeg | 2 | FEASIBLE | True | 241 | 3 | 0 | 0.0207 |
| comp18_tight_r5 | csp_period_mrv | 0 | FEASIBLE | True | 145 | 0 | 0 | 0.0216 |
| comp18_tight_r5 | dom_wdeg | 1 | FEASIBLE | True | 146 | 0 | 0 | 0.0185 |
| comp18_tight_r5 | dom_wdeg | 0 | FEASIBLE | True | 146 | 0 | 0 | 0.0202 |
| comp18_tight_r5 | dom_wdeg | 2 | FEASIBLE | True | 146 | 0 | 0 | 0.0251 |
| comp05_tight_r5 | bfs | 0 | MEMORY | False | 0 | 0 | 0 | 0.8773 |
| comp05_tight_p5 | dom_wdeg | 2 | UNSAT | False | 364990 | 221098 | 62 | 1.1055 |
| comp05_tight_p5 | dom_wdeg | 1 | UNSAT | False | 359368 | 219053 | 62 | 1.1879 |
| comp05_tight_p5 | dom_wdeg | 0 | UNSAT | False | 364587 | 227243 | 62 | 1.4438 |
| comp05_tight_r5 | ucs | 0 | MEMORY | False | 0 | 0 | 0 | 0.8717 |
| comp05_tight_r5 | astar_informed | 0 | MEMORY | False | 0 | 0 | 0 | 5.3275 |
| comp05_tight_r5 | greedy_informed | 0 | MEMORY | False | 0 | 0 | 0 | 5.3694 |
| comp05_tight_r5 | csp_period_mrv | 0 | TIMEOUT | False | 41853424 | 23069080 | 1 | 30.0293 |
| comp18_tight_r4 | csp_period_mrv | 0 | TIMEOUT | False | 53484909 | 30706924 | 1 | 30.0168 |
| comp18_tight_r4 | dom_wdeg | 0 | TIMEOUT | False | 51706286 | 25699455 | 4095 | 30.0219 |
| comp18_tight_r4 | dom_wdeg | 2 | TIMEOUT | False | 47846534 | 26729740 | 4095 | 30.0177 |
| comp18_tight_r4 | dom_wdeg | 1 | TIMEOUT | False | 48071204 | 24926179 | 4094 | 30.0194 |
| comp05_tight_r5 | generate_and_test | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0396 |
| comp05_tight_r5 | dfs | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0262 |
| comp05_tight_r5 | current_feasibility_baseline | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0238 |
| comp05_tight_r5 | current_feasibility | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0566 |
| comp05_tight_r5 | current_with_local_improvement | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0197 |
| comp05_tight_r5 | simulated_annealing | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 2.0675 |
| comp05_tight_r5 | simulated_annealing | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 1.9184 |
| comp05_tight_r5 | simulated_annealing | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 1.752 |
| comp05_tight_r5 | csp_mrv_fc | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.017 |
| comp05_tight_r5 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0165 |
| comp05_tight_r5 | csp_mac | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.019 |
| comp05_tight_r5 | current_bnb_empty_previous | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.017 |
| comp05_tight_r5 | csp_mac_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0189 |
| comp05_tight_r5 | hill_climbing | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0271 |
| comp05_tight_r5 | hill_climbing | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.017 |
| comp05_tight_r5 | hill_climbing | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.029 |
| comp05_tight_r5 | local_beam | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0192 |
| comp05_tight_p5 | bfs | 0 | MEMORY | False | 0 | 0 | 0 | 0.744 |
| comp05_tight_r5 | genetic_algorithm | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 9.9046 |
| comp05_tight_r5 | local_beam | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0224 |
| comp05_tight_r5 | genetic_algorithm | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 10.5096 |
| comp05_tight_r5 | genetic_algorithm | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 10.5415 |
| comp05_tight_p5 | ucs | 0 | MEMORY | False | 0 | 0 | 0 | 0.7897 |
| comp05_tight_p5 | astar_informed | 0 | MEMORY | False | 0 | 0 | 0 | 4.8787 |
| comp05_tight_p5 | greedy_informed | 0 | MEMORY | False | 0 | 0 | 0 | 4.9589 |
| comp05_tight_r5 | local_beam | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.031 |
| comp05_tight_r5 | min_conflicts | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.037 |
| comp05_tight_r5 | min_conflicts | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0216 |
| comp05_tight_r5 | min_conflicts | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0436 |
| comp05_tight_p5 | generate_and_test | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0283 |
| comp05_tight_p5 | dfs | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0281 |
| comp05_tight_p5 | current_feasibility_baseline | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0187 |
| comp05_tight_p5 | current_feasibility | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0204 |
| comp05_tight_p5 | simulated_annealing | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 1.8179 |
| comp05_tight_p5 | simulated_annealing | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 1.8447 |
| comp05_tight_p5 | current_with_local_improvement | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0242 |
| comp05_tight_p5 | csp_mrv_fc | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0202 |
| comp05_tight_p5 | simulated_annealing | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 1.8134 |
| comp05_tight_p5 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0194 |
| comp05_tight_p5 | csp_mac | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0172 |
| comp05_tight_p5 | csp_mac_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0138 |
| comp05_tight_p5 | current_bnb_empty_previous | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0182 |
| comp05_tight_p5 | hill_climbing | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0221 |
| comp05_tight_p5 | hill_climbing | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0217 |
| comp05_tight_p5 | genetic_algorithm | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 9.781 |
| comp05_tight_p5 | genetic_algorithm | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 9.7065 |
| comp05_tight_p5 | genetic_algorithm | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 9.8412 |
| comp07_tight_r18 | bfs | 0 | MEMORY | False | 0 | 0 | 0 | 0.72 |
| comp05_tight_p5 | hill_climbing | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0207 |
| comp07_tight_r18 | ucs | 0 | MEMORY | False | 0 | 0 | 0 | 0.6725 |
| comp05_tight_p5 | local_beam | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0279 |
| comp05_tight_p5 | local_beam | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0221 |
| comp05_tight_p5 | local_beam | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0258 |
| comp07_tight_r18 | astar_informed | 0 | MEMORY | False | 0 | 0 | 0 | 9.8677 |
| comp07_tight_r18 | greedy_informed | 0 | MEMORY | False | 0 | 0 | 0 | 10.5331 |
| comp05_tight_p5 | min_conflicts | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0194 |
| comp05_tight_p5 | min_conflicts | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0233 |
| comp05_tight_p5 | min_conflicts | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0274 |
| comp07_tight_r18 | generate_and_test | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0318 |
| comp07_tight_r18 | dfs | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.019 |
| comp07_tight_r18 | current_feasibility_baseline | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0191 |
| comp07_tight_r18 | current_feasibility | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0221 |
| comp07_tight_r18 | current_with_local_improvement | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0237 |
| comp07_tight_r18 | simulated_annealing | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 4.3505 |
| comp07_tight_r18 | csp_mrv_fc | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0177 |
| comp07_tight_r18 | simulated_annealing | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 4.5093 |
| comp07_tight_r18 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0282 |
| comp07_tight_r18 | simulated_annealing | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 4.3834 |
| comp07_tight_r18 | csp_mac | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0206 |
| comp07_tight_r18 | csp_mac_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.02 |
| comp07_tight_r18 | current_bnb_empty_previous | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0204 |
| comp07_tight_r18 | hill_climbing | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0471 |
| comp07_tight_r18 | hill_climbing | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.023 |
| comp07_tight_r18 | genetic_algorithm | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 17.7202 |
| comp07_tight_r18 | min_conflicts | 2 | FEASIBLE | True | 0 | 0 | 0 | 3.9076 |
| comp10_tight_r15 | bfs | 0 | MEMORY | False | 0 | 0 | 0 | 0.5969 |
| comp07_tight_r18 | hill_climbing | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0293 |
| comp10_tight_r15 | ucs | 0 | MEMORY | False | 0 | 0 | 0 | 0.713 |
| comp07_tight_r18 | genetic_algorithm | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 18.2054 |
| comp07_tight_r18 | genetic_algorithm | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 18.4817 |
| comp07_tight_r18 | local_beam | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0167 |
| comp07_tight_r18 | local_beam | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0329 |
| comp07_tight_r18 | local_beam | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0292 |
| comp10_tight_r15 | astar_informed | 0 | MEMORY | False | 0 | 0 | 0 | 9.9296 |
| comp10_tight_r15 | greedy_informed | 0 | MEMORY | False | 0 | 0 | 0 | 10.165 |
| comp07_tight_r18 | min_conflicts | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0323 |
| comp07_tight_r18 | min_conflicts | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.063 |
| comp10_tight_r15 | generate_and_test | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0706 |
| comp10_tight_r15 | dfs | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.026 |
| comp10_tight_r15 | current_feasibility_baseline | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0173 |
| comp10_tight_r15 | current_feasibility | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0222 |
| comp10_tight_r15 | current_with_local_improvement | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0174 |
| comp10_tight_r15 | csp_mrv_fc | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0234 |
| comp10_tight_r15 | simulated_annealing | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 3.6695 |
| comp10_tight_r15 | simulated_annealing | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 3.5184 |
| comp10_tight_r15 | simulated_annealing | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 3.5822 |
| comp10_tight_r15 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0217 |
| comp10_tight_r15 | csp_mac | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0257 |
| comp10_tight_r15 | csp_mac_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0222 |
| comp10_tight_r15 | current_bnb_empty_previous | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.017 |
| comp10_tight_r15 | genetic_algorithm | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 15.2634 |
| comp10_tight_r15 | hill_climbing | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0281 |
| comp10_tight_r15 | genetic_algorithm | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 15.0602 |
| comp10_tight_r15 | hill_climbing | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0281 |
| comp11_tight_r4 | bfs | 0 | MEMORY | False | 0 | 0 | 0 | 0.7273 |
| comp11_tight_r4 | dfs | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0213 |
| comp11_tight_r4 | ucs | 0 | MEMORY | False | 0 | 0 | 0 | 0.7811 |
| comp11_tight_r4 | astar_informed | 0 | MEMORY | False | 0 | 0 | 0 | 3.2542 |
| comp10_tight_r15 | hill_climbing | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0294 |
| comp11_tight_r4 | current_feasibility_baseline | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0182 |
| comp11_tight_r4 | current_feasibility | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0203 |
| comp11_tight_r4 | current_with_local_improvement | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0181 |
| comp11_tight_r4 | csp_mrv_fc | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0192 |
| comp11_tight_r4 | csp_mrv_fc_lcv | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0242 |
| comp11_tight_r4 | csp_mac | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.1988 |
| comp11_tight_r4 | csp_mac_lcv | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.1727 |
| comp11_tight_r4 | current_bnb_empty_previous | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.029 |
| comp11_tight_r4 | greedy_informed | 0 | MEMORY | False | 0 | 0 | 0 | 3.6862 |
| comp10_tight_r15 | local_beam | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0165 |
| comp10_tight_r15 | local_beam | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0189 |
| comp11_tight_r4 | simulated_annealing | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0555 |
| comp10_tight_r15 | genetic_algorithm | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 15.0255 |
| comp11_tight_r4 | simulated_annealing | 1 | FEASIBLE | True | 0 | 0 | 0 | 0.1236 |
| comp11_tight_r4 | simulated_annealing | 2 | FEASIBLE | True | 0 | 0 | 0 | 0.0706 |
| comp10_tight_r15 | local_beam | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0222 |
| comp10_tight_r15 | min_conflicts | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0492 |
| comp10_tight_r15 | min_conflicts | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0305 |
| comp10_tight_r15 | min_conflicts | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0603 |
| comp11_tight_r4 | generate_and_test | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0298 |
| comp11_tight_r4 | genetic_algorithm | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 4.7226 |
| comp11_tight_r4 | min_conflicts | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.1323 |
| comp11_tight_r4 | min_conflicts | 1 | FEASIBLE | True | 0 | 0 | 0 | 0.1333 |
| comp11_tight_r4 | min_conflicts | 2 | FEASIBLE | True | 0 | 0 | 0 | 0.1601 |
| comp12_tight_r7 | bfs | 0 | MEMORY | False | 0 | 0 | 0 | 0.6488 |
| comp11_tight_r4 | genetic_algorithm | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 4.6248 |
| comp12_tight_r7 | ucs | 0 | MEMORY | False | 0 | 0 | 0 | 0.6812 |
| comp11_tight_r4 | genetic_algorithm | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 4.8137 |
| comp11_tight_r4 | hill_climbing | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.022 |
| comp12_tight_r7 | astar_informed | 0 | MEMORY | False | 0 | 0 | 0 | 6.0326 |
| comp11_tight_r4 | hill_climbing | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0257 |
| comp12_tight_r7 | greedy_informed | 0 | MEMORY | False | 0 | 0 | 0 | 6.2006 |
| comp11_tight_r4 | hill_climbing | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0177 |
| comp12_tight_r7 | csp_mrv_fc_lcv | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0209 |
| comp11_tight_r4 | local_beam | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0246 |
| comp11_tight_r4 | local_beam | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0196 |
| comp12_tight_r7 | current_bnb_empty_previous | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0848 |
| comp12_tight_r7 | csp_mac_lcv | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.4342 |
| comp11_tight_r4 | local_beam | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0184 |
| comp12_tight_r7 | generate_and_test | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0394 |
| comp12_tight_r7 | dfs | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0299 |
| comp12_tight_r7 | simulated_annealing | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 2.646 |
| comp12_tight_r7 | simulated_annealing | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 2.7679 |
| comp12_tight_r7 | simulated_annealing | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 2.6691 |
| comp12_tight_r7 | current_feasibility_baseline | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0157 |
| comp12_tight_r7 | current_feasibility | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0195 |
| comp12_tight_r7 | current_with_local_improvement | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0177 |
| comp12_tight_r7 | csp_mrv_fc | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0201 |
| comp12_tight_r7 | csp_mac | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0221 |
| comp12_tight_r7 | hill_climbing | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0167 |
| comp12_tight_r7 | hill_climbing | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0274 |
| comp12_tight_r7 | hill_climbing | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0229 |
| comp12_tight_r7 | genetic_algorithm | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 12.8782 |
| comp12_tight_r7 | genetic_algorithm | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 13.8754 |
| comp18_tight_r5 | bfs | 0 | MEMORY | False | 0 | 0 | 0 | 0.7494 |
| comp12_tight_r7 | genetic_algorithm | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 13.9021 |
| comp18_tight_r5 | ucs | 0 | MEMORY | False | 0 | 0 | 0 | 0.8188 |
| comp18_tight_r5 | astar_informed | 0 | MEMORY | False | 0 | 0 | 0 | 4.1559 |
| comp18_tight_r5 | greedy_informed | 0 | MEMORY | False | 0 | 0 | 0 | 4.1612 |
| comp12_tight_r7 | local_beam | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0297 |
| comp12_tight_r7 | local_beam | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0167 |
| comp12_tight_r7 | local_beam | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0187 |
| comp12_tight_r7 | min_conflicts | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0338 |
| comp12_tight_r7 | min_conflicts | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.021 |
| comp12_tight_r7 | min_conflicts | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0244 |
| comp18_tight_r5 | current_bnb_empty_previous | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.0231 |
| comp18_tight_r5 | generate_and_test | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0234 |
| comp18_tight_r5 | dfs | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.028 |
| comp18_tight_r5 | current_feasibility_baseline | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.019 |
| comp18_tight_r5 | simulated_annealing | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.1954 |
| comp18_tight_r5 | simulated_annealing | 1 | FEASIBLE | True | 0 | 0 | 0 | 0.1272 |
| comp18_tight_r5 | current_feasibility | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0176 |
| comp18_tight_r5 | simulated_annealing | 2 | FEASIBLE | True | 0 | 0 | 0 | 0.1375 |
| comp18_tight_r5 | hill_climbing | 0 | FEASIBLE | True | 0 | 0 | 0 | 17.5152 |
| comp18_tight_r5 | current_with_local_improvement | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0223 |
| comp18_tight_r5 | hill_climbing | 1 | FEASIBLE | True | 0 | 0 | 0 | 23.655 |
| comp18_tight_r5 | csp_mrv_fc | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0178 |
| comp18_tight_r5 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0248 |
| comp18_tight_r5 | min_conflicts | 0 | FEASIBLE | True | 0 | 0 | 0 | 0.1319 |
| comp18_tight_r5 | min_conflicts | 1 | FEASIBLE | True | 0 | 0 | 0 | 0.1136 |
| comp18_tight_r5 | min_conflicts | 2 | FEASIBLE | True | 0 | 0 | 0 | 0.1219 |
| comp18_tight_r5 | csp_mac | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.026 |
| comp18_tight_r5 | genetic_algorithm | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 6.195 |
| comp18_tight_r5 | csp_mac_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0184 |
| comp18_tight_r4 | bfs | 0 | MEMORY | False | 0 | 0 | 0 | 0.758 |
| comp18_tight_r4 | ucs | 0 | MEMORY | False | 0 | 0 | 0 | 0.7229 |
| comp18_tight_r5 | genetic_algorithm | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 6.4829 |
| comp18_tight_r5 | genetic_algorithm | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 6.3874 |
| comp18_tight_r5 | hill_climbing | 2 | FEASIBLE | True | 0 | 0 | 0 | 20.3526 |
| comp18_tight_r4 | astar_informed | 0 | MEMORY | False | 0 | 0 | 0 | 3.9906 |
| comp18_tight_r4 | greedy_informed | 0 | MEMORY | False | 0 | 0 | 0 | 4.2632 |
| comp18_tight_r5 | local_beam | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0225 |
| comp18_tight_r5 | local_beam | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0197 |
| comp18_tight_r5 | local_beam | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.026 |
| comp18_tight_r4 | generate_and_test | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0315 |
| comp18_tight_r4 | dfs | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0253 |
| comp18_tight_r4 | current_feasibility_baseline | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0187 |
| comp18_tight_r4 | current_feasibility | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0229 |
| comp18_tight_r4 | current_with_local_improvement | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.017 |
| comp18_tight_r4 | simulated_annealing | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 1.2449 |
| comp18_tight_r4 | simulated_annealing | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 1.1319 |
| comp18_tight_r4 | simulated_annealing | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 1.1211 |
| comp18_tight_r4 | csp_mrv_fc | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0175 |
| comp18_tight_r4 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0174 |
| comp18_tight_r4 | genetic_algorithm | 0 | NO_SOLUTION | False | 0 | 0 | 0 | 6.1615 |
| comp18_tight_r4 | csp_mac | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0165 |
| comp18_tight_r4 | csp_mac_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0178 |
| comp18_tight_r4 | genetic_algorithm | 1 | NO_SOLUTION | False | 0 | 0 | 0 | 6.0998 |
| comp18_tight_r4 | current_bnb_empty_previous | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0179 |
| comp18_tight_r4 | genetic_algorithm | 2 | NO_SOLUTION | False | 0 | 0 | 0 | 6.0788 |
| comp18_tight_r4 | hill_climbing | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0212 |
| comp18_tight_r4 | hill_climbing | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0161 |
| comp18_tight_r4 | hill_climbing | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0235 |
| comp18_tight_r4 | local_beam | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0178 |
| comp18_tight_r4 | local_beam | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0189 |
| comp18_tight_r4 | local_beam | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0192 |
| comp18_tight_r4 | min_conflicts | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.0236 |
| comp18_tight_r4 | min_conflicts | 1 | TIMEOUT | False | 0 | 0 | 0 | 30.0271 |
| comp18_tight_r4 | min_conflicts | 2 | TIMEOUT | False | 0 | 0 | 0 | 30.0204 |
