# CB-CTT/UD2 algorithm comparison

Status: COMPLETE; 1805/1805 jobs.
Suite: comp; search budget: 10.0 s; memory: 512.0 MiB; repeats: 5.

| Algorithm | Valid runs | Rate | Instances solved | Median first solution (s) | Matched cases | Median UD2 cost (matched) | Timeout | Memory | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| current_feasibility | 72/95 | 75.8% | 15/19 | 5.2509 | 0 | N/A | 23 | 0 | 0 |
| current_with_local_improvement | 72/95 | 75.8% | 15/19 | 5.3109 | 0 | N/A | 23 | 0 | 0 |
| csp_mrv_fc | 55/95 | 57.9% | 12/19 | 6.9363 | 0 | N/A | 40 | 0 | 0 |
| min_conflicts | 8/95 | 8.4% | 2/19 | 8.3951 | 0 | N/A | 87 | 0 | 0 |
| simulated_annealing | 6/95 | 6.3% | 2/19 | 2.6344 | 0 | N/A | 89 | 0 | 0 |
| current_feasibility_baseline | 5/95 | 5.3% | 1/19 | 0.19021 | 0 | N/A | 90 | 0 | 0 |
| dfs | 5/95 | 5.3% | 1/19 | 0.35806 | 0 | N/A | 90 | 0 | 0 |
| astar_informed | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| bfs | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 7 | 88 | 0 |
| csp_mac | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| csp_mac_lcv | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| csp_mrv_fc_lcv | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| current_bnb_empty_previous | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| generate_and_test | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| genetic_algorithm | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| greedy_informed | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| hill_climbing | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| local_beam | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 95 | 0 | 0 |
| ucs | 0/95 | 0.0% | 0/19 | N/A | 0 | N/A | 6 | 89 | 0 |

Coverage is ranked first. Quality uses the SAME (instance, repeat) cases solved by every algorithm.
If no all-algorithm matched cases exist, cost is N/A; use UD2_pairwise_quality.csv for pairwise overlap.
All repeats are retained. Failures stay in denominators. No cost median over differing instance sets is used.
Lower cost is better. Best observed is not an optimality proof. A short-budget ranking is not a universal winner.
First-solution timing includes loading for UD2. Total wall time includes interpreter startup and post-validation.
Native C++ reference runs with other resource rules must be reported separately.
