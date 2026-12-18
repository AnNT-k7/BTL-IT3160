# CB-CTT (ITC-2007 / UD2) Benchmark Report

## Notes on Dataset Sourcing
- `comp01`–`comp10`, `comp12`–`comp14`, `comp16`–`comp21` were downloaded from `iolab-uniud/cb-ctt/instances/comp/`.
- `comp11`, `comp15`, and `toy` were absent from `cb-ctt/instances/comp/` and were fetched from `banbara/teaspoon/bench/` to complete the standard 21-instance ITC-2007 suite.
- Note from `instances_summary.csv`: `comp15` (`Ing0203-1`) and `comp03` (`Ing0304-1`) share identical dimension counts (`72 courses, 251 lectures, 16 rooms, 68 curricula, 382 unavail`).

## Tier 1 Summary (21 comp instances, 60s time limit)

| solver | label | runs | feasible_pct | optimal_pct | mean_best_cost | mean_median_cost | mean_norm_gap_pct | avg_rank | median_ttff_s | mean_wall_s | avg_room_cap | avg_min_days | avg_curr_comp | avg_room_stab |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| csp_direct_ls | CSP Direct + LS | 21 | 81.0 | 0.0 | 5772.65 | 5772.65 | 16367.34 | 8.76 | 4.6801 | 20.54 | 5004.1 | 480.6 | 161.4 | 126.6 |
| csp_period_mrv | CSP Period (MRV+Deg) | 21 | 95.2 | 0.0 | 787.45 | 787.45 | 3336.01 | 5.74 | 0.045 | 3.28 | 36.5 | 440.2 | 280.8 | 29.9 |
| dom_wdeg | dom/wdeg | 63 | 100.0 | 0.0 | 446.24 | 460.95 | 1400.62 | 4.1 | 0.1488 | 60.38 | 23.3 | 211.7 | 193.0 | 32.2 |
| tabu | Tabu Search | 63 | 100.0 | 0.0 | 131.29 | 142.33 | 62.73 | 2.0 | 0.0512 | 60.39 | 0.5 | 60.6 | 75.9 | 5.4 |
| alns | ALNS (adaptive LNS) | 63 | 100.0 | 0.0 | 143.52 | 155.76 | 79.89 | 2.57 | 0.0589 | 60.56 | 0.9 | 42.1 | 95.2 | 18.0 |
| lns | LNS (plain) | 63 | 100.0 | 0.0 | 123.76 | 133.14 | 52.25 | 1.43 | 0.0228 | 60.19 | 0.4 | 49.9 | 76.4 | 7.2 |
| milp | MILP (SCIP) | 21 | 38.1 | 0.0 | 2131.88 | 2131.88 | 4247.4 | 13.12 | - | 60.85 | 1632.0 | 238.8 | 159.2 | 101.9 |
| current_feasibility | Ours: core MRV+degree+FC | 21 | 81.0 | 0.0 | 5870.35 | 5870.35 | 17524.97 | 10.83 | 7.1625 | 18.32 | 5088.8 | 491.5 | 162.5 | 127.6 |
| current_with_local_improvement | Ours: core + local improvement | 21 | 81.0 | 0.0 | 5803.76 | 5803.76 | 16416.74 | 9.48 | 9.0188 | 57.6 | 5029.1 | 487.4 | 160.7 | 126.6 |
| current_feasibility_baseline | Ours: plain backtracking | 21 | 9.5 | 0.0 | 1266.5 | 1266.5 | 74714.22 | 17.1 | 0.7348 | 54.47 | 910.5 | 297.5 | 44.0 | 14.5 |
| current_bnb_empty_previous | Ours: branch and bound | 21 | 4.8 | 0.0 | 1527.0 | 1527.0 | 1398.04 | 17.83 | 28.9542 | 60.14 | 1090.0 | 355.0 | 64.0 | 18.0 |
| csp_mrv_fc | Ours: MRV+FC (comparison module) | 21 | 81.0 | 0.0 | 5870.35 | 5870.35 | 17524.97 | 10.83 | 11.9473 | 20.93 | 5088.8 | 491.5 | 162.5 | 127.6 |
| csp_mrv_fc_lcv | Ours: MRV+FC+LCV | 21 | 0.0 | 0.0 | - | - | - | 18.12 | - | 60.11 | - | - | - | - |
| csp_mac | Ours: MAC (AC-3) | 21 | 0.0 | 0.0 | - | - | - | 18.12 | - | 60.11 | - | - | - | - |
| csp_mac_lcv | Ours: MAC+LCV | 21 | 0.0 | 0.0 | - | - | - | 18.12 | - | 60.11 | - | - | - | - |
| generate_and_test | Ours: generate and test | 21 | 0.0 | 0.0 | - | - | - | 18.12 | - | 60.16 | - | - | - | - |
| bfs | Ours: BFS | 21 | 0.0 | 0.0 | - | - | - | 18.12 | - | 14.07 | - | - | - | - |
| dfs | Ours: DFS | 21 | 9.5 | 0.0 | 1266.5 | 1266.5 | 74714.22 | 17.1 | 1.032 | 54.49 | 910.5 | 297.5 | 44.0 | 14.5 |
| ucs | Ours: UCS | 21 | 0.0 | 0.0 | - | - | - | 18.12 | - | 10.99 | - | - | - | - |
| astar_informed | Ours: A* | 21 | 0.0 | 0.0 | - | - | - | 18.12 | - | 60.14 | - | - | - | - |
| greedy_informed | Ours: Greedy best-first | 21 | 0.0 | 0.0 | - | - | - | 18.12 | - | 60.13 | - | - | - | - |
| hill_climbing | Ours: hill climbing | 63 | 0.0 | 0.0 | - | - | - | 18.12 | - | 60.1 | - | - | - | - |
| simulated_annealing | Ours: simulated annealing | 63 | 20.6 | 0.0 | 1256.67 | 1334.0 | 11608.8 | 14.45 | 17.3879 | 60.11 | 774.1 | 48.8 | 184.0 | 84.7 |
| local_beam | Ours: local beam | 63 | 0.0 | 0.0 | - | - | - | 18.12 | - | 60.1 | - | - | - | - |
| genetic_algorithm | Ours: genetic algorithm | 63 | 0.0 | 0.0 | - | - | - | 18.12 | - | 60.1 | - | - | - | - |
| min_conflicts | Ours: min-conflicts | 63 | 14.3 | 0.0 | 679.67 | 734.0 | 26770.92 | 16.36 | 14.9289 | 60.44 | 594.1 | 32.2 | 92.2 | 40.4 |

## Tier 1 Pairwise Wilcoxon Signed-Rank Test (n=21)

