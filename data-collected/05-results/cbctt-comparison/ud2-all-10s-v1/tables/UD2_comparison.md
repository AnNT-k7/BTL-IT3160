# CB-CTT/UD2 algorithm comparison

Status: COMPLETE; 1444/1444 jobs.
Suite: all; search budget: 10.0 s; memory: 512.0 MiB; repeats: 1.

| Algorithm | Valid runs | Rate | Instances solved | Median first solution (s) | Matched cases | Median UD2 cost (matched) | Timeout | Memory | Errors |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| current_with_local_improvement | 34/76 | 44.7% | 34/76 | 5.724 | 0 | N/A | 41 | 1 | 0 |
| current_feasibility | 34/76 | 44.7% | 34/76 | 5.8195 | 0 | N/A | 41 | 1 | 0 |
| csp_mrv_fc | 22/76 | 28.9% | 22/76 | 6.5508 | 0 | N/A | 53 | 1 | 0 |
| current_feasibility_baseline | 13/76 | 17.1% | 13/76 | 2.2435 | 0 | N/A | 62 | 1 | 0 |
| dfs | 9/76 | 11.8% | 9/76 | 2.8336 | 0 | N/A | 65 | 2 | 0 |
| simulated_annealing | 8/76 | 10.5% | 8/76 | 7.0736 | 0 | N/A | 67 | 1 | 0 |
| min_conflicts | 2/76 | 2.6% | 2/76 | 8.8479 | 0 | N/A | 73 | 1 | 0 |
| astar_informed | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 70 | 6 | 0 |
| bfs | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 0 | 76 | 0 |
| csp_mac | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 74 | 2 | 0 |
| csp_mac_lcv | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 74 | 2 | 0 |
| csp_mrv_fc_lcv | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 75 | 1 | 0 |
| current_bnb_empty_previous | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 75 | 1 | 0 |
| generate_and_test | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 75 | 1 | 0 |
| genetic_algorithm | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 75 | 1 | 0 |
| greedy_informed | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 70 | 6 | 0 |
| hill_climbing | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 75 | 1 | 0 |
| local_beam | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 75 | 1 | 0 |
| ucs | 0/76 | 0.0% | 0/76 | N/A | 0 | N/A | 0 | 76 | 0 |

Coverage is ranked first. Quality uses the SAME (instance, repeat) cases solved by every algorithm.
If no all-algorithm matched cases exist, cost is N/A; use UD2_pairwise_quality.csv for pairwise overlap.
All repeats are retained. Failures stay in denominators. No cost median over differing instance sets is used.
Lower cost is better. Best observed is not an optimality proof. A short-budget ranking is not a universal winner.
First-solution timing includes loading for UD2. Total wall time includes interpreter startup and post-validation.
Native C++ reference runs with other resource rules must be reported separately.