| solver_a | solver_b | wins_a | wins_b | ties | wilcoxon_stat | p_value | significant_0.05 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| csp_direct_ls | csp_period_mrv | 0 | 20 | 1 | 0.0 | 8.8e-05 | True |
| csp_direct_ls | dom_wdeg | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_direct_ls | tabu | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_direct_ls | alns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_direct_ls | lns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_direct_ls | milp | 10 | 8 | 3 | 62.0 | 0.306046 | False |
| csp_direct_ls | current_feasibility | 17 | 0 | 4 | 0.0 | 0.000291 | True |
| csp_direct_ls | current_with_local_improvement | 15 | 0 | 6 | 0.0 | 0.000648 | True |
| csp_direct_ls | current_feasibility_baseline | 16 | 1 | 4 | 2.0 | 0.00042 | True |
| csp_direct_ls | current_bnb_empty_previous | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | csp_mrv_fc | 17 | 0 | 4 | 0.0 | 0.000291 | True |
| csp_direct_ls | csp_mrv_fc_lcv | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | csp_mac | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | csp_mac_lcv | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | bfs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | dfs | 16 | 1 | 4 | 2.0 | 0.00042 | True |
| csp_direct_ls | ucs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | astar_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | hill_climbing | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | simulated_annealing | 12 | 6 | 3 | 42.0 | 0.058137 | False |
| csp_direct_ls | local_beam | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_direct_ls | min_conflicts | 15 | 3 | 3 | 21.0 | 0.004964 | True |
| csp_period_mrv | dom_wdeg | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_period_mrv | tabu | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_period_mrv | alns | 0 | 21 | 0 | 0.0 | 5.9e-05 | True |
| csp_period_mrv | lns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| csp_period_mrv | milp | 16 | 4 | 1 | 10.0 | 0.00039 | True |
| csp_period_mrv | current_feasibility | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | current_with_local_improvement | 20 | 0 | 1 | 0.0 | 8.9e-05 | True |
| csp_period_mrv | current_feasibility_baseline | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | current_bnb_empty_previous | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | csp_mrv_fc | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | csp_mrv_fc_lcv | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | csp_mac | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | csp_mac_lcv | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | generate_and_test | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | bfs | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | dfs | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | ucs | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | astar_informed | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | greedy_informed | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | hill_climbing | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | simulated_annealing | 19 | 1 | 1 | 1.0 | 0.000103 | True |
| csp_period_mrv | local_beam | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | genetic_algorithm | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| csp_period_mrv | min_conflicts | 20 | 0 | 1 | 0.0 | 8.8e-05 | True |
| dom_wdeg | tabu | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | alns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | lns | 0 | 21 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | milp | 19 | 2 | 0 | 3.0 | 5e-06 | True |
| dom_wdeg | current_feasibility | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | current_with_local_improvement | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| dom_wdeg | current_feasibility_baseline | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | current_bnb_empty_previous | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | csp_mrv_fc | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | csp_mrv_fc_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | csp_mac | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | csp_mac_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | generate_and_test | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | bfs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | dfs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | ucs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | astar_informed | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | greedy_informed | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | hill_climbing | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | simulated_annealing | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | local_beam | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | genetic_algorithm | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| dom_wdeg | min_conflicts | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| tabu | alns | 16 | 4 | 1 | 25.5 | 0.002983 | True |
| tabu | lns | 3 | 15 | 3 | 31.0 | 0.017621 | True |
| tabu | milp | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | current_feasibility | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| tabu | current_with_local_improvement | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| tabu | current_feasibility_baseline | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | current_bnb_empty_previous | 21 | 0 | 0 | 0.0 | 5.9e-05 | True |
| tabu | csp_mrv_fc | 21 | 0 | 0 | 0.0 | 1e-06 | True |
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
| alns | lns | 4 | 16 | 1 | 28.5 | 0.004284 | True |
| alns | milp | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | current_feasibility | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | current_with_local_improvement | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | current_feasibility_baseline | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | current_bnb_empty_previous | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | csp_mrv_fc | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | csp_mrv_fc_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | csp_mac | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | csp_mac_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | generate_and_test | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | bfs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | dfs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | ucs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | astar_informed | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | greedy_informed | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | hill_climbing | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | simulated_annealing | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | local_beam | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | genetic_algorithm | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| alns | min_conflicts | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | milp | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | current_feasibility | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | current_with_local_improvement | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | current_feasibility_baseline | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | current_bnb_empty_previous | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | csp_mrv_fc | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | csp_mrv_fc_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | csp_mac | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | csp_mac_lcv | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | generate_and_test | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | bfs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | dfs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | ucs | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | astar_informed | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | greedy_informed | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | hill_climbing | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | simulated_annealing | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | local_beam | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | genetic_algorithm | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| lns | min_conflicts | 21 | 0 | 0 | 0.0 | 1e-06 | True |
| milp | current_feasibility | 8 | 10 | 3 | 60.0 | 0.266712 | False |
| milp | current_with_local_improvement | 8 | 10 | 3 | 61.0 | 0.285979 | False |
| milp | current_feasibility_baseline | 7 | 1 | 13 | 1.0 | 0.01729 | True |
| milp | current_bnb_empty_previous | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | csp_mrv_fc | 8 | 10 | 3 | 60.0 | 0.266712 | False |
| milp | csp_mrv_fc_lcv | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | csp_mac | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | csp_mac_lcv | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | generate_and_test | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | bfs | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | dfs | 7 | 1 | 13 | 1.0 | 0.01729 | True |
| milp | ucs | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | astar_informed | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | greedy_informed | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | hill_climbing | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | simulated_annealing | 5 | 3 | 13 | 15.0 | 0.674424 | False |
| milp | local_beam | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | genetic_algorithm | 8 | 0 | 13 | 0.0 | 0.011719 | True |
| milp | min_conflicts | 7 | 1 | 13 | 2.0 | 0.025062 | True |
| current_feasibility | current_with_local_improvement | 0 | 17 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | current_feasibility_baseline | 15 | 2 | 4 | 3.0 | 0.000502 | True |
| current_feasibility | current_bnb_empty_previous | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | csp_mrv_fc | 0 | 0 | 21 | 0.0 | 1.0 | False |
| current_feasibility | csp_mrv_fc_lcv | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | csp_mac | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | csp_mac_lcv | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | bfs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | dfs | 15 | 2 | 4 | 3.0 | 0.000502 | True |
| current_feasibility | ucs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | astar_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | hill_climbing | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | simulated_annealing | 12 | 6 | 3 | 41.0 | 0.052596 | False |
| current_feasibility | local_beam | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_feasibility | min_conflicts | 15 | 3 | 3 | 22.0 | 0.005679 | True |
| current_with_local_improvement | current_feasibility_baseline | 16 | 1 | 4 | 2.0 | 0.000421 | True |
| current_with_local_improvement | current_bnb_empty_previous | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | csp_mrv_fc | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| current_with_local_improvement | csp_mrv_fc_lcv | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | csp_mac | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | csp_mac_lcv | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | bfs | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | dfs | 16 | 1 | 4 | 2.0 | 0.000421 | True |
| current_with_local_improvement | ucs | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | astar_informed | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | hill_climbing | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | simulated_annealing | 12 | 6 | 3 | 40.0 | 0.047531 | True |
| current_with_local_improvement | local_beam | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000293 | True |
| current_with_local_improvement | min_conflicts | 15 | 3 | 3 | 21.0 | 0.00497 | True |
| current_feasibility_baseline | current_bnb_empty_previous | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | csp_mrv_fc | 2 | 15 | 4 | 3.0 | 0.000502 | True |
| current_feasibility_baseline | csp_mrv_fc_lcv | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | csp_mac | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | csp_mac_lcv | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | generate_and_test | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | bfs | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | dfs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| current_feasibility_baseline | ucs | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | astar_informed | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | greedy_informed | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | hill_climbing | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| current_feasibility_baseline | local_beam | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | genetic_algorithm | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| current_feasibility_baseline | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| current_bnb_empty_previous | csp_mrv_fc | 0 | 17 | 4 | 0.0 | 0.000292 | True |
| current_bnb_empty_previous | csp_mrv_fc_lcv | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | csp_mac | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | csp_mac_lcv | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | generate_and_test | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | bfs | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | dfs | 0 | 2 | 19 | 0.0 | 0.179712 | False |
| current_bnb_empty_previous | ucs | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | astar_informed | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | greedy_informed | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | hill_climbing | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| current_bnb_empty_previous | local_beam | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | genetic_algorithm | 1 | 0 | 20 | 0.0 | 0.317311 | False |
| current_bnb_empty_previous | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| csp_mrv_fc | csp_mrv_fc_lcv | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | csp_mac | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | csp_mac_lcv | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | generate_and_test | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | bfs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | dfs | 15 | 2 | 4 | 3.0 | 0.000502 | True |
| csp_mrv_fc | ucs | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | astar_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | greedy_informed | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | hill_climbing | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | simulated_annealing | 12 | 6 | 3 | 41.0 | 0.052596 | False |
| csp_mrv_fc | local_beam | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | genetic_algorithm | 17 | 0 | 4 | 0.0 | 0.000292 | True |
| csp_mrv_fc | min_conflicts | 15 | 3 | 3 | 22.0 | 0.005679 | True |
| csp_mrv_fc_lcv | csp_mac | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | csp_mac_lcv | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | generate_and_test | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | bfs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | dfs | 0 | 2 | 19 | 0.0 | 0.179712 | False |
| csp_mrv_fc_lcv | ucs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | astar_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | hill_climbing | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| csp_mrv_fc_lcv | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mrv_fc_lcv | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| csp_mac | csp_mac_lcv | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac | generate_and_test | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac | bfs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac | dfs | 0 | 2 | 19 | 0.0 | 0.179712 | False |
| csp_mac | ucs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac | astar_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac | hill_climbing | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| csp_mac | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| csp_mac_lcv | generate_and_test | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac_lcv | bfs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac_lcv | dfs | 0 | 2 | 19 | 0.0 | 0.179712 | False |
| csp_mac_lcv | ucs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac_lcv | astar_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac_lcv | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac_lcv | hill_climbing | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac_lcv | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| csp_mac_lcv | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac_lcv | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| csp_mac_lcv | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| generate_and_test | bfs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | dfs | 0 | 2 | 19 | 0.0 | 0.179712 | False |
| generate_and_test | ucs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | astar_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | hill_climbing | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| generate_and_test | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| generate_and_test | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| bfs | dfs | 0 | 2 | 19 | 0.0 | 0.179712 | False |
| bfs | ucs | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | astar_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | hill_climbing | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| bfs | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| bfs | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| dfs | ucs | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | astar_informed | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | greedy_informed | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | hill_climbing | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| dfs | local_beam | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | genetic_algorithm | 2 | 0 | 19 | 0.0 | 0.179712 | False |
| dfs | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| ucs | astar_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| ucs | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| ucs | hill_climbing | 0 | 0 | 21 | 0.0 | 1.0 | False |
| ucs | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| ucs | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| ucs | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| ucs | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| astar_informed | greedy_informed | 0 | 0 | 21 | 0.0 | 1.0 | False |
| astar_informed | hill_climbing | 0 | 0 | 21 | 0.0 | 1.0 | False |
| astar_informed | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| astar_informed | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| astar_informed | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| astar_informed | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| greedy_informed | hill_climbing | 0 | 0 | 21 | 0.0 | 1.0 | False |
| greedy_informed | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| greedy_informed | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| greedy_informed | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| greedy_informed | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| hill_climbing | simulated_annealing | 0 | 6 | 15 | 0.0 | 0.027708 | True |
| hill_climbing | local_beam | 0 | 0 | 21 | 0.0 | 1.0 | False |
| hill_climbing | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| hill_climbing | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| simulated_annealing | local_beam | 6 | 0 | 15 | 0.0 | 0.027708 | True |
| simulated_annealing | genetic_algorithm | 6 | 0 | 15 | 0.0 | 0.027708 | True |
| simulated_annealing | min_conflicts | 5 | 1 | 15 | 1.0 | 0.046399 | True |
| local_beam | genetic_algorithm | 0 | 0 | 21 | 0.0 | 1.0 | False |
| local_beam | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |
| genetic_algorithm | min_conflicts | 0 | 3 | 18 | 0.0 | 0.108809 | False |

## Tier 1 Per-Instance Best Costs

| instance | ref_best | dual_lb | csp_direct_ls__best | csp_period_mrv__best | dom_wdeg__best | tabu__best | alns__best | lns__best | milp__best | current_feasibility__best | current_with_local_improvement__best | current_feasibility_baseline__best | current_bnb_empty_previous__best | csp_mrv_fc__best | csp_mrv_fc_lcv__best | csp_mac__best | csp_mac_lcv__best | generate_and_test__best | bfs__best | dfs__best | ucs__best | astar_informed__best | greedy_informed__best | hill_climbing__best | simulated_annealing__best | local_beam__best | genetic_algorithm__best | min_conflicts__best |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| comp01 | 5.0 | 4.000000000000007 | - | 340.0 | 204.0 | 6.0 | 6.0 | 6.0 | 92.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | 923.0 | - | - | 1002.0 |
| comp02 | 36.0 | 0.0 | 9510.0 | 708.0 | 397.0 | 115.0 | 114.0 | 118.0 | - | 9863.0 | 9671.0 | - | - | 9863.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp03 | 66.0 | 0.0 | 7298.0 | 744.0 | 408.0 | 114.0 | 128.0 | 129.0 | - | 7417.0 | 7350.0 | - | - | 7417.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp04 | 37.0 | 9.933333333333337 | 5403.0 | 752.0 | 316.0 | 80.0 | 73.0 | 61.0 | 4681.0 | 5423.0 | 5409.0 | - | - | 5423.0 | - | - | - | - | - | - | - | - | - | - | 1885.0 | - | - | - |
| comp05 | 305.0 | 0.0 | - | - | 829.0 | 392.0 | 404.0 | 434.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp06 | 40.0 | 0.0 | 7154.0 | 1119.0 | 525.0 | 108.0 | 125.0 | 100.0 | - | 7346.0 | 7164.0 | - | - | 7346.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp07 | 14.0 | 0.0 | - | 1100.0 | 549.0 | 93.0 | 112.0 | 90.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp08 | 56.0 | 0.0 | 5023.0 | 662.0 | 342.0 | 74.0 | 92.0 | 56.0 | 4685.0 | 5055.0 | 5027.0 | - | - | 5055.0 | - | - | - | - | - | - | - | - | - | - | 2088.0 | - | - | - |
| comp09 | 124.0 | 0.0 | 5165.0 | 706.0 | 384.0 | 158.0 | 177.0 | 124.0 | 603.0 | 5182.0 | 5175.0 | - | - | 5182.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp10 | 71.0 | 0.0 | 5683.0 | 880.0 | 436.0 | 92.0 | 103.0 | 71.0 | - | 5762.0 | 5760.0 | - | - | 5762.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp11 | 0.0 | 0.0 | 1468.0 | 380.0 | 149.0 | 0.0 | 0.0 | 0.0 | 50.0 | 1642.0 | 1468.0 | 1485.0 | - | 1642.0 | - | - | - | - | - | 1485.0 | - | - | - | - | 437.0 | - | - | 634.0 |
| comp12 | 408.0 | 0.0 | 3254.0 | 1181.0 | 872.0 | 438.0 | 452.0 | 408.0 | - | 3475.0 | 3286.0 | - | - | 3475.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp13 | 97.0 | 0.0 | 6575.0 | 722.0 | 367.0 | 104.0 | 127.0 | 97.0 | 5267.0 | 6593.0 | 6590.0 | - | - | 6593.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp14 | 88.0 | 0.0 | 4775.0 | 713.0 | 411.0 | 94.0 | 98.0 | 88.0 | 574.0 | 4803.0 | 4798.0 | - | - | 4803.0 | - | - | - | - | - | - | - | - | - | - | 1808.0 | - | - | - |
| comp15 | 123.0 | 0.0 | 7298.0 | 744.0 | 408.0 | 123.0 | 150.0 | 125.0 | - | 7417.0 | 7355.0 | - | - | 7417.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp16 | 90.0 | 0.0 | - | 937.0 | 435.0 | 99.0 | 103.0 | 90.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp17 | 140.0 | 0.0 | 5873.0 | 818.0 | 501.0 | 144.0 | 152.0 | 140.0 | - | 5982.0 | 5894.0 | - | - | 5982.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp18 | 101.0 | 2.25 | 1400.0 | 446.0 | 262.0 | 125.0 | 101.0 | 106.0 | 1103.0 | 1495.0 | 1400.0 | 1048.0 | 1527.0 | 1495.0 | - | - | - | - | - | 1048.0 | - | - | - | - | 399.0 | - | - | 403.0 |
| comp19 | 101.0 | 0.0 | 6939.0 | 612.0 | 384.0 | 108.0 | 145.0 | 101.0 | - | 6987.0 | 6976.0 | - | - | 6987.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp20 | 103.0 | 0.0 | 9148.0 | 1275.0 | 668.0 | 123.0 | 156.0 | 103.0 | - | 9168.0 | 9158.0 | - | - | 9168.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |
| comp21 | 152.0 | 0.0 | 6169.0 | 910.0 | 524.0 | 167.0 | 196.0 | 152.0 | - | 6186.0 | 6183.0 | - | - | 6186.0 | - | - | - | - | - | - | - | - | - | - | - | - | - | - |

## Tier 2 Summary (6 representative instances, 180s time limit)

| instance | ref_best | csp_direct_ls | csp_period_mrv | dom_wdeg | tabu | alns | lns | milp | current_feasibility | current_with_local_improvement | current_feasibility_baseline | current_bnb_empty_previous | csp_mrv_fc | csp_mrv_fc_lcv | csp_mac | csp_mac_lcv | generate_and_test | bfs | dfs | ucs | astar_informed | greedy_informed | hill_climbing | simulated_annealing | local_beam | genetic_algorithm | min_conflicts |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| comp01 | 5.0 | TIMEOUT | - | 202 (med 204.0) | 5 (med 5.0) | 5 (med 7.0) | 5 (med 5.0) | 65 (med 65.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | 923 (med 1112.0) | TIMEOUT | TIMEOUT | 440 (med 474.0) |
| comp02 | 36.0 | 9510 (med 9510.0) | - | 397 (med 403.0) | 102 (med 107.0) | 98 (med 109.0) | 117 (med 130.0) | TIMEOUT | 9863 (med 9863.0) | 9510 (med 9510.0) | TIMEOUT | TIMEOUT | 9863 (med 9863.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT |
| comp04 | 37.0 | 5403 (med 5403.0) | - | 309 (med 309.0) | 65 (med 70.0) | 55 (med 61.0) | 55 (med 59.0) | 4681 (med 4681.0) | 5423 (med 5423.0) | 5407 (med 5407.0) | TIMEOUT | TIMEOUT | 5423 (med 5423.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | 1803 (med 1885.0) | TIMEOUT | TIMEOUT | TIMEOUT |
| comp05 | 305.0 | TIMEOUT | - | 734 (med 788.0) | 372 (med 376.0) | 359 (med 381.0) | 416 (med 455.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | 9865 (med 9865.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT |
| comp07 | 14.0 | TIMEOUT | - | 529 (med 549.0) | 59 (med 65.0) | 75 (med 87.0) | 68 (med 70.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT |
| comp11 | 0.0 | 1468 (med 1468.0) | - | 136 (med 142.0) | 0 (med 0.0) | 0 (med 0.0) | 0 (med 0.0) | 28 (med 28.0) | 1642 (med 1642.0) | 1468 (med 1468.0) | 1485 (med 1485.0) | 1714 (med 1714.0) | 1642 (med 1642.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | 1485 (med 1485.0) | TIMEOUT | TIMEOUT | TIMEOUT | TIMEOUT | 427 (med 437.0) | TIMEOUT | TIMEOUT | 95 (med 101.0) |

## Tight CSP Variants: MRV+Degree vs dom/wdeg (30s, stop-first)

| instance | solver | seed | status | oracle_feasible | nodes_or_iters | backtracks | restarts | wall_seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| comp07_tight_r18 | csp_period_mrv | 0 | FEASIBLE | True | 486 | 8 | 0 | 0.5706 |
| comp05_tight_p5 | csp_period_mrv | 0 | UNSAT | False | 3568 | 1890 | 0 | 0.7709 |
| comp07_tight_r18 | dom_wdeg | 0 | FEASIBLE | True | 524 | 13 | 0 | 0.7287 |
| comp10_tight_r15 | csp_period_mrv | 0 | FEASIBLE | True | 414 | 3 | 0 | 0.5197 |
| comp05_tight_r5 | dom_wdeg | 1 | FEASIBLE | True | 2398 | 1231 | 1 | 1.3658 |
| comp07_tight_r18 | dom_wdeg | 1 | FEASIBLE | True | 524 | 13 | 0 | 0.737 |
| comp05_tight_r5 | dom_wdeg | 2 | FEASIBLE | True | 2397 | 1232 | 1 | 1.3647 |
| comp05_tight_r5 | dom_wdeg | 0 | FEASIBLE | True | 2404 | 1237 | 1 | 1.4183 |
| comp07_tight_r18 | dom_wdeg | 2 | FEASIBLE | True | 524 | 13 | 0 | 0.7814 |
| comp11_tight_r4 | csp_period_mrv | 0 | FEASIBLE | True | 194 | 2 | 0 | 0.4454 |
| comp11_tight_r4 | dom_wdeg | 0 | FEASIBLE | True | 186 | 1 | 0 | 0.4692 |
| comp11_tight_r4 | dom_wdeg | 1 | FEASIBLE | True | 186 | 1 | 0 | 0.4083 |
| comp10_tight_r15 | dom_wdeg | 0 | FEASIBLE | True | 399 | 1 | 0 | 0.6512 |
| comp10_tight_r15 | dom_wdeg | 1 | FEASIBLE | True | 399 | 1 | 0 | 0.6569 |
| comp10_tight_r15 | dom_wdeg | 2 | FEASIBLE | True | 399 | 1 | 0 | 0.6595 |
| comp11_tight_r4 | dom_wdeg | 2 | FEASIBLE | True | 186 | 1 | 0 | 0.4511 |
| comp12_tight_r7 | csp_period_mrv | 0 | FEASIBLE | True | 245 | 2 | 0 | 0.4849 |
| comp18_tight_r5 | csp_period_mrv | 0 | FEASIBLE | True | 145 | 0 | 0 | 0.39 |
| comp12_tight_r7 | dom_wdeg | 1 | FEASIBLE | True | 241 | 3 | 0 | 0.5194 |
| comp12_tight_r7 | dom_wdeg | 0 | FEASIBLE | True | 241 | 3 | 0 | 0.5738 |
| comp12_tight_r7 | dom_wdeg | 2 | FEASIBLE | True | 241 | 3 | 0 | 0.5362 |
| comp18_tight_r5 | dom_wdeg | 0 | FEASIBLE | True | 146 | 0 | 0 | 0.4594 |
| comp18_tight_r5 | dom_wdeg | 1 | FEASIBLE | True | 146 | 0 | 0 | 0.4355 |
| comp18_tight_r5 | dom_wdeg | 2 | FEASIBLE | True | 146 | 0 | 0 | 0.4417 |
| comp05_tight_r5 | bfs | 0 | MEMORY | False | 3351385 | 0 | 0 | 23.3751 |
| comp05_tight_r5 | csp_period_mrv | 0 | TIMEOUT | False | 336588 | 203548 | 1 | 30.3996 |
| comp05_tight_p5 | dom_wdeg | 0 | TIMEOUT | False | 98171 | 59100 | 26 | 30.3967 |
| comp05_tight_p5 | dom_wdeg | 2 | TIMEOUT | False | 80432 | 49559 | 22 | 30.4373 |
| comp05_tight_p5 | dom_wdeg | 1 | TIMEOUT | False | 96192 | 59092 | 26 | 30.4544 |
| comp18_tight_r4 | csp_period_mrv | 0 | TIMEOUT | False | 601811 | 344244 | 1 | 30.4035 |
| comp18_tight_r4 | dom_wdeg | 0 | TIMEOUT | False | 742412 | 393764 | 125 | 30.3953 |
| comp18_tight_r4 | dom_wdeg | 1 | TIMEOUT | False | 744922 | 423943 | 126 | 30.4113 |
| comp05_tight_r5 | generate_and_test | 0 | TIMEOUT | False | 718504 | 0 | 0 | 30.1699 |
| comp18_tight_r4 | dom_wdeg | 2 | TIMEOUT | False | 727352 | 417090 | 126 | 30.4012 |
| comp05_tight_r5 | ucs | 0 | MEMORY | False | 1597072 | 0 | 0 | 22.6169 |
| comp05_tight_r5 | dfs | 0 | TIMEOUT | False | 1404450 | 0 | 0 | 30.1321 |
| comp05_tight_r5 | astar_informed | 0 | TIMEOUT | False | 48119 | 0 | 0 | 30.2376 |
| comp05_tight_r5 | current_feasibility_baseline | 0 | TIMEOUT | False | 785013 | 8692 | 0 | 30.1749 |
| comp05_tight_r5 | greedy_informed | 0 | TIMEOUT | False | 48625 | 0 | 0 | 30.1841 |
| comp05_tight_r5 | current_feasibility | 0 | TIMEOUT | False | 5454 | 1005 | 0 | 30.1565 |
| comp05_tight_r5 | csp_mrv_fc | 0 | TIMEOUT | False | 4617 | 843 | 0 | 30.1436 |
| comp05_tight_r5 | current_with_local_improvement | 0 | TIMEOUT | False | 5457 | 1005 | 0 | 30.1804 |
| comp05_tight_r5 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 912 | 161 | 0 | 30.1745 |
| comp05_tight_r5 | csp_mac | 0 | TIMEOUT | False | 6 | 0 | 0 | 30.1425 |
| comp05_tight_r5 | csp_mac_lcv | 0 | TIMEOUT | False | 5 | 0 | 0 | 30.1377 |
| comp05_tight_r5 | current_bnb_empty_previous | 0 | TIMEOUT | False | 211 | 159 | 0 | 30.1548 |
| comp05_tight_r5 | hill_climbing | 0 | TIMEOUT | False | 9878 | 0 | 0 | 30.1495 |
| comp05_tight_r5 | hill_climbing | 2 | TIMEOUT | False | 9623 | 0 | 0 | 30.1575 |
| comp05_tight_r5 | hill_climbing | 1 | TIMEOUT | False | 9650 | 0 | 0 | 30.1596 |
| comp05_tight_r5 | simulated_annealing | 0 | TIMEOUT | False | 19542 | 0 | 0 | 30.1281 |
| comp05_tight_r5 | simulated_annealing | 2 | TIMEOUT | False | 19484 | 0 | 0 | 30.1306 |
| comp05_tight_r5 | simulated_annealing | 1 | TIMEOUT | False | 19269 | 0 | 0 | 30.1542 |
| comp05_tight_r5 | local_beam | 0 | TIMEOUT | False | 9507 | 0 | 0 | 30.1509 |
| comp05_tight_r5 | local_beam | 1 | TIMEOUT | False | 9159 | 0 | 0 | 30.1398 |
| comp05_tight_r5 | local_beam | 2 | TIMEOUT | False | 9207 | 0 | 0 | 30.1292 |
| comp05_tight_p5 | bfs | 0 | MEMORY | False | 3306719 | 0 | 0 | 22.0912 |
| comp05_tight_r5 | genetic_algorithm | 0 | TIMEOUT | False | 1413160 | 0 | 0 | 30.1485 |
| comp05_tight_r5 | genetic_algorithm | 1 | TIMEOUT | False | 1435661 | 0 | 0 | 30.1448 |
| comp05_tight_r5 | min_conflicts | 0 | TIMEOUT | False | 9188 | 0 | 0 | 30.1429 |
| comp05_tight_r5 | genetic_algorithm | 2 | TIMEOUT | False | 1434141 | 0 | 0 | 30.1814 |
| comp05_tight_r5 | min_conflicts | 1 | TIMEOUT | False | 9159 | 0 | 0 | 30.1486 |
| comp05_tight_r5 | min_conflicts | 2 | TIMEOUT | False | 9134 | 0 | 0 | 30.1543 |
| comp05_tight_p5 | generate_and_test | 0 | TIMEOUT | False | 759240 | 0 | 0 | 30.1596 |
| comp05_tight_p5 | dfs | 0 | TIMEOUT | False | 1141889 | 0 | 0 | 30.1359 |
| comp05_tight_p5 | ucs | 0 | MEMORY | False | 1565402 | 0 | 0 | 21.5162 |
| comp05_tight_p5 | astar_informed | 0 | TIMEOUT | False | 62050 | 0 | 0 | 30.1653 |
| comp05_tight_p5 | greedy_informed | 0 | TIMEOUT | False | 62416 | 0 | 0 | 30.1941 |
| comp05_tight_p5 | current_feasibility | 0 | TIMEOUT | False | 4145 | 433 | 0 | 30.1919 |
| comp05_tight_p5 | current_feasibility_baseline | 0 | TIMEOUT | False | 773731 | 8584 | 0 | 30.2058 |
| comp05_tight_p5 | current_with_local_improvement | 0 | TIMEOUT | False | 4148 | 433 | 0 | 30.2231 |
| comp05_tight_p5 | csp_mrv_fc | 0 | TIMEOUT | False | 3447 | 359 | 0 | 30.1327 |
| comp05_tight_p5 | csp_mac | 0 | TIMEOUT | False | 3 | 0 | 0 | 30.1464 |
| comp05_tight_p5 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 435 | 44 | 0 | 30.1603 |
| comp05_tight_p5 | csp_mac_lcv | 0 | TIMEOUT | False | 3 | 0 | 0 | 30.1482 |
| comp05_tight_p5 | current_bnb_empty_previous | 0 | TIMEOUT | False | 145 | 118 | 0 | 30.1533 |
| comp05_tight_p5 | hill_climbing | 0 | TIMEOUT | False | 8889 | 0 | 0 | 30.1394 |
| comp05_tight_p5 | hill_climbing | 1 | TIMEOUT | False | 9279 | 0 | 0 | 30.1308 |
| comp05_tight_p5 | simulated_annealing | 0 | TIMEOUT | False | 17255 | 0 | 0 | 30.1437 |
| comp05_tight_p5 | hill_climbing | 2 | TIMEOUT | False | 8931 | 0 | 0 | 30.1525 |
| comp05_tight_p5 | simulated_annealing | 1 | TIMEOUT | False | 16983 | 0 | 0 | 30.1504 |
| comp05_tight_p5 | simulated_annealing | 2 | TIMEOUT | False | 17356 | 0 | 0 | 30.1333 |
| comp05_tight_p5 | local_beam | 1 | TIMEOUT | False | 8979 | 0 | 0 | 30.1523 |
| comp05_tight_p5 | local_beam | 0 | TIMEOUT | False | 8688 | 0 | 0 | 30.1528 |
| comp05_tight_p5 | local_beam | 2 | TIMEOUT | False | 8768 | 0 | 0 | 30.1443 |
| comp05_tight_p5 | genetic_algorithm | 0 | TIMEOUT | False | 1264014 | 0 | 0 | 30.1522 |
| comp07_tight_r18 | ucs | 0 | MEMORY | False | 1704490 | 0 | 0 | 13.7238 |
| comp07_tight_r18 | bfs | 0 | MEMORY | False | 3601395 | 0 | 0 | 21.4444 |
| comp05_tight_p5 | genetic_algorithm | 1 | TIMEOUT | False | 1245922 | 0 | 0 | 30.1452 |
| comp05_tight_p5 | genetic_algorithm | 2 | TIMEOUT | False | 1241057 | 0 | 0 | 30.129 |
| comp05_tight_p5 | min_conflicts | 1 | TIMEOUT | False | 8545 | 0 | 0 | 30.1615 |
| comp05_tight_p5 | min_conflicts | 0 | TIMEOUT | False | 8641 | 0 | 0 | 30.1636 |
| comp05_tight_p5 | min_conflicts | 2 | TIMEOUT | False | 8622 | 0 | 0 | 30.1329 |
| comp07_tight_r18 | generate_and_test | 0 | TIMEOUT | False | 193564 | 0 | 0 | 30.153 |
| comp07_tight_r18 | dfs | 0 | TIMEOUT | False | 366414 | 0 | 0 | 30.1932 |
| comp07_tight_r18 | astar_informed | 0 | TIMEOUT | False | 22643 | 0 | 0 | 30.151 |
| comp07_tight_r18 | greedy_informed | 0 | TIMEOUT | False | 22612 | 0 | 0 | 30.1739 |
| comp07_tight_r18 | current_feasibility_baseline | 0 | TIMEOUT | False | 186845 | 326 | 0 | 30.1807 |
| comp07_tight_r18 | current_feasibility | 0 | TIMEOUT | False | 1612 | 75 | 0 | 30.2783 |
| comp07_tight_r18 | current_with_local_improvement | 0 | TIMEOUT | False | 1713 | 82 | 0 | 30.3429 |
| comp07_tight_r18 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.1768 |
| comp07_tight_r18 | csp_mac | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.1844 |
| comp07_tight_r18 | csp_mrv_fc | 0 | TIMEOUT | False | 170 | 0 | 0 | 30.3102 |
| comp07_tight_r18 | csp_mac_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.1551 |
| comp07_tight_r18 | current_bnb_empty_previous | 0 | TIMEOUT | False | 26 | 0 | 0 | 30.2076 |
| comp07_tight_r18 | hill_climbing | 0 | TIMEOUT | False | 2274 | 0 | 0 | 30.1371 |
| comp07_tight_r18 | hill_climbing | 1 | TIMEOUT | False | 2351 | 0 | 0 | 30.1322 |
| comp07_tight_r18 | hill_climbing | 2 | TIMEOUT | False | 2357 | 0 | 0 | 30.1624 |
| comp07_tight_r18 | simulated_annealing | 0 | TIMEOUT | False | 4687 | 0 | 0 | 30.1763 |
| comp07_tight_r18 | simulated_annealing | 1 | TIMEOUT | False | 4682 | 0 | 0 | 30.1619 |
| comp07_tight_r18 | simulated_annealing | 2 | TIMEOUT | False | 4599 | 0 | 0 | 30.1471 |
| comp07_tight_r18 | local_beam | 0 | TIMEOUT | False | 2213 | 0 | 0 | 30.1473 |
| comp07_tight_r18 | local_beam | 1 | TIMEOUT | False | 2282 | 0 | 0 | 30.1673 |
| comp07_tight_r18 | local_beam | 2 | TIMEOUT | False | 2279 | 0 | 0 | 30.1439 |
| comp07_tight_r18 | genetic_algorithm | 0 | TIMEOUT | False | 958348 | 0 | 0 | 30.1461 |
| comp07_tight_r18 | genetic_algorithm | 1 | TIMEOUT | False | 964858 | 0 | 0 | 30.1511 |
| comp10_tight_r15 | ucs | 0 | MEMORY | False | 1619938 | 0 | 0 | 12.8899 |
| comp07_tight_r18 | genetic_algorithm | 2 | TIMEOUT | False | 954875 | 0 | 0 | 30.1473 |
| comp10_tight_r15 | bfs | 0 | MEMORY | False | 3365044 | 0 | 0 | 20.085 |
| comp07_tight_r18 | min_conflicts | 0 | TIMEOUT | False | 2185 | 0 | 0 | 30.1498 |
| comp07_tight_r18 | min_conflicts | 1 | TIMEOUT | False | 2254 | 0 | 0 | 30.1613 |
| comp07_tight_r18 | min_conflicts | 2 | TIMEOUT | False | 2249 | 0 | 0 | 30.157 |
| comp10_tight_r15 | generate_and_test | 0 | TIMEOUT | False | 279350 | 0 | 0 | 30.1447 |
| comp10_tight_r15 | dfs | 0 | TIMEOUT | False | 591436 | 0 | 0 | 30.1474 |
| comp10_tight_r15 | astar_informed | 0 | TIMEOUT | False | 21892 | 0 | 0 | 30.1503 |
| comp10_tight_r15 | greedy_informed | 0 | TIMEOUT | False | 22280 | 0 | 0 | 30.1752 |
| comp10_tight_r15 | current_feasibility_baseline | 0 | TIMEOUT | False | 307027 | 1591 | 0 | 30.1761 |
| comp10_tight_r15 | current_feasibility | 0 | TIMEOUT | False | 4949 | 344 | 0 | 30.24 |
| comp10_tight_r15 | current_with_local_improvement | 0 | TIMEOUT | False | 4903 | 341 | 0 | 30.2389 |
| comp10_tight_r15 | csp_mrv_fc | 0 | TIMEOUT | False | 1921 | 119 | 0 | 30.2703 |
| comp10_tight_r15 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 3 | 0 | 0 | 30.1646 |
| comp10_tight_r15 | csp_mac | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.1515 |
| comp10_tight_r15 | csp_mac_lcv | 0 | TIMEOUT | False | 0 | 0 | 0 | 30.1577 |
| comp10_tight_r15 | current_bnb_empty_previous | 0 | TIMEOUT | False | 32 | 0 | 0 | 30.1833 |
| comp10_tight_r15 | hill_climbing | 0 | TIMEOUT | False | 3156 | 0 | 0 | 30.1417 |
| comp10_tight_r15 | hill_climbing | 1 | TIMEOUT | False | 3011 | 0 | 0 | 30.163 |
| comp10_tight_r15 | hill_climbing | 2 | TIMEOUT | False | 3087 | 0 | 0 | 30.138 |
| comp10_tight_r15 | simulated_annealing | 0 | TIMEOUT | False | 6203 | 0 | 0 | 30.1311 |
| comp10_tight_r15 | simulated_annealing | 1 | TIMEOUT | False | 6155 | 0 | 0 | 30.1435 |
| comp10_tight_r15 | simulated_annealing | 2 | TIMEOUT | False | 6235 | 0 | 0 | 30.1469 |
| comp10_tight_r15 | local_beam | 0 | TIMEOUT | False | 3040 | 0 | 0 | 30.1345 |
| comp10_tight_r15 | local_beam | 1 | TIMEOUT | False | 2943 | 0 | 0 | 30.1527 |
| comp11_tight_r4 | dfs | 0 | FEASIBLE | True | 27464 | 0 | 0 | 1.2178 |
| comp10_tight_r15 | local_beam | 2 | TIMEOUT | False | 2990 | 0 | 0 | 30.1315 |
| comp10_tight_r15 | genetic_algorithm | 0 | TIMEOUT | False | 1093821 | 0 | 0 | 30.1416 |
| comp10_tight_r15 | genetic_algorithm | 1 | TIMEOUT | False | 1096412 | 0 | 0 | 30.1763 |
| comp11_tight_r4 | current_feasibility_baseline | 0 | FEASIBLE | True | 12590 | 0 | 0 | 1.2269 |
| comp11_tight_r4 | current_feasibility | 0 | FEASIBLE | True | 162 | 0 | 0 | 2.3912 |
| comp11_tight_r4 | current_with_local_improvement | 0 | FEASIBLE | True | 162 | 0 | 0 | 2.4464 |
| comp11_tight_r4 | csp_mrv_fc | 0 | FEASIBLE | True | 162 | 0 | 0 | 2.8064 |
| comp10_tight_r15 | genetic_algorithm | 2 | TIMEOUT | False | 1071249 | 0 | 0 | 30.1491 |
| comp10_tight_r15 | min_conflicts | 0 | TIMEOUT | False | 2920 | 0 | 0 | 30.1717 |
| comp10_tight_r15 | min_conflicts | 1 | TIMEOUT | False | 2848 | 0 | 0 | 30.1312 |
| comp11_tight_r4 | bfs | 0 | MEMORY | False | 3485233 | 0 | 0 | 22.3943 |
| comp11_tight_r4 | ucs | 0 | MEMORY | False | 1640508 | 0 | 0 | 21.2231 |
| comp10_tight_r15 | min_conflicts | 2 | TIMEOUT | False | 3120 | 0 | 0 | 30.13 |
| comp11_tight_r4 | generate_and_test | 0 | TIMEOUT | False | 310230 | 0 | 0 | 30.1034 |
| comp11_tight_r4 | simulated_annealing | 0 | FEASIBLE | True | 11209 | 0 | 0 | 4.8028 |
| comp11_tight_r4 | astar_informed | 0 | TIMEOUT | False | 66585 | 0 | 0 | 30.1383 |
| comp11_tight_r4 | greedy_informed | 0 | TIMEOUT | False | 53787 | 0 | 0 | 30.149 |
| comp11_tight_r4 | simulated_annealing | 1 | FEASIBLE | True | 13195 | 0 | 0 | 5.9562 |
| comp11_tight_r4 | simulated_annealing | 2 | FEASIBLE | True | 15947 | 0 | 0 | 6.8557 |
| comp11_tight_r4 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 14 | 0 | 0 | 30.1266 |
| comp11_tight_r4 | csp_mac | 0 | TIMEOUT | False | 6 | 0 | 0 | 30.1504 |
| comp11_tight_r4 | csp_mac_lcv | 0 | TIMEOUT | False | 4 | 0 | 0 | 30.1392 |
| comp11_tight_r4 | current_bnb_empty_previous | 0 | FEASIBLE | True | 162 | 0 | 0 | 30.1288 |
| comp11_tight_r4 | hill_climbing | 0 | TIMEOUT | False | 37477 | 0 | 0 | 30.1154 |
| comp11_tight_r4 | hill_climbing | 1 | TIMEOUT | False | 36583 | 0 | 0 | 30.0785 |
| comp11_tight_r4 | hill_climbing | 2 | TIMEOUT | False | 36062 | 0 | 0 | 30.0726 |
| comp11_tight_r4 | min_conflicts | 0 | FEASIBLE | True | 12195 | 0 | 0 | 10.376 |
| comp11_tight_r4 | min_conflicts | 1 | FEASIBLE | True | 11997 | 0 | 0 | 9.8793 |
| comp11_tight_r4 | min_conflicts | 2 | FEASIBLE | True | 12871 | 0 | 0 | 10.8542 |
| comp11_tight_r4 | local_beam | 0 | TIMEOUT | False | 36614 | 0 | 0 | 30.0732 |
| comp11_tight_r4 | local_beam | 1 | TIMEOUT | False | 36714 | 0 | 0 | 30.0738 |
| comp12_tight_r7 | ucs | 0 | MEMORY | False | 1624116 | 0 | 0 | 7.2389 |
| comp11_tight_r4 | local_beam | 2 | TIMEOUT | False | 36987 | 0 | 0 | 30.0804 |
| comp12_tight_r7 | bfs | 0 | MEMORY | False | 3368167 | 0 | 0 | 10.6899 |
| comp11_tight_r4 | genetic_algorithm | 0 | TIMEOUT | False | 5860625 | 0 | 0 | 30.0853 |
| comp11_tight_r4 | genetic_algorithm | 1 | TIMEOUT | False | 5892221 | 0 | 0 | 30.0857 |
| comp11_tight_r4 | genetic_algorithm | 2 | TIMEOUT | False | 6018446 | 0 | 0 | 30.07 |
| comp12_tight_r7 | generate_and_test | 0 | TIMEOUT | False | 881374 | 0 | 0 | 30.1157 |
| comp12_tight_r7 | dfs | 0 | TIMEOUT | False | 1784907 | 0 | 0 | 30.1229 |
| comp12_tight_r7 | current_feasibility_baseline | 0 | TIMEOUT | False | 882646 | 11427 | 0 | 30.1081 |
| comp12_tight_r7 | greedy_informed | 0 | TIMEOUT | False | 52665 | 0 | 0 | 30.117 |
| comp12_tight_r7 | astar_informed | 0 | TIMEOUT | False | 39698 | 0 | 0 | 30.1288 |
| comp12_tight_r7 | current_with_local_improvement | 0 | TIMEOUT | False | 49442 | 8923 | 0 | 30.1202 |
| comp12_tight_r7 | current_feasibility | 0 | TIMEOUT | False | 49982 | 9044 | 0 | 30.1235 |
| comp12_tight_r7 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 33 | 0 | 0 | 30.1172 |
| comp12_tight_r7 | csp_mrv_fc | 0 | TIMEOUT | False | 40802 | 7338 | 0 | 30.1308 |
| comp12_tight_r7 | csp_mac | 0 | TIMEOUT | False | 3 | 0 | 0 | 30.1096 |
| comp12_tight_r7 | csp_mac_lcv | 0 | TIMEOUT | False | 3 | 0 | 0 | 30.1007 |
| comp12_tight_r7 | hill_climbing | 1 | TIMEOUT | False | 9594 | 0 | 0 | 30.0983 |
| comp12_tight_r7 | hill_climbing | 0 | TIMEOUT | False | 9712 | 0 | 0 | 30.1061 |
| comp12_tight_r7 | current_bnb_empty_previous | 0 | TIMEOUT | False | 84 | 0 | 0 | 30.1182 |
| comp12_tight_r7 | hill_climbing | 2 | TIMEOUT | False | 10098 | 0 | 0 | 30.1011 |
| comp12_tight_r7 | simulated_annealing | 1 | TIMEOUT | False | 19415 | 0 | 0 | 30.1026 |
| comp12_tight_r7 | simulated_annealing | 0 | TIMEOUT | False | 19295 | 0 | 0 | 30.1058 |
| comp12_tight_r7 | simulated_annealing | 2 | TIMEOUT | False | 19564 | 0 | 0 | 30.101 |
| comp12_tight_r7 | local_beam | 1 | TIMEOUT | False | 9362 | 0 | 0 | 30.1061 |
| comp12_tight_r7 | local_beam | 0 | TIMEOUT | False | 9678 | 0 | 0 | 30.1095 |
| comp18_tight_r5 | bfs | 0 | MEMORY | False | 3562251 | 0 | 0 | 12.9527 |
| comp18_tight_r5 | ucs | 0 | MEMORY | False | 1676504 | 0 | 0 | 8.2332 |
| comp12_tight_r7 | local_beam | 2 | TIMEOUT | False | 10332 | 0 | 0 | 30.1025 |
| comp12_tight_r7 | genetic_algorithm | 0 | TIMEOUT | False | 2053448 | 0 | 0 | 30.0957 |
| comp12_tight_r7 | genetic_algorithm | 1 | TIMEOUT | False | 2071327 | 0 | 0 | 30.096 |
| comp12_tight_r7 | genetic_algorithm | 2 | TIMEOUT | False | 2073507 | 0 | 0 | 30.106 |
| comp12_tight_r7 | min_conflicts | 0 | TIMEOUT | False | 9188 | 0 | 0 | 30.0968 |
| comp12_tight_r7 | min_conflicts | 1 | TIMEOUT | False | 9545 | 0 | 0 | 30.0993 |
| comp12_tight_r7 | min_conflicts | 2 | TIMEOUT | False | 9656 | 0 | 0 | 30.1056 |
| comp18_tight_r5 | generate_and_test | 0 | TIMEOUT | False | 828966 | 0 | 0 | 30.0986 |
| comp18_tight_r5 | dfs | 0 | TIMEOUT | False | 2342980 | 0 | 0 | 30.1015 |
| comp18_tight_r5 | current_bnb_empty_previous | 0 | FEASIBLE | True | 138 | 0 | 0 | 16.5418 |
| comp18_tight_r5 | astar_informed | 0 | TIMEOUT | False | 78508 | 0 | 0 | 30.1295 |
| comp18_tight_r5 | greedy_informed | 0 | TIMEOUT | False | 81880 | 0 | 0 | 30.1144 |
| comp18_tight_r5 | current_feasibility | 0 | TIMEOUT | False | 141814 | 48752 | 0 | 30.0986 |
| comp18_tight_r5 | current_feasibility_baseline | 0 | TIMEOUT | False | 1094132 | 21707 | 0 | 30.1038 |
| comp18_tight_r5 | csp_mrv_fc | 0 | TIMEOUT | False | 115180 | 39609 | 0 | 30.0935 |
| comp18_tight_r5 | current_with_local_improvement | 0 | TIMEOUT | False | 142477 | 48979 | 0 | 30.0993 |
| comp18_tight_r5 | csp_mac | 0 | TIMEOUT | False | 11 | 0 | 0 | 30.0855 |
| comp18_tight_r5 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 59 | 0 | 0 | 30.0859 |
| comp18_tight_r5 | csp_mac_lcv | 0 | TIMEOUT | False | 9 | 0 | 0 | 30.0938 |
| comp18_tight_r5 | simulated_annealing | 0 | FEASIBLE | True | 9783 | 0 | 0 | 5.5584 |
| comp18_tight_r5 | simulated_annealing | 2 | FEASIBLE | True | 12769 | 0 | 0 | 7.2645 |
| comp18_tight_r5 | hill_climbing | 0 | TIMEOUT | False | 24605 | 0 | 0 | 30.1098 |
| comp18_tight_r5 | hill_climbing | 1 | TIMEOUT | False | 25347 | 0 | 0 | 30.0966 |
| comp18_tight_r5 | min_conflicts | 0 | FEASIBLE | True | 9168 | 0 | 0 | 12.4898 |
| comp18_tight_r5 | hill_climbing | 2 | TIMEOUT | False | 24967 | 0 | 0 | 30.1013 |
| comp18_tight_r5 | simulated_annealing | 1 | TIMEOUT | False | 53463 | 0 | 0 | 30.1018 |
| comp18_tight_r5 | local_beam | 0 | TIMEOUT | False | 24165 | 0 | 0 | 30.0967 |
| comp18_tight_r5 | local_beam | 1 | TIMEOUT | False | 24804 | 0 | 0 | 30.0959 |
| comp18_tight_r5 | local_beam | 2 | TIMEOUT | False | 23637 | 0 | 0 | 30.0937 |
| comp18_tight_r5 | genetic_algorithm | 0 | TIMEOUT | False | 3210820 | 0 | 0 | 30.0951 |
| comp18_tight_r5 | min_conflicts | 1 | FEASIBLE | True | 7618 | 0 | 0 | 10.242 |
| comp18_tight_r5 | genetic_algorithm | 1 | TIMEOUT | False | 3187216 | 0 | 0 | 30.0955 |
| comp18_tight_r5 | genetic_algorithm | 2 | TIMEOUT | False | 3226556 | 0 | 0 | 30.1 |
| comp18_tight_r4 | ucs | 0 | MEMORY | False | 1667367 | 0 | 0 | 8.4842 |
| comp18_tight_r4 | bfs | 0 | MEMORY | False | 3502935 | 0 | 0 | 13.8637 |
| comp18_tight_r5 | min_conflicts | 2 | TIMEOUT | False | 21916 | 0 | 0 | 30.1015 |
| comp18_tight_r4 | generate_and_test | 0 | TIMEOUT | False | 780528 | 0 | 0 | 30.0909 |
| comp18_tight_r4 | dfs | 0 | TIMEOUT | False | 2352875 | 0 | 0 | 30.0949 |
| comp18_tight_r4 | greedy_informed | 0 | TIMEOUT | False | 71007 | 0 | 0 | 30.094 |
| comp18_tight_r4 | astar_informed | 0 | TIMEOUT | False | 77966 | 0 | 0 | 30.1096 |
| comp18_tight_r4 | current_feasibility_baseline | 0 | TIMEOUT | False | 1054621 | 25981 | 0 | 30.0927 |
| comp18_tight_r4 | current_feasibility | 0 | TIMEOUT | False | 73031 | 27751 | 0 | 30.1009 |
| comp18_tight_r4 | current_with_local_improvement | 0 | TIMEOUT | False | 73713 | 28034 | 0 | 30.111 |
| comp18_tight_r4 | csp_mrv_fc | 0 | TIMEOUT | False | 69750 | 26463 | 0 | 30.1022 |
| comp18_tight_r4 | csp_mrv_fc_lcv | 0 | TIMEOUT | False | 22527 | 8694 | 0 | 30.0963 |
| comp18_tight_r4 | csp_mac | 0 | TIMEOUT | False | 13 | 0 | 0 | 30.126 |
| comp18_tight_r4 | csp_mac_lcv | 0 | TIMEOUT | False | 11 | 0 | 0 | 30.1033 |
| comp18_tight_r4 | current_bnb_empty_previous | 0 | TIMEOUT | False | 365 | 187 | 0 | 30.1327 |
| comp18_tight_r4 | hill_climbing | 0 | TIMEOUT | False | 23800 | 0 | 0 | 30.1097 |
| comp18_tight_r4 | hill_climbing | 1 | TIMEOUT | False | 22968 | 0 | 0 | 30.1126 |
| comp18_tight_r4 | hill_climbing | 2 | TIMEOUT | False | 21372 | 0 | 0 | 30.1285 |
| comp18_tight_r4 | simulated_annealing | 0 | TIMEOUT | False | 40981 | 0 | 0 | 30.1154 |
| comp18_tight_r4 | simulated_annealing | 1 | TIMEOUT | False | 39969 | 0 | 0 | 30.1202 |
| comp18_tight_r4 | simulated_annealing | 2 | TIMEOUT | False | 38246 | 0 | 0 | 30.1102 |
| comp18_tight_r4 | local_beam | 0 | TIMEOUT | False | 16626 | 0 | 0 | 30.1006 |
| comp18_tight_r4 | local_beam | 1 | TIMEOUT | False | 21449 | 0 | 0 | 30.1691 |
| comp18_tight_r4 | local_beam | 2 | TIMEOUT | False | 20181 | 0 | 0 | 30.1564 |
| comp18_tight_r4 | genetic_algorithm | 0 | TIMEOUT | False | 2931576 | 0 | 0 | 30.1525 |
| comp18_tight_r4 | genetic_algorithm | 1 | TIMEOUT | False | 2877604 | 0 | 0 | 30.1608 |
| comp18_tight_r4 | genetic_algorithm | 2 | TIMEOUT | False | 3009289 | 0 | 0 | 30.1702 |
| comp18_tight_r4 | min_conflicts | 0 | TIMEOUT | False | 21772 | 0 | 0 | 30.1643 |
| comp18_tight_r4 | min_conflicts | 1 | TIMEOUT | False | 24880 | 0 | 0 | 30.1476 |
| comp18_tight_r4 | min_conflicts | 2 | TIMEOUT | False | 26064 | 0 | 0 | 30.1664 |
